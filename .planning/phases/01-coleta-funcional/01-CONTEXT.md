# Phase 1: Coleta funcional - Context

**Gathered:** 2026-05-14
**Status:** Ready for planning

<domain>
## Phase Boundary

Phase 1 entrega o pipeline de **coleta**: scraper autenticado que extrai posts +
metricas + comentarios recebidos da pagina `/recent-activity/all/` do proprio
perfil, e loader idempotente que popula `posts` / `post_metrics` /
`comments_received` no SQLite local.

Boundary explicita:
- **In scope:** spike DOM, `_extract_posts`, captura de comentarios top-level,
  loader idempotente, snapshots de metricas em serie temporal, save-as-you-go
  resiliente a crash mid-run.
- **Out of scope:** strategist/copywriter/critic (P2b), analytics CLI (P3),
  imagens/carrossel (P4), Streamlit/cron (P5), learning loop (P6).

</domain>

<decisions>
## Implementation Decisions

### Area 1 - Estrategia do spike DOM

- **D-01:** Output do spike sera duplo: `references/dom-selectors.md` (doc humano
  com selector, proposito, snippet de DOM, data de validacao) MAIS
  `tests/test_dom_selectors_live.py` (gated por `@pytest.mark.live`, default
  `--skip` no pytest, rodado sob demanda quando suspeitar de drift).
  - Cada selector listado vira um teste que afirma `len(page.locator(sel).all()) >= 1`.
  - Markdown nao roda no CI; teste live roda manualmente. CI continua so com
    smoke tests do repo.
  - **Rationale:** doc-only degrada silenciosamente; fixture HTML salva fica
    obsoleta em semanas; selectors-as-code-only pula o passo de DEVAGAR e
    DOCUMENTAR que e o ponto do spike.

- **D-02:** Escopo do spike cobre 4 superficies DOM de uma vez:
  1. Card de post no feed `/recent-activity/all/`
  2. Container de metricas dentro do card (reactions/comments/shares)
  3. Trigger de expansao de comentarios + lista de comentarios
  4. Sentinel de fim-de-lista ("Voce viu tudo" ou equivalente) pra parar scroll
  - **Rationale:** evita 2 spikes separados depois (um pra posts, outro pra
    comentarios), aproveita uma unica sessao Playwright MCP autenticada.

### Area 2 - Resiliencia + saida do scraper

- **D-03:** Tier por criticidade no extrator:
  - **Criticos** (`urn`, `text`, `posted_at`, `url`): ausencia => raise; run
    aborta. Esses campos sao a IDENTIDADE do post; sem eles nao tem registro.
  - **Secundarios** (`media_type`, `reactions`, `comments`, `shares`,
    `impressions`, `theme`, `hook_pattern`): ausencia => `null` + warning
    estruturado no log; segue.
  - **Rationale:** maximiza yield sem corromper identidade. Metricas faltando
    em um snapshot serao recapturadas no proximo run.

- **D-04:** Pipeline de duas etapas com artefato intermediario:
  1. `scripts/scrape_my_activity.py --profile-slug <X> --max-scrolls N
     --output runs/<YYYY-MM-DD-slug>/activity.json` -- so raspa, grava JSON.
  2. `scripts/load_run.py --run runs/<YYYY-MM-DD-slug>/activity.json` -- so
     carrega no DB.
  - **Rationale:** scrapes sao caros (rate-limit auto-imposto de <=2/semana).
    Se o parser tiver bug, reload sobre JSON antigo nao queima run. JSON tambem
    fica como artefato auditavel.

- **D-05:** Save-as-you-go por POST (nao por scroll, nao por batch):
  - Cada post extraido aciona rewrite atomico do JSON (`write .tmp` + `rename`).
  - Garante que crash mid-scroll nao perde os posts ja parseados.
  - **Rationale:** scroll pode trazer N posts ou 0; batch N adiciona controle
    sem ganho. Atomic rename evita corrupcao se processo cair durante write.

### Area 3 - Escopo de coleta de comentarios

- **D-06:** Comentarios coletados na MESMA `BrowserContext`/page do scrape
  principal (nao abre novo `launch_persistent_context`). Endpoint
  `/feed/update/<urn>/?...` ou expansao inline, decidido no spike (D-02 item 3).
  - **Rationale:** custo de N novos contexts + risco antifraud aumentado.

- **D-07:** Profundidade = SO top-level. Replies (`is_reply=1` no schema) ficam
  fora de v1; coluna existe e fica sempre `0` em v1.
  - **Rationale:** audience_themes em P2a se extrai dos top-level; replies sao
    threads internas com pouco signal. v2 reconsiderar se P2a/P3 mostrar valor.

