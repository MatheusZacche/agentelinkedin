# Phase 2a: Estado situacional (analyst) - Pattern Map

**Mapped:** 2026-05-15
**Files analyzed:** 17 (10 source + 7 test) + 2 config + 1 fixture
**Analogs found:** 17 / 17 (all have strong precedent in P1)

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `app/analyst/__init__.py` | package-marker | n/a | `app/loaders/__init__.py` | exact |
| `app/analyst/__main__.py` | cli-entrypoint | request-response (argparse → JSON stdout) | `scripts/load_run.py` | role-match (different location) |
| `app/analyst/window.py` | utility (pure function) | transform (datetime → status) | `app/scrapers/atomic.py` (pure helper precedent) | role-match |
| `app/analyst/pillars.py` | service (classify + persist) | CRUD (SELECT NULL theme → UPDATE) | `app/repo.py:record_metric_snapshot` | role-match |
| `app/analyst/themes.py` | utility (text pipeline) | transform (tokens → Counter) | `app/loaders/activity.py:_validate_critical_fields` | partial (pure helper) |
| `app/analyst/stopwords_pt.py` | config (frozenset constant) | n/a | `app/repo.py:VALID_DRAFT_STATUSES` (frozenset constants) | role-match |
| `app/analyst/refusal.py` | service (DB state probe) | request-response (DB query → state tuple) | `app/repo.py:_connect` + `app/loaders/activity.py` early-return guards | role-match |
| `app/analyst/report.py` | model (DTO + serializer) | transform (rows → dataclass → JSON file) | `app/loaders/activity.py:LoadReport` + `app/scrapers/atomic.py:write_json_atomic` | exact (frozen dataclass) |
| `references/pilares.yaml` | config (domain data) | n/a (YAML at rest) | `references/dom-selectors.md` (existing reference doc) | role-match (different format) |
| `tests/analyst/__init__.py` | package-marker | n/a | `tests/__init__.py` | exact |
| `tests/analyst/conftest.py` (optional helper) | fixture | n/a | `tests/conftest.py:fresh_db` | exact |
| `tests/analyst/test_window.py` | test (pure function) | n/a | `tests/test_atomic_write.py` (testing pure helpers) | role-match |
| `tests/analyst/test_pillars.py` | test (DB-backed) | n/a | `tests/test_view_post_engagement.py` (inserts + asserts) | exact |
| `tests/analyst/test_themes.py` | test (pure function) | n/a | `tests/test_atomic_write.py` | role-match |
| `tests/analyst/test_refusal.py` | test (DB state) | n/a | `tests/test_view_post_engagement.py` | exact |
| `tests/analyst/test_report.py` | test (DTO + integration) | n/a | `tests/test_loader_activity.py` | exact |
| `tests/analyst/test_analyst_e2e.py` | test (E2E CLI) | n/a | `tests/test_loader_activity.py` (orchestration tests) | role-match |
| `tests/fixtures/pilares_sample.yaml` | fixture | n/a | `tests/fixtures/activity_sample.json` | role-match (different format) |

## Pattern Assignments

### `app/analyst/__init__.py` (package-marker)

**Analog:** `app/loaders/__init__.py` (1 line, empty marker)

**Pattern:** Empty file. The `app/loaders/__init__.py` is a 1-line package marker. Same approach for `app/analyst/`. Do NOT re-export submodules (keeps import surface explicit).

---

### `app/analyst/__main__.py` (cli-entrypoint, request-response)

**Analog:** `scripts/load_run.py` (lines 1-56)

**Imports + bootstrap pattern** (lines 1-20):
```python
"""Thin CLI sobre app.loaders.activity.load_activity_json.

D-04 boundary: este script NUNCA importa playwright. Pure ETL.
"""
import argparse
import logging
import sys
from pathlib import Path

# Garante que `app` e importavel ao rodar `python scripts/load_run.py` direto
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.loaders.activity import load_activity_json  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("load_run")
```

**Adapt for analyst:**
- Drop the `sys.path.insert` shim — `app/analyst/__main__.py` is invoked as `python -m app.analyst`, not as a loose script. Python finds `app/` automatically.
- Inherit the D-04 boundary docstring (analyst NUNCA importa playwright).
- Use the same `from __future__ import annotations` posture used by `app/scrapers/atomic.py:2` and `app/repo.py:6` for type hints.

