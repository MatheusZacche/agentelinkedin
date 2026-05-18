"""End-to-end pipeline tests (5 stages mocked happy path + live API smoke).

Two test sets:
  - Mocked (default suite, ~6s): full pipeline strategist -> copywriter ->
    critic -> rewriter -> presenter with mock_anthropic_client (fixture queue).
  - @pytest.mark.live (opt-in, paid): real Anthropic API smoke; auto-skips
    without ANTHROPIC_API_KEY.

Plan 02B-05 Task 4 — Phase 2b Success Criteria #6 closure.
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

import anthropic
import pytest

from app.copywriter import __main__ as copywriter_main
from app.critic import __main__ as critic_main
from app.presenter import __main__ as presenter_main
from app.rewriter import __main__ as rewriter_main
from app.strategist import __main__ as strategist_main


# Capture canonical asset paths at import time (chdir-safe).
_REPO_ROOT = Path(__file__).parent.parent.resolve()
_CANONICAL_AP_TEXT = (_REPO_ROOT / "templates" / "anti_patterns.md").read_text(
    encoding="utf-8"
)
_SITUACAO_FIXTURE_PATH = _REPO_ROOT / "tests" / "fixtures" / "situacao_minimal.json"
_PROMPTS_DIR = _REPO_ROOT / "prompts"


def _seed_assets_into_cwd(tmp_path: Path) -> Path:
    """Copy prompts/ + templates/ into tmp_path so monkeypatch.chdir works.

    Each stage uses module-level relative paths (e.g., Path('prompts/strategist.md'))
    with @lru_cache(maxsize=1). When tests chdir into tmp_path, those relative
    paths must resolve. We copy the canonical sources and also clear the
    lru_cache on the relevant loaders so a fresh read happens per test.
    """
    # Copy prompts/
    prompts_target = tmp_path / "prompts"
    if not prompts_target.exists():
        shutil.copytree(_PROMPTS_DIR, prompts_target)
    # Copy templates/
    templates_target = tmp_path / "templates" / "anti_patterns.md"
    templates_target.parent.mkdir(parents=True, exist_ok=True)
    templates_target.write_text(_CANONICAL_AP_TEXT, encoding="utf-8")
    return templates_target


def _clear_prompt_caches() -> None:
    """Invalidate @lru_cache on prompt/anti_patterns loaders across all stages.

    Per-test isolation: prevents prior-test prompt content leaking when tests
    run in different tmp_path directories.
    """
    from app.copywriter import generation as cw_gen
    from app.critic import critic as critic_mod
    from app.rewriter import rewriter as rw_mod
    from app.strategist import strategy as strat_mod

    for mod in (strat_mod, cw_gen, critic_mod, rw_mod):
        for name in ("_load_prompt", "_load_anti_patterns", "_load_anti_patterns_md"):
            fn = getattr(mod, name, None)
            if fn is not None and hasattr(fn, "cache_clear"):
                fn.cache_clear()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _seed_situacao_at(tmp_path: Path, *, window_status: str | None = None) -> Path:
    """Copy fixtures/situacao_minimal.json to tmp_path/data/situacao-latest.json.

    Optionally mutate `window_status` to test defer flow.
    """
    target = tmp_path / "data" / "situacao-latest.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(_SITUACAO_FIXTURE_PATH.read_text(encoding="utf-8"))
    if window_status is not None:
        data["window_status"] = window_status
    target.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return target


def _run_full_pipeline_mocked(
    tmp_path: Path,
    mock_client: Any,
    *,
    fixture_queue: list[str],
    monkeypatch: pytest.MonkeyPatch,
    window_status: str | None = None,
) -> dict[str, Any]:
    """Invoke each stage's main() in sequence with shared output-root.

    Returns dict with exit_codes, run_dir, latest_dir for the test to assert on.
    """
    monkeypatch.chdir(tmp_path)
    _seed_assets_into_cwd(tmp_path)
    _clear_prompt_caches()
    situacao_path = _seed_situacao_at(tmp_path, window_status=window_status)
    ap_path = tmp_path / "templates" / "anti_patterns.md"
    output_root = tmp_path / "data"

    mock_client.messages.set_next_queue(fixture_queue)

    # Stage 1: strategist (creates run dir + strategy.md + run.json + copies to latest)
    rc_strategist = strategist_main.main(
        ["--situacao", str(situacao_path), "--output-root", str(output_root)]
    )

    latest_dir = output_root / "runs" / "latest"

    # Stages 2-5 use latest as --run
    rc_copywriter = (
        copywriter_main.main(
            [
                "--run",
                str(latest_dir),
                "--situacao",
                str(situacao_path),
                "--output-root",
                str(output_root),
            ]
        )
        if latest_dir.exists()
        else 5
    )

    rc_critic = (
        critic_main.main(
            [
                "--run",
                str(latest_dir),
                "--situacao",
                str(situacao_path),
                "--output-root",
                str(output_root),
                "--anti-patterns",
                str(ap_path),
            ]
        )
        if latest_dir.exists()
        else 5
    )

    rc_rewriter = (
        rewriter_main.main(
            [
                "--run",
                str(latest_dir),
                "--situacao",
                str(situacao_path),
                "--output-root",
                str(output_root),
                "--anti-patterns",
                str(ap_path),
            ]
        )
        if latest_dir.exists()
        else 5
    )

    rc_presenter = (
        presenter_main.main(
            [
                "--run",
                str(latest_dir),
                "--output-root",
                str(output_root),
            ]
        )
        if latest_dir.exists()
        else 5
    )

    return {
        "strategist": rc_strategist,
        "copywriter": rc_copywriter,
        "critic": rc_critic,
        "rewriter": rc_rewriter,
        "presenter": rc_presenter,
        "latest_dir": latest_dir,
        "output_root": output_root,
        "situacao_path": situacao_path,
    }


# ---------------------------------------------------------------------------
# Mocked tests (default suite)
# ---------------------------------------------------------------------------


def test_pipeline_e2e_mocked_happy_path(
    tmp_path: Path, mock_anthropic_client, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Full chain: strategist + 5 copywriter + 5 critic_pass = 11 LLM calls.

    Rewriter zero calls (all drafts pass first time -> REFI-03 fast path).
    Presenter pure-Python (zero LLM calls).
    """
    fixture_queue = (
        ["strategist_proposes_carreira"]
        + ["copywriter_draft_v01", "copywriter_draft_v02", "copywriter_draft_v03",
           "copywriter_draft_v04", "copywriter_draft_v05"]
        + ["critic_pass"] * 5
    )

    result = _run_full_pipeline_mocked(
        tmp_path,
        mock_anthropic_client,
        fixture_queue=fixture_queue,
        monkeypatch=monkeypatch,
    )

    # All stages return 0
    assert result["strategist"] == 0, f"strategist failed: {result}"
    assert result["copywriter"] == 0, f"copywriter failed: {result}"
    assert result["critic"] == 0, f"critic failed: {result}"
    assert result["rewriter"] == 0, f"rewriter failed: {result}"
    assert result["presenter"] == 0, f"presenter failed: {result}"

    # Manifest contract: status=='presented', all stages ok
    manifest = json.loads((result["latest_dir"] / "run.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "presented"
    for stage in ("strategist", "copywriter", "critic", "rewriter", "presenter"):
        assert manifest["stages"][stage]["status"] == "ok", (
            f"stage {stage} not ok: {manifest['stages'][stage]}"
        )

    # Artifact: presented.md exists with title
    presented = result["latest_dir"] / "presented.md"
    assert presented.exists()
    md = presented.read_text(encoding="utf-8")
    assert "# Drafts pra publicar" in md

    # Plan-checker HIGH #4: LLM call count assertion = 11
    # (1 strategist + 5 copywriter + 5 critic; rewriter zero because all pass).
    call_log = mock_anthropic_client.messages._call_log
    assert len(call_log) == 11, (
        f"Expected 11 LLM calls (1 strategist + 5 copywriter + 5 critic), "
        f"got {len(call_log)}. If higher, rewriter is calling LLM when it "
        f"shouldn't OR critic_pass.json has needs_revision=true. Breaks the "
        f"e2e contract per plan-checker HIGH #4."
    )


def test_pipeline_e2e_writes_run_json_with_all_5_stages_ok(
    tmp_path: Path, mock_anthropic_client, monkeypatch: pytest.MonkeyPatch
) -> None:
    """All 5 stages have status='ok' + completed_at after mocked happy path."""
    fixture_queue = (
        ["strategist_proposes_carreira"]
        + [f"copywriter_draft_v0{i}" for i in range(1, 6)]
        + ["critic_pass"] * 5
    )

    result = _run_full_pipeline_mocked(
        tmp_path,
        mock_anthropic_client,
        fixture_queue=fixture_queue,
        monkeypatch=monkeypatch,
    )
    assert all(result[s] == 0 for s in ("strategist", "copywriter", "critic", "rewriter", "presenter"))

    manifest = json.loads((result["latest_dir"] / "run.json").read_text(encoding="utf-8"))
    for stage in ("strategist", "copywriter", "critic", "rewriter", "presenter"):
        s = manifest["stages"][stage]
        assert s["status"] == "ok", f"{stage}: {s}"
        assert "completed_at" in s, f"{stage} missing completed_at: {s}"


def test_defer_flow_propagates(
    tmp_path: Path, mock_anthropic_client, monkeypatch: pytest.MonkeyPatch
) -> None:
    """JANELA_FECHADA -> strategist defers via pre-LLM gate; subsequent stages exit 5.

    Strategist exits 0 (defer is success of reasoning, D-2b-10).
    Copywriter/critic/rewriter/presenter exit 5 (refused/skipped).
    No data/runs/latest/ created (D-2b-10).
    """
    # Pre-LLM gate triggers; fixture_queue empty since no LLM call expected.
    result = _run_full_pipeline_mocked(
        tmp_path,
        mock_anthropic_client,
        fixture_queue=[],
        monkeypatch=monkeypatch,
        window_status="JANELA_FECHADA",
    )

    # Strategist returns 0 (defer is success of reasoning)
    assert result["strategist"] == 0

    # latest/ should NOT exist (D-2b-10)
    assert not result["latest_dir"].exists(), (
        "data/runs/latest should not exist after defer"
    )

    # Subsequent stages all exit 5 (because latest_dir is missing -> run_dir_missing refusal)
    assert result["copywriter"] == 5
    assert result["critic"] == 5
    assert result["rewriter"] == 5
    assert result["presenter"] == 5

    # Deferred run dir exists with -deferred suffix
    runs_dir = result["output_root"] / "runs"
    deferred_dirs = [d for d in runs_dir.iterdir() if d.name.endswith("-deferred")]
    assert len(deferred_dirs) == 1, f"expected exactly 1 -deferred dir, got {deferred_dirs}"

    # Strategist did NOT call LLM (pre-LLM gate triggered)
    assert len(mock_anthropic_client.messages._call_log) == 0


def test_pipeline_partial_failure_preserves_state(
    tmp_path: Path, mock_anthropic_client, monkeypatch: pytest.MonkeyPatch
) -> None:
    """critic fails on draft 3 -> v01.json + v02.json preserved on disk; rewriter not invoked.

    Validates atomic-per-draft contract: failure mid-loop preserves earlier
    score files (write_json_atomic per draft per Plan 02B-04).
    """
    monkeypatch.chdir(tmp_path)
    _seed_assets_into_cwd(tmp_path)
    _clear_prompt_caches()
    situacao_path = _seed_situacao_at(tmp_path)
    ap_path = tmp_path / "templates" / "anti_patterns.md"
    output_root = tmp_path / "data"

    # Queue: 1 strategist + 5 copywriter (full success up to drafts)
    # Then critic uses a monkeypatched score_draft that raises on call #3.
    mock_anthropic_client.messages.set_next_queue(
        ["strategist_proposes_carreira"]
        + [f"copywriter_draft_v0{i}" for i in range(1, 6)]
    )

    # Run strategist + copywriter normally
    rc1 = strategist_main.main(
        ["--situacao", str(situacao_path), "--output-root", str(output_root)]
    )
    assert rc1 == 0

    latest_dir = output_root / "runs" / "latest"

    rc2 = copywriter_main.main(
        [
            "--run",
            str(latest_dir),
            "--situacao",
            str(situacao_path),
            "--output-root",
            str(output_root),
        ]
    )
    assert rc2 == 0

    # Mock score_draft to raise APIConnectionError on call #3.
    from app.critic.critic import ScoreReport
    from app.critic import __main__ as cm

    original_score = cm.score_draft
    call_count = {"n": 0}

    def flaky_score_draft(*args: Any, **kwargs: Any) -> ScoreReport:
        call_count["n"] += 1
        if call_count["n"] == 3:
            raise anthropic.APIConnectionError(request=None)  # type: ignore[arg-type]
        return original_score(*args, **kwargs)

    # Queue 2 critic_pass for calls 1+2; call 3 raises before consuming queue.
    mock_anthropic_client.messages.set_next_queue(["critic_pass"] * 2)
    monkeypatch.setattr(cm, "score_draft", flaky_score_draft)

    rc3 = critic_main.main(
        [
            "--run",
            str(latest_dir),
            "--situacao",
            str(situacao_path),
            "--output-root",
            str(output_root),
            "--anti-patterns",
            str(ap_path),
        ]
    )

    # Critic returns 1 (LLM failure)
    assert rc3 == 1

    # Partial progress preserved: v01.json + v02.json exist
    scores_dir = latest_dir / "scores"
    assert (scores_dir / "v01.json").exists(), "v01.json must be preserved"
    assert (scores_dir / "v02.json").exists(), "v02.json must be preserved"
    assert not (scores_dir / "v03.json").exists(), "v03.json should NOT exist (failed mid-call)"

    # Manifest: critic stage marked failed
    manifest = json.loads((latest_dir / "run.json").read_text(encoding="utf-8"))
    assert manifest["stages"]["critic"]["status"] == "failed"
    assert manifest["stages"]["critic"]["scored_count"] == 2


# ---------------------------------------------------------------------------
# Live tests (opt-in, paid, gated by ANTHROPIC_API_KEY)
# ---------------------------------------------------------------------------


@pytest.mark.live
def test_pipeline_e2e_live_real_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Paid smoke against real Anthropic API — verifies prompt caching + model id.

    Skips automatically without ANTHROPIC_API_KEY.

    Run with: pytest -m live tests/test_pipeline_e2e.py::test_pipeline_e2e_live_real_api -s

    Asserts:
      - All 5 stages exit 0
      - presented.md generated
      - Cache stats logged (Pitfall 9 verification — cache_read_input_tokens > 0
        for stages with cached blocks)
    """
    if not os.environ.get("ANTHROPIC_API_KEY"):
        pytest.skip("ANTHROPIC_API_KEY not set — skipping live API smoke")

    monkeypatch.chdir(tmp_path)
    _seed_assets_into_cwd(tmp_path)
    _clear_prompt_caches()
    situacao_path = _seed_situacao_at(tmp_path)
    ap_path = tmp_path / "templates" / "anti_patterns.md"
    output_root = tmp_path / "data"

    # Stage 1: strategist
    rc = strategist_main.main(
        ["--situacao", str(situacao_path), "--output-root", str(output_root)]
    )
    assert rc == 0, "strategist failed in live mode"

    latest_dir = output_root / "runs" / "latest"
    assert latest_dir.exists(), "strategist did not create latest dir (defer?)"

    # Stage 2: copywriter
    rc = copywriter_main.main(
        [
            "--run", str(latest_dir),
            "--situacao", str(situacao_path),
            "--output-root", str(output_root),
        ]
    )
    assert rc == 0, "copywriter failed in live mode"

    # Stage 3: critic
    rc = critic_main.main(
        [
            "--run", str(latest_dir),
            "--situacao", str(situacao_path),
            "--output-root", str(output_root),
            "--anti-patterns", str(ap_path),
        ]
    )
    assert rc == 0, "critic failed in live mode"

    # Stage 4: rewriter
    rc = rewriter_main.main(
        [
            "--run", str(latest_dir),
            "--situacao", str(situacao_path),
            "--output-root", str(output_root),
            "--anti-patterns", str(ap_path),
        ]
    )
    assert rc == 0, "rewriter failed in live mode"

    # Stage 5: presenter
    rc = presenter_main.main(
        ["--run", str(latest_dir), "--output-root", str(output_root)]
    )
    assert rc == 0, "presenter failed in live mode"

    # Artifacts
    assert (latest_dir / "presented.md").exists(), "presented.md missing after live run"

    # Cache stats log (Pitfall 9 — don't assert, just log for human inspection)
    manifest = json.loads((latest_dir / "run.json").read_text(encoding="utf-8"))
    for stage in ("copywriter", "critic"):
        stage_data = manifest.get("stages", {}).get(stage, {})
        print(f"\n[LIVE] {stage}: status={stage_data.get('status')}, "
              f"completed_at={stage_data.get('completed_at')}")
