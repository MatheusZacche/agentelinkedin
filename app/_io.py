"""Shared I/O helpers for CLI stages.

Extracted from app/analyst/__main__.py (Pitfall 10 — Windows cp1252 stdout).
Shared by todos os estagios de P2b (strategist, copywriter, critic, rewriter, presenter)
para que `print(json.dumps(...))` com acentos pt-BR nao quebre em Windows cp1252.
"""
from __future__ import annotations

import json
import sys
from typing import Any


def print_json(payload: dict[str, Any]) -> None:
    """Imprime JSON com pt-BR via UTF-8 buffer (Windows cp1252 fallback).

    Em Windows com locale pt-BR (cp1252), `print(json.dumps(payload, ensure_ascii=False))`
    crasha em UnicodeEncodeError para caracteres fora do cp1252 (ex: emoji, alguns acentos).
    Solucao: escrever bytes UTF-8 direto no `sys.stdout.buffer`.

    Em pytest com capsys, `sys.stdout.buffer` pode estar wrapped — fallback pra print().
    """
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    try:
        sys.stdout.buffer.write(text.encode("utf-8") + b"\n")
        sys.stdout.buffer.flush()
    except AttributeError:
        # Stdin/stdout pode estar wrapped em pytest capsys — fallback pra print
        print(text)
