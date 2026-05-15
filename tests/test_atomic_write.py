"""Testes do helper write_json_atomic (SCRAPE-04, D-05).

Cobre 3 cenarios:
  - Write em arquivo novo (criacao)
  - Replace de arquivo existente
  - Crash simulado pre-replace preserva original

OneDrive interference nao e simulada — mitigation e via os.fsync (Pitfall 2)
+ user excluir runs/ do OneDrive sync (acao manual fora do escopo).
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from app.scrapers.atomic import write_json_atomic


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
