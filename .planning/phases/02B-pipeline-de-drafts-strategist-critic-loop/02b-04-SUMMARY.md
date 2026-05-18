---
phase: 02B-pipeline-de-drafts-strategist-critic-loop
plan: 04
subsystem: critic-rewriter
tags: [llm-stage, critic, rewriter, anti-patterns, regex-gate, pydantic-schema, messages-parse, bounded-loop, max-iterations, rejected-final, tdd]
dependency_graph:
  requires:
    - "02B-01 foundation: app/llm/client.py:cached_message (3 cache_control blocks + schema branch via messages.parse)"
    - "02B-01 foundation: app/runs/manifest.py:read_manifest + update_stage_status + copy_to_latest"
    - "02B-01 foundation: app/scrapers/atomic.py:write_json_atomic"
    - "02B-01 foundation: tests/conftest.py:mock_anthropic_client + set_next_queue + _dict_to_namespace"
    - "02B-02 strategist: data/runs/<slug>/run.json (stages.critic/rewriter='pending' inputs)"
    - "02B-03 copywriter: data/runs/<slug>/drafts/v0N.md (input contract para critic)"
  provides:
    - "app/critic/anti_patterns.py — load_anti_patterns + check_anti_patterns (regex parser de 3 secoes do MD canonico, T-2b-19 mitigation)"
    - "app/critic/schema.py — Pydantic CriticOutput (DimensionScore + AntiPatternBreakdown), constraints score in [0,1]"
    - "app/critic/critic.py — score_draft (regex AND llm_struct hybrid) + write_score (atomic) + ScoreReport"
    - "app/critic/__main__.py — CLI thin (defer guard + score-all-drafts + manifest.stages.critic + copy_to_latest)"
    - "app/rewriter/rewriter.py — rewrite_draft (single LLM call consumindo edit_notes) + _compute_next_id (v01 -> v01-r1) + defensive ValueError em iter>=3"
    - "app/rewriter/loop.py — rewrite_until_pass (MAX_ITERATIONS=3 hard cap) + _should_continue conjunction"
    - "app/rewriter/__main__.py — CLI thin (defer guard + per-draft loop + manifest.stages.rewriter + copy_to_latest)"
    - "prompts/critic.md — 5-trait charter + rubric 5 dimensoes + JSON output spec"
    - "prompts/rewriter.md — 5-trait charter focada em executar edit_notes"
    - "4 fixtures novos (rewriter_fixed/attempt_2/attempt_3 + critic_pass_after_rewrite) + conftest._dict_to_namespace recursive helper"
    - "62 tests cobrindo CRIT-01..05 + REFI-01..03 + Pitfall 3 invariant"
  affects:
    - "Plan 02B-05 (presenter) le scores/v0N.json + status=='scored' filter pra exibir top 3 drafts que passaram"
    - "Pipeline E2E (Plan 05) precisa de critic+rewriter mock-able via mock_anthropic_client (provado nos 11 CLI e2e tests deste plan)"
tech_stack:
  added:
    - "Nenhuma dep nova; reusa pydantic-2.x (ja em pyproject por anthropic), anthropic-0.102.0, python-frontmatter-1.2.0 (Plan 02B-01)"
  patterns:
    - "Hybrid anti-pattern gate (D-2b-05): regex_hooks AND regex_vocab AND llm_struct_pass = final_anti_pattern_pass. So anti_pattern bloqueia (CRIT-04); 4 dims sao informativas em v1"
    - "messages.parse(output_format=CriticOutput) branch via cached_message(schema=...) — caller recebe Pydantic instance + usage dict"
    - "_compute_next_id regex (v\\d+)(-r\\d+)? -> append/increment -rN suffix (deterministico, idempotente)"
    - "REFI-03 conjunction: _should_continue retorna NOT (anti_pattern_pass AND not needs_revision). Loop continua ate AMBAS terminem True/False (fail-safe se LLM diz needs_revision=true mesmo com anti_pattern_pass=true — Pitfall 3 belt+suspenders)"
    - "MAX_ITERATIONS=3 hard cap: apos 3 iters falhando, rewrite_until_pass faz `replace(current_score, status='rejected_final')` e overwrite scores/v0N-r3.json. NUNCA gera v0N-r4.md (Pitfall 3 invariant testado duplamente: loop test_loop_does_not_create_v01_r4 + boundary test_rewrite_draft_caps_iteration_at_3 ValueError)"
    - "_load_pairs regex ^v\\d+\\.md$ no rewriter __main__ filtra apenas ORIGINAL drafts (ignora v0N-rM ja em disco) -> reruns sao idempotentes"
    - "_dict_to_namespace recursive em conftest emula attribute access em parsed_output (parsed.anti_pattern_breakdown.llm_struct_pass) sem forcar tests importarem Pydantic class direto"
    - "edit_notes merge: regex-driven notes (se regex falhou) + LLM's edit_notes -> tuple final consumido pelo rewriter user_prompt"
