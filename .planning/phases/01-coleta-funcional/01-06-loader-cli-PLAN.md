---
phase: 1
plan: 06
type: execute
wave: 3
depends_on: [01, 02, 05]
files_modified:
  - app/loaders/activity.py
  - scripts/load_run.py
  - tests/test_loader_activity.py
autonomous: true
requirements: [SCRAPE-03, METRICS-01, METRICS-02]
tags: [loader, sqlite, idempotency, dedupe, cli, etl]
must_haves:
  truths:
    - "`load_activity_json(json_path, db_path, *, dedupe_window_hours=24) -> LoadReport` carrega JSON do scraper em SQLite idempotentemente"
    - "Posts: upsert via `repo.upsert_post` (idempotente — re-run nao duplica) — METRICS-02"
    - "Metrics snapshot: delegado a `repo.record_metric_snapshot` (D-11 dedupe builtin no repo choke-point) — loader NUNCA abre conexao SQLite propria para post_metrics"
    - "Comments: `INSERT OR IGNORE` via `repo.insert_comment`; conta inserted vs skipped (D-12)"
    - "LoadReport e `@dataclass(frozen=True)` com `warnings: tuple[str, ...]` (RESEARCH.md recommendation; D-10 spec ajustado para frozen-safe)"
    - "`scripts/load_run.py --run X.json --db Y.sqlite3 --dedupe-window-hours N` invoca loader e logga relatorio; exit 0 = sucesso, 4 = aborted"
    - "D-04 boundary: loader/CLI NAO importam playwright (pure ETL)"
  artifacts:
    - path: "app/loaders/activity.py"
      provides: "load_activity_json + LoadReport (D-10) — delega snapshot ao repo"
      min_lines: 100
      contains: "class LoadReport"
    - path: "scripts/load_run.py"
      provides: "CLI thin wrapper sobre load_activity_json"
      min_lines: 25
    - path: "tests/test_loader_activity.py"
      provides: "Cobertura idempotencia + dedupe + comments + tier critico"
      min_lines: 120
  key_links:
    - from: "app/loaders/activity.py::load_activity_json"
      to: "app/repo.py::upsert_post"
      via: "loader chama repo.upsert_post por post"
      pattern: "repo.upsert_post"
    - from: "app/loaders/activity.py::load_activity_json"
      to: "app/repo.py::record_metric_snapshot"
      via: "loader delega snapshot+dedupe ao repo (D-11 builtin)"
      pattern: "repo.record_metric_snapshot"
    - from: "app/loaders/activity.py::load_activity_json"
      to: "app/repo.py::insert_comment"
      via: "loader chama repo.insert_comment por comment"
      pattern: "repo.insert_comment"
    - from: "scripts/load_run.py::main"
      to: "app/loaders/activity.py::load_activity_json"
      via: "CLI invoca loader e retorna exit code baseado em LoadReport.succeeded"
      pattern: "load_activity_json"
---

<objective>
Implementar o estagio 2 do pipeline D-04: ler `runs/<date-slug>/activity.json` (produzido pelo scraper em Plan 05) e popular SQLite de forma idempotente. Loader vive em modulo novo `app/loaders/activity.py` (D-10) e expoe `load_activity_json(...) -> LoadReport` (frozen dataclass). Cobre METRICS-01 (snapshot em `post_metrics`), METRICS-02 (idempotencia), e a metade-loader de SCRAPE-03 (persistir comentarios via `INSERT OR IGNORE`).

Purpose: Completa o pipeline da Phase 1. Apos este plan, o usuario pode rodar `scrape_my_activity.py` (Plan 05) seguido de `load_run.py` (este) e ter DB populado com posts/metrics/comments. Idempotencia significa que rodar 2x consecutivos nao gera duplicatas. D-11 (dedupe semantico) e enforcado no choke-point `repo.record_metric_snapshot` (Plan 02) — loader apenas DELEGA, nao re-implementa a logica de dedupe. D-12 (comments INSERT OR IGNORE) idem via `repo.insert_comment`.

