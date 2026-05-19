# Roadmap: linkedin-content-agent

## Overview

Phase 0 (bootstrap) ja entregue em 2026-05-14. As phases 1-6 transformam o
agente monolitico do v0 em um pipeline multi-stage com critico iterativo,
ancoragem em dados reais, e learning loop. Arquitetura completa em
`.planning/ARCHITECTURE.md`.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3, 4, 5, 6): Planned milestone work
- Decimal phases (2.a, 2.b): Splits semanticos da mesma area
- Phase 0 ja entregue

- [x] **Phase 0: Bootstrap** — estrutura, schema, sessao, smoke tests (DONE 2026-05-14)
- [x] **Phase 1: Coleta funcional** — scraper + loader pipeline funcionando E2E (DONE 2026-05-15; smoke=12 posts reais, 15 comments URN-shaped, idempotencia OK)
- [x] **Phase 2a: Estado situacional (analyst)** — analyst le DB + relogio → situacao.json (DONE 2026-05-15; smoke real OK, 12 posts, 10/12 classificados em pilar, 136 tests verdes)
- [x] **Phase 2b: Pipeline de drafts (strategist + critic loop)** — editorial-strategist, copywriter, editor⇄rewriter loop, presenter; scores informativos com so anti_pattern_pass bloqueando (completed 2026-05-18)
- [x] **Phase 3: Analise** — CLI analytics: melhores horarios/hooks/temas (DONE 2026-05-18; 363 tests verdes; bench externo deferred)
- [x] **Phase 4 (partial): Imagens / carrossel** — art-director + Pillow PDF carrossel (DONE 2026-05-18; fal.ai capa deferred — user cost constraint)
- [x] **Phase 5 (partial): UX + Squad fim-a-fim** — Streamlit dashboard + audit no-auto-publish (DONE 2026-05-18; cron + OpenSquad deferred — overhead nao justificado)
- [x] **Phase 6: Learning loop** — archivist + performance_analyst + analytics calibration (DONE 2026-05-19; 34 tests novos; 454 verdes; LEARN-01..05 cobertos, gates duros propostos deferred ate N>=20 drafts publicados)

## Phase Details

### Phase 1: Coleta funcional
**Goal**: Scraper funcional que puxa atividade recente para SQLite com snapshots de metricas; loader idempotente.
**Depends on**: Phase 0 (done)
**Requirements**: SCRAPE-01..05, METRICS-01..03
**Success Criteria** (what must be TRUE):
  1. `python scripts/scrape_my_activity.py --profile-slug X` extrai N≥10 posts de `/recent-activity/all/`
  2. Cada post capturado tem reactions, comments, shares (impressoes opcional)
  3. Loader e idempotente: upsert em `posts`, append snapshot em `post_metrics`
  4. Comentarios recebidos salvos por post em `comments_received`
  5. `references/dom-selectors.md` gerado a partir de spike Playwright MCP, listando selectors validados
**Plans**: 6 plans em 4 waves (Wave 0 paralelo: 01-01, 01-02, 01-03; Wave 1 gated: 01-04; Wave 2: 01-05; Wave 3: 01-06)

Plans:
- [ ] 01-01-PLAN.md (Wave 0) — Test infra: pyproject.toml + conftest fresh_db + activity_sample.json + loaders/__init__.py
- [ ] 01-02-PLAN.md (Wave 0) — Schema VIEW post_engagement (D-09) + index + repo cleanup + insert_comment (D-12) + view tests (METRICS-03)
- [ ] 01-03-PLAN.md (Wave 0) — Atomic JSON write helper (app/scrapers/atomic.py) + crash-recovery tests (SCRAPE-04)
- [ ] 01-04-PLAN.md (Wave 1, gated) — Spike DOM via Playwright MCP → references/dom-selectors.md + live tests (SCRAPE-05)
- [ ] 01-05-PLAN.md (Wave 2) — `_extract_posts` + comments expansion + save-as-you-go integration (SCRAPE-01, SCRAPE-02, SCRAPE-03, SCRAPE-04)
- [ ] 01-06-PLAN.md (Wave 3) — Loader app/loaders/activity.py + load_run.py CLI + 10 idempotency tests (METRICS-01, METRICS-02, SCRAPE-03 loader path)

