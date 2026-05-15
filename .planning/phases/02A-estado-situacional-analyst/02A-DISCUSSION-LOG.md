# Phase 2a Discussion Log — 2026-05-15

Audit trail of the discuss-phase session. Not consumed by downstream
agents — CONTEXT.md is the canonical record.

## Areas Selected

User chose all 4 proposed gray areas (multiSelect):
- Schema do situacao.json (formato dos campos)
- Classificacao de posts em pilares
- Detecao de DB stale (RZON-04)
- audience_themes extraction approach

## Area 1 — Classificacao de pilares

### Q1: Como atribuir um post a um dos 4 pilares?
Options: regex em keywords / LLM single-pass / Hybrid / Manual com fallback regex
**User selecionou:** Regex em keywords por pilar (sem LLM) — Recomendado
**Captura:** D-2a-01

### Q2: Onde guardar pilar e quando recalcular?
Options: reusar posts.theme (recalc nullos) / nova coluna posts.pilar / nao persistir
**User selecionou:** Reusar posts.theme + recalc a cada run (Recomendado)
**Captura:** D-2a-02

### Q3: Onde ficam as listas de keywords por pilar?
Options: YAML em references/pilares.yaml / constante Python / tabela SQLite
**User selecionou:** YAML em references/pilares.yaml (Recomendado)
**Captura:** D-2a-03

## Area 2 — DB stale detection (RZON-04)

### Q1: Como medir 'desatualizado'?
Options: MAX(posts.scraped_at) / MAX(posts.posted_at) / MAX(post_metrics.captured_at)
**User selecionou:** MAX(posts.scraped_at) (Recomendado)
**Captura:** D-2a-04

### Q2: Formato da recusa quando stale ou vazio?
Options: JSON stdout + exit 5 / stderr text + exit 5 / sempre exit 0 + status JSON
**User selecionou:** JSON estruturado em stdout + exit code 5 (Recomendado)
**Captura:** D-2a-05

## Area 3 — audience_themes extraction

### Q1: Como extrair audience_themes?
Options: Top N keywords (sem LLM) / LLM single-pass / Hybrid / Defer pra P6
**User selecionou:** Top N keywords por contagem (sem LLM) — Recomendado v1
**Captura:** D-2a-06 (parcial)

### Q2: Janela e formato do top_keywords?
Options: Top 10 / 30d / {word,count} | Top 15 / 60d / strings | Top 5 / 14d / count
**User selecionou:** Top 10, ultimos 30d, lista de [{word, count}] (Recomendado)
**Captura:** D-2a-06 (completo)

## Area 4 — Schema do situacao.json

### Q1: Formato de pillar_distribution_30d e gaps?
Options: tabela completa por pilar / 2 campos separados / lista flat
**User selecionou:** Tabela completa {pilar: {count, percent, ideal_percent, gap_percent}} (Recomendado)
**Captura:** D-2a-07

### Q2: Onde fica o top-K (RZON-05) e em que formato?
Options: embutido em situacao.json / arquivo separado top_k.json / markdown legivel
**User selecionou:** Embutido em situacao.json como top_k_posts (Recomendado)
**Captura:** D-2a-08

### Q3: Onde e como salvar situacao.json?
Options: data/runs/<timestamp>/ + symlink latest / data/situacao.json overwrite / stdout
**User selecionou:** data/runs/<YYYY-MM-DD-HHMM>/situacao.json + symlink (Recomendado)
**Captura:** D-2a-09 (substituido symlink por copy pra Windows compat — Claude's discretion)

## Claude's Discretion

Estes detalhes foram decididos sem pergunta explicita (low-impact decisions):
- Top-K default K=5 (consistente com RZON-05)
- Stopwords pt-BR: lista hardcoded ~150 palavras em `app/analyst/stopwords_pt.py`
- Timezone: America/Sao_Paulo (perfil e BR)
- Hook pattern v1: primeira linha do `text` apos split em `\n` (sem regex sofisticado)
- Gap severity: `-10 < gap < -5` = medium, `gap < -10` = high
- Window table em codigo Python (constante), nao YAML (tabela e estavel)
- Copy em vez de symlink (Windows compat)

## Deferred Ideas

Capturadas em `<deferred>` do CONTEXT.md:
- LLM-based theme extraction (P6)
- Hook pattern regex sofisticado (P3)
- Bench contra outros perfis (P3 opcional, ja em ROADMAP)
- OpenSquad integration (P5)
- Window table como YAML (defer ate ter razao real)
- Pillar matching com embeddings (P6 se regex falhar)

## Total Decisions

9 decisoes (D-2a-01 a D-2a-09) + 7 discretionary defaults + 6 deferred ideas.
