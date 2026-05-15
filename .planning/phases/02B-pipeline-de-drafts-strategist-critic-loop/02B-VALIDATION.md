---
phase: 2b
slug: pipeline-de-drafts-strategist-critic-loop
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-05-15
---

# Phase 2b — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.
> Derived from `02B-RESEARCH.md` §"Validation Architecture".

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest >=8.0 (already in `requirements.txt`) |
| **Config file** | none (pytest auto-discovers; `tests/conftest.py` exists from P1/P2a) |
| **Quick run command** | `python -m pytest tests/ -x -q -m "not live"` |
| **Full suite command** | `python -m pytest tests/ -q` |
| **Live smoke command** | `python -m pytest tests/test_pipeline_e2e.py -q -m live` (requires `ANTHROPIC_API_KEY`) |
| **Estimated runtime (mock)** | ~6-10 seconds (full suite without live) |
| **Estimated runtime (live)** | ~60-90 seconds (1 real E2E run, paid ~$0.27) |

---

## Sampling Rate

- **After every task commit:** Run `python -m pytest tests/test_<module>.py -x -q` (just the test file for the module edited)
- **After every plan wave merge:** Run `python -m pytest tests/ -x -q -m "not live"` (full mock suite)
- **Before `/gsd:verify-work`:** Full mock suite green + 1 live smoke run (`-m live`)
- **Max feedback latency:** ~10 seconds (mock suite)

---

## Per-Task Verification Map

> Task IDs are placeholders pending PLAN.md generation. Each REQ binds to >=1 automated test. After planner runs, this table will be reconciled with concrete `{phase}-{plan}-{task}` IDs.

| Req ID | Plan (proposed) | Wave | Behavior | Test Type | Automated Command | File Exists | Status |
|--------|-----------------|------|----------|-----------|-------------------|-------------|--------|
| (infra) | A | 0 | LLM client cached_message + 3 cache_control blocks | unit | `pytest tests/test_llm_client.py -x` | ❌ Wave 0 | ⬜ pending |
| (infra) | A | 0 | Atomic manifest update + latest copy | unit | `pytest tests/test_manifest.py -x` | ❌ Wave 0 | ⬜ pending |
| (infra) | A | 0 | mock_anthropic_client fixture works | unit | `pytest tests/conftest.py --collect-only` | ❌ Wave 0 | ⬜ pending |
| STRAT-01 | B | 1 | Strategist reads situacao.json + emits strategy.md | unit (mocked LLM) | `pytest tests/test_strategist.py::test_emits_strategy_md_from_situacao -x` | ❌ Wave 0 | ⬜ pending |
| STRAT-02 | B | 1 | Strategist returns `decision: defer` when window closed / postou hoje | unit | `pytest tests/test_strategist.py::test_defers_when_window_closed -x` | ❌ Wave 0 | ⬜ pending |
| STRAT-03 | B | 1 | Strategist defends choice citing concrete data (gap/theme) | unit | `pytest tests/test_strategist.py::test_strategy_md_cites_gap_or_theme -x` | ❌ Wave 0 | ⬜ pending |
| STRAT-04 | B | 1 | Strategist emits `predicted_engagement_prior` | unit | `pytest tests/test_strategist.py::test_strategy_md_has_predicted_engagement -x` | ❌ Wave 0 | ⬜ pending |
| DRAFT-01 | C | 2 | Copywriter reads strategy + top-K + briefing | unit | `pytest tests/test_copywriter.py::test_loads_inputs -x` | ❌ Wave 0 | ⬜ pending |
| DRAFT-02 | C | 2 | Top-K injected as cached few-shot via cache_control | unit | `pytest tests/test_llm_client.py::test_cache_control_in_few_shot_block -x` | ❌ Wave 0 | ⬜ pending |
| DRAFT-03 | C | 2 | N=5 drafts with distinct angulos + frontmatter | unit | `pytest tests/test_copywriter.py::test_emits_5_drafts_distinct_angulos -x` | ❌ Wave 0 | ⬜ pending |
| DRAFT-04 | C | 2 | Drafts saved to `data/runs/<slug>/drafts/v0N.md` | unit | `pytest tests/test_copywriter.py::test_writes_draft_files -x` | ❌ Wave 0 | ⬜ pending |
| CRIT-01 | D | 3 | Critic scores 5 dimensions [0..1] | unit | `pytest tests/test_critic.py::test_emits_5_scores -x` | ❌ Wave 0 | ⬜ pending |
| CRIT-02 | D | 3 | voice_match LLM returns score+rationale (sem embeddings) | unit | `pytest tests/test_critic.py::test_voice_match_score_and_rationale -x` | ❌ Wave 0 | ⬜ pending |
| CRIT-03 | D | 3 | hook_strength LLM judges first 2 lines | unit | `pytest tests/test_critic.py::test_hook_strength_uses_first_2_lines -x` | ❌ Wave 0 | ⬜ pending |
| CRIT-04 (gate) | D | 3 | anti_pattern_pass blocks; outras dims so informativos | unit | `pytest tests/test_critic.py::test_only_anti_pattern_blocks -x` | ❌ Wave 0 | ⬜ pending |
| CRIT-04 (parser) | D | 3 | anti_pattern parser extrai hooks/vocab/structures de templates/anti_patterns.md | unit (no LLM) | `pytest tests/test_anti_patterns.py -x` | ❌ Wave 0 | ⬜ pending |
| CRIT-05 | D | 3 | Output `scores/v0N.json` com breakdown + edit_notes | unit | `pytest tests/test_critic.py::test_writes_scores_json -x` | ❌ Wave 0 | ⬜ pending |
| REFI-01 | D | 3 | Rewriter le draft + scores + edit_notes | unit | `pytest tests/test_rewriter.py::test_consumes_edit_notes -x` | ❌ Wave 0 | ⬜ pending |
| REFI-02 | D | 3 | Max 3 iteracoes enforced (status: rejected_final apos 3 sem passar) | unit | `pytest tests/test_rewriter.py::test_stops_at_3_iterations -x` | ❌ Wave 0 | ⬜ pending |
| REFI-03 | D | 3 | Loop termina em anti_pattern_pass=true E !needs_revision | unit | `pytest tests/test_rewriter.py::test_loop_termination_conditions -x` | ❌ Wave 0 | ⬜ pending |
| PRES-01 | E | 4 | Ranqueia drafts por predicted_engagement, desempate voice_match | unit | `pytest tests/test_presenter.py::test_ranks_by_predicted_engagement -x` | ❌ Wave 0 | ⬜ pending |
| PRES-02 | E | 4 | Output PT-BR markdown com top 3 + breakdown + rationale | unit | `pytest tests/test_presenter.py::test_writes_presented_md -x` | ❌ Wave 0 | ⬜ pending |
| (cross-cutting) | E | 4 | Defer flow: strategist defers → copywriter exit 5 | integration | `pytest tests/test_pipeline_e2e.py::test_defer_flow_propagates -x` | ❌ Wave 0 | ⬜ pending |
| (smoke E2E real) | E | 4 | Full pipeline contra API real (1 happy path) | integration `@pytest.mark.live` | `pytest tests/test_pipeline_e2e.py -m live -x` | ❌ Wave 0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