- **D-08:** Limite default 50 comentarios por post. CLI flag
  `--comment-limit N` pra override quando necessario.
  - **Rationale:** perfil ate ~5k seguidores raramente cruza 50 comentarios;
    quando cruzar, override explicito e melhor que paginar sempre todos.

### Area 4 - Engagement_rate + organizacao do loader

- **D-09:** `engagement_rate` MIGRA de coluna calculada em Python para VIEW
  SQL. Conflito atual:
  - `app/repo.py:139-163 record_metrics` calcula `(r+c+s)/impressions`
  - `REQUIREMENTS.md METRICS-03` propoe `(r + 5c + 10s) / max(impressions, 100)`
  - **Decisao:** nenhum dos dois fica em Python. Criar VIEW
    `post_engagement` em `app/db/schema.sql` que computa
    `(reactions + 5*comments + 10*shares) / NULLIF(MAX(COALESCE(impressions, 0), 100), 0)`
    sobre o snapshot mais recente de cada `post_id`.
  - `repo.record_metrics` deixa de armazenar `engagement_rate`; coluna fica
    como NULL legacy ate phase de cleanup. Analytics e ranking sempre leem da
    VIEW.
  - **Rationale:** pesos arbitrarios em Python ficam enterrados; em SQL ficam
    visiveis em uma linha. P6 (calibracao) troca uma string; nao precisa
    refazer dados existentes.

- **D-10:** Loader vive em **novo modulo `app/loaders/activity.py`** com
  entrypoint `load_activity_json(json_path: Path, db_path: Path) -> LoadReport`.
  - `LoadReport`: `@dataclass(frozen=True)` com campos `posts_upserted: int`,
    `metrics_appended: int`, `metrics_skipped_duplicate: int`,
    `comments_inserted: int`, `comments_skipped_duplicate: int`,
    `warnings: list[str]`, `aborted_reason: str | None`.
  - Loader chama funcoes ja existentes em `app/repo.py` mais nova
    `repo.insert_comment(...)` a ser criada.

- **D-11:** Dedupe de snapshot em `post_metrics`:
  - SKIP se mesmo `post_id` tem snapshot anterior com EXATAMENTE os mesmos
    `(reactions, comments, shares, impressions)` dentro de `dedupe_window_hours`
    (default 24h).
  - Caso contrario, APPEND com novo `captured_at`.
  - `dedupe_window_hours` parametrizavel via arg do loader.
  - **Rationale:** scrapes back-to-back nao devem inflar a serie. Mas se
    qualquer metrica mudou, e snapshot legitimo.

- **D-12:** Comentarios: idempotencia via PK `comment_id` (LinkedIn usa URNs
  estaveis pra comentarios). Loader usa `INSERT OR IGNORE`. Quando o conteudo
  do comentario MUDA (raro, mas LinkedIn permite edit), v1 IGNORA -- atualizar
  comment.text vira v2 se for problema.

### Claude's Discretion

