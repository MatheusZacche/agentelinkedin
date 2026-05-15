"""Window status detection.

Porta da tabela horaria do agente v0 (linkedin-content-manager.md:84-95) pra
funcao pura (RZON-03 + D-2a Discretion). Pitfall 1: cross-midnight resolvido
com OR logic. Caller injeta `now` tz-aware (America/Sao_Paulo).
"""
from __future__ import annotations

from datetime import datetime
from typing import NamedTuple


class WindowEntry(NamedTuple):
    start_h: int
    start_m: int
    end_h: int
    end_m: int
    status: str
    message: str


WINDOW_TABLE: tuple[WindowEntry, ...] = (
    WindowEntry(6, 0, 8, 0, "PRE_JANELA",
                "A janela ideal abre as 8h. Quer preparar o post agora pra publicar daqui a pouco?"),
    WindowEntry(8, 0, 10, 0, "JANELA_IDEAL",
                "Estamos na janela ideal! Bom momento pra postar."),
    WindowEntry(10, 0, 12, 0, "JANELA_ACEITAVEL",
                "A janela ideal ja passou, mas ainda e um bom horario."),
    WindowEntry(12, 0, 14, 0, "SECUNDARIA",
                "Nao e o melhor horario, mas funciona pra segunda/sexta."),
    WindowEntry(14, 0, 18, 0, "JANELA_FECHADA",
                "A janela de hoje ja fechou. Vamos preparar pra [proximo dia ideal]?"),
    WindowEntry(18, 0, 23, 0, "NOITE",
                "Hoje nao rola mais. Vamos preparar pra [proximo dia ideal]?"),
    WindowEntry(23, 0, 6, 0, "MADRUGADA",
                "Vamos planejar pra [proximo dia ideal na janela das 8h-10h]?"),
)


def _to_minutes(h: int, m: int) -> int:
    return h * 60 + m


def status_for(now: datetime) -> tuple[str, str]:
    """Retorna (status, message) para o horario `now`.

    Pure function: caller passa tz-aware now (America/Sao_Paulo). Pitfall 1:
    se a janela cruza meia-noite (end <= start), usa OR logic em vez de AND.
    """
    now_min = _to_minutes(now.hour, now.minute)
    for entry in WINDOW_TABLE:
        start = _to_minutes(entry.start_h, entry.start_m)
        end = _to_minutes(entry.end_h, entry.end_m)
        if start <= end:
            in_range = start <= now_min < end
        else:
            in_range = now_min >= start or now_min < end
        if in_range:
            return (entry.status, entry.message)
    return ("UNKNOWN", "Horario sem janela definida")
