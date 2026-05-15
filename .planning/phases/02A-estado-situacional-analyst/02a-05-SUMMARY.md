---
phase: 02A-estado-situacional-analyst
plan: 05
subsystem: analyst
tags: [analyst, cli, e2e, exit-codes, refusal-json, situacao-output, wave-3, manual-checkpoint]

requires:
  - phase: 02A-estado-situacional-analyst
    provides: app/analyst/report.py (Plan 04), refusal.py (Plan 03), atomic.py (P1)
  - phase: 01-coleta-funcional
    provides: app/scrapers/atomic.write_json_atomic
provides:
  - app/analyst/__main__.py CLI executavel via `python -m app.analyst`
affects: [02b-strategist]  # Strategist em P2b le data/situacao-latest.json

tech-stack:
  added: []
  patterns: [stdout-utf8-buffer-windows-fallback, copy-latest-after-atomic-write, refusal-stdout-only-no-latest-write]

key-files:
  created:
    - app/analyst/__main__.py
  modified: []

key-decisions:
  - "Bug Windows cp1252 fix: _print_json escreve via sys.stdout.buffer UTF-8 direto; fallback pra print quando capsys (pytest) wraps stdout (AttributeError)"
  - "Refusal NAO escreve situacao-latest.json (Open Q5 RESOLVED) — strategist em P2b detecta refusal via missing/stale latest, melhor que propagar silenciosamente"
  - "Path validation soft (workspace OR home) — single-user CLI local; hard rejection apenas se escapa ambos"
  - "Sucesso: atomic write + shutil.copyfile (D-2a-09 — Windows compat, nao symlink)"
  - "now tz-aware via ZoneInfo('America/Sao_Paulo') — injetado no build() pra TZ ficar explicit no JSON"

patterns-established:
  - "UTF-8 buffer stdout fallback: contorna cp1252 default no Windows pra JSON com pt-BR"
  - "Refusal-first + early return: check_db_state antes de qualquer trabalho (Pitfall 8)"
  - "asdict() pra serializar frozen dataclass top-level — campos compostos ja sao dict/tuple-of-dict, output 1:1"

requirements-completed: [RZON-01]

duration: ~25min
completed: 2026-05-15
---

# Plan 02a-05: CLI + E2E Summary

**Wave 3: CLI executavel `python -m app.analyst` ponta a ponta. Smoke real contra DB do P1 produziu situacao.json valido (12 posts, sexta, SECUNDARIA, last_post 21d atras).**

## Performance

- **Duration:** ~25 min (incluindo auto-fix Windows cp1252)
- **Tasks:** 1 (codigo) + 1 (checkpoint manual — em aberto)
- **Files created:** 1 (app/analyst/__main__.py)
- **Files modified:** 0
- **Tests destravados:** 4 em test_analyst_e2e.py

## Accomplishments

- `app/analyst/__main__.py`: CLI thin wrapper com argparse (--db, --pilares, --top-k, --output-root)
- Refusal-first: `check_db_state` antes do `build` (Pitfall 8)
- Refusal payload em stdout JSON + exit 5; NAO escreve `situacao-latest.json` (Open Q5)
- Sucesso: `build()` -> `asdict()` -> `write_json_atomic(runs/<ts>/)` -> `shutil.copyfile(latest)`
- Pitfall 7: timestamp em `%Y-%m-%d-%H%M%S` (segundos) — testado por 2 runs consecutivos
- Path validation T-2a-06 soft scope (workspace OR home)

## Task Commits

1. **Task 1: CLI + bug fix** — `f1a4d64` (feat)

## Decisions Made / Deviations

**Auto-fix 1: Windows cp1252 stdout encoding**
- Issue: `print(json.dumps(payload, ensure_ascii=False))` crasha em Windows porque default cp1252 do stdout nao codifica pt-BR (`UnicodeEncodeError` em posicao 5061-5062)
- Fix: helper `_print_json` escreve via `sys.stdout.buffer.write(text.encode("utf-8"))` direto. Fallback pra `print()` quando capsys (pytest) wraps stdout (AttributeError em `.buffer`).
- Found during: smoke real `python -m app.analyst` apos tests verdes (tests usam capsys que nao bate em cp1252)
- Files modified: app/analyst/__main__.py
- Verification: smoke run subsequente OK; tests continuam verdes

## Smoke E2E Output (Task 5 do 01-04 / Phase Success Criterion #1 do 2a)

```
python -m app.analyst
```

Resultado:
- Exit code 0
- `data/runs/2026-05-15-122114/situacao.json` criado
- `data/situacao-latest.json` criado (copia)
- Stdout: JSON valido com `status="ok"`, `weekday_pt="sexta"`, `window_status="SECUNDARIA"`, `days_since_last_post=21`, `last_post.pilar="bi_dados"`
- Observacao: pillar_distribution_30d mostrou 1 post bi_dados, 0 nos outros 4 pilares — apenas 1 dos 12 posts caiu dentro da janela de 30d (os outros 11 sao mais antigos). Comportamento correto pelo schema D-2a-07.

Pipeline E2E:
```
scrape (P1) -> JSON -> load_run (P1) -> SQLite -> analyst (P2a) -> situacao.json
```

Funciona end-to-end. Wave 3 fechada.

## Pendencias

**Task 2 do Plan 05 (checkpoint manual, autonomous: false):** Usuario executa as 6 verificacoes documentadas no plan `how-to-verify` e responde `approved` ou descreve divergencia. Em particular:
- Verificacao 1 (sucesso E2E): ✅ rodado por mim, exit 0 + arquivos criados
- Verificacao 2 (schema human-readable): aberta — usuario abre `data/situacao-latest.json` e confere mojibake/datas/pt-BR
- Verificacao 3 (refusal em DB stale): aberta — UPDATE scraped_at -8d + rerun
- Verificacao 4 (restore + rerun): aberta — UPDATE scraped_at = now + rerun
- Verificacao 5 (pillar classification spot-check): aberta — manual review dos 12 posts
- Verificacao 6 (full test suite): ✅ rodado por mim, 136 tests verdes

## Next Phase Readiness

- **Phase 2a 5/5 plans done** (pendente apenas checkpoint manual)
- **Phase 2b (drafts pipeline)** desbloqueada conceitualmente — vai consumir `data/situacao-latest.json` via strategist
- Re-run idempotency: rodar `python -m app.analyst` 2x consecutivos cria 2 dirs distintos em `data/runs/` (Pitfall 7 OK) e sobrescreve `situacao-latest.json` (D-2a-09 OK)

---
*Phase: 02A-estado-situacional-analyst*
*Completed: 2026-05-15 (Task 1 codigo; Task 2 checkpoint manual pendente)*
