"""Hook analytics — primeira linha de cada post correlacionada com engagement.

Heuristica simples: hook = primeira linha nao-vazia de posts.text (split por \\n).
Ranqueamos pelo engagement_rate associado ao post via view post_engagement.

Sem clustering / classificacao em v1 — listamos hooks crus + score pra usuario
identificar padrao visualmente (dataset 12 posts e pequeno demais pra cluster
estatistico). Quando dataset crescer (P6 learning loop), trocar pra agrupamento
via embedding.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any


def _extract_hook(text: str, *, max_chars: int = 140) -> str:
    """Primeira linha nao-vazia, truncada em max_chars.

    LinkedIn corta automatico em ~3 linhas no feed; primeira linha e o que mais
    importa pro engagement. Truncar evita poluir output com hooks gigantes.
    """
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped:
            if len(stripped) > max_chars:
                return stripped[: max_chars - 3].rstrip() + "..."
            return stripped
    return ""


def top_hooks_by_engagement(
    db_path: Path, *, top_k: int = 10
) -> list[dict[str, Any]]:
    """Retorna top-K hooks ranqueados por engagement_rate desc.

    Cada item: {post_id, hook, engagement_rate, reactions, comments, posted_at}.
    Posts com engagement_rate NULL sao excluidos (view ja garante NULLIF).

    Args:
        db_path: caminho do sqlite3.
        top_k: quantos hooks retornar (default 10).

    Returns:
        Lista ordenada por engagement_rate DESC; vazia se 0 posts no DB.
    """
    if not db_path.exists():
        return []

    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT post_id, text, engagement_rate, reactions, comments, posted_at
            FROM post_engagement
            WHERE engagement_rate IS NOT NULL
            ORDER BY engagement_rate DESC
            LIMIT ?
            """,
            (top_k,),
        ).fetchall()
    finally:
        conn.close()

    return [
        {
            "post_id": post_id,
            "hook": _extract_hook(text or ""),
            "engagement_rate": round(engagement_rate or 0.0, 4),
            "reactions": reactions,
            "comments": comments,
            "posted_at": posted_at,
        }
        for post_id, text, engagement_rate, reactions, comments, posted_at in rows
    ]
