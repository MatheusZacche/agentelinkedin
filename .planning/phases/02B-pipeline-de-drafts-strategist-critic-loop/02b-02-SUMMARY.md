---
phase: 02B-pipeline-de-drafts-strategist-critic-loop
plan: 02
subsystem: strategist
tags: [llm-stage, strategist, pre-llm-gate, cache-control, frontmatter, run-manifest, defer-flow, tdd]
dependency_graph:
  requires:
    - "02B-01 foundation: app/llm/client.py:cached_message + 3 cache_control blocks"
    - "02B-01 foundation: app/runs/manifest.py:write_initial_manifest + copy_to_latest"
    - "02B-01 foundation: app/_io.py:print_json (Windows cp1252)"
    - "02B-01 foundation: tests/conftest.py:mock_anthropic_client fixture"
    - "P2a: app/analyst/window.py:status_for + WINDOW_TABLE"
    - "P2a: situacao.json schema (RZON-02)"
  provides:
    - "app/strategist/slug.py — build_slug + angulo_to_kebab (pure, no LLM)"
    - "app/strategist/decision.py — should_defer pre-LLM hard gate (4 codes)"
    - "app/strategist/strategy.py — StrategyReport frozen dataclass + build_strategy orchestration"
    - "app/strategist/__main__.py — CLI thin (--situacao/--brief/--output-root/--run)"
    - "prompts/strategist.md — 5-trait charter + schema + defer alternative"
    - "tests/test_strategist.py — 30 tests covering STRAT-01..04"
  affects:
    - "Plan 02B-03 (copywriter) can now consume data/runs/latest/strategy.md + run.json"
    - "Plan 02B-04 (critic) inherits run.json 5-stage skeleton"
    - "Plan 02B-05 (rewriter) inherits defer flow (data/runs/latest skipped on defer)"
tech_stack:
  added:
    - "Nenhuma dep nova; reusa anthropic-0.102.0 + python-frontmatter-1.2.0 (Plan 02B-01)"
  patterns:
    - "Pre-LLM hard gate (decision.should_defer) que LLM nao pode override (T-2b-12)"
    - "_next_ideal_window_date: forward scan ate 14 dias chamando app.analyst.window.status_for"
    - "Frozen dataclass StrategyReport (13 fields) mirroring strategy.md frontmatter"
    - "_render_few_shot rendering top-K como markdown bullets (truncated 5)"
    - "functools.lru_cache pra prompt + anti_patterns reads (modulo-level)"
    - "frontmatter.Post + frontmatter.dumps pra render strategy.md atomic via write_text_atomic"
    - "CLI exit codes: 0=ok (incl defer), 1=LLM failed, 2=argparse, 5=refused"
key_files:
  created:
    - "app/strategist/__init__.py"
    - "app/strategist/slug.py"
    - "app/strategist/decision.py"
    - "app/strategist/strategy.py"
    - "app/strategist/__main__.py"
    - "prompts/strategist.md"
    - "tests/fixtures/post_brief_minimal.md"
    - "tests/fixtures/llm_responses/strategist_proposes_with_brief.json"
  modified:
    - "tests/test_strategist.py — Wave 0 stub substituido por 30 tests reais"
    - "tests/conftest.py — mock_anthropic_client agora seta ANTHROPIC_API_KEY=test-key"
decisions:
  - "Pre-LLM hard gate (decision.should_defer) prioridade sobre LLM: window_closed > posted_today > pillars_saturated > stale_scrape; LLM so chamado se gate retorna None (T-2b-12)"
  - "_next_ideal_window_date scaneia dia-a-dia (max 14d) chamando status_for(9:00 local); fallback +7d se nenhum JANELA_IDEAL encontrado"
  - "angulo_to_kebab usa unidecode + tokens [a-z0-9]+ greedy join com hifen ate max 40 chars no word boundary; nunca trailing hyphen, nunca mid-word"
  - "_validate_path_argument copiado verbatim de app/analyst/__main__.py (PATTERNS S4 — desacopla stages)"
  - "briefing_used: caller passa brief_path explicitamente como param separado; build_strategy nao infere do brief_text (evita acoplamento)"
  - "mock_anthropic_client fixture agora seta ANTHROPIC_API_KEY=test-key (Rule 3 deviation): CLI flows chamam get_anthropic_client() internamente, sem essa env var o test crasha antes de chegar no monkeypatch"
metrics:
  duration_minutes: 35
  completed_date: 2026-05-18
  tasks_completed: 3
  commits: 3
  tests_added: 30  # 13 task 1 (slug+decision) + 8 task 2 (build_strategy) + 9 task 3 (CLI e2e)
  files_created: 8
  files_modified: 2
---

# Phase 02B Plan 02: Strategist Summary