Output: `app/loaders/activity.py` com LoadReport + load_activity_json delegando snapshot+dedupe ao repo; `scripts/load_run.py` CLI wrapper; teste unitario `tests/test_loader_activity.py` cobrindo idempotencia, dedupe window, snapshots multiplos, comment ignore, criticos faltando.
</objective>

<execution_context>
@$HOME/.claude/get-shit-done/workflows/execute-plan.md
@$HOME/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/PROJECT.md
@.planning/phases/01-coleta-funcional/01-CONTEXT.md
@.planning/phases/01-coleta-funcional/01-PATTERNS.md
@.planning/phases/01-coleta-funcional/01-RESEARCH.md
@app/repo.py
@app/db/schema.sql
@scripts/init_db.py
@tests/fixtures/activity_sample.json

<interfaces>
<!-- LoadReport contract (D-10 spec + RESEARCH.md Pattern 3 recommendation for tuple warnings) -->

```python
from __future__ import annotations
from dataclasses import dataclass, field

@dataclass(frozen=True)
class LoadReport:
    posts_upserted: int = 0
    metrics_appended: int = 0
    metrics_skipped_duplicate: int = 0
    comments_inserted: int = 0
    comments_skipped_duplicate: int = 0
    warnings: tuple[str, ...] = ()       # tuple, not list — frozen-safe
    aborted_reason: str | None = None

    @property
    def succeeded(self) -> bool:
        return self.aborted_reason is None
```

<!-- Loader entrypoint signature (D-10 contract) -->

```python
def load_activity_json(
    json_path: Path,
    db_path: Path,
    *,
    dedupe_window_hours: int = 24,
) -> LoadReport:
    """D-04 / D-10 / D-11 / D-12. Pure ETL — no browser, no network.

    Snapshot dedupe DELEGADO ao repo.record_metric_snapshot (D-11 choke-point);
    loader nao abre conexao SQLite diretamente para post_metrics.
    """
```

<!-- Snapshot delegation pattern (repo owns the dedupe — see Plan 02) -->

```python
# In loader:
result = repo.record_metric_snapshot(
    post_id,
    reactions=reactions,
    comments=comments,
    shares=shares,
    impressions=impressions,
    dedupe_window_hours=dedupe_window_hours,
    db_path=db_path,
)
if result == "appended":
    metrics_appended += 1
elif result == "skipped":
    metrics_skipped_duplicate += 1
```

<!-- CLI shape (PATTERNS.md lines 230-263, mirror init_db.py) -->

