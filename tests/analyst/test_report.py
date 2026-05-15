"""Testes de app.analyst.report (RZON-02, RZON-05).

Pitfall 2 (zero-posts-30d safe), frozen-immutable contract (espelha LoadReport),
schema D-2a-07/08, TZ-aware now, weekday_pt.
"""
from __future__ import annotations

import dataclasses
import sqlite3
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

report = pytest.importorskip("app.analyst.report")

CANONICAL_PILARES = Path("tests/fixtures/pilares_sample.yaml")
TZ_BR = ZoneInfo("America/Sao_Paulo")


def test_situacao_report_is_frozen_immutable() -> None:
    """Frozen dataclass: espelha LoadReport (app/loaders/activity.py)."""
    rep = report.SituacaoReport(status="ok", now="2026-05-15T09:00:00-03:00")
    with pytest.raises(dataclasses.FrozenInstanceError):
        rep.status = "refused"  # type: ignore[misc]


def test_situacao_schema_has_all_required_fields(populated_db: Path) -> None:
    """RZON-02: 14 chaves do schema D-2a-07/08."""
    result = report.build(
        populated_db, CANONICAL_PILARES, datetime(2026, 5, 15, 9, 0, tzinfo=TZ_BR), top_k=5
    )
    data = asdict(result)
    expected = {
        "status", "now", "weekday", "weekday_pt",
        "window_status", "window_message",
        "days_since_last_scrape", "last_post", "days_since_last_post",
        "pillar_distribution_30d", "gaps", "top_hooks_30d",
        "audience_themes", "top_k_posts",
    }
    assert expected.issubset(set(data.keys()))


def test_pillar_distribution_30d_has_all_four_pilares_plus_unknown(populated_db: Path) -> None:
    result = report.build(
        populated_db, CANONICAL_PILARES, datetime(2026, 5, 15, 9, 0, tzinfo=TZ_BR), top_k=5
    )
    dist = result.pillar_distribution_30d
    assert set(dist.keys()) == {"automacao", "bi_dados", "carreira", "tendencias", "unknown"}


def test_pillar_distribution_30d_entries_have_count_percent_ideal_gap(populated_db: Path) -> None:
    result = report.build(
        populated_db, CANONICAL_PILARES, datetime(2026, 5, 15, 9, 0, tzinfo=TZ_BR), top_k=5
    )
    for entry in result.pillar_distribution_30d.values():
        assert {"count", "percent", "ideal_percent", "gap_percent"} <= set(entry.keys())


def test_gaps_filters_only_negative_below_minus_5(populated_db: Path) -> None:
    result = report.build(
        populated_db, CANONICAL_PILARES, datetime(2026, 5, 15, 9, 0, tzinfo=TZ_BR), top_k=5
    )
    for gap in result.gaps:
        assert gap["gap_percent"] < -5
        assert gap["severity"] in {"medium", "high"}


def test_top_k_excludes_unknown(populated_db: Path) -> None:
    """RZON-05: top_k_posts nunca contem unknown."""
    result = report.build(
        populated_db, CANONICAL_PILARES, datetime(2026, 5, 15, 9, 0, tzinfo=TZ_BR), top_k=5
    )
    for item in result.top_k_posts:
        assert item["pilar"] != "unknown"
        assert item["pilar"] is not None


def test_top_k_ordered_desc_by_engagement_rate(populated_db: Path) -> None:
    result = report.build(
        populated_db, CANONICAL_PILARES, datetime(2026, 5, 15, 9, 0, tzinfo=TZ_BR), top_k=5
    )
    rates = [item["engagement_rate"] for item in result.top_k_posts]
    assert rates == sorted(rates, reverse=True)


def test_top_k_respects_K_parameter(populated_db: Path) -> None:
    result = report.build(
        populated_db, CANONICAL_PILARES, datetime(2026, 5, 15, 9, 0, tzinfo=TZ_BR), top_k=3
    )
    assert len(result.top_k_posts) <= 3


def test_top_k_hook_first_line_truncated(populated_db: Path) -> None:
    """v1 simplification: hook_first_line truncado a 200 chars."""
    result = report.build(
        populated_db, CANONICAL_PILARES, datetime(2026, 5, 15, 9, 0, tzinfo=TZ_BR), top_k=5
    )
    for item in result.top_k_posts:
        assert len(item["hook_first_line"]) <= 200


def test_zero_posts_30d_does_not_raise(fresh_db: Path) -> None:
    """Pitfall 2: 0 posts em 30d -> percent 0.0, sem ZeroDivisionError."""
    # Arrange: insere 1 post com posted_at > 30d ago para forcar count=0 dentro da janela
    old_iso = (datetime.now(timezone.utc) - timedelta(days=60)).isoformat()
    now_iso = datetime.now(timezone.utc).isoformat()
    conn = sqlite3.connect(fresh_db)
    try:
        conn.execute(
            "INSERT INTO posts (post_id, url, posted_at, text, media_type, scraped_at) "
            "VALUES ('urn:li:activity:old-1', 'http://x', ?, 'texto antigo', 'text', ?)",
            (old_iso, now_iso),
        )
        conn.commit()
    finally:
        conn.close()
    # Act + Assert: nao deve raise
    result = report.build(
        fresh_db, CANONICAL_PILARES, datetime(2026, 5, 15, 9, 0, tzinfo=TZ_BR), top_k=5
    )
    for entry in result.pillar_distribution_30d.values():
        assert entry["percent"] == 0.0 or entry["count"] == 0


def test_audience_themes_returns_list_of_word_count_dicts(populated_db: Path) -> None:
    result = report.build(
        populated_db, CANONICAL_PILARES, datetime(2026, 5, 15, 9, 0, tzinfo=TZ_BR), top_k=5
    )
    for item in result.audience_themes:
        assert "word" in item
        assert "count" in item
        assert isinstance(item["count"], int)


def test_audience_themes_limited_to_10(populated_db: Path) -> None:
    result = report.build(
        populated_db, CANONICAL_PILARES, datetime(2026, 5, 15, 9, 0, tzinfo=TZ_BR), top_k=5
    )
    assert len(result.audience_themes) <= 10


def test_now_iso_includes_timezone(populated_db: Path) -> None:
    result = report.build(
        populated_db, CANONICAL_PILARES, datetime(2026, 5, 15, 9, 0, tzinfo=TZ_BR), top_k=5
    )
    assert "+" in result.now or "-" in result.now.split("T", 1)[1]


def test_weekday_pt_is_portuguese(populated_db: Path) -> None:
    result = report.build(
        populated_db, CANONICAL_PILARES, datetime(2026, 5, 15, 9, 0, tzinfo=TZ_BR), top_k=5
    )
    assert result.weekday_pt in {
        "segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo",
    }
