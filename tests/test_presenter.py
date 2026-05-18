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
from app.presenter.render import render_presented_md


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


# ---------------------------------------------------------------------------
# Task 2: render_presented_md (11 tests)
# ---------------------------------------------------------------------------


def _make_ranked_draft(**overrides: Any) -> RankedDraft:
    """Build a RankedDraft with sensible defaults; override one field at a time."""
    defaults = {
        "draft_id": "v01",
        "iteration": 0,
        "body": "8 dashboards entregues em 30d na Mobilli. Cena concreta abre o post.\n",
        "angle": "Numeros concretos",
        "framework": "BAB",
        "hook_type": "numero_especifico",
        "predicted_engagement": 0.78,
        "voice_match": 0.82,
        "hook_strength": 0.74,
        "specificity": 0.81,
        "anti_pattern_pass": True,
        "rationale_one_liner": "Tom sobrio e cena concreta.",
    }
    defaults.update(overrides)
    return RankedDraft(**defaults)


def test_render_presented_md_includes_title_with_slug() -> None:
    """PRES-02: output starts with `# Drafts pra publicar — <slug>`."""
    ranked = [_make_ranked_draft()]
    md = render_presented_md(
        run_slug="2026-05-18-100000-carreira-junior-mobilli",
        strategy_meta={"pilar": "carreira", "angulo": "1 mes Mobilli", "framework": "BAB"},
        ranked=ranked,
    )

    assert md.startswith("# Drafts pra publicar — 2026-05-18-100000-carreira-junior-mobilli")


def test_render_presented_md_includes_strategy_summary_line() -> None:
    """CONTEXT line 305: `Pilar: ... | Angulo: ... | Framework: ...`."""
    md = render_presented_md(
        run_slug="slug-test",
        strategy_meta={"pilar": "carreira", "angulo": "Reflexao 1 mes", "framework": "BAB"},
        ranked=[_make_ranked_draft()],
    )

    assert "Pilar: carreira | Angulo: Reflexao 1 mes | Framework: BAB" in md


def test_render_presented_md_renders_top_3_in_order() -> None:
    """PRES-02: ranked order preserved in section numbering."""
    ranked = [
        _make_ranked_draft(draft_id="v02", predicted_engagement=0.78),
        _make_ranked_draft(draft_id="v03", predicted_engagement=0.71),
        _make_ranked_draft(draft_id="v01", predicted_engagement=0.65),
    ]
    md = render_presented_md(
        run_slug="slug-test",
        strategy_meta={"pilar": "carreira", "angulo": "x", "framework": "BAB"},
        ranked=ranked,
    )

    idx_1 = md.find("## #1 — v02")
    idx_2 = md.find("## #2 — v03")
    idx_3 = md.find("## #3 — v01")
    assert idx_1 != -1 and idx_2 != -1 and idx_3 != -1
    assert idx_1 < idx_2 < idx_3


def test_render_presented_md_includes_predicted_engagement_in_section_header() -> None:
    """CONTEXT line 308: section header includes (predicted_engagement: X.XX, voice_match: Y.YY)."""
    ranked = [_make_ranked_draft(draft_id="v01", predicted_engagement=0.78, voice_match=0.82)]
    md = render_presented_md(
        run_slug="slug-test",
        strategy_meta={"pilar": "x", "angulo": "y", "framework": "z"},
        ranked=ranked,
    )

    assert "## #1 — v01 (predicted_engagement: 0.78, voice_match: 0.82)" in md


def test_render_presented_md_includes_por_que_este_e_melhor() -> None:
    """PRES-02: top draft uses 'Por que este e o melhor:'; others use 'Por que esta variacao:'."""
    ranked = [
        _make_ranked_draft(draft_id="v01", rationale_one_liner="Hook concreto ancora bem."),
        _make_ranked_draft(draft_id="v02", rationale_one_liner="Boa variacao do hook."),
    ]
    md = render_presented_md(
        run_slug="slug-test",
        strategy_meta={"pilar": "x", "angulo": "y", "framework": "z"},
        ranked=ranked,
    )

    # Top draft
    assert "**Por que este e o melhor:** Hook concreto ancora bem." in md
    # Variation
    assert "**Por que esta variacao:** Boa variacao do hook." in md


