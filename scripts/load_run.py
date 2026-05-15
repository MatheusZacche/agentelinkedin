"""Thin CLI sobre app.loaders.activity.load_activity_json.

D-04 boundary: este script NUNCA importa playwright. Pure ETL.

Uso:
    python scripts/load_run.py --run runs/<date-slug>/activity.json
    python scripts/load_run.py --run X.json --db data/linkedin.sqlite3 --dedupe-window-hours 24
"""
import argparse
import logging
import sys
from pathlib import Path

# Garante que `app` e importavel ao rodar `python scripts/load_run.py` direto
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.loaders.activity import load_activity_json  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("load_run")


def _validate_output_path(p: Path) -> Path:
    """T-03 mitigation: ensure path is under workspace root ou home (no traversal)."""
    resolved = p.resolve()
    root = Path.cwd().resolve()
    home = Path.home().resolve()
    if not (
        str(resolved).startswith(str(root))
        or str(resolved).startswith(str(home))
    ):
        raise ValueError(f"--run path fora do workspace: {p}")
    return resolved


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, required=True, help="path para activity.json")
    ap.add_argument("--db", type=Path, default=Path("data/linkedin.sqlite3"))
    ap.add_argument("--dedupe-window-hours", type=int, default=24)
    args = ap.parse_args()

    run_path = _validate_output_path(args.run)

    report = load_activity_json(
        run_path,
        args.db,
        dedupe_window_hours=args.dedupe_window_hours,
    )
    log.info("Load report: %s", report)
    return 0 if report.succeeded else 4


if __name__ == "__main__":
    sys.exit(main())
