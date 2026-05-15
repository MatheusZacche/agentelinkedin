---
phase: 1
plan: 02
type: execute
wave: 0
depends_on: [01]
files_modified:
  - app/db/schema.sql
  - app/repo.py
  - tests/test_view_post_engagement.py
  - tests/test_repo_smoke.py
autonomous: true
requirements: [METRICS-03]
tags: [sqlite, view, engagement, repo, sql]
must_haves:
  truths:
    - "VIEW `post_engagement` retorna engagement_rate calculado pela formula D-09 sobre snapshot mais recente"
    - "VIEW filtra apenas snapshot mais recente por post (window function ROW_NUMBER OVER PARTITION BY)"
    - "`record_metrics` em `app/repo.py` foi DELETADO (nenhum caller in-tree; dedupe + snapshot vivem em `record_metric_snapshot` per D-11)"
    - "`record_metric_snapshot(post_id, ..., dedupe_window_hours=24)` em `app/repo.py` e o UNICO entry-point para snapshot de metrics, com dedupe semantico embutido (D-11)"
    - "`insert_comment` existe em `app/repo.py` usando `INSERT OR IGNORE` para idempotencia (D-12)"
  artifacts:
    - path: "app/db/schema.sql"
      provides: "VIEW post_engagement + idx_post_metrics_post_captured"
      contains: "CREATE VIEW IF NOT EXISTS post_engagement"
    - path: "app/repo.py"
      provides: "insert_comment + record_metric_snapshot (D-11 dedupe builtin); record_metrics removido"
      contains: "def insert_comment"
    - path: "tests/test_view_post_engagement.py"
      provides: "validacao METRICS-03 — formula correta + snapshot mais recente"
      min_lines: 60
  key_links:
    - from: "tests/test_view_post_engagement.py"
      to: "app/db/schema.sql"
      via: "fresh_db fixture aplica schema.sql; teste consulta VIEW"
      pattern: "post_engagement"
    - from: "app/repo.py::insert_comment"
      to: "comments_received table"
      via: "INSERT OR IGNORE INTO comments_received"
      pattern: "INSERT OR IGNORE INTO comments_received"
    - from: "app/loaders/activity.py (Wave 3)"
      to: "app/repo.py::record_metric_snapshot"
      via: "loader delega snapshot+dedupe ao repo (D-11 enforcado no choke-point)"
      pattern: "repo.record_metric_snapshot"
---

<objective>
Aplicar as decisoes D-09 (engagement_rate como VIEW SQL ao inves de coluna Python), D-11 (dedupe semantico no choke-point do repo), e D-12 (`insert_comment` idempotente) no schema e gateway. Adiciona index `idx_post_metrics_post_captured` para suportar a window function eficientemente. Cria teste cobrindo METRICS-03 (formula + latest-snapshot).

Purpose: D-09 tira pesos arbitrarios do Python e coloca em SQL visivel/calibravel; P6 troca uma linha de SQL ao inves de refazer codigo. D-11 fica DENTRO do repo (choke-point) para que qualquer caller futuro (loader, scripts, P2a) herde a regra sem chance de bypass — `record_metrics` antigo (sem dedupe) e DELETADO para eliminar surface area de violacao. D-12 adiciona o entry-point que o loader (Wave 3) chamara.

Output: schema.sql com VIEW + index; repo.py com insert_comment + record_metric_snapshot (dedupe builtin) e SEM o antigo record_metrics; teste validando VIEW.
</objective>

<execution_context>
@$HOME/.claude/get-shit-done/workflows/execute-plan.md
@$HOME/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/PROJECT.md
@.planning/phases/01-coleta-funcional/01-CONTEXT.md
@.planning/phases/01-coleta-funcional/01-RESEARCH.md
@.planning/phases/01-coleta-funcional/01-PATTERNS.md
@app/db/schema.sql
@app/repo.py

<interfaces>
<!-- Pattern to ADD: VIEW post_engagement (PATTERNS.md lines 284-308, derived from D-09 + RESEARCH.md Pattern 2) -->

```sql
CREATE VIEW IF NOT EXISTS post_engagement AS
WITH latest AS (
    SELECT
        post_id, reactions, comments, shares, impressions, captured_at,
        ROW_NUMBER() OVER (PARTITION BY post_id ORDER BY captured_at DESC) AS rn
    FROM post_metrics
)
SELECT
    p.post_id, p.posted_at, p.text, p.media_type, p.theme, p.hook_pattern,
    l.reactions, l.comments, l.shares, l.impressions,
    l.captured_at AS metrics_captured_at,
    CAST(l.reactions + 5 * l.comments + 10 * l.shares AS REAL)
        / NULLIF(MAX(COALESCE(l.impressions, 0), 100), 0) AS engagement_rate
FROM posts p
JOIN latest l ON l.post_id = p.post_id AND l.rn = 1;
```

