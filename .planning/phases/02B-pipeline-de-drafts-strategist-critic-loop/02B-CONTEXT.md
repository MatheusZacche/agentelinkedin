# Phase 2b: Pipeline de drafts (strategist + critic loop) - Context

**Gathered:** 2026-05-15
**Status:** Ready for planning

<domain>
## Phase Boundary

Phase 2b entrega o **pipeline editorial multi-stage** rodando como N CLIs
Python isolados (squad runtime fica pra P5):

```
strategist  →  copywriter  →  critic ⇄ rewriter (loop max 3)  →  presenter
```

Cada estagio le artefatos do estagio anterior em `data/runs/<slug>/` e
escreve seus proprios artefatos. Sem squad / OpenSquad em v1; cada CLI
roda standalone e troca dados via filesystem + manifest `run.json`.

Boundary explicita:
- **In scope:** modulos `app/strategist/`, `app/copywriter/`, `app/critic/`,
  `app/rewriter/`, `app/presenter/` (cada um package, padrao do `app/analyst/`);
  Anthropic SDK setup com prompt caching; system prompts por estagio em
  `prompts/<stage>.md`; manifest `run.json`; defer mechanism via exit code 5;
  parser de `templates/anti_patterns.md` em `app/critic/anti_patterns.py`;
  LLM mock infra pros tests `not-live`.
- **Out of scope:** OpenSquad squad runtime (P5); Streamlit UI (P5); cron de
  scrape (P5); art-director / imagens (P4); analytics CLI (P3); learning loop
  / `predicted_engagement` calibration (P6); auto-publish (LOCKED).

</domain>

<decisions>
## Implementation Decisions

### Area 1 — Anthropic SDK config

- **D-2b-01:** **Sonnet 4.6 em todos os estagios** (model id
  `claude-sonnet-4-6`). Voice-match + critic iterativo + copywriting
  precisam de qualidade. Single model id simplifica config. Migrar
  pontualmente pra Haiku 4.5 em P6 se calibracao mostrar valor pra
  rewriter (tarefa estreita).

- **D-2b-02:** **Prompt cache 5min default** (sem extended 1h). Cobre
  N=5 chamadas back-to-back do copywriter + critic loop (max 3 iter por
  draft) na mesma sessao. Extended 1h custa 2x escrita; sem ganho em v1
  (1 run/dia tipico).

- **D-2b-03:** **3 blocos cacheados via `cache_control`** em cada chamada:
  1. **system prompt** do estagio (lido de `prompts/<stage>.md`)
  2. **few-shot top-K** posts (de `situacao.json.top_k_posts`, RZON-05)
  3. **anti_patterns.md** raw (consumido pelo critic + referenciado pelo
     copywriter pra evitar gerar)

  Ordem: system → few-shot → anti_patterns → user message variavel. Todos
  marcados com `cache_control: {type: "ephemeral"}` no message block.

- **D-2b-04:** **System prompts por estagio em `prompts/<stage>.md`**
  (novo dir na raiz). Arquivos: `strategist.md`, `copywriter.md`,
  `critic.md`, `rewriter.md`, `presenter.md`. Cada um com role/tom/output
  schema esperado. Auditavel separado, cacheavel separado, tweakavel
  isolado. Charter compartilhado (PROJECT.md §"Caracter do Agente") fica
  embutido em cada um (copy-paste consciente; charter e curto).

### Area 2 — Anti-pattern checker (CRIT-01: BLOQUEANTE em v1)

