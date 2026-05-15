"""PostRepo — gateway unico pra persistencia SQLite.

Pattern adaptado do `app/repo.py` do buscarv. Mantem regra: o repo nao expoe
detalhes de SQL pro resto da app; chamador trabalha com dicts/dataclasses.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path("data/linkedin.sqlite3")

VALID_DRAFT_STATUSES = frozenset({"generated", "approved", "published", "discarded"})
VALID_MEDIA_TYPES = frozenset({"text", "image", "carousel", "video", "article"})


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    if not db_path.exists():
        raise FileNotFoundError(
            f"DB nao existe em {db_path}. Rode `python scripts/init_db.py` primeiro."
        )
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


# === Posts =====================================================================

def upsert_post(
    post_id: str,
    *,
    url: str | None,
    posted_at: str,
    text: str,
    media_type: str = "text",
    theme: str | None = None,
    hook_pattern: str | None = None,
    db_path: Path = DEFAULT_DB_PATH,
) -> None:
    if media_type not in VALID_MEDIA_TYPES:
        raise ValueError(f"media_type invalido: {media_type}")
    conn = _connect(db_path)
    try:
        conn.execute(
            """
            INSERT INTO posts (post_id, url, posted_at, text, media_type, theme, hook_pattern, scraped_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(post_id) DO UPDATE SET
                url=excluded.url,
                text=excluded.text,
                media_type=excluded.media_type,
                theme=COALESCE(excluded.theme, posts.theme),
                hook_pattern=COALESCE(excluded.hook_pattern, posts.hook_pattern),
                scraped_at=excluded.scraped_at
            """,
            (post_id, url, posted_at, text, media_type, theme, hook_pattern, _now_iso()),
        )
        conn.commit()
    finally:
        conn.close()


def list_posts(limit: int = 50, db_path: Path = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM posts ORDER BY posted_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# === Drafts ====================================================================

def create_draft(
    *,
    text: str,
    theme: str | None = None,
    hook_pattern: str | None = None,
    notes: str | None = None,
    db_path: Path = DEFAULT_DB_PATH,
) -> int:
    conn = _connect(db_path)
    try:
        cur = conn.execute(
            """
            INSERT INTO drafts (created_at, status, theme, hook_pattern, text, notes)
            VALUES (?, 'generated', ?, ?, ?, ?)
            """,
            (_now_iso(), theme, hook_pattern, text, notes),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def update_draft_status(draft_id: int, status: str, db_path: Path = DEFAULT_DB_PATH) -> None:
    if status not in VALID_DRAFT_STATUSES:
        raise ValueError(f"status invalido: {status}")
    conn = _connect(db_path)
    try:
        conn.execute(
            "UPDATE drafts SET status = ? WHERE draft_id = ?", (status, draft_id)
        )
        conn.commit()
    finally:
        conn.close()


def list_drafts(status: str | None = None, db_path: Path = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    conn = _connect(db_path)
    try:
        if status:
            rows = conn.execute(
                "SELECT * FROM drafts WHERE status = ? ORDER BY created_at DESC",
                (status,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM drafts ORDER BY created_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# === Metrics ===================================================================

def record_metric_snapshot(
    post_id: str,
    *,
    reactions: int | None,
    comments: int | None,
    shares: int | None,
    impressions: int | None,
    dedupe_window_hours: int = 24,
    db_path: Path = DEFAULT_DB_PATH,
) -> str:
    """D-11: snapshot append-or-skip com dedupe semantico no choke-point.

    Retorna 'appended' (INSERT feito) ou 'skipped' (ultimo snapshot dentro
    de dedupe_window_hours tem (reactions, comments, shares, impressions)
    identicos). UNICO entry-point para gravar post_metrics — record_metrics
    antigo (sem dedupe) foi removido para forcar callers a passarem por aqui.
    """
    from datetime import timedelta

    conn = _connect(db_path)
    try:
        row = conn.execute(
            "SELECT reactions, comments, shares, impressions, captured_at "
            "FROM post_metrics WHERE post_id = ? "
            "ORDER BY captured_at DESC LIMIT 1",
            (post_id,),
        ).fetchone()
        vals = (reactions, comments, shares, impressions)
        if row is not None:
            prev = (row["reactions"], row["comments"], row["shares"], row["impressions"])
            ca = row["captured_at"]
            if ca.endswith("Z"):
                ca = ca[:-1] + "+00:00"
            cutoff = datetime.now(timezone.utc) - timedelta(hours=dedupe_window_hours)
            if datetime.fromisoformat(ca) >= cutoff and prev == vals:
                return "skipped"
        conn.execute(
            "INSERT INTO post_metrics (post_id, captured_at, reactions, comments, shares, impressions) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (post_id, _now_iso(), reactions, comments, shares, impressions),
        )
        conn.commit()
        return "appended"
    finally:
        conn.close()


# === Comments ==================================================================

def insert_comment(
    comment_id: str,
    *,
    post_id: str,
    author: str | None,
    text: str,
    posted_at: str | None,
    reactions: int = 0,
    is_reply: int = 0,
    db_path: Path = DEFAULT_DB_PATH,
) -> bool:
    """D-12: idempotente via INSERT OR IGNORE no PK comment_id.

    Returns True se inseriu, False se duplicata.
    Loader (Wave 3) deve garantir len(text) < 6000 antes de chamar (T-06).
    """
    conn = _connect(db_path)
    try:
        cur = conn.execute(
            "INSERT OR IGNORE INTO comments_received "
            "(comment_id, post_id, author, text, posted_at, reactions, is_reply) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (comment_id, post_id, author, text, posted_at, reactions, is_reply),
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()
