"""CLI thin wrapper sobre app.analyst.report.build.

D-04 boundary: este script NUNCA importa playwright. Pure ETL sobre SQLite.
D-2a-05: refusal JSON em stdout + exit code 5. Sucesso: JSON em stdout
         + arquivo em data/runs/<ts>/ + copy em data/situacao-latest.json.
D-2a-09: output em data/runs/<YYYY-MM-DD-HHMMSS>/ (Pitfall 7: segundos
         evitam colisao em runs consecutivos).

Uso:
    python -m app.analyst
    python -m app.analyst --db data/linkedin.sqlite3 --top-k 5
"""
from __future__ import annotations

import argparse
import json
import logging
import shutil
import sys
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.analyst.refusal import check_db_state
from app.analyst.report import build
from app.scrapers.atomic import write_json_atomic

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("analyst")

TZ_BR = ZoneInfo("America/Sao_Paulo")

_EXIT_OK = 0
_EXIT_REFUSED = 5  # D-2a-05


def _print_json(payload: dict) -> None:
    """Imprime JSON com pt-BR via UTF-8 buffer (Windows cp1252 fallback)."""
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    try:
        sys.stdout.buffer.write(text.encode("utf-8") + b"\n")
        sys.stdout.buffer.flush()
    except AttributeError:
        # Stdin/stdout pode estar wrapped em pytest capsys — fallback pra print
        print(text)


def _validate_path_argument(p: Path) -> Path:
    """T-2a-06 soft mitigation: resolve path e checa scope (workspace ou home).

    Para single-user CLI local, scope check e suficiente. Hard rejection apenas
    se path escapa workspace E home.
    """
    resolved = p.resolve()
    root = Path.cwd().resolve()
    home = Path.home().resolve()
    if not (
        str(resolved).startswith(str(root))
        or str(resolved).startswith(str(home))
    ):
        raise ValueError(f"path fora do workspace/home: {p}")
    return resolved


def main(argv: list[str] | None = None) -> int:
    """Orquestracao do analyst CLI.

    Returns:
      0  sucesso (situacao.json gerado + copiado para latest)
      5  refused (db_empty | db_stale) per D-2a-05
      (argparse handle 2 default para args invalidos)
    """
    parser = argparse.ArgumentParser(
        prog="python -m app.analyst",
        description="Analyst: le DB e emite situacao.json (RZON-01)",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=Path("data/linkedin.sqlite3"),
        help="caminho do DB SQLite (default: data/linkedin.sqlite3)",
    )
    parser.add_argument(
        "--pilares",
        type=Path,
        default=Path("references/pilares.yaml"),
        help="YAML com keywords por pilar (default: references/pilares.yaml)",
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=5,
        help="top-K posts por engagement_rate (default: 5)",
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path("data"),
        help="raiz de saida (default: data); cria data/runs/<ts>/situacao.json + data/situacao-latest.json",
    )
    args = parser.parse_args(argv)

    db_path = _validate_path_argument(args.db)
    pilares_path = _validate_path_argument(args.pilares)
    output_root = _validate_path_argument(args.output_root)

    # Refusal check FIRST (D-2a-04 + Pitfall 8)
    state, info = check_db_state(db_path)
    if state != "ok":
        payload = {
            "status": "refused",
            "reason": state,
            "days_since_last_scrape": info.get("days_since_last_scrape"),
            "suggestion": (
                "Rode `python scripts/scrape_my_activity.py --profile-slug <slug>` antes."
            ),
        }
        # Stdout para squad runtime (D-2a-05). NAO escreve latest (Open Question 5).
        _print_json(payload)
        return _EXIT_REFUSED

    # Build SituacaoReport — `now` tz-aware injetado
    now = datetime.now(TZ_BR)
    report = build(db_path, pilares_path, now, top_k=args.top_k)
    payload = asdict(report)

    # Atomic write em data/runs/<YYYY-MM-DD-HHMMSS>/situacao.json (Pitfall 7)
    timestamp = now.strftime("%Y-%m-%d-%H%M%S")
    run_dir = output_root / "runs" / timestamp
    run_dir.mkdir(parents=True, exist_ok=True)
    situacao_target = run_dir / "situacao.json"
    write_json_atomic(situacao_target, payload)

    # Copy para latest (D-2a-09 — copy, nao symlink, Windows compat)
    latest_path = output_root / "situacao-latest.json"
    shutil.copyfile(situacao_target, latest_path)

    _print_json(payload)
    log.info(
        "Situacao emitida: %s + copia em %s (window=%s, days_since_last=%s)",
        situacao_target,
        latest_path,
        report.window_status,
        report.days_since_last_post,
    )
    return _EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
