---
phase: 02B-pipeline-de-drafts-strategist-critic-loop
plan: 01
subsystem: foundation
tags: [anthropic-sdk, prompt-caching, run-manifest, atomic-writes, llm-mocking, tdd-infra]
dependency_graph:
  requires:
    - "P1 deliverable: app/scrapers/atomic.py:write_json_atomic"
    - "P2a deliverable: app/analyst/__main__.py (source of _print_json + path validator)"
    - "Anthropic API key in .env (deferred to user; SDK works without for offline tests)"
  provides:
    - "app/llm/client.py — single Anthropic gateway (cached_message + get_anthropic_client)"
    - "app/runs/manifest.py — run.json CRUD + copy_to_latest"
    - "app/_io.py — shared print_json (Windows cp1252)"
    - "app/scrapers/atomic.py:write_text_atomic — markdown counterpart"
    - "tests/conftest.py:mock_anthropic_client + _load_fixture"
    - "tests/fixtures/llm_responses/ — 8 stub JSONs"
    - "tests/fixtures/{situacao,strategy,draft}_minimal.* — 3 data fixtures"
    - "7 stage test stubs (importorskip) — Plans B-E test command targets resolve"
  affects:
    - "All 4 subsequent P2b plans (B-E) now have foundation to build on"
tech_stack:
  added:
    - "anthropic-0.102.0 (was 0.34.2)"
    - "python-frontmatter-1.2.0"
  patterns:
    - "prompt caching via cache_control ephemeral (3 blocks: system / few_shot / anti_patterns)"
    - "Pydantic schema -> messages.parse(output_format=schema) (critic structured output)"
    - "mock_anthropic_client fixture replaces both anthropic.Anthropic + app.llm.client.Anthropic"
key_files:
  created:
    - "app/_io.py"
    - "app/llm/__init__.py"
    - "app/llm/client.py"
    - "app/runs/__init__.py"
    - "app/runs/manifest.py"
    - "tests/test_llm_client.py"
    - "tests/test_manifest.py"
    - "tests/test_anti_patterns.py"
    - "tests/test_strategist.py"
    - "tests/test_copywriter.py"
    - "tests/test_critic.py"
    - "tests/test_rewriter.py"
    - "tests/test_presenter.py"
    - "tests/test_pipeline_e2e.py"
    - "tests/fixtures/llm_responses/strategist_proposes_carreira.json"
    - "tests/fixtures/llm_responses/strategist_defers_window_closed.json"
    - "tests/fixtures/llm_responses/copywriter_5_drafts.json"
    - "tests/fixtures/llm_responses/critic_pass.json"
    - "tests/fixtures/llm_responses/critic_fails_anti_pattern.json"
    - "tests/fixtures/llm_responses/critic_needs_revision.json"
    - "tests/fixtures/llm_responses/rewriter_fixed.json"
    - "tests/fixtures/llm_responses/presenter_top3.json"
    - "tests/fixtures/situacao_minimal.json"
    - "tests/fixtures/strategy_minimal.md"
    - "tests/fixtures/draft_minimal.md"
  modified:
    - "requirements.txt"
    - ".gitignore"
    - "app/analyst/__main__.py"
    - "app/scrapers/atomic.py"
    - "tests/conftest.py"
    - "tests/test_atomic_write.py"
decisions:
  - "Anthropic 0.102.0 installed (within >=0.95,<1.0 pin); messages.parse() uses `output_format` (NOT response_format)"
  - "pydantic 2.12.5 already in env via anthropic transitive dep — no extra install"
  - ".gitignore: changed `runs/` to `data/runs/` + `/runs/` so app/runs/ source package is tracked"
  - "Reused write_json_atomic in manifest.py (zero os.replace re-implementation)"
metrics:
  duration_minutes: 28
  completed_date: 2026-05-18
  tasks_completed: 7
  commits: 7
  tests_added: 26  # 2 atomic_text + 9 llm_client + 8 manifest + 7 stage stubs
  files_created: 25
  files_modified: 6
---

# Phase 02B Plan 01: Foundation Summary

**One-liner:** Wave-0 infra para o pipeline P2b — Anthropic SDK gateway com 3 blocos cacheados, manifest run.json com atomic update, fixture mock_anthropic_client e 26 tests novos (147/147 verdes), removendo bloqueios para Plans B-E.

## What Was Built

7 tarefas executadas sequencialmente (T0 pré-aprovada pelo usuário):

