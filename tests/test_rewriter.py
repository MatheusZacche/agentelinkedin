"""Tests for app/rewriter/* — rewrite_draft + rewrite_until_pass loop.

Covers:
  - REFI-01: rewrite_draft consumes edit_notes + parent body
  - REFI-02: MAX_ITERATIONS=3 hard cap (Pitfall 3 invariant)
  - REFI-03: loop terminates on (anti_pattern_pass=True AND not needs_revision)
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from app.copywriter.generation import DraftReport
from app.critic.anti_patterns import load_anti_patterns
from app.critic.critic import ScoreReport, score_draft, write_score
from app.copywriter.draft_writer import write_draft
from app.rewriter import loop as loop_mod
from app.rewriter.loop import MAX_ITERATIONS, _should_continue, rewrite_until_pass
from app.rewriter.rewriter import rewrite_draft, _compute_next_id


TZ_BR = ZoneInfo("America/Sao_Paulo")
NOW = datetime(2026, 5, 18, 10, 0, tzinfo=TZ_BR)

FIXTURES_DIR = Path(__file__).parent / "fixtures"
MINIMAL_AP = FIXTURES_DIR / "anti_patterns_minimal.md"
_REPO_ROOT = Path(__file__).parent.parent.resolve()
CANONICAL_AP = _REPO_ROOT / "templates" / "anti_patterns.md"
CANONICAL_AP_TEXT = CANONICAL_AP.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_draft(
    *,
    draft_id: str = "v01",
    iteration: int = 0,
    body: str = "Linha 1 generica\n\nResto do post v01 sobre BI.",
) -> DraftReport:
    return DraftReport(
        draft_id=draft_id,
        angle="angulo original",
        framework="BAB",
        hook_type="numero_especifico",
        predicted_score=0.6,
        created_at=NOW.isoformat(),
        iteration=iteration,
        parent_draft=None if iteration == 0 else draft_id.rsplit("-", 1)[0],
        body=body,
    )


def _make_score(
    *,
    draft_id: str = "v01",
    iteration: int = 0,
    anti_pattern_pass: bool = False,
    needs_revision: bool = True,
    edit_notes: tuple[str, ...] = (
        "Substituir 'isso me fez refletir' por observacao especifica.",
        "Adicionar nome de ferramenta concreta.",
    ),
    status: str = "scored",
) -> ScoreReport:
    return ScoreReport(
        draft_id=draft_id,
        iteration=iteration,
        scored_at=NOW.isoformat(),
        anti_pattern_pass=anti_pattern_pass,
        anti_pattern_breakdown={
            "regex_hooks_pass": anti_pattern_pass,
            "regex_vocab_pass": anti_pattern_pass,
            "llm_struct_pass": anti_pattern_pass,
            "llm_struct_rationale": "ok" if anti_pattern_pass else "needs fixes",
        },
        scores_informativos={
            "voice_match": {"score": 0.5, "rationale": "borderline"},
            "hook_strength": {"score": 0.6, "rationale": "ok hook"},
            "specificity": {"score": 0.55, "rationale": "ok"},
            "predicted_engagement": {"score": 0.5, "rationale": "ok"},
        },
        needs_revision=needs_revision,
        edit_notes=edit_notes,
        status=status,
    )


def _situacao_with_top_k() -> dict:
    return {"top_k_posts": [{"text": "Post passado", "engagement_rate": 4.0}]}


# ===========================================================================
# _compute_next_id helper tests
# ===========================================================================


def test_compute_next_id_v01_to_v01_r1() -> None:
    assert _compute_next_id("v01") == "v01-r1"


def test_compute_next_id_v01_r1_to_v01_r2() -> None:
    assert _compute_next_id("v01-r1") == "v01-r2"


def test_compute_next_id_v05_r2_to_v05_r3() -> None:
    assert _compute_next_id("v05-r2") == "v05-r3"


# ===========================================================================
# rewrite_draft tests (REFI-01 + REFI-02 boundary)
# ===========================================================================


def test_rewrite_draft_makes_one_llm_call(mock_anthropic_client) -> None:
    """REFI-01 plumbing: a single LLM call per rewrite_draft."""
    mock_anthropic_client.messages.set_next("rewriter_fixed")
    draft = _make_draft()
    score = _make_score()

    rewrite_draft(draft, score, strategy={}, situacao=_situacao_with_top_k(), now=NOW)

    log = mock_anthropic_client.messages._call_log
    assert len(log) == 1
    assert log[0]["method"] == "create"


def test_rewrite_draft_passes_edit_notes_in_user_prompt(mock_anthropic_client) -> None:
    """REFI-01: every edit_note string appears in user_prompt verbatim."""
    mock_anthropic_client.messages.set_next("rewriter_fixed")
    notes = (
        "Substituir 'isso me fez refletir' por observacao especifica.",
        "Adicionar nome de ferramenta concreta (Power BI ou dbt).",
    )
    draft = _make_draft()
    score = _make_score(edit_notes=notes)

    rewrite_draft(draft, score, strategy={}, situacao=_situacao_with_top_k(), now=NOW)

    log = mock_anthropic_client.messages._call_log
    user_prompt = log[0]["kwargs"]["messages"][0]["content"]
    for note in notes:
        assert note in user_prompt


def test_rewrite_draft_passes_original_draft_body_in_user_prompt(
    mock_anthropic_client,
) -> None:
    """User prompt contains the parent draft.body verbatim."""
    mock_anthropic_client.messages.set_next("rewriter_fixed")
    body = "Linha 1 unica\n\nCorpo unico com 8 dashboards na Mobilli."
    draft = _make_draft(body=body)
    score = _make_score()

    rewrite_draft(draft, score, strategy={}, situacao=_situacao_with_top_k(), now=NOW)

    log = mock_anthropic_client.messages._call_log
    user_prompt = log[0]["kwargs"]["messages"][0]["content"]
    assert body in user_prompt


def test_rewrite_draft_assigns_iteration_plus_one(mock_anthropic_client) -> None:
    """iter 0 -> iter 1; iter 1 -> iter 2."""
    mock_anthropic_client.messages.set_next("rewriter_fixed")
    d0 = _make_draft(iteration=0)
    s0 = _make_score()
    out1 = rewrite_draft(
        d0, s0, strategy={}, situacao=_situacao_with_top_k(), now=NOW
    )
    assert out1.iteration == 1

    mock_anthropic_client.messages.set_next("rewriter_attempt_2")
    d1 = _make_draft(iteration=1, draft_id="v01-r1")
    s1 = _make_score(draft_id="v01-r1", iteration=1)
    out2 = rewrite_draft(
        d1, s1, strategy={}, situacao=_situacao_with_top_k(), now=NOW
    )
    assert out2.iteration == 2


def test_rewrite_draft_assigns_parent_draft_id(mock_anthropic_client) -> None:
    """v01 -> v01-r1 with parent=v01; v01-r1 -> v01-r2 with parent=v01-r1."""
    mock_anthropic_client.messages.set_next("rewriter_fixed")
    d0 = _make_draft(draft_id="v01")
    s0 = _make_score(draft_id="v01")
    out1 = rewrite_draft(
        d0, s0, strategy={}, situacao=_situacao_with_top_k(), now=NOW
    )
    assert out1.draft_id == "v01-r1"
    assert out1.parent_draft == "v01"

    mock_anthropic_client.messages.set_next("rewriter_attempt_2")
    d1 = _make_draft(draft_id="v01-r1", iteration=1)
    s1 = _make_score(draft_id="v01-r1", iteration=1)
    out2 = rewrite_draft(
        d1, s1, strategy={}, situacao=_situacao_with_top_k(), now=NOW
    )
    assert out2.draft_id == "v01-r2"
    assert out2.parent_draft == "v01-r1"


def test_rewrite_draft_caps_iteration_at_3(mock_anthropic_client) -> None:
    """REFI-02 boundary defensive check: iter=3 -> ValueError."""
    mock_anthropic_client.messages.set_next("rewriter_fixed")
    d3 = _make_draft(draft_id="v01-r3", iteration=3)
    s3 = _make_score(draft_id="v01-r3", iteration=3)

    with pytest.raises(ValueError, match="iteration limit"):
        rewrite_draft(
            d3, s3, strategy={}, situacao=_situacao_with_top_k(), now=NOW
        )


def test_rewrite_draft_uses_charter_in_system_prompt(mock_anthropic_client) -> None:
    """prompts/rewriter.md contains 5 charter traits."""
    mock_anthropic_client.messages.set_next("rewriter_fixed")
    draft = _make_draft()
    score = _make_score()

    rewrite_draft(draft, score, strategy={}, situacao=_situacao_with_top_k(), now=NOW)

    log = mock_anthropic_client.messages._call_log
    system_blocks = log[0]["kwargs"]["system"]
    system_text = system_blocks[0]["text"]
    # Charter heading + 5 traits headers
    assert "Charter" in system_text
    # Check at least 4 of the 5 expected trait keywords surface
    matches = sum(
        1
        for k in ("Honesto", "Pode recusar", "raciocinio", "Pessimista", "sobrio")
        if k in system_text
    )
    assert matches >= 4


# ===========================================================================
# rewrite_until_pass loop tests (REFI-02 + REFI-03 + Pitfall 3)
# ===========================================================================


def test_max_iterations_constant_is_3() -> None:
    """REFI-02 explicit: MAX_ITERATIONS == 3."""
    assert MAX_ITERATIONS == 3


def test_should_continue_passes_when_anti_ok_and_no_revision_needed() -> None:
    """Conjunction: anti_pattern_pass=True AND needs_revision=False -> stop."""
    passing = _make_score(anti_pattern_pass=True, needs_revision=False)
    assert _should_continue(passing) is False


def test_should_continue_continues_when_anti_ok_but_revision_needed() -> None:
    """anti_pattern_pass=True BUT needs_revision=True -> loop continues (REFI-03 conjunction)."""
    partial = _make_score(anti_pattern_pass=True, needs_revision=True)
    assert _should_continue(partial) is True


def test_loop_terminates_on_first_pass(tmp_path: Path, mock_anthropic_client) -> None:
    """REFI-03 fast path: original already passing -> return immediately, 0 LLM calls."""
    ap = load_anti_patterns(MINIMAL_AP)
    draft = _make_draft()
    passing_score = _make_score(anti_pattern_pass=True, needs_revision=False)

    run_dir = tmp_path / "run"
    (run_dir / "drafts").mkdir(parents=True)
    (run_dir / "scores").mkdir(parents=True)

    final_draft, final_score = rewrite_until_pass(
        draft,
        passing_score,
        run_dir=run_dir,
        strategy={},
        situacao=_situacao_with_top_k(),
        anti_patterns=ap,
        now=NOW,
    )

    assert final_draft is draft
    assert final_score is passing_score
    assert mock_anthropic_client.messages._call_log == []


def test_loop_writes_v01_r1_when_first_iter_passes(
    tmp_path: Path, mock_anthropic_client
) -> None:
    """Failing original -> iter 1 produces v01-r1 + passing score."""
    ap = load_anti_patterns(MINIMAL_AP)
    draft = _make_draft()
    failing_score = _make_score(anti_pattern_pass=False, needs_revision=True)

    run_dir = tmp_path / "run"
    (run_dir / "drafts").mkdir(parents=True)
    (run_dir / "scores").mkdir(parents=True)

    # Queue: rewriter_fixed (rewrite) -> critic_pass_after_rewrite (score)
    mock_anthropic_client.messages.set_next_queue(
        ["rewriter_fixed", "critic_pass_after_rewrite"]
    )

    final_draft, final_score = rewrite_until_pass(
        draft,
        failing_score,
        run_dir=run_dir,
        strategy={},
        situacao=_situacao_with_top_k(),
        anti_patterns=ap,
        now=NOW,
    )

    assert (run_dir / "drafts" / "v01-r1.md").exists()
    assert (run_dir / "scores" / "v01-r1.json").exists()
    assert final_score.anti_pattern_pass is True
    assert final_score.needs_revision is False
    assert final_score.status == "scored"


def test_loop_runs_3_iterations_and_marks_rejected_final(
    tmp_path: Path, mock_anthropic_client
) -> None:
    """REFI-02 invariant: all 3 iters fail -> status='rejected_final'.

    Queue 6 responses (alternating rewriter + critic_needs_revision for 3 iters).
    Note: critic_needs_revision has llm_struct_pass=true, so the regex_hits on
    the original failing draft are propagated through rewrites — but the
    rewriter fixtures generate clean bodies, so regex_pass=True. Thus the
    final anti_pattern_pass depends on llm_struct + regex; the fixture says
    llm_struct=true and the rewrite bodies are regex-clean, so anti_pattern_pass=True
    but needs_revision=True (voice_match.score=0.45). Loop continues because
    REFI-03 requires BOTH conditions.
    """
    ap = load_anti_patterns(MINIMAL_AP)
    draft = _make_draft()
    failing_score = _make_score(anti_pattern_pass=False, needs_revision=True)

    run_dir = tmp_path / "run"
    (run_dir / "drafts").mkdir(parents=True)
    (run_dir / "scores").mkdir(parents=True)

    # Alternating queue: rewrite, score, rewrite, score, rewrite, score
    mock_anthropic_client.messages.set_next_queue(
        [
            "rewriter_fixed",
            "critic_needs_revision",
            "rewriter_attempt_2",
            "critic_needs_revision",
            "rewriter_attempt_3",
            "critic_needs_revision",
        ]
    )

    final_draft, final_score = rewrite_until_pass(
        draft,
        failing_score,
        run_dir=run_dir,
        strategy={},
        situacao=_situacao_with_top_k(),
        anti_patterns=ap,
        now=NOW,
    )

    # All 3 rewrite files exist
    assert (run_dir / "drafts" / "v01-r1.md").exists()
    assert (run_dir / "drafts" / "v01-r2.md").exists()
    assert (run_dir / "drafts" / "v01-r3.md").exists()
    # Final score marked rejected
    assert final_score.status == "rejected_final"
    final_score_disk = json.loads(
        (run_dir / "scores" / "v01-r3.json").read_text(encoding="utf-8")
    )
    assert final_score_disk["status"] == "rejected_final"


def test_loop_does_not_create_v01_r4(tmp_path: Path, mock_anthropic_client) -> None:
    """Pitfall 3 invariant: no v01-r4.md exists after 3-iter exhaustion."""
    ap = load_anti_patterns(MINIMAL_AP)
    draft = _make_draft()
    failing_score = _make_score(anti_pattern_pass=False, needs_revision=True)

    run_dir = tmp_path / "run"
    (run_dir / "drafts").mkdir(parents=True)
    (run_dir / "scores").mkdir(parents=True)

    mock_anthropic_client.messages.set_next_queue(
        [
            "rewriter_fixed",
            "critic_needs_revision",
            "rewriter_attempt_2",
            "critic_needs_revision",
            "rewriter_attempt_3",
            "critic_needs_revision",
        ]
    )

    rewrite_until_pass(
        draft,
        failing_score,
        run_dir=run_dir,
        strategy={},
        situacao=_situacao_with_top_k(),
        anti_patterns=ap,
        now=NOW,
    )

    # The invariant
    assert not (run_dir / "drafts" / "v01-r4.md").exists()
    assert not (run_dir / "scores" / "v01-r4.json").exists()


def test_loop_terminates_on_second_iter_pass(
    tmp_path: Path, mock_anthropic_client
) -> None:
    """REFI-03: iter 1 fails, iter 2 passes -> v01-r2 final, no v01-r3."""
    ap = load_anti_patterns(MINIMAL_AP)
    draft = _make_draft()
    failing_score = _make_score(anti_pattern_pass=False, needs_revision=True)

    run_dir = tmp_path / "run"
    (run_dir / "drafts").mkdir(parents=True)
    (run_dir / "scores").mkdir(parents=True)

    # iter 1: rewrite + critic_needs_revision (still fails)
    # iter 2: rewrite + critic_pass_after_rewrite (passes)
    mock_anthropic_client.messages.set_next_queue(
        [
            "rewriter_fixed",
            "critic_needs_revision",
            "rewriter_attempt_2",
            "critic_pass_after_rewrite",
        ]
    )

    final_draft, final_score = rewrite_until_pass(
        draft,
        failing_score,
        run_dir=run_dir,
        strategy={},
        situacao=_situacao_with_top_k(),
        anti_patterns=ap,
        now=NOW,
    )

    assert (run_dir / "drafts" / "v01-r1.md").exists()
    assert (run_dir / "drafts" / "v01-r2.md").exists()
    assert not (run_dir / "drafts" / "v01-r3.md").exists()
    assert final_score.status == "scored"
    assert final_score.anti_pattern_pass is True
    assert final_score.needs_revision is False


def test_loop_writes_atomic_per_iteration(
    tmp_path: Path, mock_anthropic_client
) -> None:
    """No .tmp residue after each iteration's draft/score write."""
    ap = load_anti_patterns(MINIMAL_AP)
    draft = _make_draft()
    failing_score = _make_score(anti_pattern_pass=False, needs_revision=True)

    run_dir = tmp_path / "run"
    (run_dir / "drafts").mkdir(parents=True)
    (run_dir / "scores").mkdir(parents=True)

    mock_anthropic_client.messages.set_next_queue(
        ["rewriter_fixed", "critic_pass_after_rewrite"]
    )

    rewrite_until_pass(
        draft,
        failing_score,
        run_dir=run_dir,
        strategy={},
        situacao=_situacao_with_top_k(),
        anti_patterns=ap,
        now=NOW,
    )

    assert not list((run_dir / "drafts").glob("*.tmp"))
    assert not list((run_dir / "scores").glob("*.tmp"))
