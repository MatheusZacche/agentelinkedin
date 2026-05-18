"""CLI thin wrapper sobre app.strategist.strategy.build_strategy.

Implements STRAT-01..04 + D-2b-09 (copy_to_latest) + D-2b-10 (defers em
<slug>-deferred/, NAO copia pra latest).

Uso:
    python -m app.strategist
    python -m app.strategist --situacao data/runs/latest/situacao.json
    python -m app.strategist --brief templates/post_brief.md
    python -m app.strategist --output-root /tmp/test

Exit codes (D-2b-10 + RESEARCH Pitfall 2):
    0  sucesso (incluindo defer — defer e exito de raciocinio)
    1  falha LLM (rate limit, connection, status error)
    2  argparse invalido (default)
    5  refused (situacao.json missing OR status != 'ok')
"""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import anthropic
import frontmatter

from app._io import print_json
from app.runs.manifest import copy_to_latest, write_initial_manifest
from app.scrapers.atomic import write_text_atomic
from app.strategist.strategy import build_strategy

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("strategist")

TZ_BR = ZoneInfo("America/Sao_Paulo")

_EXIT_OK = 0
_EXIT_FAILED = 1  # RESEARCH Pitfall 2: LLM failures
_EXIT_REFUSED = 5  # D-2a-05


def _validate_path_argument(p: Path) -> Path:
    """T-2b-04 / T-2a-06 soft mitigation: resolve path e checa scope (workspace ou home).

    Copy verbatim de app/analyst/__main__.py (PATTERNS.md S4 — copia ao inves
    de importar pra manter estagios independentes).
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


def _render_strategy_md(report) -> str:
    """Combina frontmatter + body num strategy.md servisado pra disco."""
    metadata: dict = {
        "slug": report.slug,
        "decision": report.decision,
        "pilar": report.pilar,
        "angulo": report.angulo,
        "framework": report.framework,
        "formato": report.formato,
        "hook_type": report.hook_type,
        "predicted_engagement_prior": report.predicted_engagement_prior,
        "briefing_used": report.briefing_used,
        "created_at": report.created_at,
    }
    if report.decision == "defer":
        if report.next_ideal_date is not None:
            metadata["next_ideal_date"] = report.next_ideal_date
        if report.defer_reason is not None:
            metadata["defer_reason"] = report.defer_reason
    post = frontmatter.Post(content=report.rationale_md, **metadata)
    return frontmatter.dumps(post)


def main(argv: list[str] | None = None) -> int:
    """Orquestracao do strategist CLI.

    Returns:
      0  sucesso (post|defer)
      1  LLM falhou (network, rate-limit, status)
      5  refused (situacao missing | status != 'ok')
      2  argparse (default)
    """
    parser = argparse.ArgumentParser(
        prog="python -m app.strategist",
        description="Strategist: le situacao.json + briefing opcional -> strategy.md (STRAT-01..04)",
    )
    parser.add_argument(
        "--situacao",
        type=Path,
        default=Path("data/runs/latest/situacao.json"),
        help="caminho do situacao.json (default: data/runs/latest/situacao.json)",
    )
    parser.add_argument(
        "--brief",
        type=Path,
        default=None,
        help="caminho do briefing opcional (D-2b-11). Sem brief, strategist propoe topico.",
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path("data"),
        help="raiz de saida (default: data); cria data/runs/<slug>/strategy.md + run.json",
    )
    parser.add_argument(
        "--run",
        type=Path,
        default=None,
        help="(reservado) re-executar em run dir existente — nao usado em v1",
    )
    args = parser.parse_args(argv)

    # Validate paths primeiro (T-2b-04)
    situacao_path = _validate_path_argument(args.situacao)
    output_root = _validate_path_argument(args.output_root)
    brief_path = _validate_path_argument(args.brief) if args.brief else None

    # Refusal check 1: situacao.json exists
    if not situacao_path.exists():
        print_json(
            {
                "status": "refused",
                "reason": "situacao_missing",
                "path": str(situacao_path),
                "suggestion": "rode `python -m app.analyst` primeiro pra gerar situacao.json",
            }
        )
        return _EXIT_REFUSED

    # Load situacao
    import json

    situacao = json.loads(situacao_path.read_text(encoding="utf-8"))

    # Refusal check 2: status == 'ok'
    if situacao.get("status") != "ok":
        print_json(
            {
                "status": "refused",
                "reason": "situacao_not_ok",
                "situacao_status": situacao.get("status"),
                "suggestion": "rode `python -m app.analyst` pra regenerar situacao.json",
            }
        )
        return _EXIT_REFUSED

    # Load brief (optional)
    brief_text: str | None = None
    if brief_path is not None:
        brief_text = brief_path.read_text(encoding="utf-8")

    now = datetime.now(TZ_BR)

    # Build strategy (catch SDK errors per RESEARCH Pitfall 2)
    try:
        report = build_strategy(
            situacao,
            brief_text=brief_text,
            brief_path=str(args.brief) if args.brief else None,
            now=now,
        )
    except anthropic.APIConnectionError as e:
        log.error("anthropic unreachable: %s", e.__cause__)
        print_json(
            {"status": "failed", "reason": "llm_connection_error", "message": str(e)}
        )
        return _EXIT_FAILED
    except anthropic.RateLimitError as e:
        log.error("anthropic rate-limited: %s", e)
        print_json(
            {"status": "failed", "reason": "llm_rate_limit", "message": str(e)}
        )
        return _EXIT_FAILED
    except anthropic.APIStatusError as e:
        log.error("anthropic status %s: %s", e.status_code, e.response)
        print_json(
            {
                "status": "failed",
                "reason": "llm_api_error",
                "status_code": e.status_code,
                "message": str(e),
            }
        )
        return _EXIT_FAILED

    # Build run dir (D-2b-07: slug includes -deferred for defers)
    run_dir = output_root / "runs" / report.slug
    run_dir.mkdir(parents=True, exist_ok=True)

    # Write strategy.md atomically
    strategy_md_text = _render_strategy_md(report)
    write_text_atomic(run_dir / "strategy.md", strategy_md_text)

    # Write initial manifest (5 stages: strategist=ok, others=pending)
    manifest_status = "deferred" if report.decision == "defer" else "drafting"
    write_initial_manifest(
        run_dir,
        slug=report.slug,
        pilar=report.pilar,
        angulo=report.angulo,
        framework=report.framework,
        formato=report.formato,
        status=manifest_status,
        created_at=report.created_at,
    )

    # Copy to latest only when NOT deferred (D-2b-10)
    if report.decision != "defer":
        copy_to_latest(run_dir, output_root / "runs" / "latest")

    # Build stdout payload
    payload: dict = {
        "status": "ok",
        "slug": report.slug,
        "decision": report.decision,
        "pilar": report.pilar,
        "angulo": report.angulo,
        "framework": report.framework,
        "run_dir": str(run_dir),
        "briefing_used": report.briefing_used,
    }
    if report.decision == "defer":
        payload["defer_reason"] = report.defer_reason
        payload["next_ideal_date"] = report.next_ideal_date

    print_json(payload)
    log.info(
        "Strategy emitida: %s (decision=%s, pilar=%s)",
        run_dir,
        report.decision,
        report.pilar,
    )
    return _EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
