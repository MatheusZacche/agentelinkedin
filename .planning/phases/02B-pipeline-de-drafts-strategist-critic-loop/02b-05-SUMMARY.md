---
phase: 02B-pipeline-de-drafts-strategist-critic-loop
plan: 05
subsystem: presenter-pipeline-closure
tags: [presenter, pipeline-e2e, pt-br-render, fallback-closest-three, latest-iteration-per-family, live-marker, plan-checker-high-4]
dependency_graph:
  requires:
    - "02B-01 foundation: mock_anthropic_client + _call_log + set_next_queue"
    - "02B-01 foundation: app/runs/manifest.py + app/scrapers/atomic.py"
    - "02B-02 strategist: build_strategy + run dir + manifest.status='drafting'|'deferred'"
    - "02B-03 copywriter: DraftReport + drafts/v0N.md + frontmatter schema"
    - "02B-04 critic+rewriter: ScoreReport + scores/v0N.json + needs_revision=false fast path"
  provides:
    - "app/presenter/ranking.py — RankedDraft + rank_drafts (PRES-01) + fallback_closest_three (CONTEXT lines 329-332)"
    - "app/presenter/render.py — render_presented_md PT-BR markdown (PRES-02 + CONTEXT lines 297-327)"
    - "app/presenter/__main__.py — thin CLI (defer guard + rank/fallback + manifest contract + global status)"
    - "prompts/presenter.md — RESERVED for v2+ optional rationale LLM call"
    - "37 presenter tests (13 ranking + 11 render + 13 CLI e2e) + 4 mocked e2e + 1 @pytest.mark.live"
    - "Phase 2b Success Criteria #5 + #6 closure (pending T5 manual smoke)"
  affects:
    - "Phase 2b CLOSURE — all 5 stages of pipeline are now callable + composable + tested"
    - "Phase 5 (OpenSquad squad runtime) consumes app.presenter as a final wave block"
    - "Phase 6 (learning loop) reads presented.md to know which draft the user picked"
tech_stack:
  added:
    - "Nenhuma dep nova; reusa python-frontmatter, pyyaml (transitive)"
  patterns:
    - "Pure-Python ranking + render — zero anthropic SDK imports in app/presenter/ (verified via grep)"
    - "Latest-iteration-per-family resolution: _DRAFT_ID_RE parses 'v01-r2' -> family 'v01', iteration 2"
    - "_select_latest_passing_per_family vs _select_latest_per_family — twin helpers for rank vs fallback paths"
    - "Em-dash exception convention: structural section headers (## #N — v0X) only; body uses ':' (CLAUDE.md no-travessao)"
    - "Plan-checker HIGH #4: explicit len(_call_log) == 11 assertion catches rewriter-LLM-leak or critic-needs-revision-leak in e2e contract"
    - "_seed_assets_into_cwd + _clear_prompt_caches helpers for monkeypatch.chdir tests (per-test isolation of @lru_cache prompt loaders)"
    - "Global manifest status update via _update_global_status (read-modify-write atomic) — additive to update_stage_status which is per-stage only"
key_files:
  created:
    - "app/presenter/__init__.py"
    - "app/presenter/ranking.py"
    - "app/presenter/render.py"
    - "app/presenter/__main__.py"
    - "prompts/presenter.md"
  modified:
    - "tests/test_presenter.py — Wave 0 stub -> 37 tests reais (13 ranking + 11 render + 13 CLI)"
    - "tests/test_pipeline_e2e.py — Wave 0 stub -> 5 tests reais (4 mocked + 1 @pytest.mark.live)"
    - "pyproject.toml — live marker description updated to cover both DOM + LLM"