key_files:
  created:
    - "app/critic/__init__.py"
    - "app/critic/anti_patterns.py"
    - "app/critic/schema.py"
    - "app/critic/critic.py"
    - "app/critic/__main__.py"
    - "app/rewriter/__init__.py"
    - "app/rewriter/rewriter.py"
    - "app/rewriter/loop.py"
    - "app/rewriter/__main__.py"
    - "prompts/critic.md"
    - "prompts/rewriter.md"
    - "tests/fixtures/anti_patterns_minimal.md"
    - "tests/fixtures/llm_responses/rewriter_attempt_2.json"
    - "tests/fixtures/llm_responses/rewriter_attempt_3.json"
    - "tests/fixtures/llm_responses/critic_pass_after_rewrite.json"
  modified:
    - "tests/test_anti_patterns.py — Wave 0 stub substituido por 10 tests (loaders + regex hits/misses + structures section)"
    - "tests/test_critic.py — Wave 0 stub substituido por 22 tests (schema + score_draft hybrid + CLI e2e)"
    - "tests/test_rewriter.py — Wave 0 stub substituido por 30 tests (compute_next_id + rewrite_draft + rewrite_until_pass loop + 11 CLI e2e)"
    - "tests/conftest.py — _dict_to_namespace recursive helper adicionado (parsed_output attribute access para messages.parse fixtures)"
decisions:
  - "_should_continue formula como NOT (anti_pattern_pass AND not needs_revision): defesa-em-profundidade vs simply `not anti_pattern_pass`. Se LLM emitir needs_revision=true mesmo com anti_pattern_pass=true (ex: voice_match abaixo do threshold em v1, embora informativo), o loop ainda itera pra honrar o sinal do critico — robusto contra ambiguidade do scoring informativo"
  - "MAX_ITERATIONS=3 testado em DOIS niveis: (1) loop.rewrite_until_pass returns rejected_final apos 3 iters; (2) rewriter.rewrite_draft raises ValueError defensivo se chamado com iter>=3 direto (belt+suspenders boundary). Pitfall 3 invariant test_loop_does_not_create_v01_r4 fecha o ciclo"
  - "rewriter __main__ _load_pairs usa regex ^v\\d+\\.md$ pra filtrar apenas drafts ORIGINAIS (iteration=0). Se rerun encontrar v0N-rM ja em disco, ignorados — idempotencia preservada. Rewrites geram novos v0N-rM via rewrite_until_pass que sempre consome v0N (original) como entrada"
  - "rejected_final overwrite: apos 3-iter exhaustion, replace(current_score, status='rejected_final') + write_score sobre scores/v0N-r3.json (mesmo path). Presenter no Plan 05 vai filtrar status=='scored' pra exibir top 3 -> drafts rejeitados NAO aparecem no preview, mas ficam em disco pra inspecao manual"
  - "_dict_to_namespace recursive helper em conftest: necessario pra parsed.anti_pattern_breakdown.llm_struct_pass funcionar em SimpleNamespace (igual a Pydantic real). Acompanha _dimension_to_dict no critic.py que aceita ambos (model_dump vs attr access) — code path unico em prod, dois shims em tests"
  - "messages.parse path no cached_message returna (parsed_output, usage) — diferente do branch text. Critic foi o primeiro consumer; rewriter usa o branch text padrao (frontmatter.loads pra parsear o markdown emitido)"
  - "11 CLI tests do rewriter compartilham helper _seed_run_with_drafts_and_scores(failing_draft_ids=[...]) que parametriza quais drafts falham. Failing drafts recebem anti_pattern_pass=False + needs_revision=True + edit_notes=[...]; passing recebem o oposto. Isso permite mesmo helper cobrir os 11 cenarios (3-failing happy, 0-failing skip, 1-failing exhaustion, defer-guard, etc.)"
  - "Continuacao deste plan: executor anterior desconectou apos T4 (commit 840749b). app/rewriter/__main__.py existia untracked com 340 linhas + 19 tests no test_rewriter.py (loop/rewriter unit), mas T5 estava sem commit. Esta sessao finalizou T5 adicionando os 11 CLI e2e tests, commit 5363613, e SUMMARY"
