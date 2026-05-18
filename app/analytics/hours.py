"""Best-hours analytics — quando publicar pra maximizar engagement.

Usa a view `post_engagement` (D-09): posts + metrics mais recentes + engagement_rate
ja calculado. Agrupa por (weekday, hour-of-day) e ranqueia por AVG engagement.

Dataset pequeno (12 posts) e ruidoso: retornamos TOP-K bruto + count por bucket
pra usuario julgar significancia visualmente. Sem CI/bootstrap em v1.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

# Mapeamento ISO weekday (1=Monday..7=Sunday — strftime '%w' usa 0=Sunday..6=Saturday)
# Usamos abbr PT pra output legivel.
_WEEKDAY_PT: dict[int, str] = {
    0: "domingo",
    1: "segunda",
    2: "terca",
    3: "quarta",
    4: "quinta",
    5: "sexta",
    6: "sabado",
}


def best_hours(db_path: Path, *, top_k: int = 10) -> list[dict[str, Any]]:
    """Retorna top-K (weekday, hour) buckets ordenados por engagement_rate medio desc.

    Cada bucket: {weekday_pt, hour, post_count, avg_engagement_rate, sample_post_ids}.
    Buckets com 0 posts sao excluidos (LEFT JOIN inutil — usamos INNER via view).
    posted_at no DB e ISO UTC; convertemos pra America/Sao_Paulo via SQLite strftime
    aplicado apos a TZ offset embutida no campo.

    Args:
        db_path: caminho do sqlite3.
        top_k: quantos buckets retornar (default 10; dataset com 12 posts cabe).

    Returns:
        Lista ordenada por avg_engagement_rate DESC; vazia se 0 posts no DB.
    """
    if not db_path.exists():
        return []

    conn = sqlite3.connect(db_path)
    try:
        # Usa CAST + strftime pra extrair hour-of-day local (TZ Sao_Paulo).
        # posted_at e armazenado com offset (ex: '2026-04-24T13:21:14.998260+00:00');
        # strftime respeita o offset. Convertemos pra hora local subtraindo 3h (BRT-3).
        # Heuristica simples — DST nao se aplica ao Brasil desde 2019, entao -3h fixo.
        rows = conn.execute(
            """
            SELECT
                CAST(strftime('%w', posted_at, '-3 hours') AS INTEGER) AS weekday,
                CAST(strftime('%H', posted_at, '-3 hours') AS INTEGER) AS hour,
                COUNT(*) AS post_count,
                AVG(engagement_rate) AS avg_engagement_rate,
                GROUP_CONCAT(post_id) AS post_ids
            FROM post_engagement
            WHERE engagement_rate IS NOT NULL
            GROUP BY weekday, hour
            ORDER BY avg_engagement_rate DESC, post_count DESC
            LIMIT ?
            """,
            (top_k,),
        ).fetchall()
    finally:
        conn.close()

    return [
        {
            "weekday": weekday,
            "weekday_pt": _WEEKDAY_PT.get(weekday, str(weekday)),
            "hour": hour,
            "post_count": post_count,
            "avg_engagement_rate": round(avg_engagement_rate or 0.0, 4),
            "sample_post_ids": (post_ids or "").split(",")[:3],
        }
        for weekday, hour, post_count, avg_engagement_rate, post_ids in rows
    ]
