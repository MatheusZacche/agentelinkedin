"""Testes da VIEW post_engagement (METRICS-03).

Cobertura:
  - Formula correta com impressions (denominador real)
  - Latest snapshot apenas (window function ROW_NUMBER por captured_at DESC)
  - Floor 100 quando impressions e NULL
  - Floor 100 quando impressions < 100
  - Posts sem snapshot algum nao aparecem (JOIN exclui)

Fixture `fresh_db` vem de tests/conftest.py.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest


def _insert_post(conn: sqlite3.Connection, post_id: str, posted_at: str = "2026-05-01T10:00:00Z") -> None:
    conn.execute(
        "INSERT INTO posts (post_id, posted_at, text, media_type, scraped_at) "
        "VALUES (?, ?, ?, 'text', ?)",
        (post_id, posted_at, "exemplo", "2026-05-14T10:00:00Z"),
    )


def _insert_metric(
    conn: sqlite3.Connection,
    post_id: str,
    captured_at: str,
    reactions: int,
    comments: int,
    shares: int,
    impressions: int | None,
) -> None:
    conn.execute(
        "INSERT INTO post_metrics (post_id, captured_at, reactions, comments, shares, impressions) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (post_id, captured_at, reactions, comments, shares, impressions),
    )


def test_view_uses_latest_snapshot_only(fresh_db: Path) -> None:
    conn = sqlite3.connect(fresh_db)
    conn.row_factory = sqlite3.Row
    try:
        _insert_post(conn, "urn:li:activity:1")
        _insert_metric(conn, "urn:li:activity:1", "2026-05-10T10:00:00Z", 10, 1, 0, 1000)
        _insert_metric(conn, "urn:li:activity:1", "2026-05-12T10:00:00Z", 50, 5, 2, 2000)
        conn.commit()

        row = conn.execute(
            "SELECT * FROM post_engagement WHERE post_id = ?", ("urn:li:activity:1",)
        ).fetchone()

        assert row is not None
        assert row["reactions"] == 50
        assert row["comments"] == 5
        assert row["shares"] == 2
        assert row["impressions"] == 2000
        assert row["metrics_captured_at"] == "2026-05-12T10:00:00Z"
    finally:
        conn.close()


def test_view_formula_correct_with_impressions(fresh_db: Path) -> None:
    conn = sqlite3.connect(fresh_db)
    conn.row_factory = sqlite3.Row
    try:
        _insert_post(conn, "urn:li:activity:2")
        _insert_metric(conn, "urn:li:activity:2", "2026-05-12T10:00:00Z", 50, 5, 2, 2000)
        conn.commit()

        row = conn.execute(
            "SELECT engagement_rate FROM post_engagement WHERE post_id = ?",
            ("urn:li:activity:2",),
        ).fetchone()

        # (50 + 5*5 + 10*2) / 2000 = 95/2000 = 0.0475
        assert row["engagement_rate"] == pytest.approx(0.0475, abs=1e-6)
    finally:
        conn.close()


def test_view_handles_null_impressions_floor_100(fresh_db: Path) -> None:
    conn = sqlite3.connect(fresh_db)
    conn.row_factory = sqlite3.Row
    try:
        _insert_post(conn, "urn:li:activity:3")
        _insert_metric(conn, "urn:li:activity:3", "2026-05-12T10:00:00Z", 10, 0, 0, None)
        conn.commit()

        row = conn.execute(
            "SELECT engagement_rate, impressions FROM post_engagement WHERE post_id = ?",
            ("urn:li:activity:3",),
        ).fetchone()

        # NULLIF(MAX(COALESCE(NULL,0), 100), 0) = 100 → 10/100 = 0.1
        assert row["impressions"] is None
        assert row["engagement_rate"] == pytest.approx(0.1, abs=1e-6)
    finally:
        conn.close()


def test_view_handles_low_impressions_floor_100(fresh_db: Path) -> None:
    conn = sqlite3.connect(fresh_db)
    conn.row_factory = sqlite3.Row
    try:
        _insert_post(conn, "urn:li:activity:4")
        _insert_metric(conn, "urn:li:activity:4", "2026-05-12T10:00:00Z", 10, 0, 0, 50)
        conn.commit()

        row = conn.execute(
            "SELECT engagement_rate FROM post_engagement WHERE post_id = ?",
            ("urn:li:activity:4",),
        ).fetchone()

        # MAX(50, 100) = 100 → 10/100 = 0.1 (nao 10/50 = 0.2)
        assert row["engagement_rate"] == pytest.approx(0.1, abs=1e-6)
    finally:
        conn.close()


def test_view_excludes_posts_without_metrics(fresh_db: Path) -> None:
    conn = sqlite3.connect(fresh_db)
    conn.row_factory = sqlite3.Row
    try:
        _insert_post(conn, "urn:li:activity:with-metrics")
        _insert_metric(
            conn, "urn:li:activity:with-metrics", "2026-05-12T10:00:00Z", 5, 0, 0, 100
        )
        _insert_post(conn, "urn:li:activity:no-metrics")
        conn.commit()

        rows = conn.execute(
            "SELECT post_id FROM post_engagement ORDER BY post_id"
        ).fetchall()

        ids = [r["post_id"] for r in rows]
        assert "urn:li:activity:with-metrics" in ids
        assert "urn:li:activity:no-metrics" not in ids
    finally:
        conn.close()
