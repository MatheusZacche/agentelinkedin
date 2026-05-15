---
phase: 01-coleta-funcional
plan: 05
subsystem: scraper
tags: [playwright, extract-posts, comments, scraper, dom-parse, relative-time]

requires:
  - phase: 01-01-test-infra
    provides: pytest config + tests/conftest.py
  - phase: 01-03-atomic-write-helper
    provides: app.scrapers.atomic.write_json_atomic (save-as-you-go callback)
  - phase: 01-04-dom-spike
    provides: references/dom-selectors.md (selectors REAIS validados)
provides:
  - scripts/scrape_my_activity.py com _extract_posts orchestrator + 5 parsers (_parse_count, _parse_metrics_label, _parse_relative_time, _detect_media_type, _expand_see_more)
  - _extract_top_level_comments com URN guard (D-12)
  - _on_post_extracted_factory (save-as-you-go via write_json_atomic)
  - 38 unit tests (12 _parse_count + 8 _parse_metrics_label + 11 _parse_relative_time + 7 DOM mocks)
  - Smoke E2E: 12 posts reais coletados + 15 comments URN-shaped + pipeline scrape->JSON->SQLite com idempotencia confirmada
affects: [02a-analyst, 02b-pipeline-drafts]

tech-stack:
  added: []
  patterns: [aria-label-metric-parsing, relative-time-parsing, see-more-expansion, urn-guard-d12, save-as-you-go-callback]

key-files:
  created:
    - tests/test_extract_posts.py
  modified:
    - scripts/scrape_my_activity.py (esqueleto -> implementacao completa)

key-decisions:
  - "Selectors REAIS de dom-selectors.md substituem os do plan original — plan foi escrito antes do spike e tinha 5 assumptions erradas"
  - "posted_at vem de subdesc (relativo) + parse via regex em vez de <time datetime> ISO — anotado posted_at_precision='relative' pra P6 calibrar"
  - "Metrics parseados de aria-label de buttons (3 formatos pt-BR) em vez de .inner_text() — adicionado _parse_metrics_label dedicado"
  - "comment_id URN vem de data-id no article.comments-comment-entity, format 'urn:li:comment:(activity:X,Y)' — D-12 OK sem hash fallback"
  - "_expand_see_more adicionado: 86% dos cards no spike tinham botao 'ver mais' truncando texto"
  - "Early break no run() quando scrollHeight estabiliza em 2 leituras (sentinel-by-scrolling)"
  - "--max-posts adicionado ao CLI: spike sweep usou ilimitado; scraper de producao usa cap pequeno (D-03 risk budget)"

patterns-established:
  - "Parser puro (sem Playwright) testavel em isolamento — 31 tests parametrizados sem precisar de browser"
  - "DOM mock via page.set_content + chromium_page fixture scope=module — testa orchestrator sem network"
  - "Save-as-you-go callback factory: closure encapsula `posts_so_far` + grava parcial via write_json_atomic"
  - "URN guard pattern: regex match + raise _CriticalFieldMissing — sem fallback hash que quebraria idempotency"

requirements-completed: [SCRAPE-01, SCRAPE-02, SCRAPE-03, SCRAPE-04]
phase-success-criteria-closed: ["#1 (N>=10 posts em activity.json)"]

duration: ~120min (implementation + 38 tests + smoke E2E + pipeline UAT)
completed: 2026-05-15
---

# Plan 01-05: Extract Posts Summary

**Scraper LinkedIn ponta a ponta funcionando: 12 posts reais com criticos 100% completos, 15 comments URN-shaped, pipeline scrape->JSON->SQLite com idempotencia confirmada em producao.**

## Performance

- **Duration:** ~120 min (implementacao + 38 tests + smoke + UAT pipeline)
- **Tasks:** 4 (Tasks 1a, 1b, 2, 3 done; Task 5 do 01-04 fechado aqui via smoke)
- **Files created:** 1 (tests/test_extract_posts.py)
- **Files modified:** 1 (scripts/scrape_my_activity.py — de esqueleto a scraper funcional)
- **Tests added:** 38 (31 puros + 7 DOM mocks), todos verdes em 7.4s

## Accomplishments

- **Scraper funcional contra LinkedIn real**: 12 posts coletados em smoke, 100% com criticos (post_id/url/posted_at/text)
- **5 parsers dedicados**: _parse_count (K/M), _parse_metrics_label (3 formatos pt-BR), _parse_relative_time (sem/m/a/Editado), _detect_media_type, _expand_see_more
- **D-12 idempotency garantida**: comment_id sempre URN-shaped via `data-id` no article — confirmado em 15 comments do smoke
- **Save-as-you-go funcionando**: callback grava JSON atomico por post; pipeline crash-resilient
- **Circuit breaker triplo**: pre-goto + pos-scroll + pos-extract (Pitfall 4)
- **D-04 boundary preservada**: zero imports de app.loaders no scraper; header comentario explicito
- **Pipeline E2E validado**: scrape -> JSON -> loader -> SQLite. VIEW post_engagement calcula corretamente. Re-run = 0 duplicates (D-11 + D-12 OK)

## Task Commits

