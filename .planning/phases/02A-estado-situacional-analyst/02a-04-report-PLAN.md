---
phase: 02a
plan: 04
type: execute
wave: 2
depends_on: ["02a-01", "02a-02", "02a-03"]
files_modified:
  - app/analyst/report.py
autonomous: true
requirements: [RZON-02, RZON-05]
tags: [analyst, situacao-report, frozen-dataclass, sql-aggregations, top-k, audience-themes, wave-2]

must_haves:
  truths:
    - "SituacaoReport e @dataclass(frozen=True) — raises FrozenInstanceError em set (precedente LoadReport P1)"
    - "report.build(db, pilares, now, top_k=5) e funcao publica que orquestra: backfill_themes, queries SQL agregadas, e monta SituacaoReport"
    - "situacao.json contem TODAS as 14 chaves do schema D-2a-07/08: status, now, weekday, weekday_pt, window_status, window_message, days_since_last_scrape, last_post, days_since_last_post, pillar_distribution_30d, gaps, top_hooks_30d, audience_themes, top_k_posts"
    - "top_k_posts filtra pilar != 'unknown' e pilar IS NOT NULL, ordenado engagement_rate DESC, len <= K (RZON-05)"
    - "gaps lista apenas pilares com gap_percent < -5, ordenado por |gap_percent| desc, severity calculado (-5..-10=medium, <-10=high)"
    - "0 posts em 30d NAO crasha (Pitfall 2 zero-division guard)"
    - "now no JSON e ISO com offset timezone (nao naive, nao Z-suffix)"
    - "audience_themes len <= 10 (D-2a-06)"
  artifacts:
    - path: "app/analyst/report.py"
      provides: "SituacaoReport frozen dataclass + nested PillarStats/LastPost/TopKPost/GapEntry/HookPattern/ThemeWord dataclasses + build() orchestration"
      min_lines: 180
      exports: ["SituacaoReport", "PillarStats", "LastPost", "TopKPost", "GapEntry", "HookPattern", "ThemeWord", "build"]
  key_links:
    - from: "app/analyst/report.py"
      to: "app/analyst/window.py"
      via: "status_for(now) -> window_status/window_message no SituacaoReport"
      pattern: "from app.analyst.window import status_for"
    - from: "app/analyst/report.py"
      to: "app/analyst/pillars.py"
      via: "load_pilares + backfill_themes antes das agregacoes (D-2a-02)"
      pattern: "from app.analyst.pillars import"
    - from: "app/analyst/report.py"
      to: "app/analyst/themes.py"
      via: "count_audience_themes consome comments 30d (D-2a-06)"
      pattern: "from app.analyst.themes import count_audience_themes"
    - from: "app/analyst/report.py"
      to: "app/repo.py"
      via: "_connect (single source of DB gateway)"
      pattern: "from app.repo import _connect"
    - from: "app/analyst/report.py"
      to: "VIEW post_engagement"
      via: "SELECT direto pra top_k_posts (RZON-05) e last_post — formula D-09 ja calculada"
      pattern: "FROM post_engagement"
---

<objective>
Wave 2: assembly do SituacaoReport. Esta plan e onde tudo se conecta — importa window/pillars/themes (Wave 1) + repo (P1) + executa queries SQL agregadas + monta o dataclass frozen + serializa para JSON. RZON-02 (schema completo) e RZON-05 (top-K) sao fechadas aqui.

Purpose: Single file que define a estrutura completa do `situacao.json` e a logica de assembly. Frozen dataclass garante imutabilidade pos-construcao (precedente LoadReport do P1). Build() recebe `now` injetado (pure-ish — DB e a unica I/O), o que faz testavel sem mock de relogio.

Output: 1 arquivo (~180 linhas). 7 dataclasses aninhadas + 1 funcao publica build(). 5 queries SQL inline + 1 chamada a count_audience_themes.

Wave 3 (Plan 05) consome: build() retorna SituacaoReport; __main__.py serializa via asdict + json.dumps.
</objective>

<execution_context>
@$HOME/.claude/get-shit-done/workflows/execute-plan.md
@$HOME/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/PROJECT.md
@.planning/ROADMAP.md
@.planning/STATE.md
@.planning/phases/02A-estado-situacional-analyst/02A-CONTEXT.md
@.planning/phases/02A-estado-situacional-analyst/02A-RESEARCH.md
@.planning/phases/02A-estado-situacional-analyst/02A-PATTERNS.md
@.planning/phases/02A-estado-situacional-analyst/02a-02-window-themes-PLAN.md
@.planning/phases/02A-estado-situacional-analyst/02a-03-pillars-refusal-PLAN.md
@app/loaders/activity.py
@app/db/schema.sql
@app/repo.py

