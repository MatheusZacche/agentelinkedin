"""Testes dos helpers write_json_atomic e write_text_atomic (SCRAPE-04, D-05, P2b T2).

Cobre cenarios:
  - JSON write em arquivo novo (criacao)
  - JSON replace de arquivo existente
  - JSON crash simulado pre-replace preserva original
  - Text write em arquivo novo (PT-BR com acentos)
  - Text crash simulado pre-replace preserva original

OneDrive interference nao e simulada — mitigation e via os.fsync (Pitfall 2)
+ user excluir runs/ do OneDrive sync (acao manual fora do escopo).
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from app.scrapers.atomic import write_json_atomic, write_text_atomic


def test_atomic_write_creates_new_file(tmp_path: Path) -> None:
    target = tmp_path / "activity.json"
    payload = {"x": 1, "pt": "ção é açúcar", "posts": []}

    write_json_atomic(target, payload)

    assert target.exists()
    assert json.loads(target.read_text(encoding="utf-8")) == payload
    assert not target.with_suffix(target.suffix + ".tmp").exists()


def test_atomic_write_replaces_existing_file(tmp_path: Path) -> None:
    target = tmp_path / "activity.json"
    target.write_text(json.dumps({"old": True}), encoding="utf-8")
    new_payload = {"new": True, "posts": []}

    write_json_atomic(target, new_payload)

    assert json.loads(target.read_text(encoding="utf-8")) == new_payload
    assert not target.with_suffix(target.suffix + ".tmp").exists()


def test_atomic_write_survives_simulated_crash_before_replace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "activity.json"
    original = {"old": True}
    target.write_text(json.dumps(original), encoding="utf-8")

    def crash(*args: object, **kwargs: object) -> None:
        raise RuntimeError("simulated crash")

    monkeypatch.setattr("app.scrapers.atomic.os.replace", crash)

    with pytest.raises(RuntimeError, match="simulated crash"):
        write_json_atomic(target, {"new": True, "posts": []})

    assert json.loads(target.read_text(encoding="utf-8")) == original


# ---------------------------------------------------------------------------
# write_text_atomic (P2b T2) — markdown counterpart pra strategy.md, drafts, etc.
# ---------------------------------------------------------------------------


def test_write_text_atomic_creates_new_file(tmp_path: Path) -> None:
    """Texto PT-BR com acentos round-trip via UTF-8."""
    target = tmp_path / "strategy.md"
    content = (
        "---\n"
        "slug: 2026-05-18-100000-carreira-junior\n"
        "decision: post\n"
        "---\n\n"
        "## Decisao\n"
        "Postar hoje. Justificativa: gap em carreira, janela ideal, audiencia "
        "com tema 'transicao' ascendente. Acao: redigir reflexao especifica.\n"
    )

    write_text_atomic(target, content)

    assert target.exists()
    assert target.read_text(encoding="utf-8") == content
    assert not target.with_suffix(target.suffix + ".tmp").exists()


def test_write_text_atomic_survives_simulated_crash_before_replace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Crash mid-write preserva o conteudo original (mesmo invariante do JSON)."""
    target = tmp_path / "strategy.md"
    original = "# Original strategy\n\nNao deve ser sobrescrito.\n"
    target.write_text(original, encoding="utf-8")

    def crash(*args: object, **kwargs: object) -> None:
        raise RuntimeError("simulated crash")

    monkeypatch.setattr("app.scrapers.atomic.os.replace", crash)

    with pytest.raises(RuntimeError, match="simulated crash"):
        write_text_atomic(target, "# Nova versao\n\nNao deve aparecer.\n")

    assert target.read_text(encoding="utf-8") == original