metrics:
  duration_minutes: 95  # T1+T2+T3+T4+T5 estimado (T1-T4 ja commited; T5 finalizado nesta sessao)
  completed_date: 2026-05-18
  tasks_completed: 5
  commits: 5  # 959b66e, c9fcf31, 43aefa1, 840749b, 5363613
  tests_added: 62  # 10 anti_patterns + 22 critic + 30 rewriter (19 unit + 11 CLI)
  files_created: 15
  files_modified: 4
---

# Phase 02B Plan 04: Critic + Rewriter Summary

**One-liner:** Critic stage com hybrid anti-pattern gate (regex hooks/vocab AND llm_struct via messages.parse(CriticOutput)) emitindo scores/v0N.json em 5 dimensoes; Rewriter loop com hard cap MAX_ITERATIONS=3 (Pitfall 3 invariant testado em 2 niveis) marcando status='rejected_final' apos exhaustao; 8 REQs cobertos (CRIT-01..05 + REFI-01..03) em 62 tests verdes.

## Performance

- **Duration:** ~95 min total (5 tasks; T5 finalizado em continuacao de sessao)
- **Started:** 2026-05-18 (T1)
- **Completed:** 2026-05-18 (T5 commit 5363613)
- **Tasks:** 5 (T1: anti_patterns parser; T2: schema+score_draft; T3: critic CLI; T4: rewriter loop; T5: rewriter CLI)
- **Files modified:** 19 (15 created + 4 modified)

## Accomplishments

- **CRIT-01..05 implementados:** 5 dimensoes por draft (anti_pattern_pass bloqueante + voice_match/hook_strength/specificity/predicted_engagement informativos); messages.parse(output_format=CriticOutput) garante JSON valido; scores/v0N.json com breakdown + edit_notes.
- **REFI-01..03 implementados:** rewrite_draft consome edit_notes + parent body verbatim; rewrite_until_pass itera ate convergencia ou MAX_ITERATIONS=3; Pitfall 3 invariant verificado em 2 niveis (loop.test_loop_does_not_create_v01_r4 + rewriter.test_rewrite_draft_caps_iteration_at_3 ValueError).
- **D-2b-05 hybrid gate:** anti_pattern_pass = regex_hooks AND regex_vocab AND llm_struct_pass. Regex bloqueia mesmo quando LLM diz pass (test_score_draft_anti_pattern_pass_regex_blocks_even_when_llm_passes).
- **D-2b-09 + D-2b-10:** copy_to_latest funcional + defer guard exits 5 nos 2 CLIs (critic + rewriter).
- **62 tests verdes:** 10 anti_patterns + 22 critic (schema+score_draft+CLI) + 30 rewriter (compute_next_id+rewrite_draft+loop+CLI).
- **270 tests total (mock suite)**, era 259 antes do T5; +11 CLI e2e tests sem regressao em plans 1-3.

## Task Commits

Each task committed atomically:

1. **Task 1: anti_patterns parser + regex checker** — `959b66e` (feat)
   - app/critic/anti_patterns.py: load_anti_patterns(Path) parsea 3 secoes do MD canonico (## Hooks proibidos / ## Estruturas proibidas / ## Vocabulario saturado). check_anti_patterns(text, ap) retorna {regex_hooks_pass, regex_vocab_pass} via unidecode + re.match.
   - tests/fixtures/anti_patterns_minimal.md (controlled fixture)
   - 10 tests cobrindo CRIT-04 regex half + T-2b-19 (malformed MD raises ValueError).

2. **Task 2: Critic schema + score_draft + write_score** — `c9fcf31` (feat)
   - app/critic/schema.py: Pydantic DimensionScore (score in [0,1]) + AntiPatternBreakdown + CriticOutput.
   - app/critic/critic.py: ScoreReport frozen dataclass + score_draft (hybrid regex+LLM) + write_score (atomic).
   - prompts/critic.md: 5-trait charter + rubric.
   - tests/conftest.py: _dict_to_namespace recursive helper (parsed_output attribute access).
   - 12 tests adicionados (5 schema + 7 score_draft) cobrindo CRIT-01..05.

3. **Task 3: Critic CLI __main__** — `43aefa1` (feat)
   - app/critic/__main__.py: argparse (4 flags) + _validate_path_argument (T-2b-04) + 4 refusal checks (run_dir_missing | strategist_deferred | no_drafts | situacao_missing -> exit 5) + per-draft score_draft+write_score loop + update_stage_status + copy_to_latest.
   - 10 e2e tests adicionados em tests/test_critic.py: happy path 5 drafts, manifest.stages.critic contract, D-2b-09 copy_to_latest, D-2b-10 defer, 3 refusal paths, llm_failure -> exit 1, argparse -> exit 2.

4. **Task 4: Rewriter loop + rewrite_draft + 4 fixtures** — `840749b` (feat)
   - app/rewriter/rewriter.py: rewrite_draft (1 LLM call consumindo score.edit_notes) + _compute_next_id (v01 -> v01-r1) + defensive ValueError em iter>=3.
   - app/rewriter/loop.py: MAX_ITERATIONS=3 + _should_continue conjunction + rewrite_until_pass com REFI-03 fast path + 3-iter exhaustion overwrite com status='rejected_final'.
   - prompts/rewriter.md: 5-trait charter focada em executar edit_notes literalmente.
   - 4 fixtures: rewriter_fixed.json, rewriter_attempt_2.json, rewriter_attempt_3.json, critic_pass_after_rewrite.json.
   - 19 tests em tests/test_rewriter.py: 3 _compute_next_id + 7 rewrite_draft + 9 rewrite_until_pass loop (incluindo Pitfall 3 invariant).

5. **Task 5: Rewriter CLI __main__ + 11 e2e tests** — `5363613` (feat) [esta sessao]
   - app/rewriter/__main__.py: argparse + 4 refusal checks (run_dir_missing | strategist_deferred | no_scores | situacao_missing -> exit 5) + _load_pairs (filtra ORIGINAL drafts via regex ^v\d+\.md$) + per-(draft, score) rewrite_until_pass loop + update_stage_status(rewritten_count, rejected_final_count, iterations_done) + copy_to_latest.
   - 11 CLI e2e tests adicionados em tests/test_rewriter.py: happy path (3/5 needing revision), passing-skip, manifest contract, 3-iter rejected_final, latest copy, defer guard, no_scores, run_dir_missing, llm_failure -> exit 1, argparse -> exit 2, print_json summary.
   - Helper _seed_run_with_drafts_and_scores(failing_draft_ids=[...]) parametriza scenarios.

## Files Created/Modified

### Created

- `app/critic/__init__.py` - Package marker
- `app/critic/anti_patterns.py` - Regex parser de templates/anti_patterns.md
- `app/critic/schema.py` - Pydantic CriticOutput pra messages.parse output_format
- `app/critic/critic.py` - score_draft (hybrid regex+LLM) + ScoreReport + write_score
- `app/critic/__main__.py` - Critic CLI (defer guard + 5-draft scoring + manifest)
- `app/rewriter/__init__.py` - Package marker
- `app/rewriter/rewriter.py` - rewrite_draft (1 LLM call) + _compute_next_id
- `app/rewriter/loop.py` - rewrite_until_pass (MAX_ITERATIONS=3) + _should_continue
- `app/rewriter/__main__.py` - Rewriter CLI (defer guard + per-draft loop + manifest)
- `prompts/critic.md` - 5-trait charter + 5-dimension rubric + JSON output spec
- `prompts/rewriter.md` - 5-trait charter + edit_notes execution focus
- `tests/fixtures/anti_patterns_minimal.md` - Controlled fixture pra anti_patterns parser tests
- `tests/fixtures/llm_responses/rewriter_attempt_2.json` - Iter 2 (still failing) fixture
- `tests/fixtures/llm_responses/rewriter_attempt_3.json` - Iter 3 (still failing) fixture
- `tests/fixtures/llm_responses/critic_pass_after_rewrite.json` - Critic verdict after rewrite passes

### Modified

- `tests/test_anti_patterns.py` - Wave 0 stub -> 10 tests reais
- `tests/test_critic.py` - Wave 0 stub -> 22 tests (schema + score_draft + CLI e2e)
- `tests/test_rewriter.py` - Wave 0 stub -> 30 tests (helpers + rewrite_draft + loop + CLI e2e)
- `tests/conftest.py` - _dict_to_namespace recursive helper (parsed_output namespace shim)

## Verification

- **Plan 04 suite:** `python -m pytest tests/test_anti_patterns.py tests/test_critic.py tests/test_rewriter.py -x -q` -> **62 passed**.
- **Full mock suite:** `python -m pytest tests/ -m "not live"` -> **270 passed, 2 skipped, 8 deselected** in 9.45s. Baseline antes do T5: 259 passed. Delta: +11 CLI tests do T5 sem regressao em plans 1-3.
- **CLI help:** `python -m app.rewriter --help` -> usage com 4 flags (--run, --situacao, --output-root, --anti-patterns) documentados.
- **Pitfall 3 invariant verificado em 2 niveis:**
  - Loop nivel: `test_loop_does_not_create_v01_r4` apos 3 iters falhando, `not (run_dir / "drafts" / "v01-r4.md").exists()` PASSA.
  - Boundary nivel: `test_rewrite_draft_caps_iteration_at_3` chama rewrite_draft com iter=3 e PASSA assertindo `pytest.raises(ValueError, match="iteration limit")`.
- **Status rejected_final:** `test_loop_runs_3_iterations_and_marks_rejected_final` verifica que scores/v01-r3.json em disco tem `"status": "rejected_final"` (overwrite atomic do final score).
- **VALIDATION.md REQs:** 8/8 cobertos com tests dedicados — CRIT-01..05 + REFI-01..03.

### REQ Coverage Map

| REQ | Test(s) | Status |
|-----|---------|--------|
| CRIT-01 (5 dims emitidas) | test_critic_output_validates_score_range + test_critic_output_round_trips + test_score_draft_returns_5_dimensions + test_score_draft_calls_llm_with_schema | green |
| CRIT-02 (voice_match LLM-based) | test_score_draft_voice_match_score_and_rationale + test_score_draft_passes_top_k_in_few_shot_block | green |
| CRIT-03 (hook_strength first 2 lines) | test_score_draft_hook_strength_uses_first_2_lines | green |
| CRIT-04 (only anti_pattern blocks; D-2b-05 hybrid) | test_score_draft_anti_pattern_pass_combines_regex_and_llm_pass + test_score_draft_anti_pattern_pass_regex_blocks_even_when_llm_passes + test_score_draft_only_anti_pattern_blocks | green |
| CRIT-05 (scores/v0N.json with breakdown + edit_notes) | test_score_draft_writes_scores_json + test_score_draft_emits_edit_notes_when_needs_revision + test_main_scores_all_drafts_in_run_dir + test_main_updates_run_json_stages_critic | green |
| REFI-01 (rewrite_draft uses edit_notes + parent body) | test_rewrite_draft_passes_edit_notes_in_user_prompt + test_rewrite_draft_passes_original_draft_body_in_user_prompt + test_rewrite_draft_uses_charter_in_system_prompt | green |
| REFI-02 (MAX_ITERATIONS=3 hard cap) | test_max_iterations_constant_is_3 + test_rewrite_draft_caps_iteration_at_3 + test_loop_runs_3_iterations_and_marks_rejected_final + test_loop_does_not_create_v01_r4 + test_main_marks_drafts_rejected_final_after_3_iters | green |
| REFI-03 (loop terminates on anti_pattern_pass AND not needs_revision) | test_should_continue_passes_when_anti_ok_and_no_revision_needed + test_should_continue_continues_when_anti_ok_but_revision_needed + test_loop_terminates_on_first_pass + test_loop_writes_v01_r1_when_first_iter_passes + test_loop_terminates_on_second_iter_pass | green |
| D-2b-09 copy_to_latest | test_main_copies_run_dir_to_latest_after_success (critic + rewriter) | green |
| D-2b-10 defer guard | test_main_exits_5_when_run_json_status_is_deferred (critic + rewriter) | green |
| Pitfall 3 invariant (no v0N-r4 ever) | test_loop_does_not_create_v01_r4 + test_rewrite_draft_caps_iteration_at_3 | green |

## Decisions Made

Listed in frontmatter `decisions` — destaques:

- **_should_continue conjunction (REFI-03)** formulada como `NOT (anti_pattern_pass AND not needs_revision)` (belt+suspenders): mesmo se LLM emitir needs_revision=true com anti_pattern_pass=true (voice_match informativo abaixo do threshold), o loop honra o sinal e itera.
- **MAX_ITERATIONS=3 enforcement em 2 niveis:** loop control + boundary check defensivo em rewrite_draft (ValueError se iter>=3).
- **_load_pairs filtra ORIGINAIS only** (regex ^v\d+\.md$): idempotencia em reruns; rewrites em disco sao ignorados como input.
- **rejected_final overwrite atomico:** apos 3 iters, replace(score, status='rejected_final') + write_score sobre scores/v0N-r3.json. Presenter no Plan 05 vai filtrar status=='scored'.
- **_dict_to_namespace recursive helper** em conftest pra parsed_output attribute access (parsed.anti_pattern_breakdown.llm_struct_pass igual Pydantic real).
- **11 CLI tests via helper parametrizado** _seed_run_with_drafts_and_scores(failing_draft_ids=[...]) cobre 11 cenarios usando o mesmo seed.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] print_json multi-line JSON parsing no test_main_print_json_summarizes_outcome**
- **Found during:** Task 5 (CLI e2e tests, primeira execucao do test do print_json)
- **Issue:** `print_json` emite JSON com `indent=2` (multi-linha). Test inicial usava `out.strip().splitlines()[-1]` que pegava so a ultima linha `}` -> JSONDecodeError "Expecting value".
- **Fix:** Trocado por `json.loads(out)` direto — o output inteiro do capsys e UM payload JSON valido com indent.
- **Files modified:** tests/test_rewriter.py (test_main_print_json_summarizes_outcome)
- **Verification:** test passa apos fix; outros 10 CLI tests do T5 nao usavam multiline parsing.
- **Committed in:** 5363613 (T5 commit; ja com fix aplicado)
- **Rationale para nao ser arquitetural:** Bug de teste puro (Rule 1); nao introduz nova decisao no produto.