<interfaces>
Wave 0 (Plan 02a-01) ja criou stubs de test_report.py (~14 tests cobrindo schema, top-K, frozen contract, zero-posts-30d).

Wave 1 entregou (consumidos AQUI):
- `from app.analyst.window import status_for` -> tuple[str, str]
- `from app.analyst.pillars import load_pilares, classify_text, backfill_themes`
- `from app.analyst.themes import count_audience_themes`
- `from app.analyst.stopwords_pt import PT_BR_STOPWORDS` (indireto via themes)

P1 entregou (consumidos AQUI):
- `from app.repo import _connect` (gateway DB)
- VIEW `post_engagement` (D-09 — engagement_rate calculado)
- Tabelas `posts`, `post_metrics`, `comments_received`

Interfaces que ESTE plan cria (consumidas por Plan 05 __main__.py):

```python
# app/analyst/report.py
from dataclasses import dataclass
from pathlib import Path
from datetime import datetime

@dataclass(frozen=True)
class PillarStats:
    count: int
    percent: float
    ideal_percent: float
    gap_percent: float

@dataclass(frozen=True)
class GapEntry:
    pilar: str
    gap_percent: float
    severity: str  # "high" | "medium"

@dataclass(frozen=True)
class LastPost:
    post_id: str
    url: str | None
    posted_at: str
    pilar: str | None
    engagement_rate: float

@dataclass(frozen=True)
class TopKPost:
    post_id: str
    url: str | None
    text: str
    pilar: str
    engagement_rate: float
    reactions: int
    comments: int
    shares: int
    posted_at: str
    hook_first_line: str  # truncated to 200 chars (Discretion)

@dataclass(frozen=True)
class HookPattern:
    hook_pattern: str
    count: int
    avg_engagement: float

@dataclass(frozen=True)
class ThemeWord:
    word: str
    count: int

@dataclass(frozen=True)
class SituacaoReport:
    status: str = "ok"
    now: str = ""  # ISO with offset
    weekday: str = ""  # english
    weekday_pt: str = ""  # portuguese
    window_status: str = ""
    window_message: str = ""
    days_since_last_scrape: int = 0
    last_post: LastPost | None = None
    days_since_last_post: int | None = None
    pillar_distribution_30d: dict[str, PillarStats] = field(default_factory=dict)
    gaps: tuple[GapEntry, ...] = ()
    top_hooks_30d: tuple[HookPattern, ...] = ()
    audience_themes: tuple[ThemeWord, ...] = ()
    top_k_posts: tuple[TopKPost, ...] = ()

def build(
    db_path: Path,
    pilares_path: Path,
    now: datetime,  # tz-aware (America/Sao_Paulo)
    *,
    top_k: int = 5,
) -> SituacaoReport:
    """Orchestrate full report build. Caller (Plan 05) injects `now` tz-aware."""
```
</interfaces>
</context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: SituacaoReport + 6 nested dataclasses (frozen + defaults)</name>
  <files>app/analyst/report.py</files>
  <read_first>
    - app/loaders/activity.py linhas 24-36 (LoadReport frozen dataclass — precedente EXATO)
    - tests/test_loader_activity.py linhas 175-181 (frozen-immutable test pattern)
    - .planning/phases/02A-estado-situacional-analyst/02A-CONTEXT.md (Schema completo de situacao.json — Pattern E linhas 757-805)
    - .planning/phases/02A-estado-situacional-analyst/02A-RESEARCH.md (Pattern 1 linhas 240-269)
    - .planning/phases/02A-estado-situacional-analyst/02A-PATTERNS.md (report.py secao — frozen + nested)
    - tests/analyst/test_report.py (criado em Plan 02a-01 — define contrato frozen + schema fields)
  </read_first>
  <behavior>
    - Test 1 (test_situacao_report_is_frozen_immutable): SituacaoReport() default-construct OK; setattr raises FrozenInstanceError
    - Test 2 (default construction): SituacaoReport() sem args funciona (todos campos com default)
    - Test 3 (schema completeness): asdict(SituacaoReport()).keys() inclui todas 14 chaves do schema
    - Test 4 (nested frozen): PillarStats, LastPost, TopKPost, GapEntry, HookPattern, ThemeWord tambem frozen
    - Edge: tuple[X, ...] usado para collection types (precedente warnings: tuple[str, ...] em LoadReport — frozen-safe, hashable)
  </behavior>
  <action>
    Cria primeira parte de `app/analyst/report.py` — somente as dataclasses (build() vem na Task 2). Estrutura:

    1. Docstring pt-BR (multiline):
       ```
       """SituacaoReport assembly — frozen dataclass + nested DTOs (RZON-02, RZON-05).

       Precedente exato: LoadReport em app/loaders/activity.py:24 (frozen com tuple/dict).
       Schema canonico: 02A-CONTEXT.md (D-2a-07/08) + 02A-RESEARCH.md Pattern E.
       """
       ```
    2. `from __future__ import annotations`
    3. Imports:
       ```
       from dataclasses import dataclass, field
       ```
    4. Define 7 dataclasses em ordem (nested antes de SituacaoReport pra type refs funcionarem com `from __future__ import annotations`):

       ```python
       @dataclass(frozen=True)
       class PillarStats:
           count: int = 0
           percent: float = 0.0
           ideal_percent: float = 0.0
           gap_percent: float = 0.0


       @dataclass(frozen=True)
       class GapEntry:
           pilar: str = ""
           gap_percent: float = 0.0
           severity: str = "medium"  # "high" | "medium"


       @dataclass(frozen=True)
       class LastPost:
           post_id: str = ""
           url: str | None = None
           posted_at: str = ""
           pilar: str | None = None
           engagement_rate: float = 0.0


       @dataclass(frozen=True)
       class TopKPost:
           post_id: str = ""
           url: str | None = None
           text: str = ""
           pilar: str = ""
           engagement_rate: float = 0.0
           reactions: int = 0
           comments: int = 0
           shares: int = 0
           posted_at: str = ""
           hook_first_line: str = ""  # truncated to <= 200 chars (D-2a Discretion v1)


       @dataclass(frozen=True)
       class HookPattern:
           hook_pattern: str = ""
           count: int = 0
           avg_engagement: float = 0.0


       @dataclass(frozen=True)
       class ThemeWord:
           word: str = ""
           count: int = 0


       @dataclass(frozen=True)
       class SituacaoReport:
           status: str = "ok"
           now: str = ""  # ISO 8601 com offset (NUNCA naive, NUNCA Z-suffix sem +00:00)
           weekday: str = ""  # english lowercase: monday|tuesday|...
           weekday_pt: str = ""  # pt: segunda|terca|quarta|quinta|sexta|sabado|domingo
           window_status: str = ""
           window_message: str = ""
           days_since_last_scrape: int = 0
           last_post: LastPost | None = None
           days_since_last_post: int | None = None
           pillar_distribution_30d: dict[str, PillarStats] = field(default_factory=dict)
           gaps: tuple[GapEntry, ...] = ()
           top_hooks_30d: tuple[HookPattern, ...] = ()
           audience_themes: tuple[ThemeWord, ...] = ()
           top_k_posts: tuple[TopKPost, ...] = ()
       ```

    NOTAS de design:
    - Cada classe `frozen=True` (precedente LoadReport)
    - Defaults em TODOS os campos (permite `SituacaoReport()` zero-args pra refused state OU testing)
    - `tuple[X, ...]` para lists (precedente: `warnings: tuple[str, ...]` em LoadReport — frozen-safe + hashable)
    - `dict[str, PillarStats]` para distribution (chaves dinamicas por pilar — dict aceitavel quando keys variam)
    - `pilar: str | None` em LastPost porque post pode existir antes de backfill (NULL theme); em TopKPost e `str` puro porque filtramos `theme != 'unknown' AND theme IS NOT NULL` no SQL
    - `gap_percent` em PillarStats e GapEntry e `float` (calculo derivado), nao `int`
    - PT-BR comments sem travessao

    Boundary D-04: zero imports alem de `dataclasses` neste task. Sem `app.repo`, sem `sqlite3`. Pure data definition.
  </action>
  <verify>
    <automated>python -c "import dataclasses; from app.analyst.report import SituacaoReport, PillarStats, LastPost, TopKPost, GapEntry, HookPattern, ThemeWord; r = SituacaoReport(); assert dataclasses.is_dataclass(r); fields = {f.name for f in dataclasses.fields(r)}; expected = {'status','now','weekday','weekday_pt','window_status','window_message','days_since_last_scrape','last_post','days_since_last_post','pillar_distribution_30d','gaps','top_hooks_30d','audience_themes','top_k_posts'}; assert fields == expected, f'mismatch: {fields ^ expected}'; print('OK')"</automated>
  </verify>
  <acceptance_criteria>
    - File `app/analyst/report.py` existe
    - 7 dataclasses definidas: SituacaoReport, PillarStats, GapEntry, LastPost, TopKPost, HookPattern, ThemeWord
    - Cada classe e @dataclass(frozen=True): `python -c "from app.analyst.report import SituacaoReport, PillarStats, GapEntry, LastPost, TopKPost, HookPattern, ThemeWord; import dataclasses; [setattr(SituacaoReport(), 'status', 'x')]" 2>&1 | grep -q "FrozenInstanceError"` exit 0
    - SituacaoReport default-construct funciona: `python -c "from app.analyst.report import SituacaoReport; r = SituacaoReport(); print(r.status)"` imprime "ok"
    - Schema completeness (verify command acima): exit 0 e imprime "OK"
    - SituacaoReport tem 14 campos EXATOS conforme schema D-2a-07/08
    - tuple usado para collections (verify): `grep -E 'tuple\[' app/analyst/report.py | wc -l` retorna `>=4` (gaps, top_hooks_30d, audience_themes, top_k_posts)
    - `field(default_factory=dict)` usado para `pillar_distribution_30d` (mutable default seguro)
    - Modulo importavel sem erro
    - PT-BR sem travessao: `grep -F '—' app/analyst/report.py | wc -l` retorna `0`
  </acceptance_criteria>
  <done>
    Estrutura de dados pronta. Task 2 implementa build() que popula essas dataclasses.
  </done>
