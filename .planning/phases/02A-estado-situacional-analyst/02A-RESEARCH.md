# Phase 2a: Estado situacional (analyst) - Research

**Researched:** 2026-05-15
**Domain:** ETL puro de SQLite -> JSON (analyst defensavel, sem LLM)
**Confidence:** HIGH

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Area 1 — Classificacao de pilares**
- **D-2a-01:** Regex em keywords por pilar (sem LLM). 4 pilares (Automacao 40%, BI/Dados 30%, Carreira 20%, Tendencias 10%). Posts ambiguos (0 matches ou >=2 com mesmo score) -> `unknown`.
- **D-2a-02:** Persistir em `posts.theme` (coluna existe). Backfill APENAS onde NULL. Sem migration.
- **D-2a-03:** Keywords em `references/pilares.yaml` (novo arquivo). Shape:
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
  Carregar via `yaml.safe_load`. Match insensitive a case + acentos (`unidecode`).

**Area 2 — DB stale detection (RZON-04)**
- **D-2a-04:** `MAX(posts.scraped_at) > 7d` dispara stale. DB vazio (count(posts)==0) dispara mas como `reason='db_empty'` separado.
- **D-2a-05:** Refusal e JSON em stdout + exit code 5. Schema:
  ```json
  {"status": "refused", "reason": "db_stale"|"db_empty", "days_since_last_scrape": 12, "suggestion": "Rode `python scripts/scrape_my_activity.py --profile-slug <slug>` antes."}
  ```
  Exit codes: 0=sucesso, 2=arg invalido (argparse), 5=refused.

**Area 3 — audience_themes**
- **D-2a-06:** Top 10 keywords por contagem dos ultimos 30d sobre `comments_received.text`. Pipeline: SELECT 30d -> lowercase+unidecode -> tokenize (whitespace+pontuacao) -> filtra stopwords pt-BR (~150 palavras hardcoded em `app/analyst/stopwords_pt.py`) -> Counter.most_common(10) -> `[{"word": ..., "count": ...}]`.

**Area 4 — Schema do situacao.json**
- **D-2a-07:** `pillar_distribution_30d` como tabela completa `{pilar: {count, percent, ideal_percent, gap_percent}}`. `gaps` deriva: pilares com `gap_percent < -5`, ordenados por `|gap_percent|` desc.
- **D-2a-08:** `top_k_posts` embutido em `situacao.json` (1 arquivo). Default K=5. Ordenado por `engagement_rate` DESC. Filtra `pilar != 'unknown'`.
- **D-2a-09:** Output em `data/runs/<YYYY-MM-DD-HHMM>/situacao.json` + copia `data/situacao-latest.json` (cp, nao symlink — Windows compat).

### Claude's Discretion

- Top-K default K=5 (consistente com RZON-05)
- audience_themes stopwords: lista pt-BR hardcoded ~150 palavras
- Timezone: America/Sao_Paulo (perfil e BR)
- hook_pattern extraction: usar primeiras 2 linhas do `text` apos split em `\n` (sem regex sofisticado em v1; P3 calibra)
- Gap severity threshold: `-5 a -10`=medium, `<-10`=high, `>=-5`=none

### Deferred Ideas (OUT OF SCOPE)

- **LLM-based theme extraction** — defer pra P6
- **Hook pattern regex sofisticado** — v1 usa "primeira linha como string"; P3 calibra
- **Bench contra outros perfis** — fora de escopo (P3 opcional)
- **OpenSquad integration** — P5
- **Window table como YAML configuravel** — defer
- **Pillar matching com embeddings** — defer pra P6 se regex se mostrar fraco
- **`templates/anti_patterns.md` integration** — P2b consume

</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| RZON-01 | `app/analyst.py` lê posts + post_metrics + comments_received dos ultimos 30d e emite `situacao.json` | SQL pattern em "Code Examples > Query 1" usa `julianday('now') - julianday(posted_at) <= 30`. Stdlib sqlite3 ja conectado via `app.repo._connect` |
| RZON-02 | `situacao.json` inclui: now, weekday, window_status, last_post, days_since_last, pillar_distribution_30d vs ideal, gaps, top_hooks_30d, audience_themes | Schema completo em "Code Examples > situacao.json shape". Decomposicao em frozen dataclass `SituacaoReport` recomendada |
| RZON-03 | `window_status` da tabela horaria do agente v0 | Portar tabela como constante Python em `app/analyst/window.py`. Cross-midnight (23h-06h) tratado com OR logic — ver "Code Examples > Window status" |
| RZON-04 | DB vazio/desatualizado (>7d) -> RECUSA com erro estruturado | Two-tier check: `count(posts)==0` -> `reason='db_empty'`; `julianday('now') - julianday(MAX(scraped_at)) > 7` -> `reason='db_stale'`. Exit code 5 ja decidido (D-2a-05) |
| RZON-05 | Top-K (K=5) posts por engagement_rate exportados para few-shot | SELECT direto da VIEW `post_engagement` (criada em P1, D-09) com filtro `theme != 'unknown' AND theme IS NOT NULL`. Ordenar `engagement_rate DESC`, LIMIT K |

</phase_requirements>

## Summary

Phase 2a e **pure ETL determinístico**: le SQLite (Phase 1 deliverable), aplica regras de classificacao (regex em keywords), agrega via SQL/Counter, e serializa para JSON. Sem LLM em v1, sem dependencias novas (pyyaml + unidecode ja em `requirements.txt`).

Stack confirmado: **Python 3.13+ (3.14.3 rodando), sqlite3 stdlib (SQLite 3.50.4), pyyaml 6.0.3, unidecode 1.4.0, zoneinfo stdlib**. Toda a logica e portavel Windows/Unix. O analyst NAO importa Playwright (D-04 boundary herdada da P1).

O risco principal nao e de stack — e de **edge cases**: divisao por zero no pillar_distribution quando 30d esta vazio, timezone-naive vs aware ao comparar `scraped_at` (UTC) com `now()`, e a janela cross-midnight 23h-06h que precisa de OR logic (nao AND). Stopwords pt-BR: lista hardcoded (sem dep de `nltk`) e o caminho ortodoxo aqui — NLTK adiciona dep pesada (~25MB de corpus) para uma lista que cabe em 1 arquivo Python.

