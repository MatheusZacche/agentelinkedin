---
phase: 01-coleta-funcional
plan: 03
subsystem: infra
tags: [atomic-write, filesystem, onedrive, crash-resilience, python, fsync]

requires:
  - phase: 01-01-test-infra
    provides: pytest config + tmp_path-based test pattern
provides:
  - app/scrapers/atomic.py::write_json_atomic (helper pure Python, sem deps externas)
  - 3 testes cobrindo create / replace / crash-recovery
affects: [01-05-extract-posts]

tech-stack:
  added: []
  patterns: [atomic-rename-write, fsync-before-replace, monkeypatch-crash-simulation]

key-files:
  created:
    - app/scrapers/atomic.py
    - tests/test_atomic_write.py
  modified: []

key-decisions:
  - "Helper como modulo proprio (app/scrapers/atomic.py) em vez de inline no scraper: testavel sem browser e reusavel se Wave 2 precisar de sub-arquivos"
  - "fsync ANTES do replace (Pitfall 2): durabilidade mesmo com OneDrive sync intervindo"
  - "Sem tratamento de IOError no helper: propagar para caller decidir (KISS)"

patterns-established:
  - "Atomic write: .tmp + fsync + os.replace (atomico cross-platform Python 3.3+)"
  - "Crash simulation em test: monkeypatch os.replace para raise; assert original intacto"
  - "Pure function helpers: sem logging/state, fica testavel < 1s"

requirements-completed: [SCRAPE-04]

duration: ~10min
completed: 2026-05-15
---

# Plan 01-03: Atomic Write Helper Summary

**Helper `write_json_atomic` com fsync+replace pronto pro scraper usar como callback de save-as-you-go, com 3 testes provando atomicidade contra crash.**

## Performance

- **Duration:** ~10 min
- **Tasks:** 2
- **Files created:** 2 (app/scrapers/atomic.py, tests/test_atomic_write.py)
- **Tests added:** 3 (todos verdes)

## Accomplishments

- `write_json_atomic(path, payload)` escreve JSON via `.tmp` + `os.fsync` + `os.replace`
- pt-BR (`ção`, `é`, `ã`) roundtripa via `ensure_ascii=False` + UTF-8 explicit
- Test crash-recovery comprova que arquivo original NAO e corrompido se `os.replace` falha
- Modulo importavel sem side effects (`from app.scrapers.atomic import write_json_atomic`)

## Task Commits

1. **Task 1: helper module** — `17862d9` (feat)
2. **Task 2: 3 tests** — `7d35508` (test)

## Files Created/Modified

- `app/scrapers/atomic.py` — `write_json_atomic` pure function (stdlib only: json/os/pathlib/typing)
- `tests/test_atomic_write.py` — 3 testes via `tmp_path` builtin fixture (sem fresh_db, e teste de FS)

## Decisions Made

- **Helper isolado em `app/scrapers/atomic.py`** em vez de inline em `scripts/scrape_my_activity.py`: testavel sem Playwright, reusavel
- **Sem `tempfile.NamedTemporaryFile`**: per RESEARCH.md Alternatives Considered, `.tmp` + `os.replace` mantem atomicidade cross-filesystem; NamedTemporaryFile criaria em /tmp e exigiria copy
- **monkeypatch.setattr("app.scrapers.atomic.os.replace", ...)** para escopar crash so ao modulo testado (evita poluir outros testes)

## Deviations from Plan

None — plan executado exatamente. Acceptance criteria cobertos:
- `os.fsync` presente
- `os.replace` chamada
- `ensure_ascii=False` presente
- 3 testes verdes
- `monkeypatch` + `pytest.raises` presentes em test de crash
- pt-BR roundtrip confirmado

## Issues Encountered

None.

## Next Phase Readiness

- **Wave 2 (01-05 extract-posts)** pode importar `write_json_atomic` direto e usar como callback save-per-post (D-05)
- **Wave 0 fechada**: 01-01, 01-02, 01-03 todos completos. Suite: 11 testes verdes
- **Wave 1 (01-04 DOM spike)** desbloqueada — precisa apenas do marker `live` (registrado em 01-01)

---
*Phase: 01-coleta-funcional*
*Completed: 2026-05-15*