</task>

<task type="auto" tdd="true">
  <name>Task 2: report.build() — assembly orchestration + 5 queries SQL + audience themes</name>
  <files>app/analyst/report.py</files>
  <read_first>
    - app/analyst/report.py (criado em Task 1 — extender com build())
    - .planning/phases/02A-estado-situacional-analyst/02A-RESEARCH.md (Queries 1-4 linhas 491-553 — SQL canonico)
    - .planning/phases/02A-estado-situacional-analyst/02A-RESEARCH.md (Pitfall 2 zero-posts-30d, Pitfall 9 hook pattern lexical, Pitfall 7 timestamp)
    - .planning/phases/02A-estado-situacional-analyst/02A-CONTEXT.md (D-2a Discretion: severity threshold -5..-10=medium, <-10=high)
    - .planning/phases/02A-estado-situacional-analyst/02A-RESEARCH.md (Open Question 3 — RECOMENDACAO: filtrar por posted_at do post nao do comment; manter consistencia com Query 4)
    - app/repo.py (_connect + try/finally pattern)
    - app/db/schema.sql (VIEW post_engagement shape + colunas posts/comments_received)
    - app/analyst/window.py (criado em Plan 02 — status_for)
    - app/analyst/pillars.py (criado em Plan 03 — load_pilares, backfill_themes)
    - app/analyst/themes.py (criado em Plan 02 — count_audience_themes)
    - tests/analyst/test_report.py (criado em Plan 02a-01 — contrato)
  </read_first>
  <behavior>
    - Test 1 (test_situacao_schema_has_all_required_fields): build(populated_db, ...) retorna dataclass com todas 14 chaves
    - Test 2 (test_pillar_distribution_30d_has_all_four_pilares_plus_unknown): keys == {automacao, bi_dados, carreira, tendencias, unknown}
    - Test 3 (test_pillar_distribution_30d_entries_have_count_percent_ideal_gap): cada entry com 4 campos
    - Test 4 (test_gaps_filters_only_negative_below_minus_5): gaps list contem apenas pilares com gap_percent < -5
    - Test 5 (test_top_k_excludes_unknown): nenhum item com pilar == 'unknown' ou None
    - Test 6 (test_top_k_ordered_desc_by_engagement_rate): engagement_rate descrescente
    - Test 7 (test_top_k_respects_K_parameter): build(top_k=3) -> len <= 3
    - Test 8 (test_top_k_hook_first_line_truncated): cada hook_first_line len <= 200
    - Test 9 (test_zero_posts_30d_does_not_raise): seed 1 post com posted_at > 30d -> build sem crash; pillar_distribution_30d[<pilar>]['percent'] == 0.0
    - Test 10 (test_audience_themes_returns_list_of_word_count_dicts): cada item ThemeWord(word, count)
    - Test 11 (test_audience_themes_limited_to_10): len <= 10
    - Test 12 (test_now_iso_includes_timezone): result.now contem '+' ou '-' (offset)
    - Test 13 (test_weekday_pt_is_portuguese): weekday_pt in {segunda..domingo}
  </behavior>
  <action>
    Adiciona a `app/analyst/report.py` (apos as dataclasses da Task 1):

    1. Imports adicionais no topo (depois de `from __future__ import annotations`):
       ```python
       from datetime import datetime
       from pathlib import Path

       from app.analyst.pillars import backfill_themes, load_pilares
       from app.analyst.themes import count_audience_themes
       from app.analyst.window import status_for
       from app.repo import _connect
       ```

    2. Constantes module-level (apos as dataclasses):
       ```python
       _WEEKDAY_PT = (
           "segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo"
       )  # ordem: Mon=0..Sun=6 (datetime.weekday() convention)

       _HOOK_FIRST_LINE_MAX = 200  # D-2a Discretion: truncate (Pitfall 9 v1 simplification)

       _SEVERITY_HIGH_THRESHOLD = -10.0  # gap_percent < -10 -> "high"
       _SEVERITY_MEDIUM_THRESHOLD = -5.0  # -10 <= gap_percent < -5 -> "medium"; >= -5 -> excluido de gaps
       ```

    3. Funcao privada `_severity_for_gap(gap_percent: float) -> str`:
       ```python
       def _severity_for_gap(gap_percent: float) -> str:
           """Discretion: < -10 = high, [-10, -5) = medium. Caller filtra >= -5 antes."""
           if gap_percent < _SEVERITY_HIGH_THRESHOLD:
               return "high"
           return "medium"
       ```

    4. Funcao publica `build(db_path: Path, pilares_path: Path, now: datetime, *, top_k: int = 5) -> SituacaoReport`:

       Docstring:
       ```python
       """Build SituacaoReport completo (RZON-01/02/05).

       Orquestra:
         1. Load pilares (D-2a-03) + backfill themes onde NULL (D-2a-02)
         2. Query last_post + days_since_last_post (Query 1)
         3. Query pillar_distribution_30d (Query 2) com guard zero-posts (Pitfall 2)
         4. Compute gaps (D-2a-07): filtra < -5, severity (Discretion)
         5. Query top_k_posts excluindo unknown (Query 3, RZON-05)
         6. Query top_hooks_30d (lexical first-line, Pitfall 9 v1)
         7. Query comments 30d + count_audience_themes (Query 4, D-2a-06)
         8. status_for(now) -> window_status + window_message (RZON-03)
         9. days_since_last_scrape (julianday)

       Caller injeta `now` tz-aware (America/Sao_Paulo).
       """
       ```

       Implementacao (~120 linhas):

       ```python
       # Step 0: backfill themes (mutates DB; idempotent — UPDATE WHERE theme IS NULL)
       pilares = load_pilares(pilares_path)
       conn = _connect(db_path)
       try:
           backfill_themes(conn, pilares)
           # backfill_themes commits internamente

           # Step 1: days_since_last_scrape (single SQL; Pitfall 8 — julianday safe)
           row = conn.execute(
               "SELECT CAST(julianday('now') - julianday(MAX(scraped_at)) AS INTEGER) "
               "FROM posts"
           ).fetchone()
           days_since_last_scrape = int(row[0] or 0)

           # Step 2: last_post + days_since_last_post (Query 1)
           last_post_row = conn.execute(
               """
               SELECT pe.post_id, pe.posted_at, pe.theme AS pilar,
                      pe.engagement_rate, p.url,
                      CAST(julianday('now') - julianday(pe.posted_at) AS INTEGER) AS days
               FROM post_engagement pe
               JOIN posts p ON p.post_id = pe.post_id
               ORDER BY pe.posted_at DESC LIMIT 1
               """
           ).fetchone()
           if last_post_row is not None:
               last_post = LastPost(
                   post_id=last_post_row["post_id"],
                   url=last_post_row["url"],
                   posted_at=last_post_row["posted_at"],
                   pilar=last_post_row["pilar"],
                   engagement_rate=float(last_post_row["engagement_rate"] or 0.0),
               )
               days_since_last_post = int(last_post_row["days"] or 0)
           else:
               last_post = None
               days_since_last_post = None

           # Step 3: pillar_distribution_30d (Query 2) + Pitfall 2 zero-div guard
           dist_rows = conn.execute(
               """
               SELECT COALESCE(theme, 'unknown') AS pilar, COUNT(*) AS count
               FROM posts
               WHERE julianday('now') - julianday(posted_at) <= 30
               GROUP BY COALESCE(theme, 'unknown')
               """
           ).fetchall()
           counts_by_pilar = {r["pilar"]: r["count"] for r in dist_rows}
           total_30d = sum(counts_by_pilar.values())
           # GARANTIR todas as 4 chaves + unknown mesmo com 0 count (D-2a-07)
           all_pilares = list(pilares.keys()) + ["unknown"]
           pillar_distribution: dict[str, PillarStats] = {}
           for p in all_pilares:
               count = counts_by_pilar.get(p, 0)
               percent = round((count / total_30d) * 100, 1) if total_30d > 0 else 0.0
               ideal = float(pilares[p]["ideal_percent"]) if p in pilares else 0.0
               gap = round(percent - ideal, 1)
               pillar_distribution[p] = PillarStats(
                   count=count, percent=percent, ideal_percent=ideal, gap_percent=gap,
               )

           # Step 4: gaps — filtra gap_percent < -5, ordena por |gap| desc (D-2a-07 + Discretion)
           gap_entries = [
               GapEntry(pilar=p, gap_percent=stats.gap_percent,
                        severity=_severity_for_gap(stats.gap_percent))
               for p, stats in pillar_distribution.items()
               if stats.gap_percent < _SEVERITY_MEDIUM_THRESHOLD
           ]
           gap_entries.sort(key=lambda g: abs(g.gap_percent), reverse=True)

           # Step 5: top_k_posts excluindo unknown (Query 3, RZON-05)
           top_rows = conn.execute(
               """
               SELECT pe.post_id, p.url, pe.text, pe.theme AS pilar,
                      pe.engagement_rate, pe.reactions, pe.comments, pe.shares,
                      pe.posted_at
               FROM post_engagement pe
               JOIN posts p ON p.post_id = pe.post_id
               WHERE pe.theme IS NOT NULL AND pe.theme != 'unknown'
               ORDER BY pe.engagement_rate DESC
               LIMIT ?
               """,
               (top_k,),
           ).fetchall()
           top_k_posts = tuple(
               TopKPost(
                   post_id=r["post_id"],
                   url=r["url"],
                   text=r["text"],
                   pilar=r["pilar"],
                   engagement_rate=float(r["engagement_rate"] or 0.0),
                   reactions=int(r["reactions"] or 0),
                   comments=int(r["comments"] or 0),
                   shares=int(r["shares"] or 0),
                   posted_at=r["posted_at"],
                   hook_first_line=(r["text"].split("\n", 1)[0])[:_HOOK_FIRST_LINE_MAX],
               )
               for r in top_rows
           )

           # Step 6: top_hooks_30d (Pitfall 9 v1 — lexical first-line grouping)
           hook_rows = conn.execute(
               """
               SELECT pe.text, pe.engagement_rate
               FROM post_engagement pe
               JOIN posts p ON p.post_id = pe.post_id
               WHERE julianday('now') - julianday(pe.posted_at) <= 30
               """
           ).fetchall()
           hook_buckets: dict[str, list[float]] = {}
           for r in hook_rows:
               first_line = (r["text"].split("\n", 1)[0])[:_HOOK_FIRST_LINE_MAX]
               hook_buckets.setdefault(first_line, []).append(
                   float(r["engagement_rate"] or 0.0)
               )
           top_hooks_30d = tuple(
               HookPattern(
                   hook_pattern=hook,
                   count=len(eng_list),
                   avg_engagement=round(sum(eng_list) / len(eng_list), 4),
               )
               for hook, eng_list in sorted(
                   hook_buckets.items(),
                   key=lambda kv: (-len(kv[1]), -(sum(kv[1]) / len(kv[1]))),
               )
           )

           # Step 7: audience_themes — comments 30d (Query 4, D-2a-06)
           # Open Question 3: filtra por posts.posted_at <= 30d (post age), nao comment age — RESEARCH recomenda comment age, MAS schema padrao do P1 nao garante comments.posted_at. Usar post.posted_at e robusto e ja documentado em Query 4
           comment_rows = conn.execute(
               """
               SELECT cr.text
               FROM comments_received cr
               JOIN posts p ON p.post_id = cr.post_id
               WHERE julianday('now') - julianday(p.posted_at) <= 30
               """
           ).fetchall()
           theme_dicts = count_audience_themes((r["text"] for r in comment_rows), top_k=10)
           audience_themes = tuple(
               ThemeWord(word=t["word"], count=t["count"]) for t in theme_dicts
           )
       finally:
           conn.close()

       # Step 8: window_status (RZON-03) via injected `now`
       window_status, window_message = status_for(now)

       # Step 9: weekday strings
       weekday_idx = now.weekday()  # 0=Mon..6=Sun
       weekday_en = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")[weekday_idx]
       weekday_pt = _WEEKDAY_PT[weekday_idx]

       return SituacaoReport(
           status="ok",
           now=now.isoformat(),  # ja TZ-aware -> contem offset (RZON-02 conform)
           weekday=weekday_en,
           weekday_pt=weekday_pt,
           window_status=window_status,
           window_message=window_message,
           days_since_last_scrape=days_since_last_scrape,
           last_post=last_post,
           days_since_last_post=days_since_last_post,
           pillar_distribution_30d=pillar_distribution,
           gaps=tuple(gap_entries),
           top_hooks_30d=top_hooks_30d,
           audience_themes=audience_themes,
           top_k_posts=top_k_posts,
       )
       ```

    Boundary D-04: zero import de playwright/scrapers. _connect importado de app.repo (gateway). DB ops via single connection com try/finally (precedente app/repo.py:158-183).

    Boundary T-2a: TODAS as queries usam string literais sem interpolation; APENAS o LIMIT do top_k usa `?` parametrizado.

    Boundary CLAUDE.md: PT-BR sem travessao em docstrings e comments.

    Boundary Pitfall 2: `total_30d > 0 else 0.0` guard explicit.
  </action>
  <verify>
    <automated>python -m pytest tests/analyst/test_report.py -x -q</automated>
  </verify>
  <acceptance_criteria>
    - `build` exportado: `python -c "from app.analyst.report import build; print('OK')"` imprime "OK"
    - build importa todas as dependencias: `grep -E "from app.analyst.(window|pillars|themes)" app/analyst/report.py | wc -l` retorna `3`
    - build importa _connect: `grep "from app.repo import _connect" app/analyst/report.py | wc -l` retorna `1`
    - Pitfall 2 guard explicit: `grep "total_30d > 0" app/analyst/report.py | wc -l` retorna `>=1`
    - RZON-05 filter explicit: `grep "theme != 'unknown'" app/analyst/report.py | wc -l` retorna `>=1` (Query 3 exclude unknown)
    - top_k usa parametro: `grep "LIMIT ?" app/analyst/report.py | wc -l` retorna `>=1`
    - julianday usado para date arithmetic: `grep "julianday" app/analyst/report.py | wc -l` retorna `>=3` (last_post days, distribution 30d, audience_themes 30d)
    - Hook truncation: `grep "_HOOK_FIRST_LINE_MAX" app/analyst/report.py | wc -l` retorna `>=2` (constante + uso pelo menos)
    - PT-BR weekdays tuple existe: `grep "_WEEKDAY_PT" app/analyst/report.py | wc -l` retorna `>=2`
    - try/finally pattern para conn: `grep -E "(try:|finally:|conn.close)" app/analyst/report.py | wc -l` retorna `>=3`
    - `pytest tests/analyst/test_report.py -x -q` retorna exit 0 com TODOS tests PASSED (~14 tests)
    - Zero f-string SQL: `grep -E 'f"(SELECT|UPDATE|INSERT)' app/analyst/report.py | wc -l` retorna `0`
    - PT-BR sem travessao: `grep -F '—' app/analyst/report.py | wc -l` retorna `0`
    - Suite zero regressao: `python -m pytest -m "not live" -x -q` exit 0
  </acceptance_criteria>
  <done>
    Plan 04 completo. build() retorna SituacaoReport totalmente populado em <500ms tipico. Wave 3 Plan 05 podera invocar build() pelo CLI e serializar via asdict + json.dumps.
  </done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| pillars.yaml -> report.build (via load_pilares) | Plan 02a-03 ja mitigou (yaml.safe_load + schema validation) |
