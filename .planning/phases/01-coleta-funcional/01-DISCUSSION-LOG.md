# Phase 1: Coleta funcional - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md -- this log preserves the alternatives considered.

**Date:** 2026-05-14
**Phase:** 1-Coleta funcional
**Areas discussed:** Estrategia do spike DOM, Resiliencia + saida do scraper, Escopo de coleta de comentarios, Engagement_rate + organizacao do loader

---

## Area 1 - Estrategia do spike DOM

### Q1.1: Formato do output do spike

| Option | Description | Selected |
|--------|-------------|----------|
| Markdown puro (doc estatica) | Lista selectors com snippet de exemplo. Degrada silenciosamente quando LinkedIn muda DOM. | |
| Markdown + pytest live (selectors-as-contract) | MD + `tests/test_dom_selectors_live.py` (`@pytest.mark.live`, default skip) que afirma >=1 match por selector. Roda manualmente. | ✓ |
| So codigo (constantes em `selectors.py`) | Pula MD, selectors viram dataclasses tipadas. Mais leve mas pula o passo de DOCUMENTAR que e o ponto do spike. | |
| MD + snapshot HTML em fixtures | Spike salva HTML real sanitizado; testa offline. Determinismo, mas LinkedIn muda mais rapido que fixture vive. | |

**User's choice:** Claude's discretion ("aqui voce pode escolher o que achar melhor")
**Notes:** Claude escolheu opcao 2. Rationale: doc-only degrada sem aviso; fixture obsoleta semanalmente; code-only pula o passo de devagar+documentar.

### Q1.2 (cascata): Escopo do spike

Decidido sem AskUserQuestion: cobre 4 superficies de uma vez (post card, metricas, expansao de comentarios, sentinel de fim-de-lista). Evita 2 spikes separados depois.

---

## Area 2 - Resiliencia + saida do scraper

### Q2.1: Comportamento em falha de selector individual

| Option | Description | Selected |
|--------|-------------|----------|
| Degrada gracioso, campo vira `null` + warning | Maximiza yield mas pode entrar dado parcial silenciosamente. | |
| Falha hard no primeiro campo ausente | Conservador, custa runs perdidos. | |
| Tier por criticidade (criticos raise, secundarios null+warning) | Identidade do post nunca parcial; metricas toleram null e recapturam. | ✓ |
| Degrada gracioso + circuit breaker por taxa (>30% => abort) | Detecta drift estrutural sem morrer no 1o glitch. Adiciona threshold. | |

**User's choice:** Claude's discretion ("pode seguir como achar melhor")
**Notes:** Claude escolheu opcao 3. Criticos: urn, text, posted_at, url. Secundarios: media_type + todas metricas + theme + hook_pattern.

### Q2.2: Output + loader

| Option | Description | Selected |
|--------|-------------|----------|
| JSON intermediario + loader separado (2 comandos) | Decoupla failure modes; re-load sobre scrape antigo nao queima run. | ✓ |
| Scraper grava direto no SQLite | Sem JSON; perde snapshot bruto, bugs no parser forcam re-scrape. | |
| JSON + loader como funcao no mesmo script | 1 entrypoint, internamente passa por JSON. Mistura responsabilidades. | |
| JSON + loader inline obrigatorio (1 caminho) | JSON e debug-only; loader sempre roda junto. | |

**User's choice:** Claude's discretion (usuario reforcou "em todas as perguntas pode seguir como achar melhor")
**Notes:** Claude escolheu opcao 1. Rationale: scrape e rate-limited <=2/semana; bugs no parser nao podem queimar run.

### Q2.3 (cascata): Cadencia do save-as-you-go

Decidido sem AskUserQuestion: por POST. Atomic rename (.tmp + replace).

---

## Area 3 - Escopo de coleta de comentarios

Todas as decisoes desta area tomadas via Claude's discretion (usuario delegou explicitamente).

- D-06: Reusa mesma `BrowserContext`/page do scrape principal. Evita risco antifraud e custo de N contexts.
- D-07: So top-level. Replies ficam fora de v1; coluna `is_reply` no schema preserva forward-compat.
- D-08: Default 50 comentarios/post, `--comment-limit N` pra override.

---

## Area 4 - Engagement_rate + organizacao do loader

Todas as decisoes desta area tomadas via Claude's discretion.

Conflito real detectado:
- `app/repo.py:139-163` calcula `(r+c+s)/impressions`
- `REQUIREMENTS.md METRICS-03` propoe `(r + 5c + 10s) / max(impressions, 100)`

**Resolucao (D-09):** Nenhum dos dois em Python. Criar VIEW SQL `post_engagement` com formula visivel. P6 (calibracao) troca uma string SQL.

Demais decisoes:
- D-10: `app/loaders/activity.py` + `LoadReport` frozen dataclass
- D-11: Dedupe de snapshot por valores identicos dentro de 24h (parametrizavel)
- D-12: `INSERT OR IGNORE` em comentarios via PK natural; updates de comment.text => v2

---

## Claude's Discretion

Apos a Q2.2 o usuario enviou mensagem explicita: "em todas as perguntas pode
seguir como achar melhor". Todas as decisoes restantes (Q2.3 + Area 3 + Area 4)
foram tomadas pelo Claude com rationale documentado em CONTEXT.md `<decisions>`.

## Deferred Ideas

Capturadas no `<deferred>` da CONTEXT.md:
- Replies em comentarios (v2)
- Paginacao completa de comentarios pra posts com 200+ (override CLI cobre v1)
- Migration que dropa coluna `engagement_rate` legacy (phase de cleanup)
- Atualizacao de `comment.text` quando LinkedIn permite edicao (v2)
- Embeddings pra dedupe semantica (ja deferido pra P6 no PROJECT.md)
