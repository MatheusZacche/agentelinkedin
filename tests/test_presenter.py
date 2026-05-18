"""Tests for app/presenter/ (PRES-01..02): ranking + render + CLI e2e.

Covers:
  - rank_drafts: filter anti_pattern_pass, sort desc, top_k, tiebreak (PRES-01).
  - fallback_closest_three: 3 closest when 0 passed (CONTEXT lines 329-332).
  - render_presented_md: PT-BR markdown schema (PRES-02 + CONTEXT lines 297-327).
  - main CLI: defer guard, fallback path, manifest contract, latest copy.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import frontmatter
import pytest

from app.presenter.ranking import (
    RankedDraft,
    fallback_closest_three,
    rank_drafts,
)


TZ_BR = ZoneInfo("America/Sao_Paulo")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _write_draft_md(
    drafts_dir: Path,
    *,
    draft_id: str,
    body: str = "Corpo do draft em PT-BR com numero 8 e cena especifica.\n",
    angle: str = "Numeros concretos do primeiro mes",
    framework: str = "BAB",
    hook_type: str = "numero_especifico",
    iteration: int = 0,
    parent_draft: str | None = None,
) -> None:
    drafts_dir.mkdir(parents=True, exist_ok=True)
    meta = {
        "draft_id": draft_id,
        "angle": angle,
        "framework": framework,
        "hook_type": hook_type,
        "predicted_score": 0.65,
        "created_at": "2026-05-18T10:00:00-03:00",
        "iteration": iteration,
        "parent_draft": parent_draft,
    }
    post = frontmatter.Post(content=body, **meta)
    (drafts_dir / f"{draft_id}.md").write_text(frontmatter.dumps(post), encoding="utf-8")


def _write_score_json(
    scores_dir: Path,
    *,
    draft_id: str,
    iteration: int = 0,
    anti_pattern_pass: bool = True,
    predicted_engagement: float = 0.65,
    voice_match: float = 0.78,
    hook_strength: float = 0.71,
    specificity: float = 0.82,
    voice_match_rationale: str = "Tom sobrio, primeira pessoa, especifico.",
    hook_strength_rationale: str = "Cena temporal concreta + numero ancora bem.",
    needs_revision: bool = False,
    status: str = "scored",
) -> None:
    scores_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "draft_id": draft_id,
        "iteration": iteration,
        "scored_at": "2026-05-18T10:02:00-03:00",
        "anti_pattern_pass": anti_pattern_pass,
        "anti_pattern_breakdown": {
            "regex_hooks_pass": True,
            "regex_vocab_pass": True,
            "llm_struct_pass": anti_pattern_pass,
            "llm_struct_rationale": "ok",
        },
        "scores_informativos": {
            "voice_match": {"score": voice_match, "rationale": voice_match_rationale},
            "hook_strength": {"score": hook_strength, "rationale": hook_strength_rationale},
            "specificity": {"score": specificity, "rationale": "rationale specificity"},
            "predicted_engagement": {"score": predicted_engagement, "rationale": "rationale engagement"},
        },
        "needs_revision": needs_revision,
        "edit_notes": [],
        "status": status,
    }
    (scores_dir / f"{draft_id}.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _seed_run_with_drafts_and_scores(
    tmp_path: Path, configurations: list[dict[str, Any]]
) -> tuple[Path, Path]:
    """Seed a run dir with drafts/ and scores/ from configuration dicts.

    Each config dict supports keys: draft_id, iteration (default 0),
    predicted_engagement, voice_match, hook_strength, specificity,
    anti_pattern_pass, body, voice_match_rationale, hook_strength_rationale,
    needs_revision, status, parent_draft.

    Returns:
        (drafts_dir, scores_dir) — both inside tmp_path/run.
    """
    run = tmp_path / "run"
    drafts_dir = run / "drafts"
    scores_dir = run / "scores"
    for cfg in configurations:
        _write_draft_md(
            drafts_dir,
            draft_id=cfg["draft_id"],
            body=cfg.get("body", "8 dashboards entregues em 30d. Numero concreto.\n"),
            iteration=cfg.get("iteration", 0),
            parent_draft=cfg.get("parent_draft"),
        )
        _write_score_json(
            scores_dir,
            draft_id=cfg["draft_id"],
            iteration=cfg.get("iteration", 0),
            anti_pattern_pass=cfg.get("anti_pattern_pass", True),
            predicted_engagement=cfg.get("predicted_engagement", 0.65),
            voice_match=cfg.get("voice_match", 0.78),
            hook_strength=cfg.get("hook_strength", 0.71),
            specificity=cfg.get("specificity", 0.82),
            voice_match_rationale=cfg.get(
                "voice_match_rationale", "Tom sobrio, primeira pessoa, especifico."
            ),
            hook_strength_rationale=cfg.get(
                "hook_strength_rationale", "Cena temporal concreta + numero ancora bem."
            ),
            needs_revision=cfg.get("needs_revision", False),
            status=cfg.get("status", "scored"),
        )
    return drafts_dir, scores_dir


# ---------------------------------------------------------------------------
# Task 1: rank_drafts + fallback_closest_three (12 tests)
# ---------------------------------------------------------------------------


def test_rank_drafts_filters_anti_pattern_fail(tmp_path: Path) -> None:
    """5 drafts, 2 fail anti_pattern_pass -> returned list has 3."""
    drafts_dir, scores_dir = _seed_run_with_drafts_and_scores(
        tmp_path,
        [
            {"draft_id": "v01", "anti_pattern_pass": True, "predicted_engagement": 0.7},
            {"draft_id": "v02", "anti_pattern_pass": False, "predicted_engagement": 0.9},
            {"draft_id": "v03", "anti_pattern_pass": True, "predicted_engagement": 0.8},
            {"draft_id": "v04", "anti_pattern_pass": False, "predicted_engagement": 0.5},
            {"draft_id": "v05", "anti_pattern_pass": True, "predicted_engagement": 0.6},
        ],
    )

    ranked = rank_drafts(drafts_dir, scores_dir, top_k=10)

    assert len(ranked) == 3
    assert all(r.anti_pattern_pass for r in ranked)
    assert {r.draft_id for r in ranked} == {"v01", "v03", "v05"}


def test_rank_drafts_sorts_by_predicted_engagement_desc(tmp_path: Path) -> None:
    """PRES-01 primary sort: predicted_engagement DESC."""
    drafts_dir, scores_dir = _seed_run_with_drafts_and_scores(
        tmp_path,
        [
            {"draft_id": "v01", "predicted_engagement": 0.65},
            {"draft_id": "v02", "predicted_engagement": 0.78},
            {"draft_id": "v03", "predicted_engagement": 0.71},
        ],
    )

    ranked = rank_drafts(drafts_dir, scores_dir, top_k=3)

    assert [r.draft_id for r in ranked] == ["v02", "v03", "v01"]
    assert [r.predicted_engagement for r in ranked] == [0.78, 0.71, 0.65]


def test_rank_drafts_tiebreaks_by_voice_match_desc(tmp_path: Path) -> None:
    """PRES-01 tiebreak: same predicted_engagement -> voice_match DESC wins."""
    drafts_dir, scores_dir = _seed_run_with_drafts_and_scores(
        tmp_path,
        [
            {"draft_id": "v01", "predicted_engagement": 0.70, "voice_match": 0.65},
            {"draft_id": "v02", "predicted_engagement": 0.70, "voice_match": 0.82},
        ],
    )

    ranked = rank_drafts(drafts_dir, scores_dir, top_k=2)

    assert [r.draft_id for r in ranked] == ["v02", "v01"]
    assert [r.voice_match for r in ranked] == [0.82, 0.65]


def test_rank_drafts_returns_top_k_only(tmp_path: Path) -> None:
    """top_k=3 with 5 passing drafts -> len(result)==3."""
    drafts_dir, scores_dir = _seed_run_with_drafts_and_scores(
        tmp_path,
        [{"draft_id": f"v0{i}", "predicted_engagement": 0.5 + i * 0.05} for i in range(1, 6)],
    )

    ranked = rank_drafts(drafts_dir, scores_dir, top_k=3)

    assert len(ranked) == 3


def test_rank_drafts_handles_fewer_than_k_passing(tmp_path: Path) -> None:
    """Only 1 draft passes -> returns list of length 1 (no padding)."""
    drafts_dir, scores_dir = _seed_run_with_drafts_and_scores(
        tmp_path,
        [
            {"draft_id": "v01", "anti_pattern_pass": True, "predicted_engagement": 0.7},
            {"draft_id": "v02", "anti_pattern_pass": False, "predicted_engagement": 0.9},
            {"draft_id": "v03", "anti_pattern_pass": False, "predicted_engagement": 0.8},
        ],
    )

    ranked = rank_drafts(drafts_dir, scores_dir, top_k=3)

    assert len(ranked) == 1
    assert ranked[0].draft_id == "v01"


def test_rank_drafts_handles_zero_passing(tmp_path: Path) -> None:
    """0 drafts pass -> returns empty list (caller falls back)."""
    drafts_dir, scores_dir = _seed_run_with_drafts_and_scores(
        tmp_path,
        [
            {"draft_id": "v01", "anti_pattern_pass": False, "predicted_engagement": 0.7},
            {"draft_id": "v02", "anti_pattern_pass": False, "predicted_engagement": 0.9},
        ],
    )

    ranked = rank_drafts(drafts_dir, scores_dir, top_k=3)

    assert ranked == []


def test_rank_drafts_uses_latest_iteration_per_draft_family(tmp_path: Path) -> None:
    """Family with v01, v01-r1, v01-r2 — keeps only the latest passing entry."""
    drafts_dir, scores_dir = _seed_run_with_drafts_and_scores(
        tmp_path,
        [
            {"draft_id": "v01", "anti_pattern_pass": False, "predicted_engagement": 0.5},
            {
                "draft_id": "v01-r1",
                "iteration": 1,
                "parent_draft": "v01",
                "anti_pattern_pass": False,
                "predicted_engagement": 0.6,
            },
            {
                "draft_id": "v01-r2",
                "iteration": 2,
                "parent_draft": "v01-r1",
                "anti_pattern_pass": True,
                "predicted_engagement": 0.7,
            },
        ],
    )

    ranked = rank_drafts(drafts_dir, scores_dir, top_k=5)

    assert len(ranked) == 1
    assert ranked[0].draft_id == "v01-r2"
    assert ranked[0].iteration == 2


def test_rank_drafts_extracts_rationale_one_liner(tmp_path: Path) -> None:
    """rationale_one_liner comes from voice_match.rationale (first sentence)."""
    drafts_dir, scores_dir = _seed_run_with_drafts_and_scores(
        tmp_path,
        [
            {
                "draft_id": "v01",
                "voice_match_rationale": "Tom sobrio e especifico. Numeros concretos ancoram o post.",
            }
        ],
    )

    ranked = rank_drafts(drafts_dir, scores_dir, top_k=1)

    assert len(ranked) == 1
    # First sentence with closing dot
    assert ranked[0].rationale_one_liner == "Tom sobrio e especifico."


def test_rank_drafts_rationale_falls_back_to_hook_strength(tmp_path: Path) -> None:
    """If voice_match.rationale empty, falls back to hook_strength.rationale."""
    drafts_dir, scores_dir = _seed_run_with_drafts_and_scores(
        tmp_path,
        [
            {
                "draft_id": "v01",
                "voice_match_rationale": "",
                "hook_strength_rationale": "Cena temporal forte abre o post.",
            }
        ],
    )

    ranked = rank_drafts(drafts_dir, scores_dir, top_k=1)

    assert ranked[0].rationale_one_liner == "Cena temporal forte abre o post."


def test_rank_drafts_loads_body_from_md_file(tmp_path: Path) -> None:
    """RankedDraft.body equals the markdown file content (without frontmatter)."""
    custom_body = "8 dashboards entregues em 30d na Mobilli.\n\nAprendi muito.\n"
    drafts_dir, scores_dir = _seed_run_with_drafts_and_scores(
        tmp_path,
        [{"draft_id": "v01", "body": custom_body}],
    )

    ranked = rank_drafts(drafts_dir, scores_dir, top_k=1)

    assert "8 dashboards entregues em 30d na Mobilli." in ranked[0].body
    assert "Aprendi muito." in ranked[0].body
    assert "draft_id" not in ranked[0].body  # frontmatter stripped


def test_fallback_closest_three_returns_top_3_rejected(tmp_path: Path) -> None:
    """All 5 drafts fail anti_pattern_pass — fallback returns top 3 by predicted_engagement DESC."""
    drafts_dir, scores_dir = _seed_run_with_drafts_and_scores(
        tmp_path,
        [
            {"draft_id": "v01", "anti_pattern_pass": False, "predicted_engagement": 0.5},
            {"draft_id": "v02", "anti_pattern_pass": False, "predicted_engagement": 0.9},
            {"draft_id": "v03", "anti_pattern_pass": False, "predicted_engagement": 0.7},
            {"draft_id": "v04", "anti_pattern_pass": False, "predicted_engagement": 0.3},
            {"draft_id": "v05", "anti_pattern_pass": False, "predicted_engagement": 0.8},
        ],
    )

    fallback = fallback_closest_three(drafts_dir, scores_dir)

    assert len(fallback) == 3
    assert [r.draft_id for r in fallback] == ["v02", "v05", "v03"]
    assert all(not r.anti_pattern_pass for r in fallback)


def test_fallback_closest_three_handles_fewer_than_3(tmp_path: Path) -> None:
    """Only 2 drafts in run -> returns list of length 2."""
    drafts_dir, scores_dir = _seed_run_with_drafts_and_scores(
        tmp_path,
        [
            {"draft_id": "v01", "anti_pattern_pass": False, "predicted_engagement": 0.5},
            {"draft_id": "v02", "anti_pattern_pass": False, "predicted_engagement": 0.9},
        ],
    )

    fallback = fallback_closest_three(drafts_dir, scores_dir)

    assert len(fallback) == 2
    assert [r.draft_id for r in fallback] == ["v02", "v01"]


def test_fallback_closest_three_uses_latest_iteration_per_family(tmp_path: Path) -> None:
    """v01 + v01-r3 (rejected_final) -> fallback chooses v01-r3 (latest iteration)."""
    drafts_dir, scores_dir = _seed_run_with_drafts_and_scores(
        tmp_path,
        [
            {"draft_id": "v01", "anti_pattern_pass": False, "predicted_engagement": 0.5},
            {
                "draft_id": "v01-r3",
                "iteration": 3,
                "parent_draft": "v01-r2",
                "anti_pattern_pass": False,
                "predicted_engagement": 0.65,
                "status": "rejected_final",
            },
        ],
    )

    fallback = fallback_closest_three(drafts_dir, scores_dir)

    assert len(fallback) == 1
    assert fallback[0].draft_id == "v01-r3"
    assert fallback[0].iteration == 3
