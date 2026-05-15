# Phase 2a: Estado situacional (analyst) - Context

**Gathered:** 2026-05-15
**Status:** Ready for planning

<domain>
## Phase Boundary

Phase 2a entrega o **estado situacional automatico**: `app/analyst.py` le o DB
populado pela Phase 1 (posts, post_metrics, comments_received) e emite
`situacao.json` defensavel. O agente nao re-pergunta o que ja esta gravado
(REGRA ZERO refinada).

Boundary explicita:
- **In scope:** modulo `app/analyst.py`, schema do `situacao.json`,
  classificacao de pilares via regex, window_status table (porta do agente
  v0), gaps por pilar 30d, top-K posts por engagement, top keywords dos
  comments, output em `data/runs/<timestamp>/situacao.json` + symlink
  `data/situacao-latest.json`.
- **Out of scope:** strategist/copywriter/critic (P2b), bench contra outros
  perfis (P3 opcional), LLM calls (defer pra P6 se calibracao mostrar valor),
  squad runtime / OpenSquad (P5).

</domain>

<decisions>
## Implementation Decisions

### Area 1 — Classificacao de pilares

- **D-2a-01:** **Regex em keywords por pilar (sem LLM).** 4 pilares
  documentados em `linkedin-content-manager/references/perfil.md`:
  Automacao (40%), BI/Dados (30%), Carreira (20%), Tendencias (10%).
  Posts ambiguos (0 matches ou >=2 com mesmo score) -> classificados como
  `unknown`. Determinístico, gratis, instantaneo. LLM fica deferido pra
  P6 se calibracao mostrar valor.

- **D-2a-02:** **Persistir em `posts.theme` (coluna ja existe).** Analyst
  faz backfill de `theme` apenas onde for NULL — preserva preenchimentos
  manuais ou de runs anteriores. Sem migration. Schema nao muda.

- **D-2a-03:** **Keywords em `references/pilares.yaml`** (novo arquivo).
  Editavel sem deploy. Shape:
  ```yaml
  pilares:
    automacao:
      ideal_percent: 40
      keywords: [python, n8n, airflow, automacao, automatizar, etl, script]
    bi_dados:
      ideal_percent: 30
      keywords: [power bi, sql, dashboard, kpi, dados, analytics]
    carreira:
      ideal_percent: 20
      keywords: [carreira, transicao, profissional, aprendizado, junior, senior]
    tendencias:
      ideal_percent: 10
      keywords: [ia, inteligencia artificial, mercado, ferramenta, tendencia]
  ```
  Analyst carrega via `yaml.safe_load`. Match insensitive a case + acentos
  (usar `unidecode` que ja esta em requirements.txt).

### Area 2 — DB stale detection (RZON-04)

- **D-2a-04:** **`MAX(posts.scraped_at) > 7d`** dispara stale. Mede quando
  o DB foi atualizado, nao quando o usuario postou. DB vazio (count(posts)
  == 0) tambem dispara mas como reason='db_empty' separado.

- **D-2a-05:** **Refusal e JSON em stdout + exit code 5.** Sempre emite
  JSON parseavel (squad runtime depende disso). Schema:
  ```json
  {
    "status": "refused",
    "reason": "db_stale" | "db_empty",
    "days_since_last_scrape": 12,
    "suggestion": "Rode `python scripts/scrape_my_activity.py --profile-slug <slug>` antes."
  }
  ```
  Exit codes: 0 = sucesso, 2 = arg invalido (argparse), 5 = refused.

### Area 3 — audience_themes extraction

- **D-2a-06:** **Top 10 keywords por contagem dos ultimos 30d** sobre
  `comments_received.text`. Sem LLM em v1. Pipeline:
  1. SELECT comments dos ultimos 30d
  2. Concatenar text, lowercase + unidecode
  3. Tokenize (split em whitespace + pontuacao)
  4. Filtrar stopwords pt-BR (lista hardcoded ~150 palavras em
     `app/analyst/stopwords_pt.py`)
  5. Contagem, ordenar desc, top 10
  6. Output: `[{"word": "dashboard", "count": 8}, {"word": "automacao", "count": 5}, ...]`

  LLM-based theme extraction fica deferido pra P6 se sinal for fraco.

### Area 4 — Schema do situacao.json

