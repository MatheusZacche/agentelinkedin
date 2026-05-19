"""Inicializa o SQLite local rodando o schema.sql.

Uso:
    python scripts/init_db.py
    python scripts/init_db.py --db data/linkedin.sqlite3 --schema app/db/schema.sql

Idempotente: roda contra DB novo OU existente. Aplica migracoes incrementais
(ADD COLUMN pra drafts) detectando colunas faltantes via PRAGMA table_info.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

# P6 LEARN-01/02: colunas adicionadas em DBs criados antes da Phase 6.
# SQLite < 3.35 nao suporta `ADD COLUMN IF NOT EXISTS`; checamos table_info.
_DRAFTS_MIGRATIONS = (
    ("predicted_engagement", "REAL"),
    ("predicted_at", "TEXT"),
    ("published_url", "TEXT"),
)


def _migrate_drafts(conn: sqlite3.Connection) -> list[str]:
    """ADD COLUMN para colunas P6 ausentes. Retorna lista de colunas adicionadas."""
    existing = {row[1] for row in conn.execute("PRAGMA table_info(drafts)").fetchall()}
    added: list[str] = []
    for col, sqltype in _DRAFTS_MIGRATIONS:
        if col not in existing:
            conn.execute(f"ALTER TABLE drafts ADD COLUMN {col} {sqltype}")
            added.append(col)
    return added


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("data/linkedin.sqlite3"))
    ap.add_argument("--schema", type=Path, default=Path("app/db/schema.sql"))
    args = ap.parse_args()

    args.db.parent.mkdir(parents=True, exist_ok=True)
    sql = args.schema.read_text(encoding="utf-8")
    conn = sqlite3.connect(args.db)
    try:
        conn.executescript(sql)
        added = _migrate_drafts(conn)
        conn.commit()
    finally:
        conn.close()
    if added:
        print(f"OK. DB atualizado em {args.db} (colunas adicionadas: {', '.join(added)})")
    else:
        print(f"OK. DB criado/atualizado em {args.db}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
