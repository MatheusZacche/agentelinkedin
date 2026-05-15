---
phase: 02A-estado-situacional-analyst
plan: 02
subsystem: analyst
tags: [analyst, window-status, audience-themes, pure-functions, stopwords-pt-br, parallel-wave-1]

requires:
  - phase: 02A-estado-situacional-analyst
    provides: tests/analyst/test_window.py + test_themes.py stubs (Plan 01)
provides:
  - app/analyst/window.py (WINDOW_TABLE + status_for)
  - app/analyst/stopwords_pt.py (PT_BR_STOPWORDS frozenset 177 palavras)
  - app/analyst/themes.py (tokenize + count_audience_themes)
affects: [02a-04-report]

tech-stack:
  added: []
  patterns: [pure-function-window-status, cross-midnight-OR-logic, module-level-regex-constant, frozenset-stopwords-pt-br]

key-files:
  created:
    - app/analyst/window.py
    - app/analyst/stopwords_pt.py
    - app/analyst/themes.py
  modified: []

key-decisions:
  - "WINDOW_TABLE em tuple[WindowEntry, ...] em vez de YAML configuravel (deferred ja decidido em CONTEXT — tabela e estavel)"
  - "status_for aceita `now` como parametro (nunca datetime.now() interno) — testavel sem mock de tempo"
  - "PT_BR_STOPWORDS combinado em 1 arquivo (sem split pt-BR vs LinkedIn-domain) — single source of truth, comentarios separam os blocos"
  - "_TOKEN_RE compilado no module level (precedente P1 atomic.py) — reuso entre chamadas sem overhead"
  - "tokenize aplica unidecode ANTES do regex `[a-z]{3,}` — garante ASCII (sem cedilhas) e filtra tokens curtos como ruido"

patterns-established:
  - "Pure function recebendo datetime explicito (nao datetime.now()) — facilita test sem mock"
  - "Cross-midnight em window tables: `start <= end` -> AND; `start > end` -> OR (faixa que cruza 00:00)"
  - "frozenset constants no module level (espelha app/repo.py VALID_DRAFT_STATUSES)"

requirements-completed: [RZON-03]

duration: ~20min
completed: 2026-05-15
---

# Plan 02a-02: Window + Themes Summary

**Wave 1 paralelo (1 de 2): 3 modulos PURE-FUNCTION do analyst — window status (RZON-03), audience themes, stopwords. Zero overlap com Plan 02a-03, paralelizavel.**

## Performance

- **Duration:** ~20 min
- **Tasks:** 3
- **Files created:** 3 (window.py, stopwords_pt.py, themes.py)
- **Files modified:** 0
- **Tests destravados:** 39 (32 em test_window.py + 7 em test_themes.py)

## Accomplishments

- `app/analyst/window.py`: WINDOW_TABLE (7 entradas portadas do agente v0) + `status_for(now) -> (status, message)`. Pitfall 1 (cross-midnight 23h-6h) resolvido com OR logic. PT-BR sem travessao.
- `app/analyst/stopwords_pt.py`: PT_BR_STOPWORDS frozenset com 177 palavras (~135 pt-BR padrao + ~30 LinkedIn-domain jargon Pitfall 10). Todos lowercase ASCII (post-unidecode).
- `app/analyst/themes.py`: `tokenize` (unidecode + lowercase + regex `[a-z]{3,}`) + `count_audience_themes` (Counter.most_common(top_k) filtrando stopwords).

## Task Commits

1. **Task 1: window.py (RZON-03)** — `6b235e4` (feat)
2. **Task 2: stopwords_pt.py (Pitfall 10)** — `ba39f1f` (feat)
3. **Task 3: themes.py (D-2a-06)** — `04b4dec` (feat)

## Decisions Made

- **WINDOW_TABLE como tuple Python**: deferred YAML configuravel para v2; tabela e estavel (mudou 0x em 12 meses de uso do agente v0)
- **Stopwords em 1 arquivo so**: 177 palavras nao justifica split em files separados; comentarios `# Pt-BR padrao` vs `# LinkedIn-domain` documentam estrutura
- **Min token length = 3 chars**: cobre defesa em profundidade (a/o/e ja estao em stopwords mas regex filtra antes)
- **`now` injetado, nao computado**: testes nao precisam de freezegun/monkeypatch — passa datetime literal e asserta

## Deviations from Plan

None — plan executado exatamente. Acceptance criteria todos verdes.

## Issues Encountered

None.

## Next Phase Readiness

- **Wave 1 outro: Plan 02a-03 (pillars + refusal)** continua paralelizavel — zero overlap (este plan toca pure functions, 02a-03 toca DB)
- **Wave 2 Plan 04 (report.py)** podera importar: `from app.analyst.window import status_for`, `from app.analyst.themes import count_audience_themes` direto

---
*Phase: 02A-estado-situacional-analyst*
*Completed: 2026-05-15*
