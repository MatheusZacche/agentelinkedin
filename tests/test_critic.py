"""Tests for app/critic/* — schema, anti_pattern hybrid, score_draft, write_score, CLI.

Covers REQ:
  - CRIT-01: 5 dimensions emitted per draft
  - CRIT-02: voice_match LLM-based (no embeddings)
  - CRIT-03: hook_strength judges first 2 lines
  - CRIT-04: anti_pattern_pass = regex AND llm_struct (D-2b-05)
  - CRIT-05: scores/v0N.json with breakdown + edit_notes
  - D-2b-10: defer guard exits 5
  - D-2b-09: copy_to_latest after success
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import anthropic
import pytest
from pydantic import ValidationError

from app.critic.anti_patterns import load_anti_patterns
from app.critic.critic import ScoreReport, score_draft, write_score
from app.critic.schema import (
    AntiPatternBreakdown,
    CriticOutput,
    DimensionScore,
)
from app.copywriter.generation import DraftReport


TZ_BR = ZoneInfo("America/Sao_Paulo")
NOW = datetime(2026, 5, 18, 10, 0, tzinfo=TZ_BR)

FIXTURES_DIR = Path(__file__).parent / "fixtures"
MINIMAL_AP = FIXTURES_DIR / "anti_patterns_minimal.md"
# Capture canonical AP path at module-import time so tests that chdir() still
# find the source-tree copy when seeding tmp_path fixtures.
_REPO_ROOT = Path(__file__).parent.parent.resolve()
CANONICAL_AP = _REPO_ROOT / "templates" / "anti_patterns.md"
CANONICAL_AP_TEXT = CANONICAL_AP.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_draft(
    *,
    draft_id: str = "v01",
    body: str = "Bom dia\n\nEntreguei 3 dashboards em Power BI esta semana.",
    iteration: int = 0,
) -> DraftReport:
    return DraftReport(
        draft_id=draft_id,
        angle="Numeros do primeiro mes",
        framework="BAB",
        hook_type="numero_especifico",
        predicted_score=0.7,
        created_at=NOW.isoformat(),
        iteration=iteration,
        parent_draft=None,
        body=body,
    )


def _situacao_with_top_k() -> dict:
    return {
        "top_k_posts": [
            {"text": "Post passado sobre BI", "engagement_rate": 4.0},
            {"text": "Outro post passado", "engagement_rate": 3.0},
        ]
    }


# ===========================================================================
# Schema tests (CRIT-01 shape)
# ===========================================================================


def test_critic_output_validates_score_range() -> None:
    """DimensionScore.score must be in [0,1]; outside -> ValidationError."""
    with pytest.raises(ValidationError):
        DimensionScore(score=1.5, rationale="too high")
    with pytest.raises(ValidationError):
        DimensionScore(score=-0.1, rationale="too low")


def test_critic_output_round_trips() -> None:
    """CriticOutput -> dump -> validate yields equal instance."""
    co = CriticOutput(
        anti_pattern_breakdown=AntiPatternBreakdown(
            llm_struct_pass=True, llm_struct_rationale="ok"
        ),
        voice_match=DimensionScore(score=0.8, rationale="vm"),
        hook_strength=DimensionScore(score=0.7, rationale="hs"),
        specificity=DimensionScore(score=0.75, rationale="sp"),
        predicted_engagement=DimensionScore(score=0.65, rationale="pe"),
        needs_revision=False,
        edit_notes=[],
    )
    dump = co.model_dump()
    restored = CriticOutput.model_validate(dump)
    assert restored.voice_match.score == 0.8
    assert restored.anti_pattern_breakdown.llm_struct_pass is True


# ===========================================================================
# score_draft tests (CRIT-01..05)
# ===========================================================================


def test_score_draft_calls_llm_with_schema(mock_anthropic_client) -> None:
    """CRIT-01 plumbing: messages.parse called with output_format=CriticOutput."""
    mock_anthropic_client.messages.set_next("critic_pass")
    ap = load_anti_patterns(MINIMAL_AP)
    draft = _make_draft()

    score_draft(
        draft, situacao=_situacao_with_top_k(), anti_patterns=ap, now=NOW
    )

    log = mock_anthropic_client.messages._call_log
    assert len(log) == 1
    assert log[0]["method"] == "parse"
    assert log[0]["kwargs"]["output_format"] is CriticOutput


def test_score_draft_returns_5_dimensions(mock_anthropic_client) -> None:
    """CRIT-01: ScoreReport has 4 informational dimensions + anti_pattern_pass."""
    mock_anthropic_client.messages.set_next("critic_pass")
    ap = load_anti_patterns(MINIMAL_AP)
    draft = _make_draft()

    score = score_draft(
        draft, situacao=_situacao_with_top_k(), anti_patterns=ap, now=NOW
    )

    assert isinstance(score, ScoreReport)
    assert isinstance(score.anti_pattern_pass, bool)
    assert set(score.scores_informativos.keys()) == {
        "voice_match",
        "hook_strength",
        "specificity",
        "predicted_engagement",
    }


def test_score_draft_anti_pattern_pass_combines_regex_and_llm_pass(
    mock_anthropic_client,
) -> None:
    """CRIT-04 + D-2b-05: clean body + LLM pass -> anti_pattern_pass=True."""
    mock_anthropic_client.messages.set_next("critic_pass")
    ap = load_anti_patterns(MINIMAL_AP)
    # Clean body — no regex hits
    draft = _make_draft(
        body="Entreguei 8 dashboards em Power BI esta semana.\n\nO refresh caiu de 40 min para 6."
    )

    score = score_draft(
        draft, situacao=_situacao_with_top_k(), anti_patterns=ap, now=NOW
    )

    assert score.anti_pattern_pass is True
    assert score.anti_pattern_breakdown["regex_hooks_pass"] is True
    assert score.anti_pattern_breakdown["regex_vocab_pass"] is True
    assert score.anti_pattern_breakdown["llm_struct_pass"] is True


def test_score_draft_anti_pattern_pass_regex_blocks_even_when_llm_passes(
    mock_anthropic_client,
) -> None:
    """CRIT-04 + D-2b-05: regex hook hit blocks even when LLM struct_pass=True."""
    mock_anthropic_client.messages.set_next("critic_pass")  # LLM says pass
    ap = load_anti_patterns(MINIMAL_AP)
    # Body opens with regex-hit hook
    draft = _make_draft(body="Perdi 3 horas fazendo X\n\nresto do post")

    score = score_draft(
        draft, situacao=_situacao_with_top_k(), anti_patterns=ap, now=NOW
    )

    # Regex blocks despite LLM pass
    assert score.anti_pattern_pass is False
    assert score.anti_pattern_breakdown["regex_hooks_pass"] is False
    assert score.anti_pattern_breakdown["llm_struct_pass"] is True
    assert score.needs_revision is True
    # Informational scores still present (CRIT-04 semantic: only anti_pattern blocks)
    assert "voice_match" in score.scores_informativos
    assert "hook_strength" in score.scores_informativos


def test_score_draft_voice_match_score_and_rationale(mock_anthropic_client) -> None:
    """CRIT-02: voice_match is dict {score: float [0,1], rationale: str}."""
    mock_anthropic_client.messages.set_next("critic_pass")
    ap = load_anti_patterns(MINIMAL_AP)
    score = score_draft(
        _make_draft(),
        situacao=_situacao_with_top_k(),
        anti_patterns=ap,
        now=NOW,
    )

    vm = score.scores_informativos["voice_match"]
    assert isinstance(vm, dict)
    assert isinstance(vm["score"], float)
    assert 0.0 <= vm["score"] <= 1.0
    assert isinstance(vm["rationale"], str) and len(vm["rationale"]) > 0


def test_score_draft_hook_strength_uses_first_2_lines(mock_anthropic_client) -> None:
    """CRIT-03: user_prompt explicitly highlights first 2 lines."""
    mock_anthropic_client.messages.set_next("critic_pass")
    ap = load_anti_patterns(MINIMAL_AP)
    body = "Linha 1 do hook\nLinha 2 com numero 8\n\nResto do post."
    draft = _make_draft(body=body)

    score_draft(draft, situacao=_situacao_with_top_k(), anti_patterns=ap, now=NOW)

    log = mock_anthropic_client.messages._call_log
    user_prompt = log[0]["kwargs"]["messages"][0]["content"]
    assert "PRIMEIRAS 2 LINHAS" in user_prompt
    assert "Linha 1 do hook" in user_prompt
    assert "Linha 2 com numero 8" in user_prompt


def test_score_draft_only_anti_pattern_blocks(mock_anthropic_client) -> None:
    """CRIT-04 semantic: even with regex hits + high info scores, anti_pattern=False."""
    mock_anthropic_client.messages.set_next("critic_pass")  # high scores everywhere
    ap = load_anti_patterns(MINIMAL_AP)
    draft = _make_draft(body="Perdi 3 horas fazendo X\n\nresto")

    score = score_draft(
        draft, situacao=_situacao_with_top_k(), anti_patterns=ap, now=NOW
    )

    assert score.anti_pattern_pass is False
    assert score.needs_revision is True
    # informational scores not stripped
    assert score.scores_informativos["voice_match"]["score"] >= 0.0
    assert score.scores_informativos["hook_strength"]["score"] >= 0.0


def test_score_draft_writes_scores_json(
    mock_anthropic_client, tmp_path: Path
) -> None:
    """CRIT-05: write_score serializes ScoreReport to valid JSON."""
    mock_anthropic_client.messages.set_next("critic_pass")
    ap = load_anti_patterns(MINIMAL_AP)
    score = score_draft(
        _make_draft(), situacao=_situacao_with_top_k(), anti_patterns=ap, now=NOW
    )

    out_path = tmp_path / "scores" / "v01.json"
    write_score(score, out_path)

    assert out_path.exists()
    payload = json.loads(out_path.read_text(encoding="utf-8"))
    assert payload["draft_id"] == "v01"
    assert payload["status"] == "scored"
    assert "anti_pattern_breakdown" in payload
    assert set(payload["scores_informativos"].keys()) == {
        "voice_match",
        "hook_strength",
        "specificity",
        "predicted_engagement",
    }
    # edit_notes serializes as list (was tuple in dataclass)
    assert isinstance(payload["edit_notes"], list)
    # No .tmp residue
    assert not list(out_path.parent.glob("*.tmp"))


def test_score_draft_emits_edit_notes_when_needs_revision(
    mock_anthropic_client,
) -> None:
    """needs_revision=true fixture -> non-empty edit_notes."""
    mock_anthropic_client.messages.set_next("critic_needs_revision")
    ap = load_anti_patterns(MINIMAL_AP)
    score = score_draft(
        _make_draft(),
        situacao=_situacao_with_top_k(),
        anti_patterns=ap,
        now=NOW,
    )

    assert score.needs_revision is True
    assert len(score.edit_notes) >= 1
    assert all(isinstance(n, str) for n in score.edit_notes)


def test_score_draft_passes_top_k_in_few_shot_block(mock_anthropic_client) -> None:
    """top-K rendered as 2nd system block with cache_control."""
    mock_anthropic_client.messages.set_next("critic_pass")
    ap = load_anti_patterns(MINIMAL_AP)
    score_draft(
        _make_draft(),
        situacao=_situacao_with_top_k(),
        anti_patterns=ap,
        now=NOW,
    )

    log = mock_anthropic_client.messages._call_log
    system_blocks = log[0]["kwargs"]["system"]
    # 3 blocks: prompt + few_shot + anti_patterns
    assert len(system_blocks) == 3
    # Block 2 is the rendered top-K
    assert "Top-K posts do autor" in system_blocks[1]["text"]
    assert system_blocks[1]["cache_control"] == {"type": "ephemeral"}


def test_score_draft_passes_anti_patterns_in_third_block(
    mock_anthropic_client,
) -> None:
    """anti_patterns.md = 3rd system block with cache_control."""
    mock_anthropic_client.messages.set_next("critic_pass")
    ap = load_anti_patterns(MINIMAL_AP)
    score_draft(
        _make_draft(),
        situacao=_situacao_with_top_k(),
        anti_patterns=ap,
        now=NOW,
    )

    log = mock_anthropic_client.messages._call_log
    system_blocks = log[0]["kwargs"]["system"]
    # 3rd block = canonical anti_patterns.md content
    assert system_blocks[2]["text"] == CANONICAL_AP_TEXT
    assert system_blocks[2]["cache_control"] == {"type": "ephemeral"}


# ===========================================================================
# CLI e2e tests (app/critic/__main__.py)
# ===========================================================================

from app.critic import __main__ as critic_main  # noqa: E402


def _seed_run_dir_with_drafts(tmp_path: Path, *, deferred: bool = False) -> dict:
    """Seed tmp_path with run.json + strategy.md + 5 drafts + situacao.json.

    Returns dict of paths for the test to use.
    """
    run_dir = tmp_path / "data" / "runs" / "2026-05-18-carreira"
    drafts_dir = run_dir / "drafts"
    drafts_dir.mkdir(parents=True)

    # strategy.md
    (run_dir / "strategy.md").write_text(
        "---\npilar: carreira\nangulo: foo\nframework: BAB\nformato: text\n"
        "hook_type: numero_especifico\nslug: 2026-05-18-carreira-foo\n"
        "---\n\nRationale do strategy.\n",
        encoding="utf-8",
    )

    # 5 drafts (clean bodies, no regex hits)
    for i in range(1, 6):
        draft_md = (
            f"---\ndraft_id: v0{i}\nangle: angulo-{i}\nframework: BAB\n"
            f"hook_type: numero_especifico\npredicted_score: 0.7\n"
            f"created_at: 2026-05-18T10:00:00-03:00\niteration: 0\n"
            f"parent_draft: null\n---\n\n"
            f"Entreguei {i} dashboards essa semana.\n\nResto do post v0{i}.\n"
        )
        (drafts_dir / f"v0{i}.md").write_text(draft_md, encoding="utf-8")

    # run.json manifest
    status = "deferred" if deferred else "drafting"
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
            "critic": {"status": "pending"},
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

    return {
        "run_dir": run_dir,
        "drafts_dir": drafts_dir,
        "situacao_path": situacao_path,
        "output_root": tmp_path / "data",
        "ap_path": Path("templates/anti_patterns.md").resolve(),
    }


def test_main_scores_all_drafts_in_run_dir(
    tmp_path: Path, mock_anthropic_client, monkeypatch
) -> None:
    """Happy path: 5 drafts -> 5 scores/v0N.json files exist."""
    monkeypatch.chdir(tmp_path)
    seeded = _seed_run_dir_with_drafts(tmp_path)
    # Provide a minimal anti_patterns.md inside tmp_path
    ap_local = tmp_path / "templates" / "anti_patterns.md"
    ap_local.parent.mkdir(parents=True, exist_ok=True)
    ap_local.write_text(CANONICAL_AP_TEXT, encoding="utf-8")

    # Queue 5 critic_pass responses
    mock_anthropic_client.messages.set_next_queue(["critic_pass"] * 5)

    rc = critic_main.main(
        [
            "--run",
            str(seeded["run_dir"]),
            "--situacao",
            str(seeded["situacao_path"]),
            "--output-root",
            str(seeded["output_root"]),
            "--anti-patterns",
            str(ap_local),
        ]
    )

    assert rc == 0
    scores_dir = seeded["run_dir"] / "scores"
    for i in range(1, 6):
        assert (scores_dir / f"v0{i}.json").exists()


def test_main_updates_run_json_stages_critic(
    tmp_path: Path, mock_anthropic_client, monkeypatch
) -> None:
    """manifest.stages.critic = {status: ok, scored_count, iterations_done, completed_at}."""
    monkeypatch.chdir(tmp_path)
    seeded = _seed_run_dir_with_drafts(tmp_path)
    ap_local = tmp_path / "templates" / "anti_patterns.md"
    ap_local.parent.mkdir(parents=True, exist_ok=True)
    ap_local.write_text(CANONICAL_AP_TEXT, encoding="utf-8")
    mock_anthropic_client.messages.set_next_queue(["critic_pass"] * 5)

    critic_main.main(
        [
            "--run",
            str(seeded["run_dir"]),
            "--situacao",
            str(seeded["situacao_path"]),
            "--output-root",
            str(seeded["output_root"]),
            "--anti-patterns",
            str(ap_local),
        ]
    )

    manifest = json.loads((seeded["run_dir"] / "run.json").read_text(encoding="utf-8"))
    critic_stage = manifest["stages"]["critic"]
    assert critic_stage["status"] == "ok"
    assert critic_stage["scored_count"] == 5
    assert critic_stage["iterations_done"] == 0
    assert "completed_at" in critic_stage


def test_main_copies_run_dir_to_latest_after_success(
    tmp_path: Path, mock_anthropic_client, monkeypatch
) -> None:
    """D-2b-09: data/runs/latest/scores/v01.json exists after main."""
    monkeypatch.chdir(tmp_path)
    seeded = _seed_run_dir_with_drafts(tmp_path)
    ap_local = tmp_path / "templates" / "anti_patterns.md"
    ap_local.parent.mkdir(parents=True, exist_ok=True)
    ap_local.write_text(CANONICAL_AP_TEXT, encoding="utf-8")
    mock_anthropic_client.messages.set_next_queue(["critic_pass"] * 5)

    critic_main.main(
        [
            "--run",
            str(seeded["run_dir"]),
            "--situacao",
            str(seeded["situacao_path"]),
            "--output-root",
            str(seeded["output_root"]),
            "--anti-patterns",
            str(ap_local),
        ]
    )

    latest = seeded["output_root"] / "runs" / "latest"
    assert (latest / "scores" / "v01.json").exists()


def test_main_exits_5_when_run_json_status_is_deferred(
    tmp_path: Path, mock_anthropic_client, monkeypatch, capsys
) -> None:
    """D-2b-10: status='deferred' -> exit 5 + skipped reason."""
    monkeypatch.chdir(tmp_path)
    seeded = _seed_run_dir_with_drafts(tmp_path, deferred=True)
    ap_local = tmp_path / "templates" / "anti_patterns.md"
    ap_local.parent.mkdir(parents=True, exist_ok=True)
    ap_local.write_text(CANONICAL_AP_TEXT, encoding="utf-8")

    rc = critic_main.main(
        [
            "--run",
            str(seeded["run_dir"]),
            "--situacao",
            str(seeded["situacao_path"]),
            "--output-root",
            str(seeded["output_root"]),
            "--anti-patterns",
            str(ap_local),
        ]
    )

    assert rc == 5
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["status"] == "skipped"
    assert payload["reason"] == "strategist_deferred"


def test_main_exits_5_when_no_drafts_present(
    tmp_path: Path, mock_anthropic_client, monkeypatch
) -> None:
    """Empty drafts dir -> exit 5 with reason=no_drafts."""
    monkeypatch.chdir(tmp_path)
    run_dir = tmp_path / "data" / "runs" / "empty"
    drafts_dir = run_dir / "drafts"
    drafts_dir.mkdir(parents=True)
    # Make minimal manifest + situacao
    (run_dir / "run.json").write_text(
        json.dumps({"slug": "empty", "status": "drafting", "stages": {}}),
        encoding="utf-8",
    )
    situacao_path = tmp_path / "data" / "situacao-latest.json"
    situacao_path.parent.mkdir(parents=True, exist_ok=True)
    situacao_path.write_text(json.dumps({"top_k_posts": []}), encoding="utf-8")
    ap_local = tmp_path / "templates" / "anti_patterns.md"
    ap_local.parent.mkdir(parents=True, exist_ok=True)
    ap_local.write_text(CANONICAL_AP_TEXT, encoding="utf-8")

    rc = critic_main.main(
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
    # need to provide valid situacao + ap for path validation
    situacao_path = tmp_path / "data" / "situacao-latest.json"
    situacao_path.parent.mkdir(parents=True, exist_ok=True)
    situacao_path.write_text(json.dumps({}), encoding="utf-8")
    ap_local = tmp_path / "templates" / "anti_patterns.md"
    ap_local.parent.mkdir(parents=True, exist_ok=True)
    ap_local.write_text("## Hooks proibidos\n- x\n\n## Estruturas proibidas\n- y\n\n## Vocabulario saturado\n- z\n", encoding="utf-8")

    rc = critic_main.main(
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
    """LLM failure on call #3 -> exit 1 + manifest stage=failed + 2 scores already on disk."""
    monkeypatch.chdir(tmp_path)
    seeded = _seed_run_dir_with_drafts(tmp_path)
    ap_local = tmp_path / "templates" / "anti_patterns.md"
    ap_local.parent.mkdir(parents=True, exist_ok=True)
    ap_local.write_text(CANONICAL_AP_TEXT, encoding="utf-8")

    # Make score_draft raise on call #3 (after 2 successes)
    real_score_draft = critic_main.score_draft
    call_count = {"n": 0}

    def flaky(*args, **kwargs):
        call_count["n"] += 1
        if call_count["n"] == 3:
            raise anthropic.APIConnectionError(request=None)
        return real_score_draft(*args, **kwargs)

    monkeypatch.setattr(critic_main, "score_draft", flaky)
    mock_anthropic_client.messages.set_next_queue(["critic_pass"] * 5)

    rc = critic_main.main(
        [
            "--run",
            str(seeded["run_dir"]),
            "--situacao",
            str(seeded["situacao_path"]),
            "--output-root",
            str(seeded["output_root"]),
            "--anti-patterns",
            str(ap_local),
        ]
    )

    assert rc == 1
    # 2 score files written before the failure
    scores_dir = seeded["run_dir"] / "scores"
    assert (scores_dir / "v01.json").exists()
    assert (scores_dir / "v02.json").exists()
    # 3rd onward not written
    assert not (scores_dir / "v03.json").exists()
    # Manifest marked failed
    manifest = json.loads((seeded["run_dir"] / "run.json").read_text(encoding="utf-8"))
    assert manifest["stages"]["critic"]["status"] == "failed"


