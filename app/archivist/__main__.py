"""Archivist CLI — `python -m app.archivist {approve|publish}`.

LEARN-01: persiste drafts aprovados + predicted_engagement pro learning loop.

Exit codes (PATTERNS S3):
    0  sucesso
    2  argparse invalido (default argparse)
    5  refused — db_missing | draft_missing | score_missing | strategy_missing
                | draft_not_found | not_approved | invalid_url
"""
from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import asdict
from pathlib import Path

from app._io import print_json
from app.archivist.archive import (
    ArchivistError,
    approve_draft,
    publish_draft,
)
from app.repo import DEFAULT_DB_PATH

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("archivist")

_EXIT_OK = 0
_EXIT_REFUSED = 5


def _validate_path_argument(p: Path) -> Path:
    """Mantem invariant de paths dentro de workspace/home (PATTERNS S4)."""
    resolved = p.resolve()
    root = Path.cwd().resolve()
    home = Path.home().resolve()
    if not (
        str(resolved).startswith(str(root)) or str(resolved).startswith(str(home))
    ):
        raise ValueError(f"path fora do workspace/home: {p}")
    return resolved


def _cmd_approve(args: argparse.Namespace) -> int:
    run_dir = _validate_path_argument(args.run)
    db_path = _validate_path_argument(args.db)

    if not run_dir.exists():
        print_json(
            {
                "status": "refused",
                "reason": "run_dir_missing",
                "path": str(run_dir),
                "suggestion": "rode `python -m app.strategist` e o pipeline completo",
            }
        )
        return _EXIT_REFUSED

    try:
        result = approve_draft(
            run_dir=run_dir, draft_label=args.draft, db_path=db_path
        )
    except ArchivistError as exc:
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
        **asdict(result),
    }
    print_json(payload)
    log.info(
        "Archivist approved draft_id=%d slug=%s label=%s predicted=%.2f anti_pattern_pass=%s",
        result.draft_id,
        result.slug,
        result.draft_label,
        result.predicted_engagement or 0.0,
        result.anti_pattern_pass,
    )
    return _EXIT_OK


def _cmd_publish(args: argparse.Namespace) -> int:
    db_path = _validate_path_argument(args.db)

    try:
        result = publish_draft(draft_id=args.draft_id, url=args.url, db_path=db_path)
    except ArchivistError as exc:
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
        **asdict(result),
        "status": "ok",
    }
    print_json(payload)
    log.info(
        "Archivist published draft_id=%d url=%s",
        result.draft_id,
        result.published_url,
    )
    return _EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.archivist",
        description="Archivist: aprova e publica drafts no DB (LEARN-01)",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_approve = sub.add_parser("approve", help="Marca draft como approved + grava predicted_engagement")
    p_approve.add_argument(
        "--run",
        type=Path,
        default=Path("data/runs/latest"),
        help="run dir (default: data/runs/latest)",
    )
    p_approve.add_argument(
        "--draft",
        required=True,
        help='label do draft no run (ex: "v01", "v03-r1")',
    )
    p_approve.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB_PATH,
        help=f"caminho do DB (default: {DEFAULT_DB_PATH})",
    )
    p_approve.set_defaults(func=_cmd_approve)

    p_publish = sub.add_parser("publish", help="Marca draft como published + grava URL")
    p_publish.add_argument(
        "--draft-id",
        type=int,
        required=True,
        help="draft_id retornado pelo approve",
    )
    p_publish.add_argument(
        "--url",
        required=True,
        help="URL publica do post no LinkedIn",
    )
    p_publish.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB_PATH,
        help=f"caminho do DB (default: {DEFAULT_DB_PATH})",
    )
    p_publish.set_defaults(func=_cmd_publish)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
