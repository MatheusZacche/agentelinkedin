"""Tests for app/analytics/hours.py."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from app.analytics.hours import _WEEKDAY_PT, best_hours


def _seed_post(
    conn: sqlite3.Connection,
    *,
    post_id: str,
    posted_at: str,
    text: str = "post body",
    reactions: int = 0,
    comments: int = 0,
    shares: int = 0,
    impressions: int | None = 100,
) -> None:
    """Insert one post + one metrics row that will surface in post_engagement view."""
    conn.execute(
        """INSERT INTO posts(post_id, url, posted_at, text, media_type, scraped_at)
           VALUES(?, ?, ?, ?, 'text', ?)""",
        (post_id, f"https://example/{post_id}", posted_at, text, posted_at),
    )
    conn.execute(
        """INSERT INTO post_metrics(post_id, captured_at, reactions, comments, shares, impressions)
           VALUES(?, ?, ?, ?, ?, ?)""",
        (post_id, posted_at, reactions, comments, shares, impressions),
    )
    conn.commit()


def test_best_hours_returns_empty_when_db_missing(tmp_path: Path) -> None:
    out = best_hours(tmp_path / "missing.sqlite3")
    assert out == []


def test_best_hours_returns_empty_when_no_posts(fresh_db: Path) -> None:
    out = best_hours(fresh_db)
    assert out == []


def test_best_hours_ranks_by_avg_engagement_desc(fresh_db: Path) -> None:
    conn = sqlite3.connect(fresh_db)
    try:
        # Bucket A (quarta 10h local = 13h UTC): 1 post low engagement
        _seed_post(
            conn,
            post_id="A",
            posted_at="2026-04-22T13:00:00+00:00",
            reactions=1,
        )
        # Bucket B (sexta 14h local = 17h UTC): 1 post high engagement
        _seed_post(
            conn,
            post_id="B",
            posted_at="2026-04-24T17:00:00+00:00",
            reactions=50,
            comments=10,
        )
    finally:
        conn.close()

    out = best_hours(fresh_db)
    assert len(out) == 2
    assert out[0]["avg_engagement_rate"] > out[1]["avg_engagement_rate"]
    assert out[0]["sample_post_ids"] == ["B"]


def test_best_hours_groups_same_bucket(fresh_db: Path) -> None:
    conn = sqlite3.connect(fresh_db)
    try:
        # Both posts same weekday + hour-of-day local (segunda 9h local = 12h UTC)
        _seed_post(
            conn,
            post_id="A",
            posted_at="2026-04-20T12:00:00+00:00",
            reactions=10,
        )
        _seed_post(
            conn,
            post_id="B",
            posted_at="2026-04-27T12:30:00+00:00",
            reactions=20,
        )
    finally:
        conn.close()

    out = best_hours(fresh_db)
    assert len(out) == 1
    assert out[0]["post_count"] == 2
    # AVG of (0.10) and (0.20) = 0.15
    assert abs(out[0]["avg_engagement_rate"] - 0.15) < 0.001


def test_best_hours_excludes_null_engagement(fresh_db: Path) -> None:
    """Posts with no impressions still get engagement_rate via NULLIF guard;
    only fully-null rows are excluded."""
    conn = sqlite3.connect(fresh_db)
    try:
        _seed_post(
            conn,
            post_id="A",
            posted_at="2026-04-22T13:00:00+00:00",
            reactions=5,
            impressions=None,  # view uses MAX(COALESCE(0), 100) so falls back to 100
        )
    finally:
        conn.close()

    out = best_hours(fresh_db)
    assert len(out) == 1
    assert out[0]["avg_engagement_rate"] > 0


def test_best_hours_respects_top_k_limit(fresh_db: Path) -> None:
    conn = sqlite3.connect(fresh_db)
    try:
        for i in range(5):
            _seed_post(
                conn,
                post_id=f"P{i}",
                posted_at=f"2026-04-2{i}T{10 + i}:00:00+00:00",
                reactions=i + 1,
            )
    finally:
        conn.close()

    out = best_hours(fresh_db, top_k=3)
    assert len(out) == 3


def test_best_hours_weekday_pt_mapping_complete() -> None:
    """Sanity: weekday 0-6 all have PT abbreviations."""
    for i in range(7):
        assert _WEEKDAY_PT[i] in {
            "domingo",
            "segunda",
            "terca",
            "quarta",
            "quinta",
            "sexta",
            "sabado",
        }


def test_best_hours_weekday_pt_in_output(fresh_db: Path) -> None:
    """Verify output includes weekday_pt (legible string)."""
    conn = sqlite3.connect(fresh_db)
    try:
        # 2026-04-24 is a Friday (UTC); in local SP it's also Friday at 14h (17h UTC - 3)
        _seed_post(
            conn,
            post_id="A",
            posted_at="2026-04-24T17:00:00+00:00",
            reactions=10,
        )
    finally:
        conn.close()

    out = best_hours(fresh_db)
    assert out[0]["weekday_pt"] == "sexta"
    assert out[0]["hour"] == 14
