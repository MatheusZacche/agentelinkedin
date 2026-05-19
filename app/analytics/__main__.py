"""Analytics CLI — `python -m app.analytics weekly`.

Subcommand structure pra suportar comandos futuros (P6: calibration).
Exit codes (PATTERNS S3):
    0  sucesso
    2  argparse invalido (default)
    5  refused (DB missing | DB sem posts)
"""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app._io import print_json
from app.analytics.calibration import build as build_calibration
from app.analytics.report import build

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("analytics")

TZ_BR = ZoneInfo("America/Sao_Paulo")

_EXIT_OK = 0
_EXIT_REFUSED = 5


def _validate_path_argument(p: Path) -> Path:
    """T-2b-04 mitigation: resolve + check workspace/home scope (PATTERNS S4)."""
    resolved = p.resolve()
    root = Path.cwd().resolve()
    home = Path.home().resolve()
    if not (
        str(resolved).startswith(str(root)) or str(resolved).startswith(str(home))
    ):
        raise ValueError(f"path fora do workspace/home: {p}")
    return resolved


def _cmd_weekly(args: argparse.Namespace) -> int:
    """Roda o report semanal: hours + hooks + themes."""
    db_path = _validate_path_argument(args.db)

    if not db_path.exists():
        print_json(
            {
                "status": "refused",
                "reason": "db_missing",
                "path": str(db_path),
                "suggestion": "rode `python scripts/init_db.py` e `scrape_my_activity.py`",
            }
        )
        return _EXIT_REFUSED

    now = datetime.now(TZ_BR)
    report = build(db_path, now=now, top_k=args.top_k)

    if report.post_count == 0:
        print_json(
            {
                "status": "refused",
                "reason": "no_posts",
                "path": str(db_path),
                "suggestion": "rode `python scripts/scrape_my_activity.py` pra popular",
            }
        )
        return _EXIT_REFUSED

    payload = report.to_dict()
    payload["status"] = "ok"
    print_json(payload)
    log.info(
        "Analytics: %d posts + %d comments -> %d hours, %d hooks, %d themes",
        report.post_count,
        report.comment_count,
        len(report.best_hours),
        len(report.top_hooks),
        len(report.top_themes),
    )
    return _EXIT_OK


def _cmd_calibration(args: argparse.Namespace) -> int:
    """LEARN-05: MAE entre predicted e actual engagement."""
    db_path = _validate_path_argument(args.db)

    if not db_path.exists():
        print_json(
            {
                "status": "refused",
                "reason": "db_missing",
                "path": str(db_path),
                "suggestion": "rode `python scripts/init_db.py`",
            }
        )
        return _EXIT_REFUSED

    report = build_calibration(db_path)
    if report.total_rows == 0:
        print_json(
            {
                "status": "refused",
                "reason": "no_calibration_rows",
                "path": str(db_path),
                "suggestion": (
                    "rode `python -m app.archivist approve` em drafts publicados + "
                    "`python -m app.performance_analyst run` apos 7d"
                ),
            }
        )
        return _EXIT_REFUSED

    payload = report.to_dict()
    payload["status"] = "ok"
    print_json(payload)
    log.info(
        "Calibration: %d rows, %d janelas reportadas",
        report.total_rows,
        len(report.windows),
    )
    return _EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.analytics",
        description="Analytics: padroes de horario/hook/tema nos seus posts (ANALYTICS-01..04)",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    weekly = sub.add_parser(
        "weekly", help="Relatorio semanal: melhores horarios + top hooks + top temas"
    )
    weekly.add_argument(
        "--db",
        type=Path,
        default=Path("data/linkedin.sqlite3"),
        help="caminho do DB (default: data/linkedin.sqlite3)",
    )
    weekly.add_argument(
        "--top-k",
        type=int,
        default=10,
        help="quantos itens por dimensao (default: 10)",
    )
    weekly.set_defaults(func=_cmd_weekly)

    calib = sub.add_parser(
        "calibration",
        help="LEARN-05: MAE entre predicted vs actual engagement",
    )
    calib.add_argument(
        "--db",
        type=Path,
        default=Path("data/linkedin.sqlite3"),
        help="caminho do DB (default: data/linkedin.sqlite3)",
    )
    calib.set_defaults(func=_cmd_calibration)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