Wave 0 = infra/scaffolding antes de qualquer task de feature poder rodar verificada.

- [ ] `requirements.txt` — bump `anthropic>=0.95.0` (de 0.34.2 atual; precisa pra `messages.parse()` constrained decoding)
- [ ] `requirements.txt` — adicionar `python-frontmatter>=1.1.0` (parsing YAML frontmatter dos drafts)
- [ ] `tests/conftest.py` — ADD fixture `mock_anthropic_client` (monkeypatch `anthropic.Anthropic`) + helper `_load_fixture(stage, scenario)` que le `tests/fixtures/llm_responses/<stage>_<scenario>.json`
- [ ] `tests/fixtures/llm_responses/` — diretorio com stub JSON files matching SDK shape (Message + usage com cache_read_input_tokens)
- [ ] `tests/test_llm_client.py` — cobre `cached_message` wiring, cache_control placement (3 blocos), retry/timeout behavior
- [ ] `tests/test_manifest.py` — cobre `run.json` atomic update + copia `data/runs/latest/`
- [ ] `tests/test_anti_patterns.py` — cobre regex parser (CRIT-04, pure unit sem LLM)
- [ ] `tests/test_strategist.py` — stubs pra STRAT-01..04 (importorskip no module ainda nao escrito)
- [ ] `tests/test_copywriter.py` — stubs pra DRAFT-01..04
- [ ] `tests/test_critic.py` — stubs pra CRIT-01..05 (LLM-mediated bits)
- [ ] `tests/test_rewriter.py` — stubs pra REFI-01..03
- [ ] `tests/test_presenter.py` — stubs pra PRES-01..02
- [ ] `tests/test_pipeline_e2e.py` — integration smoke (defer flow + happy path); `@pytest.mark.live` pro real API
- [ ] `tests/fixtures/situacao_minimal.json` — situacao.json sintetico minimo pra strategist tests
- [ ] `tests/fixtures/strategy_minimal.md` — strategy.md sintetico minimo pra copywriter tests
- [ ] `tests/fixtures/draft_minimal.md` — draft.md sintetico minimo pra critic/rewriter tests

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Voice match qualitativo do output do critic faz sentido pra Matheus | CRIT-02 | LLM critic e SCORE INFORMATIVO; calibracao real fica P6. Sem ground truth em v1 alem do julgamento humano. | Rodar smoke `-m live` em 1 run real, ler 3 drafts presented + scores breakdown, confirmar se voice_match score bate com gut feeling. Anotar discrepancias pra acumular pra calibracao P6. |
| Strategist defer rationale faz sentido | STRAT-02 | Decisao de NAO postar e charter-driven (PROJECT.md). Sem teste objetivo. | Rodar strategist em situacao.json com window_status=JANELA_FECHADA, ler strategy.md, confirmar se "Por que NAO postar" e defensavel. |
| Drafts gerados soam como Matheus no overall | (cross-cutting) | Voice match e o ponto inteiro do agente. Test automatizado checa estrutura, nao voz. | Smoke `-m live`, ler top 3 drafts, confirmar reconhecimento em 5s ("dele vs nao dele"). Anotar drift se houver. |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s (mock suite target)
- [ ] `nyquist_compliant: true` set in frontmatter (after Wave 0 done)

**Approval:** pending — sera marcado approved apos Wave 0 commit + 1 wave verde.