### Phase 2a: Estado situacional (analyst)
**Goal**: `app/analyst/` package produz `situacao.json` defensavel a partir do DB; agente nao re-pergunta o que ja esta gravado.
**Depends on**: Phase 1 (DB com dados reais)
**Requirements**: RZON-01..05
**Success Criteria**:
  1. `python -m app.analyst` emite `situacao.json` com window_status, gaps por pilar, top-K, audience_themes
  2. Se DB esta vazio ou desatualizado (>7d), RECUSA produzir output e pede scrape primeiro (erro estruturado, nao chute)
  3. Top-K posts por engagement_rate exportados para uso de few-shot
**Plans**: 5 plans em 4 waves (Wave 0: 02a-01; Wave 1 paralelo: 02a-02 + 02a-03; Wave 2: 02a-04; Wave 3: 02a-05)

Plans:
- [ ] 02a-01-test-infra-PLAN.md (Wave 0) — Test scaffolding: package markers + 8 test_*.py stubs (importorskip) + references/pilares.yaml + tests/fixtures/pilares_sample.yaml + populated_db fixture (cobre RZON-01..05 com xfail/skip)
- [ ] 02a-02-window-themes-PLAN.md (Wave 1, paralelo) — Pure-function modules: app/analyst/window.py (WINDOW_TABLE + status_for, RZON-03 + cross-midnight Pitfall 1) + app/analyst/themes.py + app/analyst/stopwords_pt.py (D-2a-06 + Pitfall 10 LinkedIn-domain)
- [ ] 02a-03-pillars-refusal-PLAN.md (Wave 1, paralelo) — DB-backed modules: app/analyst/pillars.py (load_pilares + classify_text tie-break Pitfall 5 + backfill_themes D-2a-02) + app/analyst/refusal.py (check_db_state two-tier, RZON-04 + Pitfall 8)
- [ ] 02a-04-report-PLAN.md (Wave 2) — app/analyst/report.py: SituacaoReport frozen dataclass + 6 nested DTOs + build() orchestration (RZON-02 schema completo + RZON-05 top-K + Pitfall 2 zero-posts-30d guard)
- [ ] 02a-05-cli-e2e-PLAN.md (Wave 3) — app/analyst/__main__.py CLI: argparse + path validation + check_db_state + build + atomic write + copy latest (RZON-01 E2E + D-2a-05 exit codes + Pitfall 7 seconds + manual checkpoint)

### Phase 2b: Pipeline de drafts (strategist + critic loop)
**Goal**: Pipeline editorial-strategist → copywriter → editor⇄rewriter loop → presenter, com scores informativos e so anti_pattern_pass bloqueando.
**Depends on**: Phase 2a (`situacao.json`)
**Requirements**: STRAT-01..04, DRAFT-01..04, CRIT-01..05, REFI-01..03, PRES-01..02
**Success Criteria**:
  1. `python -m app.strategist` le `situacao.json` + briefing e emite `strategy.md` com Decisao/Por que/Predicao OR `decision: defer`
  2. `python -m app.copywriter` gera N=5 variacoes em `data/runs/<slug>/drafts/v0N.md` com few-shot top-K via prompt caching
  3. `python -m app.critic` pontua 5 dimensoes; emite `scores/v0N.json` com `anti_pattern_pass` (bloqueante) + 4 informativos
  4. `python -m app.rewriter` refaz draft com edit_notes; loop ate passar OU 3 iteracoes
  5. `python -m app.presenter` exibe top 3 drafts que passaram com score breakdown
  6. End-to-end test com briefing real produz drafts validos (anti_pattern_pass) em <60s
**Plans**: 5 plans em waves (Wave 0: 02b-01 foundation; Wave 1-3: stages B-E)