- **D-2a-07:** **`pillar_distribution_30d` como tabela completa.** Estrutura:
  ```json
  "pillar_distribution_30d": {
    "automacao":   {"count": 3, "percent": 33.3, "ideal_percent": 40, "gap_percent": -6.7},
    "bi_dados":    {"count": 4, "percent": 44.4, "ideal_percent": 30, "gap_percent": 14.4},
    "carreira":    {"count": 1, "percent": 11.1, "ideal_percent": 20, "gap_percent": -8.9},
    "tendencias":  {"count": 1, "percent": 11.1, "ideal_percent": 10, "gap_percent":  1.1},
    "unknown":     {"count": 0, "percent": 0,    "ideal_percent": 0,  "gap_percent":  0}
  }
  ```
  `gaps` deriva disso: lista de pilares com `gap_percent < -5`, ordenada
  por |gap_percent| desc.

- **D-2a-08:** **`top_k_posts` embutido em `situacao.json`** (1 arquivo).
  Default K=5. Shape por item:
  ```json
  {
    "post_id": "urn:li:activity:7453056244233232385",
    "url": "https://www.linkedin.com/feed/update/.../",
    "text": "...",
    "pilar": "carreira",
    "engagement_rate": 4.6100,
    "reactions": 116, "comments": 3, "shares": 33,
    "posted_at": "2026-04-15T...",
    "hook_first_line": "Hoje faz 1 mes que estou na Mobilli Rentals..."
  }
  ```
  Ordenado por `engagement_rate` DESC. Filtra apenas posts com
  pilar != 'unknown'. SELECT da VIEW `post_engagement` direto.

- **D-2a-09:** **Output em `data/runs/<YYYY-MM-DD-HHMMSS>/situacao.json` +
  copia `data/situacao-latest.json`.** Cada run timestampado (auditavel,
  igual ao scraper que ja usa `runs/<date-slug>/`). HHMMSS (nao HHMM) evita
  colisao se 2 runs caem no mesmo minuto (revisao apos Pitfall 7 do RESEARCH;
  resolvido em 2026-05-15). Copy (nao symlink — Windows compat). Strategist
  em P2b le `data/situacao-latest.json` por default.

### Schema completo de situacao.json (consolidado)

```json
{
  "status": "ok",
  "now": "2026-05-15T12:30:00-03:00",
  "weekday": "wednesday",
  "weekday_pt": "quarta",
  "window_status": "JANELA_FECHADA",
  "window_message": "A janela de hoje ja fechou. Vamos preparar pra [proximo dia ideal]?",
  "last_post": {
    "post_id": "urn:li:activity:...",
    "posted_at": "2026-04-24T13:21:14Z",
    "pilar": "carreira",
    "engagement_rate": 4.6100,
    "url": "https://www.linkedin.com/feed/update/.../"
  },
  "days_since_last_post": 21,
  "days_since_last_scrape": 0,
  "pillar_distribution_30d": { /* D-2a-07 shape */ },
  "gaps": [
    {"pilar": "carreira", "gap_percent": -8.9, "severity": "high"},
    {"pilar": "automacao", "gap_percent": -6.7, "severity": "medium"}
  ],
  "top_hooks_30d": [
    {"hook_pattern": "first_line_pattern_or_regex", "count": 4, "avg_engagement": 0.32}
  ],
  "audience_themes": [
    {"word": "dashboard", "count": 8},
    {"word": "automacao", "count": 5}
  ],
  "top_k_posts": [ /* D-2a-08 shape, K=5 */ ]
}
```

### Window status table (RZON-03)

Portar tabela do agente v0 (`linkedin-content-manager.md:84-95`) como
constante Python em `app/analyst/window.py`:
```python
WINDOW_TABLE = [
    ((6, 0), (8, 0), "PRE_JANELA", "..."),
    ((8, 0), (10, 0), "JANELA_IDEAL", "..."),
    ((10, 0), (12, 0), "JANELA_ACEITAVEL", "..."),
    ((12, 0), (14, 0), "SECUNDARIA", "..."),
    ((14, 0), (18, 0), "JANELA_FECHADA", "..."),
    ((18, 0), (23, 0), "NOITE", "..."),
    ((23, 0), (6, 0), "MADRUGADA", "..."),
]
```
Timezone: America/Sao_Paulo (BR). `now` no JSON e ISO local.

### Claude's Discretion

Usuario delegou estes detalhes (sem pergunta explicita, decidir por padrao):
- Top-K default K=5 (consistente com RZON-05)
- audience_themes: stopwords pt-BR lista hardcoded ~150 palavras
- timezone: America/Sao_Paulo (perfil e BR)
- hook_pattern extraction: usar primeiras 2 linhas do `text` apos split em
  `\n` (sem regex sofisticado em v1; P3 calibra)
