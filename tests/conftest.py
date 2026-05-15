"""Shared pytest fixtures for the test suite."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest


@pytest.fixture()
def fresh_db(tmp_path: Path) -> Path:
    """Provision an empty DB with the current schema applied. Per-test isolation."""
    db = tmp_path / "test.sqlite3"
    schema_sql = Path("app/db/schema.sql").read_text(encoding="utf-8")
    conn = sqlite3.connect(db)
    conn.executescript(schema_sql)
    conn.commit()
    conn.close()
    return db
