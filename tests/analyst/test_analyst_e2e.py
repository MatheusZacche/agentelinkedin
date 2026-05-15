"""Testes E2E do CLI app.analyst.__main__.main (RZON-01).

Invoca direto via main(argv=...); asserta exit code + arquivos gerados.
Pitfall 7: timestamp em segundos evita colisao em runs rapidos.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

analyst_main = pytest.importorskip("app.analyst.__main__")


def test_main_emits_situacao_json_to_output_root(
    populated_db: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = [
        "--db", str(populated_db),
        "--pilares", "tests/fixtures/pilares_sample.yaml",
        "--output-root", str(tmp_path),
    ]
    exit_code = analyst_main.main(argv)
    assert exit_code == 0

    latest = tmp_path / "situacao-latest.json"
    assert latest.exists()

    runs_dir = tmp_path / "runs"
    run_dirs = list(runs_dir.iterdir())
    assert len(run_dirs) == 1
    situacao = run_dirs[0] / "situacao.json"
    assert situacao.exists()

    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data["status"] == "ok"


def test_main_refuses_on_empty_db(
    fresh_db: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """RZON-04 + D-2a-05: refusal em stdout + exit 5; latest NAO criado."""
    argv = [
        "--db", str(fresh_db),
        "--pilares", "tests/fixtures/pilares_sample.yaml",
        "--output-root", str(tmp_path),
    ]
    exit_code = analyst_main.main(argv)
    assert exit_code == 5

    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data["status"] == "refused"
    assert data["reason"] == "db_empty"
    # Open Question 5 resolution: refusal nao escreve latest
    assert not (tmp_path / "situacao-latest.json").exists()


def test_main_refuses_on_stale_db(
    populated_db: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Arrange: empurra scraped_at 8 dias atras
    stale_iso = (datetime.now(timezone.utc) - timedelta(days=8)).isoformat()
    conn = sqlite3.connect(populated_db)
    try:
        conn.execute("UPDATE posts SET scraped_at = ?", (stale_iso,))
        conn.commit()
    finally:
        conn.close()

    argv = [
        "--db", str(populated_db),
        "--pilares", "tests/fixtures/pilares_sample.yaml",
        "--output-root", str(tmp_path),
    ]
    exit_code = analyst_main.main(argv)
    assert exit_code == 5

    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data["status"] == "refused"
    assert data["reason"] == "db_stale"
    assert data["days_since_last_scrape"] == 8


def test_main_uses_seconds_in_timestamp_dir(
    populated_db: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Pitfall 7: dir timestamp tem segundos; 2 runs sucessivos -> 2 dirs."""
    argv = [
        "--db", str(populated_db),
        "--pilares", "tests/fixtures/pilares_sample.yaml",
        "--output-root", str(tmp_path),
    ]
    assert analyst_main.main(argv) == 0
    capsys.readouterr()
    # tempo passa entre os 2 runs (segundos resolvem)
    import time
    time.sleep(1.1)
    assert analyst_main.main(argv) == 0
    capsys.readouterr()

    runs_dir = tmp_path / "runs"
    run_dirs = sorted(runs_dir.iterdir())
    assert len(run_dirs) == 2
    assert run_dirs[0].name != run_dirs[1].name