**Argparse + exit-code pattern** (lines 36-51):
```python
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, required=True, help="path para activity.json")
    ap.add_argument("--db", type=Path, default=Path("data/linkedin.sqlite3"))
    ap.add_argument("--dedupe-window-hours", type=int, default=24)
    args = ap.parse_args()

    run_path = _validate_output_path(args.run)
    report = load_activity_json(run_path, args.db, dedupe_window_hours=args.dedupe_window_hours)
    log.info("Load report: %s", report)
    return 0 if report.succeeded else 4


if __name__ == "__main__":
    sys.exit(main())
```

**Adapt for analyst (per RESEARCH Pattern D, lines 700-754):**
- Args: `--db`, `--pilares`, `--top-k`, `--output-root`
- Exit codes: 0 success / 2 argparse default / 5 refused (D-2a-05)
- Refusal must `print(json.dumps(payload, ensure_ascii=False, indent=2))` BEFORE returning 5 — squad runtime depends on parseable JSON on stdout

**Path validation pattern** (lines 23-33):
```python
def _validate_output_path(p: Path) -> Path:
    """T-03 mitigation: ensure path is under workspace root ou home (no traversal)."""
    resolved = p.resolve()
    root = Path.cwd().resolve()
    home = Path.home().resolve()
    if not (
        str(resolved).startswith(str(root))
        or str(resolved).startswith(str(home))
    ):
        raise ValueError(f"--run path fora do workspace: {p}")
    return resolved
```

**Apply to analyst:** validate `--db`, `--pilares`, `--output-root` with same helper. Path traversal is a documented concern in RESEARCH §"Known Threat Patterns".

---

### `app/analyst/window.py` (utility, transform)

**Analog:** No existing pure-datetime helper — but `app/scrapers/atomic.py` (lines 1-29) is the precedent for "single-purpose pure helper module."

**Module-docstring pattern** (atomic.py:1-2):
```python
"""Atomic JSON writes — survives crash + OneDrive sync."""
from __future__ import annotations
```

**Apply to window.py:**
```python
"""Window status detection — porta tabela horaria do agente v0 (RZON-03)."""
from __future__ import annotations
```

**Pure-function shape:** RESEARCH §"Pattern B" (lines 620-670) defines the full implementation. Key constraint already locked: `def status_for(now: datetime) -> tuple[str, str]` accepts a `now` parameter (never calls `datetime.now()` internally) — testable per Pitfall 1 cross-midnight test.

---

### `app/analyst/pillars.py` (service, CRUD)

**Analog:** `app/repo.py:record_metric_snapshot` (lines 139-183)

**Imports + module docstring** (repo.py:1-13):
```python
"""PostRepo — gateway unico pra persistencia SQLite.

Pattern adaptado do `app/repo.py` do buscarv. Mantem regra: o repo nao expoe
detalhes de SQL pro resto da app; chamador trabalha com dicts/dataclasses.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
```

