"""Unit tests for app.loaders.activity. No browser, no LinkedIn.

Cobertura: METRICS-01 / METRICS-02 / SCRAPE-03 (loader path) + D-10/D-11/D-12.
Fixture `fresh_db` vem de tests/conftest.py.
"""
from __future__ import annotations

import dataclasses
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app import repo
from app.loaders.activity import load_activity_json, LoadReport


CANONICAL_FIXTURE = Path("tests/fixtures/activity_sample.json")


def _write_json(path: Path, payload: dict) -> Path:
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def _count_metric_rows(db: Path) -> int:
    conn = sqlite3.connect(db)
    try:
        return conn.execute("SELECT COUNT(*) FROM post_metrics").fetchone()[0]
    finally:
        conn.close()


def _count_comment_rows(db: Path) -> int:
    conn = sqlite3.connect(db)
    try:
        return conn.execute("SELECT COUNT(*) FROM comments_received").fetchone()[0]
    finally:
        conn.close()


def test_loader_upserts_posts_idempotent(fresh_db: Path) -> None:
    """METRICS-02: load 2x nao duplica posts (upsert idempotente)."""
    r1 = load_activity_json(CANONICAL_FIXTURE, fresh_db)
    assert r1.succeeded
    assert r1.posts_upserted == 3

    r2 = load_activity_json(CANONICAL_FIXTURE, fresh_db)
    assert r2.succeeded
    assert r2.posts_upserted == 3
    assert len(repo.list_posts(db_path=fresh_db)) == 3


def test_metric_appended_on_first_load(fresh_db: Path) -> None:
    """METRICS-01: snapshot inserido por post na primeira carga."""
    r = load_activity_json(CANONICAL_FIXTURE, fresh_db)
    assert r.metrics_appended == 3
    assert r.metrics_skipped_duplicate == 0
    assert _count_metric_rows(fresh_db) == 3


def test_dedupe_skips_within_window_when_values_identical(fresh_db: Path) -> None:
    """D-11: segundo load imediato deve dedupar todas as 3 metricas."""
    load_activity_json(CANONICAL_FIXTURE, fresh_db)
    r2 = load_activity_json(CANONICAL_FIXTURE, fresh_db)
    assert r2.metrics_appended == 0
    assert r2.metrics_skipped_duplicate == 3
    assert _count_metric_rows(fresh_db) == 3


def test_dedupe_appends_when_values_change(fresh_db: Path, tmp_path: Path) -> None:
    """D-11: novo snapshot quando valores mudam."""
    load_activity_json(CANONICAL_FIXTURE, fresh_db)

    payload = json.loads(CANONICAL_FIXTURE.read_text(encoding="utf-8"))
    payload["posts"] = [payload["posts"][0]]
    payload["posts"][0]["reactions"] = 99  # mudou
    payload["count"] = 1
    modified = _write_json(tmp_path / "modified.json", payload)

    r = load_activity_json(modified, fresh_db)
    assert r.metrics_appended == 1
    assert r.metrics_skipped_duplicate == 0
    assert _count_metric_rows(fresh_db) == 4  # 3 originais + 1 novo


def test_dedupe_appends_when_window_expired(fresh_db: Path) -> None:
    """D-11: snapshot novo quando ultima captura fora da janela."""
    load_activity_json(CANONICAL_FIXTURE, fresh_db)

    old_ts = (datetime.now(timezone.utc) - timedelta(hours=48)).isoformat()
    conn = sqlite3.connect(fresh_db)
    try:
        conn.execute("UPDATE post_metrics SET captured_at = ?", (old_ts,))
        conn.commit()
    finally:
        conn.close()

    r = load_activity_json(CANONICAL_FIXTURE, fresh_db)
    assert r.metrics_appended == 3
    assert r.metrics_skipped_duplicate == 0
    assert _count_metric_rows(fresh_db) == 6  # 3 antigos + 3 novos


def test_comments_insert_or_ignore(fresh_db: Path) -> None:
    """D-12 + SCRAPE-03 loader path: segundo load nao duplica comentarios."""
    r1 = load_activity_json(CANONICAL_FIXTURE, fresh_db)
    total_comments = sum(
        len(p.get("comments_list") or [])
        for p in json.loads(CANONICAL_FIXTURE.read_text(encoding="utf-8"))["posts"]
    )
    assert r1.comments_inserted == total_comments
    assert r1.comments_skipped_duplicate == 0

    r2 = load_activity_json(CANONICAL_FIXTURE, fresh_db)
    assert r2.comments_inserted == 0
    assert r2.comments_skipped_duplicate == total_comments
    assert _count_comment_rows(fresh_db) == total_comments


def test_loader_aborts_on_missing_json(fresh_db: Path) -> None:
    r = load_activity_json(Path("/tmp/__nao_existe__.json"), fresh_db)
    assert not r.succeeded
    assert r.aborted_reason is not None
    assert "nao existe" in r.aborted_reason


def test_loader_aborts_on_empty_posts(fresh_db: Path, tmp_path: Path) -> None:
    empty = _write_json(tmp_path / "empty.json", {"count": 0, "posts": []})
    r = load_activity_json(empty, fresh_db)
    assert not r.succeeded
    assert r.aborted_reason is not None
    assert "vazio" in r.aborted_reason


def test_loader_handles_missing_critical_field_with_warning(
    fresh_db: Path, tmp_path: Path
) -> None:
    """Defense-in-depth: post sem 'text' e pulado com warning, nao raise."""
    payload = {
        "count": 2,
        "posts": [
            {
                "post_id": "urn:li:activity:7012345001",
                "url": "https://example.com/1",
                "posted_at": "2026-05-12T14:00:00Z",
                "text": "post valido",
                "media_type": "text",
                "reactions": 1,
                "comments": 0,
                "shares": 0,
                "impressions": None,
                "comments_list": [],
            },
            {
                "post_id": "urn:li:activity:7012345bad",
                "url": "https://example.com/bad",
                "posted_at": "2026-05-12T14:00:00Z",
                "media_type": "text",
                "comments_list": [],
            },
        ],
    }
    p = _write_json(tmp_path / "partial.json", payload)
    r = load_activity_json(p, fresh_db)
    assert r.succeeded
    assert r.posts_upserted == 1
    assert len(r.warnings) >= 1
    assert any("text" in w for w in r.warnings)
    assert len(repo.list_posts(db_path=fresh_db)) == 1


def test_load_report_is_frozen_immutable() -> None:
    """LoadReport (D-10) e frozen — nao da pra mutar."""
    r = LoadReport(posts_upserted=3, warnings=("x",))
    with pytest.raises(dataclasses.FrozenInstanceError):
        r.posts_upserted = 99  # type: ignore[misc]
    # warnings ja e tuple, immutavel por construcao
    assert isinstance(r.warnings, tuple)