def test_main_argparse_invalid_arg_returns_2(
    tmp_path: Path, mock_anthropic_client, monkeypatch
) -> None:
    """Invalid argparse arg -> exit 2 (default)."""
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as exc:
        critic_main.main(["--unknown-arg"])
    assert exc.value.code == 2


def test_main_includes_scored_count_in_print_json(
    tmp_path: Path, mock_anthropic_client, monkeypatch, capsys
) -> None:
    """capsys: payload has scored_count, run_dir, status."""
    monkeypatch.chdir(tmp_path)
    seeded = _seed_run_dir_with_drafts(tmp_path)
    ap_local = tmp_path / "templates" / "anti_patterns.md"
    ap_local.parent.mkdir(parents=True, exist_ok=True)
    ap_local.write_text(CANONICAL_AP_TEXT, encoding="utf-8")
    mock_anthropic_client.messages.set_next_queue(["critic_pass"] * 5)

    critic_main.main(
        [
            "--run",
            str(seeded["run_dir"]),
            "--situacao",
            str(seeded["situacao_path"]),
            "--output-root",
            str(seeded["output_root"]),
            "--anti-patterns",
            str(ap_local),
        ]
    )

    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["status"] == "ok"
    assert payload["scored_count"] == 5
    assert "run_dir" in payload