**DB-connection pattern (REUSE, don't duplicate)** (repo.py:24-32):
```python
def _connect(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    if not db_path.exists():
        raise FileNotFoundError(
            f"DB nao existe em {db_path}. Rode `python scripts/init_db.py` primeiro."
        )
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn
```

**Apply to pillars.py:** Import `from app.repo import _connect` rather than re-implementing. Same for all analyst modules that need a connection — `_connect` is the project-wide gateway.

**Try/finally connection-lifecycle pattern** (repo.py:158-183):
```python
def record_metric_snapshot(...) -> str:
    conn = _connect(db_path)
    try:
        row = conn.execute(
            "SELECT reactions, comments, shares, impressions, captured_at "
            "FROM post_metrics WHERE post_id = ? "
            "ORDER BY captured_at DESC LIMIT 1",
            (post_id,),
        ).fetchone()
        # ...
        conn.execute(
            "INSERT INTO post_metrics (...) VALUES (?, ?, ?, ?, ?, ?)",
            (post_id, _now_iso(), reactions, comments, shares, impressions),
        )
        conn.commit()
        return "appended"
    finally:
        conn.close()
```

**Apply to `pillars.backfill_themes`:**
- Always `try: ... finally: conn.close()`
- Always parameterized queries (`?` placeholders) — RESEARCH §"Known Threat Patterns" calls this out
- Always `conn.commit()` before close on writes
- Use `conn.executemany` for the batch UPDATE (RESEARCH Pattern A, lines 604-617) to avoid N+1 — analog: `record_metric_snapshot` is one-shot but the principle (single batched write per call) holds

**Classification pattern:** RESEARCH §"Pattern A" (lines 565-617) is canonical, including the deterministic tie-break (Pitfall 5).

---

### `app/analyst/themes.py` (utility, transform)

**Analog:** `app/loaders/activity.py:_validate_critical_fields` (lines 39-41) — short pure-function with explicit return type.

**Pure-function module pattern:**
```python
def _validate_critical_fields(post: dict[str, Any]) -> list[str]:
    """Retorna lista de campos criticos AUSENTES (vazios contam como ausente)."""
    return [f for f in CRITICAL_POST_FIELDS if not post.get(f)]
```

**Apply to themes.py:** RESEARCH §"Pattern C" (lines 673-697) is the full template — tokenize + count_audience_themes as separate small functions. Mirror `_validate_critical_fields`'s style: short docstring in pt-BR, type-annotated, no I/O.

**Module-level regex constant pattern** (RESEARCH Pattern C, line 683):
```python
_TOKEN_RE = re.compile(r"[A-Za-z]{3,}")  # words >=3 chars, ASCII only (post-unidecode)
```

**Why module-level:** Precedent in project — `app/loaders/activity.py:20-21` does `MAX_TEXT_LENGTH = 6000` and `CRITICAL_POST_FIELDS = (...)` at module scope. Compiled regex follows the same "module-level immutable constant" pattern.

---

### `app/analyst/stopwords_pt.py` (config)

**Analog:** `app/repo.py:VALID_DRAFT_STATUSES` and `VALID_MEDIA_TYPES` (lines 16-17)

**Frozenset constant pattern** (repo.py:16-17):
```python
VALID_DRAFT_STATUSES = frozenset({"generated", "approved", "published", "discarded"})
VALID_MEDIA_TYPES = frozenset({"text", "image", "carousel", "video", "article"})
```

**Apply to stopwords_pt.py:**
```python
"""Stopwords pt-BR + LinkedIn-domain jargon (Pitfall 10).

Lista ~150 palavras. Base: gist.github.com/alopes/5358189 (community-vetted).
Augmented com termos comuns de LinkedIn pt-BR (linkedin, post, gente, parabens, ...).
"""
from __future__ import annotations

PT_BR_STOPWORDS: frozenset[str] = frozenset({
    # ... ~150 lowercase ASCII tokens (post-unidecode)
    "a", "o", "de", "da", "do", "que", "e", "em", "para", "com",
    # ... domain augmentation (Pitfall 10)
    "linkedin", "post", "pessoal", "gente", "muito", "obrigado",
    "obrigada", "parabens", "compartilhar",
})
```

**Pattern rationale:** `frozenset` gives O(1) membership lookup + immutability. Same shape as `VALID_DRAFT_STATUSES`. Tokens stored post-unidecode (ASCII, lowercase) so lookup is `if token not in PT_BR_STOPWORDS:` after the tokenizer normalizes input the same way.

---

### `app/analyst/refusal.py` (service, request-response)

**Analog:** RESEARCH §"Pattern 3" (lines 291-316) — but the connection-lifecycle and early-return guards mirror `app/loaders/activity.py:55-69`.

**Early-return guard pattern** (loaders/activity.py:55-69):
```python
if not json_path.exists():
    return LoadReport(aborted_reason=f"json nao existe: {json_path}")
if not db_path.exists():
    return LoadReport(
        aborted_reason=f"db nao existe: {db_path}. Rode scripts/init_db.py"
    )

try:
    payload = json.loads(json_path.read_text(encoding="utf-8"))
except (json.JSONDecodeError, OSError) as ex:
    return LoadReport(aborted_reason=f"json invalido: {ex}")

posts = payload.get("posts") or []
if not posts:
    return LoadReport(aborted_reason="JSON vazio (count=0)")
```

**Apply to refusal.check_db_state:**
- Same `if not db_path.exists(): return ('db_empty', ...)` early-return style
- Return tuple `(state, info_dict)` per RESEARCH Pattern 3 — caller (`__main__.py`) translates to the refusal JSON envelope
- Two-tier order: `count(posts)==0` BEFORE `MAX(scraped_at)` (Pitfall 8: MAX on empty returns NULL → comparison fails)

**Connection-lifecycle pattern:** Same `_connect` + `try:/finally: conn.close()` as in `app/repo.py:24-32` and `repo.py:record_metric_snapshot:158-183`.

**SQL date-arithmetic pattern (REUSE, don't reinvent)** (RESEARCH Pitfall 8 + Query 5):
```sql
SELECT CAST(julianday('now') - julianday(MAX(scraped_at)) AS INTEGER) FROM posts;
```
This is the project-canonical way — same idiom appears in P1 schema (`post_engagement` VIEW) and avoids the `Z`-suffix `fromisoformat` bug already worked around manually in `repo.py:170-171`:
```python
if ca.endswith("Z"):
    ca = ca[:-1] + "+00:00"
```

---

### `app/analyst/report.py` (model, transform)

**Analog:** `app/loaders/activity.py:LoadReport` (lines 24-36) — frozen dataclass + serializer pattern.

**Frozen dataclass pattern** (activity.py:24-36):
```python
@dataclass(frozen=True)
class LoadReport:
    posts_upserted: int = 0
    metrics_appended: int = 0
    metrics_skipped_duplicate: int = 0
    comments_inserted: int = 0
    comments_skipped_duplicate: int = 0
    warnings: tuple[str, ...] = ()
    aborted_reason: str | None = None

    @property
    def succeeded(self) -> bool:
        return self.aborted_reason is None
```

**Apply to SituacaoReport:**
- `@dataclass(frozen=True)` — non-negotiable. Test proves the contract in `tests/test_loader_activity.py:175-181`:
  ```python
  def test_load_report_is_frozen_immutable() -> None:
      r = LoadReport(posts_upserted=3, warnings=("x",))
      with pytest.raises(dataclasses.FrozenInstanceError):
          r.posts_upserted = 99
  ```
  Mirror this test in `tests/analyst/test_report.py` for `SituacaoReport`.
- Default values for every field so empty/refused states construct cleanly.
- Nested data: prefer nested frozen dataclasses for `PillarStats`, `LastPost`, `TopKPost`. Fallback to plain dicts only for `pillar_distribution_30d` (dynamic keys per pilar).
- `tuple[str, ...]` for any list-like (matches `warnings: tuple[str, ...]` precedent).
- `to_json()` method via `dataclasses.asdict()` per RESEARCH §"Pattern 1" (lines 240-269).

**Atomic write pattern (REUSE, don't reinvent)** (`app/scrapers/atomic.py:10-29`):
```python
def write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    """Grava JSON atomicamente: .tmp + fsync + os.replace.
    [...]
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    data = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
    try:
        os.write(fd, data)
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(tmp, path)
```

**Apply to report.py:** Import `from app.scrapers.atomic import write_json_atomic`. RESEARCH §"Architectural Responsibility Map" line 101 explicitly approves this reuse (`atomic.write_json_atomic` is pure stdlib — does NOT cross the D-04 playwright boundary).

**Copy-to-latest pattern:** No project precedent. Use `shutil.copyfile(target, args.output_root / "situacao-latest.json")` per RESEARCH Pattern D line 747. Document why: D-2a-09 + Windows symlink incompat (RESEARCH §"State of the Art").

---

### `references/pilares.yaml` (config)

**Analog:** `references/dom-selectors.md` (existing reference file — same directory, similar role: "domain config edited by humans, consumed by code")

**Shape pattern:** D-2a-03 locks the YAML structure. Single new file, validated on load by `pillars.load_pilares` (RESEARCH Pattern A) using:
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
(from RESEARCH §"Security Domain" lines 891-898)

**Content source:** Keywords seeded from `linkedin-content-manager/references/perfil.md` §"Pilares de Conteudo" (canonical truth per CONTEXT.md §"Canonical References").

---

### `tests/analyst/__init__.py` (package-marker)

**Analog:** `tests/__init__.py` — same shape. Empty file.

---

### `tests/analyst/test_window.py` (test, pure function)

**Analog:** `tests/test_atomic_write.py` (pure-helper testing) — and `tests/test_view_post_engagement.py:44-64` for the parameterization-by-time pattern.

**Test naming + arrange-act-assert pattern** (test_loader_activity.py + test_view_post_engagement.py):
```python
def test_view_uses_latest_snapshot_only(fresh_db: Path) -> None:
    conn = sqlite3.connect(fresh_db)
    conn.row_factory = sqlite3.Row
    try:
        # Arrange
        _insert_post(conn, "urn:li:activity:1")
        _insert_metric(conn, "urn:li:activity:1", "2026-05-10T10:00:00Z", 10, 1, 0, 1000)
        # ...
        conn.commit()

        # Act
        row = conn.execute(
            "SELECT * FROM post_engagement WHERE post_id = ?", ("urn:li:activity:1",)
        ).fetchone()

        # Assert
        assert row is not None
        assert row["reactions"] == 50
    finally:
        conn.close()
```

**Apply to test_window.py:**
- One test per WINDOW_TABLE row (8 tests: PRE_JANELA, JANELA_IDEAL, JANELA_ACEITAVEL, SECUNDARIA, JANELA_FECHADA, NOITE, MADRUGADA cross-midnight at 02:00 AND at 23:30, boundary edges).
- Pass `datetime` explicitly (no fixture for `now`): `status_for(datetime(2026,5,15,9,0,tzinfo=TZ_BR))` — exercises the pure-function signature.
- Pitfall 1 (cross-midnight) — explicit test: `test_madrugada_at_0200_returns_madrugada`.

---

### `tests/analyst/test_pillars.py` (test, DB-backed)

**Analog:** `tests/test_view_post_engagement.py` (full file, 145 lines) + `tests/test_loader_activity.py:138-172` (DB seed + classify behavior).

**Fixture-use pattern** (test_view_post_engagement.py:20-25 helper + fresh_db consumption):
```python
def _insert_post(conn: sqlite3.Connection, post_id: str, posted_at: str = "2026-05-01T10:00:00Z") -> None:
    conn.execute(
        "INSERT INTO posts (post_id, posted_at, text, media_type, scraped_at) "
        "VALUES (?, ?, ?, 'text', ?)",
        (post_id, posted_at, "exemplo", "2026-05-14T10:00:00Z"),
    )
```

**Apply to test_pillars.py:** Define `_insert_post_with_text(conn, post_id, text, theme=None)` helper at the top of the test file. Use `fresh_db` fixture (already global per `tests/conftest.py:10-19`). Reuse `tests/fixtures/pilares_sample.yaml` for the keywords config.

**Critical test cases (from Pitfalls 4, 5, 6):**
- `test_tie_returns_unknown` (Pitfall 5)
- `test_backfill_preserves_existing_theme` (Pitfall 4) — pre-set `theme='manual_tag'` on one post; verify it survives.
- `test_accented_keyword_matches_unaccented_text_and_vice_versa` (Pitfall 6)

**Frozen-immutable assertion pattern** (test_loader_activity.py:175-181) — port to test_report.py for `SituacaoReport`.

---

### `tests/analyst/test_themes.py` (test, pure function)

**Analog:** `tests/test_atomic_write.py` (pure-helper) — does not need `fresh_db`.

**Pattern:** No fixture needed. Inputs are `list[str]` of comment texts; outputs are `list[dict]` from `count_audience_themes`. Pitfall 10 test: verify that "obrigado", "parabens", "linkedin" do NOT appear in top-K.

---

### `tests/analyst/test_refusal.py` (test, DB state)

**Analog:** `tests/test_view_post_engagement.py:125-145` (empty/seeded DB comparison pattern).

**DB-stale test pattern** (analog to test_dedupe_appends_when_window_expired in test_loader_activity.py:89-104):
```python
# Set an old scraped_at on all posts to simulate stale DB
old_ts = (datetime.now(timezone.utc) - timedelta(days=8)).isoformat()
conn = sqlite3.connect(fresh_db)
try:
    conn.execute("UPDATE posts SET scraped_at = ?", (old_ts,))
    conn.commit()
finally:
    conn.close()
```
Then assert `check_db_state(fresh_db) == ('db_stale', {'days_since_last_scrape': 8})`.

**Empty-DB test:** No seed at all. Use `fresh_db` directly (it is empty by default — schema applied, zero rows). Assert `check_db_state(fresh_db) == ('db_empty', {'days_since_last_scrape': None})`.

---

### `tests/analyst/test_report.py` (test, DTO + integration)

**Analog:** `tests/test_loader_activity.py` (full file, 182 lines) — full DB-backed integration test of a report-producing module.

**Schema-shape test pattern** (mirrors test_loader_upserts_posts_idempotent:44-53):
- Seed posts via repo helpers (use the project's gateway, not raw SQL — keeps tests aligned with public API).
- Run `report.build(...)`.
- Assert every field of D-2a-07/08 schema is present and well-typed.

**Zero-posts-30d guard test** (Pitfall 2):
- Seed posts but all with `posted_at` > 30 days ago.
- Assert `report.build()` does not raise; `pillar_distribution_30d` either has all-zero `percent` OR carries a `warning` flag (per RESEARCH Pitfall 2 line 406).

---

### `tests/analyst/test_analyst_e2e.py` (test, E2E CLI)

**Analog:** `tests/test_loader_activity.py` (full-pipeline tests; no analog for invoking `main()` directly yet).

**Pattern:** Invoke `app.analyst.__main__.main(argv=...)` directly with a list of args. Assert:
- Exit code 0 on success, 5 on refusal
- `data/runs/<ts>/situacao.json` exists
- `data/situacao-latest.json` exists and equals the run file
- stdout is valid JSON (`json.loads(captured.out)`)

Use `tmp_path` for `--output-root`. Use `fresh_db` for `--db`. Use `tests/fixtures/pilares_sample.yaml` for `--pilares`.

---

### `tests/fixtures/pilares_sample.yaml` (fixture)

**Analog:** `tests/fixtures/activity_sample.json` (existing canonical fixture, referenced as `CANONICAL_FIXTURE = Path("tests/fixtures/activity_sample.json")` in test_loader_activity.py:20).

**Pattern:** Minimal valid YAML matching `references/pilares.yaml` shape but with predictable keywords so test assertions are stable. Reference it at module-top:
```python
CANONICAL_PILARES = Path("tests/fixtures/pilares_sample.yaml")
```

---

## Shared Patterns

### Module Docstring Style (apply to ALL new `app/analyst/*.py` files)

**Source:** `app/loaders/activity.py:1-8` + `app/scrapers/atomic.py:1`

Every module starts with a triple-quoted pt-BR docstring naming the decision IDs it implements:
```python
"""Activity loader — JSON path -> SQLite via app.repo. Pure ETL, no browser.

D-04: stage 2 of 2-step pipeline (scraper -> JSON -> loader -> SQLite).
      Este modulo NAO importa playwright nem nada de scraping.
D-10: novo modulo, entrypoint load_activity_json -> LoadReport.
D-11: snapshot dedupe semantico via repo.record_metric_snapshot (choke-point).
D-12: comments idempotent via repo.insert_comment (INSERT OR IGNORE).
"""
```

**Apply to analyst modules** — name the D-2a-* IDs each module implements. Example for `pillars.py`:
```python
"""Pillar classification — regex em keywords (D-2a-01) + backfill theme NULL (D-2a-02).

Keywords carregadas de references/pilares.yaml (D-2a-03).
"""
```

### `from __future__ import annotations` (apply to ALL new `.py` files)

**Source:** `app/scrapers/atomic.py:2`, `app/repo.py:6`, `tests/conftest.py:2`

Every new module — source and test — starts with this import after the docstring. Project-wide convention.

### Connection Lifecycle (apply to ALL modules opening SQLite)

**Source:** `app/repo.py:24-32` (`_connect`) + `app/repo.py:158-183` (try/finally usage)

- Import `from app.repo import _connect` — never create a new `sqlite3.connect()` call in analyst code.
- Always wrap in `try:` / `finally: conn.close()`.
- Always parameterized queries (`?` placeholders, never f-strings — RESEARCH §"Known Threat Patterns" line 884).
- `conn.commit()` before close on any write.
- `conn.row_factory = sqlite3.Row` is already set by `_connect`.

### Path-Argument Validation (apply to `__main__.py`)

**Source:** `scripts/load_run.py:23-33` (`_validate_output_path`)

Reuse the same shape for `--db`, `--pilares`, `--output-root`. T-03 mitigation is project-wide.

### Frozen Dataclass + Property Helpers (apply to `SituacaoReport`)

**Source:** `app/loaders/activity.py:24-36` (`LoadReport`)

- `@dataclass(frozen=True)`
- Default value for every field
- `@property` for derived booleans (e.g., `is_refused` mirroring `succeeded`)
- Test the frozen contract: `tests/test_loader_activity.py:175-181` shows `pytest.raises(dataclasses.FrozenInstanceError)` pattern

### Test File Header + Fixture Reuse

**Source:** `tests/test_view_post_engagement.py:1-17` + `tests/test_loader_activity.py:1-20`

```python
"""Testes da VIEW post_engagement (METRICS-03).

Cobertura:
  - [bullet list of behaviors covered]

Fixture `fresh_db` vem de tests/conftest.py.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
```

Plus the canonical-fixture-path constant when used:
```python
CANONICAL_FIXTURE = Path("tests/fixtures/activity_sample.json")
```

**Apply to analyst tests:** Always cite which decision IDs / requirements are covered in the docstring. Always import `from __future__ import annotations`.

### SQL Date Arithmetic (apply everywhere days-diff is needed)

**Source:** `app/db/schema.sql` (VIEW `post_engagement`) + RESEARCH §"Don't Hand-Roll" line 337

Always `julianday('now') - julianday(col)` in SQL. Never `datetime.fromisoformat()` for date math in Python (Pitfall 8 + the `Z`-suffix workaround already in `repo.py:170-171` is proof this is fragile).

### Atomic JSON Write (apply to `report.py`)

**Source:** `app/scrapers/atomic.py:10-29` — RESEARCH §"Architectural Responsibility Map" line 101 explicitly approves reuse for analyst (does not cross D-04 boundary).

```python
from app.scrapers.atomic import write_json_atomic
write_json_atomic(run_dir / "situacao.json", asdict(situacao_report))
```

### Frozenset Constants for Validation

**Source:** `app/repo.py:16-17` (`VALID_DRAFT_STATUSES`, `VALID_MEDIA_TYPES`)

Use `frozenset({...})` for any immutable set of valid string values (stopwords, valid pilar names, etc.). O(1) lookup + safe-by-construction.

---

## No Analog Found

None. Every file has a strong precedent in P1. The analyst package is built entirely from patterns already proven in:
- `app/loaders/activity.py` (loader + report dataclass)
- `app/repo.py` (DB gateway + connection lifecycle + parameterized SQL)
- `app/scrapers/atomic.py` (atomic JSON write — reusable directly)
- `scripts/load_run.py` (thin CLI wrapper)
- `tests/conftest.py` + `tests/test_*` (pytest layout + fresh_db fixture)

The ONLY new patterns introduced in P2a (not present in P1) are:
1. **Cross-midnight time-range matching** (`window.py`) — RESEARCH Pitfall 1 provides the canonical solution; no project analog needed because the problem is novel.
2. **Two-tier refusal check** (`refusal.py`) — RESEARCH Pattern 3 is the template; early-return guards from `loaders/activity.py:55-69` are the stylistic analog.
3. **YAML config load + schema validation** (`pillars.py:load_pilares`) — no YAML usage in P1; `yaml.safe_load` + manual schema validation per RESEARCH §"Security Domain" is the template.

These three deltas are well-specified in RESEARCH.md; the planner can lift code directly from Patterns A/B/C/D and Pitfalls 1, 2, 5, 6, 8 sections.

---

## Metadata

**Analog search scope:**
- `app/` (repo.py, loaders/, scrapers/, db/, __init__.py files)
- `scripts/` (load_run.py, init_db.py, setup_session.py, scrape_my_activity.py)
- `tests/` (conftest.py, test_repo_smoke.py, test_view_post_engagement.py, test_atomic_write.py, test_loader_activity.py, test_extract_posts.py)
- `references/` (dom-selectors.md as YAML-adjacent precedent)
- `linkedin-content-manager/references/` (perfil.md as keyword source)

**Files scanned:** 17 source files read fully or via targeted grep.

**Pattern extraction date:** 2026-05-15

**Key insight (verbatim from RESEARCH §"Don't Hand-Roll" line 346):**
> ~80% of this phase is glue between SQL aggregations and a JSON dataclass. Don't reinvent any of the dependencies — every single tool needed is already in the stack from P0/P1.

The pattern map confirms this: every analyst file has a P1 precedent within 3 imports of reuse. The planner should default to "import from existing module" before "implement new helper" in every action item.
