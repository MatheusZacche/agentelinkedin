"""Strategist orchestration (STRAT-01..04, D-2b-04 / D-2b-08 / D-2b-11).

Implements:
  - STRAT-01: read situacao.json -> emit strategy.md
  - STRAT-02: decision: defer com proxima data ideal (via pre-LLM gate OR LLM-decided)
  - STRAT-03: defends choice citing concrete data (gap_percent, audience_theme)
  - STRAT-04: predicted_engagement_prior float [0,1] na frontmatter

Architecture:
  1. Pre-LLM gate (`app.strategist.decision.should_defer`) handles hard defers
     (window_closed, posted_today, pillars_saturated, stale_scrape). LLM nao
     pode override esses gates (T-2b-12).
  2. Se gate passa, LLM (`app.llm.client.cached_message`) decide post|defer
     com base em raciocinio subjetivo (audience match, hook saturation, etc.).
  3. Resultado serializado pra `StrategyReport` frozen dataclass + rendered MD.

System prompt em `prompts/strategist.md`; few-shot derivado de
`situacao.top_k_posts`; anti-padroes em `templates/anti_patterns.md`. Tres
blocos cacheados (D-2b-03).
"""
from __future__ import annotations

import functools
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import frontmatter

from app.llm.client import cached_message
from app.strategist.decision import DeferReason, should_defer
from app.strategist.slug import build_slug

_PROMPT_PATH = Path("prompts/strategist.md")
_ANTI_PATTERNS_PATH = Path("templates/anti_patterns.md")
_MAX_TOP_K_FOR_FEW_SHOT = 5


@dataclass(frozen=True)
class StrategyReport:
    """Frozen dataclass — output canonico do strategist.

    Mirrors strategy.md frontmatter (10 fields) + rationale body. `defer_reason`
    e `next_ideal_date` so populados quando decision='defer'.
    """

    slug: str
    decision: str  # "post" | "defer"
    pilar: str
    angulo: str
    framework: str  # "PAS" | "SLAY" | "BAB" | "AIDA"
    formato: str  # "text" em v1
    hook_type: str
    predicted_engagement_prior: float  # [0, 1]
    briefing_used: str | None
    created_at: str  # ISO 8601 with TZ
    rationale_md: str  # body do strategy.md apos frontmatter
    defer_reason: str | None = None
    next_ideal_date: str | None = None  # ISO date if deferred


@functools.lru_cache(maxsize=1)
def _load_prompt() -> str:
    """Cache leitura do prompt no primeiro hit (modulo-level)."""
    return _PROMPT_PATH.read_text(encoding="utf-8")


@functools.lru_cache(maxsize=1)
def _load_anti_patterns() -> str:
    """Cache leitura do anti_patterns.md."""
    return _ANTI_PATTERNS_PATH.read_text(encoding="utf-8")


def _render_few_shot(top_k_posts: Any) -> str:
    """Renderiza top-K posts como markdown bullets pro few-shot cache.

    Limita a `_MAX_TOP_K_FOR_FEW_SHOT` posts. Cada post: pilar, engagement_rate,
    primeira linha do texto (hook).
    """
    if not top_k_posts:
        return "Nenhum post no top-K disponivel."
    items = list(top_k_posts)[:_MAX_TOP_K_FOR_FEW_SHOT]
    lines = ["# Top-K posts (few-shot)\n"]
    for i, p in enumerate(items, start=1):
        text = p.get("text", "") or ""
        first_line = text.split("\n", 1)[0][:200]
        lines.append(
            f"## {i}. pilar={p.get('pilar', 'unknown')} "
            f"engagement_rate={p.get('engagement_rate', 0.0):.2f}\n"
            f"{first_line}\n"
        )
    return "\n".join(lines)


def _build_user_prompt(
    situacao: dict[str, Any],
    brief_text: str | None,
    now: datetime,
) -> str:
    """Monta o user_message: situacao resumo + brief opcional + instrucao final."""
    gaps = situacao.get("gaps", []) or []
    themes = (situacao.get("audience_themes", []) or [])[:3]
    last_post = situacao.get("last_post", {}) or {}

    gaps_str = (
        "\n".join(
            f"- {g['pilar']}: gap_percent={g['gap_percent']} (severity={g.get('severity', 'n/a')})"
            for g in gaps
        )
        if gaps
        else "(sem gaps no momento — todos os pilares >= ideal)"
    )

    themes_str = (
        "\n".join(f"- {t.get('theme', '?')} (count={t.get('count', 0)})" for t in themes)
        if themes
        else "(sem temas detectados em 30d)"
    )

    parts = [
        f"# Situacao atual (now={now.isoformat()})\n",
        f"- weekday_pt: {situacao.get('weekday_pt', 'n/a')}",
        f"- window_status: {situacao.get('window_status', 'n/a')} — {situacao.get('window_message', '')}",
        f"- days_since_last_post: {situacao.get('days_since_last_post', 'n/a')}",
        f"- last_post.pilar: {last_post.get('pilar', 'n/a')} "
        f"(engagement={last_post.get('engagement_rate', 0.0)})",
        f"\n## Gaps de pilar (30d):\n{gaps_str}",
        f"\n## Audience themes (top 3):\n{themes_str}",
    ]

    if brief_text:
        parts.append("\n# Briefing fornecido pelo usuario:\n")
        parts.append(brief_text)

    parts.append(
        "\n# Tarefa\n"
        "Decida post|defer e emita strategy.md no schema definido no system prompt. "
        "Defenda a escolha citando dados concretos. Se for defer, justifique e sugira proxima data."
    )
    return "\n".join(parts)