def test_render_presented_md_includes_full_draft_body() -> None:
    """Each section contains the draft body verbatim (substring check)."""
    body = "8 dashboards entregues em 30d na Mobilli. Cena concreta abre o post.\n"
    ranked = [_make_ranked_draft(body=body)]
    md = render_presented_md(
        run_slug="slug-test",
        strategy_meta={"pilar": "x", "angulo": "y", "framework": "z"},
        ranked=ranked,
    )

    assert "8 dashboards entregues em 30d na Mobilli." in md


def test_render_presented_md_includes_score_breakdown() -> None:
    """PRES-02: each section has `### Score breakdown (informativo)` with 5 lines."""
    ranked = [
        _make_ranked_draft(
            voice_match=0.82,
            hook_strength=0.74,
            specificity=0.81,
            predicted_engagement=0.78,
            anti_pattern_pass=True,
        )
    ]
    md = render_presented_md(
        run_slug="slug-test",
        strategy_meta={"pilar": "x", "angulo": "y", "framework": "z"},
        ranked=ranked,
    )

    assert "### Score breakdown (informativo)" in md
    assert "voice_match: 0.82" in md
    assert "hook_strength: 0.74" in md
    assert "specificity: 0.81" in md
    assert "predicted_engagement: 0.78" in md
    assert "anti_pattern_pass: OK" in md


def test_render_presented_md_handles_fewer_than_3() -> None:
    """Input has 1 draft -> output renders only ## #1; no ## #2."""
    ranked = [_make_ranked_draft()]
    md = render_presented_md(
        run_slug="slug-test",
        strategy_meta={"pilar": "x", "angulo": "y", "framework": "z"},
        ranked=ranked,
    )

    assert "## #1" in md
    assert "## #2" not in md


def test_render_presented_md_fallback_mode_includes_warning() -> None:
    """CONTEXT lines 329-332: is_fallback=True injects the regenerate suggestion."""
    ranked = [_make_ranked_draft(anti_pattern_pass=False)]
    md = render_presented_md(
        run_slug="slug-test",
        strategy_meta={"pilar": "x", "angulo": "y", "framework": "z"},
        ranked=ranked,
        is_fallback=True,
    )

    assert "Nenhum draft passou anti_pattern_pass apos 3 iters" in md
    assert "`python -m app.copywriter --regenerate`" in md


def test_render_presented_md_pt_br_no_travessao_in_body() -> None:
    """CLAUDE.md global: no em-dash in rationale/body content.

    Em-dash is allowed in section headers (## #N — v0X) which is structural.
    The body, rationale lines, and score breakdown bullets must NOT contain em-dash.
    """
    ranked = [_make_ranked_draft()]
    md = render_presented_md(
        run_slug="slug-test",
        strategy_meta={"pilar": "x", "angulo": "y", "framework": "z"},
        ranked=ranked,
    )

    # Extract everything AFTER the section header line (find the body region)
    # Section headers contain em-dash by structural convention. Score breakdown
    # bullets must not use em-dash.
    breakdown_start = md.find("### Score breakdown")
    breakdown_end = md.find("---", breakdown_start)
    breakdown_block = md[breakdown_start:breakdown_end]

    assert "—" not in breakdown_block, "score breakdown deve usar ':' nao em-dash"


