"""CLI thin wrapper sobre app.critic.critic.score_draft (CRIT-01..05).

Implements:
  - CRIT-01..05: score every v0N.md in run_dir/drafts/ -> run_dir/scores/v0N.json
  - D-2b-09: copy run dir to data/runs/latest/ after success
  - D-2b-10: defer guard — if run.json.status='deferred', exit 5
  - Atomic-per-draft: failure mid-loop preserves earlier score files
    (write_json_atomic per draft).

Uso:
    python -m app.critic
    python -m app.critic --run data/runs/<slug>

Exit codes (PATTERNS S3):
    0  sucesso
    1  falha LLM (connection, rate-limit, status error) — stage marcado failed
    2  argparse invalido (default)
    5  refused/skipped (strategist_deferred | run_dir_missing | no_drafts |
       situacao_missing)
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
from app.copywriter.generation import DraftReport
from app.critic.anti_patterns import load_anti_patterns
from app.critic.critic import score_draft, write_score
from app.runs.manifest import copy_to_latest, read_manifest, update_stage_status

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("critic")

TZ_BR = ZoneInfo("America/Sao_Paulo")

_EXIT_OK = 0
_EXIT_FAILED = 1
_EXIT_REFUSED = 5


def _validate_path_argument(p: Path) -> Path:
    """T-2b-04 mitigation: resolve + check workspace/home scope.

    Copy verbatim de strategist/copywriter (PATTERNS S4).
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


def _load_drafts_from_dir(drafts_dir: Path) -> list[DraftReport]:
    """Read all v*.md files from drafts_dir and parse as DraftReports.

    Sorted by draft_id for deterministic processing order.
    """
    drafts: list[DraftReport] = []
    for md_path in sorted(drafts_dir.glob("v*.md")):
        post = frontmatter.load(str(md_path))
        meta = dict(post.metadata)
        # Defensive casting (Pitfall 7-ish — frontmatter may emit non-strings)
        iteration_raw = meta.get("iteration", 0)
        try:
            iteration = int(iteration_raw) if iteration_raw is not None else 0
        except (TypeError, ValueError):
            iteration = 0
        parent_raw = meta.get("parent_draft", None)
        parent_draft = (
            str(parent_raw) if parent_raw not in (None, "null", "None", "") else None
        )
        try:
            predicted_score = float(meta.get("predicted_score", 0.0) or 0.0)
        except (TypeError, ValueError):
            predicted_score = 0.0

        drafts.append(
            DraftReport(
                draft_id=str(meta.get("draft_id", md_path.stem)),
                angle=str(meta.get("angle", "(sem angulo)")),
                framework=str(meta.get("framework", "BAB")),
                hook_type=str(meta.get("hook_type", "(n/a)")),
                predicted_score=predicted_score,
                created_at=str(meta.get("created_at", "")),
                iteration=iteration,
                parent_draft=parent_draft,
                body=post.content,
            )
        )
    return drafts


def _load_situacao(situacao_path: Path) -> dict | None:
    """Le situacao.json. Returns None se ausente."""
    if not situacao_path.exists():
        return None
    return json.loads(situacao_path.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    """Orquestra critic CLI: defer guard -> score all drafts -> manifest -> latest copy.

    Returns:
      0  sucesso
      1  LLM falhou (partial scores preserved)
      5  refused/skipped (deferred | no_drafts | run_dir_missing | situacao_missing)
      2  argparse (default)
    """
    parser = argparse.ArgumentParser(
        prog="python -m app.critic",
        description="Critic: pontua drafts em 5 dimensoes via regex + LLM (CRIT-01..05)",
    )
    parser.add_argument(
        "--run",
        type=Path,
        default=Path("data/runs/latest"),
        help="run dir com drafts/v*.md + run.json (default: data/runs/latest)",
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
        "--anti-patterns",
        type=Path,
        default=Path("templates/anti_patterns.md"),
        help="path do anti_patterns.md canonico (default: templates/anti_patterns.md)",
    )
    args = parser.parse_args(argv)

    # Validate paths (T-2b-04)
    run_dir = _validate_path_argument(args.run)
    situacao_path = _validate_path_argument(args.situacao)
    output_root = _validate_path_argument(args.output_root)
    ap_path = _validate_path_argument(args.anti_patterns)

    # Refusal check 1: run dir must exist
    if not run_dir.exists():
        print_json(
            {
                "status": "refused",
                "reason": "run_dir_missing",
                "path": str(run_dir),
                "suggestion": "rode `python -m app.strategist` + `python -m app.copywriter` primeiro",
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

    # Refusal check 3: drafts must exist
    drafts_dir = run_dir / "drafts"
    if not drafts_dir.exists():
        print_json(
            {
                "status": "refused",
                "reason": "no_drafts",
                "path": str(drafts_dir),
                "suggestion": "rode `python -m app.copywriter` para gerar drafts/v*.md",
            }
        )
        return _EXIT_REFUSED

    drafts = _load_drafts_from_dir(drafts_dir)
    if not drafts:
        print_json(
            {
                "status": "refused",
                "reason": "no_drafts",
                "path": str(drafts_dir),
                "suggestion": "drafts dir vazio — rode `python -m app.copywriter`",
            }
        )
        return _EXIT_REFUSED

    # Load AntiPatterns once (D-2b-06)
    anti_patterns = load_anti_patterns(ap_path)

    # Load situacao for top-K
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

    now = datetime.now(TZ_BR)
    scores_dir = run_dir / "scores"
    scored_count = 0

    # Per-draft: score + write atomically. SDK errors abort but preserve
    # partial progress (atomic-per-draft contract).
    for draft in drafts:
        try:
            score = score_draft(
                draft,
                situacao=situacao,
                anti_patterns=anti_patterns,
                now=now,
            )
            write_score(score, scores_dir / f"{draft.draft_id}.json")
            scored_count += 1
        except (
            anthropic.APIConnectionError,
            anthropic.RateLimitError,
            anthropic.APIStatusError,
        ) as e:
            log.error("anthropic falhou no draft %s: %s", draft.draft_id, e)
            if manifest_path.exists():
                update_stage_status(
                    run_dir,
                    "critic",
                    status="failed",
                    error=f"{type(e).__name__}: {e}",
                    scored_count=scored_count,
                    updated_at=now.isoformat(),
                )
            print_json(
                {
                    "status": "failed",
                    "reason": "llm_error",
                    "draft_id": draft.draft_id,
                    "scored_count": scored_count,
                    "message": str(e),
                }
            )
            return _EXIT_FAILED

    # Manifest update (CRIT-05 contract)
    if manifest_path.exists():
        update_stage_status(
            run_dir,
            "critic",
            status="ok",
            scored_count=scored_count,
            iterations_done=0,
            completed_at=now.isoformat(),
        )

        # D-2b-09 copy to latest
        latest_dir = output_root / "runs" / "latest"
        if run_dir.resolve() != latest_dir.resolve():
            copy_to_latest(run_dir, latest_dir)

    payload = {
        "status": "ok",
        "scored_count": scored_count,
        "run_dir": str(run_dir),
        "draft_ids": [d.draft_id for d in drafts],
    }
    print_json(payload)
    log.info("Critic pontuou %d drafts em %s", scored_count, scores_dir)
    return _EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