**One-liner:** Strategist stage completo (STRAT-01..04): pre-LLM hard gate via decision.should_defer (4 codes) + LLM call com 3 cached blocks (prompt/few-shot/anti-patterns) emitindo strategy.md + run.json em data/runs/<slug>/, com defer flow isolado em <slug>-deferred/ sem update de latest (D-2b-10).

## What Was Built

3 tarefas executadas com TDD (RED-GREEN), todas via mock LLM (`mock_anthropic_client` fixture do Plan 02B-01):

1. **T1 — slug + decision puros (commit 078d2f8):**
   - `app/strategist/slug.py`: `angulo_to_kebab` (unidecode + tokenize [a-z0-9]+ + greedy join with hyphen, max 40 chars word-boundary) + `build_slug` (`YYYY-MM-DD-HHMMSS-pilar-angulo` com sufixo `-deferred` opcional per D-2b-07/D-2b-10).
   - `app/strategist/decision.py`: `DeferReason` frozen dataclass + `should_defer` pre-LLM gate com 4 codes (stale_scrape > window_closed > posted_today > pillars_saturated). `_next_ideal_window_date` scaneia dia-a-dia chamando `app.analyst.window.status_for`.
   - 13 tests TDD: 8 slug behaviors + 5 decision branches.

2. **T2 — system prompt + build_strategy (commit bf715f1):**
   - `prompts/strategist.md`: 5-trait charter embutido (honesto, recusar, raciocinio, pessimista, sobrio) + role + cached inputs spec + schema (10 frontmatter fields) + defer alternative (substitui "Por que este angulo"/"Predicao"/"Riscos" por "Por que NAO postar hoje"/"Proxima data ideal").
   - `app/strategist/strategy.py`: `StrategyReport` frozen dataclass (13 fields, incl. defer pair). `build_strategy` orquestra: (1) pre-LLM gate via `should_defer` -> short-circuit hard defer; (2) `cached_message` com `_render_few_shot(top_k_posts)` (markdown bullets) + `_load_anti_patterns` + `_build_user_prompt` (situacao resumo + brief opcional); (3) `frontmatter.loads` pra parse response. `briefing_used` recebido como `brief_path` parameter (caller injeta).
   - `tests/fixtures/post_brief_minimal.md` + `tests/fixtures/llm_responses/strategist_proposes_with_brief.json`: novos fixtures.
   - 8 tests novos: STRAT-01 (build returns StrategyReport), brief recording, STRAT-02 (pre-gate defer + LLM-decided defer), STRAT-03 (cites gap|theme regex), STRAT-04 (predicted_engagement float [0,1]), cache blocks 3 ordered, charter 5 keywords presence.

3. **T3 — CLI __main__ + e2e (commit 37523d3):**
   - `app/strategist/__main__.py`: argparse (4 flags) + `_validate_path_argument` (T-2b-04, copy verbatim from analyst per PATTERNS S4) + refusal checks (exit 5: situacao_missing | situacao_not_ok) + try/except anthropic SDK errors (exit 1: APIConnectionError/RateLimitError/APIStatusError) + atomic strategy.md write via `frontmatter.dumps` + `write_text_atomic` + `write_initial_manifest` (5 stages) + `copy_to_latest` only on non-defer (D-2b-09/D-2b-10). stdout JSON via `print_json` (Windows cp1252 safe).
   - `tests/conftest.py`: `mock_anthropic_client` agora seta `ANTHROPIC_API_KEY=test-key` (Rule 3 fix — see Deviations below).
   - 9 e2e tests: run dir creation, brief recording, defer flow, exit 5 refusal paths (2), exit 2 argparse, path traversal ValueError, run.json 5-stage skeleton, stdout JSON keys.

### Defer Path Tally (per RESEARCH.md ask)

- **Pre-LLM gate defers (T-2b-12, NO LLM call):** 4 codes possiveis — `stale_scrape` | `window_closed` | `posted_today` | `pillars_saturated`. Test: `test_build_strategy_returns_defer_when_pre_llm_gate_triggers` asserts `len(_call_log) == 0`.
- **LLM-decided defers (passa pre-gate mas LLM diz defer):** 1 caminho — frontmatter `decision: defer` no response. Test: `test_build_strategy_returns_defer_when_llm_proposes_defer` asserts 1 LLM call e slug com `-deferred` suffix.
- **Defer e exit 0** (success), nao exit 5 (refused). Defer = raciocinio valido per charter "Pode recusar".

## Verification

