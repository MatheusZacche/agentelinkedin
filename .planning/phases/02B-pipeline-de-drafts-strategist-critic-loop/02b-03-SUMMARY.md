---
phase: 02B-pipeline-de-drafts-strategist-critic-loop
plan: 03
subsystem: copywriter
tags: [llm-stage, copywriter, prompt-caching, distinct-angles, frontmatter, draft-writer, defer-guard, tdd]
dependency_graph:
  requires:
    - "02B-01 foundation: app/llm/client.py:cached_message (3 cache_control blocks)"
    - "02B-01 foundation: app/runs/manifest.py:read_manifest + update_stage_status + copy_to_latest"
    - "02B-01 foundation: app/scrapers/atomic.py:write_text_atomic"
    - "02B-01 foundation: tests/conftest.py:mock_anthropic_client fixture"
    - "02B-02 strategist: data/runs/<slug>/strategy.md + run.json (input contract)"
  provides:
    - "app/copywriter/draft_writer.py — render_few_shot (top-K formatting) + write_draft (atomic MD)"
    - "app/copywriter/generation.py — DraftReport frozen dataclass + generate_drafts (N=5 LLM calls)"
    - "app/copywriter/__main__.py — CLI thin (defer guard + 5-draft loop + manifest update + copy_to_latest)"
    - "prompts/copywriter.md — charter + schema + DISTINCT ANGLES rule"
    - "5 fixtures copywriter_draft_v01..v05.json (per-call angulos distintos)"
    - "tests/conftest.py:set_next_queue (additive — set_next preservado)"
    - "tests/test_copywriter.py — 31 tests covering DRAFT-01..04"
  affects:
    - "Plan 02B-04 (critic) can now read data/runs/latest/drafts/v01..v05.md"
    - "Plan 02B-05 (rewriter) inherits draft frontmatter schema (iteration/parent_draft)"
tech_stack:
  added:
    - "Nenhuma dep nova; reusa anthropic-0.102.0 + python-frontmatter-1.2.0 (Plan 02B-01)"
  patterns:
    - "Per-call angle_hint via _DEFAULT_ANGLE_HINTS tuple (DRAFT-03 mechanism)"
    - "Cache compartilhado entre N=5 calls: system_md + few_shot_md + anti_patterns_md cached; user_prompt volatil"
    - "set_next_queue FIFO additive — set_next single-shot preservado (regression gate verde)"
    - "render_few_shot: sort desc por engagement_rate + max 5 + truncate 500 chars (degenerate case empty=string vazia)"
    - "_parse_draft_response: caller's authority sobre draft_id + created_at (Pitfall 7: sempre str)"
    - "Frozen DraftReport com body opcional (asdict pop body antes de serializar metadata)"
key_files:
  created:
    - "app/copywriter/__init__.py"
    - "app/copywriter/draft_writer.py"
    - "app/copywriter/generation.py"
    - "app/copywriter/__main__.py"
    - "prompts/copywriter.md"
    - "tests/fixtures/llm_responses/copywriter_draft_v01.json"
    - "tests/fixtures/llm_responses/copywriter_draft_v02.json"
    - "tests/fixtures/llm_responses/copywriter_draft_v03.json"
    - "tests/fixtures/llm_responses/copywriter_draft_v04.json"
    - "tests/fixtures/llm_responses/copywriter_draft_v05.json"
  modified:
    - "tests/test_copywriter.py — Wave 0 stub substituido por 31 tests reais"
    - "tests/conftest.py — _FakeMessages estendido com set_next_queue (additive)"
