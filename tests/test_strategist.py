"""Tests for app/strategist/* (slug, decision, strategy, CLI).

Plan B (P2b-02) — replaces Wave 0 stub.

Organization:
  - Task 1 (slug + decision): pure unit, no LLM.
  - Task 2 (strategy.build_strategy): mocked LLM via mock_anthropic_client.
  - Task 3 (CLI __main__): end-to-end via main() + tmp_path.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

# importorskip pra que a coleta nao falhe enquanto modulos sao escritos task a task
slug_mod = pytest.importorskip("app.strategist.slug")
decision_mod = pytest.importorskip("app.strategist.decision")
strategy_mod = pytest.importorskip("app.strategist.strategy")
strategist_main = pytest.importorskip("app.strategist.__main__")


TZ_BR = ZoneInfo("America/Sao_Paulo")


# ---------------------------------------------------------------------------
# Task 1 — slug.py tests
# ---------------------------------------------------------------------------


def test_angulo_to_kebab_strips_accents() -> None:
    """Reflexao 1 mes na Mobilli como junior -> reflexao-1-mes-na-mobilli (truncated)."""
    result = slug_mod.angulo_to_kebab("Reflexao 1 mes na Mobilli como junior")
    # Truncated at word boundary <= 40 chars
    assert len(result) <= 40
    assert not result.endswith("-")
    assert "reflexao" in result
    assert "mobilli" in result


def test_angulo_to_kebab_truncates_at_word_boundary() -> None:
    """Angulo > 40 chars truncates at last full token; never mid-word; never trailing hyphen."""
    long_angulo = "Reflexao sobre primeiros 30 dias trabalhando em Power BI na Mobilli"
    result = slug_mod.angulo_to_kebab(long_angulo)
    assert len(result) <= 40
    assert not result.endswith("-")
    # Each piece should be a full token from original; cant be mid-word
    pieces = result.split("-")
    for p in pieces:
        assert p  # no empty tokens
    # Last piece must equal a full original word (normalized)
    assert pieces[-1] in {"reflexao", "sobre", "primeiros", "30", "dias", "trabalhando", "em", "power", "bi", "na", "mobilli"}


def test_angulo_to_kebab_handles_punctuation() -> None:
    """BI/Power BI: 3 dashboards -> bi-power-bi-3-dashboards."""
    result = slug_mod.angulo_to_kebab("BI/Power BI: 3 dashboards")
    assert result == "bi-power-bi-3-dashboards"


def test_angulo_to_kebab_handles_only_acentos() -> None:
    """Automacao ETL com Pandas -> automacao-etl-com-pandas."""
    result = slug_mod.angulo_to_kebab("Automação ETL com Pandas")
    assert result == "automacao-etl-com-pandas"


def test_angulo_to_kebab_empty_returns_empty() -> None:
    """No crash on empty input."""
    assert slug_mod.angulo_to_kebab("") == ""


def test_build_slug_full_format() -> None:
    """now=2026-05-15 14:30:12, pilar=carreira, angulo=... -> 2026-05-15-143012-carreira-..."""
    now = datetime(2026, 5, 15, 14, 30, 12, tzinfo=TZ_BR)
    slug = slug_mod.build_slug(
        now=now,
        pilar="carreira",
        angulo="Reflexao 1 mes na Mobilli",
    )
    assert slug.startswith("2026-05-15-143012-carreira-")
    assert "reflexao" in slug
    # HHMMSS not HHMM (D-2b-07)
    assert "-143012-" in slug


def test_build_slug_with_deferred_appends_suffix() -> None:
    """deferred=True -> slug ends with -deferred."""
    now = datetime(2026, 5, 15, 22, 0, 0, tzinfo=TZ_BR)
    slug = slug_mod.build_slug(
        now=now,
        pilar="carreira",
        angulo="Defer placeholder",
        deferred=True,
    )
    assert slug.endswith("-deferred")


def test_build_slug_pilar_in_snake_case() -> None:
    """pilar=bi_dados preserved as-is (matches situacao.json keys)."""
    now = datetime(2026, 5, 15, 9, 0, 0, tzinfo=TZ_BR)
    slug = slug_mod.build_slug(now=now, pilar="bi_dados", angulo="3 dashboards novos")
    assert "-bi_dados-" in slug


# ---------------------------------------------------------------------------
# Task 1 — decision.py tests
# ---------------------------------------------------------------------------


def _build_situacao(**overrides):
    """Build a minimal situacao dict for decision tests."""
    base = {
        "status": "ok",
        "window_status": "JANELA_IDEAL",
        "days_since_last_scrape": 1,
        "days_since_last_post": 21,
        "gaps": [
            {"pilar": "carreira", "gap_percent": -8.9, "severity": "medium"},
        ],
        "pillar_distribution_30d": {
            "automacao": {"count": 3, "percent": 25.0, "ideal_percent": 30.0, "gap_percent": -5.0},
            "bi_dados": {"count": 5, "percent": 41.7, "ideal_percent": 40.0, "gap_percent": 1.7},
            "carreira": {"count": 1, "percent": 11.1, "ideal_percent": 20.0, "gap_percent": -8.9},
            "tendencias": {"count": 3, "percent": 22.2, "ideal_percent": 10.0, "gap_percent": 12.2},
        },
    }
    base.update(overrides)
    return base


def test_should_defer_window_closed() -> None:
    """window_status=JANELA_FECHADA -> DeferReason(code='window_closed', next_ideal_date set)."""
    situacao = _build_situacao(window_status="JANELA_FECHADA")
    now = datetime(2026, 5, 15, 15, 0, 0, tzinfo=TZ_BR)
    result = decision_mod.should_defer(situacao, now=now)
    assert result is not None
    assert result.code == "window_closed"
    assert result.next_ideal_date is not None
    # Next ideal date must be in ISO format
    datetime.fromisoformat(result.next_ideal_date)
    assert "JANELA_FECHADA" in result.message or "fechada" in result.message.lower()


def test_should_defer_posted_today() -> None:
    """days_since_last_post=0 -> DeferReason(code='posted_today')."""
    situacao = _build_situacao(days_since_last_post=0)
    now = datetime(2026, 5, 15, 9, 0, 0, tzinfo=TZ_BR)
    result = decision_mod.should_defer(situacao, now=now)
    assert result is not None
    assert result.code == "posted_today"


def test_should_defer_pillars_saturated() -> None:
    """All gaps empty AND all gap_percent >= 0 -> DeferReason(code='pillars_saturated')."""
    situacao = _build_situacao(
        gaps=[],
        pillar_distribution_30d={
            "automacao": {"count": 3, "percent": 30.0, "ideal_percent": 30.0, "gap_percent": 0.0},
            "bi_dados": {"count": 5, "percent": 42.0, "ideal_percent": 40.0, "gap_percent": 2.0},
            "carreira": {"count": 2, "percent": 21.0, "ideal_percent": 20.0, "gap_percent": 1.0},
            "tendencias": {"count": 1, "percent": 11.0, "ideal_percent": 10.0, "gap_percent": 1.0},
        },
    )
    now = datetime(2026, 5, 15, 9, 0, 0, tzinfo=TZ_BR)
    result = decision_mod.should_defer(situacao, now=now)
    assert result is not None
    assert result.code == "pillars_saturated"


def test_should_not_defer_when_window_ideal_and_gaps_present() -> None:
    """JANELA_IDEAL + days_since_last_post=21 + gaps non-empty -> None (proceed)."""
    situacao = _build_situacao()
    now = datetime(2026, 5, 15, 9, 0, 0, tzinfo=TZ_BR)
    result = decision_mod.should_defer(situacao, now=now)
    assert result is None


def test_should_defer_stale_scrape() -> None:
    """days_since_last_scrape > 7 -> DeferReason(code='stale_scrape')."""
    situacao = _build_situacao(days_since_last_scrape=10)
    now = datetime(2026, 5, 15, 9, 0, 0, tzinfo=TZ_BR)
    result = decision_mod.should_defer(situacao, now=now)
    assert result is not None
    assert result.code == "stale_scrape"


# ---------------------------------------------------------------------------
# Task 2 — strategy.build_strategy tests (mocked LLM)
# ---------------------------------------------------------------------------

_SITUACAO_FIXTURE_PATH = Path("tests/fixtures/situacao_minimal.json")
_BRIEF_FIXTURE_PATH = Path("tests/fixtures/post_brief_minimal.md")


def _load_situacao_fixture() -> dict:
    return json.loads(_SITUACAO_FIXTURE_PATH.read_text(encoding="utf-8"))


def test_build_strategy_returns_strategy_report_when_llm_proposes(mock_anthropic_client):
    """STRAT-01: situacao + no brief + mocked LLM -> StrategyReport(decision='post', ...)."""
    situacao = _load_situacao_fixture()
    mock_anthropic_client.messages.set_next("strategist_proposes_carreira")
    now = datetime(2026, 5, 18, 10, 0, 0, tzinfo=TZ_BR)

    report = strategy_mod.build_strategy(
        situacao,
        brief_text=None,
        now=now,
        llm_client=mock_anthropic_client,
    )

    assert isinstance(report, strategy_mod.StrategyReport)
    assert report.decision == "post"
    assert report.pilar == "carreira"
    assert report.framework == "BAB"
    assert 0.0 < report.predicted_engagement_prior <= 1.0
    assert report.briefing_used is None
    assert report.slug.startswith("2026-05-18-100000-carreira-")


def test_build_strategy_records_briefing_used_when_brief_passed(mock_anthropic_client):
    """Brief path is recorded in StrategyReport.briefing_used (D-2b-11)."""
    situacao = _load_situacao_fixture()
    brief_text = _BRIEF_FIXTURE_PATH.read_text(encoding="utf-8")
    mock_anthropic_client.messages.set_next("strategist_proposes_with_brief")
    now = datetime(2026, 5, 18, 10, 0, 0, tzinfo=TZ_BR)

    report = strategy_mod.build_strategy(
        situacao,
        brief_text=brief_text,
        brief_path=str(_BRIEF_FIXTURE_PATH),
        now=now,
        llm_client=mock_anthropic_client,
    )

    assert report.briefing_used == str(_BRIEF_FIXTURE_PATH)


def test_build_strategy_returns_defer_when_pre_llm_gate_triggers(mock_anthropic_client):
    """STRAT-02: pre-gate (window_closed) -> defer WITHOUT calling LLM."""
    situacao = _load_situacao_fixture()
    situacao["window_status"] = "JANELA_FECHADA"
    now = datetime(2026, 5, 18, 15, 0, 0, tzinfo=TZ_BR)

    report = strategy_mod.build_strategy(
        situacao,
        brief_text=None,
        now=now,
        llm_client=mock_anthropic_client,
    )

    assert report.decision == "defer"
    assert report.defer_reason is not None
    assert report.next_ideal_date is not None
    assert report.slug.endswith("-deferred")
    # T-2b-12: LLM nao foi chamado
    assert len(mock_anthropic_client.messages._call_log) == 0


def test_build_strategy_returns_defer_when_llm_proposes_defer(mock_anthropic_client):
    """Pre-gate passa (IDEAL) MAS LLM retorna decision: defer."""
    situacao = _load_situacao_fixture()
    # JANELA_IDEAL + gaps non-empty -> pre-gate passa
    mock_anthropic_client.messages.set_next("strategist_defers_window_closed")
    now = datetime(2026, 5, 18, 9, 0, 0, tzinfo=TZ_BR)

    report = strategy_mod.build_strategy(
        situacao,
        brief_text=None,
        now=now,
        llm_client=mock_anthropic_client,
    )

    assert report.decision == "defer"
    # LLM foi chamado uma vez
    assert len(mock_anthropic_client.messages._call_log) == 1
    assert report.slug.endswith("-deferred")


def test_strategy_md_cites_gap_or_theme(mock_anthropic_client):
    """STRAT-03: rationale_md cites concrete data (gap | theme | deficit | carreira)."""
    import re

    situacao = _load_situacao_fixture()
    mock_anthropic_client.messages.set_next("strategist_proposes_carreira")
    now = datetime(2026, 5, 18, 10, 0, 0, tzinfo=TZ_BR)

    report = strategy_mod.build_strategy(
        situacao,
        brief_text=None,
        now=now,
        llm_client=mock_anthropic_client,
    )

    assert re.search(
        r"(gap|theme|tema|deficit|carreira|junior)",
        report.rationale_md,
        re.IGNORECASE,
    )


def test_strategy_md_has_predicted_engagement(mock_anthropic_client):
    """STRAT-04: predicted_engagement_prior is float in [0, 1]; matches fixture 0.62."""
    situacao = _load_situacao_fixture()
    mock_anthropic_client.messages.set_next("strategist_proposes_carreira")
    now = datetime(2026, 5, 18, 10, 0, 0, tzinfo=TZ_BR)

    report = strategy_mod.build_strategy(
        situacao,
        brief_text=None,
        now=now,
        llm_client=mock_anthropic_client,
    )

    assert isinstance(report.predicted_engagement_prior, float)
    assert 0.0 <= report.predicted_engagement_prior <= 1.0
    # Fixture value
    assert report.predicted_engagement_prior == pytest.approx(0.62, abs=1e-6)


def test_build_strategy_passes_correct_cache_blocks_to_llm(mock_anthropic_client):
    """3 system blocks com cache_control, na ordem: prompt -> top_k few-shot -> anti_patterns."""
    situacao = _load_situacao_fixture()
    mock_anthropic_client.messages.set_next("strategist_proposes_carreira")
    now = datetime(2026, 5, 18, 10, 0, 0, tzinfo=TZ_BR)

    strategy_mod.build_strategy(
        situacao,
        brief_text=None,
        now=now,
        llm_client=mock_anthropic_client,
    )

    call = mock_anthropic_client.messages._call_log[-1]
    system_blocks = call["kwargs"]["system"]
    assert len(system_blocks) == 3
    # Block 1: system prompt (strategist.md)
    assert "Strategist" in system_blocks[0]["text"]
    # Block 2: few-shot (top-K posts)
    assert "few-shot" in system_blocks[1]["text"] or "Top-K" in system_blocks[1]["text"]
    # Block 3: anti_patterns.md
    assert "Anti-padroes" in system_blocks[2]["text"] or "Hooks proibidos" in system_blocks[2]["text"]
    for block in system_blocks:
        assert block["cache_control"] == {"type": "ephemeral"}


def test_build_strategy_uses_charter_in_system_prompt(mock_anthropic_client):
    """prompts/strategist.md (system block 1) contem os 5 charter traits."""
    import re

    situacao = _load_situacao_fixture()
    mock_anthropic_client.messages.set_next("strategist_proposes_carreira")
    now = datetime(2026, 5, 18, 10, 0, 0, tzinfo=TZ_BR)

    strategy_mod.build_strategy(
        situacao,
        brief_text=None,
        now=now,
        llm_client=mock_anthropic_client,
    )

    call = mock_anthropic_client.messages._call_log[-1]
    system_prompt_text = call["kwargs"]["system"][0]["text"]
    # Charter traits (case-insensitive presence check)
    for keyword in ("honesto", "recusar", "raciocinio", "pessimista", "sobrio"):
        assert re.search(keyword, system_prompt_text, re.IGNORECASE), (
            f"charter keyword '{keyword}' missing from strategist.md"
        )


# ---------------------------------------------------------------------------
# Task 3 — CLI __main__ e2e tests
# ---------------------------------------------------------------------------


def _write_situacao(tmp_path: Path, situacao_data: dict | None = None) -> Path:
    """Write a situacao.json to tmp_path; default = situacao_minimal.json."""
    if situacao_data is None:
        situacao_data = _load_situacao_fixture()
    target = tmp_path / "situacao.json"
    target.write_text(json.dumps(situacao_data), encoding="utf-8")
    return target


def test_main_emits_strategy_md_to_run_dir(mock_anthropic_client, tmp_path, capsys):
    """STRAT-01 e2e: full CLI invocation produces strategy.md + run.json + latest copy."""
    situacao_path = _write_situacao(tmp_path)
    mock_anthropic_client.messages.set_next("strategist_proposes_carreira")

    argv = [
        "--situacao", str(situacao_path),
        "--output-root", str(tmp_path),
    ]
    exit_code = strategist_main.main(argv)
    assert exit_code == 0

    # Encontrar o run dir criado
    runs_dir = tmp_path / "runs"
    run_dirs = [d for d in runs_dir.iterdir() if d.is_dir() and d.name != "latest"]
    assert len(run_dirs) == 1
    run_dir = run_dirs[0]

    assert (run_dir / "strategy.md").exists()
    assert (run_dir / "run.json").exists()
    # D-2b-09: copia pra latest em runs nao-deferidas
    assert (runs_dir / "latest").exists()
    assert (runs_dir / "latest" / "strategy.md").exists()


def test_main_with_brief_records_path(mock_anthropic_client, tmp_path):
    """--brief path is recorded in strategy.md frontmatter briefing_used."""
    situacao_path = _write_situacao(tmp_path)
    mock_anthropic_client.messages.set_next("strategist_proposes_with_brief")

    # Copia o brief pra tmp_path pra estar dentro do scope de path validation
    brief_target = tmp_path / "brief.md"
    brief_target.write_text(_BRIEF_FIXTURE_PATH.read_text(encoding="utf-8"), encoding="utf-8")

    argv = [
        "--situacao", str(situacao_path),
        "--brief", str(brief_target),
        "--output-root", str(tmp_path),
    ]
    exit_code = strategist_main.main(argv)
    assert exit_code == 0

    runs_dir = tmp_path / "runs"
    run_dirs = [d for d in runs_dir.iterdir() if d.is_dir() and d.name != "latest"]
    assert len(run_dirs) == 1
    strategy_md = (run_dirs[0] / "strategy.md").read_text(encoding="utf-8")
    import frontmatter as fm
    post = fm.loads(strategy_md)
    assert post.metadata.get("briefing_used") == str(brief_target)


def test_main_defer_run_lands_in_deferred_dir(mock_anthropic_client, tmp_path):
    """D-2b-10: defer run -> <slug>-deferred/; latest NOT updated."""
    situacao_data = _load_situacao_fixture()
    situacao_data["window_status"] = "JANELA_FECHADA"
    situacao_path = _write_situacao(tmp_path, situacao_data)

    argv = [
        "--situacao", str(situacao_path),
        "--output-root", str(tmp_path),
    ]
    exit_code = strategist_main.main(argv)
    assert exit_code == 0  # defer e exito de raciocinio

    runs_dir = tmp_path / "runs"
    run_dirs = [d for d in runs_dir.iterdir() if d.is_dir() and d.name != "latest"]
    assert len(run_dirs) == 1
    assert run_dirs[0].name.endswith("-deferred")
    # D-2b-10: latest NOT created on defer
    assert not (runs_dir / "latest").exists()


def test_main_returns_exit_5_when_situacao_missing(tmp_path, capsys):
    """Missing situacao.json -> exit 5 + refused JSON in stdout."""
    nonexistent = tmp_path / "no-such-file.json"
    argv = [
        "--situacao", str(nonexistent),
        "--output-root", str(tmp_path),
    ]
    exit_code = strategist_main.main(argv)
    assert exit_code == 5

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["status"] == "refused"
    assert payload["reason"] == "situacao_missing"


def test_main_returns_exit_5_when_situacao_status_not_ok(tmp_path, capsys):
    """situacao.status != 'ok' -> exit 5 (defense-in-depth)."""
    bad_situacao = {"status": "refused", "reason": "db_empty"}
    situacao_path = _write_situacao(tmp_path, bad_situacao)

    argv = [
        "--situacao", str(situacao_path),
        "--output-root", str(tmp_path),
    ]
    exit_code = strategist_main.main(argv)
    assert exit_code == 5

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["status"] == "refused"
    assert payload["reason"] == "situacao_not_ok"


def test_main_argparse_invalid_arg_returns_2(tmp_path):
    """Unknown flag -> SystemExit(2) (argparse default)."""
    with pytest.raises(SystemExit) as excinfo:
        strategist_main.main(["--no-such-flag"])
    assert excinfo.value.code == 2


def test_main_validates_paths_against_workspace_or_home(tmp_path):
    """--brief outside workspace AND home -> ValueError (T-2b-04)."""
    situacao_path = _write_situacao(tmp_path)
    # Path outside workspace + home: Windows system file. Pode nao existir,
    # mas a validacao acontece antes do exists() check.
    outside_path = Path("C:/Windows/System32/drivers/etc/hosts")
    # Skip se rodando em ambiente onde path do home/cwd cobre System32 (improvavel).
    home = Path.home().resolve()
    cwd = Path.cwd().resolve()
    if str(outside_path.resolve()).startswith(str(home)) or str(outside_path.resolve()).startswith(str(cwd)):
        pytest.skip("test environment has cwd/home that includes System32; skipping path-traversal test")

    argv = [
        "--situacao", str(situacao_path),
        "--brief", str(outside_path),
        "--output-root", str(tmp_path),
    ]
    with pytest.raises(ValueError, match="fora do workspace"):
        strategist_main.main(argv)


def test_main_writes_run_json_with_5_stage_skeleton(mock_anthropic_client, tmp_path):
    """run.json after success has all 5 stages (strategist=ok, others=pending)."""
    situacao_path = _write_situacao(tmp_path)
    mock_anthropic_client.messages.set_next("strategist_proposes_carreira")

    argv = [
        "--situacao", str(situacao_path),
        "--output-root", str(tmp_path),
    ]
    exit_code = strategist_main.main(argv)
    assert exit_code == 0

    runs_dir = tmp_path / "runs"
    run_dirs = [d for d in runs_dir.iterdir() if d.is_dir() and d.name != "latest"]
    run_json = json.loads((run_dirs[0] / "run.json").read_text(encoding="utf-8"))

    assert set(run_json["stages"].keys()) == {
        "strategist",
        "copywriter",
        "critic",
        "rewriter",
        "presenter",
    }
    assert run_json["stages"]["strategist"]["status"] == "ok"
    for stage in ("copywriter", "critic", "rewriter", "presenter"):
        assert run_json["stages"][stage]["status"] == "pending"


def test_main_prints_json_with_strategy_summary(mock_anthropic_client, tmp_path, capsys):
    """stdout has valid JSON with slug, decision, pilar, run_dir keys."""
    situacao_path = _write_situacao(tmp_path)
    mock_anthropic_client.messages.set_next("strategist_proposes_carreira")

    argv = [
        "--situacao", str(situacao_path),
        "--output-root", str(tmp_path),
    ]
    exit_code = strategist_main.main(argv)
    assert exit_code == 0

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    for key in ("slug", "decision", "pilar", "run_dir"):
        assert key in payload, f"missing key '{key}' in stdout payload"