- **Strategist suite:** `python -m pytest tests/test_strategist.py -x -q` -> **30 passed**.
- **Full mock suite:** `python -m pytest tests/ -m "not live"` -> **177 passed, 6 skipped (Plans C/D/E stubs), 8 deselected (live)** in 8.45s. Baseline antes deste plan era 147 passed -> +30 strategist tests.
- **CLI help:** `python -m app.strategist --help` mostra 4 flags (--situacao/--brief/--output-root/--run) com defaults documentados.
- **Smoke import:** `python -c "from app.strategist.strategy import build_strategy, StrategyReport; from app.strategist.slug import build_slug; from app.strategist.decision import should_defer; print('strategist OK')"` -> "strategist OK".
- **SDK guardrail:** `grep -rn "from anthropic import Anthropic" app/strategist/` -> 0 resultados (CLI importa `anthropic` apenas pros tipos de excecao — `APIConnectionError`/`RateLimitError`/`APIStatusError` — nao instancia `Anthropic` direto).
- **VALIDATION.md REQs:** 4/4 cobertos com tests dedicados — STRAT-01..04 (linhas 49-52 da VALIDATION.md).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] mock_anthropic_client fixture nao setava ANTHROPIC_API_KEY**
- **Found during:** Task 3 (primeiro CLI test failed com `KeyError: ANTHROPIC_API_KEY ausente`)
- **Issue:** O CLI `__main__.main()` nao tem como receber `llm_client` como parametro (e correto — arquitetura). Internamente chama `build_strategy(...)` que chama `cached_message(..., client=None)`. Quando `client=None`, `cached_message` chama `get_anthropic_client()`, que checa `os.environ["ANTHROPIC_API_KEY"]` ANTES do monkeypatch de `app.llm.client.Anthropic` poder agir.
- **Fix:** Atualizado `tests/conftest.py:mock_anthropic_client` pra tambem fazer `monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-used-mocked")`. Aplica isolamento per-test (monkeypatch reverte), sem leak entre tests.
- **Files modified:** `tests/conftest.py`
- **Commit:** 37523d3 (combinado com T3)
- **Rationale para nao ser arquitetural:** o monkeypatch ja era a infraestrutura combinada; setar env var e parte do mock LLM environment completo. Nao introduz nova decisao de design.

### Architectural Changes

None. Plan executado conforme escrito.

### Authentication Gates

Nenhum gate de autenticacao runtime — todos os tests usam o fixture mocked (`mock_anthropic_client`). O CLI real exige `ANTHROPIC_API_KEY` em `.env` (`get_anthropic_client()` raises `KeyError` se ausente), mas isso e responsibilidade do user e ja documentado em `CLAUDE.md`.

## Threat Surface Scan

Nenhuma nova superfície fora do `<threat_model>` do plano (T-2b-04, T-2b-08..12). Verificacao:

- **T-2b-04 (path traversal):** `_validate_path_argument` aplicado em `--situacao`, `--brief`, `--output-root`. Test: `test_main_validates_paths_against_workspace_or_home` (skip auto-aplicado se cwd cobre System32, improvavel).
- **T-2b-08 (prompt injection via brief):** aceito per RESEARCH §Security Domain (single-user tool, brief = template do usuario).
- **T-2b-09 (malformed frontmatter crashes loads):** `frontmatter.loads(text)` propaga `YAMLError`; caller `__main__` nao captura especificamente — propaga como traceback ate top-level. Aceitavel em v1 (single-user CLI; nao e production server). **Note:** se em P5 (squad runtime) virar problema, adicionar try/except no `_parse_strategy_md` retornando placeholder + flag pra rerun.
- **T-2b-10 (API key in logs):** inherited do `app/llm/client.py` (Plan 02B-01); strategist `__main__` so loga rodando/result, sem expor keys.
- **T-2b-11 (LLM hang):** inherited do `Anthropic(timeout=60.0)` em `app/llm/client.py`.
- **T-2b-12 (defer bypass):** `should_defer` roda ANTES de `cached_message`. Test: `test_build_strategy_returns_defer_when_pre_llm_gate_triggers` asserts `_call_log` vazio.

## Known Stubs

None. Strategist e o primeiro stage funcional do pipeline P2b — produz strategy.md real (mocked LLM em tests, real Sonnet 4.6 em smoke `-m live` quando user testar).

3 stage tests ainda em stub via `importorskip` (test_copywriter, test_critic, test_rewriter, test_presenter, test_pipeline_e2e) — esses sao deliverables de Plans C/D/E, nao deste plan.

## Self-Check

Created files verified:
- FOUND: app/strategist/__init__.py
- FOUND: app/strategist/slug.py
- FOUND: app/strategist/decision.py
- FOUND: app/strategist/strategy.py
- FOUND: app/strategist/__main__.py
- FOUND: prompts/strategist.md
- FOUND: tests/fixtures/post_brief_minimal.md
- FOUND: tests/fixtures/llm_responses/strategist_proposes_with_brief.json

Commits verified em git log:
- FOUND: 078d2f8 (T1 slug + decision + 13 tests)
- FOUND: bf715f1 (T2 prompt + build_strategy + 8 tests)
- FOUND: 37523d3 (T3 CLI + 9 e2e tests + conftest fix)

## Self-Check: PASSED