- gap severity threshold: `-5 a -10` = medium, `< -10` = high, `>= -5` = none

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project-level (locked)
- `.planning/PROJECT.md` §"Caracter do Agente" — analyst herda "honesto sobre dados ausentes" + "pode recusar"
- `.planning/REQUIREMENTS.md` §"Reasoning / situacao (P2a)" — RZON-01..05
- `.planning/ROADMAP.md` §"Phase 2a" — success criteria oficiais
- `.planning/ARCHITECTURE.md` (### STAGE 1) — analyst e o STAGE 1 do pipeline P2b

### Phase 1 deliverables (data sources)
- `app/db/schema.sql` — VIEW `post_engagement` (D-09) e a fonte do engagement_rate
- `app/repo.py` — `list_posts`, `_connect`. Analyst usa direto.
- `tests/conftest.py` — `fresh_db` reusavel pelos tests do analyst
- `.planning/phases/01-coleta-funcional/01-CONTEXT.md` — D-09 (VIEW formula), D-11 (dedupe), D-12 (comment_id URN)

### Agente v0 (fonte de truth pra portar)
- `linkedin-content-manager/references/perfil.md` §"Pilares de Conteudo" — 4 pilares + percentuais
- `.claude/agents/linkedin-content-manager.md:84-95` — tabela horaria pra window_status
- `.claude/agents/linkedin-content-manager.md` §"Hashtags Recorrentes" — keywords secundarias por pilar (opcional pra expandir lista de match)

### Nova ref (cria neste phase)
- `references/pilares.yaml` — keywords + ideal_percent por pilar (D-2a-03)

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets

- **`app/repo.py:_connect`** — abre SQLite com `foreign_keys=ON` e row_factory. Analyst usa direto.
- **`app/repo.py:list_posts`** — SELECT * FROM posts ORDER BY posted_at DESC LIMIT N. Analyst pode usar diretamente OU fazer query mais especifica via `_connect`.
- **VIEW `post_engagement`** (schema.sql) — JA computa `engagement_rate` na formula D-09. Analyst SELECT direto, sem reimplementar formula.
- **`requirements.txt` ja tem `unidecode`** — usar pra normalizar texto antes do regex match (pilares + audience_themes).
- **`requirements.txt` ja tem `pyyaml`** — usar pra carregar `pilares.yaml`.

### Established Patterns

- **Modulo proprio em `app/`**: scraper esta em `scripts/`, mas loader esta em `app/loaders/`. Analyst e logica de negocio, fica em **`app/analyst.py`** (single file inicialmente) ou **`app/analyst/` package** se virar grande.
- **Frozen dataclass para reports**: precedente em `LoadReport` (Plan 01-06). `SituacaoReport` pode seguir o mesmo padrao se serializacao manual virar pesada.
- **CLI thin wrapper**: scripts em `scripts/` ficam thin (so argparse + chama app/). Padrao usado por `load_run.py`.
- **D-04 boundary**: analyst NAO importa Playwright. Pure ETL de DB pra JSON.
- **Output em `data/runs/<timestamp>/`**: precedente em `runs/<date-slug>/activity.json` do scraper.

### Integration Points

- **Analyst le**: VIEW `post_engagement` + `posts` + `comments_received` (ultimos 30d, configuravel)
- **Analyst escreve**: `data/runs/<YYYY-MM-DD-HHMMSS>/situacao.json` + copia `data/situacao-latest.json` + UPDATE `posts.theme` onde NULL
- **Strategist (P2b) le**: `data/situacao-latest.json` por default

</code_context>

<specifics>
## Specific Ideas

- `pillar_distribution_30d` como **tabela completa** (com count + percent + ideal + gap) em vez de 2 campos separados — economiza loops no strategist.
- Reusar `posts.theme` em vez de nova coluna — evita migration; theme ja semantica de "categoria".
- **Copy** em vez de symlink pra `situacao-latest.json` — Windows compat.
- Window table portada como **constante Python** com tuples `(start, end, status, message)` — sem YAML pra essa parte (a tabela e estavel; YAML adicionaria parse overhead sem benefit).

</specifics>

<deferred>
## Deferred Ideas

- **LLM-based theme extraction** — defer pra P6. Top keywords por count e suficiente pra v1 detectar sinais obvios.
- **Hook pattern regex sofisticado** — v1 usa "primeira linha como string"; P3 calibra com analytics.
- **Bench contra outros perfis** — fora de escopo (P3 opcional).
- **OpenSquad integration** — P5. Analyst em v1 e standalone CLI.
- **Window table como YAML configuravel** — defer ate haver razao real pra editar (provavel nunca em v1).
- **Pillar matching com embeddings** — defer pra P6 se regex se mostrar fraco.
- **`templates/anti_patterns.md` integration** — P2b problema; analyst nao consume.

</deferred>

---

*Phase: 2a-estado-situacional-analyst*
*Context gathered: 2026-05-15*
