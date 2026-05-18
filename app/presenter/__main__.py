"""CLI thin wrapper sobre app.presenter.ranking + app.presenter.render (PRES-01..02).

Implements:
  - PRES-01..02: read drafts + scores -> rank top-K (default 3) -> render PT-BR
    presented.md.
  - D-2b-09: copy run dir to data/runs/latest/ after success.
  - D-2b-10: defer guard — if run.json.status='deferred', exit 5.
  - CONTEXT.md fallback (lines 329-332): when 0 drafts passed
    anti_pattern_pass, render closest-3 with regenerate suggestion.
  - Global manifest status update: 'presented' (or 'presented_with_fallback')
    after success (terminal state per D-2b-08).

Uso:
    python -m app.presenter
    python -m app.presenter --run data/runs/<slug>
    python -m app.presenter --top-k 5

Exit codes (PATTERNS S3):
    0  sucesso (including fallback path — fallback is informative, not failure)
    1  reserved for future LLM-mediated rationale errors (v1: unused, presenter
       is pure-Python)
    2  argparse invalido (default)
    5  refused/skipped (strategist_deferred | run_dir_missing | no_scores |
       strategy_missing | scores_dir_empty)
"""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import frontmatter

from app._io import print_json
from app.presenter.ranking import fallback_closest_three, rank_drafts
from app.presenter.render import render_presented_md
from app.runs.manifest import copy_to_latest, read_manifest, update_stage_status
from app.scrapers.atomic import write_json_atomic, write_text_atomic

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("presenter")

TZ_BR = ZoneInfo("America/Sao_Paulo")

_EXIT_OK = 0
_EXIT_FAILED = 1
_EXIT_REFUSED = 5


def _validate_path_argument(p: Path) -> Path:
    """T-2b-04 mitigation: resolve + check workspace/home scope (PATTERNS S4)."""
    resolved = p.resolve()
    root = Path.cwd().resolve()
    home = Path.home().resolve()
    if not (
        str(resolved).startswith(str(root))
        or str(resolved).startswith(str(home))
    ):
        raise ValueError(f"path fora do workspace/home: {p}")
    return resolved


def _load_strategy_meta(run_dir: Path) -> dict | None:
    """Read strategy.md frontmatter; return None if missing."""
    strategy_path = run_dir / "strategy.md"
    if not strategy_path.exists():
        return None
    post = frontmatter.load(str(strategy_path))
    return dict(post.metadata)


def _global_status_for_outcome(presented_count: int, used_fallback: bool) -> str:
    """Decide top-level manifest.status after presenter success."""
    if used_fallback or presented_count == 0:
        return "presented_with_fallback"
    return "presented"


def _update_global_status(run_dir: Path, new_status: str) -> None:
    """Read-modify-write run.json with new top-level status (additive helper).

    update_stage_status is per-stage; this helper updates the top-level
    `status` field (terminal state per D-2b-08). Uses write_json_atomic for
    durability.
    """
    manifest = read_manifest(run_dir)
    manifest["status"] = new_status
    manifest["updated_at"] = datetime.now().isoformat(timespec="seconds")
    write_json_atomic(run_dir / "run.json", manifest)


def main(argv: list[str] | None = None) -> int:
    """Orquestra presenter CLI: defer guard -> rank/fallback -> render -> manifest.

    Returns:
      0  sucesso (incluindo fallback path)
      5  refused/skipped (deferred | run_dir_missing | no_scores | strategy_missing)
      2  argparse (default)
    """
    parser = argparse.ArgumentParser(
        prog="python -m app.presenter",
        description="Presenter: rank top-K drafts + render PT-BR presented.md (PRES-01..02)",
    )
    parser.add_argument(
        "--run",
        type=Path,
        default=Path("data/runs/latest"),
        help="run dir com drafts/v*.md + scores/v*.json + strategy.md (default: data/runs/latest)",
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path("data"),
        help="raiz pra data/runs/latest copy (default: data)",
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=3,
        help="max drafts a exibir no top (default: 3)",
    )
    args = parser.parse_args(argv)

    # Validate paths (T-2b-04)
    run_dir = _validate_path_argument(args.run)
    output_root = _validate_path_argument(args.output_root)

    # Refusal check 1: run dir must exist
    if not run_dir.exists():
        print_json(
            {
                "status": "refused",
                "reason": "run_dir_missing",
                "path": str(run_dir),
                "suggestion": "rode `python -m app.strategist` + `python -m app.copywriter` + `python -m app.critic` primeiro",
            }
        )
        return _EXIT_REFUSED

    # Refusal check 2: defer guard (D-2b-10)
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

    # Refusal check 3: strategy.md must exist (slug source + metadata for header)
    strategy_meta = _load_strategy_meta(run_dir)
    if strategy_meta is None:
        print_json(
            {
                "status": "refused",
                "reason": "strategy_missing",
                "path": str(run_dir / "strategy.md"),
                "suggestion": "rode `python -m app.strategist` pra gerar strategy.md",
            }
        )
        return _EXIT_REFUSED

    # Refusal check 4: scores dir must exist + have at least one .json
    scores_dir = run_dir / "scores"
    if not scores_dir.exists() or not any(scores_dir.glob("*.json")):
        print_json(
            {
                "status": "refused",
                "reason": "no_scores",
                "path": str(scores_dir),
                "suggestion": "rode `python -m app.critic` pra gerar scores/v*.json",
            }
        )
        return _EXIT_REFUSED

    drafts_dir = run_dir / "drafts"
    now = datetime.now(TZ_BR)

    # Rank with fallback (CONTEXT lines 329-332)
    ranked = rank_drafts(drafts_dir, scores_dir, top_k=args.top_k)
    used_fallback = False
    if not ranked:
        ranked = fallback_closest_three(drafts_dir, scores_dir)
        used_fallback = True

    slug = str(strategy_meta.get("slug", run_dir.name))
    md_text = render_presented_md(
        run_slug=slug,
        strategy_meta=strategy_meta,
        ranked=ranked,
        is_fallback=used_fallback,
    )

    presented_path = run_dir / "presented.md"
    write_text_atomic(presented_path, md_text)

    # Manifest contract (per-stage status + global status)
    if manifest_path.exists():
        update_stage_status(
            run_dir,
            "presenter",
            status="ok",
            presented_count=len(ranked),
            used_fallback=used_fallback,
            completed_at=now.isoformat(),
        )

        # Global status update (D-2b-08 terminal state)
        new_status = _global_status_for_outcome(len(ranked), used_fallback)
        _update_global_status(run_dir, new_status)

        # D-2b-09 copy to latest
        latest_dir = output_root / "runs" / "latest"
        if run_dir.resolve() != latest_dir.resolve():
            copy_to_latest(run_dir, latest_dir)

    payload = {
        "status": "ok",
        "slug": slug,
        "presented_count": len(ranked),
        "used_fallback": used_fallback,
        "run_dir": str(run_dir),
        "presented_path": str(presented_path),
    }
    print_json(payload)
    log.info(
        "Presenter rankeou %d drafts em %s (fallback=%s)",
        len(ranked),
        presented_path,
        used_fallback,
    )
    return _EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