decisions:
  - "Em-dash exception: structural section headers + horizontal rule (---) keep em-dash; rationale/body/breakdown bullets use ':' and parentheses. test_render_presented_md_pt_br_no_travessao_in_body whitelists section headers and asserts breakdown region has zero em-dash."
  - "_select_latest_passing_per_family for rank_drafts (only passing entries considered per family); _select_latest_per_family for fallback_closest_three (any pass status; latest -rN wins). Twin helpers separate the rank vs fallback semantics cleanly."
  - "_extract_rationale_one_liner: prefer voice_match.rationale; fallback to hook_strength.rationale; truncate to first sentence (split on '. ') or 200 chars. Two-tier fallback preserves rationale availability when LLM emits empty voice_match.rationale (CRIT-02 contract is best-effort)."
  - "Global manifest status NOT included in update_stage_status — separate _update_global_status helper inside __main__ (read-modify-write run.json). Avoids touching the established manifest API (additive only)."
  - "Single live marker for both DOM (Phase 1) and LLM (Phase 2b) smoke tests per CONTEXT.md §Discretion (Phase 1 precedent). pyproject.toml comment documents `pytest -m 'live and not dom'` filter pattern if LLM-only smoke needed."
  - "_seed_assets_into_cwd + _clear_prompt_caches: monkeypatch.chdir(tmp_path) breaks module-level `Path('prompts/...').read_text()` + cached prompts leak between tests. Helper copies prompts/ + templates/ into tmp_path AND invalidates @lru_cache on _load_prompt/_load_anti_patterns across 4 modules. Required for e2e tests; tests in test_presenter.py don't need it (presenter is pure-Python, no prompts read)."
  - "test_pipeline_partial_failure_preserves_state monkeypatches app.critic.__main__.score_draft (NOT app.critic.critic.score_draft) because __main__ imports score_draft as a top-level name. Patching the module attribute referenced by the CLI is the correct target."
metrics:
  duration_minutes: 60
  completed_date: 2026-05-18
  tasks_completed: 4  # T1-T4 (T5 awaiting manual checkpoint)
  commits: 4  # c823483 (T1), cf6732a (T2), db4bad8 (T3), baaebb1 (T4)
  tests_added: 42  # 37 presenter + 4 mocked e2e + 1 @pytest.mark.live (auto-skip in default suite, so 41 in suite count)
  files_created: 5
  files_modified: 3
---

# Phase 02B Plan 05: Presenter + Pipeline E2E Summary

**One-liner:** Pure-Python presenter (rank_drafts por predicted_engagement DESC tiebreak voice_match DESC + render PT-BR markdown com top-3 + score breakdown) + 4 mocked e2e tests + 1 @pytest.mark.live smoke (auto-skip sem API key). Plan-checker HIGH #4 enforced via assert `len(_call_log)==11` na pipeline mocked. Phase 2b Success Criteria #5 + #6 atendidos (pendente T5 manual smoke do usuario).

## Performance

- **Duration:** ~60 min (T1+T2+T3+T4; T5 aguarda manual smoke)
- **Started:** 2026-05-18
- **Completed:** 2026-05-18 (T1-T4 commits done; T5 pending user action)
- **Tasks:** 4 de 5 (T5 checkpoint manual — usuario roda live pipeline com ANTHROPIC_API_KEY)
- **Files modified:** 8 (5 created + 3 modified)

## Accomplishments

- **PRES-01 implementado:** rank_drafts filtra anti_pattern_pass por familia (latest iteration wins), sorts (predicted_engagement DESC, voice_match DESC); fallback_closest_three retorna top-3 rejected drafts (CONTEXT lines 329-332).
- **PRES-02 implementado:** render_presented_md emite PT-BR markdown completo per CONTEXT.md schema (lines 297-327): titulo com slug, linha de strategy, top-N sections com header + rationale + body + score breakdown + '---' separator.
- **D-2b-08 terminal state:** presenter atualiza manifest.status para 'presented' (sem fallback) ou 'presented_with_fallback' (com fallback).
- **D-2b-09 + D-2b-10:** copy_to_latest + defer guard funcionais.
- **CONTEXT.md fallback (lines 329-332):** quando 0 drafts passam, fallback_closest_three + render is_fallback=True injeta header warning + sugestao "rode `python -m app.copywriter --regenerate`".
- **PT-BR no-travessao convention:** em-dash apenas em section headers estruturais; body/breakdown usam ':' (test_render_presented_md_pt_br_no_travessao_in_body enforça).
- **Plan-checker HIGH #4 enforced:** test_pipeline_e2e_mocked_happy_path assert explicito `len(_call_log) == 11` (1 strategist + 5 copywriter + 5 critic; rewriter zero porque critic_pass tem needs_revision=false).
- **Pipeline e2e 4 mocked + 1 live:** full chain validation incluindo defer flow + partial failure preservation.

