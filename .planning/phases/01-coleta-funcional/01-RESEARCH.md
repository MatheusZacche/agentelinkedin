# Phase 1: Coleta funcional - Research

**Researched:** 2026-05-14
**Domain:** authenticated LinkedIn scraping (Playwright) + idempotent SQLite loader on Windows/OneDrive
**Confidence:** HIGH (stack/patterns) / MEDIUM (live DOM selectors — by design, spike covers this)

## Summary

A Phase 1 e um pipeline de **2 etapas** (scraper produz JSON, loader popula SQLite — D-04) com 12 decisoes ja travadas. A pesquisa confirma que o stack escolhido (Playwright sync `launch_persistent_context` + SQLite WAL + `os.replace` atomico + frozen dataclass `LoadReport`) e o caminho idiomatico em 2026 para este perfil de problema (single-user, scrape <=2/semana, sem necessidade de stealth pesado). Nao ha decisao tecnica grande pendente — o que falta e **executar o spike DOM (D-01/D-02)** porque selectors do LinkedIn nao tem fonte oficial e mudam a cada 4-8 semanas [CITED: scrapfly.io/blog/posts/how-to-scrape-linkedin].

Os pontos de risco real sao: (1) **DOM drift** — mitigado por `references/dom-selectors.md` + `@pytest.mark.live` (D-01); (2) **OneDrive interagindo com `os.replace` atomico** — descoberto risco real e propostas mitigacoes abaixo; (3) **playwright/pytest NAO estao instalados** no Python 3.14 do sistema (verificado via `pip list`) — Wave 0 precisa instalar deps E criar venv; (4) **VIEW `post_engagement`** em SQLite com window function para "latest snapshot per post" e padrao bem documentado mas tem armadilha de performance se indices estiverem errados.

**Primary recommendation:** Comecar pela **Wave 0** (venv + deps install + `pytest.ini`/`pyproject.toml` com `--strict-markers` e `markers = ["live: ..."]`), depois Wave 1 (spike DOM via Playwright MCP gerando `references/dom-selectors.md` + `tests/test_dom_selectors_live.py`), e so em Wave 2 expandir `_extract_posts`. Tudo o que vier antes do spike vai bater contra DOM real, e a unica documentacao confiavel e o que o spike produzir.

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| SCRAPE-01 | Abrir `/recent-activity/all/` com sessao persistente, N scrolls parametrizavel | `launch_persistent_context` + `--max-scrolls` ja no esqueleto; padrao confirmado [CITED: medium.com — Gdatawell, Mastering Persistent Sessions]. Scroll com `random.uniform(1.5, 3.5)` ja presente alinha com guidance anti-detection [CITED: vayne.io/en/blog/linkedin-scraping-guide-2026]. |
| SCRAPE-02 | `_extract_posts` parseia `urn`, texto, posted_at, media flags via selectors validados | Selector base `div.feed-shared-update-v2` com `data-urn` contendo `activity` confirmado em fontes externas [CITED: github.com/becek1 gists]; precisa validar via spike (D-01). Trabalhar via **Playwright Locators** (auto-waiting) em vez de `query_selector` legado [CITED: playwright.dev/python/docs/locators]. |
| SCRAPE-03 | Capturar comentarios via `/feed/update/<urn>/...` ou expansao inline | Endpoint Voyager publico nao documentado por LinkedIn [CITED: linkdapi.com, dev.to/scofieldidehen]; URL `https://www.linkedin.com/feed/update/urn:li:activity:<id>/` e estavel e funciona authenticada. Spike (D-02 item 3) decide entre inline expander vs page navigation. |
| SCRAPE-04 | Save-as-you-go: JSON parcial gravado a cada batch | D-05 estendeu para **per-post** (mais granular). Padrao `write .tmp + os.replace`. **OneDrive risco confirmado** — ver Pitfall 2. |
| SCRAPE-05 | Spike inicial: inspecao DOM via Playwright MCP gera `references/dom-selectors.md` | D-01: spike produz markdown + `tests/test_dom_selectors_live.py` (gate `@pytest.mark.live`). Padrao `pytest.mark.live` com opt-in confirmado [CITED: docs.pytest.org/en/stable/example/markers.html]. |
| METRICS-01 | Snapshot `(reactions, comments, shares, impressions opcional)` em `post_metrics` | Tabela `post_metrics` ja tem PK composta `(post_id, captured_at)` aceitando multiplos snapshots. `record_metrics` em `repo.py` ja faz INSERT (precisa virar APPEND idempotente — ver D-11). |
| METRICS-02 | Loader idempotente: upsert em `posts`, append em `post_metrics` | D-10: novo `app/loaders/activity.py` com `load_activity_json(json_path, db_path) -> LoadReport`. D-11: dedupe snapshot por valores identicos dentro de `dedupe_window_hours` (default 24h). D-12: comentarios via `INSERT OR IGNORE`. |
| METRICS-03 | `engagement_rate` armazenado em view ou coluna gerada | D-09: SQL VIEW `post_engagement` com `(r + 5c + 10s) / NULLIF(MAX(COALESCE(impressions,0), 100), 0)` sobre snapshot mais recente. VIEW preferido a generated column porque computa sobre JOIN posts × post_metrics (latest), nao sobre coluna unica [CITED: sqlite.org/lang_createview.html, sqlite.org/gencol.html]. |

</phase_requirements>

## Project Constraints (from CLAUDE.md)

Diretivas a respeitar no plano (extraidas de `CLAUDE.md`):

