"""Testes de app.analyst.themes.count_audience_themes (D-2a-06).

Pitfall 10: stopwords filtram jargao LinkedIn-domain alem de stopwords pt-BR puras.
"""
from __future__ import annotations

import pytest

themes = pytest.importorskip("app.analyst.themes")
stopwords = pytest.importorskip("app.analyst.stopwords_pt")


def test_tokenize_lowercases_and_normalizes_accents() -> None:
    tokens = themes.tokenize("Automação É legal")
    assert "automacao" in tokens
    assert "legal" in tokens
    # 'é' e 1 char depois de normalizar -> filtrado por len
    assert "e" not in tokens or "é" not in tokens


def test_count_filters_pt_br_stopwords() -> None:
    texts = ["a casa e grande", "o cachorro e bonito"]
    result = themes.count_audience_themes(texts, top_k=10)
    words = {item["word"] for item in result}
    assert "a" not in words
    assert "o" not in words
    assert "e" not in words


def test_count_filters_linkedin_domain_stopwords() -> None:
    """Pitfall 10: jargao LinkedIn nao deve dominar audience_themes."""
    texts = [
        "obrigado pelo post",
        "parabens linkedin gente",
        "obrigado obrigado obrigado",
    ]
    result = themes.count_audience_themes(texts, top_k=5)
    words = {item["word"] for item in result}
    assert "obrigado" not in words
    assert "parabens" not in words
    assert "linkedin" not in words
    assert "post" not in words
    assert "gente" not in words


def test_top_k_returns_at_most_k() -> None:
    texts = [" ".join(f"palavra{i}" for i in range(20))]
    result = themes.count_audience_themes(texts, top_k=5)
    assert len(result) <= 5


def test_count_sorts_desc_by_count() -> None:
    texts = ["dashboard dashboard dashboard relatorio"]
    result = themes.count_audience_themes(texts, top_k=2)
    assert result[0]["word"] == "dashboard"
    assert result[0]["count"] == 3


def test_stopwords_pt_is_frozenset() -> None:
    assert isinstance(stopwords.PT_BR_STOPWORDS, frozenset)


def test_stopwords_includes_linkedin_jargon() -> None:
    """Pitfall 10: jargao saturado de LinkedIn obrigado/parabens/linkedin filtrado."""
    assert "obrigado" in stopwords.PT_BR_STOPWORDS
    assert "linkedin" in stopwords.PT_BR_STOPWORDS
    assert "parabens" in stopwords.PT_BR_STOPWORDS
