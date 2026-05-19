"""Performance analyst CLI — `python -m app.performance_analyst run`.

LEARN-02: pull engagement real para drafts published >=7d ago, grava
model_calibration. LEARN-04: gera proposta de anti_pattern se bombou.

Exit codes (PATTERNS S3):
    0  sucesso
    2  argparse invalido (default)
    5  refused — db_missing
"""
from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from app._io import print_json
from app.performance_analyst.analyst import (
    DEFAULT_BOMB_THRESHOLD,
    DEFAULT_MIN_AGE_DAYS,
    DEFAULT_PROPOSALS_DIR,
    PerformanceAnalystError,
    run_calibration,
)
from app.repo import DEFAULT_DB_PATH

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("performance_analyst")

_EXIT_OK = 0
_EXIT_REFUSED = 5


def _validate_path_argument(p: Path) -> Path:
    resolved = p.resolve()
    root = Path.cwd().resolve()
    home = Path.home().resolve()
    if not (
        str(resolved).startswith(str(root)) or str(resolved).startswith(str(home))
    ):
        raise ValueError(f"path fora do workspace/home: {p}")
    return resolved


def _cmd_run(args: argparse.Namespace) -> int:
    db_path = _validate_path_argument(args.db)
    proposals_dir = _validate_path_argument(args.proposals_dir)

    try:
        outcome = run_calibration(
            now=datetime.now(timezone.utc),
            min_age_days=args.min_age_days,
            bomb_threshold=args.bomb_threshold,
            db_path=db_path,
            proposals_dir=proposals_dir,
        )
    except PerformanceAnalystError as exc:
        payload = {
            "status": "refused",
            "reason": exc.code,
            "message": exc.message,
        }
        if exc.path is not None:
            payload["path"] = str(exc.path)
        print_json(payload)
        return _EXIT_REFUSED

    payload = {
        "status": "ok",
        **asdict(outcome),
    }
    print_json(payload)
    log.info(
        "Calibrated %d drafts (skipped: no_post=%d too_young=%d already=%d no_pred=%d) proposals=%d",
        outcome.calibrated,
        outcome.skipped_no_post_match,
        outcome.skipped_too_young,
        outcome.skipped_already_done,
        outcome.skipped_no_predicted,
        len(outcome.proposals_written),
    )
    return _EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.performance_analyst",
        description="Performance analyst: pull metrics reais + grava calibration (LEARN-02/04)",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_run = sub.add_parser("run", help="Roda calibration loop em drafts published")
    p_run.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB_PATH,
        help=f"caminho do DB (default: {DEFAULT_DB_PATH})",
    )
    p_run.add_argument(
        "--min-age-days",
        type=int,
        default=DEFAULT_MIN_AGE_DAYS,
        help=f"minimo de dias desde approve (default: {DEFAULT_MIN_AGE_DAYS})",
    )
    p_run.add_argument(
        "--bomb-threshold",
        type=float,
        default=DEFAULT_BOMB_THRESHOLD,
        help=f"actual < threshold dispara anti_pattern proposal (default: {DEFAULT_BOMB_THRESHOLD})",
    )
    p_run.add_argument(
        "--proposals-dir",
        type=Path,
        default=DEFAULT_PROPOSALS_DIR,
        help=f"diretorio pra propostas (default: {DEFAULT_PROPOSALS_DIR})",
    )
    p_run.set_defaults(func=_cmd_run)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
