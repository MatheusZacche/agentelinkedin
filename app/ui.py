"""Streamlit dashboard — view-only do estado do agente.

Rodar: `streamlit run app/ui.py`

3 secoes em tabs:
  1. Estado — situacao.json (janela, gap por pilar, ultimo post)
  2. Analytics — weekly report (best hours, top hooks, top themes)
  3. Drafts — runs passadas + presented.md do ultimo

Read-only por design. NENHUM caminho de codigo aqui publica no LinkedIn ou
chama API de mutacao externa — validado por tests/test_no_auto_publish.py.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import streamlit as st

from app.analytics.report import build as build_analytics

TZ_BR = ZoneInfo("America/Sao_Paulo")
SITUACAO_PATH = Path("data/situacao-latest.json")
DB_PATH = Path("data/linkedin.sqlite3")
RUNS_DIR = Path("data/runs")
SMOKE_RUNS_DIR = Path("data/smoke_ollama/runs")


# ---------------------------------------------------------------------------
# Data loaders — pure functions (testable, no Streamlit calls inside)
# ---------------------------------------------------------------------------


def load_situacao(path: Path = SITUACAO_PATH) -> dict[str, Any] | None:
    """Le situacao.json se existe; retorna None se ausente ou JSON invalido."""
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def list_runs(*, include_smoke: bool = True, limit: int = 20) -> list[dict[str, Any]]:
    """Lista runs em data/runs/ + data/smoke_ollama/runs/, sort por nome desc.

    Cada item: {slug, path, has_presented, has_run_json, status?}.
    `latest` symlink-like dirs sao excluidas.
    """
    candidates: list[Path] = []
    for base in [RUNS_DIR] + ([SMOKE_RUNS_DIR] if include_smoke else []):
        if base.exists():
            candidates.extend(p for p in base.iterdir() if p.is_dir() and p.name != "latest")

    items: list[dict[str, Any]] = []
    for run_dir in sorted(candidates, key=lambda p: p.name, reverse=True)[:limit]:
        run_json_path = run_dir / "run.json"
        presented_path = run_dir / "presented.md"
        run_json: dict[str, Any] = {}
        if run_json_path.exists():
            try:
                run_json = json.loads(run_json_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                run_json = {}
        items.append(
            {
                "slug": run_dir.name,
                "path": run_dir,
                "has_presented": presented_path.exists(),
                "has_run_json": run_json_path.exists(),
                "status": run_json.get("status", "unknown"),
                "pilar": run_json.get("pilar", "?"),
                "angulo": run_json.get("angulo", "?"),
                "created_at": run_json.get("created_at", run_dir.name[:19]),
            }
        )
    return items


def load_presented(run_dir: Path) -> str | None:
    """Le presented.md do run; None se ausente."""
    presented = run_dir / "presented.md"
    if not presented.exists():
        return None
    return presented.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Streamlit rendering — guarded so module imports sem GUI
# ---------------------------------------------------------------------------


def _render_estado(situacao: dict[str, Any] | None) -> None:
    st.header("Estado atual")
    if situacao is None:
        st.warning(
            f"Sem `{SITUACAO_PATH}`. Rode `python -m app.analyst` pra gerar."
        )
        return

    status = situacao.get("status", "unknown")
    if status != "ok":
        st.error(f"Analyst status: {status}")
        st.json(situacao)
        return

    # Metrics row
    col1, col2, col3, col4 = st.columns(4)
    col1.metric(
        "Janela",
        situacao.get("window_status", "?"),
        help=situacao.get("window_message", ""),
    )
    col2.metric(
        "Dias desde ultimo post",
        situacao.get("days_since_last_post", "?"),
    )
    col3.metric(
        "Dias desde scrape",
        situacao.get("days_since_last_scrape", "?"),
    )
    col4.metric(
        "Hoje (BRT)",
        situacao.get("weekday_pt", "?"),
    )

    # Last post
    last = situacao.get("last_post") or {}
    if last:
        st.subheader("Ultimo post")
        st.write(
            f"**Pilar:** {last.get('pilar', '?')} | "
            f"**Engagement rate:** {last.get('engagement_rate', 0)}"
        )
        if last.get("url"):
            st.write(f"[Abrir no LinkedIn]({last['url']})")

    # Pillar distribution
    pillars = situacao.get("pillar_distribution_30d") or {}
    if pillars:
        st.subheader("Distribuicao por pilar (30d)")
        rows = [
            {
                "pilar": name,
                "count": data.get("count", 0),
                "percent": data.get("percent", 0.0),
                "ideal_percent": data.get("ideal_percent", 0.0),
                "gap_percent": data.get("gap_percent", 0.0),
            }
            for name, data in pillars.items()
        ]
        st.dataframe(rows, width="stretch")

    # Audience themes
    themes = situacao.get("audience_themes") or []
    if themes:
        st.subheader("Temas da audiencia (top 10)")
        st.write(", ".join(f"**{t['word']}** ({t['count']})" for t in themes[:10]))


def _render_analytics() -> None:
    st.header("Analytics weekly")
    if not DB_PATH.exists():
        st.warning(f"Sem `{DB_PATH}`. Rode `scripts/init_db.py` + scrape.")
        return

    now = datetime.now(TZ_BR)
    report = build_analytics(DB_PATH, now=now, top_k=10)

    col1, col2 = st.columns(2)
    col1.metric("Posts no DB", report.post_count)
    col2.metric("Comments no DB", report.comment_count)

    if report.post_count == 0:
        st.info("DB vazio. Rode `scripts/scrape_my_activity.py` pra popular.")
        return

    st.subheader("Melhores horarios (top engagement)")
    st.dataframe(report.best_hours, width="stretch")

    st.subheader("Top hooks por engagement")
    for hook in report.top_hooks:
        with st.expander(
            f"**{hook['hook']}** "
            f"(engagement: {hook['engagement_rate']}, {hook['reactions']} reactions)"
        ):
            st.write(f"Post ID: `{hook['post_id']}`")
            st.write(f"Posted at: {hook['posted_at']}")
            st.write(f"Comments: {hook['comments']}")

    st.subheader("Temas dos comments (top 10)")
    if report.top_themes:
        st.write(
            ", ".join(f"**{t['word']}** ({t['count']})" for t in report.top_themes)
        )
    else:
        st.write("Sem comments no DB.")


def _render_drafts() -> None:
    st.header("Drafts (runs passadas)")
    runs = list_runs(limit=20)
    if not runs:
        st.warning(
            "Sem runs ainda. Rode o pipeline: `python -m app.strategist` -> ... -> `presenter`."
        )
        return

    st.write(f"Mostrando {len(runs)} runs (mais recentes primeiro):")

    for run in runs:
        slug_short = run["slug"][:60] + ("..." if len(run["slug"]) > 60 else "")
        label = (
            f"**{slug_short}** "
            f"({run['status']} | {run['pilar']})"
        )
        with st.expander(label):
            st.write(f"**Angulo:** {run['angulo']}")
            st.write(f"**Caminho:** `{run['path']}`")
            presented = load_presented(run["path"])
            if presented:
                st.markdown("---")
                st.markdown(presented)
            else:
                st.info(
                    "Sem `presented.md` neste run. "
                    "Rode `python -m app.presenter --run <path>` pra gerar."
                )


def render_app() -> None:
    """Entry point — chamado quando Streamlit executa o modulo."""
    st.set_page_config(
        page_title="LinkedIn Content Agent",
        layout="wide",
        page_icon=None,
    )
    st.title("LinkedIn Content Agent")
    st.caption(
        "View-only dashboard. Pipeline e CLI: "
        "`python -m app.analyst | strategist | copywriter | critic | rewriter | presenter`"
    )

    tab_estado, tab_analytics, tab_drafts = st.tabs(
        ["Estado", "Analytics", "Drafts"]
    )

    with tab_estado:
        _render_estado(load_situacao())

    with tab_analytics:
        _render_analytics()

    with tab_drafts:
        _render_drafts()


# Streamlit run executa o modulo como __main__. Quando importado em tests
# (`from app.ui import load_situacao`), nao chama render_app.
if __name__ == "__main__":
    render_app()