1. **T0 — Package legitimacy** (PRE-APPROVED): `anthropic` (oficial, Anthropic) + `python-frontmatter` (Chris Amico, 1M+ DL/mês) verificados como legítimos antes do install.
2. **T1 — Dep bump:** `anthropic>=0.95,<1.0` (instalou 0.102.0; era 0.34.2) + `python-frontmatter>=1.1.0` (1.2.0). Smoke checks: `messages.parse` existe; `output_format` é o param name correto; frontmatter round-trip OK.
3. **T2 — Shared I/O extracted:** `app/_io.py:print_json` extraído de `app/analyst/__main__.py`. Adicionado `app/scrapers/atomic.py:write_text_atomic` (counterpart de `write_json_atomic` para .md). 2 tests novos.
4. **T3 — LLM gateway:** `app/llm/client.py` com `cached_message()` + `get_anthropic_client()`. 3 cache_control blocks (system/few_shot/anti_patterns), timeout=60s, model=`claude-sonnet-4-6`, KeyError if `ANTHROPIC_API_KEY` ausente. 9 tests TDD.
5. **T4 — Manifest infra:** `app/runs/manifest.py` com 4 funções (write_initial_manifest, update_stage_status, read_manifest, copy_to_latest). 8 tests TDD; zero `os.replace` re-implementation (reusa write_json_atomic).
6. **T5 — Fixtures:** 8 LLM stub JSONs (matching SDK Message shape) + 3 data fixtures (situacao_minimal.json com schema RZON-02, strategy_minimal.md, draft_minimal.md).
7. **T6 — Conftest:** estendido com `mock_anthropic_client` fixture + `_load_fixture` helper. `FakeAnthropic` + `_FakeMessages` mimic SDK shape; `set_next(fixture_name)` pre-loads response; `_call_log` permite assertions sobre cache_control placement.
8. **T7 — Stage stubs:** 7 test files com `pytest.importorskip` para `app.strategist.strategy`, `app.copywriter.generation`, `app.critic.critic`, `app.critic.anti_patterns`, `app.rewriter.rewriter`, `app.presenter.presenter`, `app.strategist.strategy` (test_pipeline_e2e). Cada um auto-SKIPa enquanto módulo não existe — Plans B-E adicionam tests reais.

## Verification

- **Final test run:** `python -m pytest tests/ -m "not live"` → **147 passed, 7 skipped (stage stubs), 7 deselected (live)** in 8.79s.
- **Import smoke:** `from app.llm.client import cached_message, get_anthropic_client; from app.runs.manifest import write_initial_manifest, update_stage_status, copy_to_latest, read_manifest; from app._io import print_json; from app.scrapers.atomic import write_text_atomic` — todos OK.
- **SDK guardrail:** `grep -rn "from anthropic import Anthropic" app/ | grep -v "app/llm/"` retorna 0 — só `app/llm/client.py` importa SDK direto.
- **Test count delta:** 128 (P1+P2a not-live baseline) → 147 not-live (+19 = 2 write_text_atomic + 9 llm_client + 8 manifest); 7 stage stubs skipam até Plans B-E.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] .gitignore pattern `runs/` block app/runs/ source package**
- **Found during:** Task 4 (tentativa de `git add app/runs/`)
- **Issue:** `.gitignore` linha 38 tinha `runs/` que globalmente bloqueia qualquer subdir chamado `runs` (intent original era data/runs/ + drafts em progresso).
- **Fix:** Restringiu para `data/runs/` + `/runs/` (root-level), mantendo data/scrape outputs ignorados mas permitindo `app/runs/` como source package versionado.
- **Files modified:** `.gitignore`
- **Commit:** 555e1d5 (combinado com T4)

**2. [Tooling note] Playwright runtime DLL needed re-install after pip upgrade**
- **Found during:** Task 2 (first full pytest run)
- **Issue:** `pip install --upgrade` trocou playwright 1.59.0 → 1.60.0; o browser binary previamente baixado não corresponde mais. `tests/test_extract_posts.py` colectou mas falhou ao instanciar `Page`.
- **Fix:** `playwright install chromium` re-baixou o browser. Não é code change — pre-existing infrastructure cost da subida de versão. Testes do P1 voltaram a passar.
- **Files modified:** nenhum (ambiente local).

### Architectural Changes
None. Plan executado conforme escrito.

### Authentication Gates
T0 estava marcado como `checkpoint:human-verify` com `gate="blocking-human"` para verificar pacotes no PyPI antes do pip install. Pré-aprovado pelo usuário no prompt de execução: ambos pacotes (`anthropic` oficial, `python-frontmatter` por Chris Amico) confirmados legítimos. Sem checkpoint runtime — direto para T1.

## Threat Surface Scan

Nenhuma nova superfície fora do `<threat_model>` do plano. Plano cobre T-2b-01..07 + T-2b-SC. `ANTHROPIC_API_KEY` lido somente via `os.environ` (T-2b-01 mitigated); SDK timeout sobrescrito para 60s (T-2b-06).

## Known Stubs

7 test files (test_anti_patterns, test_strategist, test_copywriter, test_critic, test_rewriter, test_presenter, test_pipeline_e2e) — todos auto-SKIPam via `pytest.importorskip` enquanto os módulos correspondentes não existem (Plans B-E os criam). Stub intencional documentado em cada arquivo com comentário `# Real tests added in Plan {B|C|D|E}`.

Fixture `presenter_top3.json` é stub reservado: presenter é pure-Python sort em v1 (PRES-01); o JSON existe apenas para o caso de Plan E adicionar uma chamada opcional de rationale por LLM. Documentado no arquivo.

## Self-Check

Created files verified existem:
- FOUND: app/_io.py
- FOUND: app/llm/client.py
- FOUND: app/runs/manifest.py
- FOUND: tests/test_llm_client.py
- FOUND: tests/test_manifest.py
- FOUND: tests/fixtures/llm_responses/ (8 JSON files)
- FOUND: tests/fixtures/situacao_minimal.json
- FOUND: tests/fixtures/strategy_minimal.md
- FOUND: tests/fixtures/draft_minimal.md
- FOUND: 7 stage test stubs

Commits verified em git log:
- FOUND: 1eb7df3 (T1)
- FOUND: d357557 (T2)
- FOUND: b81d129 (T3)
- FOUND: 555e1d5 (T4)
- FOUND: acf53fc (T5)
- FOUND: 82c815d (T6)
- FOUND: eefa667 (T7)

## Self-Check: PASSED
