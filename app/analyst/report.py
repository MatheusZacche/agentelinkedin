"""SituacaoReport assembly (RZON-02, RZON-05).

Precedente: LoadReport em app/loaders/activity.py (frozen dataclass com tuple).
Schema canonico: 02A-CONTEXT.md (D-2a-07/08) + 02A-RESEARCH.md Pattern E.

Top-level SituacaoReport e @dataclass(frozen=True). Campos compostos
(pillar_distribution_30d, gaps, top_hooks_30d, audience_themes, top_k_posts,
last_post) sao dict/tuple-of-dict para casar 1:1 com JSON output sem
conversao adicional. Isso difere do plano original (dataclasses aninhadas)
porque os testes em test_report.py (Plan 01) ja foram escritos esperando
dict access (entry["percent"], entry.keys()).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from app.analyst.pillars import backfill_themes, load_pilares
from app.analyst.themes import count_audience_themes
from app.analyst.window import status_for
from app.repo import _connect


# ordem: Mon=0..Sun=6 (datetime.weekday() convention)
_WEEKDAY_PT = (
    "segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo",
)
_WEEKDAY_EN = (
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
)

_HOOK_FIRST_LINE_MAX = 200  # Discretion v1: truncate (Pitfall 9 simplification)
_SEVERITY_HIGH_THRESHOLD = -10.0
_SEVERITY_MEDIUM_THRESHOLD = -5.0


@dataclass(frozen=True)
class SituacaoReport:
    """Top-level report. Frozen pra evitar mutacao acidental (precedente LoadReport)."""
    status: str = "ok"
    now: str = ""
    weekday: str = ""
    weekday_pt: str = ""
    window_status: str = ""
    window_message: str = ""
    days_since_last_scrape: int = 0
    last_post: dict[str, Any] | None = None
    days_since_last_post: int | None = None
    pillar_distribution_30d: dict[str, dict[str, Any]] = field(default_factory=dict)
    gaps: tuple[dict[str, Any], ...] = ()
    top_hooks_30d: tuple[dict[str, Any], ...] = ()
    audience_themes: tuple[dict[str, Any], ...] = ()
    top_k_posts: tuple[dict[str, Any], ...] = ()


def _severity_for_gap(gap_percent: float) -> str:
    """Discretion: < -10 = high, [-10, -5) = medium. Caller filtra >= -5 antes."""
    if gap_percent < _SEVERITY_HIGH_THRESHOLD:
        return "high"
    return "medium"


def build(
    db_path: Path,
    pilares_path: Path,
    now: datetime,
    *,
    top_k: int = 5,
) -> SituacaoReport:
    """Build SituacaoReport completo (RZON-01/02/05).

    Orquestra:
      0. load_pilares + backfill_themes onde NULL (D-2a-02/03)
      1. days_since_last_scrape via julianday (Pitfall 8)
      2. last_post + days_since_last_post (Query 1)
      3. pillar_distribution_30d (Query 2) com guard zero-posts (Pitfall 2)
      4. gaps: filtra gap_percent < -5, severity (Discretion)
      5. top_k_posts excluindo unknown (Query 3, RZON-05)
      6. top_hooks_30d (lexical first-line, Pitfall 9 v1)
      7. audience_themes (Query 4, D-2a-06)
      8. status_for(now) -> window_status/window_message (RZON-03)

    Caller injeta `now` tz-aware (America/Sao_Paulo).
    """
    pilares = load_pilares(pilares_path)
    conn = _connect(db_path)
    try:
        backfill_themes(conn, pilares)

        # Step 1: days_since_last_scrape
        row = conn.execute(
            "SELECT CAST(julianday('now') - julianday(MAX(scraped_at)) AS INTEGER) "
            "FROM posts"
        ).fetchone()
        days_since_last_scrape = int(row[0] or 0)

        # Step 2: last_post + days_since_last_post
        last_post_row = conn.execute(
            """
            SELECT pe.post_id, pe.posted_at, pe.theme AS pilar,
                   pe.engagement_rate, p.url,
                   CAST(julianday('now') - julianday(pe.posted_at) AS INTEGER) AS days
            FROM post_engagement pe
            JOIN posts p ON p.post_id = pe.post_id
            ORDER BY pe.posted_at DESC LIMIT 1
            """
        ).fetchone()
        if last_post_row is not None:
            last_post: dict[str, Any] | None = {
                "post_id": last_post_row["post_id"],
                "url": last_post_row["url"],
                "posted_at": last_post_row["posted_at"],
                "pilar": last_post_row["pilar"],
                "engagement_rate": float(last_post_row["engagement_rate"] or 0.0),
            }
            days_since_last_post: int | None = int(last_post_row["days"] or 0)
        else:
            last_post = None
            days_since_last_post = None

        # Step 3: pillar_distribution_30d + Pitfall 2 zero-div guard
        dist_rows = conn.execute(
            """
            SELECT COALESCE(theme, 'unknown') AS pilar, COUNT(*) AS count
            FROM posts
            WHERE julianday('now') - julianday(posted_at) <= 30
            GROUP BY COALESCE(theme, 'unknown')
            """
        ).fetchall()
        counts_by_pilar = {r["pilar"]: r["count"] for r in dist_rows}
        total_30d = sum(counts_by_pilar.values())
        all_pilares = list(pilares.keys()) + ["unknown"]
        pillar_distribution: dict[str, dict[str, Any]] = {}
        for p in all_pilares:
            count = counts_by_pilar.get(p, 0)
            percent = round((count / total_30d) * 100, 1) if total_30d > 0 else 0.0
            ideal = float(pilares[p]["ideal_percent"]) if p in pilares else 0.0
            gap = round(percent - ideal, 1)
            pillar_distribution[p] = {
                "count": count,
                "percent": percent,
                "ideal_percent": ideal,
                "gap_percent": gap,
            }

        # Step 4: gaps — filtra gap_percent < -5, ordena por |gap| desc
        gap_entries: list[dict[str, Any]] = [
            {
                "pilar": p,
                "gap_percent": stats["gap_percent"],
                "severity": _severity_for_gap(stats["gap_percent"]),
            }
            for p, stats in pillar_distribution.items()
            if stats["gap_percent"] < _SEVERITY_MEDIUM_THRESHOLD
        ]
        gap_entries.sort(key=lambda g: abs(g["gap_percent"]), reverse=True)

        # Step 5: top_k_posts excluindo unknown (RZON-05)
        top_rows = conn.execute(
            """
            SELECT pe.post_id, p.url, pe.text, pe.theme AS pilar,
                   pe.engagement_rate, pe.reactions, pe.comments, pe.shares,
                   pe.posted_at
            FROM post_engagement pe
            JOIN posts p ON p.post_id = pe.post_id
            WHERE pe.theme IS NOT NULL AND pe.theme != 'unknown'
            ORDER BY pe.engagement_rate DESC
            LIMIT ?
            """,
            (top_k,),
        ).fetchall()
        top_k_posts = tuple(
            {
                "post_id": r["post_id"],
                "url": r["url"],
                "text": r["text"],
                "pilar": r["pilar"],
                "engagement_rate": float(r["engagement_rate"] or 0.0),
                "reactions": int(r["reactions"] or 0),
                "comments": int(r["comments"] or 0),
                "shares": int(r["shares"] or 0),
                "posted_at": r["posted_at"],
                "hook_first_line": (r["text"].split("\n", 1)[0])[:_HOOK_FIRST_LINE_MAX],
            }
            for r in top_rows
        )

        # Step 6: top_hooks_30d (Pitfall 9 v1 lexical grouping)
        hook_rows = conn.execute(
            """
            SELECT pe.text, pe.engagement_rate
            FROM post_engagement pe
            JOIN posts p ON p.post_id = pe.post_id
            WHERE julianday('now') - julianday(pe.posted_at) <= 30
            """
        ).fetchall()
        hook_buckets: dict[str, list[float]] = {}
        for r in hook_rows:
            first_line = (r["text"].split("\n", 1)[0])[:_HOOK_FIRST_LINE_MAX]
            hook_buckets.setdefault(first_line, []).append(
                float(r["engagement_rate"] or 0.0)
            )
        top_hooks_30d = tuple(
            {
                "hook_pattern": hook,
                "count": len(eng_list),
                "avg_engagement": round(sum(eng_list) / len(eng_list), 4),
            }
            for hook, eng_list in sorted(
                hook_buckets.items(),
                key=lambda kv: (-len(kv[1]), -(sum(kv[1]) / len(kv[1]))),
            )
        )

        # Step 7: audience_themes — comments 30d (Open Question 3 RESOLVED: filtra
        # por cr.posted_at = idade do comentario; v1 fallback para p.posted_at
        # quando cr.posted_at IS NULL pra resiliencia com data legacy do P1).
        comment_rows = conn.execute(
            """
            SELECT cr.text
            FROM comments_received cr
            JOIN posts p ON p.post_id = cr.post_id
            WHERE julianday('now') - julianday(
                COALESCE(cr.posted_at, p.posted_at)
            ) <= 30
            """
        ).fetchall()
        theme_dicts = count_audience_themes(
            (r["text"] for r in comment_rows), top_k=10
        )
        audience_themes = tuple(theme_dicts)
    finally:
        conn.close()

    # Step 8: window status
    window_status, window_message = status_for(now)

    # Step 9: weekday strings
    weekday_idx = now.weekday()

    return SituacaoReport(
        status="ok",
        now=now.isoformat(),
        weekday=_WEEKDAY_EN[weekday_idx],
        weekday_pt=_WEEKDAY_PT[weekday_idx],
        window_status=window_status,
        window_message=window_message,
        days_since_last_scrape=days_since_last_scrape,
        last_post=last_post,
        days_since_last_post=days_since_last_post,
        pillar_distribution_30d=pillar_distribution,
        gaps=tuple(gap_entries),
        top_hooks_30d=top_hooks_30d,
        audience_themes=audience_themes,
        top_k_posts=top_k_posts,
    )
