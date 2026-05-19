"""Tests for app/copywriter/ — Plan 02B-03.

Coverage (per VALIDATION.md):
  - DRAFT-01: copywriter reads strategy + top-K + brief
  - DRAFT-02: top-K injected as cached few-shot via cache_control
  - DRAFT-03: N=5 drafts with distinct angulos + frontmatter
  - DRAFT-04: drafts saved to data/runs/<slug>/drafts/v0N.md

Structure:
  Task 1 tests: render_few_shot (4 tests, no LLM)
  Task 2 tests: DraftReport + generate_drafts + write_draft (~12 tests)
  Task 3 tests: __main__ CLI e2e (~10 tests)
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

# Task 1 import — render_few_shot lives in draft_writer (no LLM dependency).
draft_writer = pytest.importorskip("app.copywriter.draft_writer")


# ---------------------------------------------------------------------------
# Task 1: render_few_shot tests
# ---------------------------------------------------------------------------


def _post(text: str, engagement: float, **extra: Any) -> dict[str, Any]:
    """Helper para construir um post no shape de situacao.json.top_k_posts."""
    return {"text": text, "engagement_rate": engagement, **extra}


def test_render_few_shot_uses_max_5_posts() -> None:
    """7 posts -> output mostra apenas os 5 com maior engagement_rate."""
    posts = [
        _post("alpha", 1.0),
        _post("beta", 2.0),
        _post("gamma", 3.0),
        _post("delta", 4.0),
        _post("epsilon", 5.0),
        _post("zeta", 6.0),
        _post("eta", 7.0),
    ]
    result = draft_writer.render_few_shot(posts)
    # 5 maiores: eta, zeta, epsilon, delta, gamma (rates 7..3)
    assert "eta" in result
    assert "zeta" in result
    assert "epsilon" in result
    assert "delta" in result
    assert "gamma" in result
    # 2 menores devem estar fora
    assert "alpha" not in result
    assert "beta" not in result


def test_render_few_shot_includes_text_and_engagement() -> None:
    """Cada entrada renderizada contem o texto E o engagement_rate."""
    posts = [
        _post("Hoje faz 1 mes na Mobilli como BI Junior.", 4.61),
        _post("Refiz 3 modelos que custavam 40 minutos por refresh.", 3.92),
    ]
    result = draft_writer.render_few_shot(posts)
    assert "Hoje faz 1 mes na Mobilli como BI Junior." in result
    assert "Refiz 3 modelos que custavam 40 minutos por refresh." in result
    assert "4.61" in result
    assert "3.92" in result


def test_render_few_shot_handles_empty() -> None:
    """Input vazio -> string vazia (degenerate case)."""
    assert draft_writer.render_few_shot([]) == ""
    assert draft_writer.render_few_shot(()) == ""


def test_render_few_shot_handles_unicode_acentos() -> None:
    """PT-BR com acentos (ç, ã) sobrevive ao rendering sem UnicodeEncodeError."""
    posts = [
        _post("Reflexão sobre transição de carreira: não é só técnica.", 2.5),
    ]
    result = draft_writer.render_few_shot(posts)
    assert "Reflexão" in result
    assert "transição" in result
    assert "técnica" in result


def test_render_few_shot_truncates_long_texts() -> None:
    """Texto >500 chars eh truncado com '...' no final."""
    long_text = "a" * 600
    posts = [_post(long_text, 4.0)]
    result = draft_writer.render_few_shot(posts)
    assert "aaa" in result  # parcial presente
    assert "..." in result  # marker de truncamento
    # texto integral nao deve aparecer (600 chars > 500)
    assert long_text not in result


# ---------------------------------------------------------------------------
# Task 2: DraftReport + generate_drafts + write_draft (12+ tests)
# ---------------------------------------------------------------------------

import dataclasses
import json
from datetime import datetime
from zoneinfo import ZoneInfo

generation = pytest.importorskip("app.copywriter.generation")

TZ_BR = ZoneInfo("America/Sao_Paulo")
NOW = datetime(2026, 5, 18, 10, 0, 0, tzinfo=TZ_BR)


def _strategy_dict() -> dict[str, Any]:
    """Strategy dict shape (matches strategy.md frontmatter parse)."""
    return {
        "slug": "2026-05-18-100000-carreira-junior-mobilli",
        "decision": "post",
        "pilar": "carreira",
        "angulo": "Reflexao 1 mes na Mobilli como junior",
        "framework": "BAB",
        "formato": "text",
        "hook_type": "cena_temporal_especifica",
        "predicted_engagement_prior": 0.62,
        "briefing_used": None,
    }


def _situacao_dict() -> dict[str, Any]:
    """Carrega situacao_minimal.json fixture."""
    path = Path("tests/fixtures/situacao_minimal.json")
    return json.loads(path.read_text(encoding="utf-8"))


def _five_fixtures() -> list[str]:
    return [
        "copywriter_draft_v01",
        "copywriter_draft_v02",
        "copywriter_draft_v03",
        "copywriter_draft_v04",
        "copywriter_draft_v05",
    ]


# --- DraftReport dataclass tests -----------------------------------------


def test_user_prompt_includes_today_anchor_from_strategy() -> None:
    """LLMs alucinam datas ('fevereiro' em maio) sem ancora temporal. O
    user_prompt deve injetar a data atual extraida de strategy.created_at."""
    strategy = {**_strategy_dict(), "created_at": "2026-05-19T09:00:00-03:00"}
    prompt = generation._build_user_prompt(
        strategy=strategy,
        brief_text=None,
        angle_idx=0,
        total=5,
        draft_id="v01",
    )
    assert "Contexto temporal" in prompt
    assert "2026-05-19" in prompt
    assert "NAO invente datas" in prompt


def test_user_prompt_handles_datetime_object_in_created_at() -> None:
    """YAML pode auto-coercer ISO timestamp pra datetime; str() handles both."""
    from datetime import datetime, timezone
    strategy = {
        **_strategy_dict(),
        "created_at": datetime(2026, 5, 19, 9, 0, tzinfo=timezone.utc),
    }
    prompt = generation._build_user_prompt(
        strategy=strategy,
        brief_text=None,
        angle_idx=0,
        total=5,
        draft_id="v01",
    )
    assert "2026-05-19" in prompt


def test_parse_draft_response_falls_back_when_yaml_invalid(caplog) -> None:
    """Modelos pequenos (Ollama) as vezes emitem `:` em valores sem aspas;
    frontmatter quebra com ScannerError. Fallback: body = texto inteiro,
    meta defaults. Pipeline continua em vez de crashar (D-2b-05)."""
    bad_response = (
        "---\n"
        "angle: usando IA: o futuro\n"  # `:` extra quebra YAML
        "framework: PAS\n"
        "---\n"
        "Corpo do draft aqui."
    )
    import logging
    with caplog.at_level(logging.WARNING):
        report = generation._parse_draft_response(
            text=bad_response,
            draft_id="v03",
            now=NOW,
            framework_fallback="BAB",
        )
    assert report.draft_id == "v03"
    assert report.angle == "(sem angulo)"  # default
    assert report.framework == "BAB"  # fallback
    assert "Corpo do draft aqui" in report.body
    assert any("YAML invalido" in rec.message for rec in caplog.records)


def test_draft_report_dataclass_is_frozen() -> None:
    """DraftReport e frozen — mutate raises FrozenInstanceError."""
    d = generation.DraftReport(
        draft_id="v01",
        angle="Numeros concretos",
        framework="BAB",
        hook_type="numero_especifico",
        predicted_score=0.7,
        created_at="2026-05-18T10:00:00-03:00",
        body="post body",
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        d.angle = "nova"  # type: ignore[misc]


# --- generate_drafts tests (DRAFT-01..03) --------------------------------


def test_generate_drafts_makes_n_calls(mock_anthropic_client) -> None:
    """N=5 -> mock messages._call_log tem length 5."""
    mock_anthropic_client.messages.set_next_queue(_five_fixtures())
    drafts = generation.generate_drafts(
        strategy=_strategy_dict(),
        situacao=_situacao_dict(),
        brief_text=None,
        n=5,
        now=NOW,
    )
    assert len(drafts) == 5
    assert len(mock_anthropic_client.messages._call_log) == 5


def test_generate_drafts_returns_n_drafts_with_distinct_angles(
    mock_anthropic_client,
) -> None:
    """DRAFT-03: 5 fixtures with 5 different angles -> set(angles)==5."""
    mock_anthropic_client.messages.set_next_queue(_five_fixtures())
    drafts = generation.generate_drafts(
        strategy=_strategy_dict(),
        situacao=_situacao_dict(),
        brief_text=None,
        n=5,
        now=NOW,
    )
    angles = {d.angle for d in drafts}
    assert len(angles) == 5, f"Expected 5 distinct angles, got {angles}"


def test_generate_drafts_passes_top_k_as_few_shot_block(
    mock_anthropic_client,
) -> None:
    """DRAFT-02: top-K e o SEGUNDO bloco system com cache_control."""
    mock_anthropic_client.messages.set_next_queue(_five_fixtures())
    situacao = _situacao_dict()
    generation.generate_drafts(
        strategy=_strategy_dict(),
        situacao=situacao,
        brief_text=None,
        n=5,
        now=NOW,
    )
    # Inspect first call (all 5 have identical cached blocks)
    first_call_kwargs = mock_anthropic_client.messages._call_log[0]["kwargs"]
    system_blocks = first_call_kwargs["system"]
    assert len(system_blocks) == 3, "Expected 3 system blocks (prompt + few-shot + anti-patterns)"

    # Each block must have cache_control ephemeral
    for block in system_blocks:
        assert block.get("cache_control") == {"type": "ephemeral"}

    # Block 2 = few-shot rendered from top_k_posts
    from app.copywriter.draft_writer import render_few_shot
    expected_few_shot = render_few_shot(situacao["top_k_posts"])
    assert system_blocks[1]["text"] == expected_few_shot


def test_generate_drafts_passes_anti_patterns_as_third_block(
    mock_anthropic_client,
) -> None:
    """Terceiro bloco system = conteudo de templates/anti_patterns.md."""
    mock_anthropic_client.messages.set_next_queue(_five_fixtures())
    generation.generate_drafts(
        strategy=_strategy_dict(),
        situacao=_situacao_dict(),
        brief_text=None,
        n=5,
        now=NOW,
    )
    expected_anti_patterns = Path("templates/anti_patterns.md").read_text(encoding="utf-8")
    first_call_kwargs = mock_anthropic_client.messages._call_log[0]["kwargs"]
    system_blocks = first_call_kwargs["system"]
    assert system_blocks[2]["text"] == expected_anti_patterns


def test_generate_drafts_passes_strategy_in_user_prompt(
    mock_anthropic_client,
) -> None:
    """DRAFT-01: user_prompt cita strategy pilar/angulo/framework."""
    mock_anthropic_client.messages.set_next_queue(_five_fixtures())
    generation.generate_drafts(
        strategy=_strategy_dict(),
        situacao=_situacao_dict(),
        brief_text=None,
        n=5,
        now=NOW,
    )
    # Check first call user_prompt
    first_call_kwargs = mock_anthropic_client.messages._call_log[0]["kwargs"]
    user_msg = first_call_kwargs["messages"][0]["content"]
    assert "carreira" in user_msg  # pilar
    assert "Reflexao 1 mes na Mobilli como junior" in user_msg  # angulo
    assert "BAB" in user_msg  # framework


def test_generate_drafts_includes_brief_in_user_prompt_when_passed(
    mock_anthropic_client,
) -> None:
    """DRAFT-01: brief_text fluindo pra todas as N chamadas."""
    mock_anthropic_client.messages.set_next_queue(_five_fixtures())
    brief = "Foco em primeiros 30 dias na empresa."
    generation.generate_drafts(
        strategy=_strategy_dict(),
        situacao=_situacao_dict(),
        brief_text=brief,
        n=5,
        now=NOW,
    )
    # At least one call (in fact, all) must contain the brief
    found = any(
        "primeiros 30 dias" in call["kwargs"]["messages"][0]["content"]
        for call in mock_anthropic_client.messages._call_log
    )
    assert found, "Brief text not propagated into any user_prompt"


def test_generate_drafts_passes_distinct_angle_hint_per_call(
    mock_anthropic_client,
) -> None:
    """DRAFT-03 mechanism: cada call recebe angle_hint distinto."""
    mock_anthropic_client.messages.set_next_queue(_five_fixtures())
    generation.generate_drafts(
        strategy=_strategy_dict(),
        situacao=_situacao_dict(),
        brief_text=None,
        n=5,
        now=NOW,
    )
    # Extract user_prompts from each call
    prompts = [
        call["kwargs"]["messages"][0]["content"]
        for call in mock_anthropic_client.messages._call_log
    ]
    assert len(prompts) == 5

    # Each prompt should mention its index (#1..#5)
    for i, p in enumerate(prompts, start=1):
        assert f"#{i}" in p, f"Call {i} prompt missing index marker '#{i}'"

    # The angle hint segment must vary across calls (extract the hint section)
    def _hint_segment(prompt: str) -> str:
        # Hint comes after "# Angulo hint" header
        marker = "# Angulo hint para esta variacao"
        if marker not in prompt:
            return ""
        after = prompt.split(marker, 1)[1]
        # Take first 200 chars after the header to capture the hint line
        return after[:200]

    hint_segments = [_hint_segment(p) for p in prompts]
    # All 5 hint segments must be distinct (DRAFT-03)
    assert len(set(hint_segments)) == 5, "Angle hints are not all distinct"


def test_generate_drafts_assigns_iteration_zero_and_no_parent(
    mock_anthropic_client,
) -> None:
    """Todos os drafts retornados tem iteration=0 e parent_draft=None."""
    mock_anthropic_client.messages.set_next_queue(_five_fixtures())
    drafts = generation.generate_drafts(
        strategy=_strategy_dict(),
        situacao=_situacao_dict(),
        brief_text=None,
        n=5,
        now=NOW,
    )
    for d in drafts:
        assert d.iteration == 0
        assert d.parent_draft is None


def test_generate_drafts_assigns_v01_through_v0N_ids(
    mock_anthropic_client,
) -> None:
    """draft_id e v01, v02, v03, v04, v05 em ordem."""
    mock_anthropic_client.messages.set_next_queue(_five_fixtures())
    drafts = generation.generate_drafts(
        strategy=_strategy_dict(),
        situacao=_situacao_dict(),
        brief_text=None,
        n=5,
        now=NOW,
    )
    ids = [d.draft_id for d in drafts]
    assert ids == ["v01", "v02", "v03", "v04", "v05"]


def test_generate_drafts_handles_empty_top_k_gracefully(
    mock_anthropic_client,
) -> None:
    """top_k_posts=[] -> chamadas feitas; bloco few-shot omitido (so 2 blocks)."""
    mock_anthropic_client.messages.set_next_queue(_five_fixtures())
    situacao_no_topk = {**_situacao_dict(), "top_k_posts": []}
    drafts = generation.generate_drafts(
        strategy=_strategy_dict(),
        situacao=situacao_no_topk,
        brief_text=None,
        n=5,
        now=NOW,
    )
    assert len(drafts) == 5
    # When few-shot empty, system blocks should be 2 (system + anti-patterns only)
    first_call_kwargs = mock_anthropic_client.messages._call_log[0]["kwargs"]
    system_blocks = first_call_kwargs["system"]
    assert len(system_blocks) == 2


# --- write_draft tests (moved from Task 1; DraftReport now exists) ----------


def _make_draft(**overrides: Any) -> Any:
    """Construct a default DraftReport with overrides."""
    base = dict(
        draft_id="v01",
        angle="Numeros concretos do primeiro mes",
        framework="BAB",
        hook_type="numero_especifico",
        predicted_score=0.7,
        created_at="2026-05-18T10:00:00-03:00",
        iteration=0,
        parent_draft=None,
        body="8 dashboards em 4 semanas. Aprendi que a pergunta certa importa mais que a query.",
    )
    base.update(overrides)
    return generation.DraftReport(**base)


def test_write_draft_emits_full_frontmatter(tmp_path: Path) -> None:
    """write_draft + frontmatter.load round-trip yields all 8 keys."""
    import frontmatter as fm

    draft = _make_draft()
    out_path = tmp_path / "drafts" / "v01.md"
    draft_writer.write_draft(draft, out_path)

    assert out_path.exists()
    loaded = fm.load(str(out_path))
    expected_keys = {
        "draft_id",
        "angle",
        "framework",
        "hook_type",
        "predicted_score",
        "created_at",
        "iteration",
        "parent_draft",
    }
    assert expected_keys.issubset(set(loaded.metadata.keys()))


def test_write_draft_writes_atomically(tmp_path: Path) -> None:
    """Atomic write: no .tmp residue after success."""
    draft = _make_draft()
    out_path = tmp_path / "drafts" / "v01.md"
    draft_writer.write_draft(draft, out_path)

    assert out_path.exists()
    tmp_residue = out_path.with_suffix(out_path.suffix + ".tmp")
    assert not tmp_residue.exists()


def test_write_draft_created_at_is_string_not_datetime(tmp_path: Path) -> None:
    """Pitfall 7: created_at e str na serializacao (PyYAML nao emite datetime)."""
    import frontmatter as fm

    draft = _make_draft()
    out_path = tmp_path / "drafts" / "v01.md"
    draft_writer.write_draft(draft, out_path)

    loaded = fm.load(str(out_path))
    assert isinstance(loaded.metadata["created_at"], str)
    # Plus: not accidentally datetime/date
    import datetime as dt_mod
    assert not isinstance(loaded.metadata["created_at"], dt_mod.datetime)
    assert not isinstance(loaded.metadata["created_at"], dt_mod.date)


def test_write_draft_parent_draft_is_null_for_iteration_zero(tmp_path: Path) -> None:
    """iteration=0 -> parent_draft serializado como null (PyYAML)."""
    import frontmatter as fm

    draft = _make_draft(iteration=0, parent_draft=None)
    out_path = tmp_path / "drafts" / "v01.md"
    draft_writer.write_draft(draft, out_path)

    raw = out_path.read_text(encoding="utf-8")
    # PyYAML emits None as 'null' (or omits if no value); accept either
    assert "parent_draft: null" in raw or "parent_draft:" in raw

    loaded = fm.load(str(out_path))
    assert loaded.metadata["parent_draft"] is None
    assert loaded.metadata["iteration"] == 0


def test_write_draft_handles_pt_br_body(tmp_path: Path) -> None:
    """Body com ç, ã, e tom sem travessao sobrevive ao round-trip UTF-8."""
    import frontmatter as fm

    body_pt = (
        "Reflexão sobre minha transição de carreira: não foi linear.\n\n"
        "Aprendi que aceitação leva tempo e que paciência ajuda."
    )
    draft = _make_draft(body=body_pt)
    out_path = tmp_path / "drafts" / "v01.md"
    draft_writer.write_draft(draft, out_path)

    loaded = fm.load(str(out_path))
    assert "Reflexão" in loaded.content
    assert "transição" in loaded.content
    assert "aceitação" in loaded.content
    assert "paciência" in loaded.content
    # Ensure no '-' (travessao em PT-BR) used as em-dash em locais inesperados
    # (esta verificacao e leniente — o body pode ter hifen comum normal)


# ---------------------------------------------------------------------------
# Task 3: __main__ CLI e2e tests (10 tests)
# ---------------------------------------------------------------------------

import shutil
import sys

import anthropic

copywriter_main = pytest.importorskip("app.copywriter.__main__")


def _seed_run_dir(
    base_dir: Path, *, status: str = "drafting", manifest_extras: dict | None = None
) -> Path:
    """Cria um run_dir mock com strategy.md + run.json (status pre-strategist).

    Args:
        base_dir: tmp_path/<runs-name>; sera criado.
        status: status no run.json (default 'drafting' = post-strategist OK).
        manifest_extras: campos extras pra mergear no manifest (defer_reason, etc.).
    """
    run_dir = base_dir
    run_dir.mkdir(parents=True, exist_ok=True)

    # Copy strategy_minimal fixture
    strategy_src = Path("tests/fixtures/strategy_minimal.md").read_text(encoding="utf-8")
    (run_dir / "strategy.md").write_text(strategy_src, encoding="utf-8")

    # Build run.json (post-strategist OK shape)
    manifest = {
        "slug": "2026-05-18-100000-carreira-junior-mobilli",
        "pilar": "carreira",
        "angulo": "Reflexao 1 mes na Mobilli como junior",
        "framework": "BAB",
        "formato": "text",
        "status": status,
        "created_at": "2026-05-18T10:00:00-03:00",
        "updated_at": "2026-05-18T10:00:00-03:00",
        "stages": {
            "strategist": {"status": "ok", "completed_at": "2026-05-18T10:00:00-03:00"},
            "copywriter": {"status": "pending"},
            "critic": {"status": "pending"},
            "rewriter": {"status": "pending"},
            "presenter": {"status": "pending"},
        },
    }
    if manifest_extras:
        manifest.update(manifest_extras)
    (run_dir / "run.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    return run_dir


def _seed_situacao(situacao_path: Path) -> Path:
    """Copia tests/fixtures/situacao_minimal.json pra situacao_path."""
    situacao_path.parent.mkdir(parents=True, exist_ok=True)
    src = Path("tests/fixtures/situacao_minimal.json").read_text(encoding="utf-8")
    situacao_path.write_text(src, encoding="utf-8")
    return situacao_path


def test_main_writes_5_drafts_after_strategist_success(
    mock_anthropic_client, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Happy path: 5 drafts criados em run_dir/drafts/v01..v05.md, exit 0."""
    mock_anthropic_client.messages.set_next_queue(_five_fixtures())
    run_dir = _seed_run_dir(tmp_path / "runs" / "test-run")
    situacao_path = _seed_situacao(tmp_path / "situacao-latest.json")

    argv = [
        "--run", str(run_dir),
        "--situacao", str(situacao_path),
        "--output-root", str(tmp_path),
    ]
    exit_code = copywriter_main.main(argv)
    assert exit_code == 0, capsys.readouterr().out

    for i in range(1, 6):
        draft_path = run_dir / "drafts" / f"v0{i}.md"
        assert draft_path.exists(), f"v0{i}.md not written"


