"""CLI thin wrapper sobre app.copywriter.generation.generate_drafts.

Implements:
  - DRAFT-01: copywriter reads strategy.md + situacao.json (top-K) + optional brief
  - DRAFT-02: top-K cached few-shot (via generate_drafts)
  - DRAFT-03: 5 LLM calls com angulos distintos (via generate_drafts)
  - DRAFT-04: drafts saved atomically to data/runs/<slug>/drafts/v0N.md
  - D-2b-09: copy run dir to data/runs/latest/ after success
  - D-2b-10: defer guard — if run.json.status='deferred', exit 5
  - Pitfall 4: latest race accepted in v1 (single-user CLI)

Uso:
    python -m app.copywriter
    python -m app.copywriter --run data/runs/<slug>
    python -m app.copywriter --situacao /path/to/situacao.json
    python -m app.copywriter --n 3  # gera 3 drafts em vez de 5

Exit codes (PATTERNS S3 + RESEARCH Pitfall 2):
    0  sucesso
    1  falha LLM (connection, rate-limit, status error) — stage marcado failed
    2  argparse invalido (default)
    5  refused/skipped (strategist_deferred | run_dir_missing | strategy_missing | situacao_missing)
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import anthropic
import frontmatter

from app._io import print_json
from app.copywriter.draft_writer import write_draft
from app.copywriter.generation import generate_drafts
from app.runs.manifest import copy_to_latest, read_manifest, update_stage_status

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("copywriter")

TZ_BR = ZoneInfo("America/Sao_Paulo")

_EXIT_OK = 0
_EXIT_FAILED = 1
_EXIT_REFUSED = 5


def _validate_path_argument(p: Path) -> Path:
    """T-2b-04 / T-2a-06 soft mitigation: resolve + check workspace/home scope.

    Copy verbatim de app/strategist/__main__.py (PATTERNS S4 — desacopla stages).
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


def _load_strategy(run_dir: Path) -> dict | None:
    """Le strategy.md do run_dir + extrai frontmatter como dict.

    Returns:
        dict com keys (pilar, angulo, framework, hook_type, formato, etc.) +
            'rationale_md' contendo o body do strategy.md.
        None se strategy.md ausente.
    """
    strategy_path = run_dir / "strategy.md"
    if not strategy_path.exists():
        return None

    post = frontmatter.load(str(strategy_path))
    result = dict(post.metadata)
    result["rationale_md"] = post.content
    return result