decisions:
  - "DRAFT-03 mecanismo via per-call angle_hint: _DEFAULT_ANGLE_HINTS tuple com 5 hints distintos (numero | cena | comparacao | tres aprendizados | pergunta). LLM recebe o hint diferente em cada call; 5 angulos distintos garantidos via tests"
  - "set_next_queue eh additive (FIFO) preservando set_next single-shot. Backwards compat com Plan 02B-02 (test_strategist.py untouched). Regression gate explicito no plan-checker HIGH #3 — 52 tests verdes (test_llm_client + test_manifest + test_strategist + test_atomic_write)"
  - "render_few_shot retorna string vazia em input vazio (nao crash). generate_drafts converte vazio -> None pra cached_message omitir o bloco do system (2 blocks em vez de 3); valida via test_generate_drafts_handles_empty_top_k_gracefully"
  - "write_draft converte defensive created_at=str(...) mesmo que DraftReport ja serie type str (Pitfall 7: PyYAML emite datetime como timestamp ISO se tipo datetime escapar pelos casts)"
  - "_load_strategy le strategy.md via frontmatter.load + adiciona rationale_md ao dict resultante (caller precisa do body alem do frontmatter — copywriter so usa pilar/angulo/framework, mas mantemos contrato consistente com Plan 04 critic)"
  - "CLI fluxo: refusal checks (4 codes) ANTES de chamar LLM. update_stage_status + copy_to_latest condicional ao manifest existir (testes setam manifest customizado mas a logica robustece-se se invocada sem manifest seed)"
metrics:
  duration_minutes: 38
  completed_date: 2026-05-18
  tasks_completed: 3
  commits: 3
  tests_added: 31  # 5 render_few_shot + 11 generate_drafts/DraftReport + 5 write_draft + 10 CLI e2e
  files_created: 10
  files_modified: 2
---

# Phase 02B Plan 03: Copywriter Summary

**One-liner:** Copywriter stage completo (DRAFT-01..04): N=5 LLM calls com cache compartilhado (3 blocks: prompt + few-shot + anti-patterns) emitindo drafts com angulos distintos via per-call angle_hint, salvos em `data/runs/<slug>/drafts/v0N.md` com frontmatter de 8 campos; defer guard (D-2b-10) + atomic writes + copy_to_latest.

## What Was Built

3 tarefas executadas com TDD (RED-GREEN), todas via mock LLM (`mock_anthropic_client` fixture do Plan 02B-01) + 5 fixtures per-call novos:

1. **T1 — prompts/copywriter.md + draft_writer.render_few_shot (commit 7cb499a):**
   - `prompts/copywriter.md`: 5-trait charter embutido (honesto, recusar, raciocinio, pessimista, sobrio) + role + cached inputs spec + schema (8 frontmatter fields) + regra DISTINCT ANGLES (DRAFT-03 mechanism). Hook concreto 2 linhas, voice mimick top-K, sem travessao, 600-1500 chars.
   - `app/copywriter/__init__.py` (package marker).
   - `app/copywriter/draft_writer.py`: `render_few_shot(top_k_posts) -> str` (sort desc por engagement_rate, max 5 posts, truncate 500 chars, retorna string vazia em input vazio). `write_draft(draft, out_path)` (asdict + pop body + frontmatter.Post + write_text_atomic; defensive str(created_at) Pitfall 7).
   - 5 tests render_few_shot (max 5 posts, content+engagement, empty, unicode PT-BR acentos, truncate).

2. **T2 — DraftReport + generate_drafts + write_draft tests (commit 448c501):**
   - `app/copywriter/generation.py`: `DraftReport` frozen dataclass (9 campos: 8 frontmatter + body). `generate_drafts(*, strategy, situacao, brief_text, n=5, now, llm_client=None) -> list[DraftReport]` orquestra N calls via `cached_message(stage='copywriter', system_md=prompt, few_shot_md=rendered, anti_patterns_md=loaded, user_prompt=per-call)`. Per-call angle_hint via `_DEFAULT_ANGLE_HINTS` tuple (5 hints distintos forcando angulos unicos).
   - 5 fixtures `copywriter_draft_v01..v05.json`: cada um com angle diferente (numero | cena | comparacao | tres aprendizados | pergunta), bodies PT-BR ancorados no exemplo Mobilli/BI. v01 cache_creation=1800 (escrita), v02..v05 cache_read=1800 (D-2b-13 valida cache hits).
   - `tests/conftest.py`: `_FakeMessages.set_next_queue(names)` additive — FIFO queue de fixtures, fallback pra set_next single-shot (backwards compat).
   - 16 tests novos: DraftReport frozen, makes_n_calls (5), distinct angles (DRAFT-03), few-shot block 2nd cache_control (DRAFT-02), anti-patterns 3rd block, strategy in user_prompt (DRAFT-01), brief in user_prompt, distinct angle hints per call, iteration=0/parent=None default, draft_ids v01..v05, empty top-K -> 2 blocks, 5 write_draft tests (frontmatter round-trip, atomic no .tmp residue, Pitfall 7 created_at=str, parent_draft=null, PT-BR body com acentos).