- **D-2b-05:** **Hibrido regex + LLM** pro `anti_pattern_pass`:
  - **Hooks proibidos** (frases especificas) → regex insensitive a
    case+acento (via `unidecode`, ja em requirements). Match nas
    primeiras 2 linhas do draft. Match = falha.
  - **Vocabulario saturado** (palavras: "game changer", "mindset",
    "disruptivo", etc.) → regex word-boundary, case+acento insensitive.
    1+ match = falha.
  - **Estruturas proibidas** (subjetivo: "lista numerada de dicas
    genericas sem contexto pessoal", "pergunta final vaga") → LLM critic
    emite `struct_pass: bool` + `rationale` num prompt curto.
  - **Final:** `anti_pattern_pass = regex_hooks_pass AND regex_vocab_pass
    AND llm_struct_pass`.

- **D-2b-06:** **`templates/anti_patterns.md` continua canonico (1 lugar
  pra editar)**; parser em `app/critic/anti_patterns.py` extrai sections
  (`## Hooks proibidos`, `## Vocabulario saturado`, `## Estruturas
  proibidas`) e gera:
  - Lista de regex (hooks + vocab)
  - Snippets das estruturas pra injetar no prompt do LLM struct check

  Sem YAML separado (evita sync drift). Sem hardcoded constants em Python
  (evita duplicacao com o MD humano). Parser e idempotente; tests
  garantem que MD malformado raises clean.

### Area 3 — Run slug + handoff entre estagios

- **D-2b-07:** **Strategist cria a pasta** `data/runs/<slug>/` com:
  - `slug = <YYYY-MM-DD-HHMMSS>-<pilar>-<angulo-kebab>` (ex:
    `2026-05-15-143012-carreira-junior-mobilli`)
  - HHMMSS (nao HHMM) evita colisao se 2 runs caem no mesmo minuto
    (consistente com D-2a-09 do analyst)
  - `<angulo-kebab>` = primeiras 3-5 palavras do angulo, lowercase,
    unidecode, kebab-case, max 40 chars
  - `<pilar>` em snake_case (ex: `bi_dados`, `automacao`, `carreira`,
    `tendencias`) — match com keys de `situacao.json.pillar_distribution_30d`

- **D-2b-08:** **Manifest `run.json`** no root da pasta do run. Strategist
  cria; demais estagios atualizam status. Schema:
  ```json
  {
    "slug": "2026-05-15-143012-carreira-junior-mobilli",
    "pilar": "carreira",
    "angulo": "Reflexao 1 mes na Mobilli como junior",
    "framework": "BAB",
    "formato": "text",
    "status": "drafting",
    "created_at": "2026-05-15T14:30:12-03:00",
    "updated_at": "2026-05-15T14:31:45-03:00",
    "stages": {
      "strategist": {"status": "ok", "completed_at": "..."},
      "copywriter": {"status": "ok", "drafts_count": 5, "completed_at": "..."},
      "critic": {"status": "running", "iterations_done": 2},
      "rewriter": {"status": "pending"},
      "presenter": {"status": "pending"}
    }
  }
  ```
  `status` global: `planned` | `deferred` | `drafting` | `reviewing` |
  `presented` | `failed`.

- **D-2b-09:** **Copia `data/runs/latest/`** apos cada estagio bem-sucedido
  (Windows compat — sem symlink, padrao reusado de D-2a-09). CLIs leem
  `data/runs/latest/run.json` por default. Flag `--run path/to/run/`
  override. Trade-off aceito: copy duplica espaco em disco; em v1, runs
  sao pequenos (poucos KB texto + JSON), nao e problema.

- **D-2b-10:** **Defer signaling**: strategist com `decision: defer` grava:
  - `run.json.status = "deferred"`
  - `strategy.md` com frontmatter `decision: defer` + razao + proxima
    data ideal sugerida
  - **NAO copia pra `data/runs/latest/`** (latest fica apontando pro
    ultimo run que progrediu) — defers ficam isolados em
    `data/runs/<slug>-deferred/` (sufixo `-deferred` no slug)

  Copywriter le `data/runs/latest/run.json`, se `status=deferred` (cenario
  improvavel ja que latest skipa defers, mas guard ainda assim) imprime
  `"Strategist deferiu pra <data>: <razao>"` e sai com **exit 5** (mesmo
  padrao do analyst refusal — exit codes: 0=ok, 2=arg, 5=refused/deferred).

### Area 4 — Briefing flow + LLM mocking nos tests

- **D-2b-11:** **Briefing OPCIONAL.** Sem briefing:
  - `python -m app.strategist` → strategist analisa `situacao.json` (gaps,
    audience_themes, top_k_posts, window_status) e PROPOE topico+angulo
    com rationale.
  - `strategy.md` registra `briefing_used: null` na frontmatter.

  Com briefing:
  - `python -m app.strategist --brief path/to/post_brief.md` → strategist
    ancora topico/angulo no briefing, mas ainda decide framework + valida
    contra gaps + pode `decision: defer` se briefing bate em pilar
    saturado.
  - `strategy.md` registra `briefing_used: <relative-path>`.

  Strategist sempre defende escolha em 2-3 linhas (PROJECT.md charter:
  "Mostra raciocinio").

- **D-2b-12:** **LLM mocking via stub explicito + `@pytest.mark.live` pro
  smoke E2E real.**
  - `tests/conftest.py` ganha fixture `mock_anthropic_client` que
    monkeypatcha o client com responses canned por estagio.
  - Stubs em `tests/fixtures/llm_responses/` por estagio:
    `strategist_proposes_carreira.json`,
    `critic_flags_hook_anti_pattern.json`, etc. Cada response tem
    formato {role, content, stop_reason, usage} matching SDK contract.
  - Tests `not-live` (default, 136 verdes hoje + N novos de P2b) usam
    fixture; rodam sem credencial.
  - `@pytest.mark.live` pro smoke E2E real: paga API (~$0.05/run),
    valida prompt caching de verdade, checa response shape. Padrao ja
    estabelecido em P1 pros DOM live tests.

- **D-2b-13:** **`predicted_engagement` (CRIT-01, informativo):** **LLM
  critic emite junto com voice_match/hook_strength/specificity** num
  unico prompt. Cache hit: top-K + system prompt ja cacheados pro
  voice_match check. Adicionar predicted_engagement [0..1] + rationale
  e barato. Bayesian formal (pilar+horario+framework → media historica)
  fica deferido pra P6 quando DB tiver volume (hoje: 12 posts, sample
  size ridiculo). Em v1 e SCORE INFORMATIVO so — nao bloqueia (CRIT-04).

### Schema do strategy.md (output do strategist)

Frontmatter YAML + markdown:

```yaml
---
slug: 2026-05-15-143012-carreira-junior-mobilli
decision: post  # post | defer
pilar: carreira
angulo: Reflexao 1 mes na Mobilli como junior
framework: BAB
formato: text
hook_type: cena_temporal_especifica
predicted_engagement_prior: 0.62
briefing_used: null  # ou path relativo
created_at: 2026-05-15T14:30:12-03:00
---

## Decisao
Postar hoje, pilar carreira, angulo "1 mes Mobilli", framework BAB.

## Por que agora
Carreira esta com gap de -8.9% (situacao.json.gaps[0]). Janela JANELA_IDEAL
ate 10h. Audience_themes top: "transicao", "junior". Top post recente do
pilar carreira foi 30d atras (engagement 4.61).

## Por que este angulo
Voce postou ha 21 dias; refletir sobre 1 mes na Mobilli e marco temporal
natural. Comments_received tem 8 mencoes de "junior" em 30d → tema quente
na sua audiencia.

## Predicao
predicted_engagement_prior: 0.62 (pilar carreira + horario IDEAL + BAB
framework + cena temporal — todos os priors apontam pra alto engagement).

## Riscos
- Hook "Hoje faz 1 mes que estou na Mobilli" ja foi usado no top post
  recente (top_hooks_30d[0]). Variar a cena de abertura no copywriter.
```

Strategist com `decision: defer` substitui sections "Por que este angulo"
+ "Predicao" + "Riscos" por:
```markdown
## Por que NAO postar hoje
- window_status = JANELA_FECHADA (situacao.json)
- days_since_last_post = 0 (postou hoje)
- todos os pilares estao acima do ideal nos ultimos 7d

## Proxima data ideal
2026-05-17 (sabado pela manha, JANELA_IDEAL, pilar carreira ainda em deficit)
```

### Schema dos drafts (output do copywriter, DRAFT-03)

Frontmatter + markdown, em `data/runs/<slug>/drafts/v0N.md`:

```yaml
---
draft_id: v01
angle: Numeros concretos do primeiro mes
framework: BAB
hook_type: numero_especifico
predicted_score: 0.65
created_at: 2026-05-15T14:32:01-03:00
iteration: 0  # 0 = original, 1+ = rewrite passes
parent_draft: null  # v0N do parent quando iteration > 0
---

[texto do draft em PT-BR]
```

Iteracoes do rewriter geram `v0N-r1.md`, `v0N-r2.md`, `v0N-r3.md`
(REFI-02). Cada um tem `parent_draft: v01` (ou `v01-r1` se segunda iter).

### Schema dos scores (output do critic, CRIT-05)

JSON em `data/runs/<slug>/scores/v0N.json` (ou `v0N-rM.json`):

```json
{
  "draft_id": "v01",
  "iteration": 0,
  "scored_at": "2026-05-15T14:32:30-03:00",
  "anti_pattern_pass": true,
  "anti_pattern_breakdown": {
    "regex_hooks_pass": true,
    "regex_vocab_pass": true,
    "llm_struct_pass": true,
    "llm_struct_rationale": "Texto evita lista numerada generica; pergunta final e especifica."
  },
  "scores_informativos": {
    "voice_match": {"score": 0.78, "rationale": "Tom sobrio, especifico. Frase 4 ('isso me fez refletir') soa coach corporativo — review."},
    "hook_strength": {"score": 0.71, "rationale": "Cena temporal concreta ('faz 1 mes'). Falta numero ate a frase 3."},
    "specificity": {"score": 0.82, "rationale": "Cita Mobilli, Power BI, dashboard especifico. Sem nomes proprios alem disso."},
    "predicted_engagement": {"score": 0.65, "rationale": "Pilar carreira + horario IDEAL = prior alto. Hook morno baixa estimativa."}
  },
  "needs_revision": false,
  "edit_notes": []
}
```

Quando `needs_revision: true` (anti_pattern_pass=False OU LLM critic
julgou necessario apesar de pass), `edit_notes` lista acoes especificas
pro rewriter:
```json
"edit_notes": [
  "Substituir 'isso me fez refletir' (vocab saturado) por observacao especifica.",
  "Adicionar numero concreto na primeira linha (ex: 'X dashboards entregues', 'N reunioes')."
]
```

### Schema do output do presenter (PRES-02)

Markdown PT-BR em `data/runs/<slug>/presented.md` + stdout. Top 3 drafts
que passaram `anti_pattern_pass`, ordenados por `predicted_engagement`,
desempate por `voice_match`:

```markdown
# Drafts pra publicar — 2026-05-15-143012-carreira-junior-mobilli

Pilar: carreira | Angulo: Reflexao 1 mes na Mobilli | Framework: BAB

## #1 — v03 (predicted_engagement: 0.78, voice_match: 0.82)

**Por que este e o melhor:** Hook abre com numero concreto (8 dashboards
em 30d) que ancora o resto do post; voz mais proxima dos top-K (sem
adjetivo gerado).

[texto completo do draft]

### Score breakdown (informativo)
- voice_match: 0.82 — "Tom sobrio, primeira pessoa, especifico"
- hook_strength: 0.84 — "Numero + cena temporal"
- specificity: 0.78
- predicted_engagement: 0.78
- anti_pattern_pass: ✓

---

## #2 — v01 (predicted_engagement: 0.71, voice_match: 0.78)
[...]
```

Se 0 drafts passaram apos 3 iters cada (todos `status: rejected_final`),
presenter exibe os 3 que chegaram mais perto + razao da rejeicao + sugestao
("rode `python -m app.copywriter --regenerate` pra novas variacoes ou
edite manualmente").

### Claude's Discretion

Usuario delegou (sem pergunta explicita, decidir por padrao):
- Charter de PROJECT.md §"Caracter do Agente" embutido em cada
  `prompts/<stage>.md` (copy-paste consciente; charter e curto)
- Strategist `--brief` flag aceita path absoluto OU relativo a CWD
- `<angulo-kebab>` no slug: max 40 chars, truncado em palavra completa
- `data/runs/latest/` so atualiza em runs nao-deferidos
- Defers vao pra `data/runs/<slug>-deferred/` (sufixo no slug)
- Stub fixtures de LLM responses ficam em
  `tests/fixtures/llm_responses/<stage>_<scenario>.json`
- Smoke E2E real (`@pytest.mark.live`) tem flag `--live-llm` separada de
  `--live-dom` pra rodar so um grupo

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project-level (locked)
- `.planning/PROJECT.md` §"Caracter do Agente" — TODOS os estagios herdam
  os 5 traits (honesto, pode recusar, mostra raciocinio, pessimista no
  critico, tom sobrio). Embutidos em cada `prompts/<stage>.md`.
- `.planning/PROJECT.md` §"Key Decisions" — squad multi-stage, critico
  iterativo, scores informativos em v1, voice-match LLM-based
- `.planning/REQUIREMENTS.md` §"Strategist (P2b)" / §"Draft (P2b)" /
  §"Critic (P2b)" / §"Refine (P2b)" / §"Presenter (P2b)" — STRAT-01..04,
  DRAFT-01..04, CRIT-01..05, REFI-01..03, PRES-01..02
- `.planning/ROADMAP.md` §"Phase 2b" — success criteria oficiais (6 items)
- `.planning/ARCHITECTURE.md` §"STAGE 2-5" — flow desenhado, schemas
  iniciais, regra v1 (so anti_pattern bloqueia)

### Phase 2a deliverables (data sources)
- `data/runs/latest/situacao.json` (e schema completo em
  `.planning/phases/02A-estado-situacional-analyst/02A-CONTEXT.md`
  §"Schema completo de situacao.json") — input do strategist
- `app/analyst/__main__.py` — padrao de CLI thin que strategist segue
- `app/analyst/report.py` — `SituacaoReport` frozen dataclass como modelo
  pra `StrategyReport`, `DraftReport`, etc.

### Templates / regras (locked, fonte de verdade)
- `templates/anti_patterns.md` — CANONICO. Critic parser le. Editar regra
  = editar este arquivo. NAO duplicar em YAML/Python.
- `templates/post_brief.md` — formato do `--brief` flag do strategist

### Agente v0 (fonte de truth pra portar)
- `.claude/agents/linkedin-content-manager.md` §"Frameworks" (PAS, SLAY,
  BAB, AIDA) — strategist usa essas labels
- `.claude/agents/linkedin-content-manager.md` §"Pilares de Conteudo" e
  §"Hashtags Recorrentes" — strategist consulta pra angulos

### Anthropic SDK (a integrar)
- Anthropic Python SDK (`anthropic>=0.40.0` — adicionar em requirements)
  com `cache_control` em message blocks
- Model id: `claude-sonnet-4-6` (D-2b-01)
- Cache TTL: ephemeral 5min default (D-2b-02)
- Refs externas: docs.anthropic.com/api/messages-examples#prompt-caching
  (consultar em phase-researcher se ambiguidade)

### Phase 1 deliverables (DB)
- `app/db/schema.sql` — VIEW `post_engagement` e `posts.theme` ja
  existem; estagios de P2b NAO escrevem no DB (write-back fica pra P5
  via archivist do squad)
- `app/repo.py` — read-only access se algum estagio precisar de query
  ad-hoc (improvavel; situacao.json deveria bastar)

### Nova estrutura criada nesta phase
- `app/strategist/` (package)
- `app/copywriter/` (package)
- `app/critic/` (package — inclui `anti_patterns.py` parser)
- `app/rewriter/` (package)
- `app/presenter/` (package)
- `prompts/` (novo dir raiz com `.md` por estagio)
- `tests/fixtures/llm_responses/` (stubs)
- `data/runs/<slug>/` estrutura padrao (manifest, drafts, scores, presented)

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets

- **`app/analyst/` package layout** — modelo a seguir: `__init__.py`,
  `__main__.py` (CLI thin), modulos por responsabilidade. Cada estagio
  de P2b vira package similar.
- **`app/analyst/report.py:SituacaoReport`** — frozen dataclass com
  build() que faz orquestracao. Modelo pra `StrategyReport`,
  `DraftReport`, `ScoreReport`, `PresentationReport`.
- **`app/analyst/__main__.py`** — padrao de CLI: argparse, validacao,
  exit codes (0/2/5), `_print_json` helper pro Windows cp1252 quirk
  (memoria: feedback_windows_quirks). Estagios de P2b precisam do
  mesmo helper.
- **`tests/conftest.py:fresh_db` fixture** — reusavel se algum test
  precisar de DB (improvavel; LLM stubs sao o foco aqui).
- **`unidecode` ja em requirements** — D-2b-05 usa pra normalizar texto
  antes do regex match anti-pattern.
- **`pyyaml` ja em requirements** — D-2b-08 usa pra gerar/ler frontmatter
  YAML em strategy.md, drafts/v0N.md.

### Established Patterns

- **CLI thin wrapper**: scripts em `scripts/` ficam thin; logica em
  `app/`. Estagios de P2b sao `python -m app.<stage>` (entrypoint
  `__main__.py`), nao `scripts/`.
- **Frozen dataclass para reports**: precedente em `LoadReport` (P1) e
  `SituacaoReport` (P2a). Manter.
- **Atomic write helper** (`app/scrapers/atomic.py` da P1) — reusar pra
  escrever `run.json`, `strategy.md`, drafts, scores. Crash mid-write
  nao deve corromper estado do run.
- **Output em `data/runs/<slug>/`**: precedente em P1 (scraper) e P2a
  (analyst). Manter formato.
- **Exit codes 0/2/5**: 0=sucesso, 2=arg invalido, 5=refused/deferred
  (D-2a-05 + D-2b-10).
- **Tests `not-live` rodam sem credencial; live gated por marker**:
  precedente em P1 (`@pytest.mark.live` pra DOM). Estender com
  `@pytest.mark.live` pra LLM (mesmo marker; flag --live-llm vs
  --live-dom pra grupos).

### Integration Points

- **Strategist le**: `data/runs/latest/situacao.json` (default) ou
  `--situacao path/` ; `--brief path/post_brief.md` opcional;
  `references/perfil.md` (futuro — em v1 charter ja embutido em prompt).
- **Strategist escreve**: `data/runs/<slug>/run.json` + `strategy.md`;
  copia pra `data/runs/latest/` se nao deferido.
- **Copywriter le**: `data/runs/latest/run.json`, `strategy.md`,
  `situacao.json.top_k_posts` (few-shot via cache).
- **Copywriter escreve**: `data/runs/<slug>/drafts/v01.md` ... `v05.md`;
  atualiza `run.json.stages.copywriter`.
- **Critic le**: `data/runs/<slug>/drafts/v0N.md` (todos), `situacao.json.top_k_posts`,
  `templates/anti_patterns.md`.
- **Critic escreve**: `data/runs/<slug>/scores/v0N.json`; atualiza
  `run.json.stages.critic`.
- **Rewriter le**: drafts com `needs_revision: true`, scores
  correspondentes, anti_patterns.md.
- **Rewriter escreve**: `data/runs/<slug>/drafts/v0N-r1.md`,
  `v0N-r2.md`... ate passar OU 3 iters (REFI-02). Em paralelo:
  novo score do critic.
- **Presenter le**: drafts com `anti_pattern_pass: true`, scores deles.
- **Presenter escreve**: `data/runs/<slug>/presented.md` + stdout.

### Anthropic SDK integration

- Adicionar `anthropic>=0.40.0` em `requirements.txt`
- Client init: leitura de `ANTHROPIC_API_KEY` do `.env` (helper ja em
  `app/_env.py` ou similar — phase-researcher confirma se existe; se
  nao, criar)
- `app/llm/client.py` (novo modulo): `get_anthropic_client()` retorna
  client configurado, e `cached_message(...)` helper que recebe
  `system_md, few_shot_md, anti_patterns_md, user_prompt` e monta
  `messages` com `cache_control` no posicionamento certo
- Estagios chamam `cached_message`, nao SDK direto — mantem cache
  strategy centralizada e mockavel num lugar so

</code_context>

<specifics>
## Specific Ideas

- **Slug com pilar+angulo no nome** (vs timestamp puro) — auditavel
  olhando filesystem: `ls data/runs/` ja conta a historia.
- **`prompts/<stage>.md` em dir raiz** (vs `app/<stage>/prompts/`) —
  separa "regra do agente" (editavel sem deploy) de "codigo Python".
- **Manifest `run.json` evolui durante o run** (status updates por
  estagio) — auditavel mid-run, util pra debug.
- **`data/runs/latest/` so aponta pra runs que progrediram** — defers
  isolados em `<slug>-deferred/` evita confusao (latest sempre = o que
  voce ultimo trabalhou).
- **Anti-pattern check hibrido** — regex pega o determinístico (frases
  exatas, palavras), LLM pega o subjetivo (estrutura). Cada um na sua
  forca.
- **Stubs de LLM como JSON com formato real do SDK** — quando SDK
  atualiza shape, fixtures viram source-of-truth + falham ruidosamente.

</specifics>

<deferred>
## Deferred Ideas

- **Bayesian formal pro `predicted_engagement`** — defer pra P6 quando
  DB tiver volume (hoje 12 posts e ridiculo). LLM critic emite estimate
  em v1.
- **Voice-match via embeddings** — defer pra P6 (ja deferido em PROJECT.md
  e reconfirmado aqui) se LLM critic mostrar fraqueza com calibracao real.
- **Mix de modelos (Sonnet pro raciocinio + Haiku pro rewriter)** — defer
  pra P6 quando custo importar e calibracao mostrar onde Haiku basta.
- **Extended cache 1h** — defer ate haver razao real (multiplos runs/dia
  no mesmo contexto).
- **Charter compartilhado em arquivo unico (vs copy-paste em cada prompt)** —
  defer; charter e curto, copy-paste consciente evita layer de includes.
- **OpenSquad squad runtime + checkpoints** — P5 inteira.
- **Streamlit pipeline view** — P5.
- **Archivist write-back no DB** — P5 (depende do squad).
- **performance-analyst (compara predicted vs real +7d)** — P6 inteiro.
- **Calibracao de thresholds pra transformar voice/hook/spec/predicted
  em gates duros** — P6.
- **Sugestao automatica de adicao a anti_patterns.md quando draft passou
  critico mas post bombou** — P6.

</deferred>

---

*Phase: 2b-pipeline-de-drafts-strategist-critic-loop*
*Context gathered: 2026-05-15*