- **Python 3.13+** (sistema atualmente tem 3.14.3 — compativel).
- **Playwright sync API** com `launch_persistent_context` apontando para `.browser_profile/` (gitignored).
- **SQLite local** em `data/linkedin.sqlite3` (gitignored via `*.sqlite3` e `data/`).
- **Sem `print`**, usar `logging`. `scrape_my_activity.py` ja segue isso; loader deve seguir tambem.
- **Diretorios:** `scripts/` para CLI entrypoints, `app/` para codigo (com `app/loaders/` a criar — D-10 ja autorizou), `tests/` para pytest.
- **Anti-padroes** em `templates/anti_patterns.md` aplicam-se ao gerador (P2b), NAO ao scraper/loader. P1 nao precisa consumir.
- **`.browser_profile/` e `data/*.sqlite3` gitignored** — confirmado em `.gitignore` linhas 24-35.
- **Plataforma alvo:** Windows. Implica testar `os.replace` em Windows + OneDrive (workspace esta sob OneDrive — confirmado pelo path `C:\Users\zacch\OneDrive\...`).
- **Type annotations completos**: PEP 8 + `from __future__ import annotations` ja em uso em `repo.py` e `scrape_my_activity.py`. Manter.
- **Ruff + black + pytest** como tooling (em `requirements.txt`).

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Browser session + authenticated navigation | Browser/Client (Playwright Chromium) | — | Unica camada que consegue acessar LinkedIn autenticado; `launch_persistent_context` em `.browser_profile/` mantem cookies. |
| DOM extraction (parse cards, metrics, comments) | Browser/Client (Playwright Locators) | — | Tem que rodar dentro da page para acessar DOM live. Pure Python parser nao funciona porque a SPA renderiza via JS. |
| Mojibake fix / text normalization | Application (Python in-process) | — | Pos-extracao, antes de serializar. Decisao se mantem `_un_mojibake` esta em research domain 8. |
| Atomic JSON snapshot (save-as-you-go) | Application (Python `os.replace`) | OS (FS atomic rename) | `os.replace` delega ao OS; Windows tem semantica POSIX-like em 3.3+. OneDrive sync e ortogonal mas pode causar conflito de file (ver Pitfall 2). |
| JSON → SQLite ETL (loader) | Application (`app/loaders/activity.py`) | Persistence (SQLite via `app/repo.py`) | Loader e PURE function de JSON path + DB path → `LoadReport`. Repo continua dono de SQL/DDL. |
| Idempotencia / dedupe | Persistence (SQLite SQL: ON CONFLICT, INSERT OR IGNORE) + Application logic (D-11 window check) | — | Comentarios e posts: SQL puro (`INSERT OR IGNORE`/`ON CONFLICT`). Snapshots: precisa logica Python (read latest, comparar valores) pois e dedupe semantico, nao por PK. |
| Engagement rate calculation | Persistence (SQL VIEW) | — | D-09: removido de Python, vive em `post_engagement` VIEW. Visivel/auditavel em uma linha. P2a (analyst) consome a VIEW, nao a coluna. |
| Test gating (live vs offline) | Test infrastructure (pytest markers) | — | `@pytest.mark.live` com `--strict-markers` + addopts default `-m "not live"`. |

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `playwright` | 1.59.0 (PyPI 2026-04-29) [VERIFIED: PyPI JSON API] | Browser automation autenticado | Stack ja em `requirements.txt` (`>=1.46`); upstream estavel e Microsoft-mantained [CITED: github.com/microsoft/playwright-python/releases]. `sync_playwright` + `launch_persistent_context` e o caminho documentado para reusar sessao logada [CITED: playwright.dev/python/docs/release-notes]. |
| `sqlite3` (stdlib) | bundled 3.50.4 [VERIFIED: `python -c "import sqlite3; print(sqlite3.sqlite_version)"`] | DB local + VIEW + WAL | Suporta `CREATE VIEW IF NOT EXISTS`, window functions (3.25+), `NULLIF`, `COALESCE` — tudo necessario para D-09. WAL mode ja ligado em `schema.sql:5`. |
| `pytest` | 9.0.3 [VERIFIED: PyPI JSON API; requirements.txt fixa `>=8.0`] | Test framework + markers | `@pytest.mark.live` com config em `[tool.pytest.ini_options]` markers + `addopts = -m "not live"` e o padrao canonico [CITED: docs.pytest.org/en/stable/example/markers.html]. |
| `dataclasses` (stdlib) | bundled | `LoadReport` frozen DTO (D-10) | `@dataclass(frozen=True)` raises `FrozenInstanceError` em assignment, ideal para reports imutaveis retornados de funcao [CITED: docs.python.org/3/library/dataclasses.html]. |
| `logging` (stdlib) | bundled | Structured logs (warnings de campo secundario faltando, D-03) | Ja em uso no `scrape_my_activity.py:43-47`. Manter padrao. |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `argparse` (stdlib) | bundled | CLI parsing (`--profile-slug`, `--max-scrolls`, `--output`, `--comment-limit`) | Ja em uso. Adicionar `--comment-limit N` (D-08) e (no loader) `--dedupe-window-hours` (D-11). |
| `pathlib.Path` (stdlib) | bundled | Manipulacao de caminhos | Ja em uso. Importante: usar `Path.resolve()` para evitar surpresa com OneDrive paths Unicode (`Área de Trabalho`). |
| `json` (stdlib) | bundled | Serializar `activity.json` | `json.dumps(payload, ensure_ascii=False, indent=2)`. **NAO usar `ensure_ascii=True`** — vai escapar caracteres pt-BR. |
| `random.uniform` (stdlib) | bundled | Jitter entre scrolls/cliques | Ja em uso. Manter range 1.5-3.5s entre scrolls. Heuristica anti-detection [CITED: vayne.io 2026]. |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `playwright` vanilla | `patchright` 1.59.1 [VERIFIED: PyPI] (drop-in stealth fork) [CITED: github.com/Kaliiiiiiiiii-Vinyzu/patchright-python] | Patchright remove flags como `--enable-automation` e `--disable-blink-features=AutomationControlled` que vazam `navigator.webdriver`. **Pro:** menor risco de bloqueio. **Con:** dependencia extra, sessao logada manualmente ja mitiga muito do fingerprint (cookies validos > qualquer stealth). **Recomendacao: NAO trocar em P1.** Com <=2 runs/semana + sessao logada via `setup_session.py`, vanilla playwright e suficiente. Reconsiderar se Pitfall "challenge intermitente" aparecer apos P1 estar rodando. |
| SQL VIEW para engagement | Generated column `STORED` em `post_metrics` (SQLite 3.31+) | Generated column nao pode referenciar OUTRA TABELA (so a propria row) [CITED: sqlite.org/gencol.html]. D-09 requer "latest snapshot" — precisa joinar `posts` ou usar window function. VIEW e correto. |
| `os.replace` (atomic) | `tempfile.NamedTemporaryFile` + `shutil.move` | `os.replace` ja e atomico no Windows desde Python 3.3 [CITED: github.com/untitaker/python-atomicwrites issue #25]. `shutil.move` cai em copy+delete se cross-filesystem, perdendo atomicidade. **`os.replace` mantido.** |
| WAL mode SQLite | DELETE journal mode | WAL ja ligado em `schema.sql:5`. Permite UM writer + N readers simultaneos [CITED: sqlite.org/wal.html]. Em P1 nao ha concorrencia real (so loader escreve), mas WAL nao prejudica e libera P2a (analyst) ler durante scrape se preciso. **Manter WAL.** |
| pytest live marker | `pytest --runlive` flag custom via `addoption` hook | Custom flag e mais "config code"; marker e padrao idiomatico [CITED: docs.pytest.org]. **Marker mantido.** |

**Installation (Wave 0):**

```bash
# Criar venv (recomendado — sistema esta em Python 3.14, requirements pede >=3.13)
python -m venv .venv
.venv\Scripts\activate    # PowerShell: .\.venv\Scripts\Activate.ps1

# Instalar deps + browser
pip install -r requirements.txt
playwright install chromium
```

**Version verification:** Versoes acima foram cross-checadas contra PyPI JSON API em 2026-05-14.

## Architecture Patterns

### System Architecture Diagram

```
┌──────────────────────────────────────────────────────────────────────┐
│                  Phase 1 Pipeline (2 steps, D-04)                    │
└──────────────────────────────────────────────────────────────────────┘

[user CLI invocation]
     │
     │ python scripts/scrape_my_activity.py \
     │   --profile-slug X --max-scrolls 5 --comment-limit 50 \
     │   --output runs/<date-slug>/activity.json
     ▼
┌──────────────────────────────┐
│  scrape_my_activity.py       │
│  (PROCESS 1 — browser open)  │
└──────────────────────────────┘
     │
     │ launch_persistent_context(.browser_profile/, headless=False)
     │       │
     │       ├──► circuit breaker pre-extract (challenge URL/text)
     │       │
     │       ├──► page.goto(/recent-activity/all/)
     │       │
     │       ├──► loop: scroll + sleep(uniform 1.5-3.5)
     │       │
     │       ├──► _extract_posts(page):
     │       │      for each post card (locator div.feed-shared-update-v2):
     │       │         1. parse urn from data-urn attribute
     │       │         2. extract text, posted_at, media_type
     │       │         3. extract reactions/comments/shares counts
     │       │         4. expand comments inline OR click "ver mais"
     │       │            → for each top-level comment (limit 50, D-08):
     │       │                parse comment_id, author, text, posted_at
     │       │         5. ATOMIC WRITE: append to runs/.../activity.json
     │       │            (write .tmp + os.replace, D-05)
     │       │
     │       ├──► circuit breaker post-comments (LinkedIn often
     │       │     challenges AFTER N interactions)
     │       │
     │       └──► ctx.close()
     │
     ▼
   runs/<date-slug>/activity.json  [artifact, gitignored]
     │
     │ python scripts/load_run.py --run runs/<date-slug>/activity.json
     ▼
┌──────────────────────────────┐
│  scripts/load_run.py         │ (thin CLI wrapper)
└──────────────────────────────┘
     │ load_activity_json(json_path, db_path) -> LoadReport
     ▼
┌──────────────────────────────┐
│  app/loaders/activity.py     │ (PROCESS 2 — pure ETL, no browser)
└──────────────────────────────┘
     │
     ├──► for each post in JSON:
     │       repo.upsert_post(...)                  ─► posts table (UPSERT)
     │
     │       latest_snap = SELECT * FROM post_metrics WHERE post_id = ?
     │                     ORDER BY captured_at DESC LIMIT 1
     │       if dedupe_window not expired AND values identical:
     │            SKIP                              ─► report.metrics_skipped_duplicate += 1
     │       else:
     │            APPEND new snapshot               ─► post_metrics (PK composta)
     │
     │       for each comment in post.comments:
     │            repo.insert_comment(...)          ─► INSERT OR IGNORE (D-12)
     │
     └──► return LoadReport(posts_upserted, metrics_appended,
                            metrics_skipped_duplicate, comments_inserted,
                            comments_skipped_duplicate, warnings,
                            aborted_reason)

┌──────────────────────────────┐
│  SQLite (data/linkedin.sqlite3)  WAL mode
└──────────────────────────────┘
     │
     ├──► table:  posts  (PK = post_id urn)
     ├──► table:  post_metrics  (PK = (post_id, captured_at))
     ├──► table:  comments_received  (PK = comment_id)
     └──► VIEW:   post_engagement  ← read by P2a social-analyst
                  formula: (r + 5c + 10s) / NULLIF(MAX(COALESCE(imp,0), 100), 0)
                  scope: latest snapshot per post (window function)
```

**Data flow notes:**

- O artefato intermediario `runs/<date-slug>/activity.json` permite re-run do loader sem refazer scrape (D-04 rationale).
- `_extract_posts` faz **save-as-you-go por post** (D-05), nao por scroll. Cada post extraido aciona rewrite atomico do JSON inteiro. Custo: O(N) writes para N posts. Para perfil-alvo (10-50 posts/scrape), e desprezivel.
- Loader e **pura funcao de path JSON → DB**. Sem efeito colateral fora do DB. Testavel sem browser.

### Recommended Project Structure

Estrutura existente preservada; **adicionar** apenas `app/loaders/` (D-10) e arquivos de teste/doc.

```
linkedin-content-agent/
├── app/
│   ├── __init__.py
│   ├── repo.py                       # gateway SQLite (existente — modificar)
│   ├── db/
│   │   └── schema.sql                # adicionar VIEW post_engagement (D-09)
│   ├── loaders/                      # NOVO (D-10)
│   │   ├── __init__.py
│   │   └── activity.py               # load_activity_json + LoadReport
│   └── scrapers/                     # existente (vazio); pode ficar como esta
├── scripts/
│   ├── init_db.py                    # existente
│   ├── setup_session.py              # existente — NAO MEXER
│   ├── scrape_my_activity.py         # existente — preencher _extract_posts
│   └── load_run.py                   # NOVO — thin CLI sobre app.loaders.activity
├── references/
│   └── dom-selectors.md              # NOVO (D-01) — gerado pelo spike
├── tests/
│   ├── __init__.py
│   ├── conftest.py                   # NOVO — fresh_db fixture compartilhada
│   ├── test_repo_smoke.py            # existente — manter
│   ├── test_loader_activity.py       # NOVO — unit tests do loader
│   ├── test_dom_selectors_live.py    # NOVO (D-01) — gated por @pytest.mark.live
│   └── fixtures/
│       └── activity_sample.json      # NOVO — JSON fixture para loader tests
├── pyproject.toml                    # NOVO — pytest config + markers
└── requirements.txt                  # existente
```

### Pattern 1: Playwright Locators sobre query_selector

**What:** Usar `page.locator(...)` em vez de `page.query_selector(...)`. Locators tem auto-waiting embutido.

**When to use:** Em todo `_extract_posts`. Locators sao a API canonica em Playwright 1.59 [CITED: playwright.dev/python/docs/locators].

**Example:**

```python
# Source: https://playwright.dev/python/docs/locators (verified 2026-05-14)
# Iterate todos os cards de post no feed
cards = page.locator("div.feed-shared-update-v2[data-urn*='activity']")
count = cards.count()
for i in range(count):
    card = cards.nth(i)
    # auto-wait: card.locator(...) aguarda elemento aparecer
    urn = card.get_attribute("data-urn")
    text_locator = card.locator("div.update-components-text")
    if text_locator.count() == 0:
        log.warning("post %s sem texto visivel; pulando", urn)
        continue
    text = _un_mojibake(text_locator.inner_text(timeout=2000))
```

### Pattern 2: VIEW para "latest snapshot per post"

**What:** `CREATE VIEW post_engagement` com `ROW_NUMBER() OVER (PARTITION BY post_id ORDER BY captured_at DESC)` para pegar so o snapshot mais recente.

**When to use:** D-09 — `engagement_rate` calculado em SQL sobre snapshot recente.

**Example:**

```sql
-- Source: combinacao de patterns de sqlite.org/windowfunctions.html (verified 2026-05-14)
-- e D-09 (formula final acordada)
CREATE VIEW IF NOT EXISTS post_engagement AS
WITH latest AS (
    SELECT
        post_id,
        reactions,
        comments,
        shares,
        impressions,
        captured_at,
        ROW_NUMBER() OVER (
            PARTITION BY post_id
            ORDER BY captured_at DESC
        ) AS rn
    FROM post_metrics
)
SELECT
    p.post_id,
    p.posted_at,
    p.text,
    p.media_type,
    p.theme,
    p.hook_pattern,
    l.reactions,
    l.comments,
    l.shares,
    l.impressions,
    l.captured_at AS metrics_captured_at,
    CAST(l.reactions + 5 * l.comments + 10 * l.shares AS REAL)
        / NULLIF(MAX(COALESCE(l.impressions, 0), 100), 0)
        AS engagement_rate
FROM posts p
JOIN latest l ON l.post_id = p.post_id AND l.rn = 1;
```

**Notas:**

- `MAX(COALESCE(impressions, 0), 100)` — `MAX` aqui e a forma **scalar** de SQLite (varias args), nao a aggregate. Retorna o maior entre 0 (substituto de NULL) e 100. Confirma a formula de D-09.
- `NULLIF(..., 0)` defensivo — embora `MAX(..., 100)` nunca retorne 0, deixa explicito que divisao por zero gera NULL, nao erro.
- `CAST(... AS REAL)` forca aritmetica de ponto flutuante (sem cast, SQLite faz INTEGER division).
- `ROW_NUMBER()` requer SQLite 3.25+. Sistema tem 3.50.4 [VERIFIED]. OK.
- Index `idx_metrics_captured` em `post_metrics(captured_at DESC)` ja existe (`schema.sql:86`) — suporta a window function eficientemente para single-user com ~100-500 posts.

### Pattern 3: Frozen dataclass para LoadReport

**What:** D-10 especifica `LoadReport` como `@dataclass(frozen=True)`. Padrao Python idiomatico para DTOs imutaveis.

**When to use:** Retorno do loader. Audit-friendly, equality semantica gratis, immutable.

**Example:**

```python
# Source: docs.python.org/3/library/dataclasses.html (verified 2026-05-14)
# Combinado com D-10 spec
from __future__ import annotations
from dataclasses import dataclass, field

@dataclass(frozen=True)
class LoadReport:
    posts_upserted: int = 0
    metrics_appended: int = 0
    metrics_skipped_duplicate: int = 0
    comments_inserted: int = 0
    comments_skipped_duplicate: int = 0
    warnings: tuple[str, ...] = ()       # tuple, nao list (frozen-safe)
    aborted_reason: str | None = None

    @property
    def succeeded(self) -> bool:
        return self.aborted_reason is None
```

**Nota:** D-10 lista `warnings: list[str]`. `list` mutavel viola `frozen=True` em assignment, mas pode ser passado no constructor. Trocar para `tuple[str, ...]` evita pegadinha quando alguem tenta `report.warnings.append(...)`. Recomendar essa mudanca ao planner.

### Pattern 4: pytest live marker com opt-in default-skip

**What:** Marker `@pytest.mark.live` com `--strict-markers` + `addopts = -m "not live"` no `pyproject.toml`. Testes live so rodam quando user chama `pytest -m live` explicito.

**When to use:** D-01 — `test_dom_selectors_live.py` requer browser autenticado, nao pode rodar em CI nem em smoke.

**Example:**

```toml
# Source: docs.pytest.org/en/stable/example/markers.html (verified 2026-05-14)
# pyproject.toml
[tool.pytest.ini_options]
minversion = "8.0"
addopts = "-ra -q --strict-markers -m 'not live'"
testpaths = ["tests"]
markers = [
    "live: requires authenticated LinkedIn browser session via setup_session.py (run with: pytest -m live)",
]
```

```python
# tests/test_dom_selectors_live.py
import pytest
from playwright.sync_api import sync_playwright

@pytest.mark.live
def test_post_card_locator_finds_at_least_one():
    """Validates current LinkedIn DOM exposes post cards with data-urn=activity."""
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=".browser_profile",
            headless=False,
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://www.linkedin.com/in/PROFILE_SLUG/recent-activity/all/")
        page.wait_for_load_state("domcontentloaded")
        cards = page.locator("div.feed-shared-update-v2[data-urn*='activity']")
        assert cards.count() >= 1, "post card selector quebrou — atualizar dom-selectors.md"
        ctx.close()
```

### Anti-Patterns to Avoid

- **`page.query_selector_all` em vez de `page.locator`:** Locator e a API canonica em Playwright 1.59; `query_selector` legacy nao tem auto-waiting [CITED: playwright.dev/python/docs/locators]. Use `locator().count()` e `.nth(i)`.
- **Headless=True para LinkedIn:** Headless leak signal `HeadlessChrome` no User-Agent [CITED: zenrows.com/blog/patchright]. `setup_session.py` ja usa `headless=False` (linha 38); `scrape_my_activity.py` ainda aceita `--headless` flag (linha 174) — **manter default False; nao usar `--headless` em runs reais**.
- **Calculo de `engagement_rate` em Python:** D-09 explicita — sai do `repo.record_metrics` e migra para VIEW. Plano deve **remover** as linhas 148-150 de `repo.py`.
- **`INSERT OR REPLACE` em `post_metrics`:** Atual `repo.record_metrics:155` usa `INSERT OR REPLACE`. Como PK e composta `(post_id, captured_at)` e cada run gera `captured_at` novo, o REPLACE quase nunca dispara — mas e semantica errada. **Trocar para `INSERT` plain**; dedupe vira responsabilidade do loader (D-11), nao do repo.
- **Bloqueio sincrono longo em `page.evaluate("scrollBy")`:** Atual codigo faz `page.evaluate(...)` + `time.sleep(uniform 1.5-3.5)`. Funciona, mas considere `page.mouse.wheel(0, 800)` que gera evento real de scroll (menos fingerprint de "javascript-only scroll"). Marginal em <=2 runs/semana — opcional.
- **Salvar JSON sem `ensure_ascii=False`:** Mojibake-na-saida. `scrape_my_activity.py:164` ja faz certo. Manter.
- **`os.rename` em vez de `os.replace`:** No Windows, `os.rename` falha se destino existe; `os.replace` substitui atomicamente [CITED: github.com/untitaker/python-atomicwrites issue #25]. **Usar sempre `os.replace`.**

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Persistent browser session | Custom cookie jar + httpx session | `playwright.sync_api.sync_playwright().chromium.launch_persistent_context(user_data_dir=...)` | LinkedIn faz fingerprint de TLS + JS execution; pure HTTP nao consegue extrair conteudo de SPA. |
| Atomic file write | Manual rename + try/except + fallback copy | `os.replace(tmp_path, final_path)` (atomic em Python 3.3+ no Windows) | Atomic em todas plataformas suportadas; sem race window. |
| "Latest snapshot per post" query | LEFT JOIN + correlated subquery em Python | SQL `ROW_NUMBER() OVER (PARTITION BY ... ORDER BY ...) = 1` (VIEW) | Window function = single index scan em `idx_metrics_captured`; correlated subquery seria O(N²). |
| Idempotent post insert | Check-then-insert from Python | SQL `INSERT ... ON CONFLICT(post_id) DO UPDATE` | Atomico em uma trip; race-free. `repo.upsert_post` ja implementa. |
| Idempotent comment insert | Check-then-insert | SQL `INSERT OR IGNORE` | D-12 explicita. Single statement, PK enforcement. |
| DOM selector validation | Salvar HTML fixture + diff bytes | `@pytest.mark.live` que assert `locator(sel).count() >= 1` (D-01) | Fixture HTML degrada em semanas; live test e fonte de verdade. |
| Frozen DTO with equality semantics | Custom `__init__`/`__eq__`/`__hash__` | `@dataclass(frozen=True)` | Stdlib, type-checker friendly, audit-friendly. |
| Test marker default-skip | Custom `pytest_collection_modifyitems` hook | `addopts = -m "not live"` em `pyproject.toml` | Stdlib pytest config; CLI override `-m live` simples. |
| Anti-detection (UA spoof, plugin spoof) | Custom JS injection | Patchright (drop-in fork) [CITED: github.com/Kaliiiiiiiiii-Vinyzu/patchright-python] — **mas nao instalar em P1** | Sessao logada via cookies validos derrota 80% do fingerprint. Patchright e overkill para <=2 runs/semana de perfil proprio. Reconsiderar se challenge intermitente aparecer. |
| Mojibake detection | regex elaborada | `if 'Ã' in s: s.encode('latin-1').decode('utf-8')` (ja em `scrape_my_activity.py:69-83`) | Pattern reaproveitado do buscarv. **MAS** verificar Pitfall 5 — pode ser desnecessario com Playwright `inner_text()`. |

**Key insight:** O Phase 1 e fundamentalmente um **problema de plumbing** (browser → JSON → SQLite) que ja tem ferramentas idiomaticas em stdlib + Playwright. Nao ha decisao tecnica que exija biblioteca exotica. A unica area onde "hand-roll" parece tentador e selectors de DOM — e ai a **decisao correta e nao codar antes de fazer spike** (D-01).

## Runtime State Inventory

> Phase 1 e greenfield (cria modulo novo `app/loaders/activity.py` e adiciona VIEW). Mas tem algumas mudancas em runtime state que merecem atencao:

| Category | Items Found | Action Required |
|----------|-------------|------------------|
| Stored data | (a) DB existente em `data/linkedin.sqlite3` se Phase 0 ja rodou `init_db.py`. (b) Coluna `engagement_rate` em `post_metrics` ja existe (`schema.sql:29`) e contera NULLs apos D-09. | (a) Adicionar VIEW idempotente via `CREATE VIEW IF NOT EXISTS` — re-run de `init_db.py` aplica. (b) Defer migration que dropa a coluna para phase de cleanup futura (ja deferido em CONTEXT.md). Coluna fica NULL legacy. |
| Live service config | Nenhum servico externo com config persistido fora de git. **Browser profile** em `.browser_profile/` e local-only, nao "servico". | Nenhuma — verificado por leitura de `.gitignore`. |
| OS-registered state | **Browser profile Chromium em `.browser_profile/`** contem cookies + localStorage do LinkedIn. Setup feito via `setup_session.py`. | Validar antes de rodar live test: `if not Path(".browser_profile").exists(): pytest.skip("run setup_session.py first")`. |
| Secrets/env vars | `ANTHROPIC_API_KEY` em `.env` — **NAO** usado em Phase 1 (so em P2b). `.env.example` existe. | Nenhuma — Phase 1 nao toca em LLM. |
| Build artifacts | (a) `.browser_profile/` e binarios do Chromium baixados via `playwright install`. (b) `__pycache__/` Python. | (a) Re-run `playwright install chromium` se nova maquina. Documentar em Wave 0. (b) Auto-gerenciado. |

**Verificado por busca em `.gitignore` (linhas 23-35, 46-64).**

## Common Pitfalls

### Pitfall 1: DOM drift do LinkedIn

**What goes wrong:** Selector que funcionava ha 2 meses para de retornar elementos; `_extract_posts` retorna lista vazia silenciosamente.

**Why it happens:** LinkedIn refatora classes CSS e estrutura DOM. Voyager API muda a cada 4-8 semanas [CITED: scrapfly.io/blog/posts/how-to-scrape-linkedin]; DOM classes mudam em cadencia similar.

**How to avoid:**
- D-01 produz `test_dom_selectors_live.py` que asserta `locator(sel).count() >= 1` para cada selector documentado.
- D-03 tier por criticidade: `urn/text/posted_at/url` raise em falta (run aborta — voce SABE que tem que voltar pro spike); metricas/comentarios warning + NULL (continue).
- Logar UA + LinkedIn build hash quando disponivel (header `x-li-page-instance` em network calls) para correlacionar drift.

**Warning signs:** `_extract_posts` retorna 0 posts apesar de scroll completo; warnings de "secundario X faltando" em **todos** os posts (provavel selector quebrou, nao campo faltou).

### Pitfall 2: OneDrive sync interferindo com `os.replace` atomico

**What goes wrong:** Workspace esta sob `C:\Users\zacch\OneDrive\Área de Trabalho\Profissional\agentelinkedin`. OneDrive monitora arquivos e tenta sincronizar. Durante save-as-you-go (D-05, atomic write per post), OneDrive pode (a) lockar `.tmp` antes do `os.replace`, (b) criar backup com sufixo quando ve o arquivo mudando rapidamente, ou (c) sync conflict file `activity-PCNAME.json`.

**Why it happens:** `os.replace` e atomico do ponto de vista do FS, mas OneDrive watcher e externo e nao respeita atomicidade. Conhecido pattern: "Bug: Conflict during atomic save creates superflous backup copies" [CITED: github.com/abraunegg/onedrive issue #3439]. Tambem o caminho contem `Área` com Unicode — usar `Path.resolve()` sempre.

**How to avoid:**

1. **Best option:** Escrever `runs/<date-slug>/activity.json` em path **fora de OneDrive**. Default poderia ser `~/.linkedin-content-agent/runs/` ou similar. Mas isso muda contratos.
2. **Pragmatic option:** Manter `runs/` na repo MAS adicionar `runs/` a **OneDrive Pause/Exclude list** (manual user action, documentar em README). `runs/` ja esta em `.gitignore` linha 38.
3. **Code option:** Antes do `os.replace`, `os.fsync(fd)` no .tmp para garantir flush antes do rename [CITED: zetcode.com/python/os-fsync]. Ja e best practice; adicionar.
4. **Detection option:** Verificar no fim do run se apareceu arquivo com sufixo `-PC*-NAME.json` no mesmo dir; logar warning.

**Warning signs:** Arquivos como `activity-DESKTOP-ABC.json` aparecendo em `runs/<date-slug>/`. JSON truncado em mid-write se OneDrive lockou .tmp.

**Recommended pattern:**

```python
import os
from pathlib import Path
from contextlib import contextmanager

def atomic_write_json(path: Path, payload: dict) -> None:
    """Atomic JSON write, fsync-safe. Survives mid-write crash."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    data = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
    try:
        os.write(fd, data)
        os.fsync(fd)        # CRITICAL: durability before replace
    finally:
        os.close(fd)
    os.replace(tmp, path)   # atomic
```

### Pitfall 3: Snapshot dedupe leitura-condicional sem transacao

**What goes wrong:** D-11 dedupe le ultimo snapshot, compara valores, decide INSERT vs SKIP. Em concorrencia (P2a lendo durante scrape), race entre READ e INSERT pode resultar em snapshot duplicado.

**Why it happens:** SQLite WAL permite reads concorrentes a writes [CITED: sqlite.org/wal.html], mas **dentro do mesmo loader** se nao envolver READ + WRITE numa transacao, outro processo pode escrever entre os dois.

**How to avoid:** Em P1, **nao ha concorrencia real** — loader e o unico writer; P2a so existira em P2a. Mas o codigo deveria estar correto desde ja:

```python
def append_or_skip_metric(conn, post_id, vals, window_hours):
    """Atomico via transacao implicita do sqlite3 module."""
    cur = conn.execute(
        "SELECT reactions, comments, shares, impressions, captured_at "
        "FROM post_metrics WHERE post_id=? "
        "ORDER BY captured_at DESC LIMIT 1",
        (post_id,),
    )
    row = cur.fetchone()
    if row and _within_window(row[4], window_hours) and tuple(row[:4]) == vals:
        return "skipped"
    conn.execute(
        "INSERT INTO post_metrics(post_id, captured_at, reactions, comments, shares, impressions) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (post_id, _now_iso(), *vals),
    )
    return "appended"
```

`sqlite3` (Python stdlib) abre transacao implicita no primeiro write. Commitar uma vez no fim do loader. Sem autocommit.

**Warning signs:** `metrics_appended` cresce mais rapido que esperado em re-runs back-to-back.

### Pitfall 4: Comentarios — challenge LinkedIn pos-expansao

**What goes wrong:** Apos clicar "ver mais comentarios" em varios posts seguidos, LinkedIn dispara challenge (captcha/verification). Run aborta sem ter gravado os comentarios ja extraidos.

**Why it happens:** Comportamento humano nao expande comentarios em N posts em sequencia. LinkedIn detecta padrao [CITED: vayne.io/en/blog/linkedin-scraping-guide-2026].

**How to avoid:**
- Save-as-you-go (D-05): comentarios extraidos antes do challenge ja estao no JSON.
- Jitter entre clicks (1.5-3.5s ja em uso para scroll — aplicar para clicks tambem).
- **D-06 enfatiza usar mesma `BrowserContext`** — reduz risk de novo fingerprint. Confirmado.
- Reusar `_check_circuit_breaker` **antes E depois** de expandir comentarios (mencionado em CONTEXT.md `<code_context>` linha 195).
- D-08: limit 50 comentarios — corta posts longos onde scroll de comentarios e suspeito.

**Warning signs:** Status code do `page.goto` indica redirect para `/checkpoint/challenge`; texto "verificacao de seguranca" em body.

### Pitfall 5: `_un_mojibake` pode ser unnecessary com Playwright `inner_text()`

**What goes wrong:** Funcao herdada do buscarv aplica fix UTF-8-via-Latin-1. Mas Playwright `inner_text()` retorna `str` ja decodificado corretamente. Aplicar `_un_mojibake` em texto correto pode introduzir corruption (raro mas possivel — se texto legitimo contem `Ã`).

**Why it happens:** Mojibake e sintoma de bytes decodificados duas vezes — comum quando se lia HTML attribute via `outerHTML` + decode manual. Playwright `inner_text()` ja faz o parsing certo internamente.

**How to avoid:**
- **No spike (D-02), testar:** comparar `inner_text()` raw vs `_un_mojibake(inner_text())` em posts com acentos. Se identicos sempre, **deletar `_un_mojibake`** de `scrape_my_activity.py` (linhas 69-83).
- A funcao tem early-return `if "Ã" not in s: return s` (linha 75), entao e quase no-op em texto correto. Risco real e baixo, mas codigo morto pollui.

**Warning signs:** Posts com caracteres `Ã` legitimos (ex: nome "Sebastião" tem byte sequence valida em UTF-8 que contem `Ã£`). Se aparece warning ou texto malformado em produccao, e candidato para deletar.

**Decision:** **Proposto deletar apos confirmacao no spike**. Mas decisao baixa-prioridade — manter em P1, marcar TODO para Phase de cleanup.

### Pitfall 6: Playwright + Python 3.14 compatibility

**What goes wrong:** Python 3.14.3 esta instalado no sistema. Playwright PyPI publica builds compatibility-tested para versoes Python. Pode haver incompatibility com 3.14 muito recente.

**Why it happens:** Cython extensions e binding code em playwright-python costumam ter wheels especificos por (Python ver, OS, arch).

**How to avoid:** Wave 0 cria venv. Verificar `pip install playwright>=1.46` funciona em 3.14 antes de assumir. Se nao, fallback para Python 3.13 (CLAUDE.md diz `3.13+`).

**Warning signs:** `pip install playwright` falha com `no matching wheel`.

**Quick check:** `pip install --dry-run playwright>=1.46` em venv 3.14.

### Pitfall 7: `urn:li:activity` vs `urn:li:ugcPost` vs `urn:li:share`

**What goes wrong:** LinkedIn tem **3 tipos de URN** para posts: `activity`, `ugcPost`, `share`. Posts feitos manualmente no UI exibem `urn:li:activity` no DOM, mas posts criados via Posts API podem expor `urn:li:ugcPost` em alguns lugares [CITED: learn.microsoft.com/en-us/linkedin/shared/references/v2/urn-namespace].

**Why it happens:** Historia da API LinkedIn — `share` foi legacy, `ugcPost` substituiu, `activity` e o wrapper visivel no feed.

**How to avoid:**
- `posts.post_id` deve ser **sempre `urn:li:activity:<id>`** (formato visivel no DOM `data-urn`).
- Se o DOM expoe `urn:li:ugcPost:<id>` ou `urn:li:share:<id>` em algum card (raro mas possivel), validar no spike e converter para `activity` se houver mapping no DOM.
- Selector defensivo: `div.feed-shared-update-v2[data-urn*='activity']` (filtro explicito por `activity`).
- D-03: se nao tem `urn:li:activity:` valido, **raise** (urn e identidade critica).

**Warning signs:** Erro `IntegrityError: NOT NULL constraint failed: posts.post_id` em loader; ou URN duplicada com prefixo diferente.

## Code Examples

### Example 1: `_extract_posts` skeleton com Locator API

```python
# Source: composicao de playwright.dev/python/docs/locators + D-01/D-02/D-03 + selectors em github.com/becek1 gists
# (estes selectors sao CANDIDATOS — spike valida)
from __future__ import annotations
import logging
from typing import TypedDict
log = logging.getLogger(__name__)

class PostRecord(TypedDict, total=False):
    post_id: str
    url: str
    posted_at: str
    text: str
    media_type: str
    reactions: int | None
    comments: int | None
    shares: int | None
    impressions: int | None
    comments_list: list[dict]   # top-level comments

def _extract_posts(page, *, comment_limit: int = 50,
                   on_post_extracted=None) -> list[PostRecord]:
    """Extract posts from /recent-activity/all/ page.

    D-03: criticos (urn, text, posted_at, url) raise; secundarios warn+null.
    D-05: chama on_post_extracted(post) apos cada post para save-as-you-go.
    """
    posts: list[PostRecord] = []
    cards = page.locator("div.feed-shared-update-v2[data-urn*='activity']")
    n = cards.count()
    log.info("Found %d post cards", n)
    for i in range(n):
        card = cards.nth(i)
        try:
            post = _parse_card(card, comment_limit=comment_limit)
        except _CriticalFieldMissing as exc:
            log.error("Critical field missing on card %d: %s", i, exc)
            raise
        posts.append(post)
        if on_post_extracted is not None:
            on_post_extracted(post)
    return posts

class _CriticalFieldMissing(RuntimeError):
    pass

def _parse_card(card, *, comment_limit: int) -> PostRecord:
    # Critico — D-03
    urn = card.get_attribute("data-urn")
    if not urn or not urn.startswith("urn:li:activity:"):
        raise _CriticalFieldMissing(f"data-urn invalida: {urn!r}")
    text_loc = card.locator("div.update-components-text")
    if text_loc.count() == 0:
        raise _CriticalFieldMissing(f"sem texto em {urn}")
    text = _un_mojibake(text_loc.inner_text(timeout=2000))
    time_loc = card.locator("time")
    posted_at = time_loc.first.get_attribute("datetime") if time_loc.count() else None
    if not posted_at:
        raise _CriticalFieldMissing(f"sem timestamp em {urn}")
    url = f"https://www.linkedin.com/feed/update/{urn}/"

    # Secundario — D-03 (null + warning)
    media_type = _detect_media_type(card)
    if media_type is None:
        log.warning("media_type indetectavel em %s; usando default 'text'", urn)
        media_type = "text"

    reactions = _safe_int(card, "span.social-details-social-counts__reactions-count")
    comments_count = _safe_int(card, "li.social-details-social-counts__comments button")
    shares = _safe_int(card, "li.social-details-social-counts__shares button")

    # Comentarios top-level — D-07, D-08
    comments_list = _extract_top_level_comments(card, limit=comment_limit)

    return PostRecord(
        post_id=urn, url=url, posted_at=posted_at, text=text,
        media_type=media_type, reactions=reactions,
        comments=comments_count, shares=shares, impressions=None,
        comments_list=comments_list,
    )
```

### Example 2: `LoadReport` + loader skeleton

```python
# Source: D-10 spec + dataclasses stdlib + repo.py existente
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import json
import logging
import sqlite3
from datetime import datetime, timedelta, timezone

from app import repo

log = logging.getLogger(__name__)
DEFAULT_DEDUPE_WINDOW_HOURS = 24

@dataclass(frozen=True)
class LoadReport:
    posts_upserted: int = 0
    metrics_appended: int = 0
    metrics_skipped_duplicate: int = 0
    comments_inserted: int = 0
    comments_skipped_duplicate: int = 0
    warnings: tuple[str, ...] = ()
    aborted_reason: str | None = None

def load_activity_json(
    json_path: Path,
    db_path: Path,
    *,
    dedupe_window_hours: int = DEFAULT_DEDUPE_WINDOW_HOURS,
) -> LoadReport:
    """Loader idempotente. D-04, D-10, D-11, D-12."""
    if not json_path.exists():
        return LoadReport(aborted_reason=f"json nao existe: {json_path}")
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    posts = payload.get("posts", [])
    if not posts:
        return LoadReport(aborted_reason="JSON vazio (count=0)")

    posts_n = metrics_n = metrics_skip = comments_n = comments_skip = 0
    warnings: list[str] = []

    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        for post in posts:
            # D-12 + repo.upsert_post
            repo.upsert_post(
                post["post_id"],
                url=post.get("url"),
                posted_at=post["posted_at"],
                text=post["text"],
                media_type=post.get("media_type", "text"),
                db_path=db_path,
            )
            posts_n += 1

            # D-11 — dedupe window
            metric_vals = (
                post.get("reactions") or 0,
                post.get("comments") or 0,
                post.get("shares") or 0,
                post.get("impressions"),  # None ok
            )
            result = _append_or_skip_metric(
                conn, post["post_id"], metric_vals, dedupe_window_hours
            )
            if result == "skipped":
                metrics_skip += 1
            else:
                metrics_n += 1

            # D-12 — comments
            for comment in post.get("comments_list", []):
                inserted = _insert_comment_if_new(conn, post["post_id"], comment)
                if inserted:
                    comments_n += 1
                else:
                    comments_skip += 1
        conn.commit()
    finally:
        conn.close()

    return LoadReport(
        posts_upserted=posts_n,
        metrics_appended=metrics_n,
        metrics_skipped_duplicate=metrics_skip,
        comments_inserted=comments_n,
        comments_skipped_duplicate=comments_skip,
        warnings=tuple(warnings),
        aborted_reason=None,
    )
```

### Example 3: `repo.insert_comment` (a criar — D-10 lista como dependencia)

```python
# Source: D-12 + repo.py pattern
def insert_comment(
    comment_id: str,
    *,
    post_id: str,
    author: str | None,
    text: str,
    posted_at: str | None,
    reactions: int = 0,
    is_reply: int = 0,
    db_path: Path = DEFAULT_DB_PATH,
) -> bool:
    """Returns True if inserted, False if skipped (already exists)."""
    conn = _connect(db_path)
    try:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO comments_received
            (comment_id, post_id, author, text, posted_at, reactions, is_reply)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (comment_id, post_id, author, text, posted_at, reactions, is_reply),
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `page.query_selector_all(sel)` | `page.locator(sel)` | Playwright 1.14+ (2021) [CITED: playwright.dev release notes] | Auto-waiting embutido; sem `wait_for_selector` manual. |
| LinkedIn Voyager API public reverse-engineered (li-scrapi, linkedin_api) | DOM scraping via Playwright autenticado | 2023-2024 (LinkedIn endurece API checks) [CITED: scrapfly.io] | DOM e menos performante mas menos fragil para single-user. Voyager nao oficial pode resultar em ban. |
| `os.rename` | `os.replace` (Python 3.3+) | 2012 (Python 3.3) [CITED: github.com/untitaker/python-atomicwrites issue #25] | `os.replace` funciona em Windows mesmo com destino existente; `os.rename` nao. |
| Headless Chrome com User-Agent spoof manual | Patchright drop-in (ou vanilla com session valida) | 2024-2025 [CITED: github.com/Kaliiiiiiiiii-Vinyzu/patchright] | Patchright remove flags vazadas; mas sessao logada e suficiente para single-user. |
| Generated columns (SQLite 3.31+) com STORED | VIEW para computacoes cross-table | 2020+ [CITED: sqlite.org/gencol.html] | Generated columns nao podem referenciar outras tabelas; VIEW pode. |
| Engagement rate como coluna ao escrever metricas | Engagement rate como VIEW (D-09) | Esta phase (P1) | Formula visivel/calibravel em SQL; P6 troca uma linha. |

**Deprecated/outdated:**
- **`page.waitForSelector`**: Playwright recomenda **Locator + auto-waiting** [CITED: medium.com/@rondisrihari6300]. Codigo atual nao usa, ok.
- **Cookies dump/import manual:** `launch_persistent_context` automatiza tudo. `setup_session.py` ja segue.
- **`INSERT OR REPLACE` em `post_metrics`** (atual `repo.py:155`): substituir por `INSERT` puro + dedupe no loader (D-11).

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Selectors `div.feed-shared-update-v2`, `[data-urn*='activity']`, `div.update-components-text`, `span.social-details-social-counts__*` ainda funcionam em 2026-05 | Pattern 1, Example 1 | Baixo — spike (D-01) valida antes de codar. Listados como CANDIDATOS. |
| A2 | Playwright 1.59.0 e compativel com Python 3.14.3 | Standard Stack > Core | Medio — sistema esta em 3.14 e nao temos venv. Wave 0 inclui `pip install --dry-run` check. Fallback: 3.13. |
| A3 | OneDrive efetivamente cria sync conflicts com `os.replace` no Windows quando workspace esta sob `OneDrive/` | Pitfall 2 | Medio — issue confirmada para OneDrive Linux client (abraunegg/onedrive#3439). Windows OneDrive client tem comportamento similar mas menos documentado. Mitigacao via fsync + recomendar exclude folder. Worst case: arquivos `*-PC-NAME.json` extras (no data loss, so noise). |
| A4 | `inner_text()` do Playwright retorna texto ja decodificado, tornando `_un_mojibake` desnecessario | Pitfall 5 | Baixo — funcao tem early-return; defer decisao para spike. |
| A5 | LinkedIn nao exige expansao multi-page de comentarios para perfil <=5k seguidores (default 50 cabe inline) | D-08 ja decidido | Baixo — override via `--comment-limit` cobre edge case. |
| A6 | `data-urn` attribute esta sempre presente em post card; quando ausente == card nao e post (ex: empty state) | Pattern 1, D-03 | Baixo — selector `[data-urn*='activity']` ja filtra. |
| A7 | `time` element com attribute `datetime` em ISO8601 esta sempre presente em post card | Example 1 | Medio — alguns posts antigos podem mostrar "1y" sem `datetime` resolvivel. Critico per D-03 — se ausente, raise (sinaliza drift). |
| A8 | Sistema Python 3.14.3 e Windows 11 — pip install de playwright funciona | Standard Stack | Medio — Python 3.14 e novo (out/2024). Verificar wheels disponiveis no Wave 0. |

**Como o planner deve usar isto:** assumptions com risco "Medio" sao candidatas para perguntar/validar antes de plans grandes. A1/A2/A8 sao resolvidas pelo proprio Wave 0 + spike (D-01). A3/A7 sao pontos de incerteza que merecem destaque no plano (testes ou logs defensivos).

## Open Questions

1. **`runs/<date-slug>/` fora ou dentro de OneDrive?**
   - O que sabemos: workspace inteiro esta em OneDrive (`C:\Users\zacch\OneDrive\...`); `runs/` ja gitignored.
   - O que e incerto: usuario quer auditar JSON de runs (sim, D-04 explicito) — entao gostaria de ter no workspace. Mas isso expoe ao OneDrive watcher.
   - Recomendacao: Manter `runs/` no workspace (default) e documentar no README + Wave 0 que se OneDrive criar conflicts, usuario adiciona `runs/` ao OneDrive exclude. Codigo usa `os.fsync` + `os.replace`. Se aparecer dor real, mover para `%LOCALAPPDATA%/linkedin-content-agent/runs/`.

2. **Comentarios — endpoint dedicado vs expansao inline?**
   - O que sabemos: ambas funcionam. Expansao inline = clicar "Ver mais comentarios" no card. Endpoint dedicado = `https://www.linkedin.com/feed/update/<urn>/?commentsAnchor=...`.
   - O que e incerto: qual e mais estavel. Voyager endpoint pode ser bloqueado por antifraud; expansao inline reusa BrowserContext (D-06 alinha com isto).
   - Recomendacao: spike (D-02 item 3) decide. **Default preferido: expansao inline** porque (a) mantem mesma BrowserContext (D-06), (b) reduz HTTP calls suspeitas, (c) e o que um humano faz.

3. **Para o spike (D-01), qual perfil-alvo?**
   - O que sabemos: CLAUDE.md menciona `matheuszacche` como exemplo de profile-slug.
   - O que e incerto: o spike DOM precisa do perfil real do usuario logado (acessar `/recent-activity/all/`).
   - Recomendacao: Usar `setup_session.py` para garantir login, depois pedir ao usuario para confirmar o `--profile-slug` correto antes do live test. Documentar no `references/dom-selectors.md` o slug usado para o spike.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python | All | ✓ | 3.14.3 [VERIFIED] | Use 3.13 if 3.14 incompat with playwright wheels |
| pip | Wave 0 install | ✓ | 25.3 [VERIFIED] | — |
| `playwright` package | scraper + live tests | **✗** | not installed [VERIFIED `pip list`] | Wave 0 instala via `pip install -r requirements.txt` |
| Chromium browser binary | scraper | unknown | — | `playwright install chromium` apos pip install |
| `pytest` package | tests | **✗** | not installed [VERIFIED] | Wave 0 instala |
| `sqlite3` (stdlib) | repo + loader | ✓ | bundled 3.50.4 [VERIFIED] | — |
| `.browser_profile/` (logged Chromium session) | live extraction + live tests | unknown | — | Run `setup_session.py` manually before live tests. Doc in Wave 0. |
| `data/linkedin.sqlite3` | loader tests | unknown | — | `tests/conftest.py` cria DB fresh from `schema.sql` per test (D-11 already aligns). |
| Node.js / npm | OpenSquad (P5) | — | n/a P1 | — |
| `git` | versionamento docs | ✓ | (git log funciona) | — |

**Missing dependencies with no fallback:** Nenhum bloqueante. Tudo resolvivel via `pip install`.

**Missing dependencies with fallback:**
- `playwright`, `pytest`: installable via Wave 0.
- Browser profile: usuario roda `setup_session.py` interativamente (D-01 spike forca isto antes do live test).

## Validation Architecture

> `.planning/config.json` nao existe; tratar `nyquist_validation` como enabled (default).

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest 9.0.3 (PyPI current) [VERIFIED]; `requirements.txt` fixa `>=8.0` |
| Config file | `pyproject.toml` (a criar — Wave 0) |
| Quick run command | `pytest -m "not live" -q` |
| Full suite command | `pytest -m "not live"` (live tests rodam separadamente sob demanda: `pytest -m live`) |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|--------------|
| SCRAPE-01 | Scraper abre `/recent-activity/all/` autenticado e faz N scrolls | live (manual) | `pytest tests/test_dom_selectors_live.py -m live` | ❌ Wave 0 |
| SCRAPE-02 | `_extract_posts` parseia campos criticos + secundarios | unit (DOM mock) + live | `pytest tests/test_extract_posts.py -x` + live counterpart | ❌ Wave 0 |
| SCRAPE-03 | Captura comentarios top-level por post | live + smoke loader | `pytest tests/test_dom_selectors_live.py::test_comments_expander -m live` | ❌ Wave 0 |
| SCRAPE-04 | Save-as-you-go atomico (crash mid-run preserva posts ja extraidos) | unit (simula crash) | `pytest tests/test_atomic_write.py -x` | ❌ Wave 0 |
| SCRAPE-05 | Spike gera `references/dom-selectors.md` | manual + live test | `pytest -m live` + `ls references/dom-selectors.md` | ❌ Wave 0 |
| METRICS-01 | Snapshot gravado em `post_metrics` | unit (loader) | `pytest tests/test_loader_activity.py::test_metric_appended -x` | ❌ Wave 0 |
| METRICS-02 | Loader idempotente (upsert posts, dedupe metrics, ignore comments) | unit (loader) | `pytest tests/test_loader_activity.py -x` | ❌ Wave 0 |
| METRICS-03 | VIEW `post_engagement` computa formula correta | unit (SQL) | `pytest tests/test_view_post_engagement.py -x` | ❌ Wave 0 |

### Sampling Rate

- **Per task commit:** `pytest -m "not live" -q` — deve rodar < 5s em P1 (so unit/smoke; sem browser).
- **Per wave merge:** `pytest -m "not live"` — mesmo suite mas verbose.
- **Phase gate:** `pytest -m "not live"` green + manual `pytest -m live` green com browser autenticado.

### Wave 0 Gaps

- [ ] `pyproject.toml` com `[tool.pytest.ini_options]` + markers + `addopts = -m "not live"`
- [ ] `tests/conftest.py` com `fresh_db` fixture (consolidar a que ja existe inline em `test_repo_smoke.py:13-20`)
- [ ] `tests/test_loader_activity.py` — covers METRICS-01..03
- [ ] `tests/test_dom_selectors_live.py` — covers SCRAPE-01, SCRAPE-02 critical paths, SCRAPE-03 trigger (gated `live`)
- [ ] `tests/test_atomic_write.py` — covers SCRAPE-04 (simula `os.kill` apos `.tmp` write antes do `replace`)
- [ ] `tests/test_view_post_engagement.py` — covers METRICS-03 (insere fixtures + assert valores da VIEW)
- [ ] `tests/fixtures/activity_sample.json` — fixture canonica com 3 posts (texto, image, video) + comentarios variados
- [ ] Framework install: `pip install -r requirements.txt && playwright install chromium`

## Security Domain

`security_enforcement` ausente em config — tratar como enabled.

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | yes | Sessao LinkedIn via cookies em `.browser_profile/` (gitignored). Sem credenciais em codigo. |
| V3 Session Management | yes | Persistent context isola sessao por user_data_dir. Documentar: nunca commitar `.browser_profile/`. |
| V4 Access Control | no | Phase 1 e single-user local. Sem multi-tenancy. |
| V5 Input Validation | yes | `media_type` validado contra `VALID_MEDIA_TYPES` frozenset. `urn` validado por prefix `urn:li:activity:`. JSON do scraper validado em parsing pelo loader. |
| V6 Cryptography | no | Nenhum crypto em P1. Cookies sao opacos para nos. |
| V7 Error Handling & Logging | yes | `logging` em vez de `print` (CLAUDE.md). Nao logar conteudo de cookies. Nao logar texto integral de DM/private content (so post publico). |
| V8 Data Protection | yes | DB local + browser profile gitignored. `data/` em `.gitignore`. PII de comentadores (autor, texto) gravado no DB local apenas. |
| V12 File and Resources | yes | Atomic write via `os.replace` (sem race). `Path.resolve()` antes de operar para nao confundir paths simbolicos. |

### Known Threat Patterns for {Python + Playwright + SQLite}

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| SQL injection no loader | Tampering | Parametrized queries em todo `repo.py` (`?` placeholder) — ja em uso. **Verificar** que loader nao constroi SQL com f-string. |
| Cookies vazados em log | Information disclosure | `logging` config NAO logar cookies/headers de Playwright. `_un_mojibake` aplicado em texto apenas. |
| Hardcoded credentials | Information disclosure | `.env` gitignored. `ANTHROPIC_API_KEY` nao usado em P1. `.browser_profile/` gitignored. |
| Path traversal em `--output` | Tampering | Validar `args.output` esta dentro de `Path.cwd()` ou subdir conhecido. Em P1 isto e medium — usuario controla CLI, mas defensive coding ajuda. |
| Browser sandbox escape via Playwright | Elevation | Playwright roda Chromium com sandbox por default. Nao usar `--no-sandbox` flag. |
| Stored XSS no DB (post text contem `<script>`) | Tampering | DB armazena texto raw — sem render. P2b (gerador) precisaria preocupar; P1 nao. **Mas** validar text length < limite razoavel (LinkedIn post max ~3000 chars). |
| Antifraud trip / account ban | Repudiation | Rate limit auto-imposto <=2 runs/semana (PROJECT.md). Persistent context (sessao real). Jitter random. Circuit breaker antes E depois de comments. |

## Sources

### Primary (HIGH confidence)
- [Playwright Python release notes](https://playwright.dev/python/docs/release-notes) — current version, API stability
- [Playwright Locators docs](https://playwright.dev/python/docs/locators) — auto-waiting + canonical API
- [Playwright auto-waiting actionability](https://playwright.dev/python/docs/actionability) — Locator vs query_selector
- [SQLite Window Functions](https://sqlite.org/windowfunctions.html) — ROW_NUMBER for "latest snapshot"
- [SQLite CREATE VIEW](https://www.sqlite.org/lang_createview.html) — VIEW idempotence
- [SQLite Generated Columns](https://sqlite.org/gencol.html) — why VIEW, not generated col
- [SQLite WAL](https://sqlite.org/wal.html) — concurrent read/write semantics
- [Python dataclasses](https://docs.python.org/3/library/dataclasses.html) — `frozen=True`
- [Python os.replace docs (zetcode)](https://zetcode.com/python/os-replace/) — atomic file write
- [pytest custom markers](https://docs.pytest.org/en/stable/example/markers.html) — `@pytest.mark.live`
- [pytest configuration](https://docs.pytest.org/en/stable/reference/customize.html) — `addopts`, `markers`
- [PyPI `playwright`](https://pypi.org/project/playwright/) — current version verified 2026-05-14 (1.59.0)
- [PyPI `pytest`](https://pypi.org/project/pytest/) — current version verified 2026-05-14 (9.0.3)
- [PyPI `patchright`](https://pypi.org/project/patchright/) — fork version verified 2026-05-14 (1.59.1)

### Secondary (MEDIUM confidence)
- [Scrapfly: How to Scrape LinkedIn in 2026](https://scrapfly.io/blog/posts/how-to-scrape-linkedin) — Voyager endpoint cadence (4-8 weeks)
- [Vayne: LinkedIn Scraping in 2026](https://www.vayne.io/en/blog/linkedin-scraping-guide-2026) — detection signals (rate, behavioral, fingerprint)
- [Patchright GitHub](https://github.com/Kaliiiiiiiiii-Vinyzu/patchright) — stealth fork, flags removed
- [Patchright Python](https://github.com/Kaliiiiiiiiii-Vinyzu/patchright-python) — Python binding
- [Microsoft LinkedIn URN namespace docs](https://learn.microsoft.com/en-us/linkedin/shared/references/v2/urn-namespace) — URN type differences
- [github gist becek1 LinkedIn DOM samples](https://gist.github.com/becek1/09c641dd485f26c125268f5fdda0cac4) — selector evidence
- [python-atomicwrites issue #25](https://github.com/untitaker/python-atomicwrites/issues/25) — `os.replace` Windows semantics
- [zetcode os.fsync](https://zetcode.com/python/os-fsync/) — durability before atomic replace

### Tertiary (LOW confidence)
- [OneDrive Linux conflict on atomic save (abraunegg #3439)](https://github.com/abraunegg/onedrive/issues/3439) — Linux client; extrapolacao para Windows client
- [Medium: Mastering Persistent Sessions in Playwright (Gdatawell)](https://medium.com/@Gayathri_krish/mastering-persistent-sessions-in-playwright-keep-your-logins-alive-8e4e0fd52751) — pattern confirmation

## Metadata

**Confidence breakdown:**

- **Standard stack:** HIGH — versoes verificadas via PyPI JSON API em 2026-05-14; libraries em uso no projeto sao stdlib + estaveis. Playwright/Python 3.14 compat tem incerteza pequena (Pitfall 6).
- **Architecture:** HIGH — patterns sao stdlib idiomaticas + decisoes ja travadas pelo usuario (D-01..D-12). Pouco para descobrir.
- **DOM selectors:** MEDIUM — listados como CANDIDATOS; spike (D-01) e o passo de validacao. Por design, selectors nao podem ser "HIGH confidence" sem live test.
- **Pitfalls:** HIGH — Pitfalls 1-7 sao todos baseados em fontes verificadas; OneDrive (Pitfall 2) tem extrapolacao Linux→Windows com confidence MEDIUM.
- **Security:** HIGH — superficies P1 sao simples (local-only, sem auth de usuario alem da sessao Playwright).
- **Test architecture:** HIGH — `@pytest.mark.live` e padrao canonical com fontes oficiais pytest.

**Research date:** 2026-05-14
**Valid until:** 2026-06-13 (30 dias para stack/patterns; **7 dias para selectors candidatos** — o spike e o caminho de revalidacao continua).
