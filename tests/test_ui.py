"""Tests for app/ui.py — focused on pure data loaders.

Streamlit rendering tested separately via streamlit.testing.v1.AppTest in
test_ui_smoke. Aqui cobrimos so a logica que nao toca o framework GUI.
"""
from __future__ import annotations

import json
from pathlib import Path

from app.ui import list_runs, load_presented, load_situacao


# ---------------------------------------------------------------------------
# load_situacao
# ---------------------------------------------------------------------------


def test_load_situacao_returns_none_when_missing(tmp_path: Path) -> None:
    assert load_situacao(tmp_path / "missing.json") is None


def test_load_situacao_returns_dict_when_valid(tmp_path: Path) -> None:
    path = tmp_path / "sit.json"
    payload = {"status": "ok", "weekday_pt": "sexta"}
    path.write_text(json.dumps(payload), encoding="utf-8")
    out = load_situacao(path)
    assert out == payload


def test_load_situacao_returns_none_on_invalid_json(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("not valid json{", encoding="utf-8")
    assert load_situacao(path) is None


# ---------------------------------------------------------------------------
# load_presented
# ---------------------------------------------------------------------------


def test_load_presented_returns_none_when_missing(tmp_path: Path) -> None:
    assert load_presented(tmp_path) is None


def test_load_presented_returns_text_when_present(tmp_path: Path) -> None:
    (tmp_path / "presented.md").write_text("# Hello", encoding="utf-8")
    assert load_presented(tmp_path) == "# Hello"


# ---------------------------------------------------------------------------
# list_runs — use temp dir then monkeypatch the module-level paths
# ---------------------------------------------------------------------------


def _make_run(base: Path, slug: str, *, with_run_json: bool = True, with_presented: bool = False) -> None:
    run_dir = base / slug
    run_dir.mkdir(parents=True, exist_ok=True)
    if with_run_json:
        (run_dir / "run.json").write_text(
            json.dumps(
                {
                    "slug": slug,
                    "status": "drafting",
                    "pilar": "carreira",
                    "angulo": "teste",
                    "created_at": f"{slug[:19]}+00:00",
                }
            ),
            encoding="utf-8",
        )
    if with_presented:
        (run_dir / "presented.md").write_text("# Drafts", encoding="utf-8")


def test_list_runs_returns_empty_when_no_dirs(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("app.ui.RUNS_DIR", tmp_path / "no_runs")
    monkeypatch.setattr("app.ui.SMOKE_RUNS_DIR", tmp_path / "no_smoke")
    assert list_runs() == []


def test_list_runs_sorted_desc(tmp_path: Path, monkeypatch) -> None:
    runs_dir = tmp_path / "runs"
    monkeypatch.setattr("app.ui.RUNS_DIR", runs_dir)
    monkeypatch.setattr("app.ui.SMOKE_RUNS_DIR", tmp_path / "smoke")

    _make_run(runs_dir, "2026-04-10")
    _make_run(runs_dir, "2026-05-18")
    _make_run(runs_dir, "2026-05-01")

    out = list_runs()
    assert [r["slug"] for r in out] == ["2026-05-18", "2026-05-01", "2026-04-10"]


def test_list_runs_excludes_latest_symlink_dir(tmp_path: Path, monkeypatch) -> None:
    runs_dir = tmp_path / "runs"
    monkeypatch.setattr("app.ui.RUNS_DIR", runs_dir)
    monkeypatch.setattr("app.ui.SMOKE_RUNS_DIR", tmp_path / "smoke")

    _make_run(runs_dir, "2026-05-18-real")
    (runs_dir / "latest").mkdir(parents=True)

    out = list_runs()
    slugs = {r["slug"] for r in out}
    assert "2026-05-18-real" in slugs
    assert "latest" not in slugs


def test_list_runs_respects_limit(tmp_path: Path, monkeypatch) -> None:
    runs_dir = tmp_path / "runs"
    monkeypatch.setattr("app.ui.RUNS_DIR", runs_dir)
    monkeypatch.setattr("app.ui.SMOKE_RUNS_DIR", tmp_path / "smoke")

    for i in range(10):
        _make_run(runs_dir, f"2026-05-{10 + i}")

    out = list_runs(limit=3)
    assert len(out) == 3


def test_list_runs_includes_smoke_when_flag(tmp_path: Path, monkeypatch) -> None:
    runs_dir = tmp_path / "runs"
    smoke_dir = tmp_path / "smoke"
    monkeypatch.setattr("app.ui.RUNS_DIR", runs_dir)
    monkeypatch.setattr("app.ui.SMOKE_RUNS_DIR", smoke_dir)

    _make_run(runs_dir, "2026-05-18-prod")
    _make_run(smoke_dir, "2026-05-18-smoke")

    out = list_runs(include_smoke=True)
    slugs = {r["slug"] for r in out}
    assert "2026-05-18-prod" in slugs
    assert "2026-05-18-smoke" in slugs


def test_list_runs_omits_smoke_when_flag_false(tmp_path: Path, monkeypatch) -> None:
    runs_dir = tmp_path / "runs"
    smoke_dir = tmp_path / "smoke"
    monkeypatch.setattr("app.ui.RUNS_DIR", runs_dir)
    monkeypatch.setattr("app.ui.SMOKE_RUNS_DIR", smoke_dir)

    _make_run(runs_dir, "prod-run")
    _make_run(smoke_dir, "smoke-run")

    out = list_runs(include_smoke=False)
    slugs = {r["slug"] for r in out}
    assert "prod-run" in slugs
    assert "smoke-run" not in slugs


def test_list_runs_handles_missing_run_json(tmp_path: Path, monkeypatch) -> None:
    runs_dir = tmp_path / "runs"
    monkeypatch.setattr("app.ui.RUNS_DIR", runs_dir)
    monkeypatch.setattr("app.ui.SMOKE_RUNS_DIR", tmp_path / "smoke")

    _make_run(runs_dir, "incomplete", with_run_json=False)

    out = list_runs()
    assert out[0]["slug"] == "incomplete"
    assert out[0]["has_run_json"] is False
    assert out[0]["status"] == "unknown"


def test_list_runs_handles_corrupt_run_json(tmp_path: Path, monkeypatch) -> None:
    runs_dir = tmp_path / "runs"
    monkeypatch.setattr("app.ui.RUNS_DIR", runs_dir)
    monkeypatch.setattr("app.ui.SMOKE_RUNS_DIR", tmp_path / "smoke")

    bad = runs_dir / "corrupt"
    bad.mkdir(parents=True)
    (bad / "run.json").write_text("not json", encoding="utf-8")

    out = list_runs()
    assert out[0]["slug"] == "corrupt"
    assert out[0]["has_run_json"] is True
    assert out[0]["status"] == "unknown"  # falls through to default


def test_list_runs_detects_has_presented(tmp_path: Path, monkeypatch) -> None:
    runs_dir = tmp_path / "runs"
    monkeypatch.setattr("app.ui.RUNS_DIR", runs_dir)
    monkeypatch.setattr("app.ui.SMOKE_RUNS_DIR", tmp_path / "smoke")

    _make_run(runs_dir, "with-pres", with_presented=True)
    _make_run(runs_dir, "without-pres", with_presented=False)

    out = list_runs()
    by_slug = {r["slug"]: r for r in out}
    assert by_slug["with-pres"]["has_presented"] is True
    assert by_slug["without-pres"]["has_presented"] is False
