"""Critic stage: 5-dimension scoring with hybrid anti-pattern gate (CRIT-01..05).

Combines:
  - Deterministic regex via `app.critic.anti_patterns.check_anti_patterns`
    (hooks first-2-lines, vocab full text — D-2b-05 regex half).
  - LLM-mediated scoring via `messages.parse(output_format=CriticOutput)`
    (voice_match, hook_strength, specificity, predicted_engagement, llm_struct).

Output:
  ScoreReport per draft, written atomically to `scores/v0N.json` via
  `app.scrapers.atomic.write_json_atomic` (CRIT-05).

D-2b-05 hybrid: `anti_pattern_pass = regex_hooks AND regex_vocab AND llm_struct`.

Pitfall 1: cache hit verification stays at the test layer (mock asserts
cache_control on system blocks 2 and 3); production usage tracked via the
usage_dict returned by `cached_message`.
"""
from __future__ import annotations

import functools
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from app.copywriter.draft_writer import render_few_shot
from app.copywriter.generation import DraftReport
from app.critic.anti_patterns import AntiPatterns, check_anti_patterns
from app.critic.schema import CriticOutput
from app.llm.client import cached_message
from app.scrapers.atomic import write_json_atomic


_PROMPT_PATH = Path("prompts/critic.md")
_ANTI_PATTERNS_PATH = Path("templates/anti_patterns.md")


@dataclass(frozen=True)
class ScoreReport:
    """A critic verdict on a single draft (CRIT-05 schema for scores/v0N.json).

    Attributes:
        draft_id: e.g., "v01" or "v01-r1" for rewrites.
        iteration: 0 = original, 1..3 = rewrite passes.
        scored_at: ISO-8601 string (TZ-aware).
        anti_pattern_pass: final = regex_hooks AND regex_vocab AND llm_struct
            (D-2b-05). The only BLOCKING dimension in v1 (CRIT-04).
        anti_pattern_breakdown: dict with the 4 sub-fields:
            regex_hooks_pass, regex_vocab_pass, llm_struct_pass,
            llm_struct_rationale.
        scores_informativos: dict-of-dicts. Keys: voice_match, hook_strength,
            specificity, predicted_engagement. Each value: {score, rationale}.
        needs_revision: True if LLM said so OR final_anti_pattern_pass=False.
        edit_notes: actionable PT-BR strings for the rewriter (may include
            regex-driven notes if regex failed).
        status: "scored" (default) or "rejected_final" (after 3 failed iters,
            written by rewriter loop — Pitfall 3).
    """

    draft_id: str
    iteration: int
    scored_at: str
    anti_pattern_pass: bool
    anti_pattern_breakdown: dict[str, Any]
    scores_informativos: dict[str, dict]
    needs_revision: bool
    edit_notes: tuple[str, ...]
    status: str = "scored"


@functools.lru_cache(maxsize=1)
def _load_prompt() -> str:
    """Cache leitura do prompt no primeiro hit."""
    return _PROMPT_PATH.read_text(encoding="utf-8")


@functools.lru_cache(maxsize=1)
def _load_anti_patterns_md() -> str:
    """Cache leitura do templates/anti_patterns.md."""
    return _ANTI_PATTERNS_PATH.read_text(encoding="utf-8")


def _first_2_lines(body: str) -> str:
    """Extract the first 2 lines for hook_strength judging (CRIT-03)."""
    return "\n".join(body.splitlines()[:2])


def _build_user_prompt(draft: DraftReport) -> str:
    """Format the per-draft user message for the critic LLM call.

    Highlights the first 2 lines explicitly (CRIT-03 — hook_strength judges
    these specifically). Includes full body for the other dimensions.
    """
    parts = [
        f"DRAFT {draft.draft_id} (iteration {draft.iteration}) para pontuar:",
        "",
        "PRIMEIRAS 2 LINHAS (para hook_strength, CRIT-03):",
        _first_2_lines(draft.body),
        "",
        "TEXTO COMPLETO:",
        draft.body,
        "",
        "Pontue 5 dimensoes + decida needs_revision conforme schema CriticOutput.",
    ]
    return "\n".join(parts)


def _dimension_to_dict(dim: Any) -> dict[str, Any]:
    """Convert a DimensionScore (Pydantic or SimpleNamespace shim) to dict.

    Real critic: dim is a `CriticOutput.voice_match` -> `DimensionScore`
    Pydantic instance; has `.model_dump()`.
    Test critic: dim is a `SimpleNamespace` built by conftest's recursive
    helper; has `.score` and `.rationale` attributes but no `.model_dump()`.

    Both code paths land in the same dict shape: {score, rationale}.
    """
    if hasattr(dim, "model_dump"):
        return dim.model_dump()
    return {"score": dim.score, "rationale": dim.rationale}