Plans:
- [x] 02b-01-foundation-PLAN.md (Wave 0, DONE 2026-05-18) — Anthropic SDK gateway + run.json manifest + mock_anthropic_client + 8 LLM fixtures + 7 stage stubs. 26 tests added (147/147 not-live green)
- [x] 02b-02-strategist-PLAN.md (Wave 1, DONE 2026-05-18) — slug+decision+strategy+CLI + prompts/strategist.md. STRAT-01..04 covered. 30 tests added (177/177 not-live green)
- [x] 02b-03 (Plan C): copywriter com prompt caching
- [x] 02b-04 (Plan D): critic (5 dimensoes, so anti_pattern bloqueia) + rewriter + loop control
- [x] 02b-05 (Plan E): presenter + pipeline E2E

### Phase 3: Analise
**Goal**: CLI analytics surface padroes para o usuario; opcional bench contra perfis admirados.
**Depends on**: Phase 1 (dados) + Phase 2b (drafts/feedback)
**Requirements**: ANALYTICS-01..04
**Success Criteria**:
  1. `python -m app.analytics weekly` exibe melhores horarios PARA O USUARIO
  2. Hooks agrupados por padrao + ranqueados por engagement
  3. Temas inferidos de comments_received ranqueados
  4. (Opcional) Comparativo contra 5-10 perfis admirados
**Plans**: TBD

### Phase 4: Imagens / carrossel
**Goal**: Assets visuais gerados a partir do draft aprovado.
**Depends on**: Phase 2b
**Requirements**: IMAGE-01..03
**Success Criteria**:
  1. `scripts/gen_image.py` produz capa via fal.ai (Nano Banana)
  2. `scripts/gen_carousel.py` exporta PDF de N slides (Pillow, estilo do v0)
  3. art-director decide tipo de visual a partir do conteudo
**Plans**: TBD

### Phase 5: UX + Squad fim-a-fim
**Goal**: Streamlit pipeline view, cron de scrape semanal, OpenSquad instalado e squad `linkedin-weekly` rodando fim-a-fim com 3 checkpoints humanos.
**Depends on**: Phase 2b (pipeline funcionando isolado) + Phase 4 (visuais opcionais)
**Requirements**: UX-01..03, SQUAD-01..04
**Success Criteria**:
  1. Streamlit app exibe pipeline em andamento (drafts em iteracao, scores)
  2. Cron / GitHub Actions roda scrape semanal nao supervisionado
  3. NENHUM caminho de codigo publica automaticamente (teste de auditoria passa)
  4. Squad `linkedin-weekly` definido em OpenSquad com 5 estagios bloqueantes + 2 condicionais + 1 async
  5. Checkpoints CP1/CP2/CP3 funcionam (usuario aprova / redireciona)
**Plans**: TBD

### Phase 6: Learning loop
**Goal**: performance-analyst fecha o ciclo com ground truth; calibra scores informativos para virarem gates duros.
**Depends on**: Phase 5 (squad rodando + dados acumulando)
**Requirements**: LEARN-01..05
**Success Criteria**:
  1. archivist grava `predicted_engagement` quando draft e approved
  2. performance-analyst roda +7d apos approval; pull metrics reais; grava em `model_calibration`
  3. Top-K few-shot recalculado periodicamente
  4. `python -m app.analytics calibration` mostra MAE entre predicted vs real
  5. Apos N=20 drafts publicados, propor thresholds calibrados para voice_match/hook_strength/specificity virarem bloqueantes (com aprovacao humana antes de aplicar)
**Plans**: TBD

## Progress

**Execution Order:**
Phases executam em ordem: 1 → 2a → 2b → 3 → 4 → 5 → 6

| Phase | Plans | Status | Completed |
|-------|-------|--------|-----------|
| 0. Bootstrap | n/a | Complete | 2026-05-14 |
| 1. Coleta funcional | 6/6 | Complete | 2026-05-15 |
| 2a. Estado situacional | 5/5 | Complete | 2026-05-15 |
| 2b. Pipeline de drafts | 5/5 | Complete   | 2026-05-18 |
| 3. Analise | 0/TBD | Not started | - |
| 4. Imagens / carrossel | 0/TBD | Not started | - |
| 5. UX + Squad | 0/TBD | Not started | - |
| 6. Learning loop | inline | Complete | 2026-05-19 |