def test_main_updates_run_json_stages_copywriter(
    mock_anthropic_client, tmp_path: Path
) -> None:
    """run.json.stages.copywriter = {status:'ok', drafts_count: 5, completed_at: ISO}."""
    mock_anthropic_client.messages.set_next_queue(_five_fixtures())
    run_dir = _seed_run_dir(tmp_path / "runs" / "test-run")
    situacao_path = _seed_situacao(tmp_path / "situacao-latest.json")

    argv = [
        "--run", str(run_dir),
        "--situacao", str(situacao_path),
        "--output-root", str(tmp_path),
    ]
    exit_code = copywriter_main.main(argv)
    assert exit_code == 0

    manifest = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    cp_stage = manifest["stages"]["copywriter"]
    assert cp_stage["status"] == "ok"
    assert cp_stage["drafts_count"] == 5
    assert "completed_at" in cp_stage
    # ISO 8601 string
    assert isinstance(cp_stage["completed_at"], str)


def test_main_copies_run_dir_to_latest_after_success(
    mock_anthropic_client, tmp_path: Path
) -> None:
    """D-2b-09: latest/drafts/v01.md exists after copy_to_latest."""
    mock_anthropic_client.messages.set_next_queue(_five_fixtures())
    run_dir = _seed_run_dir(tmp_path / "runs" / "test-run")
    situacao_path = _seed_situacao(tmp_path / "situacao-latest.json")

    argv = [
        "--run", str(run_dir),
        "--situacao", str(situacao_path),
        "--output-root", str(tmp_path),
    ]
    exit_code = copywriter_main.main(argv)
    assert exit_code == 0

    latest_dir = tmp_path / "runs" / "latest"
    assert latest_dir.exists()
    assert (latest_dir / "drafts" / "v01.md").exists()
    assert (latest_dir / "strategy.md").exists()
    assert (latest_dir / "run.json").exists()