def _parse_strategy_md(text: str) -> tuple[dict[str, Any], str]:
    """Extrai frontmatter (dict) + body (str) do MD retornado pelo LLM.

    Usa python-frontmatter. Caso de erro (YAML malformado): re-raise pra caller
    tratar como T-2b-09.
    """
    post = frontmatter.loads(text)
    return dict(post.metadata), post.content


def _build_defer_rationale_md(defer: DeferReason, now: datetime) -> str:
    """Renderiza body do strategy.md quando o defer vem do pre-LLM gate."""
    return (
        "## Decisao\n"
        f"NAO postar agora ({now.isoformat()}).\n\n"
        "## Por que NAO postar hoje\n"
        f"- code: {defer.code}\n"
        f"- razao: {defer.message}\n\n"
        "## Proxima data ideal\n"
        f"next_ideal_date: {defer.next_ideal_date or '(nao calculado)'}\n"
    )


def build_strategy(
    situacao: dict[str, Any],
    *,
    brief_text: str | None,
    now: datetime,
    brief_path: str | None = None,
    llm_client: Any | None = None,
) -> StrategyReport:
    """Orquestra strategist: pre-gate -> LLM -> StrategyReport.

    Args:
        situacao: dict carregado de situacao.json (must have status='ok').
        brief_text: conteudo do briefing opcional (D-2b-11).
        now: tz-aware datetime injetado pelo caller.
        brief_path: path relativo do brief (so usado pra registrar em briefing_used).
        llm_client: Anthropic instance injetado pra testes; None -> get_anthropic_client().

    Returns:
        StrategyReport. decision='defer' quando pre-gate dispara OR LLM decide defer.

    Raises:
        Excecoes do SDK propagam (caller __main__ trata como _EXIT_FAILED).
    """
    # Step 1: pre-LLM gate (T-2b-12)
    defer = should_defer(situacao, now=now)
    if defer is not None:
        # Hard defer — nao chama LLM
        pilar = situacao.get("last_post", {}).get("pilar") or "carreira"
        angulo = f"(defer: {defer.code})"
        slug = build_slug(now=now, pilar=pilar, angulo=angulo, deferred=True)
        return StrategyReport(
            slug=slug,
            decision="defer",
            pilar=pilar,
            angulo=angulo,
            framework="BAB",  # placeholder, nao usado em defer
            formato="text",
            hook_type="(n/a — defer)",
            predicted_engagement_prior=0.0,
            briefing_used=brief_path,
            created_at=now.isoformat(),
            rationale_md=_build_defer_rationale_md(defer, now),
            defer_reason=defer.message,
            next_ideal_date=defer.next_ideal_date,
        )

    # Step 2: LLM call (3 cached blocks)
    system_md = _load_prompt()
    few_shot_md = _render_few_shot(situacao.get("top_k_posts", ()))
    anti_patterns_md = _load_anti_patterns()
    user_prompt = _build_user_prompt(situacao, brief_text, now)

    text, _usage = cached_message(
        stage="strategist",
        system_md=system_md,
        few_shot_md=few_shot_md,
        anti_patterns_md=anti_patterns_md,
        user_prompt=user_prompt,
        client=llm_client,
    )

    # Step 3: parse + construct StrategyReport
    meta, body = _parse_strategy_md(text)
    decision = str(meta.get("decision", "post"))
    pilar = str(meta.get("pilar", "carreira"))
    angulo = str(meta.get("angulo", "(sem angulo)"))
    framework = str(meta.get("framework", "BAB"))
    formato = str(meta.get("formato", "text"))
    hook_type = str(meta.get("hook_type", "(n/a)"))
    predicted = float(meta.get("predicted_engagement_prior", 0.0) or 0.0)

    is_defer = decision == "defer"
    slug = build_slug(now=now, pilar=pilar, angulo=angulo, deferred=is_defer)

    # briefing_used: registra path que o caller passou; fallback pra frontmatter do LLM
    if brief_path is not None:
        briefing_used: str | None = brief_path
    else:
        bu_meta = meta.get("briefing_used")
        briefing_used = None if bu_meta in (None, "null", "") else str(bu_meta)

    # Para defers vindos do LLM, extrai next_ideal_date da frontmatter se houver
    next_ideal_date = meta.get("next_ideal_date")
    if next_ideal_date is not None:
        next_ideal_date = str(next_ideal_date)
    defer_reason = body.strip()[:500] if is_defer else None

    return StrategyReport(
        slug=slug,
        decision=decision,
        pilar=pilar,
        angulo=angulo,
        framework=framework,
        formato=formato,
        hook_type=hook_type,
        predicted_engagement_prior=predicted,
        briefing_used=briefing_used,
        created_at=now.isoformat(),
        rationale_md=body,
        defer_reason=defer_reason,
        next_ideal_date=next_ideal_date,
    )