def score_draft(
    draft: DraftReport,
    *,
    situacao: dict[str, Any],
    anti_patterns: AntiPatterns,
    now: datetime,
    llm_client: Any | None = None,
) -> ScoreReport:
    """Score a single draft via regex gate + LLM rubric.

    Args:
        draft: the DraftReport to score.
        situacao: dict of situacao.json (we read `top_k_posts` for few-shot).
        anti_patterns: pre-loaded `AntiPatterns` (caller loads once per CLI run).
        now: TZ-aware datetime for scored_at (testability — injected by CLI).
        llm_client: Anthropic instance for tests; None -> default via cached_message.

    Returns:
        ScoreReport with anti_pattern_pass = (regex_hooks AND regex_vocab AND
        llm_struct), 4 informational scores, and merged edit_notes.

    Raises:
        ValidationError (Pydantic) if LLM JSON doesn't match CriticOutput shape;
        SDK exceptions propagate (caller marks stage failed).
    """
    # 1. Deterministic regex gate (D-2b-05 regex half)
    regex = check_anti_patterns(draft.body, anti_patterns)

    # 2. LLM rubric via messages.parse (D-2b-05 LLM half)
    top_k = situacao.get("top_k_posts", []) or []
    few_shot = render_few_shot(top_k)
    few_shot_md = few_shot if few_shot else None

    parsed, _usage = cached_message(
        stage="critic",
        system_md=_load_prompt(),
        few_shot_md=few_shot_md,
        anti_patterns_md=_load_anti_patterns_md(),
        user_prompt=_build_user_prompt(draft),
        schema=CriticOutput,
        max_tokens=2048,
        client=llm_client,
    )

    # 3. Combine regex + LLM (CRIT-04 D-2b-05)
    llm_struct_pass = bool(parsed.anti_pattern_breakdown.llm_struct_pass)
    llm_struct_rationale = str(parsed.anti_pattern_breakdown.llm_struct_rationale)

    final_anti_pattern_pass = (
        regex["regex_hooks_pass"]
        and regex["regex_vocab_pass"]
        and llm_struct_pass
    )

    breakdown = {
        "regex_hooks_pass": regex["regex_hooks_pass"],
        "regex_vocab_pass": regex["regex_vocab_pass"],
        "llm_struct_pass": llm_struct_pass,
        "llm_struct_rationale": llm_struct_rationale,
    }

    scores_informativos: dict[str, dict] = {
        "voice_match": _dimension_to_dict(parsed.voice_match),
        "hook_strength": _dimension_to_dict(parsed.hook_strength),
        "specificity": _dimension_to_dict(parsed.specificity),
        "predicted_engagement": _dimension_to_dict(parsed.predicted_engagement),
    }

    needs_revision = bool(parsed.needs_revision) or (not final_anti_pattern_pass)

    # Merge edit_notes: LLM's list + regex-driven notes if regex failed (so
    # the rewriter knows hooks/vocab need fixing even if LLM passed struct).
    llm_notes = list(parsed.edit_notes) if parsed.edit_notes is not None else []
    extra_notes: list[str] = []
    if not regex["regex_hooks_pass"]:
        extra_notes.append(
            "Hook proibido detectado por regex: reescrever as primeiras 2 linhas."
        )
    if not regex["regex_vocab_pass"]:
        extra_notes.append(
            "Vocabulario saturado detectado por regex: substituir termos batidos por linguagem especifica."
        )
    edit_notes = tuple(extra_notes + llm_notes)

    return ScoreReport(
        draft_id=draft.draft_id,
        iteration=draft.iteration,
        scored_at=now.isoformat(),
        anti_pattern_pass=final_anti_pattern_pass,
        anti_pattern_breakdown=breakdown,
        scores_informativos=scores_informativos,
        needs_revision=needs_revision,
        edit_notes=edit_notes,
        status="scored",
    )


def write_score(score: ScoreReport, out_path: Path) -> None:
    """Write the ScoreReport atomically to `scores/v0N.json` (CRIT-05).

    Uses `write_json_atomic` (Plan P1 helper) — fsync + os.replace, no .tmp
    residue on disk.
    """
    payload = asdict(score)
    # asdict converts tuple to list for edit_notes — that's the JSON shape we want.
    out_path.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(out_path, payload)