<!-- Pattern to ADD: insert_comment (PATTERNS.md lines 340-365, mirrors upsert_post shape) -->

```python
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
    """Returns True if inserted, False if duplicate (PK collision)."""
    ...
```

<!-- Pattern to ADD: record_metric_snapshot (D-11 dedupe builtin — choke-point) -->

```python
def record_metric_snapshot(
    post_id: str,
    *,
    reactions: int | None,
    comments: int | None,
    shares: int | None,
    impressions: int | None,
    dedupe_window_hours: int = 24,
    db_path: Path = DEFAULT_DB_PATH,
) -> str:
    """D-11: dedupe semantico no choke-point.

    Retorna 'appended' se INSERT feito; 'skipped' se ultimo snapshot dentro
    de dedupe_window_hours tem mesmos (reactions, comments, shares, impressions).
    """
    ...
```

<!-- Pattern to REMOVE: record_metrics (antigo, sem dedupe, sem callers) -->
<!-- Razao da DELECAO: (a) nao tem chamadores in-tree atualmente (grep confirmou); -->
<!-- (b) manter como wrapper convida bypass acidental do D-11 em P2a/scripts futuros; -->
<!-- (c) `record_metric_snapshot` substitui com superset de comportamento. -->
</interfaces>
</context>

<tasks>

<task type="auto" tdd="false">
  <name>Task 1: Adicionar VIEW post_engagement + index em app/db/schema.sql</name>
  <files>app/db/schema.sql</files>
  <read_first>
    - app/db/schema.sql (linhas 22-32 — tabela post_metrics + linha 86 idx_metrics_captured existente)
    - .planning/phases/01-coleta-funcional/01-PATTERNS.md (lines 284-308 — VIEW pattern exato)
    - .planning/phases/01-coleta-funcional/01-RESEARCH.md (lines 264-308 — Pattern 2 + notas sobre MAX scalar, NULLIF, CAST)
    - .planning/phases/01-coleta-funcional/01-CONTEXT.md (D-09 area 4 — rationale)
  </read_first>
  <action>
    Em `app/db/schema.sql`, APOS a definicao de `idx_drafts_status` (linha 87), ADICIONAR:
    1. Comentario de bloco explicando D-09 (formula calibravel em P6 editando uma linha)
    2. `CREATE INDEX IF NOT EXISTS idx_post_metrics_post_captured ON post_metrics(post_id, captured_at DESC);` — necessario para a window function rodar como single index scan
    3. `CREATE VIEW IF NOT EXISTS post_engagement AS ...` com a query exata mostrada em `<interfaces>` (WITH latest CTE + ROW_NUMBER() OVER + JOIN posts).
    - Formula: `CAST(l.reactions + 5 * l.comments + 10 * l.shares AS REAL) / NULLIF(MAX(COALESCE(l.impressions, 0), 100), 0)`
    - `MAX` aqui e a forma SCALAR (varias args), nao a aggregate. Retorna o maior entre `COALESCE(impressions, 0)` e `100`.
    - `CAST(... AS REAL)` evita INTEGER division.
    NAO mexer em outras tabelas. Manter ordem de declaracao (CREATE TABLE/INDEX antes de CREATE VIEW). Idempotencia via `IF NOT EXISTS`.
  </action>
  <acceptance_criteria>
    - `grep -c "CREATE VIEW IF NOT EXISTS post_engagement" app/db/schema.sql` retorna 1
    - `grep -c "idx_post_metrics_post_captured" app/db/schema.sql` retorna 1
    - `grep -c "ROW_NUMBER() OVER" app/db/schema.sql` retorna 1
    - `grep -c "CAST(l.reactions + 5 \* l.comments + 10 \* l.shares AS REAL)" app/db/schema.sql` retorna 1
    - Rodar `python -c "import sqlite3,pathlib; conn=sqlite3.connect(':memory:'); conn.executescript(pathlib.Path('app/db/schema.sql').read_text(encoding='utf-8')); print('OK')"` exits 0 (schema aplica sem erro)
  </acceptance_criteria>
  <verify>
    <automated>python -c "import sqlite3,pathlib; conn=sqlite3.connect(':memory:'); conn.executescript(pathlib.Path('app/db/schema.sql').read_text(encoding='utf-8')); rows=conn.execute(\"SELECT name FROM sqlite_master WHERE type='view' AND name='post_engagement'\").fetchall(); assert len(rows)==1; print('OK')"</automated>
  </verify>
  <done>VIEW e index existem no schema; idempotente; aplica em DB vazio sem erro.</done>
