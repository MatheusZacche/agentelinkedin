"""Single-shot rewrite of a draft consuming critic edit_notes (REFI-01).

Defense-in-depth boundary check (REFI-02 / Pitfall 3): `rewrite_draft` raises
ValueError if called with an already-maxed draft (iteration >= 3). The loop
controller in `loop.py` is the primary guard; this is a belt-and-suspenders
check so we cannot accidentally emit `v01-r4.md` via direct calls.
"""
from __future__ import annotations

import functools
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import frontmatter

from app.copywriter.draft_writer import render_few_shot
from app.copywriter.generation import DraftReport
from app.critic.critic import ScoreReport
from app.llm.client import cached_message


_PROMPT_PATH = Path("prompts/rewriter.md")
_ANTI_PATTERNS_PATH = Path("templates/anti_patterns.md")

# Hard cap on rewrite iterations (REFI-02 + Pitfall 3 invariant). Defensive
# check inside rewrite_draft; primary loop guard is in `loop.py`.
_MAX_ITER_HARD_CAP = 3

_ID_RE = re.compile(r"^(v\d+)(?:-r(\d+))?$")


@functools.lru_cache(maxsize=1)
def _load_prompt() -> str:
    """Cache leitura do prompts/rewriter.md."""
    return _PROMPT_PATH.read_text(encoding="utf-8")


@functools.lru_cache(maxsize=1)
def _load_anti_patterns_md() -> str:
    """Cache leitura do templates/anti_patterns.md."""
    return _ANTI_PATTERNS_PATH.read_text(encoding="utf-8")


def _compute_next_id(parent_id: str) -> str:
    """v01 -> v01-r1; v01-r1 -> v01-r2; v01-rN -> v01-r(N+1).

    Raises ValueError for malformed IDs.
    """
    m = _ID_RE.match(parent_id)
    if not m:
        raise ValueError(f"draft_id malformado: {parent_id!r}")
    base = m.group(1)
    iter_str = m.group(2)
    next_iter = (int(iter_str) if iter_str else 0) + 1
    return f"{base}-r{next_iter}"


def _format_dim(name: str, score_dict: dict[str, Any]) -> str:
    """Format a single dimension as a one-line bullet for the user prompt."""
    return (
        f"- {name}: {score_dict.get('score', 0.0):.2f}"
        f" ({score_dict.get('rationale', '(sem rationale)')})"
    )


def _build_user_prompt(draft: DraftReport, score: ScoreReport) -> str:
    """Compose the rewriter user message (REFI-01: includes edit_notes verbatim)."""
    edit_notes_block = "\n".join(f"- {n}" for n in score.edit_notes) or "(empty)"

    info = score.scores_informativos
    scores_block = "\n".join(
        [
            _format_dim("voice_match", info.get("voice_match", {})),
            _format_dim("hook_strength", info.get("hook_strength", {})),
            _format_dim("specificity", info.get("specificity", {})),
            f"- anti_pattern_breakdown.llm_struct: {score.anti_pattern_breakdown.get('llm_struct_pass', False)}"
            f" ({score.anti_pattern_breakdown.get('llm_struct_rationale', '(sem rationale)')})",
        ]
    )

    parts = [
        f"DRAFT {draft.draft_id} (iteration {draft.iteration}) para reescrever:",
        "",
        "EDIT NOTES (executar cada uma):",
        edit_notes_block,
        "",
        "SCORES (informativo — voce nao precisa pontuar; o critic refara isso):",
        scores_block,
        "",
        "DRAFT ORIGINAL (preserve angulo + framework; mude apenas o que edit_notes pediu):",
        "",
        draft.body,
        "",
        "Gere o draft revisado agora.",
    ]
    return "\n".join(parts)


def rewrite_draft(
    draft: DraftReport,
    score: ScoreReport,
    *,
    strategy: dict[str, Any],
    situacao: dict[str, Any],
    now: datetime,
    llm_client: Any | None = None,
) -> DraftReport:
    """Single LLM call: rewrite `draft` honoring `score.edit_notes` (REFI-01).

    Raises:
        ValueError: if draft.iteration >= 3 (REFI-02 defensive boundary).

    Returns:
        New DraftReport with iteration=draft.iteration+1, parent_draft=draft.draft_id,
        draft_id=_compute_next_id(draft.draft_id).
    """
    if draft.iteration >= _MAX_ITER_HARD_CAP:
        raise ValueError(
            f"iteration limit reached: cannot rewrite past iter {_MAX_ITER_HARD_CAP} (REFI-02)"
        )

    top_k = situacao.get("top_k_posts", []) or []
    few_shot = render_few_shot(top_k)
    few_shot_md = few_shot if few_shot else None

    text, _usage = cached_message(
        stage="rewriter",
        system_md=_load_prompt(),
        few_shot_md=few_shot_md,
        anti_patterns_md=_load_anti_patterns_md(),
        user_prompt=_build_user_prompt(draft, score),
        client=llm_client,
    )

    post = frontmatter.loads(text)
    meta = dict(post.metadata)

    new_id = _compute_next_id(draft.draft_id)
    next_iter = draft.iteration + 1

    # Preserve angle/framework unless the rewriter explicitly changed them
    # (which is the spirit of REFI-01: rewriter executes edit_notes, doesn't
    # reinvent the post).
    angle = str(meta.get("angle", draft.angle))
    framework = str(meta.get("framework", draft.framework))
    hook_type = str(meta.get("hook_type", draft.hook_type))

    try:
        predicted_score = float(meta.get("predicted_score", draft.predicted_score) or 0.0)
    except (TypeError, ValueError):
        predicted_score = draft.predicted_score

    return DraftReport(
        draft_id=new_id,
        angle=angle,
        framework=framework,
        hook_type=hook_type,
        predicted_score=predicted_score,
        created_at=now.isoformat(),
        iteration=next_iter,
        parent_draft=draft.draft_id,
        body=post.content,
    )