def _load_situacao(situacao_path: Path) -> dict | None:
    """Le situacao.json. Returns None se ausente."""
    if not situacao_path.exists():
        return None
    return json.loads(situacao_path.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    """Orquestra copywriter CLI: defer guard -> N drafts -> manifest -> latest copy.

    Returns:
      0  sucesso
      1  LLM falhou
      5  refused/skipped (deferred | missing artifacts)
      2  argparse (default)
    """
    parser = argparse.ArgumentParser(
        prog="python -m app.copywriter",
        description="Copywriter: gera N=5 drafts a partir de strategy.md + top-K (DRAFT-01..04)",
    )
    parser.add_argument(
        "--run",
        type=Path,
        default=Path("data/runs/latest"),
        help="run dir com strategy.md + run.json (default: data/runs/latest)",
    )
    parser.add_argument(
        "--situacao",
        type=Path,
        default=Path("data/situacao-latest.json"),
        help="caminho do situacao.json com top_k_posts (default: data/situacao-latest.json)",
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path("data"),
        help="raiz pra data/runs/latest copy (default: data)",
    )
    parser.add_argument(
        "--n",
        type=int,
        default=5,
        help="numero de drafts a gerar (default: 5)",
    )
    parser.add_argument(
        "--brief",
        type=Path,
        default=None,
        help="briefing opcional (DRAFT-01) — mesmo formato do strategist --brief",
    )
    args = parser.parse_args(argv)

    # Validate paths (T-2b-04)
    run_dir = _validate_path_argument(args.run)
    situacao_path = _validate_path_argument(args.situacao)
    output_root = _validate_path_argument(args.output_root)
    brief_path = _validate_path_argument(args.brief) if args.brief else None

    # Refusal check 1: run dir must exist
    if not run_dir.exists():
        print_json(
            {
                "status": "refused",
                "reason": "run_dir_missing",
                "path": str(run_dir),
                "suggestion": "rode `python -m app.strategist` primeiro pra criar run dir",
            }
        )
        return _EXIT_REFUSED

    # Refusal check 2: defer guard (D-2b-10) — read manifest if present
    manifest_path = run_dir / "run.json"
    if manifest_path.exists():
        manifest = read_manifest(run_dir)
        if manifest.get("status") == "deferred":
            defer_reason = manifest.get("defer_reason", "(no reason recorded)")
            next_date = manifest.get("next_ideal_date", "(no date suggested)")
            print_json(
                {
                    "status": "skipped",
                    "reason": "strategist_deferred",
                    "message": f"Strategist deferiu pra {next_date}: {defer_reason}",
                    "run_dir": str(run_dir),
                }
            )
            return _EXIT_REFUSED

    # Refusal check 3: strategy.md must exist
    strategy = _load_strategy(run_dir)
    if strategy is None:
        print_json(
            {
                "status": "refused",
                "reason": "strategy_missing",
                "path": str(run_dir / "strategy.md"),
                "suggestion": "rode `python -m app.strategist` pra gerar strategy.md",
            }
        )
        return _EXIT_REFUSED

    # Refusal check 4: situacao.json must exist (top-K source)
    situacao = _load_situacao(situacao_path)
    if situacao is None:
        print_json(
            {
                "status": "refused",
                "reason": "situacao_missing",
                "path": str(situacao_path),
                "suggestion": "rode `python -m app.analyst` pra gerar situacao.json",
            }
        )
        return _EXIT_REFUSED

    # Optional brief load
    brief_text: str | None = None
    if brief_path is not None:
        brief_text = brief_path.read_text(encoding="utf-8")

    now = datetime.now(TZ_BR)

    # Generate drafts — catch SDK errors (RESEARCH Pitfall 2)
    try:
        drafts = generate_drafts(
            strategy=strategy,
            situacao=situacao,
            brief_text=brief_text,
            n=args.n,
            now=now,
        )
    except anthropic.APIConnectionError as e:
        log.error("anthropic unreachable: %s", e.__cause__)
        if manifest_path.exists():
            update_stage_status(
                run_dir,
                "copywriter",
                status="failed",
                error=f"connection_error: {e}",
                updated_at=now.isoformat(),
            )
        print_json({"status": "failed", "reason": "llm_connection_error", "message": str(e)})
        return _EXIT_FAILED
    except anthropic.RateLimitError as e:
        log.error("anthropic rate-limited: %s", e)
        if manifest_path.exists():
            update_stage_status(
                run_dir,
                "copywriter",
                status="failed",
                error=f"rate_limit: {e}",
                updated_at=now.isoformat(),
            )
        print_json({"status": "failed", "reason": "llm_rate_limit", "message": str(e)})
        return _EXIT_FAILED
    except anthropic.APIStatusError as e:
        log.error("anthropic status %s: %s", e.status_code, e.response)
        if manifest_path.exists():
            update_stage_status(
                run_dir,
                "copywriter",
                status="failed",
                error=f"status_{e.status_code}: {e}",
                updated_at=now.isoformat(),
            )
        print_json(
            {
                "status": "failed",
                "reason": "llm_api_error",
                "status_code": e.status_code,
                "message": str(e),
            }
        )
        return _EXIT_FAILED

    # Write drafts atomically
    drafts_dir = run_dir / "drafts"
    for d in drafts:
        write_draft(d, drafts_dir / f"{d.draft_id}.md")

    # Update manifest if exists (defer guard test path may not have manifest)
    if manifest_path.exists():
        update_stage_status(
            run_dir,
            "copywriter",
            status="ok",
            drafts_count=len(drafts),
            completed_at=now.isoformat(),
        )

        # Copy run dir to latest (D-2b-09) — only if manifest indicates non-deferred
        latest_dir = output_root / "runs" / "latest"
        # Avoid self-copy when run_dir IS already latest
        if run_dir.resolve() != latest_dir.resolve():
            copy_to_latest(run_dir, latest_dir)

    slug = strategy.get("slug", run_dir.name)
    payload = {
        "status": "ok",
        "slug": slug,
        "drafts_count": len(drafts),
        "run_dir": str(run_dir),
        "draft_ids": [d.draft_id for d in drafts],
    }
    print_json(payload)
    log.info("Copywriter emitiu %d drafts em %s", len(drafts), drafts_dir)
    return _EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