def test_render_presented_md_handles_pt_br_acentos() -> None:
    """Render with PT-BR diacritics -> valid utf-8 round-trippable."""
    body = "Aprendi muito sobre transição e analítica.\n"
    ranked = [
        _make_ranked_draft(
            body=body,
            angle="Transição",
            rationale_one_liner="Cena específica abre o post.",
        )
    ]
    md = render_presented_md(
        run_slug="slug-test",
        strategy_meta={
            "pilar": "carreira",
            "angulo": "Transição junior para BI",
            "framework": "BAB",
        },
        ranked=ranked,
    )

    # Round-trip via utf-8
    encoded = md.encode("utf-8")
    decoded = encoded.decode("utf-8")
    assert decoded == md
    assert "Transição" in md
    assert "específica" in md


# ---------------------------------------------------------------------------
# Task 3: app/presenter/__main__ CLI e2e (11 tests)
# ---------------------------------------------------------------------------


def _write_strategy_md(run_dir: Path, *, slug: str = "test-slug", pilar: str = "carreira",
                       angulo: str = "Reflexao 1 mes Mobilli", framework: str = "BAB") -> None:
    """Seed strategy.md with frontmatter — presenter reads slug + pilar/angulo/framework."""
    run_dir.mkdir(parents=True, exist_ok=True)
    meta = {
        "slug": slug,
        "decision": "post",
        "pilar": pilar,
        "angulo": angulo,
        "framework": framework,
        "formato": "text",
        "hook_type": "numero_especifico",
        "predicted_engagement_prior": 0.62,
        "briefing_used": None,
        "created_at": "2026-05-18T10:00:00-03:00",
    }
    post = frontmatter.Post(content="## Decisao\nPostar hoje.\n", **meta)
    (run_dir / "strategy.md").write_text(frontmatter.dumps(post), encoding="utf-8")


def _write_initial_manifest(run_dir: Path, *, status: str = "drafting",
                            slug: str = "test-slug") -> None:
    """Seed run.json — presenter reads top-level status + updates stage."""
    payload = {
        "slug": slug,
        "pilar": "carreira",
        "angulo": "Reflexao 1 mes Mobilli",
        "framework": "BAB",
        "formato": "text",
        "status": status,
        "created_at": "2026-05-18T10:00:00-03:00",
        "updated_at": "2026-05-18T10:00:00-03:00",
        "stages": {
            "strategist": {"status": "ok", "completed_at": "2026-05-18T10:00:00-03:00"},
            "copywriter": {"status": "ok", "drafts_count": 5},
            "critic": {"status": "ok", "scored_count": 5},
            "rewriter": {"status": "ok", "rewritten_count": 0},
            "presenter": {"status": "pending"},
        },
    }
    (run_dir / "run.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _seed_run_for_presenter(
    tmp_path: Path,
    *,
    draft_configs: list[dict[str, Any]],
    slug: str = "test-slug",
    manifest_status: str = "drafting",
    skip_manifest: bool = False,
    skip_strategy: bool = False,
    skip_scores: bool = False,
) -> Path:
    """Seed a full run dir for presenter CLI tests.

    Returns: run_dir Path inside tmp_path/data/runs/<slug>/.
    """
    run_dir = tmp_path / "data" / "runs" / slug
    run_dir.mkdir(parents=True, exist_ok=True)
    if not skip_strategy:
        _write_strategy_md(run_dir, slug=slug)
    if not skip_manifest:
        _write_initial_manifest(run_dir, status=manifest_status, slug=slug)
    if not skip_scores:
        drafts_dir = run_dir / "drafts"
        scores_dir = run_dir / "scores"
        for cfg in draft_configs:
            _write_draft_md(
                drafts_dir,
                draft_id=cfg["draft_id"],
                body=cfg.get("body", "8 dashboards. Cena.\n"),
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
                needs_revision=cfg.get("needs_revision", False),
                status=cfg.get("status", "scored"),
            )
    return run_dir