```python
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--db", type=Path, default=Path("data/linkedin.sqlite3"))
    ap.add_argument("--dedupe-window-hours", type=int, default=24)
    args = ap.parse_args()
    report = load_activity_json(args.run, args.db, dedupe_window_hours=args.dedupe_window_hours)
    log.info("Load report: %s", report)
    return 0 if report.succeeded else 4
```
</interfaces>
</context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: Implementar app/loaders/activity.py (LoadReport + load_activity_json delegando ao repo)</name>
  <files>app/loaders/activity.py</files>
  <read_first>
    - app/repo.py (linhas apos Plan 02 — `record_metric_snapshot` (NOVO, choke-point D-11) + `upsert_post` + `insert_comment`)
    - app/db/schema.sql (tabelas posts/post_metrics/comments_received + VIEW post_engagement)
    - .planning/phases/01-coleta-funcional/01-PATTERNS.md (lines 142-222 — pattern do loader completo)
    - .planning/phases/01-coleta-funcional/01-RESEARCH.md (lines 663-733 Example 2 loader skeleton)
    - .planning/phases/01-coleta-funcional/01-CONTEXT.md (D-04, D-10, D-11, D-12)
    - tests/fixtures/activity_sample.json (shape do JSON de entrada)
  </read_first>
  <behavior>
    `load_activity_json(json_path: Path, db_path: Path, *, dedupe_window_hours: int = 24) -> LoadReport`:
    1. **Validacao inicial:**
       - Se `json_path` nao existe: return `LoadReport(aborted_reason=f"json nao existe: {json_path}")`
       - Se `db_path` nao existe: return `LoadReport(aborted_reason=f"db nao existe: {db_path}. Rode scripts/init_db.py")`
       - Parsear JSON; se nao parseavel: return `LoadReport(aborted_reason="json invalido: <ex>")`
       - Se `payload.get("posts")` vazio: return `LoadReport(aborted_reason="JSON vazio (count=0)")`
    2. **Loop sobre posts:**
       - Para cada post:
         a. **Validar criticos:** assert presenca de `post_id`, `url`, `posted_at`, `text`; se ausente, adicionar warning + skip esse post (NAO raise — defense-in-depth)
         b. **Validar tamanho do text (T-06):** se `len(text) > 6000`, truncar para 6000 + warning
         c. **Upsert post:** `repo.upsert_post(post_id, url=..., posted_at=..., text=..., media_type=..., theme=None, hook_pattern=None, db_path=db_path)` — incrementar `posts_upserted`
         d. **Snapshot metric (DELEGADO ao repo — D-11):**
            ```python
            result = repo.record_metric_snapshot(
                post_id,
                reactions=post.get("reactions"),
                comments=post.get("comments"),
                shares=post.get("shares"),
                impressions=post.get("impressions"),
                dedupe_window_hours=dedupe_window_hours,
                db_path=db_path,
            )
            if result == "appended":
                metrics_appended += 1
            elif result == "skipped":
                metrics_skipped_duplicate += 1
            ```
            Loader NAO faz SELECT/INSERT em `post_metrics` direto — toda a logica de dedupe vive em `repo.record_metric_snapshot` (Plan 02 choke-point).
         e. **Comments:** para cada comment em `post.get("comments_list", [])`:
            - Chamar `repo.insert_comment(comment_id, post_id=post_id, author=..., text=..., posted_at=..., reactions=..., is_reply=0, db_path=db_path)`
            - Se retorno `True`: incrementar `comments_inserted`
            - Se `False` (PK duplicate): incrementar `comments_skipped_duplicate`
    3. **Return:** `LoadReport(...)` com contadores finais e `warnings=tuple(warnings_list)`
  </behavior>
  <action>
    Criar `app/loaders/activity.py`:

    A) Header + imports (NOTA: NUNCA importar playwright — pure ETL, D-04):
    ```python
    """Activity loader — JSON path -> SQLite via app.repo. Pure ETL, no browser.

    D-04: stage 2 of 2-step pipeline (scraper -> JSON -> loader -> SQLite).
          Este modulo NAO importa playwright nem nada de scraping.
    D-10: novo modulo, entrypoint load_activity_json -> LoadReport.
    D-11: snapshot dedupe semantico via repo.record_metric_snapshot (choke-point).
    D-12: comments idempotent via repo.insert_comment (INSERT OR IGNORE).
    """
    from __future__ import annotations

    import json
    import logging
    from dataclasses import dataclass
    from pathlib import Path
    from typing import Any

    from app import repo

    log = logging.getLogger(__name__)

    DEFAULT_DEDUPE_WINDOW_HOURS = 24
    MAX_TEXT_LENGTH = 6000  # T-06 mitigation
    ```

    B) `LoadReport` exatamente como `<interfaces>` (frozen dataclass, `warnings: tuple[str, ...]`, propriedade `succeeded`).

    C) Helper `_validate_critical_fields(post: dict) -> list[str]`:
    - Retorna lista de campos criticos AUSENTES (`post_id`, `url`, `posted_at`, `text`)
    - Loader usa para skipping defensivo + warning

    D) `load_activity_json(json_path, db_path, *, dedupe_window_hours=DEFAULT_DEDUPE_WINDOW_HOURS) -> LoadReport`:
    - Validacao inicial conforme behavior
    - Loop sobre posts
    - Para snapshot: chamar `repo.record_metric_snapshot(...)` — NUNCA abrir `sqlite3.connect` direto neste modulo
    - Para upsert: `repo.upsert_post(...)`
    - Para comments: `repo.insert_comment(...)`
    - Warnings acumulados em `list[str]`; CONVERTER para `tuple(warnings)` ao construir o LoadReport final
    - **Logging:** `log.info("Loaded %d posts (%d appended, %d skipped); %d comments (%d inserted, %d ignored)", ...)`

    Per ECC python/coding-style.md: type annotations completos, `from __future__ import annotations`, sem print.
    Per ECC common/security.md + T-01: TODA SQL e parametrized — porem, neste modulo nao ha SQL direto (toda persistencia via `app.repo`). Verificavel via grep.
  </action>
  <acceptance_criteria>
    - Arquivo `app/loaders/activity.py` existe
    - `python -c "from app.loaders.activity import load_activity_json, LoadReport; import dataclasses; assert dataclasses.is_dataclass(LoadReport); assert LoadReport.__dataclass_params__.frozen; print('OK')"` exits 0
    - `grep -c "@dataclass(frozen=True)" app/loaders/activity.py` retorna 1
    - `grep -c "tuple\[str, ...\]" app/loaders/activity.py` retorna >= 1 (warnings field)
    - `grep -c "repo.upsert_post" app/loaders/activity.py` retorna >= 1
    - `grep -c "repo.record_metric_snapshot" app/loaders/activity.py` retorna >= 1
    - `grep -c "repo.insert_comment" app/loaders/activity.py` retorna >= 1
    - **D-11 enforcement (issue #2):** loader nao abre conexao SQLite direta para post_metrics: `grep -cE "sqlite3.connect|INSERT INTO post_metrics|SELECT.*FROM post_metrics" app/loaders/activity.py` retorna 0
    - Nenhum f-string em SQL: `grep -cE "f\"(SELECT|INSERT|UPDATE|DELETE)" app/loaders/activity.py` retorna 0 (T-01)
    - **D-04 boundary (issue #7):** `grep -cE "from playwright|sync_playwright|playwright\\.sync_api" app/loaders/activity.py` retorna 0
    - LoadReport.succeeded property funciona: `python -c "from app.loaders.activity import LoadReport; r=LoadReport(aborted_reason='x'); assert not r.succeeded; r2=LoadReport(); assert r2.succeeded; print('OK')"` exits 0
  </acceptance_criteria>
  <verify>
    <automated>python -c "from app.loaders.activity import load_activity_json, LoadReport; import dataclasses, inspect; assert dataclasses.is_dataclass(LoadReport) and LoadReport.__dataclass_params__.frozen; sig=inspect.signature(load_activity_json); assert sig.return_annotation is LoadReport; print('OK')"</automated>
  </verify>
  <done>Loader implementado com LoadReport frozen + load_activity_json idempotente delegando snapshot+dedupe ao repo + comment ignore + warnings tuple. Sem SQL direto. Sem imports de playwright. Module importavel.</done>
</task>

<task type="auto" tdd="false">
  <name>Task 2: Criar scripts/load_run.py CLI wrapper (D-04 boundary)</name>
  <files>scripts/load_run.py</files>
  <read_first>
    - scripts/init_db.py (template exato — mesma estrutura argparse + main -> int)
    - .planning/phases/01-coleta-funcional/01-PATTERNS.md (lines 226-272 — pattern completo do CLI)
    - app/loaders/activity.py (recem criado — funcao a invocar)
  </read_first>
  <action>
    Criar `scripts/load_run.py`:

    ```python
    """Thin CLI sobre app.loaders.activity.load_activity_json.

    D-04 boundary: este script NUNCA importa playwright. Pure ETL.

    Uso:
        python scripts/load_run.py --run runs/<date-slug>/activity.json
        python scripts/load_run.py --run X.json --db data/linkedin.sqlite3 --dedupe-window-hours 24
    """
    from __future__ import annotations

    import argparse
    import logging
    import sys
    from pathlib import Path

    from app.loaders.activity import load_activity_json

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    log = logging.getLogger("load_run")


    def _validate_output_path(p: Path) -> Path:
        """T-03 mitigation: ensure path is under workspace root (no traversal)."""
        resolved = p.resolve()
        root = Path.cwd().resolve()
        # Allow under cwd OR under home (for ~/.linkedin-content-agent fallback)
        if not (str(resolved).startswith(str(root)) or str(resolved).startswith(str(Path.home().resolve()))):
            raise ValueError(f"--run path fora do workspace: {p}")
        return resolved


    def main() -> int:
        ap = argparse.ArgumentParser()
        ap.add_argument("--run", type=Path, required=True, help="path para activity.json")
        ap.add_argument("--db", type=Path, default=Path("data/linkedin.sqlite3"))
        ap.add_argument("--dedupe-window-hours", type=int, default=24)
        args = ap.parse_args()

        run_path = _validate_output_path(args.run)

        report = load_activity_json(
            run_path,
            args.db,
            dedupe_window_hours=args.dedupe_window_hours,
        )
        log.info("Load report: %s", report)
        return 0 if report.succeeded else 4


    if __name__ == "__main__":
        sys.exit(main())
    ```

    - Mirror EXATO de `scripts/init_db.py` shape (argparse + main -> int + `if __name__ == ...`).
    - Validar path para mitigar T-03 (path traversal): aceita `--run` apenas sob `cwd` OU `$HOME`.
    - Exit codes: 0 sucesso, 4 aborted (per RESEARCH.md exit code convention).
    - NAO duplicar logica do loader; este script e thin wrapper.
    - **NUNCA** importar playwright (D-04 boundary).
  </action>
  <acceptance_criteria>
    - `scripts/load_run.py` existe
    - `python scripts/load_run.py --help 2>&1 | grep -c "\\-\\-run"` retorna 1
    - `python scripts/load_run.py --help 2>&1 | grep -c "dedupe-window-hours"` retorna 1
    - `grep -c "_validate_output_path\|workspace" scripts/load_run.py` retorna >= 1 (T-03)
    - `grep -c "from app.loaders.activity import load_activity_json" scripts/load_run.py` retorna 1
    - `grep -c "def main() -> int" scripts/load_run.py` retorna 1
    - `grep -c "sys.exit(main())" scripts/load_run.py` retorna 1
    - **D-04 boundary (issue #7):** `grep -cE "from playwright|sync_playwright|playwright\\.sync_api" scripts/load_run.py` retorna 0
    - Roda sem argumentos retorna codigo de erro (argparse required): `python scripts/load_run.py 2>&1; echo $?` mostra exit code != 0
    - Roda com path nao-existente retorna 4 (aborted): `python scripts/load_run.py --run /tmp/nonexistent.json --db /tmp/nonexistent.sqlite3 2>&1; echo $?` mostra `4`
  </acceptance_criteria>
  <verify>
    <automated>python scripts/load_run.py --help 2>&1 | grep -c "dedupe-window-hours"</automated>
  </verify>
  <done>CLI thin wrapper sobre load_activity_json com validacao de path, exit codes corretos, help text claro, sem imports de playwright (D-04 boundary).</done>
</task>

<task type="auto" tdd="true">
  <name>Task 3: Criar tests/test_loader_activity.py com cobertura idempotencia + dedupe + comments + D-04 boundary</name>
  <files>tests/test_loader_activity.py</files>
  <read_first>
    - tests/conftest.py (fixture fresh_db)
    - tests/fixtures/activity_sample.json (Plan 01)
    - .planning/phases/01-coleta-funcional/01-PATTERNS.md (lines 392-441 — pattern do teste de loader)
    - .planning/phases/01-coleta-funcional/01-VALIDATION.md (lines 47-49 — test names esperados)
    - app/loaders/activity.py (modulo a testar)
    - app/repo.py (list_posts para assertions; record_metric_snapshot para entender dedupe)
  </read_first>
  <behavior>
    - Test 1 `test_loader_upserts_posts_idempotent` (METRICS-02): carrega fixture canonical 1x; verifica 3 posts upserted. Carrega 2x; verifica que `posts_upserted` segundo retorno retorna mesma counted (upsert idempotente; ON CONFLICT DO UPDATE), e `list_posts(db_path=fresh_db)` retorna 3 (nao 6).
    - Test 2 `test_metric_appended_on_first_load` (METRICS-01): carrega fixture 1x; verifica `metrics_appended == 3` (1 snapshot por post) e `metrics_skipped_duplicate == 0`.
    - Test 3 `test_dedupe_skips_within_window_when_values_identical` (D-11): carrega 1x, depois OUTRA vez imediatamente (mesma fixture, valores identicos); segundo run deve ter `metrics_skipped_duplicate == 3` e `metrics_appended == 0` (window 24h, valores nao mudaram). VALIDA que delegacao ao `repo.record_metric_snapshot` funciona.
    - Test 4 `test_dedupe_appends_when_values_change` (D-11): carrega 1x; programaticamente cria SEGUNDA fixture JSON com 1 post mas reactions=99 (mudou); carrega; verifica `metrics_appended == 1` (mesmo post, nova snapshot) e total snapshots na tabela == 4 (3 do 1o run + 1 novo).
    - Test 5 `test_dedupe_appends_when_window_expired` (D-11): apos primeiro load, fazer UPDATE direto via sqlite3 em `post_metrics` setando `captured_at` para `(datetime.now(tz=UTC) - timedelta(hours=48)).isoformat()`. Depois rodar loader novamente; deve appendar pois fora da window 24h.
    - Test 6 `test_comments_insert_or_ignore` (D-12, SCRAPE-03 loader path): carrega 1x; verifica `comments_inserted` == total comments na fixture; carrega 2x; verifica `comments_skipped_duplicate` == total (mesmos comment_ids).
    - Test 7 `test_loader_aborts_on_missing_json`: chamar `load_activity_json(Path("/nonexistent.json"), fresh_db)`; verificar `report.succeeded == False` e `report.aborted_reason` contem "nao existe".
    - Test 8 `test_loader_aborts_on_empty_posts`: criar JSON `{"count": 0, "posts": []}`; carregar; verificar `aborted_reason` contem "vazio".
    - Test 9 `test_loader_handles_missing_critical_field_with_warning`: criar JSON com 1 post valido e 1 post sem `text` field; carregar; verificar `posts_upserted == 1`, warnings nao vazio, e fresh_db tem so 1 post.
    - Test 10 `test_load_report_is_frozen_immutable`: tentar mutar `LoadReport().warnings` (ja e tuple, immutable); tentar setar `report.posts_upserted = 99` deve raise `dataclasses.FrozenInstanceError`.
  </behavior>
  <action>
    Criar `tests/test_loader_activity.py`:

    A) Imports:
    ```python
    """Unit tests for app.loaders.activity. No browser, no LinkedIn."""
    from __future__ import annotations

    import dataclasses
    import json
    import sqlite3
    from datetime import datetime, timedelta, timezone
    from pathlib import Path

    import pytest

    from app import repo
    from app.loaders.activity import load_activity_json, LoadReport
    ```

    B) Helper `_canonical_fixture_path() -> Path` retornando `Path("tests/fixtures/activity_sample.json")`.

    C) Helper `_write_json(tmp_path, payload) -> Path` criando arquivo JSON em tmp_path para testes que precisam de fixture custom.

    D) 10 testes conforme `<behavior>` acima usando AAA pattern.
    - Use `fresh_db` fixture (do conftest.py via Plan 01)
    - Para Test 4 (valores mudam), copiar fixture canonical via `json.loads()`, modificar 1 post's `reactions`, gravar em `tmp_path / "modified.json"`, carregar.
    - Para Test 5 (window expirou), apos primeiro load, fazer UPDATE direto via sqlite3 em `post_metrics` setando `captured_at` para `(datetime.now(tz=UTC) - timedelta(hours=48)).isoformat()`. Depois rodar loader novamente; deve appendar pois fora da window 24h.
    - Para Test 9, construir post sem `text`: `{"post_id": "urn:li:activity:bad", "url": "...", "posted_at": "..."}` (sem `text`).
    - Para Test 10 usar `pytest.raises(dataclasses.FrozenInstanceError)`.

    E) Cada teste: AAA + nomes descritivos + docstring 1 linha com Req ID.
  </action>
  <acceptance_criteria>
    - Arquivo `tests/test_loader_activity.py` existe
    - `python -m pytest tests/test_loader_activity.py -v -m "not live"` mostra 10 testes coletados, todos passando
    - `grep -c "def test_" tests/test_loader_activity.py` retorna 10
    - `grep -c "fresh_db" tests/test_loader_activity.py` retorna >= 8 (maioria dos testes usa)
    - `grep -c "pytest.raises(dataclasses.FrozenInstanceError)" tests/test_loader_activity.py` retorna >= 1 (Test 10)
    - `grep -c "metrics_skipped_duplicate\|metrics_appended" tests/test_loader_activity.py` retorna >= 6 (varios testes assertam contadores)
    - `grep -c "comments_inserted\|comments_skipped_duplicate" tests/test_loader_activity.py` retorna >= 2 (Test 6)
    - `grep -c "@pytest.mark.live" tests/test_loader_activity.py` retorna 0 (puramente unit)
  </acceptance_criteria>
  <verify>
    <automated>python -m pytest tests/test_loader_activity.py -v -m "not live"</automated>
  </verify>
  <done>10 testes verdes cobrindo idempotencia, dedupe semantico (delegado ao repo), dedupe window, comments INSERT OR IGNORE, abort conditions, defense-in-depth contra criticos faltando, e LoadReport frozen.</done>
