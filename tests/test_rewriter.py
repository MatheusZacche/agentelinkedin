"""Tests for app/rewriter/* — rewrite_draft + rewrite_until_pass loop + CLI.

Covers:
  - REFI-01: rewrite_draft consumes edit_notes + parent body
  - REFI-02: MAX_ITERATIONS=3 hard cap (Pitfall 3 invariant)
  - REFI-03: loop terminates on (anti_pattern_pass=True AND not needs_revision)
  - D-2b-09: copy_to_latest after success (CLI)
  - D-2b-10: defer guard exits 5 (CLI)
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import anthropic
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


# ===========================================================================
# CLI e2e tests (app/rewriter/__main__.py) — REFI-01..03 end-to-end + D-2b-09/10
# ===========================================================================

from app.rewriter import __main__ as rewriter_main  # noqa: E402


def _seed_run_with_drafts_and_scores(
    tmp_path: Path,
    *,
    failing_draft_ids: list[str],
    deferred: bool = False,
) -> dict:
    """Seed tmp_path with run.json + strategy.md + 5 drafts + 5 scores + situacao.

    Drafts in `failing_draft_ids` get scores with anti_pattern_pass=False AND
    needs_revision=True (so rewriter MUST iterate). All others get a passing
    score (anti_pattern_pass=True AND needs_revision=False), so rewriter
    SKIPS them via REFI-03 fast path.

    Returns dict of paths the test can use.
    """
    run_dir = tmp_path / "data" / "runs" / "2026-05-18-carreira"
    drafts_dir = run_dir / "drafts"
    scores_dir = run_dir / "scores"
    drafts_dir.mkdir(parents=True)
    scores_dir.mkdir(parents=True)

    # strategy.md
    (run_dir / "strategy.md").write_text(
        "---\npilar: carreira\nangulo: foo\nframework: BAB\nformato: text\n"
        "hook_type: numero_especifico\nslug: 2026-05-18-carreira-foo\n"
        "---\n\nRationale do strategy.\n",
        encoding="utf-8",
    )

    # 5 drafts (clean bodies — no regex hits) + 5 scores
    for i in range(1, 6):
        draft_id = f"v0{i}"
        draft_md = (
            f"---\ndraft_id: {draft_id}\nangle: angulo-{i}\nframework: BAB\n"
            f"hook_type: numero_especifico\npredicted_score: 0.7\n"
            f"created_at: 2026-05-18T10:00:00-03:00\niteration: 0\n"
            f"parent_draft: null\n---\n\n"
            f"Entreguei {i} dashboards essa semana.\n\nResto do post {draft_id}.\n"
        )
        (drafts_dir / f"{draft_id}.md").write_text(draft_md, encoding="utf-8")

        # Score: failing if listed; passing otherwise
        is_failing = draft_id in failing_draft_ids
        score_payload = {
            "draft_id": draft_id,
            "iteration": 0,
            "scored_at": "2026-05-18T10:02:00-03:00",
            "anti_pattern_pass": (not is_failing),
            "anti_pattern_breakdown": {
                "regex_hooks_pass": (not is_failing),
                "regex_vocab_pass": (not is_failing),
                "llm_struct_pass": (not is_failing),
                "llm_struct_rationale": (
                    "needs fixes" if is_failing else "ok"
                ),
            },
            "scores_informativos": {
                "voice_match": {"score": 0.5, "rationale": "ok"},
                "hook_strength": {"score": 0.6, "rationale": "ok"},
                "specificity": {"score": 0.55, "rationale": "ok"},
                "predicted_engagement": {"score": 0.5, "rationale": "ok"},
            },
            "needs_revision": is_failing,
            "edit_notes": (
                [
                    "Substituir frase generica por observacao especifica.",
                    "Adicionar nome de ferramenta concreta.",
                ]
                if is_failing
                else []
            ),
            "status": "scored",
        }
        (scores_dir / f"{draft_id}.json").write_text(
            json.dumps(score_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    # run.json manifest
    status = "deferred" if deferred else "reviewing"
    manifest = {
        "slug": "2026-05-18-carreira-foo",
        "pilar": "carreira",
        "angulo": "foo",
        "framework": "BAB",
        "formato": "text",
        "status": status,
        "created_at": "2026-05-18T10:00:00-03:00",
        "updated_at": "2026-05-18T10:00:00-03:00",
        "stages": {
            "strategist": {"status": "ok", "completed_at": "2026-05-18T10:00:00-03:00"},
            "copywriter": {"status": "ok", "completed_at": "2026-05-18T10:01:00-03:00"},
            "critic": {"status": "ok", "completed_at": "2026-05-18T10:02:00-03:00"},
            "rewriter": {"status": "pending"},
            "presenter": {"status": "pending"},
        },
    }
    if deferred:
        manifest["defer_reason"] = "test_defer"
        manifest["next_ideal_date"] = "2026-05-20"

    (run_dir / "run.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # situacao.json
    situacao_path = tmp_path / "data" / "situacao-latest.json"
    situacao_path.parent.mkdir(parents=True, exist_ok=True)
    situacao_path.write_text(
        json.dumps(
            {
                "top_k_posts": [
                    {"text": "Post 1", "engagement_rate": 4.0},
                    {"text": "Post 2", "engagement_rate": 3.0},
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    # anti_patterns.md
    ap_local = tmp_path / "templates" / "anti_patterns.md"
    ap_local.parent.mkdir(parents=True, exist_ok=True)
    ap_local.write_text(CANONICAL_AP_TEXT, encoding="utf-8")

    return {
        "run_dir": run_dir,
        "drafts_dir": drafts_dir,
        "scores_dir": scores_dir,
        "situacao_path": situacao_path,
        "output_root": tmp_path / "data",
        "ap_path": ap_local,
    }


def _cli_argv(seeded: dict) -> list[str]:
    """Compose argv list from a seeded dict (DRY across CLI tests)."""
    return [
        "--run",
        str(seeded["run_dir"]),
        "--situacao",
        str(seeded["situacao_path"]),
        "--output-root",
        str(seeded["output_root"]),
        "--anti-patterns",
        str(seeded["ap_path"]),
    ]


def test_main_processes_all_drafts_needing_revision(
    tmp_path: Path, mock_anthropic_client, monkeypatch
) -> None:
    """3 of 5 scores flagged needs_revision -> rewriter rewrites those 3 only.

    Queue per failing draft (3 drafts): rewriter_fixed + critic_pass_after_rewrite.
    Each draft converges in iter 1, so we queue 6 fixtures total (3 pairs).
    """
    monkeypatch.chdir(tmp_path)
    seeded = _seed_run_with_drafts_and_scores(
        tmp_path, failing_draft_ids=["v01", "v03", "v05"]
    )

    # Per failing draft: 1 rewrite call + 1 critic call (iter 1 passes).
    # Drafts processed in sorted order (v01..v05); passing ones (v02, v04) skip.
    mock_anthropic_client.messages.set_next_queue(
        [
            "rewriter_fixed",          # v01 rewrite
            "critic_pass_after_rewrite",  # v01 score
            "rewriter_fixed",          # v03 rewrite
            "critic_pass_after_rewrite",  # v03 score
            "rewriter_fixed",          # v05 rewrite
            "critic_pass_after_rewrite",  # v05 score
        ]
    )

    rc = rewriter_main.main(_cli_argv(seeded))

    assert rc == 0
    # 3 rewrite files written (only for failing drafts)
    assert (seeded["drafts_dir"] / "v01-r1.md").exists()
    assert (seeded["drafts_dir"] / "v03-r1.md").exists()
    assert (seeded["drafts_dir"] / "v05-r1.md").exists()
    # No rewrites for passing drafts
    assert not (seeded["drafts_dir"] / "v02-r1.md").exists()
    assert not (seeded["drafts_dir"] / "v04-r1.md").exists()
    # Manifest reflects rewritten_count=3
    manifest = json.loads((seeded["run_dir"] / "run.json").read_text(encoding="utf-8"))
    assert manifest["stages"]["rewriter"]["rewritten_count"] == 3


def test_main_skips_drafts_already_passing(
    tmp_path: Path, mock_anthropic_client, monkeypatch
) -> None:
    """All 5 scores passing -> 0 LLM calls, 0 rewrite files, rewritten_count=0."""
    monkeypatch.chdir(tmp_path)
    seeded = _seed_run_with_drafts_and_scores(tmp_path, failing_draft_ids=[])

    rc = rewriter_main.main(_cli_argv(seeded))

    assert rc == 0
    # No rewrite files
    assert list(seeded["drafts_dir"].glob("*-r*.md")) == []
    # Zero LLM calls
    assert mock_anthropic_client.messages._call_log == []
    # Manifest counts
    manifest = json.loads((seeded["run_dir"] / "run.json").read_text(encoding="utf-8"))
    assert manifest["stages"]["rewriter"]["rewritten_count"] == 0


def test_main_updates_run_json_stages_rewriter(
    tmp_path: Path, mock_anthropic_client, monkeypatch
) -> None:
    """manifest.stages.rewriter contract: status, rewritten_count, iterations_done, completed_at."""
    monkeypatch.chdir(tmp_path)
    seeded = _seed_run_with_drafts_and_scores(
        tmp_path, failing_draft_ids=["v02"]
    )

    # v02 fails -> iter 1 passes
    mock_anthropic_client.messages.set_next_queue(
        ["rewriter_fixed", "critic_pass_after_rewrite"]
    )

    rewriter_main.main(_cli_argv(seeded))

    manifest = json.loads((seeded["run_dir"] / "run.json").read_text(encoding="utf-8"))
    rw = manifest["stages"]["rewriter"]
    assert rw["status"] == "ok"
    assert rw["rewritten_count"] == 1
    assert rw["rejected_final_count"] == 0
    assert rw["iterations_done"] == 1  # 1 iter on v02
    assert "completed_at" in rw


def test_main_marks_drafts_rejected_final_after_3_iters(
    tmp_path: Path, mock_anthropic_client, monkeypatch
) -> None:
    """REFI-02: all 3 iters fail -> v01-r3.json has status='rejected_final'.

    Single failing draft (v01). 6 fixtures in queue alternating
    rewriter+critic_needs_revision for 3 iters.
    """
    monkeypatch.chdir(tmp_path)
    seeded = _seed_run_with_drafts_and_scores(
        tmp_path, failing_draft_ids=["v01"]
    )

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

    rc = rewriter_main.main(_cli_argv(seeded))

    assert rc == 0
    # 3 rewrite files exist, no -r4
    assert (seeded["drafts_dir"] / "v01-r1.md").exists()
    assert (seeded["drafts_dir"] / "v01-r2.md").exists()
    assert (seeded["drafts_dir"] / "v01-r3.md").exists()
    assert not (seeded["drafts_dir"] / "v01-r4.md").exists()
    # Final score marked rejected_final
    final_score = json.loads(
        (seeded["scores_dir"] / "v01-r3.json").read_text(encoding="utf-8")
    )
    assert final_score["status"] == "rejected_final"
    # Manifest rejected_final_count=1
    manifest = json.loads((seeded["run_dir"] / "run.json").read_text(encoding="utf-8"))
    assert manifest["stages"]["rewriter"]["rejected_final_count"] == 1


def test_main_copies_run_dir_to_latest_after_success(
    tmp_path: Path, mock_anthropic_client, monkeypatch
) -> None:
    """D-2b-09: data/runs/latest/drafts/v01-r1.md exists after main."""
    monkeypatch.chdir(tmp_path)
    seeded = _seed_run_with_drafts_and_scores(
        tmp_path, failing_draft_ids=["v01"]
    )
    mock_anthropic_client.messages.set_next_queue(
        ["rewriter_fixed", "critic_pass_after_rewrite"]
    )

    rewriter_main.main(_cli_argv(seeded))

    latest = seeded["output_root"] / "runs" / "latest"
    assert (latest / "drafts" / "v01-r1.md").exists()
    assert (latest / "scores" / "v01-r1.json").exists()


def test_main_exits_5_when_run_json_status_is_deferred(
    tmp_path: Path, mock_anthropic_client, monkeypatch, capsys
) -> None:
    """D-2b-10: status='deferred' -> exit 5 + skipped reason + no LLM calls."""
    monkeypatch.chdir(tmp_path)
    seeded = _seed_run_with_drafts_and_scores(
        tmp_path, failing_draft_ids=["v01"], deferred=True
    )

    rc = rewriter_main.main(_cli_argv(seeded))

    assert rc == 5
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["status"] == "skipped"
    assert payload["reason"] == "strategist_deferred"
    # No LLM calls when defer guard trips
    assert mock_anthropic_client.messages._call_log == []


def test_main_exits_5_when_no_scores_present(
    tmp_path: Path, mock_anthropic_client, monkeypatch
) -> None:
    """No scores/v*.json -> exit 5 with reason=no_scores."""
    monkeypatch.chdir(tmp_path)
    run_dir = tmp_path / "data" / "runs" / "empty"
    drafts_dir = run_dir / "drafts"
    scores_dir = run_dir / "scores"
    drafts_dir.mkdir(parents=True)
    scores_dir.mkdir(parents=True)
    # Minimal manifest + situacao + ap
    (run_dir / "run.json").write_text(
        json.dumps({"slug": "empty", "status": "reviewing", "stages": {}}),
        encoding="utf-8",
    )
    situacao_path = tmp_path / "data" / "situacao-latest.json"
    situacao_path.parent.mkdir(parents=True, exist_ok=True)
    situacao_path.write_text(json.dumps({"top_k_posts": []}), encoding="utf-8")
    ap_local = tmp_path / "templates" / "anti_patterns.md"
    ap_local.parent.mkdir(parents=True, exist_ok=True)
    ap_local.write_text(CANONICAL_AP_TEXT, encoding="utf-8")

    rc = rewriter_main.main(
        [
            "--run",
            str(run_dir),
            "--situacao",
            str(situacao_path),
            "--output-root",
            str(tmp_path / "data"),
            "--anti-patterns",
            str(ap_local),
        ]
    )

    assert rc == 5


def test_main_exits_5_when_run_dir_missing(
    tmp_path: Path, mock_anthropic_client, monkeypatch
) -> None:
    """run_dir doesn't exist -> exit 5."""
    monkeypatch.chdir(tmp_path)
    nonexistent = tmp_path / "data" / "runs" / "ghost"
    situacao_path = tmp_path / "data" / "situacao-latest.json"
    situacao_path.parent.mkdir(parents=True, exist_ok=True)
    situacao_path.write_text(json.dumps({}), encoding="utf-8")
    ap_local = tmp_path / "templates" / "anti_patterns.md"
    ap_local.parent.mkdir(parents=True, exist_ok=True)
    ap_local.write_text(
        "## Hooks proibidos\n- x\n\n## Estruturas proibidas\n- y\n\n## Vocabulario saturado\n- z\n",
        encoding="utf-8",
    )

    rc = rewriter_main.main(
        [
            "--run",
            str(nonexistent),
            "--situacao",
            str(situacao_path),
            "--output-root",
            str(tmp_path / "data"),
            "--anti-patterns",
            str(ap_local),
        ]
    )

    assert rc == 5


