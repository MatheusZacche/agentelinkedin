"""Tests for analytics calibration subcommand (P6 LEARN-05)."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from app.analytics import __main__ as cli
from app.analytics.calibration import build


def _seed_calibration_rows(
    db: Path, pairs: list[tuple[float, float]], base_ts: str = "2026-05-19T10:00:00+00:00"
) -> None:
    """Insert N (predicted, actual) pairs com captured_at incrementando.

    Cria drafts dummy primeiro (FK constraint). Cada par vira uma linha
    em model_calibration com delta + abs_error calculados.
    """
    conn = sqlite3.connect(db)
    try:
        for i, (predicted, actual) in enumerate(pairs):
            cur = conn.execute(
                """INSERT INTO drafts (created_at, status, text, predicted_engagement)
                   VALUES (?, 'published', ?, ?)""",
                (base_ts, f"draft #{i}", predicted),
            )
            draft_id = cur.lastrowid
            delta = actual - predicted
            captured = base_ts[:-6] + f"{i:02d}+00:00"
            conn.execute(
                """INSERT INTO model_calibration
                   (draft_id, predicted_engagement, actual_engagement, delta,
                    abs_error, captured_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (draft_id, predicted, actual, delta, abs(delta), captured),
            )
        conn.commit()
    finally:
        conn.close()


def test_mae_computed_correctly(fresh_db: Path) -> None:
    # delta values: 0.1, -0.2, 0.3 → MAE = (0.1 + 0.2 + 0.3) / 3 = 0.2
    _seed_calibration_rows(fresh_db, [(0.5, 0.6), (0.7, 0.5), (0.4, 0.7)])

    report = build(fresh_db)
    assert report.total_rows == 3

    all_window = next(w for w in report.windows if w.window == "all")
    assert all_window.n == 3
    assert all_window.mae == pytest.approx(0.2)
    assert all_window.mean_predicted == pytest.approx((0.5 + 0.7 + 0.4) / 3)
    assert all_window.mean_actual == pytest.approx((0.6 + 0.5 + 0.7) / 3)


def test_window_sizes_respected(fresh_db: Path) -> None:
    # 7 rows so last_5 != last_10 != all
    pairs = [(0.5, 0.5 + i * 0.01) for i in range(7)]
    _seed_calibration_rows(fresh_db, pairs)

    report = build(fresh_db)
    last_5 = next(w for w in report.windows if w.window == "last_5")
    last_10 = next(w for w in report.windows if w.window == "last_10")
    all_w = next(w for w in report.windows if w.window == "all")
    assert last_5.n == 5
    assert last_10.n == 7  # only 7 rows total, capped
    assert all_w.n == 7


def test_empty_db_returns_zero_rows(fresh_db: Path) -> None:
    report = build(fresh_db)
    assert report.total_rows == 0
    assert report.windows == ()


def test_to_dict_shape(fresh_db: Path) -> None:
    _seed_calibration_rows(fresh_db, [(0.5, 0.6)])
    report = build(fresh_db)
    d = report.to_dict()
    assert d["total_rows"] == 1
    assert len(d["windows"]) >= 1
    first = d["windows"][0]
    assert set(first.keys()) == {"window", "n", "mae", "mean_predicted", "mean_actual", "mean_delta"}


def test_cli_calibration_refuses_when_empty(fresh_db: Path, capsys) -> None:
    code = cli.main(["calibration", "--db", str(fresh_db)])
    assert code == 5
    payload = json.loads(capsys.readouterr().out)
    assert payload["reason"] == "no_calibration_rows"


def test_cli_calibration_outputs_json(fresh_db: Path, capsys) -> None:
    _seed_calibration_rows(fresh_db, [(0.5, 0.6), (0.7, 0.5)])
    code = cli.main(["calibration", "--db", str(fresh_db)])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "ok"
    assert payload["total_rows"] == 2
    windows = payload["windows"]
    all_w = next(w for w in windows if w["window"] == "all")
    assert all_w["n"] == 2
    assert all_w["mae"] == pytest.approx(0.15, abs=0.001)


def test_cli_calibration_refuses_db_missing(tmp_path: Path, capsys) -> None:
    code = cli.main(["calibration", "--db", str(tmp_path / "nope.sqlite3")])
    assert code == 5
    payload = json.loads(capsys.readouterr().out)
    assert payload["reason"] == "db_missing"
