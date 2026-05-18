"""Testes do CRUD de run.json (app/runs/manifest.py).

Cobre 8 cenarios:
  1. Manifest inicial tem 5 stages, strategist=ok, demais=pending
  2. Inicial aceita status='deferred' (D-2b-10)
  3. update_stage_status preserva outros stages
  4. update_stage_status merge de keys existentes
  5. read_manifest round-trip
  6. copy_to_latest substitui dir existente
  7. copy_to_latest preserva subdirs
  8. update_stage_status atomico sob crash simulado (re-uso de write_json_atomic)
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

manifest_mod = pytest.importorskip("app.runs.manifest")


# ---------------------------------------------------------------------------
# write_initial_manifest
# ---------------------------------------------------------------------------


def _common_initial_kwargs() -> dict:
    return {
        "slug": "2026-05-18-100000-carreira-junior-mobilli",
        "pilar": "carreira",
        "angulo": "Reflexao 1 mes na Mobilli como junior",
        "framework": "BAB",
        "formato": "text",
        "created_at": "2026-05-18T10:00:00-03:00",
    }


def test_write_initial_manifest_includes_5_stages_pending(tmp_path: Path) -> None:
    """run.json inicial tem todos os 5 stages; strategist=ok, demais=pending."""
    run_dir = tmp_path / "runs" / "test-run"
    run_dir.mkdir(parents=True)

    manifest_mod.write_initial_manifest(
        run_dir, **_common_initial_kwargs(), status="planned"
    )

    manifest = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert manifest["slug"] == "2026-05-18-100000-carreira-junior-mobilli"
    assert manifest["pilar"] == "carreira"
    assert manifest["status"] == "planned"
    assert manifest["created_at"] == "2026-05-18T10:00:00-03:00"
    assert manifest["updated_at"] == "2026-05-18T10:00:00-03:00"

    stages = manifest["stages"]
    assert set(stages.keys()) == {"strategist", "copywriter", "critic", "rewriter", "presenter"}
    assert stages["strategist"]["status"] == "ok"
    assert stages["strategist"]["completed_at"] == "2026-05-18T10:00:00-03:00"
    for s in ("copywriter", "critic", "rewriter", "presenter"):
        assert stages[s] == {"status": "pending"}


def test_write_initial_manifest_with_deferred_status(tmp_path: Path) -> None:
    """status='deferred' aceito (D-2b-10 — defer flow)."""
    run_dir = tmp_path / "runs" / "test-deferred"
    run_dir.mkdir(parents=True)

    manifest_mod.write_initial_manifest(
        run_dir, **_common_initial_kwargs(), status="deferred"
    )

    manifest = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "deferred"


# ---------------------------------------------------------------------------
# update_stage_status
# ---------------------------------------------------------------------------


def test_update_stage_status_preserves_other_stages(tmp_path: Path) -> None:
    """Atualizar copywriter NAO toca os demais stages; updated_at muda."""
    run_dir = tmp_path / "runs" / "test"
    run_dir.mkdir(parents=True)
    manifest_mod.write_initial_manifest(
        run_dir, **_common_initial_kwargs(), status="drafting"
    )
    initial = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    initial_updated_at = initial["updated_at"]

    manifest_mod.update_stage_status(run_dir, "copywriter", status="running")

    after = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert after["stages"]["copywriter"] == {"status": "running"}
    # critic / rewriter / presenter intactos
    for s in ("critic", "rewriter", "presenter"):
        assert after["stages"][s] == {"status": "pending"}
    # strategist intacto (manteve completed_at)
    assert after["stages"]["strategist"]["status"] == "ok"
    assert "completed_at" in after["stages"]["strategist"]
    # updated_at mudou
    assert after["updated_at"] != initial_updated_at


def test_update_stage_status_merges_existing_keys(tmp_path: Path) -> None:
    """Stage com {status: running, iterations_done: 1} + update {iterations_done: 2}
    -> merged {status: running, iterations_done: 2}."""
    run_dir = tmp_path / "runs" / "test"
    run_dir.mkdir(parents=True)
    manifest_mod.write_initial_manifest(
        run_dir, **_common_initial_kwargs(), status="drafting"
    )

    manifest_mod.update_stage_status(
        run_dir, "critic", status="running", iterations_done=1
    )
    manifest_mod.update_stage_status(run_dir, "critic", iterations_done=2)

    manifest = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert manifest["stages"]["critic"] == {"status": "running", "iterations_done": 2}


# ---------------------------------------------------------------------------
# read_manifest
# ---------------------------------------------------------------------------


def test_read_manifest_returns_dict(tmp_path: Path) -> None:
    """read_manifest faz round-trip do manifest (modulo updated_at em rewrites)."""
    run_dir = tmp_path / "runs" / "test"
    run_dir.mkdir(parents=True)
    written = manifest_mod.write_initial_manifest(
        run_dir, **_common_initial_kwargs(), status="planned"
    )

    read = manifest_mod.read_manifest(run_dir)
    assert read == written


# ---------------------------------------------------------------------------
# copy_to_latest
# ---------------------------------------------------------------------------


def test_copy_to_latest_replaces_existing_dir(tmp_path: Path) -> None:
    """latest_dir pre-existente com conteudo stale e completamente substituido."""
    run_dir = tmp_path / "runs" / "novo"
    run_dir.mkdir(parents=True)
    (run_dir / "run.json").write_text('{"slug": "novo"}', encoding="utf-8")
    (run_dir / "strategy.md").write_text("# Novo run\n", encoding="utf-8")

    latest = tmp_path / "runs" / "latest"
    latest.mkdir(parents=True)
    (latest / "run.json").write_text('{"slug": "stale"}', encoding="utf-8")
    (latest / "stale_file.md").write_text("velho\n", encoding="utf-8")

    manifest_mod.copy_to_latest(run_dir, latest)

    assert (latest / "run.json").read_text(encoding="utf-8") == '{"slug": "novo"}'
    assert (latest / "strategy.md").exists()
    assert not (latest / "stale_file.md").exists()


def test_copy_to_latest_preserves_subdirs(tmp_path: Path) -> None:
    """Subdirs (drafts/, scores/) sao replicados completamente."""
    run_dir = tmp_path / "runs" / "novo"
    (run_dir / "drafts").mkdir(parents=True)
    (run_dir / "scores").mkdir(parents=True)
    (run_dir / "run.json").write_text('{"slug": "novo"}', encoding="utf-8")
    (run_dir / "drafts" / "v01.md").write_text("draft 1\n", encoding="utf-8")
    (run_dir / "scores" / "v01.json").write_text('{"score": 0.7}', encoding="utf-8")

    latest = tmp_path / "runs" / "latest"
    manifest_mod.copy_to_latest(run_dir, latest)

    assert (latest / "drafts" / "v01.md").read_text(encoding="utf-8") == "draft 1\n"
    assert (latest / "scores" / "v01.json").read_text(encoding="utf-8") == '{"score": 0.7}'


# ---------------------------------------------------------------------------
# Atomic crash invariant — re-uso de write_json_atomic
# ---------------------------------------------------------------------------


def test_update_stage_status_atomic_under_simulated_crash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Crash em os.replace durante update -> manifest original preservado."""
    run_dir = tmp_path / "runs" / "test"
    run_dir.mkdir(parents=True)
    original = manifest_mod.write_initial_manifest(
        run_dir, **_common_initial_kwargs(), status="planned"
    )

    def crash(*args: object, **kwargs: object) -> None:
        raise RuntimeError("simulated crash mid-update")

    monkeypatch.setattr("app.scrapers.atomic.os.replace", crash)

    with pytest.raises(RuntimeError, match="simulated crash"):
        manifest_mod.update_stage_status(run_dir, "copywriter", status="running")

    # Original preservado
    after = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert after == original
