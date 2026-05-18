"""Streamlit AppTest smoke — confirma que app/ui.py renderiza sem excecao.

streamlit.testing.v1.AppTest spawna o script numa sandbox virtual e
inspeciona elementos resultantes. Mais leve que rodar `streamlit run` real.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest


def test_ui_app_renders_three_tabs() -> None:
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file("app/ui.py")
    at.run(timeout=30)
    assert at.exception == []
    # Title + 3 tabs (Estado, Analytics, Drafts)
    assert len(at.tabs) == 3


def test_ui_app_renders_without_situacao_or_db(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mesmo sem situacao.json e sem DB, app nao crasha — mostra warnings."""
    from streamlit.testing.v1 import AppTest

    # Monkeypatch paths a apontar pra tmp_path (vazio) — sem situacao, sem DB.
    monkeypatch.chdir(tmp_path)

    at = AppTest.from_file(
        str(Path(__file__).resolve().parent.parent / "app" / "ui.py")
    )
    at.run(timeout=30)
    assert at.exception == []
    # Tab Estado deve renderizar warning sobre situacao ausente
    warnings_in_tabs = [
        getattr(w, "value", "")
        for tab in at.tabs
        for w in tab.warning
    ]
    assert any("situacao" in w.lower() for w in warnings_in_tabs)


def test_ui_app_title_includes_project_name() -> None:
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file("app/ui.py")
    at.run(timeout=30)
    titles = [getattr(t, "value", "") for t in at.title]
    assert any("linkedin" in t.lower() for t in titles)