### Architectural Changes

None. Plan executado conforme escrito; todas as deviations sao Rule 1 (test-only).

### Authentication Gates

Nenhum gate runtime — todos os tests usam `mock_anthropic_client` fixture (que ja seta `ANTHROPIC_API_KEY=test-key` per Plan 02B-02 deviation).

### Continuation Note

Executor anterior desconectou apos T4 (commit `840749b`). Estado encontrado nesta sessao:
- Commits T1-T4 ja em disco (`959b66e`, `c9fcf31`, `43aefa1`, `840749b`).
- `app/rewriter/__main__.py` existia untracked com 340 linhas (implementacao completa de T5).
- `tests/test_rewriter.py` continha 19 tests (loop + rewriter unit), MAS faltavam os 11 CLI e2e tests do T5.
- SUMMARY.md ainda nao existia.

Esta sessao finalizou T5: adicionou os 11 CLI tests, commitou T5 (`5363613`), criou este SUMMARY, advance state, atualizou ROADMAP.

## Threat Surface Scan

Nenhuma nova superficie fora do `<threat_model>` do plano. Verificacao:

- **T-2b-04 (path traversal):** `_validate_path_argument` aplicado em critic CLI (4 paths) + rewriter CLI (4 paths). Copy verbatim de PATTERNS S4.
- **T-2b-05 (cost runaway via loop):** MAX_ITERATIONS=3 hard cap + defensive ValueError em rewrite_draft em iter>=3. Tested em 2 niveis (loop + boundary).
- **T-2b-17 (LLM emits invalid JSON despite messages.parse):** Pydantic ValidationError propagaria; caller CLI catch APIStatusError/APIConnectionError/RateLimitError -> exit 1 + manifest=failed. (ValidationError nao testado explicitamente — fixtures sao bem-formados; aceitavel em v1 single-user CLI.)
- **T-2b-18 (LLM omits required edit_notes):** Schema requer `edit_notes: list[str]`; vazia aceita como "no specific notes" (rewriter fallback to general improvement, embora rewriter so e chamado se needs_revision=True).
- **T-2b-19 (anti_patterns.md edit breaks parser):** anti_patterns parser raise ValueError com mensagem acionavel se faltar uma das 3 secoes. Testado em tests/test_anti_patterns.py.