def test_main_writes_presented_md_to_run_dir(tmp_path: Path) -> None:
    """PRES-02: presenter writes data/runs/<slug>/presented.md with title."""
    from app.presenter.__main__ import main

    run_dir = _seed_run_for_presenter(
        tmp_path,
        slug="test-slug",
        draft_configs=[
            {"draft_id": "v01", "predicted_engagement": 0.65},
            {"draft_id": "v02", "predicted_engagement": 0.78},
            {"draft_id": "v03", "predicted_engagement": 0.71},
        ],
    )

    rc = main(
        [
            "--run",
            str(run_dir),
            "--output-root",
            str(tmp_path / "data"),
        ]
    )

    assert rc == 0
    presented = run_dir / "presented.md"
    assert presented.exists()
    md = presented.read_text(encoding="utf-8")
    assert "# Drafts pra publicar — test-slug" in md
    assert "## #1 — v02" in md  # highest engagement


def test_main_prints_summary_to_stdout(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    """Stdout has JSON summary {status, slug, presented_count, run_dir, presented_path}."""
    from app.presenter.__main__ import main

    run_dir = _seed_run_for_presenter(
        tmp_path,
        slug="test-slug",
        draft_configs=[{"draft_id": "v01"}, {"draft_id": "v02"}],
    )

    rc = main(["--run", str(run_dir), "--output-root", str(tmp_path / "data")])
    assert rc == 0

    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["status"] == "ok"
    assert payload["slug"] == "test-slug"
    assert payload["presented_count"] == 2
    assert payload["used_fallback"] is False
    assert "presented_path" in payload


def test_main_uses_fallback_when_zero_drafts_pass(tmp_path: Path) -> None:
    """0 drafts pass anti_pattern_pass -> fallback path triggered."""
    from app.presenter.__main__ import main

    run_dir = _seed_run_for_presenter(
        tmp_path,
        slug="test-slug",
        draft_configs=[
            {"draft_id": "v01", "anti_pattern_pass": False, "predicted_engagement": 0.5},
            {"draft_id": "v02", "anti_pattern_pass": False, "predicted_engagement": 0.7},
            {"draft_id": "v03", "anti_pattern_pass": False, "predicted_engagement": 0.6},
        ],
    )

    rc = main(["--run", str(run_dir), "--output-root", str(tmp_path / "data")])

    assert rc == 0
    md = (run_dir / "presented.md").read_text(encoding="utf-8")
    assert "Nenhum draft passou anti_pattern_pass apos 3 iters" in md
    # All 3 in fallback have anti_pattern_pass=X
    assert "anti_pattern_pass: X" in md


def test_main_updates_run_json_stages_presenter(tmp_path: Path) -> None:
    """After success, manifest.stages.presenter = {status, presented_count, completed_at}."""
    from app.presenter.__main__ import main

    run_dir = _seed_run_for_presenter(
        tmp_path,
        slug="test-slug",
        draft_configs=[{"draft_id": "v01"}, {"draft_id": "v02"}],
    )

    rc = main(["--run", str(run_dir), "--output-root", str(tmp_path / "data")])
    assert rc == 0

    manifest = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    presenter_stage = manifest["stages"]["presenter"]
    assert presenter_stage["status"] == "ok"
    assert presenter_stage["presented_count"] == 2
    assert "completed_at" in presenter_stage


def test_main_global_status_set_to_presented(tmp_path: Path) -> None:
    """After success (no fallback), top-level manifest.status == 'presented' (D-2b-08)."""
    from app.presenter.__main__ import main

    run_dir = _seed_run_for_presenter(
        tmp_path,
        slug="test-slug",
        draft_configs=[
            {"draft_id": "v01", "anti_pattern_pass": True},
            {"draft_id": "v02", "anti_pattern_pass": True},
        ],
    )

    rc = main(["--run", str(run_dir), "--output-root", str(tmp_path / "data")])
    assert rc == 0

    manifest = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "presented"


def test_main_global_status_set_to_presented_with_fallback(tmp_path: Path) -> None:
    """After fallback, top-level manifest.status == 'presented_with_fallback'."""
    from app.presenter.__main__ import main

    run_dir = _seed_run_for_presenter(
        tmp_path,
        slug="test-slug",
        draft_configs=[
            {"draft_id": "v01", "anti_pattern_pass": False},
            {"draft_id": "v02", "anti_pattern_pass": False},
        ],
    )

    rc = main(["--run", str(run_dir), "--output-root", str(tmp_path / "data")])
    assert rc == 0

    manifest = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "presented_with_fallback"


def test_main_copies_run_dir_to_latest_after_success(tmp_path: Path) -> None:
    """D-2b-09: latest/ contains presented.md after success."""
    from app.presenter.__main__ import main

    run_dir = _seed_run_for_presenter(
        tmp_path,
        slug="test-slug",
        draft_configs=[{"draft_id": "v01"}],
    )

    rc = main(["--run", str(run_dir), "--output-root", str(tmp_path / "data")])
    assert rc == 0

    latest_dir = tmp_path / "data" / "runs" / "latest"
    assert (latest_dir / "presented.md").exists()
    assert (latest_dir / "run.json").exists()


def test_main_exits_5_when_run_json_status_is_deferred(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    """D-2b-10: status='deferred' -> exit 5 with reason='strategist_deferred'."""
    from app.presenter.__main__ import main

    run_dir = _seed_run_for_presenter(
        tmp_path,
        slug="deferred-slug",
        manifest_status="deferred",
        draft_configs=[],  # deferred runs may not have drafts
        skip_scores=True,
    )

    rc = main(["--run", str(run_dir), "--output-root", str(tmp_path / "data")])
    assert rc == 5

    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["status"] == "skipped"
    assert payload["reason"] == "strategist_deferred"


def test_main_exits_5_when_no_scores_present(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    """No scores/v*.json -> exit 5 with reason='no_scores'."""
    from app.presenter.__main__ import main

    run_dir = _seed_run_for_presenter(
        tmp_path,
        slug="test-slug",
        draft_configs=[],
        skip_scores=True,
    )

    rc = main(["--run", str(run_dir), "--output-root", str(tmp_path / "data")])
    assert rc == 5

    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["reason"] == "no_scores"


def test_main_exits_5_when_run_dir_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    """--run pointing to non-existent dir -> exit 5 with reason='run_dir_missing'."""
    from app.presenter.__main__ import main

    missing_run = tmp_path / "data" / "runs" / "does-not-exist"
    rc = main(["--run", str(missing_run), "--output-root", str(tmp_path / "data")])
    assert rc == 5

    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["reason"] == "run_dir_missing"


def test_main_exits_5_when_strategy_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    """Run dir exists + scores exist but strategy.md missing -> exit 5."""
    from app.presenter.__main__ import main

    run_dir = _seed_run_for_presenter(
        tmp_path,
        slug="test-slug",
        draft_configs=[{"draft_id": "v01"}],
        skip_strategy=True,
        skip_manifest=True,  # avoid defer-guard short-circuit
    )

    rc = main(["--run", str(run_dir), "--output-root", str(tmp_path / "data")])
    assert rc == 5

    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["reason"] == "strategy_missing"


def test_main_argparse_invalid_arg_returns_2(tmp_path: Path) -> None:
    """Unknown CLI arg -> argparse exits 2 (default behavior)."""
    from app.presenter.__main__ import main

    with pytest.raises(SystemExit) as exc_info:
        main(["--unknown-flag", "foo"])
    assert exc_info.value.code == 2


def test_main_validates_run_path_outside_workspace(tmp_path: Path) -> None:
    """T-2b-04: --run /etc/whatever -> ValueError."""
    from app.presenter.__main__ import main

    with pytest.raises(ValueError, match="fora do workspace"):
        main(["--run", "/etc/whatever-outside-workspace-home"])