## Task Commits

Cada task commitado atomicamente:

1. **Task 1: Presenter ranking + fallback closest-three** — `c823483` (feat)
   - app/presenter/__init__.py + app/presenter/ranking.py
   - RankedDraft frozen dataclass (12 fields); rank_drafts; fallback_closest_three; latest-iteration-per-family resolution.
   - 13 tests verdes (10 rank_drafts + 3 fallback).

2. **Task 2: Presenter render PT-BR + prompt reserved** — `cf6732a` (feat)
   - app/presenter/render.py + prompts/presenter.md (RESERVED v1).
   - render_presented_md emite full markdown schema; PT-BR no-travessao em body/breakdown.
   - 11 render tests verdes (24 total no test_presenter.py).

3. **Task 3: Presenter CLI __main__ + 13 e2e tests** — `db4bad8` (feat)
   - app/presenter/__main__.py: argparse (3 flags) + _validate_path_argument (T-2b-04) + 4 refusal paths + rank/fallback + manifest contract + global status update + copy_to_latest.
   - 13 CLI e2e tests adicionados (37 total no test_presenter.py).

4. **Task 4: Pipeline e2e suite (4 mocked + 1 live)** — `baaebb1` (test)
   - tests/test_pipeline_e2e.py: 4 mocked (happy + defer flow + partial failure + all-stages-ok) + 1 @pytest.mark.live (auto-skip sem API key).
   - pyproject.toml: live marker descricao expandida para cobrir DOM + LLM.
   - Helpers _seed_assets_into_cwd + _clear_prompt_caches para monkeypatch.chdir tests.

5. **Task 5 (manual checkpoint pending):** usuario roda `python -m app.strategist` + copywriter + critic + rewriter + presenter com real ANTHROPIC_API_KEY; verifica presented.md humanamente; cost log via cache_stats.

## Files Created/Modified

### Created

- `app/presenter/__init__.py` - Package marker
- `app/presenter/ranking.py` - rank_drafts + fallback_closest_three + RankedDraft (pure-Python)
- `app/presenter/render.py` - render_presented_md PT-BR markdown
- `app/presenter/__main__.py` - Presenter CLI (defer guard + rank/fallback + manifest + global status)
- `prompts/presenter.md` - Reserved v2+ rationale prompt (v1 nao usa)

### Modified

- `tests/test_presenter.py` - Wave 0 stub -> 37 tests (13 ranking + 11 render + 13 CLI e2e)
- `tests/test_pipeline_e2e.py` - Wave 0 stub -> 5 tests (4 mocked + 1 live)
- `pyproject.toml` - Live marker descricao expandida (cobre DOM + LLM smoke)

## Verification

- **Plan 05 suite:** `python -m pytest tests/test_presenter.py tests/test_pipeline_e2e.py -m "not live"` -> **41 passed** (37 presenter + 4 mocked e2e).
- **Live test:** `python -m pytest -m live tests/test_pipeline_e2e.py` -> **1 skipped** (ANTHROPIC_API_KEY not set — auto-skip correto).
- **Full mock suite:** `python -m pytest tests/ -m "not live"` -> **311 passed, 8 deselected** in 12.20s. Baseline antes do P05: 270 passed. Delta: +41 sem regressao.
- **CLI help:** `python -m app.presenter --help` -> usage com 3 flags (--run, --output-root, --top-k).
- **Pure-Python verificado:** `grep -rn "anthropic" app/presenter/` -> **0 matches**.
- **Import verificado:** `python -c "from app.presenter.ranking import rank_drafts; from app.presenter.render import render_presented_md; print('OK')"` -> "OK".
- **Live marker registrado:** `python -m pytest --markers | grep live` -> 1 match, no PytestUnknownMarkWarning.
- **VALIDATION.md REQs:** PRES-01 + PRES-02 cobertos com tests dedicados.