3. **T3 — __main__ CLI + 10 e2e tests (commit 695bfbd):**
   - `app/copywriter/__main__.py`: argparse (5 flags: --run, --situacao, --output-root, --n, --brief). `_validate_path_argument` copy verbatim de strategist (PATTERNS S4). 4 refusal checks: `run_dir_missing` | `strategy_missing` | `situacao_missing` | `strategist_deferred` -> exit 5. SDK errors (APIConnectionError/RateLimitError/APIStatusError) -> exit 1 + manifest stage=failed via update_stage_status. Happy path: 5 drafts atomic write via write_draft + manifest update (status=ok, drafts_count=5, completed_at=ISO) + copy_to_latest (D-2b-09; avoid self-copy quando run_dir == latest_dir).
   - `_load_strategy(run_dir)`: frontmatter.load + adiciona rationale_md ao dict.
   - 10 e2e tests: happy path 5 drafts em drafts/v0N.md (DRAFT-04), run.json stages.copywriter contract, copy_to_latest (latest/drafts/v01.md exists), D-2b-10 defer guard com next_ideal_date no payload, 4 refusal paths (run_missing | strategy_missing | situacao_missing | argparse=2), T-2b-04 path validation, llm_failure -> exit 1 + manifest=failed.

## Verification

- **Copywriter suite:** `python -m pytest tests/test_copywriter.py -x -q` -> **31 passed**.
- **Full mock suite:** `python -m pytest tests/ -m "not live"` -> **208 passed, 5 skipped (Plans D/E stubs), 8 deselected (live)** in 8.65s. Baseline antes deste plan era 177 passed -> +31 copywriter tests.
- **Plan-checker HIGH #3 regression gate:** `python -m pytest tests/test_llm_client.py tests/test_manifest.py tests/test_strategist.py tests/test_atomic_write.py -x -q` -> **52 passed**. set_next_queue addition nao quebrou ninguem.
- **CLI help:** `python -m app.copywriter --help` mostra 5 flags com defaults documentados.
- **Smoke import:** `python -c "from app.copywriter.generation import generate_drafts, DraftReport; from app.copywriter.draft_writer import render_few_shot, write_draft; print('copywriter OK')"` -> "copywriter OK".
- **SDK guardrail:** `grep -rn "from anthropic import Anthropic" app/copywriter/` -> 0 resultados (CLI importa `anthropic` apenas pros tipos de excecao — `APIConnectionError`/`RateLimitError`/`APIStatusError` — nao instancia `Anthropic` direto; chamadas LLM passam por `app.llm.client.cached_message`).
- **VALIDATION.md REQs:** 4/4 cobertos com tests dedicados — DRAFT-01..04.

### REQ Coverage Map

| REQ | Test(s) | Status |
|-----|---------|--------|
| DRAFT-01 (reads strategy + top-K + brief) | test_generate_drafts_passes_strategy_in_user_prompt + test_generate_drafts_includes_brief_in_user_prompt_when_passed + test_main_writes_5_drafts_after_strategist_success | green |
| DRAFT-02 (top-K cached few-shot block 2) | test_generate_drafts_passes_top_k_as_few_shot_block + test_generate_drafts_passes_anti_patterns_as_third_block | green |
| DRAFT-03 (N=5 distinct angles via angle_hint) | test_generate_drafts_returns_n_drafts_with_distinct_angles + test_generate_drafts_passes_distinct_angle_hint_per_call + test_generate_drafts_makes_n_calls + test_generate_drafts_assigns_v01_through_v0N_ids | green |
| DRAFT-04 (drafts saved to data/runs/<slug>/drafts/v0N.md + frontmatter) | test_main_writes_5_drafts_after_strategist_success + test_write_draft_emits_full_frontmatter + test_write_draft_writes_atomically + test_write_draft_created_at_is_string_not_datetime + test_write_draft_parent_draft_is_null_for_iteration_zero + test_write_draft_handles_pt_br_body | green |
| D-2b-10 defer guard | test_main_exits_5_when_run_json_status_is_deferred | green |
| D-2b-09 copy_to_latest | test_main_copies_run_dir_to_latest_after_success | green |
| run.json stages.copywriter contract | test_main_updates_run_json_stages_copywriter | green |
| Pitfall 7 (created_at = str) | test_write_draft_created_at_is_string_not_datetime | green |

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Test file missing import sys + import anthropic**
- **Found during:** Task 3 (test_main_validates_run_path_argument + test_main_handles_llm_failure_returns_1 falharam com NameError)
- **Issue:** Os tests usavam `sys.platform` e `anthropic.APIConnectionError(...)` sem ter imports correspondentes no topo do arquivo.
- **Fix:** Adicionado `import sys` + `import anthropic` na secao Task 3 do test file.
- **Files modified:** `tests/test_copywriter.py`
- **Commit:** 695bfbd (combinado com T3)
- **Rationale para nao ser arquitetural:** import miss e Rule 1 puro; nao introduz nova decisao.