**Primary recommendation:** Estruturar como **`app/analyst/` package** (nao single file): `window.py` (constante WINDOW_TABLE + status detection), `pillars.py` (yaml load + classify + persist), `themes.py` (tokenize + Counter), `stopwords_pt.py` (lista), `report.py` (frozen dataclass + serialize), `__main__.py` (CLI thin wrapper sobre tudo). Cada modulo isoladamente testavel com `fresh_db`. Mantem coesao, evita arquivo de 500+ linhas, e permite iterar `pillars.py` sem mexer em `window.py`.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Ler posts/metrics/comments | Database (SQLite via app.repo) | — | VIEW `post_engagement` ja existe (D-09). Single source of truth |
| Classificar pilar via regex | Application logic (`app/analyst/pillars.py`) | Database (UPDATE `posts.theme`) | Logica determinística em Python; persistencia delegada a SQL parametrizado |
| Detectar janela de postagem | Application logic (`app/analyst/window.py`) | — | Constante portada do agente v0; pure function de `datetime` -> status |
| Extrair audience_themes | Application logic (`app/analyst/themes.py`) | Database (SELECT comments 30d) | Tokenize + Counter em Python; stopwords filtering local |
| Refusal handling (DB stale/empty) | CLI entrypoint (`app/analyst/__main__.py`) | Database (count + MAX query) | argparse exit codes + JSON-to-stdout; stays close to CLI boundary |
| Output JSON + copy latest | Application logic (`app/analyst/report.py`) | Filesystem (`data/runs/<ts>/`) | Atomic write reusando `app/scrapers/atomic.py` (precedente P1) |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python stdlib `sqlite3` | 3.50.4 (SQLite engine) | DB I/O | Ja usado via `app/repo.py`. `julianday()` resolve date-diff sem Python datetime parse [VERIFIED: `python -c "import sqlite3; print(sqlite3.sqlite_version)"` em 2026-05-15] |
| Python stdlib `zoneinfo` | 3.13 stdlib | TZ-aware datetimes (America/Sao_Paulo) | PEP 615; substitui `pytz`. ja testado: `ZoneInfo('America/Sao_Paulo')` retorna offset correto [VERIFIED: live test] |
| Python stdlib `collections.Counter` | 3.13 stdlib | Top-K keyword counting | `Counter(words).most_common(10)` e o pattern canonico [VERIFIED: live test] |
| Python stdlib `json` | 3.13 stdlib | Serializacao | `ensure_ascii=False` pra preservar acentos. `indent=2` pra legibilidade |
| Python stdlib `argparse` | 3.13 stdlib | CLI | Exit code 2 default em arg invalido casa com D-2a-05 |
| Python stdlib `dataclasses` | 3.13 stdlib | DTOs (SituacaoReport) | `@dataclass(frozen=True)` ja padrao do projeto (precedente: `LoadReport`) |
| `pyyaml` | 6.0.3 | Carregar `references/pilares.yaml` | Ja em requirements.txt [VERIFIED: pip list 2026-05-15]. Sempre `yaml.safe_load` (nunca `yaml.load`) |
| `unidecode` | 1.4.0 | Normalizar acentos pre-match | Ja em requirements.txt [VERIFIED: pip list]. `unidecode('automação') == 'automacao'` [VERIFIED: live test] |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| Python stdlib `re` | 3.13 stdlib | Word boundary matching em pillar keywords | Para keywords multi-word ("power bi", "inteligencia artificial"); usar `re.search(r'\bpower bi\b', text_normalized)` |
| Python stdlib `shutil` | 3.13 stdlib | Copy `situacao.json` -> `situacao-latest.json` | `shutil.copyfile()` em vez de symlink (D-2a-09 Windows compat) |
| Python stdlib `string` | 3.13 stdlib | Punctuation filtering em tokenize | `string.punctuation` + custom set pra pt-BR (`¡¿“”`) |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Lista hardcoded de stopwords | `nltk.corpus.stopwords.words('portuguese')` | NLTK = ~25MB corpus + nltk dep + `nltk.download('stopwords')` first-run pain. Lista hardcoded ~150 palavras cabe em 50 linhas, sem dep — vencedor claro para projeto single-user [CITED: https://gist.github.com/alopes/5358189 — lista pt-BR community-vetted como base] |
| `app/analyst.py` single file | `app/analyst/` package | Single file simples no inicio mas 5 responsabilidades distintas (window/pillars/themes/report/CLI) crescerao. Package permite test isolation; precedente: `app/loaders/` (P1) ja seguiu este padrao |
| Symlink `situacao-latest.json` | `shutil.copyfile` | Symlink no Windows requer admin OU developer mode habilitado. Copy e portable. D-2a-09 ja decidiu copy |
| `pytz` para timezone | `zoneinfo` stdlib | `zoneinfo` e a recomendacao oficial desde Python 3.9 (PEP 615) [CITED: https://docs.python.org/3/library/zoneinfo.html]. `pytz` tem quirks documentadas (e.g., `localize()` necessario) |
| Window table em YAML | Constante Python tuples | YAML adiciona parse overhead + chance de erro. Tabela e estavel; literal Python e suficiente. D-2a especifics ja consolidaram |
| `datetime.strptime` no Python | `julianday()` no SQL | SQLite `julianday` resolve days-diff em uma expressao SQL; evita roundtrip de N rows para Python. Para `days_since_last_post` e `days_since_last_scrape`, SQL e mais limpo |

**Installation (nada novo a instalar):**
```bash
# Tudo ja esta em requirements.txt da P0. Verificar:
python -c "import yaml, unidecode, sqlite3, zoneinfo; print('OK')"
```

**Version verification (executada 2026-05-15):**
- pyyaml: 6.0.3 (PyPI latest 6.0.3 — published 2025) [VERIFIED via `importlib.metadata.version`]
- unidecode: 1.4.0 (PyPI latest 1.4.0) [VERIFIED via `importlib.metadata.version`]
- sqlite3 engine: 3.50.4 [VERIFIED via `sqlite3.sqlite_version`]
- Python: 3.14.3 (project target 3.13+) [VERIFIED via `python --version`]

## Architecture Patterns

### System Architecture Diagram

```
                                  ┌─────────────────────────┐
   CLI: python -m app.analyst ──> │  __main__.py (CLI)      │
                                  │  - argparse             │
                                  │  - exit codes (0/2/5)   │
                                  │  - emit JSON to stdout  │
                                  └────────────┬────────────┘
                                               │
                                               ▼
                                  ┌─────────────────────────┐
                                  │  refusal.py             │
                                  │  - check db_exists      │ ──> RECUSA (exit 5)
                                  │  - check count(posts)==0│     se db_empty
                                  │  - check MAX(scraped)>7d│     ou db_stale
                                  └────────────┬────────────┘
                                               │ (ok)
                                               ▼
                       ┌───────────────────────┴───────────────────────┐
                       │                                                │
                       ▼                                                ▼
            ┌──────────────────┐                            ┌──────────────────┐
            │ pillars.py       │                            │ window.py        │
            │ - load yaml      │  ────UPDATE posts.theme────▶ - WINDOW_TABLE  │
            │ - normalize text │  (only where NULL)         │ - status_for_now│
            │ - classify regex │                            │ - cross-midnight│
            │ - persist        │                            └──────────────────┘
            └────────┬─────────┘
                     │                ┌──────────────────┐
                     ▼                │ themes.py        │
            ┌──────────────────┐      │ - SELECT 30d     │
            │ aggregations     │ ◄────│   comments       │
            │ (in __main__)    │      │ - tokenize       │
            │ - SQL queries    │      │ - filter stop    │
            │   * last_post    │      │ - Counter top10  │
            │   * 30d distrib  │      └──────────────────┘
            │   * top-K posts  │
            │   * 30d comments │
            └────────┬─────────┘
                     │
                     ▼
            ┌──────────────────┐
            │ report.py        │
            │ - SituacaoReport │      ┌──────────────────────────────────────┐
            │   (frozen dc)    │ ───▶ │ data/runs/<YYYY-MM-DD-HHMM>/         │
            │ - to_json()      │      │   situacao.json                      │
            │ - atomic write   │      │ data/situacao-latest.json (copy)     │
            └──────────────────┘      └──────────────────────────────────────┘
```

### Recommended Project Structure

```
app/
├── analyst/                  # NEW package (this phase)
│   ├── __init__.py
│   ├── __main__.py           # CLI: argparse + orchestrate + exit codes
│   ├── window.py             # WINDOW_TABLE constant + status_for_now()
│   ├── pillars.py            # load_pilares_yaml + classify_post + persist_themes
│   ├── themes.py             # tokenize + count_audience_themes
│   ├── stopwords_pt.py       # PT_BR_STOPWORDS = frozenset(...)  ~150 words
│   ├── refusal.py            # check_db_state -> ok|db_empty|db_stale
│   └── report.py             # SituacaoReport dataclass + serialize
├── repo.py                   # EXISTS — reuse _connect; ADD: get_recent_comments, get_latest_scraped_at
├── scrapers/
│   └── atomic.py             # EXISTS — reuse write_json_atomic
└── ...

references/
└── pilares.yaml              # NEW (D-2a-03) — keywords per pilar + ideal_percent

data/
├── linkedin.sqlite3          # EXISTS (P1)
├── runs/
│   └── 2026-05-15-1430/      # NEW per-run timestamped dir
│       └── situacao.json
└── situacao-latest.json      # NEW (copy of latest run)

tests/
├── conftest.py               # EXISTS — fresh_db fixture reusable
├── fixtures/
│   ├── activity_sample.json  # EXISTS
│   └── pilares_sample.yaml   # NEW
└── analyst/                  # NEW
    ├── test_window.py
    ├── test_pillars.py
    ├── test_themes.py
    ├── test_refusal.py
    └── test_analyst_e2e.py
```

### Pattern 1: Frozen Dataclass + Manual `to_dict()`

**What:** Use `@dataclass(frozen=True)` for `SituacaoReport`. Hand-write `to_dict()` (or use `dataclasses.asdict`) for JSON serialization. Nested fields use nested frozen dataclasses or plain dicts.

**When to use:** Whenever the analyst produces a multi-field report. Already the project pattern (`LoadReport` in `app/loaders/activity.py:24`).

**Example:**
```python
# Source: app/loaders/activity.py:24 (project precedent)
from dataclasses import dataclass, asdict

@dataclass(frozen=True)
class PillarStats:
    count: int
    percent: float
    ideal_percent: float
    gap_percent: float

@dataclass(frozen=True)
class SituacaoReport:
    status: str  # "ok" | "refused"
    now: str  # ISO
    weekday: str
    window_status: str
    # ... etc
    pillar_distribution_30d: dict[str, PillarStats]

    def to_json(self) -> str:
        import json
        return json.dumps(asdict(self), ensure_ascii=False, indent=2)
```

### Pattern 2: SQL-First Aggregations

**What:** Push aggregations (counts, group by, latest snapshot) into SQL. Python only for things SQL can't do well (regex matching, complex tokenization).

**When to use:** Any time you'd write `SELECT * ... ; for row in rows: count[row.x] += 1`. The DB does this faster and with less Python code.

**Example:**
```sql
-- pillar_distribution_30d aggregation (single query)
SELECT
    COALESCE(theme, 'unknown') AS pilar,
    COUNT(*) AS count
FROM posts
WHERE julianday('now') - julianday(posted_at) <= 30
GROUP BY COALESCE(theme, 'unknown');
```

Python wraps this in 5 lines: query -> build dict with `count + percent + ideal + gap` per pilar.

### Pattern 3: Two-Tier Refusal Check

**What:** Check db_empty BEFORE db_stale. Order matters: `db_empty` implies `MAX(scraped_at)` is `NULL` which would crash a stale check.

**When to use:** Any "is this data fresh" check that needs a "fail loud, fail early" boundary.

**Example:**
```python
def check_db_state(db_path: Path) -> tuple[str, dict[str, Any]]:
    """Returns ('ok', {}) | ('db_empty', {...}) | ('db_stale', {...})"""
    conn = _connect(db_path)
    try:
        n = conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
        if n == 0:
            return ("db_empty", {"days_since_last_scrape": None})
        # only safe to ask for MAX after confirming non-empty
        days = conn.execute(
            "SELECT CAST(julianday('now') - julianday(MAX(scraped_at)) AS INTEGER) "
            "FROM posts"
        ).fetchone()[0]
        if days > 7:
            return ("db_stale", {"days_since_last_scrape": days})
        return ("ok", {"days_since_last_scrape": days})
    finally:
        conn.close()
```

### Pattern 4: CLI-as-thin-wrapper

**What:** `__main__.py` does argparse + orchestration + exit codes. All logic lives in submodules. CLI is testable too but is dominantly a glue layer.

**When to use:** Project precedent (`scripts/load_run.py` for P1 loader). Maintains separation between domain logic and I/O.

### Anti-Patterns to Avoid

- **Single-file `analyst.py` with 6 responsibilities:** Will hit 500+ lines. Project file-size rule is <800 lines but cohesion suffers earlier. Package wins.
- **Hardcoded `now()` for window detection:** Makes `window.py` untestable. Always `def status_for_now(now: datetime) -> str` — caller passes `datetime.now(tz)`.
- **Pillar classification mutates SELECT results then UPDATEs in a loop:** N+1 UPDATE statements. Batch with `executemany` ou single UPDATE com CASE.
- **`yaml.load(...)` sem `Loader`:** Security risk (arbitrary Python deserialization). SEMPRE `yaml.safe_load(...)`.
- **Coupling `analyst` ao `scrapers/`:** D-04 herdada da P1 — analyst NAO importa playwright nem scrapers.atomic se isso trouxer scraping deps. (Note: `atomic.write_json_atomic` e pure stdlib, ok reusar.)
- **Comparar `datetime.now()` naive com `scraped_at` ISO+offset:** TypeError ou ordenacao silenciosa errada. Sempre tz-aware nas bordas Python; SQLite `julianday` ja UTC-safe se strings ISO Z forem usadas.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Date arithmetic days-diff | Python datetime parse + subtract | SQLite `julianday('now') - julianday(col)` | One SQL expression, no Python parsing, handles ISO Z natively [VERIFIED: live test returned 30 days correctly] |
| Top-K counting | `dict[str, int]` manual increment + sort | `collections.Counter(words).most_common(K)` | Stdlib, faster (heapq-based), idiomatic [VERIFIED: live test] |
| Timezone handling | String parsing + hardcoded UTC-3 offset | `zoneinfo.ZoneInfo('America/Sao_Paulo')` | PEP 615 stdlib; handles DST automatically [CITED: https://docs.python.org/3/library/zoneinfo.html] |
| YAML parsing | Custom INI/JSON conversion | `yaml.safe_load` | Already in stack; D-2a-03 locked YAML format |
| Accent normalization | Manual replace `ã` -> `a` table | `unidecode.unidecode(text)` | Already in stack; handles full Latin-1 range [VERIFIED: `unidecode('automação') == 'automacao'`] |
| Atomic JSON write | Direct `path.write_text` | `app.scrapers.atomic.write_json_atomic` | Already exists in P1 with fsync + os.replace. Reuse |
| Stopwords list | Download via `nltk.download('stopwords')` | Hardcoded `frozenset` in `stopwords_pt.py` | NLTK = ~25MB corpus + first-run download friction. ~150-word hardcoded list covers 95% case [CITED: https://gist.github.com/alopes/5358189] |
| Latest snapshot per post | `GROUP BY post_id` with subquery for MAX | VIEW `post_engagement` (D-09) | Already exists in schema.sql; uses ROW_NUMBER window function [VERIFIED: tests/test_view_post_engagement.py] |

**Key insight:** ~80% of this phase is glue between SQL aggregations and a JSON dataclass. Don't reinvent any of the dependencies — every single tool needed is already in the stack from P0/P1.

## Runtime State Inventory

Phase 2a is a **greenfield analytical layer** (no rename / refactor / migration). No prior runtime state to preserve. Inventory categories explicitly checked:

| Category | Items Found | Action Required |
|----------|-------------|------------------|
| Stored data | `posts.theme` column already exists (P0 schema). D-2a-02 says backfill where NULL only — preserve any manual prior tags | UPDATE with `WHERE theme IS NULL` clause (preservation guard) |
| Live service config | None — analyst is offline CLI | None |
| OS-registered state | None — no scheduled tasks for analyst in P2a (cron lands in P5) | None |
| Secrets/env vars | None — no LLM in v1 (D-2a-01), so `ANTHROPIC_API_KEY` not needed yet | None |
| Build artifacts | None new — pure Python module, no compiled artifacts | None |

**Nothing found in 4/5 categories** (verified by reading schema.sql, scripts/, app/, requirements.txt). Stored-data category has only one item (`posts.theme` backfill) and the preservation guard is part of D-2a-02 already.

## Environment Availability

Analyst depends only on already-installed Python stdlib + 2 already-installed packages. Probed 2026-05-15:

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python | All modules | yes | 3.14.3 (target 3.13+) | — |
| sqlite3 stdlib | DB I/O | yes | 3.50.4 engine | — |
| zoneinfo stdlib | TZ-aware datetimes | yes | 3.13 stdlib (PEP 615) | — |
| collections stdlib | Counter for top-K | yes | 3.13 stdlib | — |
| pyyaml | references/pilares.yaml | yes | 6.0.3 | — |
| unidecode | Accent normalization | yes | 1.4.0 | — |
| `data/linkedin.sqlite3` | Source DB | yes | populated (12 posts from P1 smoke) | — |
| VIEW `post_engagement` | top_k_posts query | yes (D-09 P1) | tested via tests/test_view_post_engagement.py | — |

**Missing dependencies with no fallback:** None.
**Missing dependencies with fallback:** None.

All environmental dependencies are present and verified. Phase can execute immediately upon plan approval.

## Common Pitfalls

### Pitfall 1: Cross-midnight window detection (23h-06h)
**What goes wrong:** Implementing `WINDOW_TABLE` lookup with `start_h <= hour < end_h` returns no match for 02:00 against `(23, 6)` because `23 <= 2` is False AND `2 < 6` is True — the AND fails. User sees "DESCONHECIDO" status at 2 AM.
**Why it happens:** Most time-range filters assume `start < end`. The MADRUGADA tuple `(23, 0) -> (6, 0)` wraps midnight.
**How to avoid:** Use OR logic when `end <= start`:
```python
def in_range(now_h: int, start_h: int, end_h: int) -> bool:
    if start_h <= end_h:
        return start_h <= now_h < end_h
    # wraps midnight: e.g. start=23, end=6 means 23..23.59 OR 0..5.59
    return now_h >= start_h or now_h < end_h
```
**Warning signs:** Any time-of-day from 23:00 to 05:59 returning empty/unknown status in unit tests.

### Pitfall 2: Division by zero in `pillar_distribution_30d`
**What goes wrong:** If 30d window has 0 posts, computing `percent = count / total * 100` raises `ZeroDivisionError`. Run crashes mid-serialize.
**Why it happens:** Phase 1 smoke had 12 posts but real-world DB at first scrape can have 0 posts in last 30d (all posts older).
**How to avoid:**
```python
total_30d = sum(row["count"] for row in rows)
def pct(c: int) -> float:
    return round((c / total_30d) * 100, 1) if total_30d > 0 else 0.0
```
Also emit explicit `"warning": "no_posts_in_30d_window"` field in situacao.json (or treat as a soft "ok" but with the warning flag) so strategist downstream knows the distribution is meaningless.
**Warning signs:** Unit test with empty 30d window must pass without exception.

### Pitfall 3: Timezone-naive `datetime.now()` compared to ISO `Z` strings
**What goes wrong:** `posts.scraped_at` is stored as UTC ISO (`2026-05-12T14:00:00Z` or `+00:00`). Calling `datetime.now()` without tz returns naive datetime. `naive_dt > aware_dt` raises `TypeError`.
**Why it happens:** Python boundary — SQL `julianday` is forgiving, Python `datetime` is not.
**How to avoid:** Two options, prefer (a):
- (a) Push date-diffs to SQL: `julianday('now') - julianday(col)`. SQLite normalizes to UTC.
- (b) When Python-side: `datetime.now(timezone.utc)` then compare.
**Warning signs:** `TypeError: can't compare offset-naive and offset-aware datetimes` in test output.

### Pitfall 4: `posts.theme` backfill clobbers manual tags
**What goes wrong:** Bulk `UPDATE posts SET theme = ?` would overwrite any prior manual `theme`. D-2a-02 says backfill only where NULL.
**Why it happens:** Easy SQL mistake — forgetting `WHERE theme IS NULL`.
**How to avoid:** Always parameterize the UPDATE with the guard:
```sql
UPDATE posts SET theme = ? WHERE post_id = ? AND theme IS NULL
```
Or, even safer at the application layer: SELECT only NULL-theme posts before classifying, never touch ones already classified.
**Warning signs:** Test fixture with pre-set theme on one post — after analyst run, that theme must be unchanged.

### Pitfall 5: Tied pillar scores classified inconsistently
**What goes wrong:** D-2a-01 says ">=2 matches with same score -> `unknown`". But what about "1 match in automacao, 1 match in carreira"? Both score 1, both win. Without explicit tie-break -> output depends on dict iteration order (non-deterministic across Python versions).
**Why it happens:** Implicit assumption that one pillar always wins.
**How to avoid:** Make tie-break explicit and sorted-stable:
```python
def classify(text_norm: str, pilares: dict) -> str:
    scores = {p: sum(1 for kw in cfg["keywords"]
                     if re.search(rf"\b{re.escape(kw)}\b", text_norm))
              for p, cfg in pilares.items()}
    nonzero = [(p, s) for p, s in scores.items() if s > 0]
    if not nonzero:
        return "unknown"
    nonzero.sort(key=lambda x: (-x[1], x[0]))  # score desc, name asc
    if len(nonzero) > 1 and nonzero[0][1] == nonzero[1][1]:
        return "unknown"
    return nonzero[0][0]
```
**Warning signs:** Same post classified differently across runs.

### Pitfall 6: `unidecode` applied to keywords but not to text (or vice versa)
**What goes wrong:** Match fails because text is `"automação"` and keyword is `"automacao"` — equal under unidecode but not raw.
**Why it happens:** Inconsistent normalization between the two sides of the regex match.
**How to avoid:** Normalize BOTH sides at load time:
```python
# At yaml load:
normalized_pilares = {
    p: {**cfg, "keywords": [unidecode(k.lower()) for k in cfg["keywords"]]}
    for p, cfg in raw_pilares.items()
}
# Before matching:
text_norm = unidecode(text.lower())
```
**Warning signs:** Posts with accented keywords (most pt-BR posts) classified as `unknown`.

### Pitfall 7: `data/runs/<timestamp>/` collisions when run twice in same minute
**What goes wrong:** Format `<YYYY-MM-DD-HHMM>` has minute resolution. Two runs at 14:30:01 and 14:30:59 overwrite the same dir.
**Why it happens:** Test or debug loop re-runs within 60 seconds.
**How to avoid:** Either:
- (a) Add seconds: `<YYYY-MM-DD-HHMMSS>` (small cost; trivial)
- (b) Add `-NN` suffix on collision: `2026-05-15-1430-02`
- (c) Document as "second run within 1 min overwrites" if acceptable (use `parents=True, exist_ok=True`).
D-2a-09 says `<YYYY-MM-DD-HHMM>`. Recommend (a) — seconds — to avoid surprise in tests.
**Warning signs:** E2E test asserting on file existence fails intermittently.

### Pitfall 8: SQL `MAX(scraped_at)` returns string but compared in Python as datetime
**What goes wrong:** `MAX(scraped_at)` returns text like `2026-05-15T14:07:17.428Z`. Python `int(...)` on it fails; `datetime.fromisoformat()` fails on the `Z` suffix in Python <3.11.
**Why it happens:** ISO format inconsistencies across stdlib versions.
**How to avoid:** Either:
- (a) Do the diff in SQL: `SELECT CAST(julianday('now') - julianday(MAX(scraped_at)) AS INTEGER)` returns clean integer. **Recommended.**
- (b) Strip `Z` before `fromisoformat`: `s.rstrip('Z') + '+00:00' if s.endswith('Z') else s`. Already done in `repo.record_metric_snapshot` (precedent at line 170).
**Warning signs:** `ValueError: Invalid isoformat string` in refusal check.

### Pitfall 9: Hook pattern collisions when "first line" varies slightly
**What goes wrong:** Spec says hook pattern extracted as first line. Two posts with hooks "Hoje faz 1 mês..." and "Hoje faz 2 meses..." are conceptually the same hook but different strings — group by string yields count=1, count=1 instead of count=2.
**Why it happens:** Lexical hash vs semantic match.
**How to avoid:** v1 simplification (already deferred per CONTEXT D-2a Discretion): use **first 60 chars truncated** as the grouping key. Or: use word-tuple `(first_3_words)`. Or simply skip — emit individual hooks with count=1, since meaningful pattern detection is P3 calibration territory. Recommended: emit each first-line verbatim with truncation to 80 chars; document as "v1 lexical grouping only".
**Warning signs:** `top_hooks_30d` always shows count=1 for every entry — defer cluster logic to P3.

### Pitfall 10: Stopwords list missing high-frequency LinkedIn pt-BR words
**What goes wrong:** Standard pt-BR stopwords (de, a, o, que, e) leave `linkedin`, `post`, `pessoal`, `gente` in top words — non-informative.
**Why it happens:** Generic NLP stopwords are domain-agnostic.
**How to avoid:** Augment with LinkedIn/professional-jargon stopwords: `["linkedin", "post", "pessoal", "gente", "muito", "obrigado", "obrigada", "parabens", "compartilhar"]`. Document in `stopwords_pt.py` comment so future calibration knows where to tune.
**Warning signs:** First-run `audience_themes` dominated by "obrigado" / "parabens" / "compartilhar" — clear sign of missing domain stopwords.

## Code Examples

Verified patterns; queries tested against SQLite 3.50.4 with the project schema.

### Query 1: Last post + days_since_last
```sql
-- Single query returns last post + days diff
SELECT
    pe.post_id,
    pe.posted_at,
    pe.theme AS pilar,
    pe.engagement_rate,
    p.url,
    CAST(julianday('now') - julianday(pe.posted_at) AS INTEGER) AS days_since_last_post
FROM post_engagement pe
JOIN posts p ON p.post_id = pe.post_id
ORDER BY pe.posted_at DESC
LIMIT 1;
```

### Query 2: Pillar distribution 30d
```sql
SELECT
    COALESCE(theme, 'unknown') AS pilar,
    COUNT(*) AS count
FROM posts
WHERE julianday('now') - julianday(posted_at) <= 30
GROUP BY COALESCE(theme, 'unknown');
```

Python wrapper builds the full nested dict (count + percent + ideal + gap) per pilar from this result.

### Query 3: Top-K posts (RZON-05)
```sql
SELECT
    pe.post_id,
    p.url,
    pe.text,
    pe.theme AS pilar,
    pe.engagement_rate,
    pe.reactions,
    pe.comments,
    pe.shares,
    pe.posted_at
FROM post_engagement pe
JOIN posts p ON p.post_id = pe.post_id
WHERE pe.theme IS NOT NULL
  AND pe.theme != 'unknown'
ORDER BY pe.engagement_rate DESC
LIMIT ?;  -- K=5
```

Python adds `hook_first_line = text.split('\n', 1)[0][:200]` after the SELECT.

### Query 4: Recent comments for audience_themes (30d)
```sql
SELECT cr.text
FROM comments_received cr
JOIN posts p ON p.post_id = cr.post_id
WHERE julianday('now') - julianday(p.posted_at) <= 30;
```

Python pipeline: concatenate -> `unidecode().lower()` -> tokenize -> filter stopwords -> `Counter.most_common(10)`.

### Query 5: Refusal check (two-tier)
```sql
-- Tier 1: empty check
SELECT COUNT(*) FROM posts;

-- Tier 2 (only if tier 1 > 0): stale check
SELECT CAST(julianday('now') - julianday(MAX(scraped_at)) AS INTEGER) FROM posts;
```

### Pattern A: Pillar classification + backfill (D-2a-01, D-2a-02)
```python
# app/analyst/pillars.py
from __future__ import annotations
import re
import sqlite3
from pathlib import Path
import yaml
from unidecode import unidecode

def load_pilares(yaml_path: Path) -> dict[str, dict]:
    """yaml.safe_load. Normaliza keywords (lowercase + unidecode)."""
    raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    pilares = raw["pilares"]
    return {
        name: {
            "ideal_percent": cfg["ideal_percent"],
            "keywords": [unidecode(k.lower()) for k in cfg["keywords"]],
        }
        for name, cfg in pilares.items()
    }

def classify_text(text: str, pilares: dict[str, dict]) -> str:
    """Returns pilar name OR 'unknown'. Determinístico (sorted tie-break)."""
    text_norm = unidecode(text.lower())
    scores: dict[str, int] = {}
    for pilar, cfg in pilares.items():
        score = sum(
            1 for kw in cfg["keywords"]
            if re.search(rf"\b{re.escape(kw)}\b", text_norm)
        )
        if score > 0:
            scores[pilar] = score
    if not scores:
        return "unknown"
    ranked = sorted(scores.items(), key=lambda x: (-x[1], x[0]))
    if len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
        return "unknown"
    return ranked[0][0]

def backfill_themes(conn: sqlite3.Connection, pilares: dict[str, dict]) -> int:
    """Classifica posts com theme IS NULL. Returns count updated."""
    rows = conn.execute(
        "SELECT post_id, text FROM posts WHERE theme IS NULL"
    ).fetchall()
    updates = [(classify_text(r["text"], pilares), r["post_id"]) for r in rows]
    if not updates:
        return 0
    conn.executemany(
        "UPDATE posts SET theme = ? WHERE post_id = ? AND theme IS NULL",
        updates,
    )
    conn.commit()
    return len(updates)
```

### Pattern B: Window status with cross-midnight (D-2a + RZON-03)
```python
# app/analyst/window.py
from __future__ import annotations
from datetime import datetime
from typing import NamedTuple

class WindowEntry(NamedTuple):
    start_h: int   # 0..23
    start_m: int   # 0..59
    end_h: int
    end_m: int
    status: str
    message: str

WINDOW_TABLE: tuple[WindowEntry, ...] = (
    WindowEntry(6, 0,  8, 0,  "PRE_JANELA",
                "A janela ideal abre as 8h. Quer preparar o post agora pra publicar daqui a pouco?"),
    WindowEntry(8, 0, 10, 0,  "JANELA_IDEAL",
                "Estamos na janela ideal! Bom momento pra postar."),
    WindowEntry(10, 0, 12, 0, "JANELA_ACEITAVEL",
                "A janela ideal ja passou, mas ainda e um bom horario."),
    WindowEntry(12, 0, 14, 0, "SECUNDARIA",
                "Nao e o melhor horario, mas funciona pra segunda/sexta."),
    WindowEntry(14, 0, 18, 0, "JANELA_FECHADA",
                "A janela de hoje ja fechou. Vamos preparar pra [proximo dia ideal]?"),
    WindowEntry(18, 0, 23, 0, "NOITE",
                "Hoje nao rola mais. Vamos preparar pra [proximo dia ideal]?"),
    WindowEntry(23, 0,  6, 0, "MADRUGADA",
                "Vamos planejar pra [proximo dia ideal na janela das 8h-10h]?"),
)

def _to_minutes(h: int, m: int) -> int:
    return h * 60 + m

def status_for(now: datetime) -> tuple[str, str]:
    """Pure function: datetime -> (status, message). Caller passes tz-aware now."""
    now_min = _to_minutes(now.hour, now.minute)
    for entry in WINDOW_TABLE:
        start = _to_minutes(entry.start_h, entry.start_m)
        end = _to_minutes(entry.end_h, entry.end_m)
        if start <= end:
            if start <= now_min < end:
                return (entry.status, entry.message)
        else:
            # cross-midnight
            if now_min >= start or now_min < end:
                return (entry.status, entry.message)
    # Should never happen with the current table (covers full 24h)
    return ("UNKNOWN", "Horario sem janela definida")
```

### Pattern C: Audience themes (D-2a-06)
```python
# app/analyst/themes.py
from __future__ import annotations
import re
import string
from collections import Counter
from typing import Iterable
from unidecode import unidecode
from app.analyst.stopwords_pt import PT_BR_STOPWORDS

_TOKEN_RE = re.compile(r"[A-Za-z]{3,}")  # words >=3 chars, ASCII only (post-unidecode)

def tokenize(text: str) -> list[str]:
    """Lowercase + unidecode + extract alpha tokens (len>=3)."""
    normalized = unidecode(text.lower())
    return _TOKEN_RE.findall(normalized)

def count_audience_themes(comment_texts: Iterable[str], top_k: int = 10) -> list[dict]:
    """Returns [{'word': str, 'count': int}] sorted by count desc."""
    all_tokens: list[str] = []
    for text in comment_texts:
        all_tokens.extend(t for t in tokenize(text) if t not in PT_BR_STOPWORDS)
    counted = Counter(all_tokens).most_common(top_k)
    return [{"word": w, "count": c} for w, c in counted]
```

### Pattern D: CLI entrypoint with exit codes (D-2a-05)
```python
# app/analyst/__main__.py
from __future__ import annotations
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.analyst import refusal, pillars, themes, window, report

TZ_BR = ZoneInfo("America/Sao_Paulo")

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.analyst")
    parser.add_argument("--db", type=Path, default=Path("data/linkedin.sqlite3"))
    parser.add_argument("--pilares", type=Path, default=Path("references/pilares.yaml"))
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--output-root", type=Path, default=Path("data"))
    args = parser.parse_args(argv)

    # Refusal check FIRST
    state, info = refusal.check_db_state(args.db)
    if state != "ok":
        payload = {
            "status": "refused",
            "reason": state,
            "days_since_last_scrape": info.get("days_since_last_scrape"),
            "suggestion": "Rode `python scripts/scrape_my_activity.py --profile-slug <slug>` antes.",
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 5

    # Build situacao
    now = datetime.now(TZ_BR)
    rep = report.build(args.db, args.pilares, now, top_k=args.top_k)
    json_str = rep.to_json()

    # Write to runs/<timestamp>/ + copy to latest
    ts = now.strftime("%Y-%m-%d-%H%M%S")  # secs for collision safety (Pitfall 7)
    run_dir = args.output_root / "runs" / ts
    run_dir.mkdir(parents=True, exist_ok=True)
    target = run_dir / "situacao.json"
    target.write_text(json_str, encoding="utf-8")

    import shutil
    shutil.copyfile(target, args.output_root / "situacao-latest.json")

    print(json_str)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
```

### Pattern E: situacao.json shape (consolidated from D-2a-07,08, RZON-02)
```json
{
  "status": "ok",
  "now": "2026-05-15T12:30:00-03:00",
  "weekday": "wednesday",
  "weekday_pt": "quarta",
  "window_status": "JANELA_FECHADA",
  "window_message": "A janela de hoje ja fechou. Vamos preparar pra [proximo dia ideal]?",
  "days_since_last_scrape": 0,
  "last_post": {
    "post_id": "urn:li:activity:7453056244233232385",
    "url": "https://www.linkedin.com/feed/update/.../",
    "posted_at": "2026-04-24T13:21:14Z",
    "pilar": "carreira",
    "engagement_rate": 4.6100
  },
  "days_since_last_post": 21,
  "pillar_distribution_30d": {
    "automacao":  {"count": 3, "percent": 33.3, "ideal_percent": 40, "gap_percent": -6.7},
    "bi_dados":   {"count": 4, "percent": 44.4, "ideal_percent": 30, "gap_percent": 14.4},
    "carreira":   {"count": 1, "percent": 11.1, "ideal_percent": 20, "gap_percent": -8.9},
    "tendencias": {"count": 1, "percent": 11.1, "ideal_percent": 10, "gap_percent":  1.1},
    "unknown":    {"count": 0, "percent":  0.0, "ideal_percent":  0, "gap_percent":  0.0}
  },
  "gaps": [
    {"pilar": "carreira",  "gap_percent": -8.9, "severity": "medium"},
    {"pilar": "automacao", "gap_percent": -6.7, "severity": "medium"}
  ],
  "top_hooks_30d": [
    {"hook_pattern": "Hoje faz 1 mes que estou na Mobilli", "count": 1, "avg_engagement": 4.61}
  ],
  "audience_themes": [
    {"word": "dashboard", "count": 8},
    {"word": "automacao", "count": 5}
  ],
  "top_k_posts": [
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
  ]
}
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `pytz` for timezones | `zoneinfo` stdlib | Python 3.9 (PEP 615, 2020) | No dep, IANA tz, simpler API. Use `ZoneInfo('America/Sao_Paulo')` [CITED: https://docs.python.org/3/library/zoneinfo.html] |
| `nltk.download('stopwords')` for stopwords | Hardcoded `frozenset` | n/a — design choice for single-user CLI | No 25MB corpus, no first-run download, no nltk dep |
| Python date diff via parse + subtract | SQL `julianday(a) - julianday(b)` | n/a — SQLite has had this since 3.0 | Avoid Python timezone gotchas at the boundary [CITED: https://sqlite.org/lang_datefunc.html] |
| Symlink for "latest" pointers | `shutil.copyfile` on Windows | n/a — Windows symlink requires admin/dev mode | Portable; D-2a-09 already decided |
| `yaml.load(stream)` | `yaml.safe_load(stream)` | pyyaml 5.1 (2019) deprecated unsafe `load` | Security: no arbitrary Python object deserialization |

**Deprecated/outdated for this phase:**
- None. All chosen tools are current as of 2026-05-15.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8.0+ (already in requirements.txt) |
| Config file | `pyproject.toml` ([tool.pytest.ini_options]) — exists from P1 |
| Quick run command | `pytest tests/analyst -x` |
| Full suite command | `pytest -x` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| RZON-01 | Analyst reads posts+metrics+comments and emits situacao.json | integration (e2e) | `pytest tests/analyst/test_analyst_e2e.py::test_emits_situacao_json -x` | ❌ Wave 0 |
| RZON-02 | situacao.json includes all required fields | unit | `pytest tests/analyst/test_report.py::test_situacao_schema -x` | ❌ Wave 0 |
| RZON-03 | window_status correct for all 24 hours including cross-midnight | unit | `pytest tests/analyst/test_window.py -x` | ❌ Wave 0 |
| RZON-04 | DB empty → refuses with exit 5 + structured JSON | unit | `pytest tests/analyst/test_refusal.py::test_db_empty_refuses -x` | ❌ Wave 0 |
| RZON-04 | DB stale (>7d) → refuses with exit 5 + structured JSON | unit | `pytest tests/analyst/test_refusal.py::test_db_stale_refuses -x` | ❌ Wave 0 |
| RZON-05 | top_k_posts ordered by engagement_rate desc, filters unknown | unit | `pytest tests/analyst/test_report.py::test_top_k_excludes_unknown -x` | ❌ Wave 0 |
| (impl) | Pillar classify: deterministic tie-break → unknown | unit | `pytest tests/analyst/test_pillars.py::test_tie_returns_unknown -x` | ❌ Wave 0 |
| (impl) | Pillar backfill preserves manual themes | unit | `pytest tests/analyst/test_pillars.py::test_backfill_preserves_existing -x` | ❌ Wave 0 |
| (impl) | audience_themes filter pt-BR stopwords | unit | `pytest tests/analyst/test_themes.py -x` | ❌ Wave 0 |
| (impl) | 0 posts in 30d does not crash (zero-div guard) | unit | `pytest tests/analyst/test_report.py::test_zero_posts_30d_safe -x` | ❌ Wave 0 |
| (impl) | Cross-midnight (02:00 → MADRUGADA) | unit | `pytest tests/analyst/test_window.py::test_madrugada_cross_midnight -x` | ❌ Wave 0 |

### Sampling Rate
- **Per task commit:** `pytest tests/analyst -x`
- **Per wave merge:** `pytest -x` (full suite — includes P1 tests to confirm no regression in schema/repo)
- **Phase gate:** Full suite green + manual E2E run (`python -m app.analyst` against real `data/linkedin.sqlite3` populated by P1 smoke) before `/gsd-verify-work`

### Wave 0 Gaps
- [ ] `tests/analyst/__init__.py` — package marker
- [ ] `tests/analyst/test_window.py` — covers RZON-03
- [ ] `tests/analyst/test_pillars.py` — covers D-2a-01/02
- [ ] `tests/analyst/test_themes.py` — covers D-2a-06
- [ ] `tests/analyst/test_refusal.py` — covers RZON-04
- [ ] `tests/analyst/test_report.py` — covers RZON-02/05
- [ ] `tests/analyst/test_analyst_e2e.py` — covers RZON-01 end-to-end
- [ ] `tests/fixtures/pilares_sample.yaml` — minimal yaml for pillar tests
- [ ] Helper in `tests/analyst/conftest.py` (or extend root conftest.py) — `populated_db(fresh_db)` fixture that seeds 5-10 known posts + metrics + comments for predictable assertions

*(Existing `fresh_db` fixture in `tests/conftest.py:11` is sufficient as the base; helper fixture builds on top.)*

## Security Domain

Per `.planning/config.json`, `security_enforcement` is not explicitly set — default is enabled. Analyst surface area for security:

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | Analyst is offline CLI, no auth surface |
| V3 Session Management | no | No sessions |
| V4 Access Control | no | Single-user local tool |
| V5 Input Validation | yes | `yaml.safe_load` (never `yaml.load`); argparse type=Path coercion; SQL via parameterized queries (`?` placeholders) |
| V6 Cryptography | no | No secrets, no crypto |
| V14 Configuration | yes | `pilares.yaml` is content config, not secrets. Should be committed to repo (it's domain data) |

### Known Threat Patterns for this Stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| YAML arbitrary code execution via `yaml.load` | Tampering / EoP | Always `yaml.safe_load` — restricts to safe Python types only |
| SQL injection via dynamic theme/post_id | Tampering | All queries use `?` parameter placeholders. **Never f-string SQL.** Pattern already enforced in `app/repo.py` |
| Path traversal via `--output-root` or `--pilares` CLI args | Tampering | argparse `type=Path` does not validate scope. For a single-user local tool, acceptable; if exposed to untrusted input later, add `Path.resolve()` + scope check |
| Reading enormous comment.text (DoS via memory) | DoS | P1 already enforces `MAX_TEXT_LENGTH = 6000` on insert (loaders/activity.py:20). Analyst safe by inheritance |
| Stale data drives bad decisions (logical bug, not security) | n/a | RZON-04 refusal explicit — this is the whole point of D-2a-04/05 |

**Specific to this phase:** The ONLY new attack surface is `references/pilares.yaml`. Since this file is committed and edited by the project owner, the threat is misuse (typo causes mis-classification), not exploitation. Mitigation: schema-validate the YAML on load with a clear error message:
```python
def _validate_pilares_schema(raw: dict) -> None:
    if not isinstance(raw, dict) or "pilares" not in raw:
        raise ValueError("pilares.yaml missing top-level 'pilares' key")
    for pilar, cfg in raw["pilares"].items():
        if "ideal_percent" not in cfg or "keywords" not in cfg:
            raise ValueError(f"pilar {pilar} missing ideal_percent or keywords")
        if not isinstance(cfg["keywords"], list):
            raise ValueError(f"pilar {pilar} keywords must be a list")
```

## Project Constraints (from CLAUDE.md)

CLAUDE.md content for this project:
- **Stack:** Python 3.13+, Playwright (sync), SQLite local, Claude API (deferred for analyst), Pillow/fal.ai/Streamlit (other phases). [Analyst uses subset: stdlib + pyyaml + unidecode.]
- **Directory rules:**
  - `scripts/` for entrypoints — but D-04 from P1 plus this phase's CLI structure puts analyst CLI as `python -m app.analyst` (precedent from P1 loader: `python -m app.loaders.activity` was an option, but project actually has `scripts/load_run.py`). **Recommendation:** keep CLI as `python -m app.analyst` (matches ROADMAP/REQUIREMENTS phrasing `python -m app.analyst`); no separate `scripts/` wrapper needed (REQUIREMENTS RZON-01 says `python -m app.analyst`).
  - `app/db/schema.sql` — single source of schema. **No changes required this phase** (D-2a-02 reuses existing `posts.theme`).
  - `app/repo.py` — gateway SQLite. May extend with helpers like `get_recent_comments(days=30)` for cleanliness, or analyst can use `_connect` directly.
  - `templates/` — out of scope this phase.
  - `tests/` — pytest. Already configured.
- **Workflow basico:** Step 3 in the workflow is "scrape my activity" which populates DB; this phase consumes that.
- **Regras de estilo dos posts (PT-BR):** Sem travessao (—). **Applies to user-facing strings in `window.py` messages and refusal `suggestion` text** — verified: messages portadas do agente v0 nao usam travessao.
- **Secrets:** `.env` gitignored. **Not applicable this phase** (no API calls, no env vars needed).

These are the directives the planner MUST honor. Any plan that contradicts them (e.g., adds an LLM call, modifies schema.sql for analyst, uses travessao in PT-BR strings) is non-compliant.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Project keeps Python target at 3.13+; dev machine runs 3.14.3 | Standard Stack | If a downstream CI pins 3.12, `zoneinfo` from stdlib still works (Python 3.9+), but project rule says 3.13+. Low risk. |
| A2 | `posts.theme` column accepts any string (no FK constraint to `themes` table) | Pattern A (classify+backfill) | schema.sql line 14: `theme TEXT` — no FK. Verified. [VERIFIED via Read of schema.sql] |
| A3 | Pitfall 7 mitigation (use seconds in timestamp dir) is acceptable to user | Pitfall 7 | D-2a-09 specified minutes; planner should confirm with user OR adopt collision-safe variant. Low risk — user response in discuss probably indifferent to seconds vs minutes |
| A4 | "Top 10 keywords" in D-2a-06 means raw word counts (not bigrams/phrases) | Pattern C (themes) | Spec says "top 10 keywords by count" — interpreted as single tokens. Bigrams are an obvious v2 upgrade. |
| A5 | `hook_first_line` in `top_k_posts` is just `text.split('\n')[0]` truncated | Pattern E + Code Examples | D-2a Discretion says "primeiras 2 linhas" with no sophistication. Single first line is the safer "v1" choice — 2 lines if newline within first 200 chars otherwise. Planner can refine. |
| A6 | `windows_message` strings can include placeholder text like "[proximo dia ideal]" without further interpolation | Pattern B (window) | Agente v0 has these as literal markdown placeholders. Strategist (P2b) consumes these later — may want clean strings. Low risk; trivial to template-fill later. |
| A7 | DB stale threshold is "scrape freshness" not "user post freshness" | Pillar D-2a-04 | CONTEXT confirmed: "Mede quando o DB foi atualizado, nao quando o usuario postou." Verified. [VERIFIED via Read of CONTEXT.md] |

**If this table is empty:** All claims would be verified — here we have 7 assumptions worth surfacing for the planner / user.

## Open Questions

1. **Should analyst also UPDATE `posts.hook_pattern` (or only `theme`)?**
   - What we know: D-2a-02 specifies backfill of `theme` only. `hook_pattern` column exists (schema.sql line 16). Spec for `top_hooks_30d` in situacao.json computes this fresh each run.
   - What's unclear: Whether persisting `hook_pattern` is in scope (mirroring theme backfill).
   - Recommendation: Defer to v2. Keep `hook_pattern` column NULL for now; compute on-the-fly. Less risk of stale pattern strings sticking around after we refine the extraction in P3.

2. **What's the expected behavior if `references/pilares.yaml` doesn't exist?**
   - What we know: D-2a-03 says it's a new file to create this phase.
   - What's unclear: Hard-fail with FileNotFoundError vs degrade to all-unknown classification.
   - Recommendation: Hard-fail with clear message ("Cria `references/pilares.yaml`; ver doc"). Soft-fall would silently break classification.

3. **Should `audience_themes` include comments from posts older than 30d if those posts received NEW comments in the last 30d?**
   - What we know: Query 4 joins `comments_received` on `posts.posted_at`, not `comments.posted_at` (which is the comment's own time).
   - What's unclear: Whether "ultimos 30d" refers to post age or comment age.
   - Recommendation: Filter on `cr.posted_at` (comment age), not post age — `comments_received` schema has `posted_at` column (schema.sql line 39). This is more semantically aligned with "what audience is talking about NOW". Planner should confirm with user; both queries are 2-line variants.

4. **`top_hooks_30d.avg_engagement` — what's the formula when only one post has that hook?**
   - What we know: Schema in CONTEXT shows `{hook_pattern, count, avg_engagement}`.
   - What's unclear: For singletons (count=1), `avg_engagement` is just `engagement_rate` of that single post. Should we even include singletons in `top_hooks_30d`?
   - Recommendation: Include with `count >= 1` for v1 (data sparse). Filter `count >= 2` if/when corpus grows. Mark this as a v1 simplification in code comment.

5. **Should refusal-on-stale-DB also write to `data/situacao-latest.json`?**
   - What we know: D-2a-05 says JSON in stdout + exit 5. D-2a-09 says copy to latest on success.
   - What's unclear: Whether the refused-state JSON should also become the "latest" so downstream squad runtime (P5) sees a fresh "refused" signal.
   - Recommendation: NO — refusal goes to stdout only, do NOT overwrite `situacao-latest.json`. Strategist (P2b) checks `status == "refused"` before consuming; better to fail loudly via missing/stale latest file than silently propagate refusal state. Confirm with user.

## Sources

### Primary (HIGH confidence)
- Project files (read directly):
  - `app/db/schema.sql` — VIEW post_engagement formula verified
  - `app/repo.py` — `_connect`, `record_metric_snapshot` patterns verified
  - `app/loaders/activity.py` — `LoadReport` frozen dataclass precedent
  - `app/scrapers/atomic.py` — `write_json_atomic` reusable
  - `tests/conftest.py` — `fresh_db` fixture available
  - `tests/test_view_post_engagement.py` — confirms VIEW behavior
  - `.planning/phases/02A-estado-situacional-analyst/02A-CONTEXT.md` — all D-2a-01..09 decisions
  - `.planning/REQUIREMENTS.md` — RZON-01..05 requirements
  - `.planning/ARCHITECTURE.md` — STAGE 1 analyst contract
  - `linkedin-content-manager/references/perfil.md` — 4 pilares + percentuais
  - `.claude/agents/linkedin-content-manager.md:84-95` — window table source of truth
  - `requirements.txt` — confirmed pyyaml, unidecode, sqlite3 available
  - `pyproject.toml` — pytest config + ruff/black settings
- Live verification (executed 2026-05-15):
  - `python -c "import sqlite3; print(sqlite3.sqlite_version)"` → 3.50.4
  - `python -c "from zoneinfo import ZoneInfo; ..."` → returns -03:00 offset for America/Sao_Paulo
  - `python -c "from importlib.metadata import version; ..."` → pyyaml 6.0.3, unidecode 1.4.0
  - `python -c "from unidecode import unidecode; print(unidecode('automação'))"` → "automacao"
  - SQLite `julianday('now') - julianday('2026-04-15')` → 30 days

### Secondary (MEDIUM confidence)
- [Python zoneinfo official docs](https://docs.python.org/3/library/zoneinfo.html) — PEP 615 stdlib confirmation
- [SQLite Date And Time Functions](https://sqlite.org/lang_datefunc.html) — julianday semantics

### Tertiary (LOW confidence)
- [Brazilian Portuguese stopwords gist (alopes)](https://gist.github.com/alopes/5358189) — community-curated pt-BR stopwords starting point. Marked LOW because list quality varies; recommend curating against actual `data/linkedin.sqlite3` comments after first run.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — all deps verified live in environment
- Architecture: HIGH — package structure follows P1 precedent (`app/loaders/`)
- Pitfalls: HIGH — pitfalls #1, #2, #4, #6, #8 are verifiable in unit tests; #10 is empirical (test against first run)
- SQL queries: HIGH — Query 1, 4 patterns tested live in sqlite3 stdlib; VIEW exists from P1
- Window logic: HIGH — cross-midnight pattern is well-known; cited in Pitfall 1 with verified algorithm

**Research date:** 2026-05-15
**Valid until:** 2026-06-15 (30 days — stack is stable Python stdlib + frozen-version external deps; only volatility is `data/linkedin.sqlite3` content which doesn't affect research)
