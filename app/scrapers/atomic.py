"""Atomic JSON/text writes — survives crash + OneDrive sync."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    """Grava JSON atomicamente: .tmp + fsync + os.replace.

    Per Pitfall 2 (RESEARCH.md): fsync antes do replace garante durabilidade
    mesmo se OS ou OneDrive interferir. os.replace e atomic em Win/POSIX 3.3+.
    Per D-05: caller usa isto para save-as-you-go por post.

    Caller e responsavel por validar `path` (T-03) e tamanho do `payload` (T-06).
    Excecoes (OSError, etc) propagam — caller decide o que fazer.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    data = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
    try:
        os.write(fd, data)
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(tmp, path)


def write_text_atomic(path: Path, content: str, *, encoding: str = "utf-8") -> None:
    """Grava texto atomicamente: .tmp + fsync + os.replace (analogo a write_json_atomic).

    Usado por estagios de P2b (strategist, copywriter, rewriter, presenter) para escrever
    `strategy.md`, drafts/v0N.md, presented.md sem corromper estado em caso de crash.

    Caller e responsavel por validar `path` e codificar `content` adequadamente
    (padrao UTF-8 cobre PT-BR + emojis).
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    data = content.encode(encoding)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
    try:
        os.write(fd, data)
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(tmp, path)