</task>

<task type="auto" tdd="false">
  <name>Task 2: DELETAR record_metrics + ADICIONAR record_metric_snapshot (D-11 builtin) + insert_comment em app/repo.py</name>
  <files>app/repo.py</files>
  <read_first>
    - app/repo.py (arquivo completo — especialmente linhas 37-68 upsert_post como template, linhas 139-163 record_metrics atual A REMOVER)
    - .planning/phases/01-coleta-funcional/01-PATTERNS.md (lines 314-388 — pattern para insert_comment)
    - .planning/phases/01-coleta-funcional/01-RESEARCH.md (lines 385-386 — anti-pattern "INSERT OR REPLACE em post_metrics"; lines 481-501 Pitfall 3 — dedupe atomico SELECT+INSERT na mesma conn)
    - .planning/phases/01-coleta-funcional/01-CONTEXT.md (D-09 + D-11 + D-12 rationale)
  </read_first>
  <action>
    Em `app/repo.py`:

    A) **DELETAR** `record_metrics` (linhas 139-163 inteiras, incluindo a docstring e o bloco `def record_metrics(...): ...`).
    - Razao: nao ha chamadores in-tree (`grep -rn "record_metrics" app/ scripts/ tests/` mostra apenas a definicao e zero call sites depois do refactor desta phase). Manter como wrapper invitaria callers futuros (P2a, scripts) a bypassar o dedupe D-11. Deletar elimina a surface area.

    B) **ADICIONAR**, no mesmo bloco `# === Metrics ===` onde estava `record_metrics`, a nova funcao `record_metric_snapshot` (choke-point com dedupe D-11 builtin):
    ```python
    def record_metric_snapshot(
        post_id: str,
        *,
        reactions: int | None,
        comments: int | None,
        shares: int | None,
        impressions: int | None,
        dedupe_window_hours: int = 24,
        db_path: Path = DEFAULT_DB_PATH,
    ) -> str:
        """D-11: snapshot append-or-skip com dedupe semantico no choke-point.

        Retorna 'appended' (INSERT feito) ou 'skipped' (ultimo snapshot dentro
        de dedupe_window_hours tem (reactions, comments, shares, impressions)
        identicos). UNICO entry-point para gravar post_metrics — record_metrics
        antigo (sem dedupe) foi removido para forcar callers a passarem por aqui.
        """
        from datetime import datetime, timedelta, timezone
        conn = _connect(db_path)
        try:
            row = conn.execute(
                "SELECT reactions, comments, shares, impressions, captured_at "
                "FROM post_metrics WHERE post_id = ? "
                "ORDER BY captured_at DESC LIMIT 1",
                (post_id,),
            ).fetchone()
            vals = (reactions, comments, shares, impressions)
            if row is not None:
                prev = (row["reactions"], row["comments"], row["shares"], row["impressions"])
                # Parse captured_at (handle 'Z' suffix)
                ca = row["captured_at"]
                if ca.endswith("Z"):
                    ca = ca[:-1] + "+00:00"
                cutoff = datetime.now(timezone.utc) - timedelta(hours=dedupe_window_hours)
                if datetime.fromisoformat(ca) >= cutoff and prev == vals:
                    return "skipped"
            conn.execute(
                "INSERT INTO post_metrics (post_id, captured_at, reactions, comments, shares, impressions) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (post_id, _now_iso(), reactions, comments, shares, impressions),
            )
            conn.commit()
            return "appended"
        finally:
            conn.close()
    ```
    - SELECT + INSERT na MESMA `conn` (Pitfall 3 — transacao implicita do sqlite3).
    - Parametrized SQL apenas (T-01).
    - `engagement_rate` NAO e mais coluna populada (D-09); VIEW computa.

    C) **ADICIONAR** no final do arquivo (apos `record_metric_snapshot`) o bloco `# === Comments ===` mais a funcao `insert_comment`:
    ```python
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
        """D-12: idempotent via INSERT OR IGNORE on comment_id PK. Returns True if inserted, False if duplicate."""
        conn = _connect(db_path)
        try:
            cur = conn.execute(
                "INSERT OR IGNORE INTO comments_received "
                "(comment_id, post_id, author, text, posted_at, reactions, is_reply) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (comment_id, post_id, author, text, posted_at, reactions, is_reply),
            )
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()
    ```
    - Parametrized SQL apenas (T-01: no f-string).
    - `is_reply` default `0` (D-07 — v1 nao suporta replies; loader sempre passa 0).
    - Returns `bool` para o loader poder contabilizar `comments_inserted` vs `comments_skipped_duplicate`.

    D) Garantir que `tests/test_repo_smoke.py` nao tem mais references a `record_metrics` (substituir por `record_metric_snapshot` OU remover o teste especifico se nao adicionar valor com a nova API — preferir manter atualizado).
  </action>
  <acceptance_criteria>
    - `grep -c "def record_metrics(" app/repo.py` retorna 0 (funcao deletada)
    - `grep -c "INSERT OR REPLACE INTO post_metrics" app/repo.py` retorna 0
    - `grep -c "def record_metric_snapshot" app/repo.py` retorna 1
    - `grep -c "dedupe_window_hours" app/repo.py` retorna >= 1
    - `grep -c "def insert_comment" app/repo.py` retorna 1
    - `grep -c "INSERT OR IGNORE INTO comments_received" app/repo.py` retorna 1
    - Nenhum caller in-tree de `record_metrics` (ja deletada): `grep -rn "record_metrics" app/ scripts/ tests/` retorna 0 ocorrencias (ou apenas em comentarios historicos, nunca como call)
    - Tests existentes ainda passam: `python -m pytest tests/test_repo_smoke.py -m "not live" -q` exits 0
    - `python -c "from app import repo; assert callable(repo.insert_comment) and callable(repo.record_metric_snapshot); assert not hasattr(repo, 'record_metrics'); print('OK')"` exits 0
  </acceptance_criteria>
  <verify>
    <automated>python -m pytest tests/test_repo_smoke.py -m "not live" -q && python -c "from app import repo; assert callable(repo.insert_comment) and callable(repo.record_metric_snapshot); assert not hasattr(repo, 'record_metrics'); print('OK')"</automated>
  </verify>
  <done>record_metrics deletado; record_metric_snapshot novo com D-11 dedupe builtin; insert_comment existe com INSERT OR IGNORE; testes existentes verdes; sem callers orfaos.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 3: Criar tests/test_view_post_engagement.py validando METRICS-03</name>
  <files>tests/test_view_post_engagement.py</files>
  <read_first>
    - tests/test_repo_smoke.py (estrutura AAA de teste)
    - tests/conftest.py (fixture fresh_db criada em Plan 01)
    - .planning/phases/01-coleta-funcional/01-PATTERNS.md (lines 621-666 — pattern do teste de VIEW)
    - app/db/schema.sql (formula da VIEW para derivar valores esperados)
  </read_first>
  <behavior>
    - Test 1 `test_view_uses_latest_snapshot_only`: Inserir 1 post + 2 snapshots em datas diferentes; SELECT da VIEW deve retornar valores do snapshot mais recente apenas.
    - Test 2 `test_view_formula_correct_with_impressions`: Snapshot com impressions=2000, reactions=50, comments=5, shares=2 → engagement_rate = (50 + 5*5 + 10*2) / 2000 = 95/2000 = 0.0475 (pytest.approx).
    - Test 3 `test_view_handles_null_impressions_floor_100`: Snapshot com impressions=NULL, reactions=10, comments=0, shares=0 → engagement_rate = 10 / 100 = 0.1 (NULLIF(MAX(COALESCE(0,0),100),0) == 100).
    - Test 4 `test_view_handles_low_impressions_floor_100`: impressions=50, reactions=10 → denominador deveria ser 100 (MAX(50, 100) = 100), nao 50.
    - Test 5 `test_view_excludes_posts_without_metrics`: Post sem snapshot algum nao aparece na VIEW (JOIN exclui).
  </behavior>
  <action>
    Criar `tests/test_view_post_engagement.py` (TDD: escrever testes, rodar para ver vermelho se VIEW estiver errada, depois confirmar verde).
    - Imports: `from __future__ import annotations`, `import sqlite3`, `from pathlib import Path`, `import pytest`.
    - Cada teste recebe `fresh_db: Path` da fixture compartilhada (via conftest.py auto-injection).
    - Use `sqlite3.connect(fresh_db)` + direct SQL para popular `posts` e `post_metrics`; depois `SELECT ... FROM post_engagement WHERE post_id=?`.
    - Para Test 1, inserir 2 snapshots: `(urn, '2026-05-10T10:00:00Z', 10, 1, 0, 1000)` e `(urn, '2026-05-12T10:00:00Z', 50, 5, 2, 2000)`. Assert latest wins.
    - Para Test 3/4, validar floor de 100 em impressions baixa/NULL.
    - Para todos, usar `pytest.approx(...)` com `abs=1e-6` em comparacoes float.
    - Posts inseridos via SQL direto precisam de `media_type` (default 'text' aceito), `scraped_at` (NOT NULL no schema).
    - Cada teste fecha a conexao (`conn.close()`).
    Per ECC python/testing.md: usar AAA pattern e nomes descritivos. Nao adicionar `@pytest.mark.live` (testes sao puramente SQLite, sem browser).
  </action>
  <acceptance_criteria>
    - Arquivo `tests/test_view_post_engagement.py` existe
    - `python -m pytest tests/test_view_post_engagement.py -v -m "not live"` mostra 5 testes coletados, todos passando
    - `grep -c "def test_" tests/test_view_post_engagement.py` retorna 5
    - `grep -c "pytest.approx" tests/test_view_post_engagement.py` retorna >= 2 (validacoes float)
    - Test `test_view_uses_latest_snapshot_only` assert que `row['reactions']==50` (newer snapshot won) — verificavel via inspecao
    - Test `test_view_handles_null_impressions_floor_100` confere que NULL impressions usa floor 100 (engagement_rate > 0, nao NULL)
  </acceptance_criteria>
  <verify>
    <automated>python -m pytest tests/test_view_post_engagement.py -v -m "not live"</automated>
  </verify>
  <done>5 testes cobrindo formula correta, latest-snapshot, NULL floor, low impressions floor, excluding posts sem metrics — todos verdes.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| Loader (Wave 3) → SQLite (insert_comment + record_metric_snapshot) | Untrusted input (LinkedIn scrape) atravessa para DB |