</task>

<task type="auto" tdd="false">
  <name>Task 4: D-04 boundary check — assertir que loader/CLI NAO importam playwright</name>
  <files>app/loaders/activity.py, scripts/load_run.py</files>
  <read_first>
    - app/loaders/activity.py (apos Task 1)
    - scripts/load_run.py (apos Task 2)
    - .planning/phases/01-coleta-funcional/01-CONTEXT.md (D-04 — boundary)
  </read_first>
  <action>
    Esta task NAO modifica codigo. E uma **gate de acceptance** D-04 (boundary do loader como pure ETL):
    1. Confirmar que `app/loaders/activity.py` NAO importa `playwright` (nem `from playwright`, nem `import playwright.*`).
    2. Confirmar que `scripts/load_run.py` NAO importa `playwright`.
    3. Confirmar que loader so faz writes ao SQLite via funcoes de `app.repo` (nao abre conexao para `post_metrics` direto — D-11 enforcement).
    Se algum import proibido for encontrado, REMOVER e refatorar.
  </action>
  <acceptance_criteria>
    - `grep -cE "from playwright|sync_playwright|playwright\\.sync_api" app/loaders/activity.py` retorna 0
    - `grep -cE "from playwright|sync_playwright|playwright\\.sync_api" scripts/load_run.py` retorna 0
    - `grep -cE "from playwright|sync_playwright|playwright\\.sync_api" app/loaders/activity.py scripts/load_run.py` retorna 0 (total combinado)
    - Loader nao tem SQL direto: `grep -cE "sqlite3.connect|INSERT INTO post_metrics|SELECT.*FROM post_metrics" app/loaders/activity.py` retorna 0 (toda persistencia via repo)
  </acceptance_criteria>
  <verify>
    <automated>python -c "import subprocess; total=0; \nfor f in ['app/loaders/activity.py','scripts/load_run.py']:\n  r=subprocess.run(['grep','-cE','from playwright|sync_playwright|playwright\\\\.sync_api',f],capture_output=True,text=True); n=int(r.stdout.strip() or 0); total+=n; print(f, n)\nassert total==0, f'playwright imports encontrados: {total}'; print('OK')"</automated>
  </verify>
  <done>D-04 boundary verificada: loader e CLI sao pure ETL (sem playwright); loader nao abre conexao SQLite direta para post_metrics (D-11 enforcement via delegacao ao repo).</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| JSON file → loader | untrusted data (LinkedIn-derived) atravessa para SQLite |
