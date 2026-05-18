"""CRUD do manifest `run.json` (D-2b-08) + copy_to_latest (D-2b-09).

Schema do run.json:
{
    "slug": "<YYYY-MM-DD-HHMMSS>-<pilar>-<angulo-kebab>",
    "pilar": "carreira",
    "angulo": "Reflexao 1 mes na Mobilli como junior",
    "framework": "BAB",
    "formato": "text",
    "status": "planned" | "deferred" | "drafting" | "reviewing" | "presented" | "failed",
    "created_at": "2026-05-15T14:30:12-03:00",
    "updated_at": "2026-05-15T14:31:45-03:00",
    "stages": {
        "strategist": {"status": "ok", "completed_at": "..."},
        "copywriter": {"status": "pending"},
        "critic": {"status": "pending"},
        "rewriter": {"status": "pending"},
        "presenter": {"status": "pending"},
    },
}

Strategist cria; demais estagios atualizam via `update_stage_status`.
Cada update e atomico (write_json_atomic da P1) — crash mid-write preserva original.
Defer (D-2b-10): manifest com status='deferred' NAO e copiado pra data/runs/latest/.
"""
from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from app.scrapers.atomic import write_json_atomic

LATEST_DIR_NAME = "latest"

_STAGE_NAMES = ("strategist", "copywriter", "critic", "rewriter", "presenter")


def write_initial_manifest(
    run_dir: Path,
    *,
    slug: str,
    pilar: str,
    angulo: str,
    framework: str,
    formato: str,
    status: str,
    created_at: str,
) -> dict[str, Any]:
    """Cria run.json inicial. Strategist chama isto apos decidir post|defer.

    `strategist` ja vem com status='ok' (este e o estagio que esta criando o arquivo).
    Os 4 outros estagios comecam como 'pending'.

    Retorna o manifest dict pro caller logar / inspecionar.
    """
    manifest: dict[str, Any] = {
        "slug": slug,
        "pilar": pilar,
        "angulo": angulo,
        "framework": framework,
        "formato": formato,
        "status": status,
        "created_at": created_at,
        "updated_at": created_at,
        "stages": {
            "strategist": {"status": "ok", "completed_at": created_at},
            "copywriter": {"status": "pending"},
            "critic": {"status": "pending"},
            "rewriter": {"status": "pending"},
            "presenter": {"status": "pending"},
        },
    }
    write_json_atomic(run_dir / "run.json", manifest)
    return manifest


def update_stage_status(run_dir: Path, stage: str, **stage_status: Any) -> None:
    """Read-modify-write atomico de run.json.stages[stage].

    Merge das keys novas sobre as existentes (preserva campos como
    `iterations_done` ao mudar `status`). Atualiza top-level `updated_at`.

    Re-usa `write_json_atomic` (NAO reimplementa fsync/os.replace).
    """
    manifest_path = run_dir / "run.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    existing = manifest["stages"].get(stage, {})
    manifest["stages"][stage] = {**existing, **stage_status}
    manifest["updated_at"] = datetime.now().isoformat(timespec="seconds")
    write_json_atomic(manifest_path, manifest)


def read_manifest(run_dir: Path) -> dict[str, Any]:
    """Carrega run.json como dict."""
    return json.loads((run_dir / "run.json").read_text(encoding="utf-8"))


def copy_to_latest(run_dir: Path, latest_dir: Path) -> None:
    """Replica run_dir inteiro para latest_dir (D-2b-09, Windows compat).

    Substitui completamente o conteudo de latest_dir (rmtree + copytree).
    Caller NAO deve chamar isto quando run e defer (D-2b-10).

    Retry: OneDrive/antivirus sync as vezes mantem file handles transitorios
    em arquivos recem-criados. Tentamos rmtree ate 3x com backoff curto.

    Soft-fail: se rmtree falhar com PermissionError mesmo apos retries (sync
    persistente do OneDrive/Dropbox), loga warning e SAI silenciosamente —
    os artefatos do run ja estao em <run_dir>/, apenas o atalho `latest/`
    fica desatualizado. Pipeline continua funcional via path absoluto.
    """
    import logging
    import time

    if latest_dir.exists():
        last_err: Exception | None = None
        for attempt in range(3):
            try:
                shutil.rmtree(latest_dir)
                last_err = None
                break
            except PermissionError as e:
                last_err = e
                if attempt < 2:
                    time.sleep(0.5 * (attempt + 1))
        if last_err is not None:
            logging.getLogger("manifest").warning(
                "copy_to_latest: PermissionError persistente em %s (provavel "
                "OneDrive/antivirus sync). Latest/ nao atualizado; artefatos "
                "do run permanecem em <run_dir>/. Detalhe: %s",
                latest_dir,
                last_err,
            )
            return
    shutil.copytree(run_dir, latest_dir)
