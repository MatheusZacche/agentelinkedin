"""Bounded iterative refinement loop (REFI-02 + REFI-03 + Pitfall 3 invariant).

Termination:
  - REFI-03 fast path: if original_score already passes (anti_pattern_pass AND
    NOT needs_revision), return immediately without rewriting.
  - REFI-03 normal: at any iteration, if new score passes (anti_pattern_pass
    AND NOT needs_revision), return early.
  - REFI-02 hard cap: after MAX_ITERATIONS=3 rewrites still failing, mark
    final score status="rejected_final" and return. NO v0N-r4.md is ever
    written (Pitfall 3 invariant).

Atomic-per-iteration: each `rewrite_draft` + `score_draft` pair writes its
own draft.md + score.json. A crash mid-loop preserves earlier iteration
files; restart picks up where state on disk says.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

from app.copywriter.draft_writer import write_draft
from app.copywriter.generation import DraftReport
from app.critic.anti_patterns import AntiPatterns
from app.critic.critic import ScoreReport, score_draft, write_score
from app.rewriter.rewriter import rewrite_draft


# Tested explicitly (REFI-02 invariant) — see tests/test_rewriter.py.
MAX_ITERATIONS: int = 3


def _should_continue(score: ScoreReport) -> bool:
    """REFI-03 conjunction: loop runs UNTIL (anti_pattern_pass AND NOT needs_revision).

    Returns True if loop should continue (i.e., score does NOT pass yet).
    """
    return not (score.anti_pattern_pass and not score.needs_revision)


def rewrite_until_pass(
    original_draft: DraftReport,
    original_score: ScoreReport,
    *,
    run_dir: Path,
    strategy: dict[str, Any],
    situacao: dict[str, Any],
    anti_patterns: AntiPatterns,
    now: datetime,
    llm_client: Any | None = None,
) -> tuple[DraftReport, ScoreReport]:
    """Iterate rewrite -> score until convergence or hard cap.

    Args:
        original_draft: the v0N draft (iteration=0).
        original_score: critic's verdict on original_draft.
        run_dir: where drafts/ and scores/ live.
        strategy: dict (forwarded to rewrite_draft).
        situacao: dict (forwarded to rewrite_draft + score_draft).
        anti_patterns: pre-loaded AntiPatterns (passed to score_draft).
        now: TZ-aware datetime for created_at/scored_at.
        llm_client: Anthropic instance (tests); None -> default.

    Returns:
        (final_draft, final_score) where final_score.status == "scored" or
        "rejected_final".
    """
    # REFI-03 fast path: original already passes -> no rewriting needed.
    if not _should_continue(original_score):
        return original_draft, original_score

    current_draft = original_draft
    current_score = original_score

    drafts_dir = run_dir / "drafts"
    scores_dir = run_dir / "scores"

    for _iter_num in range(1, MAX_ITERATIONS + 1):
        # 1. Rewrite (1 LLM call).
        new_draft = rewrite_draft(
            current_draft,
            current_score,
            strategy=strategy,
            situacao=situacao,
            now=now,
            llm_client=llm_client,
        )

        # 2. Write draft atomically.
        write_draft(new_draft, drafts_dir / f"{new_draft.draft_id}.md")

        # 3. Score it (1 LLM call).
        new_score = score_draft(
            new_draft,
            situacao=situacao,
            anti_patterns=anti_patterns,
            now=now,
            llm_client=llm_client,
        )

        # 4. Write score atomically.
        write_score(new_score, scores_dir / f"{new_draft.draft_id}.json")

        current_draft = new_draft
        current_score = new_score

        if not _should_continue(new_score):
            return current_draft, current_score

    # Hard cap exhausted (3 iters, still failing).
    # Overwrite the last score with status="rejected_final" (Pitfall 3).
    rejected = replace(current_score, status="rejected_final")
    write_score(rejected, scores_dir / f"{current_draft.draft_id}.json")
    return current_draft, rejected