| CLI args → loader | --run path pode ser apontado para fora do workspace (T-03) |
| loader → SQLite | writes via app.repo (parametrized SQL no choke-point — T-01) |

## STRIDE Threat Register

| Threat ID | Category | Component | Disposition | Mitigation Plan |
|-----------|----------|-----------|-------------|-----------------|
| T-01 | Tampering/HIGH | app/loaders/activity.py SQL | mitigate | Loader NAO contem SQL direto — toda persistencia delegada a `app.repo` (record_metric_snapshot/upsert_post/insert_comment), que usa parametrized queries (`?` placeholders). Verificavel via `grep -cE "f\"(SELECT|INSERT|UPDATE|DELETE)" app/loaders/activity.py scripts/load_run.py` == 0. |
| T-03 | Tampering/MEDIUM | scripts/load_run.py `--run` argument | mitigate | `_validate_output_path` em load_run.py verifica `path.resolve()` esta sob `cwd` OU `$HOME`. Path traversal `../../../etc/passwd` rejeitado com `ValueError`. |
| T-06 | Tampering/MEDIUM | post text size | mitigate | Loader trunca `post['text']` para 6000 chars + warning antes de chamar `repo.upsert_post`. Hardcoded constant `MAX_TEXT_LENGTH = 6000`. |
| T-02 | InfoDisclosure/MEDIUM | LoadReport logging | mitigate | LoadReport contem contadores + warnings (strings curtas). Nao contem cookies/PII bruto. Warnings sao identificadores tipo "post urn:li:activity:X missing text" — urns sao publicas, sem leak de auth. |
</threat_model>