def test_main_handles_llm_failure_returns_1(
    tmp_path: Path, mock_anthropic_client, monkeypatch
) -> None:
    """LLM raises during rewrite_until_pass -> exit 1 + manifest stage=failed."""
    monkeypatch.chdir(tmp_path)
    seeded = _seed_run_with_drafts_and_scores(
        tmp_path, failing_draft_ids=["v01"]
    )

    # Intercept rewrite_until_pass and raise APIConnectionError on first call
    def boom(*args, **kwargs):
        raise anthropic.APIConnectionError(request=None)

    monkeypatch.setattr(rewriter_main, "rewrite_until_pass", boom)

    rc = rewriter_main.main(_cli_argv(seeded))

    assert rc == 1
    # Manifest marked failed
    manifest = json.loads((seeded["run_dir"] / "run.json").read_text(encoding="utf-8"))
    assert manifest["stages"]["rewriter"]["status"] == "failed"


def test_main_argparse_invalid_arg_returns_2(
    tmp_path: Path, mock_anthropic_client, monkeypatch
) -> None:
    """argparse rejects unknown flag -> SystemExit code=2 (default)."""
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as exc:
        rewriter_main.main(["--unknown-arg"])
    assert exc.value.code == 2


def test_main_print_json_summarizes_outcome(
    tmp_path: Path, mock_anthropic_client, monkeypatch, capsys
) -> None:
    """capsys payload has rewritten_count + rejected_final_count + total_iterations."""
    monkeypatch.chdir(tmp_path)
    seeded = _seed_run_with_drafts_and_scores(
        tmp_path, failing_draft_ids=["v02"]
    )
    mock_anthropic_client.messages.set_next_queue(
        ["rewriter_fixed", "critic_pass_after_rewrite"]
    )

    rewriter_main.main(_cli_argv(seeded))

    out = capsys.readouterr().out
    # print_json emits pretty-indented JSON; loads the whole stdout payload.
    payload = json.loads(out)
    assert payload["status"] == "ok"
    assert payload["rewritten_count"] == 1
    assert "rejected_final_count" in payload
    assert "total_iterations" in payload
    assert payload["total_iterations"] >= 1
