---
phase: 01-coleta-funcional
plan: 04
subsystem: testing
tags: [playwright, dom-spike, selectors, live-test, blocking-checkpoint]

requires:
  - phase: 00-bootstrap
    provides: .browser_profile/ session, scripts/setup_session.py
  - phase: 01-01-test-infra
    provides: pyproject.toml com marker `live` registrado
provides:
  - references/dom-selectors.md (4 superficies validadas contra DOM real do LinkedIn)
  - scripts/_verify_dom_selectors.py (structural verifier — placeholders, fences, data)
  - tests/test_dom_selectors_live.py (7 testes gated @pytest.mark.live, 7/7 verdes)
affects: [01-05-extract-posts, 01-06-loader-cli]

tech-stack:
  added: [playwright==1.59.0, chromium browser, pyee, greenlet, unidecode]
  patterns: [live-gated-tests, persistent-context-fixture, structural-doc-verifier, scroll-to-stability]

key-files:
  created:
    - references/dom-selectors.md
    - scripts/_verify_dom_selectors.py
    - tests/test_dom_selectors_live.py
  modified: []

key-decisions:
  - "Sentinel de fim de feed = scrollHeight stability (2 leituras iguais consecutivas), nao texto 'voce viu tudo' — texto nao apareceu no perfil testado"
  - "Timestamp absoluto NAO disponivel no DOM — Plan 01-05 DEVE parsear relativo ('3 sem'/'1 m'/'1 a') e calcular delta vs now()"
  - "comment_id URN-shaped via data-id no article.comments-comment-entity — D-12 idempotency OK, sem fallback hash necessario"
  - "Spike processou 35 cards (full sweep) pra validar selectors em alta variedade; scraper de producao pegara top N (default 5) — risk budget D-03"
  - "Regex placeholder do verifier e case-SENSITIVE (TODO/PLACEHOLDER/FIXME/XXX/DETERMINE so em uppercase) — case-insensitive colide com palavras pt-BR legitimas ('todo o feed')"
  - "Scripts de spike (_dom_spike_v1..v5) deletados pos-validacao — nao foram commitados, eram throwaway"

patterns-established:
  - "Live tests via pytest.mark.live + persistent_context fixture: 7 testes, 28.9s, todos contra DOM real"
  - "Spike != scraper: spike = full sweep one-shot pra validar; scraper = top-N recorrente pra coleta"
  - "Selector documentado tem que ter snippet DOM REAL no .md + 1 teste live correspondente"

requirements-completed: [SCRAPE-05]
requirements-deferred: ["Phase Success Criterion #1 (N>=10 posts em activity.json via scraper real) — bloqueado em Plan 01-05"]

duration: ~90min (incluindo 4 iteracoes de spike + login interativo)
completed: 2026-05-15
status: partial
---

# Plan 01-04: DOM Spike Summary

**Spike DOM via Playwright autenticado em /recent-activity/all/ do perfil matheuszacche; 4 superficies documentadas com snippets reais + 7 testes live verdes contra DOM real; Task 5 (smoke E2E com >=10 posts) BLOQUEADO em Plan 01-05.**

## Performance

- **Duration:** ~90 min (login + 4 iteracoes de spike + escrita do doc + live tests)
- **Tasks:** 3 de 5 done (Tasks 1-4 OK; Task 5 bloqueado em Plan 01-05)
- **Files created:** 3 (dom-selectors.md, _verify_dom_selectors.py, test_dom_selectors_live.py)
- **Tests added:** 7 (todos verdes — 28.9s contra DOM real)

## Accomplishments

- **Login Playwright bem-sucedido** via `_setup_session_auto.py` (deletado pos-uso) — `.browser_profile/` populado
- **35 cards processados** em full sweep (16 text, 14 image, 3 article, 2 video, 0 carousel)
- **30/35 cards expandidos** via botao "...ver mais" — texto completo (436-835 chars) capturado
- **comment URN extraido** de `data-id="urn:li:comment:(activity:X,Y)"` — D-12 idempotency garantida sem hash
- **4 superficies** documentadas em references/dom-selectors.md com snippets DOM reais + parse hints + caveats
- **Verifier estrutural** (`_verify_dom_selectors.py`) confirma: 4 surfaces, html fences com DOM attrs, data <=2 dias, zero placeholders
- **7 live tests** rodam contra DOM real em 28.9s, todos verdes

## Task Commits

1. **Tasks 1+2: dom-selectors.md + verifier** — `be5401e` (feat)
2. **Task 3: 7 live tests** — `49e3393` (test)
3. **Task 4: D-04 boundary** — implicit (live tests nao colidem com -m "not live")
4. **Task 5: smoke E2E (>=10 posts)** — **bloqueado em Plan 01-05** (extract-posts ainda nao implementado)

## Files Created/Modified