| SQLite DB -> report (5 SELECT queries) | Read-only nas queries de report; backfill_themes faz UPDATE com WHERE theme IS NULL (mitigated em Plan 02a-03) |
| now: datetime injectado -> report.build | Caller (Plan 05) garante tz-aware via ZoneInfo. Nao confio em datetime.now() interno |

## STRIDE Threat Register

| Threat ID | Category | Component | Disposition | Mitigation Plan |
|-----------|----------|-----------|-------------|-----------------|
| T-2a-07 | Tampering | SQL injection via top_k arg | mitigate | `top_k` passado como parametro `?` (sqlite3 binding) — nunca f-string. Acceptance criteria verifica via grep |
| T-2a-08 | DoS | comments table com milhoes de rows + 30d janela | accept | Single-user CLI offline. P1 enforce MAX_TEXT_LENGTH=6000 por comment. Total memory bound: 30d * ~100 comments/post * 50 posts = 5MB texto. Trivial em RAM |
| T-2a-09 | Information disclosure | top_k_posts.text inclui texto bruto de posts | accept | Posts ja sao publicos (LinkedIn feed do dono). situacao.json nao sai de `data/` local. P2b consume |
</threat_model>

<verification>
1. `python -m pytest tests/analyst/test_report.py -x -q` -> all stubs PASSED (~14 tests)
2. `python -c "from dataclasses import asdict; from app.analyst.report import SituacaoReport; r = SituacaoReport(); d = asdict(r); assert len(d) == 14; print('OK')"` -> "OK"
3. Frozen contract: `python -c "from app.analyst.report import SituacaoReport; r = SituacaoReport(); r.status = 'x'" 2>&1 | grep FrozenInstanceError` -> match
4. SQL safety: `grep -E 'f"(SELECT|UPDATE|INSERT|DELETE)' app/analyst/report.py` retorna ZERO matches
5. D-04 boundary: `grep -E '(import playwright|from playwright|app.scrapers.[^a])' app/analyst/report.py` retorna ZERO matches
6. PT-BR rule: `grep -F '—' app/analyst/report.py` retorna ZERO matches
7. Full suite zero regressao: `python -m pytest -m "not live" -x -q` -> green (P1 + Wave 0/1 + Plan 04)
</verification>

