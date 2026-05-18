"""AnalyticsReport — agrega hours/hooks/themes em uma estrutura serializavel.

Padrao espelha app/analyst/report.py (frozen dataclass + build() + to_dict).
Output via app/_io.py:print_json (Windows cp1252 safe).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from app.analytics.hooks import top_hooks_by_engagement
from app.analytics.hours import best_hours
from app.analytics.themes import top_audience_themes


@dataclass(frozen=True)
class AnalyticsReport:
    """Snapshot agregado: 3 dimensoes (hours, hooks, themes) + meta.

    Frozen pra evitar mutacao acidental; sempre rebuild via `build()`.
    """

    generated_at: str
    db_path: str
    post_count: int
    comment_count: int
    best_hours: list[dict[str, Any]] = field(default_factory=list)
    top_hooks: list[dict[str, Any]] = field(default_factory=list)
    top_themes: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _count_table(db_path: Path, table: str) -> int:
    """Count rows in `table`; returns 0 if DB missing or table empty."""
    if not db_path.exists():
        return 0

    import sqlite3

    conn = sqlite3.connect(db_path)
    try:
        result = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()  # noqa: S608
        return int(result[0]) if result else 0
    except sqlite3.OperationalError:
        return 0
    finally:
        conn.close()


def build(db_path: Path, *, now: datetime, top_k: int = 10) -> AnalyticsReport:
    """Agrega os 3 modules em um AnalyticsReport.

    Args:
        db_path: caminho do sqlite3.
        now: timestamp pro generated_at (injetado pra testabilidade).
        top_k: limite uniforme aplicado a hours/hooks/themes.

    Returns:
        AnalyticsReport com listas vazias se 0 dados.
    """
    return AnalyticsReport(
        generated_at=now.isoformat(),
        db_path=str(db_path),
        post_count=_count_table(db_path, "posts"),
        comment_count=_count_table(db_path, "comments_received"),
        best_hours=best_hours(db_path, top_k=top_k),
        top_hooks=top_hooks_by_engagement(db_path, top_k=top_k),
        top_themes=top_audience_themes(db_path, top_k=top_k),
    )