1. **Task 1a + 1b + 3 combinados (scraper)** — `1d495af` (feat)
2. **Task 2 (38 tests)** — `d478662` (test)

Smoke E2E (Task 5 do 01-04) rodado inline sem commit (outputs em `runs/smoke/` que e gitignored).

## Files Created/Modified

- `scripts/scrape_my_activity.py` — esqueleto -> implementacao completa (~480 linhas)
  - 5 parsers puros + 2 funcoes Playwright (_expand_see_more, _detect_media_type) + 2 orchestrators (_parse_card, _extract_posts) + factory de callback + run/main atualizados
- `tests/test_extract_posts.py` — 38 testes (12 _parse_count + 8 _parse_metrics_label + 11 _parse_relative_time + 7 DOM mocks)

## Decisions Made (deviations from plan)

O plan 01-05 foi escrito ANTES do spike DOM (01-04) e continha 5 assumptions que o spike refutou. Adaptei cada uma:

| Plan original | Realidade do spike | Adaptacao |
|---------------|---------------------|-----------|
| `<time datetime>` no card | NAO existe em pt-BR | `_parse_relative_time` parseia "3 sem"/"1 m"/"1 a"/"1 a Editado" -> ISO aproximado |
| Metrics via `.inner_text()` | aria-label em buttons (3 formatos) | `_parse_metrics_label` parseia "Voce e mais N pessoas"/"N reacoes"/"N comentarios..."/"N compartilhamento(s)..." |
| `comment_id` em `data-urn` no item | `data-id` em `article.comments-comment-entity`, format `urn:li:comment:(activity:X,Y)` | COMMENT_URN_RE = `^urn:li:comment:` (cobre o format real) |
| Texto sempre completo no DOM | 86% dos cards tem "...ver mais" truncando | `_expand_see_more` chamado antes de extrair texto |
| Sentinel via texto "voce viu tudo" | NAO apareceu — usa scrollHeight stable | Loop em `run()` faz early break em 2 leituras iguais consecutivas |

Cada adaptacao tem justificativa empirica (snippet DOM no `references/dom-selectors.md`).

## Deviations Auto-fixed (alem das adaptacoes do plan)

**1. [Test ambiguity] test_extract_posts_raises_on_non_activity_urn -> filters_non_activity_urn**
- **Issue:** Plan dizia raise quando data-urn nao-activity; mas CARD_SELECTOR ja filtra (Pitfall 7 mitigation no nivel do seletor)
- **Fix:** Renomeei o teste pra assertir `posts == []` em vez de raise; mitigation ocorre no nivel certo
- **Files modified:** tests/test_extract_posts.py

**2. [Plan ambiguity] --max-posts adicionado ao CLI**
- **Issue:** Plan nao mencionava cap de posts; spike processou 35 (overkill pra producao)
- **Fix:** Adicionado `--max-posts` (default None=ilimitado, mas scraper usa cap em rodada de producao)
- **Files modified:** scripts/scrape_my_activity.py

## Issues Encountered

- **Plan vs realidade do spike**: 5 assumptions erradas no plan original — descobertas e corrigidas via spike (01-04). Documentadas no SUMMARY do 01-04 e adaptadas neste plan.
- **Test_extract_posts_raises_on_non_activity_urn falhou**: comportamento correto, ajustei o teste.

## Smoke E2E Output (Task 5 do 01-04 / Phase Success Criterion #1)

```
python scripts/scrape_my_activity.py --profile-slug matheuszacche \
    --max-scrolls 5 --comment-limit 10 --max-posts 12 \
    --output runs/smoke/activity.json
```

Resultado:
- **12 posts coletados** (>= 10 ✓ Phase Success Criterion #1)
- **0 criticos faltando** (post_id/url/posted_at/text completos em todos)
- **15 comments capturados** (top-level, URN-shaped)
- Distribuicao media: image=6, text=5, article=1
- Save-as-you-go OK (JSON atomico gravado por post)

Pipeline E2E:
```
python scripts/init_db.py
python scripts/load_run.py --run runs/smoke/activity.json --db data/linkedin.sqlite3
```

LoadReport: `posts_upserted=12, metrics_appended=12, comments_inserted=15, warnings=()`.

Re-run idempotency: `metrics_skipped_duplicate=12, comments_skipped_duplicate=15` ✓ (D-11 + D-12).

VIEW post_engagement top result: `(116 + 5*3 + 10*33) / 100 = 4.6100` ✓

## Next Phase Readiness

- **Phase 1 COMPLETA**: 6/6 plans done, todos os Phase Success Criteria fechados
- **Phase 2a (analyst)** desbloqueada — DB tem dados reais; `app.analyst` pode comecar a SQL queries sobre `post_engagement`
- **Operacional**: re-validacao mensal de selectors via `pytest -m live`; cap de 2 scrapes/semana
- **Re-spike**: se `pytest -m live` falhar (DOM drift), criar `scripts/_dom_spike_v6.py` (apagado pos-uso)

---
*Phase: 01-coleta-funcional*
*Completed: 2026-05-15 (6/6 plans done; Phase 1 FECHADA)*