<success_criteria>
- [ ] `app/analyst/report.py` existe com 7 dataclasses frozen + build()
- [ ] RZON-02 verificada: situacao.json contem todas 14 chaves do schema
- [ ] RZON-05 verificada: top_k_posts filtra theme != 'unknown' AND IS NOT NULL, ordenado engagement_rate DESC
- [ ] D-2a-07 verificada: pillar_distribution_30d tem 5 chaves (4 pilares + unknown) com {count, percent, ideal_percent, gap_percent}
- [ ] D-2a-08 verificada: top_k respeitavel via parametro
- [ ] Pitfall 2 (zero-posts-30d) testado: test_zero_posts_30d_does_not_raise PASSED
- [ ] Pitfall 9 (lexical hook v1) implementado: hook_first_line truncated em 200 chars
- [ ] Frozen contract herdado de LoadReport: setattr raises FrozenInstanceError
- [ ] T-2a-07 mitigation: top_k via parametrized query (?) nao f-string
- [ ] D-04 boundary preservada
- [ ] PT-BR sem travessao
- [ ] Suite full sem regressao: pytest -m "not live" -x -q green
</success_criteria>

<output>
After completion, create `.planning/phases/02A-estado-situacional-analyst/02a-04-SUMMARY.md`. Inclui:
- requirements-completed: [RZON-02, RZON-05]
- patterns-established: [nested-frozen-dataclasses-for-json-shape, sql-aggregations-over-python-loops, weekday-portuguese-tuple-constant, severity-thresholds-as-named-constants, hook-lexical-grouping-v1-deferred-to-p3]
- key-decisions:
  * "Audience themes filtra por p.posted_at (post age) nao cr.posted_at (comment age) — Open Question 3 resolvida pelo schema P1 (comments.posted_at pode ser NULL)"
  * "Hook pattern grouping lexical (first-line truncated) — Pitfall 9 v1 simplification; P3 calibra com analytics"
  * "Severity threshold constants module-level: _SEVERITY_HIGH_THRESHOLD = -10, _SEVERITY_MEDIUM_THRESHOLD = -5 — Discretion explicit no codigo"
  * "Backfill_themes corre como Step 0 de build — garante que classify_text foi aplicado antes das queries de distribution/top-K"
</output>