### Architectural Changes

None. Plan executado conforme escrito.

### Authentication Gates

Nenhum gate runtime — todos os tests usam `mock_anthropic_client` fixture (que ja seta `ANTHROPIC_API_KEY=test-key` per Plan 02B-02 deviation).

## Threat Surface Scan

Nenhuma nova superficie fora do `<threat_model>` do plano (T-2b-04, T-2b-13..16). Verificacao:

- **T-2b-04 (path traversal):** `_validate_path_argument` aplicado em `--run`, `--situacao`, `--output-root`, `--brief`. Test: `test_main_validates_run_path_argument` (auto-skip se path resolver dentro de cwd/home).
- **T-2b-13 (malformed frontmatter em 1+ dos 5 drafts):** `_parse_draft_response` -> `frontmatter.loads` propaga `YAMLError`; chamada em loop dentro de generate_drafts. Se 1 falhar, generate_drafts re-raises antes de retornar -> CLI `__main__` captura no try/except generico (mas como o tipo de excecao nao e do SDK, escala via traceback). **Aceitavel em v1**: single-user CLI; falha ruidosa e melhor que silencio. **Note:** em P5 (squad runtime) considerar wrap especifico pra YAMLError com retry/skip parcial.
- **T-2b-14 (DoS via cost runaway):** max_tokens=4096 default em `cached_message` (Plan 02B-01); `--n` flag permite reduzir pra 1 em iteracao rapida. Mock tests confirmam 5 chamadas no _call_log.
- **T-2b-15 (LLM hang):** inherited do `Anthropic(timeout=60.0)` em `app/llm/client.py`.
- **T-2b-16 (info disclosure via defer reason):** accepted per `<threat_model>` (single-user tool, defer reasons sao do proprio user).
- **T-2b-08 (prompt injection via top-K post text):** accepted per `<threat_model>` (top-K = posts do proprio user; single-user tool).

## Known Stubs

None. Copywriter eh o segundo stage funcional do pipeline P2b — gera 5 drafts reais em data/runs/<slug>/drafts/v0N.md (mocked LLM em tests, real Sonnet 4.6 em smoke `-m live` quando user testar).

3 stage tests ainda em stub via `importorskip` (test_critic, test_rewriter, test_presenter, test_pipeline_e2e) — esses sao deliverables de Plans D/E, nao deste plan.

## Self-Check

Created files verified:
- FOUND: app/copywriter/__init__.py
- FOUND: app/copywriter/draft_writer.py
- FOUND: app/copywriter/generation.py
- FOUND: app/copywriter/__main__.py
- FOUND: prompts/copywriter.md
- FOUND: tests/fixtures/llm_responses/copywriter_draft_v01.json
- FOUND: tests/fixtures/llm_responses/copywriter_draft_v02.json
- FOUND: tests/fixtures/llm_responses/copywriter_draft_v03.json
- FOUND: tests/fixtures/llm_responses/copywriter_draft_v04.json
- FOUND: tests/fixtures/llm_responses/copywriter_draft_v05.json

Commits verified em git log:
- FOUND: 7cb499a (T1 prompt + draft_writer + 5 render_few_shot tests)
- FOUND: 448c501 (T2 DraftReport + generate_drafts + 5 fixtures + conftest set_next_queue + 16 tests)
- FOUND: 695bfbd (T3 __main__ CLI + 10 e2e tests + import sys/anthropic fix)

## Self-Check: PASSED
