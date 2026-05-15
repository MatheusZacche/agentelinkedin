---
phase: 02A-estado-situacional-analyst
plan: 04
subsystem: analyst
tags: [analyst, situacao-report, frozen-dataclass, sql-aggregations, top-k, wave-2]

requires:
  - phase: 02A-estado-situacional-analyst
    provides: window.py, themes.py, stopwords_pt.py (Plan 02), pillars.py, refusal.py (Plan 03), pilares.yaml (Plan 01)
  - phase: 01-coleta-funcional
    provides: VIEW post_engagement (D-09), app/repo.py:_connect
provides:
  - app/analyst/report.py com SituacaoReport frozen + build()
affects: [02a-05-cli-e2e]

tech-stack:
  added: []
  patterns: [top-level-frozen-dict-internals, sql-aggregations-over-python-loops, weekday-portuguese-tuple-constant, severity-thresholds-as-named-constants, hook-lexical-grouping-v1-deferred-to-p3, julianday-coalesce-fallback]

key-files:
  created:
    - app/analyst/report.py
  modified: []

key-decisions:
  - "Top-level SituacaoReport frozen mas campos compostos sao dict/tuple-of-dict — testes (Plan 01) ja foram escritos com dict access (entry['percent']), manter dict casa 1:1 com JSON output sem conversao"
  - "Audience themes Open Question 3 implementacao: COALESCE(cr.posted_at, p.posted_at) — usa idade do comment quando disponivel (RESOLVED), fallback pra idade do post quando cr.posted_at e NULL (P1 schema permite NULL)"
  - "backfill_themes corre como Step 0 — garante classify_text aplicado antes de queries distribution/top_K (sem isso, posts NULL apareceriam como 'unknown' na agregacao)"
  - "Severity thresholds module-level: _SEVERITY_HIGH_THRESHOLD=-10, _SEVERITY_MEDIUM_THRESHOLD=-5 — Discretion explicit no codigo"
  - "Hook pattern grouping lexical (first-line truncated 200 chars) — Pitfall 9 v1; P3 calibra com analytics"
  - "tuple[dict, ...] em vez de list para collections — frozen-safe, hashable, espelha LoadReport.warnings"

patterns-established:
  - "Top-level frozen dataclass + dict/tuple internals: alinha shape Python com shape JSON sem conversao asdict"
  - "Constantes nomeadas para thresholds em vez de magic numbers: _SEVERITY_HIGH_THRESHOLD"
  - "COALESCE pra fallback de coluna NULL: idade comment vs idade post"
  - "Step 0 = backfill antes das queries: garante consistencia downstream"

requirements-completed: [RZON-02, RZON-05]

duration: ~30min
completed: 2026-05-15
---

# Plan 02a-04: Report Assembly Summary

**Wave 2: SituacaoReport frozen + build() orchestration. Fecha RZON-02 (schema completo 14 chaves) e RZON-05 (top-K excluindo unknown).**

## Performance

- **Duration:** ~30 min
- **Tasks:** 2 (combinados em 1 implementation pass; ver Deviations)
- **Files created:** 1 (app/analyst/report.py, ~250 linhas)
- **Files modified:** 0
- **Tests destravados:** 14 em test_report.py

## Accomplishments

- `app/analyst/report.py`:
  - `SituacaoReport` top-level `@dataclass(frozen=True)` com 14 campos (schema D-2a-07/08 completo)
  - `build(db_path, pilares_path, now, *, top_k=5)` orquestra 9 steps:
    0. load_pilares + backfill_themes
    1. days_since_last_scrape (julianday)
    2. last_post + days_since_last_post
    3. pillar_distribution_30d (5 chaves: 4 pilares + unknown) com Pitfall 2 guard
    4. gaps filtrados (<-5%) com severity high/medium
    5. top_k_posts excluindo unknown (Query 3, RZON-05)
    6. top_hooks_30d lexical grouping (Pitfall 9 v1)
    7. audience_themes via COALESCE(cr.posted_at, p.posted_at)
    8. window_status via status_for(now)
    9. weekday_pt em portugues

## Task Commits

1. **Tasks 1+2: dataclass + build combinados** — `50f4fd7` (feat)

## Decisions Made / Deviations from Plan

**Deviation 1: Dataclasses aninhadas viraram dicts**
- Plan original propunha PillarStats/LastPost/TopKPost/GapEntry/HookPattern/ThemeWord como frozen dataclasses aninhadas
- Mas test_report.py (escrito em Plan 01) ja usa dict access: `entry["percent"]`, `entry.keys()`, `for entry in dist.values()`
- **Escolha:** Manter top-level SituacaoReport frozen mas internals como dict/tuple-of-dict. Casa direto com JSON output. Sem mudar nenhum test.
- **Impact:** Negligible — top-level imutabilidade preservada; performance idêntica; menor overhead de conversao asdict.

**Deviation 2: Open Question 3 implementation refinado**
- Plan citava RESEARCH recommendation: filtrar audience_themes por `cr.posted_at` (comment age)
- Schema P1 permite `comments_received.posted_at = NULL` em alguns casos legacy
- **Escolha:** `COALESCE(cr.posted_at, p.posted_at)` — usa comment age quando disponivel, fallback pra post age. Resiliente sem perder semantica.

**Deviation 3: Tasks 1 e 2 combinados em 1 commit**
- Plan separava (Task 1 = dataclasses, Task 2 = build). Mas codigo e curto e coeso; manter 1 arquivo + 1 commit reduz overhead de revisao.

## Issues Encountered

None — testes verdes na primeira execucao.

## Next Phase Readiness

- **Wave 3 (Plan 02a-05 CLI/E2E) desbloqueada**: __main__.py vai importar `from app.analyst.report import build` + `from app.analyst.refusal import check_db_state`, serializar via `dataclasses.asdict(report)` + `json.dumps`, e gravar no `data/runs/<timestamp>/`.
- Suite atual: P1 + Wave 0 + Wave 1 + Wave 2 todos verdes; resta apenas test_analyst_e2e.py (4 tests) ate Plan 05.

---
*Phase: 02A-estado-situacional-analyst*
*Completed: 2026-05-15*
