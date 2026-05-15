---
phase: 01-coleta-funcional
plan: 02
subsystem: database
tags: [sqlite, view, engagement, repo, sql, dedupe, idempotency]

requires:
  - phase: 00-bootstrap
    provides: app/db/schema.sql (tables posts/post_metrics/comments_received), app/repo.py
  - phase: 01-01-test-infra
    provides: tests/conftest.py (fresh_db fixture)
provides:
  - VIEW post_engagement (D-09 formula em SQL, calibravel sem refactor)
  - idx_post_metrics_post_captured (suporta window scan da VIEW)
  - record_metric_snapshot (UNICO entry-point para post_metrics, dedupe builtin D-11)
  - insert_comment (idempotente via INSERT OR IGNORE no PK, D-12)
  - 5 testes cobrindo METRICS-03 (formula, latest-snapshot, NULL/low floor, JOIN exclui posts sem metrics)
affects: [01-05-extract-posts, 01-06-loader-cli, 02a-analyst, 06-learning-loop]

tech-stack:
  added: []
  patterns: [sql-view-for-derived-metrics, choke-point-dedupe, insert-or-ignore-idempotency, window-function-latest-row]

key-files:
  created:
    - tests/test_view_post_engagement.py
  modified:
    - app/db/schema.sql (VIEW + index)
    - app/repo.py (record_metrics deletado; record_metric_snapshot + insert_comment adicionados)

key-decisions:
  - "record_metrics DELETADO (nao wrapped): zero callers in-tree + manter wrapper convidaria bypass do dedupe D-11 em P2a/scripts"
  - "Engagement como VIEW em vez de coluna populada: P6 recalibra pesos editando uma linha SQL, nao refactor Python"
  - "Floor de impressions = 100 (NULLIF + MAX scalar): protege contra ratio inflacionado em posts novos com impressions baixa/NULL"

patterns-established:
  - "Choke-point dedupe: regra (skip se ultimos 24h tem valores identicos) vive DENTRO do repo, callers nao podem bypass"
  - "VIEW para metrica derivada: formula calibravel em SQL, indexada via idx_post_metrics_post_captured"
  - "INSERT OR IGNORE para idempotencia por PK natural (comment_id)"

requirements-completed: [METRICS-03]

duration: ~25min
completed: 2026-05-15
---

# Plan 01-02: Schema + Repo Cleanup Summary

**VIEW post_engagement materializa formula calibravel em SQL, record_metric_snapshot e o choke-point unico para metrics com dedupe builtin, e insert_comment fica pronto pro loader.**

## Performance

- **Duration:** ~25 min
- **Tasks:** 3
- **Files created:** 1 (tests/test_view_post_engagement.py)
- **Files modified:** 2 (app/db/schema.sql, app/repo.py)
- **Tests added:** 5 (todos verdes)

## Accomplishments

- **VIEW post_engagement** com formula `(reactions + 5*comments + 10*shares) / NULLIF(MAX(COALESCE(impressions,0), 100), 0)` — pesos calibraveis em P6
- **idx_post_metrics_post_captured** suporta window function como single-index scan
- **record_metric_snapshot** substitui record_metrics com dedupe semantico no choke-point (skip se ultimos 24h identicos)
- **insert_comment** com INSERT OR IGNORE — idempotente, retorna bool pro loader contabilizar inserted vs duplicate
- **5 testes** cobrem latest-snapshot, formula, NULL floor, low-impressions floor, JOIN exclui posts sem metrics

## Task Commits

1. **Task 1: schema VIEW + index** — `30d7eb0` (feat)
2. **Task 2: repo.py refactor** — `4dd16a8` (refactor)
3. **Task 3: 5 view tests** — `37c23e4` (test)

## Files Created/Modified

- `app/db/schema.sql` — VIEW post_engagement com CTE + ROW_NUMBER OVER; index composto (post_id, captured_at DESC)
- `app/repo.py` — record_metrics deletado; record_metric_snapshot adicionado (D-11 dedupe builtin); insert_comment adicionado (D-12 INSERT OR IGNORE)
- `tests/test_view_post_engagement.py` — 5 testes AAA validando METRICS-03

## Decisions Made

- **Deletar `record_metrics` em vez de wrap**: zero callers in-tree (`grep -rn` confirmou), e manter wrapper convidaria callers futuros a passar metricas sem dedupe. Surface area zero > backwards-compat ilusoria
- **Floor 100 hardcoded na VIEW**: numero literal melhor que CAST/variavel em v1; P6 troca uma linha se calibracao mostrar 100 e baixo demais
- **Formula com pesos 1/5/10** documentada como arbitraria no comentario do schema — recalibrar quando houver dados reais (Phase 6)

## Deviations from Plan

None — plan executado exatamente como escrito. Acceptance criteria cobertos:
- `def record_metrics(` count = 0 (deletado)
- `def record_metric_snapshot` count = 1
- `def insert_comment` count = 1
- `INSERT OR REPLACE INTO post_metrics` count = 0
- `INSERT OR IGNORE INTO comments_received` count = 1
- `python -m pytest -m "not live" -v` → 8 passed (3 smoke + 5 view)

## Issues Encountered

None.

## Next Phase Readiness

- **Wave 0 paralela**: 01-03 (atomic write helper) pode rodar a qualquer momento (independente)
- **Wave 1**: 01-04 DOM spike depende so do marker `live` (ja registrado em 01-01)
- **Wave 2 (01-05)** podera chamar `repo.record_metric_snapshot` e `repo.insert_comment` direto
- **Wave 3 (01-06 loader)** tem o gateway completo + VIEW pra ler engagement quando precisar testar idempotencia

---
*Phase: 01-coleta-funcional*
*Completed: 2026-05-15*
