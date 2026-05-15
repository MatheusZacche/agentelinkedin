"""Testes de app.analyst.window.status_for (RZON-03).

Cobertura: cada faixa horaria do agente v0 + cross-midnight (Pitfall 1).
PT-BR rule: mensagens nao podem conter travessao Unicode.
"""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

window = pytest.importorskip("app.analyst.window")

TZ_BR = ZoneInfo("America/Sao_Paulo")


def test_pre_janela_at_0700_returns_pre_janela() -> None:
    # Arrange
    now = datetime(2026, 5, 15, 7, 0, tzinfo=TZ_BR)
    # Act
    status, msg = window.status_for(now)
    # Assert
    assert status == "PRE_JANELA"
    assert isinstance(msg, str) and msg


def test_janela_ideal_at_0900_returns_janela_ideal() -> None:
    status, msg = window.status_for(datetime(2026, 5, 15, 9, 0, tzinfo=TZ_BR))
    assert status == "JANELA_IDEAL"
    assert "—" not in msg and " — " not in msg


def test_janela_aceitavel_at_1100() -> None:
    status, _ = window.status_for(datetime(2026, 5, 15, 11, 0, tzinfo=TZ_BR))
    assert status == "JANELA_ACEITAVEL"


def test_secundaria_at_1300() -> None:
    status, _ = window.status_for(datetime(2026, 5, 15, 13, 0, tzinfo=TZ_BR))
    assert status == "SECUNDARIA"


def test_janela_fechada_at_1500() -> None:
    status, _ = window.status_for(datetime(2026, 5, 15, 15, 0, tzinfo=TZ_BR))
    assert status == "JANELA_FECHADA"


def test_noite_at_2000() -> None:
    status, _ = window.status_for(datetime(2026, 5, 15, 20, 0, tzinfo=TZ_BR))
    assert status == "NOITE"


def test_madrugada_at_0200_cross_midnight() -> None:
    """Pitfall 1: 02:00 deve cair em MADRUGADA (faixa 23h-06h cruza meia-noite)."""
    status, _ = window.status_for(datetime(2026, 5, 15, 2, 0, tzinfo=TZ_BR))
    assert status == "MADRUGADA"


def test_madrugada_at_2330_cross_midnight() -> None:
    status, _ = window.status_for(datetime(2026, 5, 15, 23, 30, tzinfo=TZ_BR))
    assert status == "MADRUGADA"


@pytest.mark.parametrize("hour", list(range(24)))
def test_every_hour_has_status(hour: int) -> None:
    now = datetime(2026, 5, 15, hour, 0, tzinfo=TZ_BR)
    status, msg = window.status_for(now)
    assert status != "UNKNOWN"
    assert isinstance(msg, str) and msg