def test_main_exits_5_when_run_json_status_is_deferred(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """D-2b-10: status='deferred' -> exit 5, payload mentions defer reason + date."""
    run_dir = _seed_run_dir(
        tmp_path / "runs" / "test-deferred",
        status="deferred",
        manifest_extras={
            "defer_reason": "window_closed",
            "next_ideal_date": "2026-05-17",
        },
    )
    situacao_path = _seed_situacao(tmp_path / "situacao-latest.json")

    argv = [
        "--run", str(run_dir),
        "--situacao", str(situacao_path),
        "--output-root", str(tmp_path),
    ]
    exit_code = copywriter_main.main(argv)
    assert exit_code == 5

    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["status"] == "skipped"
    assert payload["reason"] == "strategist_deferred"
    assert "2026-05-17" in payload["message"]


def test_main_exits_5_when_run_dir_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """run dir nao existe -> exit 5, reason=run_dir_missing."""
    missing = tmp_path / "runs" / "nonexistent"
    situacao_path = _seed_situacao(tmp_path / "situacao-latest.json")

    argv = [
        "--run", str(missing),
        "--situacao", str(situacao_path),
        "--output-root", str(tmp_path),
    ]
    exit_code = copywriter_main.main(argv)
    assert exit_code == 5

    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "refused"
    assert payload["reason"] == "run_dir_missing"


def test_main_exits_5_when_strategy_md_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """run dir existe sem strategy.md -> exit 5, reason=strategy_missing."""
    # Cria run_dir manualmente sem strategy.md
    run_dir = tmp_path / "runs" / "empty-run"
    run_dir.mkdir(parents=True)
    situacao_path = _seed_situacao(tmp_path / "situacao-latest.json")

    argv = [
        "--run", str(run_dir),
        "--situacao", str(situacao_path),
        "--output-root", str(tmp_path),
    ]
    exit_code = copywriter_main.main(argv)
    assert exit_code == 5

    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "refused"
    assert payload["reason"] == "strategy_missing"


def test_main_exits_5_when_situacao_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """situacao.json ausente -> exit 5, reason=situacao_missing."""
    run_dir = _seed_run_dir(tmp_path / "runs" / "test-run")
    missing_situacao = tmp_path / "no-situacao.json"

    argv = [
        "--run", str(run_dir),
        "--situacao", str(missing_situacao),
        "--output-root", str(tmp_path),
    ]
    exit_code = copywriter_main.main(argv)
    assert exit_code == 5

    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "refused"
    assert payload["reason"] == "situacao_missing"


def test_main_argparse_invalid_arg_returns_2(
    tmp_path: Path,
) -> None:
    """argparse: --n=foo (not int) -> exit 2 via SystemExit."""
    with pytest.raises(SystemExit) as exc_info:
        copywriter_main.main(["--n", "foo"])
    assert exc_info.value.code == 2


def test_main_validates_run_path_argument(tmp_path: Path) -> None:
    """T-2b-04: path fora de workspace/home -> ValueError."""
    # Pick a path that is unlikely to be inside cwd or home
    outside_path = Path("Z:/nonexistent/path") if sys.platform == "win32" else Path("/etc/whatever")
    # If the OS resolves it to inside home/cwd (rare), the test is unreliable; skip
    try:
        resolved = outside_path.resolve()
        cwd = Path.cwd().resolve()
        home = Path.home().resolve()
        if str(resolved).startswith(str(cwd)) or str(resolved).startswith(str(home)):
            pytest.skip(f"Outside path resolved inside workspace/home: {resolved}")
    except OSError:
        pytest.skip("Cannot resolve outside path on this OS")

    with pytest.raises(ValueError, match="fora do workspace/home"):
        copywriter_main.main(["--run", str(outside_path)])


def test_main_handles_llm_failure_returns_1(
    mock_anthropic_client, monkeypatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """LLM APIConnectionError -> exit 1; manifest.stages.copywriter status=failed."""
    run_dir = _seed_run_dir(tmp_path / "runs" / "test-run")
    situacao_path = _seed_situacao(tmp_path / "situacao-latest.json")

    # Monkeypatch generate_drafts in the __main__ module to raise
    def _fail(*args, **kwargs):
        # Anthropic APIConnectionError requires a real httpx.Request — use a stub
        import httpx
        request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
        raise anthropic.APIConnectionError(request=request)

    monkeypatch.setattr("app.copywriter.__main__.generate_drafts", _fail)

    argv = [
        "--run", str(run_dir),
        "--situacao", str(situacao_path),
        "--output-root", str(tmp_path),
    ]
    exit_code = copywriter_main.main(argv)
    assert exit_code == 1

    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "failed"
    assert payload["reason"] == "llm_connection_error"

    manifest = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert manifest["stages"]["copywriter"]["status"] == "failed"