<verification>
- `python -m pytest tests/ -m "not live" -q` exits 0 (todos os testes ate Plan 06 — repo_smoke, view_post_engagement, atomic_write, extract_posts, loader_activity)
- `python scripts/load_run.py --help` exibe usage correto
- D-04 boundary: `grep -cE "from playwright|sync_playwright|playwright\\.sync_api" app/loaders/activity.py scripts/load_run.py` retorna 0 (Task 4)
- D-11 enforcement: loader nao abre conexao SQLite direta para post_metrics (delega ao repo.record_metric_snapshot)
- Manual smoke (UAT, fora deste plan): apos commit final do phase, rodar pipeline end-to-end: `python scripts/init_db.py` → smoke do Plan 04 Task 5 ja produziu `runs/smoke/activity.json` → `python scripts/load_run.py --run runs/smoke/activity.json`. Verificar DB populado via `python -c "from app import repo; print(len(repo.list_posts()))"` retorna N >= 10
- VIEW `post_engagement` agora produz resultados: `python -c "import sqlite3; c=sqlite3.connect('data/linkedin.sqlite3'); print(c.execute('SELECT COUNT(*) FROM post_engagement').fetchone()[0])"` retorna N posts
- Re-rodar `load_run.py` sobre mesmo JSON nao gera duplicatas em `posts` nem snapshot duplicado em `post_metrics` (idempotencia confirmada via Test 1, 3)
</verification>