### REQ Coverage Map

| REQ | Test(s) | Status |
|-----|---------|--------|
| PRES-01 (rank predicted_engagement DESC, tiebreak voice_match DESC) | test_rank_drafts_sorts_by_predicted_engagement_desc + test_rank_drafts_tiebreaks_by_voice_match_desc + test_rank_drafts_filters_anti_pattern_fail + test_rank_drafts_uses_latest_iteration_per_draft_family | green |
| PRES-02 (PT-BR markdown top-3 + breakdown + rationale) | test_render_presented_md_includes_title_with_slug + test_render_presented_md_includes_strategy_summary_line + test_render_presented_md_includes_por_que_este_e_melhor + test_render_presented_md_includes_score_breakdown + test_main_writes_presented_md_to_run_dir | green |
| CONTEXT lines 329-332 (fallback closest-three) | test_fallback_closest_three_returns_top_3_rejected + test_render_presented_md_fallback_mode_includes_warning + test_main_uses_fallback_when_zero_drafts_pass | green |
| D-2b-08 (terminal state) | test_main_global_status_set_to_presented + test_main_global_status_set_to_presented_with_fallback | green |
| D-2b-09 (copy_to_latest) | test_main_copies_run_dir_to_latest_after_success | green |
| D-2b-10 (defer guard) | test_main_exits_5_when_run_json_status_is_deferred + test_defer_flow_propagates | green |
| PT-BR no-travessao (CLAUDE.md global) | test_render_presented_md_pt_br_no_travessao_in_body | green |
| Plan-checker HIGH #4 (LLM call count) | test_pipeline_e2e_mocked_happy_path (assert len(_call_log)==11) | green |
| Phase 2b Success #5 (presenter shows top 3) | test_main_writes_presented_md_to_run_dir + test_render_presented_md_renders_top_3_in_order | green |
| Phase 2b Success #6 (e2e produces valid drafts) | test_pipeline_e2e_mocked_happy_path + test_pipeline_e2e_writes_run_json_with_all_5_stages_ok | green (mocked); pending live smoke (T5) |
| T-2b-04 (path traversal) | test_main_validates_run_path_outside_workspace | green |

## Decisions Made

Listados no frontmatter `decisions` — destaques:

- **Em-dash exception:** apenas section headers (`## #N — v0X (...)`) e horizontal rule (`---`) usam em-dash; body/rationale/breakdown usam `:` e parentheses (CLAUDE.md no-travessao enforced em test_render_presented_md_pt_br_no_travessao_in_body que asserts zero em-dash na regiao do breakdown).
- **Twin family-selection helpers:** _select_latest_passing_per_family para rank_drafts (so passing entries); _select_latest_per_family para fallback (qualquer status; latest -rN). Separa semantica rank vs fallback cleanly.
- **Two-tier rationale fallback:** voice_match.rationale primeiro; hook_strength.rationale segundo; truncate primeira sentenca ou 200 chars. Cobre caso onde LLM emite voice_match.rationale vazio.
- **Global status update separado de update_stage_status:** _update_global_status helper inside __main__ (read-modify-write atomic). Aditivo — nao toca manifest API estabelecida.
- **Single live marker:** unico marker cobre DOM (P1) + LLM (P2b) smoke. Filtro adicional via `pytest -m "live and not dom"` se necessario (documentado em comentario no pyproject.toml).
- **_seed_assets_into_cwd + _clear_prompt_caches:** monkeypatch.chdir + module-level relative paths + @lru_cache prompt loaders requerem seed + invalidacao per-test em testes e2e. Presenter unit tests nao precisam (presenter e pure-Python sem prompt read).
- **Plan-checker HIGH #4 enforced:** assert `len(mock._call_log) == 11` no test_pipeline_e2e_mocked_happy_path. Catches contract drift se rewriter comecar a chamar LLM quando nao deveria OU critic_pass fixture mudar para needs_revision=true.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] monkeypatch.chdir(tmp_path) quebrava module-level relative paths**
- **Found during:** Task 4 (primeira execucao do test_pipeline_e2e_mocked_happy_path)
- **Issue:** Stages tem `_PROMPT_PATH = Path("prompts/strategist.md")` no module level com @lru_cache; quando test faz monkeypatch.chdir(tmp_path), o relative path nao resolve mais.
- **Fix:** Helper `_seed_assets_into_cwd(tmp_path)` copia `prompts/` + `templates/anti_patterns.md` para tmp_path; helper `_clear_prompt_caches()` invalida @lru_cache em 4 modulos (strategist.strategy, copywriter.generation, critic.critic, rewriter.rewriter) para isolacao per-test.
- **Files modified:** tests/test_pipeline_e2e.py (helpers adicionados; nao modifica codigo de producao).
- **Verification:** 4 mocked tests verdes apos fix.
- **Committed in:** baaebb1 (T4 commit; ja com fix aplicado).
- **Rationale para nao ser arquitetural:** Bug de infra de teste puro (Rule 3 blocking). Module-level `_PROMPT_PATH` + @lru_cache foi decisao deliberada de Plans 02 + 03 + 04 (performance — leitura unica do prompt em prod). Test infra precisa lidar com isso; nao e fix em prod.

### Architectural Changes

None. Plan executado conforme escrito; todas as deviations sao Rule 3 (test infra blocking).

### Authentication Gates

Nenhum gate runtime — tests mockados nao chamam API. Test `@pytest.mark.live` requer ANTHROPIC_API_KEY mas auto-skip se ausente (nao bloqueia).

### Task 5 Manual Checkpoint Status

**DEFERRED — user cost constraint (2026-05-18):**

T5 era `checkpoint:human-verify` com `gate="blocking-human"` exigindo rodar pipeline live com `ANTHROPIC_API_KEY` real (custo ~$0.27/run per RESEARCH §Ex 4). Matheus reiterou que o projeto deve ser "for free" — eu nao havia salvo essa constraint na memoria e propus o smoke sem perguntar.

**Decisao:** T5 marcado como **deferred indefinitely**. Phase 2b fechada com T5 deferred (nao bloqueia closure). Sera executado quando/se Matheus decidir rodar o pipeline contra a API paga.

**Quando rodar T5 no futuro (se decidir gastar):**
1. Confirmar `ANTHROPIC_API_KEY` set no `.env` ou na sessao PowerShell.
2. Confirmar `data/runs/latest/situacao.json` existe (rodar `python -m app.analyst` se necessario).
3. Rodar full pipeline: strategist -> copywriter -> critic -> rewriter -> presenter (5 comandos em sequencia).
4. Abrir `data/runs/latest/presented.md` e validar humanamente que top draft "sounds like Matheus" em 5s.
5. Opcional: `python -m pytest -m live tests/test_pipeline_e2e.py::test_pipeline_e2e_live_real_api -s` para validar cache_stats.

**Alternativas sem custo (consideradas se quiser exercitar pipeline sem pagar Anthropic):**
- Anthropic free tier: $5 gratis em conta nova (~18 runs do pipeline).
- Trocar `_MODEL = "claude-sonnet-4-6"` por `"claude-haiku-4-5-20251001"` em `app/llm/client.py` — Haiku e 3x mais barato (ainda paga, mas marginal).
- Substituir `app/llm/client.py` por gateway Ollama local (totalmente gratis; qualidade menor que Sonnet; nao implementado).

