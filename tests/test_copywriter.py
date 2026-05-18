"""Tests for app/copywriter/ — Plan 02B-03.

Coverage (per VALIDATION.md):
  - DRAFT-01: copywriter reads strategy + top-K + brief
  - DRAFT-02: top-K injected as cached few-shot via cache_control
  - DRAFT-03: N=5 drafts with distinct angulos + frontmatter
  - DRAFT-04: drafts saved to data/runs/<slug>/drafts/v0N.md

Structure:
  Task 1 tests: render_few_shot (4 tests, no LLM)
  Task 2 tests: DraftReport + generate_drafts + write_draft (~12 tests)
  Task 3 tests: __main__ CLI e2e (~10 tests)
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

# Task 1 import — render_few_shot lives in draft_writer (no LLM dependency).
draft_writer = pytest.importorskip("app.copywriter.draft_writer")


# ---------------------------------------------------------------------------
# Task 1: render_few_shot tests
# ---------------------------------------------------------------------------


def _post(text: str, engagement: float, **extra: Any) -> dict[str, Any]:
    """Helper para construir um post no shape de situacao.json.top_k_posts."""
    return {"text": text, "engagement_rate": engagement, **extra}


def test_render_few_shot_uses_max_5_posts() -> None:
    """7 posts -> output mostra apenas os 5 com maior engagement_rate."""
    posts = [
        _post("alpha", 1.0),
        _post("beta", 2.0),
        _post("gamma", 3.0),
        _post("delta", 4.0),
        _post("epsilon", 5.0),
        _post("zeta", 6.0),
        _post("eta", 7.0),
    ]
    result = draft_writer.render_few_shot(posts)
    # 5 maiores: eta, zeta, epsilon, delta, gamma (rates 7..3)
    assert "eta" in result
    assert "zeta" in result
    assert "epsilon" in result
    assert "delta" in result
    assert "gamma" in result
    # 2 menores devem estar fora
    assert "alpha" not in result
    assert "beta" not in result


def test_render_few_shot_includes_text_and_engagement() -> None:
    """Cada entrada renderizada contem o texto E o engagement_rate."""
    posts = [
        _post("Hoje faz 1 mes na Mobilli como BI Junior.", 4.61),
        _post("Refiz 3 modelos que custavam 40 minutos por refresh.", 3.92),
    ]
    result = draft_writer.render_few_shot(posts)
    assert "Hoje faz 1 mes na Mobilli como BI Junior." in result
    assert "Refiz 3 modelos que custavam 40 minutos por refresh." in result
    assert "4.61" in result
    assert "3.92" in result


def test_render_few_shot_handles_empty() -> None:
    """Input vazio -> string vazia (degenerate case)."""
    assert draft_writer.render_few_shot([]) == ""
    assert draft_writer.render_few_shot(()) == ""


def test_render_few_shot_handles_unicode_acentos() -> None:
    """PT-BR com acentos (ç, ã) sobrevive ao rendering sem UnicodeEncodeError."""
    posts = [
        _post("Reflexão sobre transição de carreira: não é só técnica.", 2.5),
    ]
    result = draft_writer.render_few_shot(posts)
    assert "Reflexão" in result
    assert "transição" in result
    assert "técnica" in result


def test_render_few_shot_truncates_long_texts() -> None:
    """Texto >500 chars eh truncado com '...' no final."""
    long_text = "a" * 600
    posts = [_post(long_text, 4.0)]
    result = draft_writer.render_few_shot(posts)
    assert "aaa" in result  # parcial presente
    assert "..." in result  # marker de truncamento
    # texto integral nao deve aparecer (600 chars > 500)
    assert long_text not in result


# ---------------------------------------------------------------------------
# Task 2: write_draft + DraftReport + generate_drafts (added below in Task 2).
# Task 3: __main__ CLI e2e (added below in Task 3).
# ---------------------------------------------------------------------------