<success_criteria>
- METRICS-01: snapshot gravado em `post_metrics` por run (testado, delegado ao repo)
- METRICS-02: loader idempotente — upsert posts, append metrics com dedupe semantico 24h (via repo.record_metric_snapshot), INSERT OR IGNORE comments (testado)
- SCRAPE-03 (loader path): comentarios persistidos via `repo.insert_comment` (testado)
- LoadReport e contrato auditavel (frozen, equality semantica gratis)
- Pipeline D-04 (2 etapas) completo: scraper produz JSON, loader popula DB; cada parte testavel em isolamento
- D-04 boundary: loader/CLI sem imports de playwright (Task 4 acceptance)
- D-11 enforcement: loader nao re-implementa dedupe; delega ao choke-point do repo
</success_criteria>

<output>
After completion, create `.planning/phases/01-coleta-funcional/01-06-SUMMARY.md` describing: loader implemented in app/loaders/activity.py with LoadReport frozen dataclass (warnings as tuple per RESEARCH recommendation); snapshot+dedupe DELEGATED to repo.record_metric_snapshot (D-11 choke-point, no SQL re-implementation in loader); load_run.py CLI with path validation (T-03); D-04 boundary verified (no playwright imports); 10 unit tests covering idempotency, semantic dedupe (delegated), window expiration, comment ignore, abort conditions, frozen immutability. Note that the canonical fixture from Plan 01 was reused as input. Reference D-04, D-10, D-11, D-12 decisions.
</output>