Validacao funcional do pipeline ja existe via 4 mocked e2e tests verdes (test_pipeline_e2e_mocked_happy_path + 3 outros) que enforce o contract completo incluindo plan-checker HIGH #4. O live smoke valida apenas: (a) que API real responde, (b) qualidade subjetiva da voz, (c) cache hit funcional. Itens (a) + (c) sao garantidos pelo SDK; (b) e responsabilidade do usuario quando decidir usar.

## Threat Surface Scan

Nenhuma nova superficie fora do `<threat_model>` do plano. Verificacao:

- **T-2b-04 (path traversal):** `_validate_path_argument` aplicado em presenter CLI (2 paths: --run + --output-root). Test test_main_validates_run_path_outside_workspace cobre `/etc/...` reject.
- **T-2b-08 (prompt injection via prior LLM stages):** aceita (presenter v1 e pure-Python; zero LLM call -> zero injection surface). Verificado via `grep -rn anthropic app/presenter/` -> 0 matches.
- **T-2b-22 (malformed score JSON):** `_load_score` retorna None se .json missing; `.get(..., default)` defensive reads no _build_ranked_draft. KeyError em campos obrigatorios propagaria; aceitavel em v1 (caller CLI ja em try/catch via main()).
- **T-2b-23 (presented.md content disclosure):** aceita (usuario lendo proprio conteudo na propria maquina).
- **T-2b-24 (DoS live test):** `@pytest.mark.live` so roda com `pytest -m live` explicito; default suite nao toca API.
- **T-2b-25 (live test commits API responses):** tmp_path fixture; nenhum artefato git-tracked produzido.
- **T-2b-26 (ANTHROPIC_API_KEY logged):** live test nao printa `os.environ["ANTHROPIC_API_KEY"]`; SDK nao loga key por default.

## Known Stubs

None. Presenter e stage funcional; presented.md e artefato real consumivel pelo usuario.

`presenter_top3.json` fixture continua RESERVED (referenciada em prompts/presenter.md como v2+ opcional).

## Self-Check

Created files verified (todos existem em disco):
- FOUND: app/presenter/__init__.py
- FOUND: app/presenter/ranking.py
- FOUND: app/presenter/render.py
- FOUND: app/presenter/__main__.py
- FOUND: prompts/presenter.md

Commits verified em git log:
- FOUND: c823483 (T1 presenter ranking + 13 tests)
- FOUND: cf6732a (T2 presenter render + 11 tests)
- FOUND: db4bad8 (T3 presenter CLI + 13 e2e tests)
- FOUND: baaebb1 (T4 pipeline e2e suite + 4 mocked + 1 live)

Plan-checker HIGH #4 verificado:
- FOUND: assert `len(mock_anthropic_client.messages._call_log) == 11` em test_pipeline_e2e_mocked_happy_path
- VERIFIED: 4 mocked e2e tests verdes; 11 LLM calls match expected breakdown (1 strategist + 5 copywriter + 5 critic; rewriter+presenter zero).

Pure-Python presenter verificado:
- VERIFIED: `grep -rn "anthropic" app/presenter/` -> 0 matches.
- VERIFIED: `python -c "from app.presenter.ranking import rank_drafts; from app.presenter.render import render_presented_md"` -> OK.

## Next Phase Readiness

- **Phase 2b CLOSURE: pending T5 manual approval.** Apos usuario approves, Phase 2b esta completa (16/16 plans done).
- **Phase 3 (analytics CLI) ou Phase 5 (OpenSquad squad runtime)** podem comecar. Pipeline atual e callable diretamente via CLIs; squad runtime apenas envelopa.
- **Phase 6 (learning loop)** le `presented.md` mais `scores/*.json` pra comparar predicted_engagement vs real engagement +7d.

## Self-Check: PASSED
