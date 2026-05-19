# linkedin-content-agent — Project Instructions

Agente que analisa minhas postagens recentes no LinkedIn, identifica padroes de
performance, e sugere novos posts no meu estilo. Repo separado do `buscarv`,
mas reusa pattern de Playwright + sessao persistente.

## Stack

- Python 3.13+
- Playwright (sync API) com persistent context pra scraping autenticado
- SQLite local (`data/linkedin.sqlite3`)
- LLM dual-backend (escolha via `LLM_BACKEND` no `.env`):
  - **Ollama local** (`LLM_BACKEND=ollama`, default no `.env.example`) — gratis,
    qwen2.5:7b roda em 5GB RAM, latencia ~3-4min/pipeline completo
  - **Anthropic Sonnet 4.6** (`LLM_BACKEND=anthropic`) — pago (~$0.27/pipeline),
    qualidade superior, prompt cache 5min
- Opcional: fal.ai pra imagens/capas; Streamlit pra UI

## Diretorios

- `scripts/` — entrypoints CLI (setup, scrape, init_db, geradores)
- `app/` — codigo de aplicacao (repo, scrapers, scoring)
  - `app/db/schema.sql` — fonte unica do schema
  - `app/repo.py` — gateway SQLite
  - `app/scrapers/` — adapters de raspagem (LinkedIn por enquanto)
- `templates/` — briefings de post, lista de anti-padroes
- `tests/` — pytest (smoke + unit)
- `.claude/agents/linkedin-content-manager.md` — agente Claude Code
- `.browser_profile/` — gitignored; sessao do Chromium logada

## Workflow basico

1. `python scripts/setup_session.py` — logar no LinkedIn (1x)
2. `python scripts/init_db.py` — criar DB local
3. `python scripts/scrape_my_activity.py --profile-slug <voce>` — puxar posts
4. `python -m app.analyst` — gera `data/situacao-latest.json`
5. Pipeline de drafts (sequencial, ~3-4min em Ollama / ~30s em Anthropic):
   ```powershell
   python -m app.strategist --situacao data/situacao-latest.json
   python -m app.copywriter --run data/runs/<slug>
   python -m app.critic --run data/runs/<slug> --situacao data/situacao-latest.json
   python -m app.rewriter --run data/runs/<slug> --situacao data/situacao-latest.json
   python -m app.presenter --run data/runs/<slug>
   ```
6. Abre `data/runs/<slug>/presented.md` pro top-3 drafts ranqueados.
7. (Opcional) Dashboard visual:
   ```powershell
   streamlit run app/ui.py
   # Abre http://localhost:8501 com 3 tabs: Estado | Analytics | Drafts
   ```
8. (Opcional) Carrossel PDF a partir de um draft:
   ```powershell
   python -m app.visuals carousel --draft data/runs/<slug>/drafts/v01.md --output carousel.pdf
   ```
9. Analytics CLI (free, puro SQL):
   ```powershell
   python -m app.analytics weekly       # melhores horarios + hooks + temas
   python -m app.analytics calibration  # MAE predicted vs real (precisa P6 archivist+performance_analyst rodando)
   ```
10. Learning loop (Phase 6): apos publicar um draft, registra no DB pra fechar o ciclo:
    ```powershell
    # Marca o draft escolhido como aprovado (le predicted_engagement do score)
    python -m app.archivist approve --run data/runs/<slug> --draft v02

    # Apos publicar no LinkedIn, cola a URL pra correlacionar com metricas reais
    python -m app.archivist publish --draft-id 7 --url https://linkedin.com/posts/...

    # Depois de >=7d publicado + scrape novo do feed, computa delta predicted vs real
    python -m app.performance_analyst run

    # MAE acumulado entre runs (drift do LLM)
    python -m app.analytics calibration
    ```
    Se draft passou no critico mas bombou na real, performance_analyst grava
    `data/anti_pattern_proposals/<ts>.md` pra voce decidir se vira anti-pattern
    em `templates/anti_patterns.md` (passo manual — LEARN-04 exige aprovacao humana).

> **Migracoes:** ao puxar Phase 6, rode `python scripts/init_db.py` no DB existente
> — adiciona colunas `predicted_engagement`/`predicted_at`/`published_url` em `drafts`
> e a tabela `model_calibration` (idempotente; safe pra re-rodar).

## Regras de estilo dos posts

Ver `templates/anti_patterns.md`. Resumo:
- Primeira pessoa, especifica, numeros reais
- Sem hooks saturados ("perdi X horas", "ninguem te conta")
- Sem pergunta final generica
- Sem travessao na escrita PT-BR

## Secrets

- `.env` na raiz (gitignored). Template em `.env.example`.
- `LLM_BACKEND=ollama` (default no template) — sem chave, gratis.
- `LLM_BACKEND=anthropic` — exige `ANTHROPIC_API_KEY`. Custa.
- Nunca commitar cookies do `.browser_profile/`

## Setup Ollama (uma vez)

```powershell
winget install Ollama.Ollama
# (service auto-starta no Windows; verifica em http://localhost:11434)
ollama pull qwen2.5:7b  # 4.4GB, PT-BR + JSON mode robusto
pip install -r requirements.txt  # inclui `ollama` SDK
```

Mudar modelo: edita `OLLAMA_MODEL` no `.env` (ex: `llama3.1:8b`, `gemma2:9b`).