| schema.sql → SQLite | DDL aplicada pelo init_db.py |

## STRIDE Threat Register

| Threat ID | Category | Component | Disposition | Mitigation Plan |
|-----------|----------|-----------|-------------|-----------------|
| T-01 | Tampering/HIGH | app/repo.py::insert_comment SQL | mitigate | Apenas parametrized queries (`?, ?, ?` placeholders). Zero string concatenation/f-string em SQL. Verificacao: `grep -c "f\"INSERT\|f\"SELECT\|f\"UPDATE" app/repo.py` retorna 0. |
| T-06 | Tampering/MEDIUM | comment.text / post.text size | mitigate | Schema usa TEXT (sem limite hard); loader (Wave 3) sera responsavel por assert `len(text) < 6000` antes de chamar insert_comment. Aqui apenas registramos a constraint via comentario no docstring de insert_comment. |
</threat_model>

<verification>
- Schema aplica idempotente: `python scripts/init_db.py --db /tmp/test.sqlite3` rodavel duas vezes sem erro (idempotencia via IF NOT EXISTS)
- `python -m pytest tests/ -m "not live" -q` exits 0 com todos os testes existentes + 5 novos de view
- `app/repo.py` continua importavel (`python -c "from app import repo; print(dir(repo))"` lista `insert_comment` e `record_metric_snapshot`, mas NAO `record_metrics`)
- Nenhuma string SQL em `app/repo.py` usa f-string para values (T-01)
</verification>

<success_criteria>
- METRICS-03 coberto por 5 testes unitarios sobre a VIEW
- `insert_comment` pronto para o loader em Wave 3 (D-12)
- `record_metric_snapshot` e o UNICO entry-point para post_metrics (D-11 enforcado no choke-point; record_metrics deletado elimina chance de bypass)
- Index suporta window function da VIEW eficientemente (sub-100ms em N <500 snapshots)
</success_criteria>

<output>
After completion, create `.planning/phases/01-coleta-funcional/01-02-SUMMARY.md` describing: VIEW post_engagement + index added; record_metrics DELETED (no in-tree callers; eliminates D-11 bypass surface); record_metric_snapshot added as choke-point with dedupe builtin; insert_comment added with INSERT OR IGNORE; 5 view tests passing. Reference D-09/D-11/D-12 decisions.
</output>
