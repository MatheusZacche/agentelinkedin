"""Tests for app/analytics/hooks.py and app/analytics/themes.py."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from app.analytics.hooks import _extract_hook, top_hooks_by_engagement
from app.analytics.themes import top_audience_themes


# ---------------------------------------------------------------------------
# _extract_hook — pure helper
# ---------------------------------------------------------------------------


def test_extract_hook_returns_first_non_empty_line() -> None:
    assert _extract_hook("first line\nsecond line") == "first line"


def test_extract_hook_skips_leading_blank_lines() -> None:
    assert _extract_hook("\n\n  \nactual hook") == "actual hook"


def test_extract_hook_truncates_long_hooks() -> None:
    long_text = "a" * 200
    out = _extract_hook(long_text, max_chars=140)
    assert len(out) <= 140
    assert out.endswith("...")


def test_extract_hook_empty_string() -> None:
    assert _extract_hook("") == ""


def test_extract_hook_only_whitespace() -> None:
    assert _extract_hook("   \n\n  ") == ""


# ---------------------------------------------------------------------------
# top_hooks_by_engagement — uses fresh_db
# ---------------------------------------------------------------------------


def _seed_post(
    conn: sqlite3.Connection,
    *,
    post_id: str,
    text: str,
    reactions: int = 0,
    comments: int = 0,
    impressions: int = 100,
    posted_at: str = "2026-04-22T13:00:00+00:00",
) -> None:
    conn.execute(
        """INSERT INTO posts(post_id, url, posted_at, text, media_type, scraped_at)
           VALUES(?, ?, ?, ?, 'text', ?)""",
        (post_id, f"https://example/{post_id}", posted_at, text, posted_at),
    )
    conn.execute(
        """INSERT INTO post_metrics(post_id, captured_at, reactions, comments, shares, impressions)
           VALUES(?, ?, ?, ?, 0, ?)""",
        (post_id, posted_at, reactions, comments, impressions),
    )
    conn.commit()


def test_top_hooks_returns_empty_when_db_missing(tmp_path: Path) -> None:
    assert top_hooks_by_engagement(tmp_path / "missing.sqlite3") == []


def test_top_hooks_returns_empty_when_no_posts(fresh_db: Path) -> None:
    assert top_hooks_by_engagement(fresh_db) == []


def test_top_hooks_ranks_by_engagement_desc(fresh_db: Path) -> None:
    conn = sqlite3.connect(fresh_db)
    try:
        _seed_post(conn, post_id="low", text="Hook fraco\nbody", reactions=1)
        _seed_post(conn, post_id="high", text="Hook forte\nbody", reactions=50, comments=10)
    finally:
        conn.close()

    out = top_hooks_by_engagement(fresh_db)
    assert out[0]["post_id"] == "high"
    assert out[0]["hook"] == "Hook forte"
    assert out[0]["engagement_rate"] > out[1]["engagement_rate"]


def test_top_hooks_respects_top_k(fresh_db: Path) -> None:
    conn = sqlite3.connect(fresh_db)
    try:
        for i in range(5):
            _seed_post(conn, post_id=f"P{i}", text=f"Hook {i}\nbody", reactions=i + 1)
    finally:
        conn.close()

    out = top_hooks_by_engagement(fresh_db, top_k=3)
    assert len(out) == 3


def test_top_hooks_includes_full_metadata(fresh_db: Path) -> None:
    conn = sqlite3.connect(fresh_db)
    try:
        _seed_post(
            conn,
            post_id="A",
            text="Primeiro hook\nresto",
            reactions=30,
            comments=5,
            posted_at="2026-04-22T13:00:00+00:00",
        )
    finally:
        conn.close()

    out = top_hooks_by_engagement(fresh_db)
    assert out[0]["reactions"] == 30
    assert out[0]["comments"] == 5
    assert out[0]["posted_at"] == "2026-04-22T13:00:00+00:00"


# ---------------------------------------------------------------------------
# top_audience_themes — uses fresh_db + analyst.themes reuse
# ---------------------------------------------------------------------------


def _seed_comment(
    conn: sqlite3.Connection,
    *,
    comment_id: str,
    post_id: str,
    text: str,
) -> None:
    """Insert post (if missing) + comment row."""
    conn.execute(
        """INSERT OR IGNORE INTO posts(post_id, url, posted_at, text, media_type, scraped_at)
           VALUES(?, ?, ?, ?, 'text', ?)""",
        (
            post_id,
            f"https://example/{post_id}",
            "2026-04-22T13:00:00+00:00",
            "parent post",
            "2026-04-22T13:00:00+00:00",
        ),
    )
    conn.execute(
        """INSERT INTO comments_received(comment_id, post_id, author, text)
           VALUES(?, ?, ?, ?)""",
        (comment_id, post_id, "alguem", text),
    )
    conn.commit()


def test_top_themes_returns_empty_when_db_missing(tmp_path: Path) -> None:
    assert top_audience_themes(tmp_path / "missing.sqlite3") == []


def test_top_themes_returns_empty_when_no_comments(fresh_db: Path) -> None:
    assert top_audience_themes(fresh_db) == []


def test_top_themes_extracts_words_from_comments(fresh_db: Path) -> None:
    conn = sqlite3.connect(fresh_db)
    try:
        _seed_comment(
            conn,
            comment_id="c1",
            post_id="p1",
            text="Excelente reflexao sobre carreira junior em dados",
        )
        _seed_comment(
            conn,
            comment_id="c2",
            post_id="p1",
            text="Carreira junior e dificil mas vale a pena",
        )
    finally:
        conn.close()

    out = top_audience_themes(fresh_db)
    words = {item["word"] for item in out}
    assert "carreira" in words
    assert "junior" in words


def test_top_themes_respects_top_k(fresh_db: Path) -> None:
    conn = sqlite3.connect(fresh_db)
    try:
        _seed_comment(
            conn,
            comment_id="c1",
            post_id="p1",
            text="palavra1 palavra2 palavra3 palavra4 palavra5",
        )
    finally:
        conn.close()

    out = top_audience_themes(fresh_db, top_k=2)
    assert len(out) <= 2
