# Phase 2b: Pipeline de drafts - Discussion Log

**Date:** 2026-05-15
**Mode:** discuss (default; --batch implicito agrupando 2-3 perguntas por area)
**Phase:** 02B-pipeline-de-drafts-strategist-critic-loop

> Log humano de auditoria. NAO consumido pelos downstream agents
> (researcher, planner, executor) — eles leem CONTEXT.md.

## Areas selecionadas

Usuario selecionou **todas as 4 areas** apresentadas:
1. Anthropic SDK config
2. Anti-pattern checker
3. Run slug + handoff entre estagios
4. Briefing flow + LLM mocking nos tests

(Nenhuma area saltada; nenhuma deferida sem discutir.)

---

## Area 1 — Anthropic SDK config

### Q1.1 — Modelo por estagio
**Opcoes:** Sonnet 4.6 em tudo (Recomendado) | Mix Sonnet/Haiku | Opus 4.7 em tudo
**Selecao:** **Sonnet 4.6 em tudo** → `D-2b-01`
**Notas:** Single model id simplifica config; voice-match e critic precisam de qualidade alta. Mix pra Haiku no rewriter fica deferido pra P6 quando custo importar.

### Q1.2 — Prompt cache TTL e estrategia
**Opcoes:** Cache 5min default + 3 blocos cacheados (Recomendado) | Extended 1h | Sem cache
**Selecao:** **Cache 5min default; 3 blocos (system + few-shot + anti_patterns)** → `D-2b-02`, `D-2b-03`
**Notas:** Default 5min cobre N=5 do copywriter back-to-back + critic loop. Extended 1h sem ganho em v1 (1 run/dia tipico).

### Q1.3 — System prompt — unico ou por estagio
**Opcoes:** Por estagio em prompts/<stage>.md (Recomendado) | Unico compartilhado + delta
**Selecao:** **Por estagio em `prompts/<stage>.md`** → `D-2b-04`
**Notas:** Auditavel separado, cacheavel separado, tweakavel isolado. Charter de PROJECT.md fica embutido em cada prompt (copy-paste consciente; charter e curto).

---

## Area 2 — Anti-pattern checker

### Q2.1 — Como traduzir as 3 categorias em regras programaticas
**Opcoes:** Hibrido regex+LLM (Recomendado) | 100% regex | 100% LLM critic
**Selecao:** **Hibrido (default assumido — usuario nao respondeu Q2.1 mas confirmou Q2.2 alinhada com hibrido; sob instrucao "make the reasonable call and continue")** → `D-2b-05`
**Notas:** Regex pra hooks/vocab (determinístico, gratis), LLM pra estruturas (subjetivo). Caso usuario revise CONTEXT.md e reverta, alinhar D-2b-05 e D-2b-06 simultaneamente.

### Q2.2 — Onde fica a fonte das regras programaticas
**Opcoes:** anti_patterns.md canonico + parser (Recomendado) | YAML separado regerado | Constants Python
**Selecao:** **`templates/anti_patterns.md` canonico + parser em `app/critic/anti_patterns.py`** → `D-2b-06`
**Notas:** Sem sync drift, 1 lugar pra editar.

---

## Area 3 — Run slug + handoff entre estagios

### Q3.1 — Quem cria a pasta e como e o slug
**Opcoes:** Strategist cria, slug com pilar+angulo (Recomendado) | --run-slug obrigatorio | Timestamp puro
**Selecao:** **Strategist cria; `<YYYY-MM-DD-HHMMSS>-<pilar>-<angulo-kebab>`** → `D-2b-07`
**Notas:** Auditavel olhando filesystem (`ls data/runs/` ja conta historia). HHMMSS evita colisao (consistente D-2a-09).

### Q3.2 — Handoff entre CLIs
**Opcoes:** Manifest run.json + copia latest/ (Recomendado) | --run flag em cada CLI | SQLite
**Selecao:** **Manifest `run.json` + copia `data/runs/latest/`** → `D-2b-08`, `D-2b-09`
**Notas:** Windows compat = copy (nao symlink), ja decidido em D-2a-09 do analyst. SQLite fica pra P5 quando squad roda.

### Q3.3 — Defer signaling
**Opcoes:** status=deferred + exit 5 (Recomendado) | Sem signaling
**Selecao:** **`run.json.status=deferred` + `strategy.md` frontmatter `decision: defer` + copywriter exit 5** → `D-2b-10`
**Notas:** Defers isolados em `<slug>-deferred/`; latest/ so aponta pra runs que progrediram (evita confusao).

---

## Area 4 — Briefing flow + LLM mocking nos tests

### Q4.1 — Briefing opcional ou exigido
**Opcoes:** Opcional, sem brief strategist propoe (Recomendado) | Exigido sempre
**Selecao:** **Opcional** → `D-2b-11`
**Notas:** STRAT-01 ja loca como opcional. Sem briefing, strategist propoe topico+angulo a partir de gaps + audience_themes + top_k_posts. Com briefing (`--brief path/`), strategist ancora no briefing mas ainda pode `decision: defer`.

### Q4.2 — LLM mocking nos tests
**Opcoes:** Stub explicito + @pytest.mark.live (Recomendado) | Cassettes (vcrpy) | Sem mock
**Selecao:** **Stub explicito + smoke E2E real opt-in via `@pytest.mark.live`** → `D-2b-12`
**Notas:** Padrao reusado de P1 (DOM live tests). Stubs em `tests/fixtures/llm_responses/<stage>_<scenario>.json` matching SDK shape. Tests `not-live` rodam sem credencial.

### Q4.3 — Predicted_engagement (CRIT-01 informativo)
**Opcoes:** LLM critic emite junto (Recomendado) | Bayesian formal | Hardcode placeholder
**Selecao:** **LLM critic emite junto com voice/hook/spec** → `D-2b-13`
**Notas:** Cache hit reusado (top-K + system prompt ja cacheados); custo marginal. Bayesian fica pra P6 quando DB tiver volume (hoje 12 posts).

---

## Deferred / Scope creep

Usuario nao mencionou nada fora do escopo de P2b durante a discussao.
Deferred ideas listadas em CONTEXT.md sao "naturais" da analise, nao
cresceram da discussao.

## Claude's discretion

Itens decididos pelo Claude sem pergunta (PROJECT.md charter delegou
detalhes de implementacao):
- Charter de PROJECT.md embutido em cada `prompts/<stage>.md` (copy-paste
  consciente; charter e curto)
- Strategist `--brief` flag aceita absoluto OU relativo a CWD
- `<angulo-kebab>` no slug truncado em 40 chars, palavra completa
- `data/runs/latest/` so atualiza em runs nao-deferidos
- Defers vao pra `data/runs/<slug>-deferred/`
- Stub fixtures path: `tests/fixtures/llm_responses/<stage>_<scenario>.json`
- Smoke live: flag `--live-llm` separada de `--live-dom`

---

*End of log.*
