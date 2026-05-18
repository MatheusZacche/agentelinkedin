"""Tests for app/visuals/art_director.py."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.visuals.art_director import (
    DraftInput,
    VisualDirection,
    _build_user_prompt,
    _load_prompt,
    decide_visual,
)


# ---------------------------------------------------------------------------
# VisualDirection schema validation (no LLM needed)
# ---------------------------------------------------------------------------


def test_visual_direction_accepts_valid_carousel() -> None:
    vd = VisualDirection(
        visual_type="carousel",
        slide_count=5,
        tone="didatico",
        rationale="lista com 5 pontos claros",
    )
    assert vd.visual_type == "carousel"
    assert vd.slide_count == 5


def test_visual_direction_accepts_valid_quote_card() -> None:
    vd = VisualDirection(
        visual_type="quote-card",
        slide_count=1,
        tone="provocativo",
        rationale="reflexao unica forte",
    )
    assert vd.visual_type == "quote-card"


def test_visual_direction_accepts_valid_no_visual() -> None:
    vd = VisualDirection(
        visual_type="no-visual",
        slide_count=1,
        tone="sobrio",
        rationale="conteudo curto autocontido",
    )
    assert vd.visual_type == "no-visual"


def test_visual_direction_rejects_quote_card_with_count_3() -> None:
    with pytest.raises(ValidationError, match="slide_count=1"):
        VisualDirection(
            visual_type="quote-card",
            slide_count=3,
            tone="sobrio",
            rationale="x",
        )


def test_visual_direction_rejects_no_visual_with_count_5() -> None:
    with pytest.raises(ValidationError, match="slide_count=1"):
        VisualDirection(
            visual_type="no-visual",
            slide_count=5,
            tone="sobrio",
            rationale="x",
        )


def test_visual_direction_rejects_carousel_with_count_2() -> None:
    with pytest.raises(ValidationError, match="slide_count >= 3"):
        VisualDirection(
            visual_type="carousel",
            slide_count=2,
            tone="didatico",
            rationale="x",
        )


def test_visual_direction_rejects_unknown_visual_type() -> None:
    with pytest.raises(ValidationError):
        VisualDirection(
            visual_type="instagram-reel",  # type: ignore[arg-type]
            slide_count=1,
            tone="sobrio",
            rationale="x",
        )


def test_visual_direction_rejects_unknown_tone() -> None:
    with pytest.raises(ValidationError):
        VisualDirection(
            visual_type="quote-card",
            slide_count=1,
            tone="hype-corporativo",  # type: ignore[arg-type]
            rationale="x",
        )


def test_visual_direction_rejects_slide_count_out_of_range() -> None:
    with pytest.raises(ValidationError):
        VisualDirection(
            visual_type="carousel",
            slide_count=10,
            tone="didatico",
            rationale="x",
        )


# ---------------------------------------------------------------------------
# _build_user_prompt
# ---------------------------------------------------------------------------


def test_build_user_prompt_includes_all_metadata() -> None:
    draft = DraftInput(
        body="Texto do post",
        angle="Como automatizar X",
        framework="BAB",
        hook_type="pergunta",
    )
    prompt = _build_user_prompt(draft)
    assert "Como automatizar X" in prompt
    assert "BAB" in prompt
    assert "pergunta" in prompt
    assert "Texto do post" in prompt


def test_build_user_prompt_includes_char_count() -> None:
    draft = DraftInput(body="hello world", angle="x", framework="y", hook_type="z")
    prompt = _build_user_prompt(draft)
    assert "Char count:** 11" in prompt


# ---------------------------------------------------------------------------
# _load_prompt (lru_cache — verify file exists)
# ---------------------------------------------------------------------------


def test_load_prompt_returns_charter() -> None:
    text = _load_prompt()
    assert "Art Director Charter" in text
    assert "carousel" in text
    assert "quote-card" in text


# ---------------------------------------------------------------------------
# decide_visual — uses mock_ollama_client
# ---------------------------------------------------------------------------


def test_decide_visual_returns_carousel(mock_ollama_client) -> None:
    """Mock Ollama returns a valid carousel JSON; decide_visual parses + validates."""
    expected = {
        "visual_type": "carousel",
        "slide_count": 5,
        "tone": "didatico",
        "rationale": "lista com 5 etapas claras",
    }

    def fake_chat(**kwargs):
        return {
            "message": {"role": "assistant", "content": json.dumps(expected)},
            "prompt_eval_count": 100,
            "eval_count": 30,
        }

    mock_ollama_client.chat = fake_chat  # type: ignore[assignment]

    draft = DraftInput(
        body="Body com 5 itens numerados.",
        angle="Como X",
        framework="BAB",
        hook_type="numero_especifico",
    )
    result = decide_visual(draft)
    assert isinstance(result, VisualDirection)
    assert result.visual_type == "carousel"
    assert result.slide_count == 5
    assert result.tone == "didatico"


def test_decide_visual_returns_quote_card(mock_ollama_client) -> None:
    expected = {
        "visual_type": "quote-card",
        "slide_count": 1,
        "tone": "provocativo",
        "rationale": "reflexao curta forte",
    }

    def fake_chat(**kwargs):
        return {
            "message": {"role": "assistant", "content": json.dumps(expected)},
            "prompt_eval_count": 100,
            "eval_count": 30,
        }

    mock_ollama_client.chat = fake_chat  # type: ignore[assignment]

    draft = DraftInput(body="Curto.", angle="x", framework="y", hook_type="z")
    result = decide_visual(draft)
    assert result.visual_type == "quote-card"
    assert result.slide_count == 1


def test_decide_visual_propagates_validation_error_on_bad_json(
    mock_ollama_client,
) -> None:
    """If LLM emits inconsistent slide_count, ValidationError surfaces."""
    bad = {
        "visual_type": "quote-card",
        "slide_count": 5,  # inconsistent — should be 1
        "tone": "sobrio",
        "rationale": "x",
    }

    def fake_chat(**kwargs):
        return {
            "message": {"role": "assistant", "content": json.dumps(bad)},
            "prompt_eval_count": 1,
            "eval_count": 1,
        }

    mock_ollama_client.chat = fake_chat  # type: ignore[assignment]

    draft = DraftInput(body="x", angle="y", framework="z", hook_type="w")
    with pytest.raises(ValidationError):
        decide_visual(draft)
