"""Audience themes — re-uso da extracao de comments do analyst.

Phase 2a ja implementou `count_audience_themes` em app/analyst/themes.py:
tokeniza comments, filtra stopwords PT-BR + LinkedIn-domain, retorna Counter.

Phase 3 reusa essa funcao puxando os comments do DB ao inves de receber lista
em memoria. Adiciona engagement aware: theme word peso pelas reactions do
comment que originou.

Note: v1 simples ainda count-only (sem ranqueamento por reactions) — fix
adicionado quando dataset crescer pra justificar (P6).
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from app.analyst.themes import count_audience_themes


def top_audience_themes(db_path: Path, *, top_k: int = 10) -> list[dict[str, Any]]:
    """Extrai top-K temas dos comments_received via reuso de analyst.themes.

    Args:
        db_path: caminho do sqlite3.
        top_k: quantos temas retornar (default 10).

    Returns:
        Lista [{word, count}] ordenada por count desc; vazia se 0 comments.
    """
    if not db_path.exists():
        return []

    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(
            "SELECT text FROM comments_received WHERE text IS NOT NULL AND text != ''"
        ).fetchall()
    finally:
        conn.close()

    if not rows:
        return []

    comment_texts = [row[0] for row in rows]
    return count_audience_themes(comment_texts, top_k=top_k)