## Known Stubs

None. Critic + rewriter sao stages funcionais; data/runs/<slug>/scores/v0N.json + drafts/v0N-rM.md sao saidas reais.

`test_pipeline_e2e.py` ainda em stub (importorskip Plan 05) — esperado, e deliverable do proximo plan.

## Self-Check

Created files verified (todos existem em disco):
- FOUND: app/critic/__init__.py
- FOUND: app/critic/anti_patterns.py
- FOUND: app/critic/schema.py
- FOUND: app/critic/critic.py
- FOUND: app/critic/__main__.py
- FOUND: app/rewriter/__init__.py
- FOUND: app/rewriter/rewriter.py
- FOUND: app/rewriter/loop.py
- FOUND: app/rewriter/__main__.py
- FOUND: prompts/critic.md
- FOUND: prompts/rewriter.md
- FOUND: tests/fixtures/anti_patterns_minimal.md
- FOUND: tests/fixtures/llm_responses/rewriter_fixed.json
- FOUND: tests/fixtures/llm_responses/rewriter_attempt_2.json
- FOUND: tests/fixtures/llm_responses/rewriter_attempt_3.json
- FOUND: tests/fixtures/llm_responses/critic_pass_after_rewrite.json

Commits verified em git log:
- FOUND: 959b66e (T1 anti_patterns parser + 10 tests)
- FOUND: c9fcf31 (T2 critic schema + score_draft + 12 tests)
- FOUND: 43aefa1 (T3 critic CLI + 10 e2e tests)
- FOUND: 840749b (T4 rewriter loop + 19 tests + 4 fixtures)
- FOUND: 5363613 (T5 rewriter CLI + 11 e2e tests)

Pitfall 3 invariant verificado:
- FOUND: test_loop_does_not_create_v01_r4 (loop nivel)
- FOUND: test_rewrite_draft_caps_iteration_at_3 (boundary nivel)
- VERIFIED: nenhum v0N-r4.md gerado em qualquer tmp_path durante test run (62 tests verdes).

## Next Phase Readiness

- **Plan 05 (presenter + pipeline E2E)** ready to start. Inputs:
  - data/runs/latest/drafts/v0N.md (originais; do Plan 03)
  - data/runs/latest/drafts/v0N-rM.md (rewrites; deste plan)
  - data/runs/latest/scores/v0N.json + scores/v0N-rM.json (deste plan)
  - manifest.stages.critic.scored_count + manifest.stages.rewriter.rewritten_count (deste plan)
- **Presenter precisa:** filtrar drafts com anti_pattern_pass=True E status=='scored' (excluir rejected_final), ordenar por sum dos 4 scores informativos, exibir top 3.
- **Pipeline E2E test:** importorskip pode ser removido — todos os stages do pipeline (strategist + copywriter + critic + rewriter) sao agora callable + mock-able via mock_anthropic_client.

## Self-Check: PASSED
