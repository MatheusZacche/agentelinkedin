---
phase: 01-coleta-funcional
plan: 01
subsystem: testing
tags: [pytest, fixtures, scaffolding, python, sqlite]

requires:
  - phase: 00-bootstrap
    provides: app/db/schema.sql, app/repo.py, tests/test_repo_smoke.py
provides:
  - pyproject.toml com pytest config + marker live + ruff/black config
  - tests/conftest.py com fixture fresh_db compartilhada
  - tests/fixtures/activity_sample.json canonical (3 posts text/image/video)
  - app/loaders/__init__.py package marker
affects: [01-02-schema-repo-cleanup, 01-03-atomic-write-helper, 01-04-dom-spike, 01-05-extract-posts, 01-06-loader-cli]

tech-stack:
  added: [pytest>=8.0 marker registration, ruff config, black config]
  patterns: [conftest-shared-fixture, canonical-json-fixture, strict-markers-gating]

key-files:
  created:
    - pyproject.toml
    - tests/conftest.py
    - tests/fixtures/activity_sample.json
    - app/loaders/__init__.py
  modified:
    - tests/test_repo_smoke.py (fixture removida, agora vem do conftest)
    - tests/__init__.py (package marker)

key-decisions:
  - "pyproject.toml sem [project]/[build-system] — repo nao e empacotavel ainda; so tool config"
  - "addopts default `-m 'not live'` — testes Playwright autenticados so rodam quando explicitamente pedido"
  - "Fixture JSON com pt-BR literal (UTF-8, nao escapado) para validar round-trip em testes futuros"

patterns-established:
  - "Conftest shared fixture: fresh_db cria SQLite com schema.sql aplicado por test (tmp_path isolation)"
  - "Canonical fixture JSON: 3 posts cobrindo media_types text/image/video + comments_list por post"
  - "Live marker gating: pytest --strict-markers + addopts skip live by default; CI nunca executa live tests"

requirements-completed: []

duration: ~15min
completed: 2026-05-15
---

# Plan 01-01: Test Infrastructure Summary

**pytest config registrada com marker `live`, fixture fresh_db extraida pra conftest, e fixture JSON canonical com 3 posts pronta pro loader.**

## Performance

- **Duration:** ~15 min
- **Tasks:** 3
- **Files created:** 4 (pyproject.toml, conftest.py, activity_sample.json, app/loaders/__init__.py)
- **Files modified:** 2 (test_repo_smoke.py, tests/__init__.py)

## Accomplishments

- pyproject.toml registra marker `live` com `--strict-markers` (Wave 1 spike pode rodar `pytest -m live` sem colidir)
- fixture `fresh_db` agora vive em `tests/conftest.py` e e auto-injetada — Waves 2/3 reusam sem duplicar
- `tests/fixtures/activity_sample.json` traz 3 posts canonical (text/image/video) + comments_list com `is_reply=0` (D-07)
- `app/loaders/__init__.py` pronto pra Wave 3

## Task Commits

1. **Task 1: pyproject.toml** — `88aac38` (feat)
2. **Task 2: extract fresh_db → conftest** — `c2a38fc` (refactor)
3. **Task 3: activity fixture + loaders marker** — `4d3270c` (test)

## Files Created/Modified

- `pyproject.toml` — pytest/ruff/black config; marker `live` registrado
- `tests/conftest.py` — fixture `fresh_db(tmp_path) -> Path` compartilhada
- `tests/fixtures/activity_sample.json` — 3 posts (text/image/video) + comentarios; pt-BR literal UTF-8
- `app/loaders/__init__.py` — package marker vazio
- `tests/test_repo_smoke.py` — definicao inline da fixture removida (agora via conftest)
- `tests/__init__.py` — package marker

## Decisions Made

- **Sem `[project]`/`[build-system]` em pyproject.toml**: repo nao e empacotavel ainda; manter so tool config evita ruido
- **Default skip de live tests** via `addopts = "-m 'not live'"`: dev rodando `pytest` nunca tenta Playwright autenticado por engano

## Deviations from Plan

None — plan executado exatamente como escrito.

## Issues Encountered

- pytest nao estava instalado no Python 3.14 ao retomar sessao; resolvido com `python -m pip install pytest` (esta em requirements.txt, so faltava install)

## Next Phase Readiness

- **Wave 0 paralela liberada**: 01-02 (schema/repo) e 01-03 (atomic write helper) podem rodar em paralelo
- **Wave 1 gated**: 01-04 (DOM spike) precisa do marker `live` registrado — pronto
- **Wave 3**: loader test em 01-06 podera consumir `activity_sample.json` + `fresh_db` direto

---
*Phase: 01-coleta-funcional*
*Completed: 2026-05-15*