Usuario delegou explicitamente todas as decisoes de implementacao apos
confirmar as 4 areas de discussao ("aqui voce pode escolher o que achar
melhor", repetido). Todas as decisoes acima (D-01 ate D-12) foram tomadas
pelo Claude com rationale. Usuario revisa CONTEXT.md antes de `/gsd-plan-phase 1`
e pode reverter qualquer ponto.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project-level (locked)
- `.planning/PROJECT.md` -- charter, requirements validated, key decisions table
- `.planning/REQUIREMENTS.md` -- SCRAPE-01..05, METRICS-01..03 sao desta phase
- `.planning/ROADMAP.md` (## Phase 1) -- success criteria oficiais
- `.planning/ARCHITECTURE.md` (### STAGE 1) -- social-analyst em P2a sera o
  consumidor dos dados produzidos por esta phase; o schema de `situacao.json`
  define implicitamente o que precisa estar populado no DB
- `.planning/STATE.md` (### Pending Todos) -- spike DOM ja listado como
  primeiro plan

### Codigo existente (fonte de verdade)
- `app/db/schema.sql` -- tabelas `posts`, `post_metrics`, `comments_received` ja
  existem. Phase 1 ADICIONA: VIEW `post_engagement` (D-09).
- `app/repo.py` -- gateway SQLite, ja tem `upsert_post`, `record_metrics`,
  `list_posts`. Phase 1 ADICIONA: `insert_comment` e remove o calculo de
  engagement_rate em `record_metrics`.
- `scripts/scrape_my_activity.py` -- esqueleto com circuit breaker
  (linhas 51-99) e mojibake fixer (linhas 69-83) prontos. Preencher
  `_extract_posts` (linha 102) e adicionar coleta de comentarios.
- `scripts/setup_session.py` -- sessao Playwright funcional; nao mexer.
- `tests/test_repo_smoke.py` -- fixture `fresh_db` reusavel pelos tests do
  loader.

### Patterns reaproveitados do buscarv (referencia conceitual)
- Circuit breaker por URL/texto de challenge antes de tentar extrair
- `_un_mojibake` pra texto duplo-encoded em UTF-8-via-Latin-1
- `launch_persistent_context` apontando pra profile dir gitignored

### Anti-padroes (NAO consumido em P1, mas referenciado por P2b)
- `templates/anti_patterns.md` -- hooks/vocab/estruturas proibidas no GERADOR
  (P2b). P1 nao precisa olhar.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets

- **`app/repo.py:_connect`** -- abre SQLite com `foreign_keys=ON` e row_factory.
  Loader usa direto.
- **`app/repo.py:upsert_post`** -- ja faz `ON CONFLICT(post_id) DO UPDATE`
  preservando `theme` e `hook_pattern` quando incoming e NULL. Loader chama
  direto.
- **`app/repo.py:VALID_MEDIA_TYPES`** -- frozenset com `{text, image, carousel,
  video, article}`. Scraper deve mapear para esses valores; fora disso => raise
  (`media_type` e campo criterio mas com fallback `text` no schema default --
  preferir raise sobre fallback silencioso aqui).
- **`scripts/scrape_my_activity.py:_check_circuit_breaker`** -- ja detecta
  challenge URLs e textos suspeitos. Reusar antes e DEPOIS da expansao de
  comentarios (LinkedIn as vezes joga challenge so depois de N interacoes).
- **`scripts/scrape_my_activity.py:_un_mojibake`** -- aplicar em todo texto
  extraido (post text + comment text + author name).

### Established Patterns

- **Save-as-you-go atomico**: write `.tmp` + `os.replace()`. Padrao do buscarv;
  manter aqui (D-05).
- **Frozen dataclass pra reports/DTOs**: `LoadReport` segue. Coding style do
  projeto (CLAUDE.md / python rules).
- **Type annotations completos**: PEP 8 + `from __future__ import annotations`
  ja em uso. Manter.
- **Sem print, usar `logging`**: `scrape_my_activity.py` ja segue isso. Loader
  segue tambem.

### Integration Points

- **scraper -> JSON file -> loader -> SQLite** -- pipeline em 2 etapas (D-04)
- **schema.sql** -- adicao da VIEW e nova coluna nao requer migration nativa
  do SQLite (idempotent `CREATE VIEW IF NOT EXISTS`); rodar `init_db.py` de
  novo aplica.
- **Consumido por P2a (`social-analyst`)** -- analyst le `posts` join
  `post_engagement` (VIEW) pra computar `top_k_posts` e gaps por pilar.

</code_context>

<specifics>
## Specific Ideas

- VIEW `post_engagement` com formula em SQL (visivel, calibravel em P6 em uma
  linha)
- `LoadReport` como contrato explicito do loader (auditavel via testes)
- `@pytest.mark.live` separando spike teste de unit suite

Nenhuma referencia visual ou "quero como X" surgiu na discussao.

</specifics>

<deferred>
## Deferred Ideas

- **Captura de replies em comentarios** -- v2. Schema ja suporta (`is_reply`
  column). Reconsiderar se P2a/P3 mostrarem valor signal-wise.
- **Paginacao completa de comentarios pra posts com 200+** -- defer; raro pra
  perfil-alvo, override via `--comment-limit` cobre caso isolado.
- **Migration que dropa coluna `engagement_rate` em `post_metrics`** -- defer
  pra phase de cleanup quando todos os consumidores estiverem migrados pra
  VIEW. Em v1 a coluna fica NULL legacy.
- **Atualizacao de `comment.text` quando LinkedIn permite edicao** -- v2;
  raro o suficiente pra `INSERT OR IGNORE` ser ok em v1.
- **Embedding-based dedupe de posts** -- ja deferido pra P6 no PROJECT.md;
  reconfirmado aqui.
- **Update do `app/repo.py:record_metrics` pra parar de calcular
  engagement_rate** -- nao e idea deferida, e DECISAO da D-09. Vai entrar
  no plan da P1.

</deferred>

---

*Phase: 1-Coleta funcional*
*Context gathered: 2026-05-14*
