"""LEARN-05: MAE calibration report.

Le `model_calibration` rows e computa Mean Absolute Error entre predicted
e actual engagement ao longo do tempo. Bucketing por janelas (last 5,
last 10, last 30, all) ajuda o usuario a ver drift.

Pure-SQL/Python. Zero LLM. Free.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class WindowMAE:
    window: str
    n: int
    mae: float
    mean_predicted: float
    mean_actual: float
    mean_delta: float  # actual - predicted (negativo = LLM superestima)


@dataclass(frozen=True)
class CalibrationReport:
    total_rows: int
    windows: tuple[WindowMAE, ...]

    def to_dict(self) -> dict:
        return {
            "total_rows": self.total_rows,
            "windows": [
                {
                    "window": w.window,
                    "n": w.n,
                    "mae": round(w.mae, 4),
                    "mean_predicted": round(w.mean_predicted, 4),
                    "mean_actual": round(w.mean_actual, 4),
                    "mean_delta": round(w.mean_delta, 4),
                }
                for w in self.windows
            ],
        }


WINDOW_SIZES = (("last_5", 5), ("last_10", 10), ("last_30", 30))


def _compute_window(
    conn: sqlite3.Connection, label: str, limit: int | None
) -> WindowMAE | None:
    """Computa MAE pra um subset (last-N por captured_at DESC ou ALL)."""
    if limit is None:
        rows = conn.execute(
            "SELECT predicted_engagement, actual_engagement, delta, abs_error "
            "FROM model_calibration"
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT predicted_engagement, actual_engagement, delta, abs_error "
            "FROM model_calibration ORDER BY captured_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    if not rows:
        return None
    n = len(rows)
    mae = sum(r["abs_error"] for r in rows) / n
    mean_p = sum(r["predicted_engagement"] for r in rows) / n
    mean_a = sum(r["actual_engagement"] for r in rows) / n
    mean_d = sum(r["delta"] for r in rows) / n
    return WindowMAE(
        window=label,
        n=n,
        mae=mae,
        mean_predicted=mean_p,
        mean_actual=mean_a,
        mean_delta=mean_d,
    )


def build(db_path: Path) -> CalibrationReport:
    """Computa MAE em windows last_5/10/30/all. Retorna report frozen."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        total = conn.execute(
            "SELECT COUNT(*) AS n FROM model_calibration"
        ).fetchone()["n"]
        windows: list[WindowMAE] = []
        for label, size in WINDOW_SIZES:
            w = _compute_window(conn, label, size)
            if w is not None:
                windows.append(w)
        all_w = _compute_window(conn, "all", None)
        if all_w is not None:
            windows.append(all_w)
        return CalibrationReport(total_rows=int(total), windows=tuple(windows))
    finally:
        conn.close()
