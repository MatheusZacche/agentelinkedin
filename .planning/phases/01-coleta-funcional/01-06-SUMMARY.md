---
phase: 01-coleta-funcional
plan: 06
subsystem: database
tags: [loader, sqlite, idempotency, dedupe, cli, etl, dataclass-frozen]

requires:
  - phase: 01-01-test-infra
    provides: tests/conftest.py (fresh_db), tests/fixtures/activity_sample.json, app/loaders/__init__.py
  - phase: 01-02-schema-repo-cleanup
    provides: repo.upsert_post / record_metric_snapshot (D-11 dedupe builtin) / insert_comment (D-12)
provides:
  - app/loaders/activity.py com LoadReport frozen + load_activity_json (D-10)
  - scripts/load_run.py CLI (D-04 pure ETL, T-03 path validation)
  - 10 unit tests cobrindo idempotencia, dedupe semantico, window expiration, INSERT OR IGNORE, abort conditions, frozen immutability
affects: [02a-analyst, 03-analise]

tech-stack:
  added: []
  patterns: [frozen-dataclass-report, delegated-dedupe, defense-in-depth-loader, sys-path-insert-script]

key-files:
  created:
    - app/loaders/activity.py
    - scripts/load_run.py
    - tests/test_loader_activity.py
  modified: []

key-decisions:
  - "Loader delega snapshot+dedupe ao repo.record_metric_snapshot (D-11 enforced at choke-point) em vez de re-implementar"
  - "LoadReport e frozen dataclass com warnings: tuple[str, ...] (nao list) — frozen-safe, hashable, equality semantica gratis"
  - "Defense-in-depth no loader: missing critical fields -> warning + skip post (NAO raise); preferimos load parcial a hard fail no UAT"
  - "Removido from __future__ import annotations no loader: na verificacao de tipo de retorno (inspect.signature), Python 3.14+ nativo basta"
  - "load_run.py adiciona sys.path.insert pro rootdir: permite `python scripts/load_run.py` direto sem precisar pip install -e ."

patterns-established:
  - "Frozen LoadReport com property succeeded: contrato auditavel sem mutacao acidental"
  - "Loader como pure ETL (D-04): zero imports de playwright, zero SQL direto, toda persistencia via app.repo"
  - "tuple para colecoes em frozen dataclass (RESEARCH.md recommendation)"

requirements-completed: [SCRAPE-03, METRICS-01, METRICS-02]

duration: ~30min
completed: 2026-05-15
---

# Plan 01-06: Loader CLI Summary

**Loader app/loaders/activity.py com LoadReport frozen delega snapshot+dedupe ao repo (D-11 choke-point), load_run.py CLI faz pure ETL sem playwright, 10 tests verdes cobrindo idempotencia e dedupe semantico em 3 cenarios.**

## Performance

- **Duration:** ~30 min
- **Tasks:** 4 (3 implementacao + 1 gate)
- **Files created:** 3 (app/loaders/activity.py, scripts/load_run.py, tests/test_loader_activity.py)
- **Tests added:** 10 (todos verdes)

## Accomplishments

- `LoadReport` frozen dataclass (D-10) com `warnings: tuple[str, ...]`, `aborted_reason`, e property `succeeded`
- `load_activity_json(json_path, db_path, *, dedupe_window_hours=24) -> LoadReport` — pure ETL
- Snapshot dedupe DELEGADO a `repo.record_metric_snapshot` — loader nao tem SELECT/INSERT direto em `post_metrics` (D-11 choke-point enforcement verificavel via grep)
- Comments via `repo.insert_comment` (INSERT OR IGNORE), conta `comments_inserted` vs `comments_skipped_duplicate`
- CLI `scripts/load_run.py` com `--run/--db/--dedupe-window-hours`, T-03 path validation, exit codes 0/4
- Defense-in-depth: missing critical fields (post_id/url/posted_at/text) -> warning + skip (NAO raise)
- T-06 mitigation: text > 6000 chars truncado + warning

## Task Commits

1. **Task 1: loader module** — `45a76d3` (feat)
2. **Task 2: CLI wrapper** — `4c36759` (feat)
3. **Task 3: 10 loader tests** — `b97fd53` (test)
4. **Task 4: D-04 boundary gate** — sem commit (verificacao grep, codigo ja conforme nas Tasks 1-2)

## Files Created/Modified

- `app/loaders/activity.py` — LoadReport + load_activity_json + helpers
- `scripts/load_run.py` — CLI thin wrapper com sys.path.insert pra rodar direto
- `tests/test_loader_activity.py` — 10 tests AAA, reusa fixture fresh_db (conftest) e activity_sample.json (Plan 01-01)

## Decisions Made

- **Removido `from __future__ import annotations` no loader**: na verificacao do plan (`sig.return_annotation is LoadReport`), future annotations vira string e quebra `is` check. Python 3.14 dispensa o future import; mantive nos outros modulos pra consistencia
- **`sys.path.insert(0, parent)` em load_run.py**: o repo nao tem pyproject `[project]` (nao e empacotavel), entao `python scripts/load_run.py` precisa de path manipulation. Padrao comum em monorepos
- **Defense-in-depth em vez de raise**: posts faltando campos criticos sao skippados com warning. Filosofia: load parcial > hard fail, especialmente em UAT onde JSON pode ter ruido
- **`tuple[str, ...]` em vez de `list[str]` para warnings**: frozen dataclass exige immutability dos fields tambem; tuple e hashable e da equality gratis

## Deviations from Plan

None — plan executado exatamente. Todos os criterios cobertos:
- `@dataclass(frozen=True)` count = 1
- `repo.upsert_post` count = 1, `repo.record_metric_snapshot` count = 3, `repo.insert_comment` count = 2
- SQL direto em loader = 0; playwright imports em loader+CLI = 0; f-string SQL = 0
- 10 testes verdes em 1.6s

## Issues Encountered

- **Import error inicial em scripts/load_run.py**: `python scripts/load_run.py` nao achava `app/` (PYTHONPATH nao inclui parent automaticamente quando se roda script direto). Resolvido com `sys.path.insert(0, Path(__file__).resolve().parent.parent)`. Padrao bem aceito; alternativa seria criar pyproject `[project]` e `pip install -e .` mas e fora do escopo desta phase
- **`from __future__ import annotations` quebrava verify**: PEP 563 torna annotations strings em runtime; `inspect.signature(...).return_annotation is LoadReport` falha (compara string com classe). Removi o future import (Python 3.14 native types fornecem mesmo benefit em runtime)

## Next Phase Readiness

- **Plan 01-06 fechado** — Wave 3 completa em isolation (sem 04/05)
- **Plans 01-04 + 01-05 ainda gated** em login interativo do LinkedIn:
  - 01-04 (DOM spike) precisa de `python scripts/setup_session.py` rodado pelo usuario + `.browser_profile/` populado + Playwright MCP autenticado para inspecionar selectors
  - 01-05 (extract-posts) consome `references/dom-selectors.md` gerado por 01-04
- **Pipeline parcialmente funcional**: assim que 04+05 forem completados (apos sessao do usuario), pipeline end-to-end roda: `scrape_my_activity.py` -> `runs/<slug>/activity.json` -> `load_run.py` -> SQLite populado
- **Phase 2a (analyst)** pode comecar a ser planejada — o loader pronto significa que SELECT da VIEW `post_engagement` retornara dados assim que houver scrape

---
*Phase: 01-coleta-funcional*
*Completed: 2026-05-15 (4/6 plans done; 2 gated em ferramentas interativas)*
