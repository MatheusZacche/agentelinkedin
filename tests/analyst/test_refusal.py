"""Testes de app.analyst.refusal.check_db_state (RZON-04).

Two-tier: empty antes de stale (Pitfall 8). DB inexistente -> raise.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

refusal = pytest.importorskip("app.analyst.refusal")


def test_db_empty_returns_db_empty_state(fresh_db: Path) -> None:
    # Arrange: fresh_db tem schema mas 0 posts
    # Act
    status, info = refusal.check_db_state(fresh_db)
    # Assert
    assert status == "db_empty"
    assert info.get("days_since_last_scrape") is None


def test_db_with_fresh_posts_returns_ok(populated_db: Path) -> None:
    status, info = refusal.check_db_state(populated_db)
    assert status == "ok"
    assert info["days_since_last_scrape"] == 0


def _shift_scraped_at(db_path: Path, days_ago: int) -> None:
    new_value = (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat()
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("UPDATE posts SET scraped_at = ?", (new_value,))
        conn.commit()
    finally:
        conn.close()


def test_db_stale_at_8_days_returns_db_stale(populated_db: Path) -> None:
    _shift_scraped_at(populated_db, 8)
    status, info = refusal.check_db_state(populated_db)
    assert status == "db_stale"
    assert info["days_since_last_scrape"] == 8


def test_db_stale_at_7_days_returns_ok_boundary(populated_db: Path) -> None:
    """D-2a-04: '>7d' e o trigger; 7d exato ainda passa como ok."""
    _shift_scraped_at(populated_db, 7)
    status, _ = refusal.check_db_state(populated_db)
    assert status == "ok"


def test_db_path_does_not_exist_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        refusal.check_db_state(tmp_path / "nonexistent.sqlite3")
