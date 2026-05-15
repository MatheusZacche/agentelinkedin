---
phase: 02A-estado-situacional-analyst
plan: 01
subsystem: testing
tags: [analyst, test-infra, wave-0, yaml-config, package-marker, pytest-importorskip]

requires:
  - phase: 01-coleta-funcional
    provides: tests/conftest.py fresh_db fixture, app/loaders/__init__.py package marker pattern
provides:
  - app/analyst/__init__.py package marker
  - tests/analyst/ package + 6 test stubs com pytest.importorskip
  - tests/analyst/conftest.py com fixture populated_db (5 posts + 10 comments + 5 metric snapshots)
  - tests/fixtures/pilares_sample.yaml (4 pilares, keywords minimas previsiveis)
  - references/pilares.yaml (4 pilares producao, keywords derivadas do perfil.md, percentuais 40/30/20/10)
affects: [02a-02-window-themes, 02a-03-pillars-refusal, 02a-04-report, 02a-05-cli-e2e]

tech-stack:
  added: []
  patterns: [pytest-importorskip-for-future-modules, populated-db-fixture-extends-fresh-db, yaml-config-domain-data-vs-test-fixture]

key-files:
  created:
    - app/analyst/__init__.py
    - tests/analyst/__init__.py
    - tests/analyst/conftest.py
    - tests/analyst/test_window.py
    - tests/analyst/test_pillars.py
    - tests/analyst/test_themes.py
    - tests/analyst/test_refusal.py
    - tests/analyst/test_report.py
    - tests/analyst/test_analyst_e2e.py
    - tests/fixtures/pilares_sample.yaml
    - references/pilares.yaml
  modified: []

key-decisions:
  - "Stubs usam pytest.importorskip em vez de xfail strict=False — collect-only nao quebra; tests skipped limpos ate impl chegar (output em pytest mostra SKIPPED com razao explicita 'No module named ...')"
  - "populated_db estende fresh_db (precedente P1) — seedia dados PREVISIVEIS (1 post por pilar + 1 unknown), nao usa repo helpers (mantem fixture independente de signatures que Plans 03/04 ainda nao tem)"
  - "references/pilares.yaml vs tests/fixtures/pilares_sample.yaml: separados porque test fixture tem keywords minimas e estaveis (asserts previsiveis); production tem keywords expansivas derivadas do perfil.md (signal real)"
  - "ideal_percent: 40+30+20+10 = 100 totaliza no production YAML (assert no verify pass)"
  - "Posts seedados com scraped_at == now (DB fresh por default; tests que precisam de stale fazem UPDATE explicito)"

patterns-established:
  - "pytest.importorskip(mod_path) no module-level: cobre todo o arquivo se o modulo do plan futuro nao existe ainda"
  - "Helpers _set_theme/_get_theme via sqlite3 direto (nao via repo) em testes de pillars: mantem teste self-contained"
  - "Fixture populated_db retorna Path (mesma shape de fresh_db) — drop-in replacement onde precisa de dados seedados"

requirements-completed: []  # Wave 0 scaffolding — RZON-01..05 sao claimed pelos Plans 02-05 que implementam

duration: ~30min
completed: 2026-05-15
---

# Plan 02a-01: Test Infrastructure Summary

**Wave 0 do Phase 2a: 11 arquivos novos (6 test stubs + package markers + 2 YAMLs + conftest com populated_db). pytest descobre tudo limpo via importorskip ate Waves 1-3 implementarem.**

## Performance

- **Duration:** ~30 min
- **Tasks:** 3
- **Files created:** 11
- **Files modified:** 0 (zero risco de regressao P1)
- **Tests stubs:** 6 arquivos cobrindo 42 test functions

## Accomplishments

