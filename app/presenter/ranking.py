"""Pure-Python ranking + fallback for top-3 drafts (PRES-01).

Implements:
  - PRES-01: rank drafts that passed `anti_pattern_pass`, sort by
    `predicted_engagement` DESC, tiebreak by `voice_match` DESC.
  - CONTEXT.md schema (lines 329-332): `fallback_closest_three` returns the
    3 closest REJECTED drafts when 0 passed anti_pattern_pass after 3 iters.
  - Latest-iteration-per-family resolution: rewriter chains (v01 -> v01-r1
    -> v01-r2) collapse to the latest iteration that has a score; rank uses
    that one only (does NOT double-count earlier iterations).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import frontmatter


_DRAFT_ID_RE = re.compile(r"^(v\d+)(?:-r(\d+))?$")


@dataclass(frozen=True)
class RankedDraft:
    """Immutable ranked-draft DTO consumed by the renderer.

    Mirrors the union of frontmatter (draft .md) and scores (.json) fields the
    renderer needs to emit a section in presented.md (CONTEXT.md schema lines
    297-327).
    """

    draft_id: str
    iteration: int
    body: str
    angle: str
    framework: str
    hook_type: str
    predicted_engagement: float
    voice_match: float
    hook_strength: float
    specificity: float
    anti_pattern_pass: bool
    rationale_one_liner: str


def _family_id(draft_id: str) -> str:
    """Return the 'v0N' base of a draft id (e.g., 'v01-r2' -> 'v01').

    Drafts without -rN suffix return themselves unchanged.
    """
    m = _DRAFT_ID_RE.match(draft_id)
    if not m:
        return draft_id
    return m.group(1)


def _iteration_from_id(draft_id: str) -> int:
    """0 for 'v01'; N for 'v01-rN'."""
    m = _DRAFT_ID_RE.match(draft_id)
    if not m:
        return 0
    rev = m.group(2)
    return int(rev) if rev is not None else 0


def _load_score(scores_dir: Path, draft_id: str) -> dict | None:
    """Read scores/{draft_id}.json if present; None otherwise."""
    p = scores_dir / f"{draft_id}.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def _load_draft(drafts_dir: Path, draft_id: str) -> tuple[dict, str] | None:
    """Read drafts/{draft_id}.md via frontmatter; (metadata, body) or None."""
    p = drafts_dir / f"{draft_id}.md"
    if not p.exists():
        return None
    post = frontmatter.load(str(p))
    return dict(post.metadata), post.content


def _extract_rationale_one_liner(score: dict) -> str:
    """Extract a 1-sentence rationale from the critic's scores_informativos.

    Prefer voice_match.rationale; fallback to hook_strength.rationale. Truncate
    to the first sentence (split on '. ') or 200 chars.
    """
    informativos = score.get("scores_informativos", {})
    candidates = (
        informativos.get("voice_match", {}).get("rationale", ""),
        informativos.get("hook_strength", {}).get("rationale", ""),
    )
    raw = ""
    for candidate in candidates:
        if candidate and str(candidate).strip():
            raw = str(candidate).strip()
            break
    if not raw:
        return ""
    # First sentence (split on '. ' once)
    if ". " in raw:
        raw = raw.split(". ", 1)[0].rstrip(".") + "."
    if len(raw) > 200:
        raw = raw[:197].rstrip() + "..."
    return raw


def _collect_all_drafts(
    drafts_dir: Path, scores_dir: Path
) -> list[tuple[str, dict, dict, str]]:
    """Glob v*.md from drafts_dir; load metadata, score, body for each.

    Skips drafts without a corresponding score file (pre-critic state).

    Returns:
        List of (draft_id, draft_metadata, score_dict, body). One entry per
        .md file present (NOT yet collapsed by family).
    """
    if not drafts_dir.exists() or not scores_dir.exists():
        return []
    items: list[tuple[str, dict, dict, str]] = []
    for md_path in sorted(drafts_dir.glob("v*.md")):
        draft_id = md_path.stem
        score = _load_score(scores_dir, draft_id)
        if score is None:
            continue
        loaded = _load_draft(drafts_dir, draft_id)
        if loaded is None:
            continue
        meta, body = loaded
        items.append((draft_id, meta, score, body))
    return items


def _select_latest_passing_per_family(
    items: list[tuple[str, dict, dict, str]]
) -> list[tuple[str, dict, dict, str]]:
    """Group by family; keep only entries that passed anti_pattern_pass.

    Within each family, pick the entry with the HIGHEST iteration among those
    that passed. If no entry in the family passed, drop the family entirely.
    """
    by_family: dict[str, list[tuple[str, dict, dict, str]]] = {}
    for draft_id, meta, score, body in items:
        if not score.get("anti_pattern_pass"):
            continue
        fam = _family_id(draft_id)
        by_family.setdefault(fam, []).append((draft_id, meta, score, body))

    selected: list[tuple[str, dict, dict, str]] = []
    for fam, entries in by_family.items():
        entries.sort(key=lambda t: _iteration_from_id(t[0]), reverse=True)
        selected.append(entries[0])
    return selected


def _select_latest_per_family(
    items: list[tuple[str, dict, dict, str]]
) -> list[tuple[str, dict, dict, str]]:
    """Group by family; pick the entry with HIGHEST iteration (any pass status).

    Used by fallback_closest_three when no draft passed — we want the latest
    attempt per family (rejected_final represents the family's best try).
    """
    by_family: dict[str, list[tuple[str, dict, dict, str]]] = {}
    for entry in items:
        fam = _family_id(entry[0])
        by_family.setdefault(fam, []).append(entry)

    selected: list[tuple[str, dict, dict, str]] = []
    for fam, entries in by_family.items():
        entries.sort(key=lambda t: _iteration_from_id(t[0]), reverse=True)
        selected.append(entries[0])
    return selected


def _build_ranked_draft(
    draft_id: str, meta: dict, score: dict, body: str
) -> RankedDraft:
    """Materialize a RankedDraft from raw inputs."""
    informativos = score.get("scores_informativos", {})

    def _score_of(dim: str) -> float:
        val = informativos.get(dim, {}).get("score", 0.0)
        try:
            return float(val)
        except (TypeError, ValueError):
            return 0.0

    return RankedDraft(
        draft_id=draft_id,
        iteration=_iteration_from_id(draft_id),
        body=body,
        angle=str(meta.get("angle", "(sem angulo)")),
        framework=str(meta.get("framework", "BAB")),
        hook_type=str(meta.get("hook_type", "(n/a)")),
        predicted_engagement=_score_of("predicted_engagement"),
        voice_match=_score_of("voice_match"),
        hook_strength=_score_of("hook_strength"),
        specificity=_score_of("specificity"),
        anti_pattern_pass=bool(score.get("anti_pattern_pass", False)),
        rationale_one_liner=_extract_rationale_one_liner(score),
    )


def rank_drafts(
    drafts_dir: Path, scores_dir: Path, *, top_k: int = 3
) -> list[RankedDraft]:
    """Rank drafts that passed `anti_pattern_pass` for presentation (PRES-01).

    Steps:
      1. Collect all (draft, score) pairs with a score file present.
      2. Filter to families where the latest iteration passed anti_pattern_pass.
      3. Sort by (predicted_engagement DESC, voice_match DESC).
      4. Return the first `top_k`.

    Args:
        drafts_dir: directory with v*.md (and v*-rN.md rewrites).
        scores_dir: directory with v*.json (and v*-rN.json rewrites).
        top_k: max number of results to return (default 3).

    Returns:
        List of `RankedDraft` (may be empty). Caller falls back to
        `fallback_closest_three` if empty.
    """
    items = _collect_all_drafts(drafts_dir, scores_dir)
    passing = _select_latest_passing_per_family(items)

    ranked = [_build_ranked_draft(d_id, meta, score, body) for d_id, meta, score, body in passing]
    ranked.sort(key=lambda r: (-r.predicted_engagement, -r.voice_match))
    return ranked[:top_k]


def fallback_closest_three(
    drafts_dir: Path, scores_dir: Path
) -> list[RankedDraft]:
    """Return the 3 closest drafts when 0 passed anti_pattern_pass.

    CONTEXT.md schema lines 329-332: presenter shows the 3 highest-scoring
    REJECTED drafts (by predicted_engagement DESC) + suggestion to regenerate.

    Args:
        drafts_dir: directory with v*.md (and v*-rN.md rewrites).
        scores_dir: directory with v*.json (and v*-rN.json rewrites).

    Returns:
        Up to 3 `RankedDraft` instances; each may have anti_pattern_pass=False.
        Empty list if no drafts in run at all.
    """
    items = _collect_all_drafts(drafts_dir, scores_dir)
    latest = _select_latest_per_family(items)

    ranked = [_build_ranked_draft(d_id, meta, score, body) for d_id, meta, score, body in latest]
    ranked.sort(key=lambda r: -r.predicted_engagement)
    return ranked[:3]
