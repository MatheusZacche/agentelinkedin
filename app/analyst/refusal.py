"""DB stale detection.

Two-tier check (RZON-04 + D-2a-04). Pitfall 8: empty check ANTES de stale
(MAX em empty seria NULL). SQL julianday() em vez de Python parse evita
ISO Z-suffix bug (precedente repo.py).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from app.repo import _connect


def check_db_state(db_path: Path) -> tuple[str, dict[str, Any]]:
    """Two-tier DB state probe (D-2a-04 + RZON-04).

    Returns:
      ('ok',       {'days_since_last_scrape': N})
      ('db_empty', {'days_since_last_scrape': None})
      ('db_stale', {'days_since_last_scrape': N})

    Pitfall 8: count(*) check antes de MAX(scraped_at). Em DB vazio,
    MAX retorna NULL e quebraria a comparacao Python; abortando cedo
    via empty branch evita o caso.

    Raises FileNotFoundError (propaga de _connect) se DB nao existe.
    """
    conn = _connect(db_path)
    try:
        # Tier 1: empty check (Pitfall 8)
        count_row = conn.execute("SELECT COUNT(*) FROM posts").fetchone()
        count = count_row[0]
        if count == 0:
            return ("db_empty", {"days_since_last_scrape": None})

        # Tier 2: stale check via SQL julianday — evita Python ISO Z-suffix parse
        days_row = conn.execute(
            "SELECT CAST(julianday('now') - julianday(MAX(scraped_at)) AS INTEGER) "
            "FROM posts"
        ).fetchone()
        days = days_row[0]
        # Boundary 7d strict (D-2a-04): 7d exato e ok, 8d virou stale.
        if days > 7:
            return ("db_stale", {"days_since_last_scrape": days})
        return ("ok", {"days_since_last_scrape": days})
    finally:
        conn.close()
