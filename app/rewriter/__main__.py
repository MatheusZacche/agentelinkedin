"""CLI thin wrapper sobre app.rewriter.loop.rewrite_until_pass (REFI-01..03).

Implements:
  - REFI-01..03: for each (draft, score) pair, run rewrite_until_pass to
    convergence (anti_pattern_pass AND not needs_revision) OR exhaustion
    (3 iters -> status='rejected_final').
  - D-2b-09: copy run dir to data/runs/latest/ after success.
  - D-2b-10: defer guard — if run.json.status='deferred', exit 5.

Uso:
    python -m app.rewriter
    python -m app.rewriter --run data/runs/<slug>

Exit codes (PATTERNS S3):
    0  sucesso
    1  falha LLM (connection, rate-limit, status error) — stage marcado failed
    2  argparse invalido (default)
    5  refused/skipped (strategist_deferred | run_dir_missing | no_scores |
       situacao_missing)
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import anthropic
import frontmatter

from app._io import print_json
from app.copywriter.generation import DraftReport
from app.critic.anti_patterns import load_anti_patterns
from app.critic.critic import ScoreReport
from app.rewriter.loop import MAX_ITERATIONS, rewrite_until_pass
from app.runs.manifest import copy_to_latest, read_manifest, update_stage_status

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("rewriter")

TZ_BR = ZoneInfo("America/Sao_Paulo")

_EXIT_OK = 0
_EXIT_FAILED = 1
_EXIT_REFUSED = 5

# Match ORIGINAL drafts only (v01..v09); ignore -rN rewrites already on disk.
_ORIGINAL_DRAFT_RE = re.compile(r"^v\d+\.md$")
_ORIGINAL_SCORE_RE = re.compile(r"^v\d+\.json$")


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


def _load_draft_and_score(
    draft_path: Path, score_path: Path
) -> tuple[DraftReport, ScoreReport]:
    """Parse draft .md + score .json into dataclass instances."""
    post = frontmatter.load(str(draft_path))
    meta = dict(post.metadata)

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

    draft = DraftReport(
        draft_id=str(meta.get("draft_id", draft_path.stem)),
        angle=str(meta.get("angle", "(sem angulo)")),
        framework=str(meta.get("framework", "BAB")),
        hook_type=str(meta.get("hook_type", "(n/a)")),
        predicted_score=predicted_score,
        created_at=str(meta.get("created_at", "")),
        iteration=iteration,
        parent_draft=parent_draft,
        body=post.content,
    )

    score_payload = json.loads(score_path.read_text(encoding="utf-8"))
    score = ScoreReport(
        draft_id=score_payload["draft_id"],
        iteration=int(score_payload.get("iteration", 0)),
        scored_at=score_payload["scored_at"],
        anti_pattern_pass=bool(score_payload["anti_pattern_pass"]),
        anti_pattern_breakdown=dict(score_payload["anti_pattern_breakdown"]),
        scores_informativos=dict(score_payload["scores_informativos"]),
        needs_revision=bool(score_payload["needs_revision"]),
        edit_notes=tuple(score_payload.get("edit_notes", [])),
        status=str(score_payload.get("status", "scored")),
    )
    return draft, score


def _load_pairs(run_dir: Path) -> list[tuple[DraftReport, ScoreReport]]:
    """Load (draft, score) pairs for ORIGINAL drafts only (not -rN rewrites).

    Sorted by draft_id for deterministic processing.
    """
    drafts_dir = run_dir / "drafts"
    scores_dir = run_dir / "scores"
    if not drafts_dir.exists() or not scores_dir.exists():
        return []

    pairs: list[tuple[DraftReport, ScoreReport]] = []
    for draft_path in sorted(drafts_dir.iterdir()):
        if not _ORIGINAL_DRAFT_RE.match(draft_path.name):
            continue
        score_path = scores_dir / f"{draft_path.stem}.json"
        if not score_path.exists():
            continue
        pairs.append(_load_draft_and_score(draft_path, score_path))
    return pairs


def _load_situacao(situacao_path: Path) -> dict | None:
    if not situacao_path.exists():
        return None
    return json.loads(situacao_path.read_text(encoding="utf-8"))


def _load_strategy(run_dir: Path) -> dict:
    """Load strategy.md if present; returns empty dict otherwise."""
    strategy_path = run_dir / "strategy.md"
    if not strategy_path.exists():
        return {}
    post = frontmatter.load(str(strategy_path))
    result = dict(post.metadata)
    result["rationale_md"] = post.content
    return result


def main(argv: list[str] | None = None) -> int:
    """Orquestra rewriter CLI: defer guard -> loop per draft -> manifest -> latest copy.

    Returns:
      0  sucesso
      1  LLM falhou (partial rewrites preserved)
      5  refused/skipped (deferred | no_scores | run_dir_missing | situacao_missing)
      2  argparse (default)
    """
    parser = argparse.ArgumentParser(
        prog="python -m app.rewriter",
        description="Rewriter: itera ate 3x por draft executando edit_notes (REFI-01..03)",
    )
    parser.add_argument(
        "--run",
        type=Path,
        default=Path("data/runs/latest"),
        help="run dir com drafts/v*.md + scores/v*.json (default: data/runs/latest)",
    )
    parser.add_argument(
        "--situacao",
        type=Path,
        default=Path("data/situacao-latest.json"),
        help="caminho do situacao.json (default: data/situacao-latest.json)",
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
                "suggestion": "rode `python -m app.critic` primeiro pra gerar scores/",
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

    # Refusal check 3: pairs must exist
    pairs = _load_pairs(run_dir)
    if not pairs:
        print_json(
            {
                "status": "refused",
                "reason": "no_scores",
                "path": str(run_dir / "scores"),
                "suggestion": "rode `python -m app.critic` para gerar scores/v*.json",
            }
        )
        return _EXIT_REFUSED

    # Load AntiPatterns + situacao + strategy
    anti_patterns = load_anti_patterns(ap_path)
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

    strategy = _load_strategy(run_dir)
    now = datetime.now(TZ_BR)

    rewritten_count = 0
    rejected_final_count = 0
    total_iterations = 0

    for draft, score in pairs:
        try:
            final_draft, final_score = rewrite_until_pass(
                draft,
                score,
                run_dir=run_dir,
                strategy=strategy,
                situacao=situacao,
                anti_patterns=anti_patterns,
                now=now,
                llm_client=None,
            )
        except (
            anthropic.APIConnectionError,
            anthropic.RateLimitError,
            anthropic.APIStatusError,
        ) as e:
            log.error("anthropic falhou no draft %s: %s", draft.draft_id, e)
            if manifest_path.exists():
                update_stage_status(
                    run_dir,
                    "rewriter",
                    status="failed",
                    error=f"{type(e).__name__}: {e}",
                    rewritten_count=rewritten_count,
                    updated_at=now.isoformat(),
                )
            print_json(
                {
                    "status": "failed",
                    "reason": "llm_error",
                    "draft_id": draft.draft_id,
                    "rewritten_count": rewritten_count,
                    "message": str(e),
                }
            )
            return _EXIT_FAILED

        # Count: rewritten if final.iteration > original.iteration
        if final_draft.iteration > draft.iteration:
            rewritten_count += 1
            total_iterations += final_draft.iteration - draft.iteration
        if final_score.status == "rejected_final":
            rejected_final_count += 1

    # Manifest update
    if manifest_path.exists():
        update_stage_status(
            run_dir,
            "rewriter",
            status="ok",
            rewritten_count=rewritten_count,
            rejected_final_count=rejected_final_count,
            iterations_done=total_iterations,
            completed_at=now.isoformat(),
        )

        latest_dir = output_root / "runs" / "latest"
        if run_dir.resolve() != latest_dir.resolve():
            copy_to_latest(run_dir, latest_dir)

    payload = {
        "status": "ok",
        "rewritten_count": rewritten_count,
        "rejected_final_count": rejected_final_count,
        "total_iterations": total_iterations,
        "max_iterations_per_draft": MAX_ITERATIONS,
        "run_dir": str(run_dir),
    }
    print_json(payload)
    log.info(
        "Rewriter: %d drafts revisados, %d rejeitados, %d iteracoes totais",
        rewritten_count,
        rejected_final_count,
        total_iterations,
    )
    return _EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
