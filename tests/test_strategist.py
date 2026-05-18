"""Tests for app/strategist/* (slug, decision, strategy, CLI).

Plan B (P2b-02) — replaces Wave 0 stub.

Organization:
  - Task 1 (slug + decision): pure unit, no LLM.
  - Task 2 (strategy.build_strategy): mocked LLM via mock_anthropic_client.
  - Task 3 (CLI __main__): end-to-end via main() + tmp_path.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

# importorskip pra que a coleta nao falhe enquanto modulos sao escritos task a task
slug_mod = pytest.importorskip("app.strategist.slug")
decision_mod = pytest.importorskip("app.strategist.decision")


TZ_BR = ZoneInfo("America/Sao_Paulo")


# ---------------------------------------------------------------------------
# Task 1 — slug.py tests
# ---------------------------------------------------------------------------


def test_angulo_to_kebab_strips_accents() -> None:
    """Reflexao 1 mes na Mobilli como junior -> reflexao-1-mes-na-mobilli (truncated)."""
    result = slug_mod.angulo_to_kebab("Reflexao 1 mes na Mobilli como junior")
    # Truncated at word boundary <= 40 chars
    assert len(result) <= 40
    assert not result.endswith("-")
    assert "reflexao" in result
    assert "mobilli" in result


def test_angulo_to_kebab_truncates_at_word_boundary() -> None:
    """Angulo > 40 chars truncates at last full token; never mid-word; never trailing hyphen."""
    long_angulo = "Reflexao sobre primeiros 30 dias trabalhando em Power BI na Mobilli"
    result = slug_mod.angulo_to_kebab(long_angulo)
    assert len(result) <= 40
    assert not result.endswith("-")
    # Each piece should be a full token from original; cant be mid-word
    pieces = result.split("-")
    for p in pieces:
        assert p  # no empty tokens
    # Last piece must equal a full original word (normalized)
    assert pieces[-1] in {"reflexao", "sobre", "primeiros", "30", "dias", "trabalhando", "em", "power", "bi", "na", "mobilli"}


def test_angulo_to_kebab_handles_punctuation() -> None:
    """BI/Power BI: 3 dashboards -> bi-power-bi-3-dashboards."""
    result = slug_mod.angulo_to_kebab("BI/Power BI: 3 dashboards")
    assert result == "bi-power-bi-3-dashboards"


def test_angulo_to_kebab_handles_only_acentos() -> None:
    """Automacao ETL com Pandas -> automacao-etl-com-pandas."""
    result = slug_mod.angulo_to_kebab("Automação ETL com Pandas")
    assert result == "automacao-etl-com-pandas"


def test_angulo_to_kebab_empty_returns_empty() -> None:
    """No crash on empty input."""
    assert slug_mod.angulo_to_kebab("") == ""


def test_build_slug_full_format() -> None:
    """now=2026-05-15 14:30:12, pilar=carreira, angulo=... -> 2026-05-15-143012-carreira-..."""
    now = datetime(2026, 5, 15, 14, 30, 12, tzinfo=TZ_BR)
    slug = slug_mod.build_slug(
        now=now,
        pilar="carreira",
        angulo="Reflexao 1 mes na Mobilli",
    )
    assert slug.startswith("2026-05-15-143012-carreira-")
    assert "reflexao" in slug
    # HHMMSS not HHMM (D-2b-07)
    assert "-143012-" in slug


def test_build_slug_with_deferred_appends_suffix() -> None:
    """deferred=True -> slug ends with -deferred."""
    now = datetime(2026, 5, 15, 22, 0, 0, tzinfo=TZ_BR)
    slug = slug_mod.build_slug(
        now=now,
        pilar="carreira",
        angulo="Defer placeholder",
        deferred=True,
    )
    assert slug.endswith("-deferred")


def test_build_slug_pilar_in_snake_case() -> None:
    """pilar=bi_dados preserved as-is (matches situacao.json keys)."""
    now = datetime(2026, 5, 15, 9, 0, 0, tzinfo=TZ_BR)
    slug = slug_mod.build_slug(now=now, pilar="bi_dados", angulo="3 dashboards novos")
    assert "-bi_dados-" in slug


# ---------------------------------------------------------------------------
# Task 1 — decision.py tests
# ---------------------------------------------------------------------------


def _build_situacao(**overrides):
    """Build a minimal situacao dict for decision tests."""
    base = {
        "status": "ok",
        "window_status": "JANELA_IDEAL",
        "days_since_last_scrape": 1,
        "days_since_last_post": 21,
        "gaps": [
            {"pilar": "carreira", "gap_percent": -8.9, "severity": "medium"},
        ],
        "pillar_distribution_30d": {
            "automacao": {"count": 3, "percent": 25.0, "ideal_percent": 30.0, "gap_percent": -5.0},
            "bi_dados": {"count": 5, "percent": 41.7, "ideal_percent": 40.0, "gap_percent": 1.7},
            "carreira": {"count": 1, "percent": 11.1, "ideal_percent": 20.0, "gap_percent": -8.9},
            "tendencias": {"count": 3, "percent": 22.2, "ideal_percent": 10.0, "gap_percent": 12.2},
        },
    }
    base.update(overrides)
    return base


def test_should_defer_window_closed() -> None:
    """window_status=JANELA_FECHADA -> DeferReason(code='window_closed', next_ideal_date set)."""
    situacao = _build_situacao(window_status="JANELA_FECHADA")
    now = datetime(2026, 5, 15, 15, 0, 0, tzinfo=TZ_BR)
    result = decision_mod.should_defer(situacao, now=now)
    assert result is not None
    assert result.code == "window_closed"
    assert result.next_ideal_date is not None
    # Next ideal date must be in ISO format
    datetime.fromisoformat(result.next_ideal_date)
    assert "JANELA_FECHADA" in result.message or "fechada" in result.message.lower()


def test_should_defer_posted_today() -> None:
    """days_since_last_post=0 -> DeferReason(code='posted_today')."""
    situacao = _build_situacao(days_since_last_post=0)
    now = datetime(2026, 5, 15, 9, 0, 0, tzinfo=TZ_BR)
    result = decision_mod.should_defer(situacao, now=now)
    assert result is not None
    assert result.code == "posted_today"


def test_should_defer_pillars_saturated() -> None:
    """All gaps empty AND all gap_percent >= 0 -> DeferReason(code='pillars_saturated')."""
    situacao = _build_situacao(
        gaps=[],
        pillar_distribution_30d={
            "automacao": {"count": 3, "percent": 30.0, "ideal_percent": 30.0, "gap_percent": 0.0},
            "bi_dados": {"count": 5, "percent": 42.0, "ideal_percent": 40.0, "gap_percent": 2.0},
            "carreira": {"count": 2, "percent": 21.0, "ideal_percent": 20.0, "gap_percent": 1.0},
            "tendencias": {"count": 1, "percent": 11.0, "ideal_percent": 10.0, "gap_percent": 1.0},
        },
    )
    now = datetime(2026, 5, 15, 9, 0, 0, tzinfo=TZ_BR)
    result = decision_mod.should_defer(situacao, now=now)
    assert result is not None
    assert result.code == "pillars_saturated"


def test_should_not_defer_when_window_ideal_and_gaps_present() -> None:
    """JANELA_IDEAL + days_since_last_post=21 + gaps non-empty -> None (proceed)."""
    situacao = _build_situacao()
    now = datetime(2026, 5, 15, 9, 0, 0, tzinfo=TZ_BR)
    result = decision_mod.should_defer(situacao, now=now)
    assert result is None


def test_should_defer_stale_scrape() -> None:
    """days_since_last_scrape > 7 -> DeferReason(code='stale_scrape')."""
    situacao = _build_situacao(days_since_last_scrape=10)
    now = datetime(2026, 5, 15, 9, 0, 0, tzinfo=TZ_BR)
    result = decision_mod.should_defer(situacao, now=now)
    assert result is not None
    assert result.code == "stale_scrape"