- `app/analyst/__init__.py` + `tests/analyst/__init__.py`: package markers vazios (espelham `app/loaders/__init__.py`)
- `tests/analyst/conftest.py`: fixture `populated_db` estende `fresh_db` com 5 posts (1 por pilar + 1 unknown), 10 comments, 5 metric snapshots, todos com `scraped_at == now`
- `tests/fixtures/pilares_sample.yaml`: 4 pilares, keywords minimas para asserts previsiveis em tests
- `references/pilares.yaml`: 4 pilares producao, keywords derivadas do `linkedin-content-manager/references/perfil.md`, percentuais somam 100
- 6 test stubs com `pytest.importorskip`:
  - `test_window.py` (9 tests RZON-03 + Pitfall 1 cross-midnight + PT-BR no-travessao)
  - `test_pillars.py` (7 tests D-2a-01/02 + Pitfall 5 tie + Pitfall 6 accent)
  - `test_themes.py` (7 tests D-2a-06 + Pitfall 10 linkedin jargao)
  - `test_refusal.py` (5 tests RZON-04 + Pitfall 8 two-tier + D-2a-04 boundary 7d/8d)
  - `test_report.py` (14 tests frozen + RZON-02 schema + RZON-05 top-K + Pitfall 2 zero-posts)
  - `test_analyst_e2e.py` (4 tests RZON-01 main() + D-2a-05 refusal + Pitfall 7 timestamp)

## Task Commits

1. **Task 1: package markers + YAML configs** — `ec43969` (feat)
2. **Task 2: 4 test stubs (window/pillars/themes/refusal)** — `ef1ef7d` (test)
3. **Task 3: test_report + test_analyst_e2e stubs** — `0a5f501` (test)

## Decisions Made

- **`pytest.importorskip` em vez de `xfail strict=False`**: importorskip e mais limpo — `pytest --collect-only` mostra SKIPPED com razao explicita ("No module named 'app.analyst.window'"), enquanto xfail injetaria XFAIL marks que ainda assim coletam. importorskip casa exatamente com a transicao "modulo nao existe -> modulo existe" das Waves 1-3.
- **populated_db nao usa app.repo**: helpers Plan 03 (`insert_comment`, `record_metric_snapshot`) ainda nao tem signatures finais; conftest fica self-contained via sqlite3 direto. Quando Plans 03/04 publicarem helpers, fixture pode (opcionalmente) refactor pra usar.
- **2 YAMLs separados (fixture vs producao)**: keywords previsiveis para tests vs keywords expansivas para producao. Editar `references/pilares.yaml` em producao nao quebra tests; editar `pilares_sample.yaml` nao afeta classificacao real.

## Deviations from Plan

None — plan executado exatamente como escrito. Todos os criterios de acceptance verificados:
- `python -c "import yaml; ..."` exit 0 (YAML valido, 4 pilares, 40+30+20+10=100)
- `python -m pytest --collect-only tests/analyst -q` mostra 6 files todos SKIPPED com razao limpa
- `python -m pytest -m "not live" -x -q` continua green (suite P1 sem regressao)
- Sem travessao Unicode (`—`) em arquivos pt-BR

## Issues Encountered

None.

## Next Phase Readiness

**Wave 1 desbloqueada** — Plans 02a-02 (window/themes) e 02a-03 (pillars/refusal) podem rodar em paralelo (zero overlap de files). Cada teste SKIPPED virara PASSED progressivamente conforme cada Plan implementar seu modulo correspondente:

- `app/analyst/window.py` -> destrava `test_window.py` (Plan 02)
- `app/analyst/themes.py` + `stopwords_pt.py` -> destrava `test_themes.py` (Plan 02)
- `app/analyst/pillars.py` -> destrava `test_pillars.py` (Plan 03)
- `app/analyst/refusal.py` -> destrava `test_refusal.py` (Plan 03)
- `app/analyst/report.py` -> destrava `test_report.py` (Plan 04)
- `app/analyst/__main__.py` -> destrava `test_analyst_e2e.py` (Plan 05)

Nyquist gate aberto.

---
*Phase: 02A-estado-situacional-analyst*
*Completed: 2026-05-15*