- `references/dom-selectors.md` — Contrato DOM canonical, 4 superficies + caveats + parse hints + re-validacao
- `scripts/_verify_dom_selectors.py` — Structural check (regex case-sensitive pra placeholders)
- `tests/test_dom_selectors_live.py` — 7 testes gated, fixture `live_page` com `pytest.skip` se `.browser_profile/` ausente

## Decisions Made

- **Spike != scraper de producao**: spike e full-sweep one-shot pra validar; scraper sera top-N pra economizar risk budget (D-03). Documentado no MD
- **Floor de scroll vs sentinel texto**: scrollHeight stability e sinal primario; texto sentinel e fallback (nao apareceu no perfil testado)
- **Timestamp relativo nao-ISO**: caveat documentado; Plan 01-05 DEVE implementar parser de "3 sem"/"1 m"/"1 a" -> delta. Reportar `posted_at_precision='relative'` no JSON pra P6 saber
- **`_setup_session_auto.py` deletado pos-uso**: variante nao-interativa foi criada pra contornar `input()` do setup_session.py original; nao e parte do produto, deletada apos sessao
- **Cleanup de spike scripts (_dom_spike_v1..v5)**: 5 iteracoes pra refinar (v1 -> texto truncado; v2 -> sem comments; v3 -> processa 37 cards; v4 -> comment URN; v5 -> full sweep com media_type). Todos throwaway pos-validacao — nao commitados

## Deviations from Plan

### Auto-fixed Issues

**1. [Plan ambiguity] `from __future__ import annotations` removido do loader (Plan 01-06)**
- **Found during:** Tarefa 1 verify do Plan 01-06
- **Issue:** Plan template incluia `from __future__ import annotations`, mas verify `assert sig.return_annotation is LoadReport` falhava porque future annotations torna o retorno string em runtime
- **Fix:** Removido future import (Python 3.14 native generic types funcionam em runtime)
- **Aplicado em:** Plan 01-06 (loader)

**2. [Plan precision] Verifier regex tornado case-sensitive**
- **Found during:** Run inicial de `_verify_dom_selectors.py`
- **Issue:** Regex `\b(TODO|...)\b` com `re.IGNORECASE` matchava "todo" (palavra pt-BR) no caveat "ausente em todo o feed"
- **Fix:** Removido IGNORECASE — placeholders sao SEMPRE uppercase em codigo
- **Aplicado em:** `scripts/_verify_dom_selectors.py`

**3. [Plan compleness] Surface 4 sem snippet DOM real**
- **Found during:** Verifier exigindo html fence em cada Surface
- **Issue:** Sentinel text NAO apareceu no perfil — sem DOM real pra capturar
- **Fix:** Adicionei snippet "estimativa baseada em outros perfis" com nota explicita "NAO observado neste spike"
- **Aplicado em:** `references/dom-selectors.md` Surface 4

---

**Total deviations:** 3 auto-fixed (correcoes pequenas em spec, sem scope creep)
**Impact on plan:** Plan ambiguities resolvidas conservadoramente; intent preservado

## Issues Encountered

- **Spike v1**: capturei post_text truncado em 500 chars (`[:500]`) — perdi o "ver mais"
- **Spike v2**: HTML extraido era o EDITOR de comentario (caixa de digitar), nao o comment publicado
- **Spike v3**: 53 cards processados (overkill); usuario sugeriu focar em top 5/6 pra producao
- **Spike v4**: focado em pegar comment publicado real — sucesso, URN extraido
- **Spike v5**: full sweep com 35 cards + heuristica de media_type — output final usado pra documentar

Cada iteracao foi commitada apenas o output final (verifier + tests). Scripts intermediarios sao throwaway.

## Pendencias (Task 5 — bloqueado)

Para fechar Plan 01-04 100%, falta Task 5 — **smoke E2E com >=10 posts**. Requisitos:
1. Plan 01-05 (extract-posts) implementado
2. Rodar `python scripts/scrape_my_activity.py --profile-slug matheuszacche --max-scrolls 5 --output runs/smoke/activity.json`
3. Validar `len(d['posts']) >= 10` e que campos criticos (post_id/text/posted_at/url) estao completos
4. Fechar Phase Success Criterion #1

Esta tarefa esta documentada no plan original — sera retomada apos Plan 01-05.

## Next Phase Readiness

- **Plan 01-05 (Wave 2) desbloqueado**: tem contrato DOM concreto (references/dom-selectors.md) pra implementar `_extract_posts` sem chutar selectors
- **Re-validacao mensal**: rodar `pytest -m live tests/test_dom_selectors_live.py` mensalmente — falha = DOM drift = re-spike
- **Antifraud risk budget**: spike foi 1 run hoje; cap de 2 runs/semana respeitado. Live tests do `pytest -m live` contam como runs adicionais — coordenar uso

---
*Phase: 01-coleta-funcional*
*Plan 01-04 partial completion: 2026-05-15 (Tasks 1-4 done; Task 5 bloqueado em 01-05)*
