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
CANONICAL_AP = Path("templates/anti_patterns.md")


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
    canonical_md = Path("templates/anti_patterns.md").read_text(encoding="utf-8")
    assert system_blocks[2]["text"] == canonical_md
    assert system_blocks[2]["cache_control"] == {"type": "ephemeral"}
