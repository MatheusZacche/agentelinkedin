"""Pre-LLM heuristic gate. Some defers are deterministic (window closed,
postou hoje, todos pilares saturated, stale scrape) — short-circuit antes
de pagar custo de LLM (T-2b-12: hard gate, LLM nao pode override).

Charter PROJECT.md: "Pode recusar" — defer e resposta valida. Este modulo
implementa os defers que NAO precisam de raciocinio (regra dura), liberando
o LLM strategist pra defers que precisam de avaliacao subjetiva.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from app.analyst.window import status_for

_MAX_DAYS_FORWARD = 14  # busca proxima JANELA_IDEAL


@dataclass(frozen=True)
class DeferReason:
    """Razao estrutural pra defer.

    code: identificador estavel para asserts / metrics.
    message: PT-BR, cita dado concreto (ex: 'window_status=JANELA_FECHADA').
    next_ideal_date: ISO 8601 date (YYYY-MM-DD) sugerida pra retry, ou None.
    """

    code: str
    message: str
    next_ideal_date: str | None


_DEFER_CODES = {"window_closed", "posted_today", "pillars_saturated", "stale_scrape"}


def _next_ideal_window_date(now: datetime) -> str:
    """Procura proxima data com JANELA_IDEAL (dia, hora 9h).

    Scaneia dia a dia (max 14 dias) testando 9:00 local. Retorna ISO date
    string (YYYY-MM-DD). Se nenhuma encontrada em 14 dias, fallback +7 dias.
    """
    for offset in range(1, _MAX_DAYS_FORWARD + 1):
        candidate = now.replace(hour=9, minute=0, second=0, microsecond=0) + timedelta(days=offset)
        status, _ = status_for(candidate)
        if status == "JANELA_IDEAL":
            return candidate.date().isoformat()
    # fallback (nunca deveria atingir — JANELA_IDEAL roda 8-10h todos os dias)
    fallback = now + timedelta(days=7)
    return fallback.date().isoformat()


def should_defer(situacao: dict[str, Any], *, now: datetime) -> DeferReason | None:
    """Avalia pre-gate heuristico. Retorna DeferReason ou None (proceed pro LLM).

    Ordem de gates (defesa em profundidade):
      1. stale_scrape   (analyst should have caught this, mas double-check)
      2. window_closed  (D-2b: nao postar fora de janela)
      3. posted_today   (REGRA ZERO: nao spammar)
      4. pillars_saturated (todos os pilares >= ideal nos ultimos 30d)

    Se nenhum gate dispara, retorna None — LLM strategist pode decidir post|defer
    com base em avaliacao subjetiva.
    """
    # Gate 1: stale scrape (defense-in-depth)
    days_since_scrape = situacao.get("days_since_last_scrape", 0) or 0
    if days_since_scrape > 7:
        return DeferReason(
            code="stale_scrape",
            message=(
                f"days_since_last_scrape={days_since_scrape} (>7). "
                f"Rode scraper antes de planejar post."
            ),
            next_ideal_date=None,
        )

    # Gate 2: window closed
    if situacao.get("window_status") == "JANELA_FECHADA":
        return DeferReason(
            code="window_closed",
            message=(
                f"window_status=JANELA_FECHADA (agora {now.strftime('%H:%M')} "
                f"local). Janela de hoje ja passou."
            ),
            next_ideal_date=_next_ideal_window_date(now),
        )

    # Gate 3: posted today
    if situacao.get("days_since_last_post") == 0:
        return DeferReason(
            code="posted_today",
            message=(
                "days_since_last_post=0 (postou hoje). Nao postar 2x no mesmo dia."
            ),
            next_ideal_date=_next_ideal_window_date(now),
        )

    # Gate 4: pillars saturated (todos os pilares com gap >= 0)
    gaps = situacao.get("gaps", []) or []
    pillar_dist = situacao.get("pillar_distribution_30d", {}) or {}
    # Considera saturated se nao ha pilar em deficit (gap_percent >= 0 em todos)
    # E gaps list esta vazia.
    if not gaps and pillar_dist:
        all_saturated = all(
            (stats.get("gap_percent", 0) or 0) >= 0
            for stats in pillar_dist.values()
        )
        if all_saturated:
            return DeferReason(
                code="pillars_saturated",
                message=(
                    "Todos os pilares com gap_percent >= 0 nos ultimos 30d. "
                    "Sem deficit pra cobrir."
                ),
                next_ideal_date=_next_ideal_window_date(now),
            )

    return None
