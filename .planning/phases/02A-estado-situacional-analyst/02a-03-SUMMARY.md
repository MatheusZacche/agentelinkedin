---
phase: 02A-estado-situacional-analyst
plan: 03
subsystem: analyst
tags: [analyst, pillar-classification, db-stale-detection, yaml-config, parallel-wave-1]

requires:
  - phase: 02A-estado-situacional-analyst
    provides: tests/analyst/test_pillars.py + test_refusal.py stubs (Plan 01), references/pilares.yaml (Plan 01)
  - phase: 01-coleta-funcional
    provides: app/repo.py:_connect gateway, posts.theme column
provides:
  - app/analyst/pillars.py (load + classify + backfill)
  - app/analyst/refusal.py (check_db_state two-tier)
affects: [02a-04-report, 02a-05-cli-e2e]

tech-stack:
  added: []
  patterns: [yaml-safe-load-with-schema-validation, two-tier-refusal-with-julianday, executemany-batch-update-with-null-guard, integer-row-index-row-factory-agnostic]

key-files:
  created:
    - app/analyst/pillars.py
    - app/analyst/refusal.py
  modified: []

key-decisions:
  - "backfill_themes recebe `conn` ja aberta (caller commit) — mais testavel + reusable; report.py pode usar mesma conn pra outras queries"
  - "Integer row index nas rows do backfill (r[0], r[1]) em vez de r['post_id']/r['text'] — funciona com qualquer row_factory; tests usam sqlite3.connect default (tuple), produção via _connect usa Row"
  - "WHERE theme IS NULL aparece tanto no SELECT quanto no UPDATE — defense-in-depth contra race conditions (D-2a-02)"
  - "SQL date arithmetic via julianday em vez de Python datetime parse (Pitfall 8 — evita ISO Z-suffix bug que ja apareceu em repo.py)"
  - "Schema validation explicit (_validate_pilares_schema) em vez de implicit KeyError — mensagens actionable apontam para o pilar problematico"

patterns-established:
  - "yaml.safe_load + schema validation explicit em load_*: T-2a-01 + actionable errors"
  - "Two-tier DB probe (empty antes de stale): protege contra NULL em MAX em DB vazio"
  - "executemany batch UPDATE com WHERE preservation: D-2a-02 + race safety em 1 query"
  - "Integer row index quando funcao recebe conn arbitraria: row_factory-agnostic"

requirements-completed: [RZON-04]

duration: ~25min
completed: 2026-05-15
---

# Plan 02a-03: Pillars + Refusal Summary

**Wave 1 paralelo (2 de 2): 2 modulos DB-BACKED — pillar classification + persistencia (D-2a-01..03) e refusal detection (RZON-04 + D-2a-04, Pitfall 8).**

## Performance

- **Duration:** ~25 min
- **Tasks:** 2
- **Files created:** 2 (pillars.py, refusal.py)
- **Files modified:** 0
- **Tests destravados:** 12 (7 em test_pillars.py + 5 em test_refusal.py)

## Accomplishments

- `app/analyst/pillars.py`: 3 funcoes:
  - `load_pilares(yaml_path)`: yaml.safe_load + `_validate_pilares_schema` (T-2a-01 mitigation) + normaliza keywords via unidecode+lowercase
  - `classify_text(text, pilares)`: regex `\b<kw>\b` sobre texto normalizado. Pitfall 5 tie-break determinístico via sorted (score desc, name asc); empate -> 'unknown'
  - `backfill_themes(conn, pilares)`: SELECT theme IS NULL + executemany UPDATE com WHERE preservation (D-2a-02 defense-in-depth)
- `app/analyst/refusal.py`: `check_db_state(db_path) -> (status, info)`:
  - Tier 1 (empty): SELECT COUNT antes de MAX (Pitfall 8)
  - Tier 2 (stale): SQL julianday arithmetic — evita Python ISO Z-suffix parse
  - D-2a-04 strict boundary: 7d ok, 8d stale

## Task Commits

1. **Task 1: pillars.py (D-2a-01/02/03)** — `3e742b9` (feat)
2. **Task 2: refusal.py (RZON-04 + Pitfall 8)** — `6358362` (feat)

## Decisions Made

- **`backfill_themes` recebe conn ja aberta**: caller (report.py em Plan 04) abre via `_connect`, passa pra backfill, depois usa a mesma conn pra outras queries. Mais testavel (testes injetam sqlite3.connect direto) e mais reusable.
- **Integer row index (r[0]/r[1]) em backfill**: o test usa `sqlite3.connect` direto (default tuple row_factory). Em producao, `_connect` usa `Row`. Usar integer index funciona em ambos — descobri via test fail (`r["text"]` deu TypeError) e corrigi pra row_factory-agnostic.
- **Defense-in-depth no UPDATE**: WHERE theme IS NULL aparece no SELECT E no UPDATE. Race condition entre eles (outro processo gravando theme) seria rara mas o codigo nao toleraria; SQL preserva.
- **Schema validation antes de usar**: `_validate_pilares_schema` levanta com mensagem "pilar X: 'keywords' ausente" em vez de KeyError stack trace ofuscado.

## Deviations from Plan

**1. Auto-fix em backfill_themes**: plan original usava `r["post_id"]` e `r["text"]`. Test usa `sqlite3.connect(populated_db)` que tem default row_factory tuple — string indexing falhou. Corrigi pra integer index. Documentado como pattern "row_factory-agnostic".

## Issues Encountered

- **TypeError em test_backfill_themes_updates_null_only primeira tentativa**: row_factory tuple no test vs Row em producao. Resolvido sem mudar test (mais limpo manter test self-contained sem setar row_factory). Patch foi minimal (2 chars: `["text"]` -> `[1]`, `["post_id"]` -> `[0]`).

## Next Phase Readiness

- **Wave 1 COMPLETA**: Plans 02a-02 e 02a-03 ambos verdes, paralelos confirmados (zero overlap).
- **Wave 2 (Plan 04 report.py) desbloqueada**: vai consumir `load_pilares`, `classify_text`, `backfill_themes`, `check_db_state`, `status_for`, `count_audience_themes`.
- Suite atual: 39 (window+themes) + 12 (pillars+refusal) + tests de P1 — todos verdes; restam apenas test_report.py + test_analyst_e2e.py SKIPPED ate Waves 2/3.

---
*Phase: 02A-estado-situacional-analyst*
*Completed: 2026-05-15*
