# Phase 1: Coleta funcional - Pattern Map

**Mapped:** 2026-05-14
**Files analyzed:** 16 (5 new code, 5 new tests, 3 new config/doc, 3 modifications)
**Analogs found:** 16 / 16 (every new file has a closest in-repo analog)

---

## File Classification

| New/Modified File | Status | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|--------|------|-----------|----------------|---------------|
| `scripts/scrape_my_activity.py` | MODIFY | scraper / CLI | browser-read + writes JSON | self (esqueleto ja existe) | exact |
| `app/loaders/activity.py` | NEW | loader (pure ETL) | reads JSON, writes SQLite, returns DTO | `app/repo.py` (repo functions) + `scripts/init_db.py` (file→sqlite I/O shape) | role-match |
| `scripts/load_run.py` | NEW | CLI thin wrapper | argparse → calls loader | `scripts/init_db.py` (argparse + Path + return-int main) | exact |
| `app/db/schema.sql` | MODIFY | DDL / schema | declarative SQL | self (add VIEW + index) | exact |
| `app/repo.py` | MODIFY | gateway SQLite | parametrized SQL writes | self (add `insert_comment`, gut `record_metrics`) | exact |
| `tests/test_loader_activity.py` | NEW | unit test (loader) | pytest fixture → loader call → DB assert | `tests/test_repo_smoke.py` (fresh_db fixture + AAA) | exact |
| `tests/test_dom_selectors_live.py` | NEW | live test (live marker) | Playwright persistent ctx → DOM assertion | `scripts/setup_session.py` (persistent_context bootstrap) + `tests/test_repo_smoke.py` (pytest shape) | role-match |
| `tests/test_extract_posts.py` | NEW | unit test (DOM mock) | pytest + Playwright `page.set_content` (mock HTML) → `_extract_posts` call | `tests/test_repo_smoke.py` (AAA shape) | partial (no DOM-mock analog exists) |
| `tests/test_atomic_write.py` | NEW | unit test (crash simulation) | pytest + tmp_path + monkeypatch → atomic write helper | `tests/test_repo_smoke.py` (tmp_path fixture usage) | role-match |
| `tests/test_view_post_engagement.py` | NEW | unit test (SQL view) | pytest + fresh_db → INSERT snapshots → SELECT VIEW → assert | `tests/test_repo_smoke.py` (fresh_db + direct SQL exec on lines 12-20) | exact |
| `tests/conftest.py` | NEW | pytest fixture module | pytest fixture sharing | `tests/test_repo_smoke.py:12-20` (inline `fresh_db` to extract) | exact |
| `tests/fixtures/activity_sample.json` | NEW | test fixture (data) | static JSON | (none in repo) — derive shape from scraper docstring `scripts/scrape_my_activity.py:19-30` | role-match |
| `pyproject.toml` | NEW | tool config | declarative TOML | `requirements.txt` (only existing tool-config) — pattern from RESEARCH.md §Pattern 4 | partial |
| `references/dom-selectors.md` | NEW | doc (human) | markdown reference table | `app/db/schema.sql` (in-repo "declarative reference" pattern with comments) | partial (no doc analog) |
| `app/loaders/__init__.py` | NEW | package marker | empty | `tests/__init__.py` (empty marker) | exact |

---

## Pattern Assignments

### `scripts/scrape_my_activity.py` (MODIFY — scraper / CLI)

**Analog:** self (preserva esqueleto). Patterns ja presentes a manter; patterns a ADICIONAR.

**Imports pattern** (existing, lines 32-41 — KEEP):
```python
from __future__ import annotations

import argparse
import json
import logging
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
```

**Logger pattern** (existing, lines 43-47 — KEEP):
```python
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("scrape_my_activity")
```

**Circuit breaker pattern** (existing, lines 51-99 — KEEP + REUSE pre/post comment expansion):
```python
ABORT_URL_PATTERNS = ["/checkpoint/challenge", "/authwall", ...]
CHALLENGE_TEXT_PATTERNS = ["verificacao de seguranca", ...]

def _check_circuit_breaker(page) -> str | None:
    url = page.url
    for pat in ABORT_URL_PATTERNS:
        if pat in url:
            return f"url_{pat.strip('/').replace('/', '_')}"
    ...
```
Per CONTEXT.md `<code_context>` line 195: **call this BEFORE and AFTER comment expansion** (LinkedIn triggers challenge after N interactions).

**Persistent context launch** (existing, lines 134-140 — KEEP):
```python
with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        user_data_dir=str(PROFILE_DIR),
        headless=headless,
        viewport={"width": 1280, "height": 1024},
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
```

**JSON write (existing line 164 — REPLACE with atomic per-post):**
```python
# CURRENT (replace):
output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

# NEW pattern (per RESEARCH.md Pitfall 2 / lines 459-471 — D-05 save-as-you-go):
def _atomic_write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    data = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
    try:
        os.write(fd, data)
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(tmp, path)  # atomic on Win/POSIX 3.3+
```

**`_extract_posts` skeleton** (replace stub at line 102-114). Source pattern: RESEARCH.md §Code Examples Example 1 (lines 562-644). Use **Playwright Locators**, not `query_selector`:
```python
cards = page.locator("div.feed-shared-update-v2[data-urn*='activity']")
n = cards.count()
for i in range(n):
    card = cards.nth(i)
    # critico (D-03): urn, text, posted_at, url → raise _CriticalFieldMissing
    # secundario (D-03): media_type, reactions, comments, shares → null + warning
    post = _parse_card(card, comment_limit=comment_limit)
    on_post_extracted(post)  # atomic write callback
```

**Mojibake fixer pattern** (existing, lines 69-83 — KEEP; apply to post text + comment text + author per CONTEXT.md `<code_context>` line 197):
```python
def _un_mojibake(s: str | None) -> str:
    if not s or "Ã" not in s:
        return s
    try:
        candidate = s.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s
    if candidate.count("Ã") < s.count("Ã"):
        return candidate
    return s
```

**CLI/argparse pattern** (existing, lines 169-176 — EXTEND with `--comment-limit`):
```python
ap = argparse.ArgumentParser()
ap.add_argument("--profile-slug", required=True)
ap.add_argument("--max-scrolls", type=int, default=5)
ap.add_argument("--output", type=Path, default=Path("runs/latest/activity.json"))
ap.add_argument("--headless", action="store_true")
ap.add_argument("--comment-limit", type=int, default=50)  # D-08 NEW
```

---

### `app/loaders/activity.py` (NEW — loader / pure ETL)

**Analog:** `app/repo.py` (lines 1-32 imports + connection pattern; lines 37-68 upsert pattern). Loader is *consumer* of repo functions but follows same module shape.

**Imports pattern** (copy from `app/repo.py:1-12`):
```python
"""Activity loader — JSON path → SQLite via app.repo. Pure ETL, no browser."""
from __future__ import annotations

import json
import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any

from app import repo

log = logging.getLogger(__name__)
```

**Frozen DTO pattern** (RESEARCH.md §Pattern 3 lines 317-336 + ECC `python/coding-style.md` Immutability rule):
```python
@dataclass(frozen=True)
class LoadReport:
    posts_upserted: int = 0
    metrics_appended: int = 0
    metrics_skipped_duplicate: int = 0
    comments_inserted: int = 0
    comments_skipped_duplicate: int = 0
    warnings: tuple[str, ...] = ()   # tuple, not list — frozen-safe
    aborted_reason: str | None = None

    @property
    def succeeded(self) -> bool:
        return self.aborted_reason is None
```
**Note:** D-10 lists `warnings: list[str]`; planner should keep API contract but internal storage is `tuple` to satisfy `frozen=True`.

**Connection pattern** (copy from `app/repo.py:24-32`):
```python
def _connect(db_path: Path) -> sqlite3.Connection:
    if not db_path.exists():
        raise FileNotFoundError(f"DB nao existe em {db_path}. Rode `python scripts/init_db.py`.")
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn
```

**Snapshot dedupe pattern** (RESEARCH.md §Pitfall 3 lines 481-501 — D-11):
```python
def _append_or_skip_metric(conn, post_id: str, vals: tuple, window_hours: int) -> str:
    cur = conn.execute(
        "SELECT reactions, comments, shares, impressions, captured_at "
        "FROM post_metrics WHERE post_id=? ORDER BY captured_at DESC LIMIT 1",
        (post_id,),
    )
    row = cur.fetchone()
    if row and _within_window(row["captured_at"], window_hours) and tuple(row[i] for i in range(4)) == vals:
        return "skipped"
    conn.execute(
        "INSERT INTO post_metrics(post_id, captured_at, reactions, comments, shares, impressions) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (post_id, _now_iso(), *vals),
    )
    return "appended"
```

**Entrypoint signature** (D-10 contract):
```python
def load_activity_json(
    json_path: Path,
    db_path: Path,
    *,
    dedupe_window_hours: int = 24,
) -> LoadReport:
    ...
```

---

### `scripts/load_run.py` (NEW — CLI thin wrapper)

**Analog:** `scripts/init_db.py` (entire file is the template — argparse + Path + `main() -> int` + `sys.exit(main())`).

**Full pattern to mirror** (copy structure from `scripts/init_db.py:1-34`):
```python
"""Thin CLI sobre app.loaders.activity.load_activity_json.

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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, required=True, help="path para activity.json")
    ap.add_argument("--db", type=Path, default=Path("data/linkedin.sqlite3"))
    ap.add_argument("--dedupe-window-hours", type=int, default=24)
    args = ap.parse_args()

    report = load_activity_json(args.run, args.db, dedupe_window_hours=args.dedupe_window_hours)
    log.info("Load report: %s", report)
    return 0 if report.succeeded else 4


if __name__ == "__main__":
    sys.exit(main())
```

**Conventions reused from `init_db.py`:**
- `from __future__ import annotations` (line 7)
- `ap = argparse.ArgumentParser()` + `args = ap.parse_args()` (lines 16-19)
- `Path` type annotations on argparse args (line 17)
- `def main() -> int:` returns exit code (line 15)
- `if __name__ == "__main__": sys.exit(main())` (lines 33-34)

---

### `app/db/schema.sql` (MODIFY — DDL / schema)

**Analog:** self (lines 1-88). Add VIEW idempotente + index.

**Existing patterns to preserve:**
- `CREATE TABLE IF NOT EXISTS` idempotent DDL (lines 9, 22, 35) → use same for VIEW
- `PRAGMA journal_mode = WAL; PRAGMA foreign_keys = ON;` (lines 5-6) — already in file
- Index pattern (lines 85-87)

**Pattern to ADD** (D-09 + RESEARCH.md §Pattern 2 lines 264-298):
```sql
-- VIEW: engagement_rate computed from latest snapshot per post.
-- Formula (D-09, calibratable in P6 by editing this single line):
--   (reactions + 5*comments + 10*shares) / MAX(COALESCE(impressions, 0), 100)
CREATE VIEW IF NOT EXISTS post_engagement AS
WITH latest AS (
    SELECT
        post_id,
        reactions, comments, shares, impressions, captured_at,
        ROW_NUMBER() OVER (
            PARTITION BY post_id
            ORDER BY captured_at DESC
        ) AS rn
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

**Existing index already supports this VIEW efficiently:** `idx_metrics_captured ON post_metrics(captured_at DESC)` (line 86).

---

### `app/repo.py` (MODIFY — gateway SQLite)

**Analog:** self. Patterns to PRESERVE + targeted changes.

**Existing parametrized SQL pattern to mirror for `insert_comment`** (`app/repo.py:37-68` `upsert_post`):
```python
def upsert_post(post_id: str, *, url, posted_at, text, media_type, ..., db_path) -> None:
    if media_type not in VALID_MEDIA_TYPES:
        raise ValueError(f"media_type invalido: {media_type}")
    conn = _connect(db_path)
    try:
        conn.execute(
            """
            INSERT INTO posts (...)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(post_id) DO UPDATE SET ...
            """,
            (post_id, url, posted_at, text, media_type, ...),
        )
        conn.commit()
    finally:
        conn.close()
```

**Pattern to ADD — `insert_comment`** (D-12 idempotency via `INSERT OR IGNORE`, mirrors `upsert_post` shape):
```python
def insert_comment(
    comment_id: str,
    *,
    post_id: str,
    author: str | None,
    text: str,
    posted_at: str | None,
    reactions: int = 0,
    is_reply: int = 0,  # D-07: always 0 in v1
    db_path: Path = DEFAULT_DB_PATH,
) -> bool:
    """Returns True if inserted, False if duplicate (PK collision)."""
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

**Pattern to MODIFY — `record_metrics`** (current lines 139-163; per D-09 + RESEARCH.md anti-pattern line 385-386):
- DELETE lines 148-150 (`engagement = ...` block — computation moves to SQL VIEW)
- CHANGE line 155 `INSERT OR REPLACE` → `INSERT` plain (dedupe moves to loader per D-11)
- DROP `engagement_rate` parameter from INSERT (let column default to NULL legacy)

```python
def record_metrics(post_id: str, *, reactions=0, comments=0, shares=0, impressions=None, db_path=DEFAULT_DB_PATH) -> None:
    conn = _connect(db_path)
    try:
        conn.execute(
            """
            INSERT INTO post_metrics
            (post_id, captured_at, reactions, comments, shares, impressions)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (post_id, _now_iso(), reactions, comments, shares, impressions),
        )
        conn.commit()
    finally:
        conn.close()
```

---

### `tests/test_loader_activity.py` (NEW — unit test loader)

**Analog:** `tests/test_repo_smoke.py` (lines 1-57). Identical fixture + AAA structure; substitute target = loader.

**Imports + fixture pattern** (copy from `tests/test_repo_smoke.py:1-20`):
```python
"""Unit tests for app.loaders.activity. No browser, no LinkedIn."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from app import repo
from app.loaders.activity import load_activity_json, LoadReport

# fresh_db now comes from tests/conftest.py (extracted from test_repo_smoke)
```

**AAA test pattern** (mirror `tests/test_repo_smoke.py:39-56`):
```python
def test_loader_upserts_posts_idempotent(fresh_db: Path, tmp_path: Path) -> None:
    # Arrange
    sample = tmp_path / "activity.json"
    sample.write_text(json.dumps({
        "scraped_at": "2026-05-14T10:00:00Z",
        "profile": "x",
        "count": 1,
        "posts": [{"post_id": "urn:li:activity:1", "url": "...", ...}],
    }), encoding="utf-8")

    # Act
    report = load_activity_json(sample, fresh_db)

    # Assert
    assert report.posts_upserted == 1
    assert report.aborted_reason is None
    rows = repo.list_posts(db_path=fresh_db)
    assert len(rows) == 1
```

**Tests required (per VALIDATION.md):**
- `test_metric_appended` — METRICS-01
- Idempotent re-run = 0 new posts (METRICS-02)
- `test_dedupe_skips_within_window` (D-11)
- `test_dedupe_appends_when_values_change` (D-11)
- `test_comment_insert_or_ignore` (D-12 / SCRAPE-03 loader path)

---

### `tests/test_dom_selectors_live.py` (NEW — live test, marker-gated)

**Analog:** `scripts/setup_session.py` (lines 22-50) for Playwright bootstrap + `tests/test_repo_smoke.py` for pytest shape.

**Full pattern from RESEARCH.md §Pattern 4 Example (lines 360-379):**
```python
"""Live DOM selector tests. Requires authenticated browser (run setup_session.py first).

Run with: pytest -m live tests/test_dom_selectors_live.py
"""
from __future__ import annotations

from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

PROFILE_DIR = Path(".browser_profile").resolve()
PROFILE_SLUG = "matheuszacche"  # parametrize via env if needed


@pytest.fixture(scope="module")
def live_page():
    if not PROFILE_DIR.exists():
        pytest.skip("run `python scripts/setup_session.py` first")
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=False,
            viewport={"width": 1280, "height": 1024},
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(f"https://www.linkedin.com/in/{PROFILE_SLUG}/recent-activity/all/")
        page.wait_for_load_state("domcontentloaded")
        yield page
        ctx.close()


@pytest.mark.live
def test_post_card_locator_finds_at_least_one(live_page):
    """SCRAPE-01: post card selector returns >=1 element."""
    cards = live_page.locator("div.feed-shared-update-v2[data-urn*='activity']")
    assert cards.count() >= 1, "post card selector broke — update references/dom-selectors.md"


@pytest.mark.live
def test_comments_expander(live_page):
    """SCRAPE-03: comments-expand trigger exists on at least one card."""
    # ... per D-02 item 3
```

**Persistent context bootstrap pattern from `scripts/setup_session.py:34-40`:**
```python
ctx = p.chromium.launch_persistent_context(
    user_data_dir=str(PROFILE_DIR),
    headless=False,
    viewport={"width": 1280, "height": 800},
)
page = ctx.pages[0] if ctx.pages else ctx.new_page()
```

---

### `tests/test_extract_posts.py` (NEW — unit test, DOM mock)

**Analog:** `tests/test_repo_smoke.py` (shape) — no DOM-mock analog in repo, so use **Playwright `page.set_content(html)`** with HTML string fixtures inline in the test file. This avoids HTML-fixture-on-disk decay (CONTEXT.md D-01 rationale).

**Pattern:**
```python
"""Unit tests for _extract_posts using Playwright with mocked HTML.

Does NOT touch LinkedIn — uses page.set_content() with sample DOM.
"""
from __future__ import annotations

import pytest
from playwright.sync_api import sync_playwright

from scripts.scrape_my_activity import _extract_posts


SAMPLE_HTML_ONE_POST = """
<html><body>
  <div class="feed-shared-update-v2" data-urn="urn:li:activity:7012345">
    <div class="update-components-text">Hello world</div>
    <time datetime="2026-05-12T14:00:00Z"></time>
    <span class="social-details-social-counts__reactions-count">42</span>
  </div>
</body></html>
"""


def test_extract_posts_parses_critical_fields():
    # Arrange
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_content(SAMPLE_HTML_ONE_POST)

        # Act
        posts = _extract_posts(page, comment_limit=50)

        # Assert
        browser.close()

    assert len(posts) == 1
    assert posts[0]["post_id"] == "urn:li:activity:7012345"
    assert posts[0]["text"] == "Hello world"


def test_extract_posts_raises_on_missing_urn():
    # SCRAPE-02 / D-03: critical field missing → raise
    ...
```

**Pattern reused from `tests/test_repo_smoke.py:23-56`:** AAA structure, descriptive test names, `def test_<behavior>():`.

---

### `tests/test_atomic_write.py` (NEW — unit test, crash simulation)

**Analog:** `tests/test_repo_smoke.py` (tmp_path fixture usage on lines 13-20).

**Pattern:**
```python
"""SCRAPE-04: atomic write survives mid-process crash."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from scripts.scrape_my_activity import _atomic_write_json  # to be extracted


def test_atomic_write_replaces_existing_file(tmp_path: Path) -> None:
    # Arrange
    target = tmp_path / "activity.json"
    target.write_text('{"old": true}', encoding="utf-8")

    # Act
    _atomic_write_json(target, {"new": True, "posts": []})

    # Assert
    assert json.loads(target.read_text(encoding="utf-8")) == {"new": True, "posts": []}
    assert not (tmp_path / "activity.json.tmp").exists()  # tmp cleaned


def test_atomic_write_survives_simulated_crash_after_tmp(tmp_path, monkeypatch) -> None:
    # Arrange: simulate crash by raising before os.replace
    target = tmp_path / "activity.json"
    target.write_text('{"old": true}', encoding="utf-8")

    real_replace = os.replace
    def crash_before_replace(*args, **kwargs):
        raise RuntimeError("simulated crash")
    monkeypatch.setattr(os, "replace", crash_before_replace)

    # Act
    with pytest.raises(RuntimeError):
        _atomic_write_json(target, {"new": True})

    # Assert: original file intact (NOT corrupted by partial write)
    assert json.loads(target.read_text(encoding="utf-8")) == {"old": True}
```

**Pattern reused:** `tmp_path` builtin fixture (same as `tests/test_repo_smoke.py:13`).

---

### `tests/test_view_post_engagement.py` (NEW — unit test SQL view)

**Analog:** `tests/test_repo_smoke.py:12-20` (fresh_db fixture pattern for direct SQL execution).

**Pattern:**
```python
"""METRICS-03: VIEW post_engagement applies formula on latest snapshot per post."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest


def test_view_uses_latest_snapshot_only(fresh_db: Path) -> None:
    # Arrange
    conn = sqlite3.connect(fresh_db)
    conn.execute(
        "INSERT INTO posts (post_id, posted_at, text, scraped_at) VALUES (?, ?, ?, ?)",
        ("urn:li:activity:1", "2026-05-10T10:00:00Z", "hi", "2026-05-10T10:00:00Z"),
    )
    # Older snapshot
    conn.execute(
        "INSERT INTO post_metrics(post_id, captured_at, reactions, comments, shares, impressions) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        ("urn:li:activity:1", "2026-05-10T10:00:00Z", 10, 1, 0, 1000),
    )
    # Newer snapshot
    conn.execute(
        "INSERT INTO post_metrics(post_id, captured_at, reactions, comments, shares, impressions) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        ("urn:li:activity:1", "2026-05-12T10:00:00Z", 50, 5, 2, 2000),
    )
    conn.commit()

    # Act
    row = conn.execute("SELECT reactions, comments, shares, engagement_rate FROM post_engagement WHERE post_id=?",
                       ("urn:li:activity:1",)).fetchone()
    conn.close()

    # Assert: latest snapshot won, formula applied
    assert row[0] == 50  # reactions from latest
    # (50 + 5*5 + 10*2) / max(2000, 100) = 95 / 2000
    assert row[3] == pytest.approx(95 / 2000)


def test_view_handles_null_impressions_with_floor_100(fresh_db: Path) -> None:
    # Per D-09 formula: NULLIF(MAX(COALESCE(impressions, 0), 100), 0) → floor 100
    ...
```

**Fixture reuse:** `fresh_db` from `tests/conftest.py` (extracted from `tests/test_repo_smoke.py:12-20`).

---

### `tests/conftest.py` (NEW — pytest fixtures)

**Analog:** `tests/test_repo_smoke.py:12-20` — extract inline fixture verbatim.

**Pattern (lift from `tests/test_repo_smoke.py:12-20` and delete from there):**
```python
"""Shared pytest fixtures for the test suite."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest


@pytest.fixture()
def fresh_db(tmp_path: Path) -> Path:
    """Provision an empty DB with the current schema applied. Per-test isolation."""
    db = tmp_path / "test.sqlite3"
    schema_sql = Path("app/db/schema.sql").read_text(encoding="utf-8")
    conn = sqlite3.connect(db)
    conn.executescript(schema_sql)
    conn.commit()
    conn.close()
    return db
```

**After extraction:** `tests/test_repo_smoke.py:12-20` is deleted (fixture moves to conftest). The fixture name `fresh_db` stays the same so `test_repo_smoke.py` keeps working unmodified beyond that delete.

---

### `tests/fixtures/activity_sample.json` (NEW — test data fixture)

**Analog:** No JSON fixture in repo. Derive shape from `scripts/scrape_my_activity.py:19-30` (docstring documenting output shape).

**Pattern (shape from `scripts/scrape_my_activity.py:19-30` + extended for D-07 comments):**
```json
{
  "scraped_at": "2026-05-14T10:00:00Z",
  "profile": "matheuszacche",
  "count": 3,
  "posts": [
    {
      "post_id": "urn:li:activity:7012345001",
      "url": "https://www.linkedin.com/feed/update/urn:li:activity:7012345001/",
      "posted_at": "2026-05-12T14:00:00Z",
      "text": "Post de texto puro.",
      "media_type": "text",
      "reactions": 42,
      "comments": 7,
      "shares": 1,
      "impressions": null,
      "comments_list": [
        {"comment_id": "urn:li:comment:1", "author": "Fulano", "text": "Show!", "posted_at": "...", "reactions": 2, "is_reply": 0}
      ]
    },
    {"post_id": "urn:li:activity:7012345002", "media_type": "image", ...},
    {"post_id": "urn:li:activity:7012345003", "media_type": "video", ...}
  ]
}
```

Three posts (text/image/video) per VALIDATION.md Wave 0 line 77.

---

### `pyproject.toml` (NEW — pytest config + markers)

**Analog:** `requirements.txt` is closest in-repo tool config. Pattern from RESEARCH.md §Pattern 4 (lines 348-358).

**Full file pattern:**
```toml
[tool.pytest.ini_options]
minversion = "8.0"
addopts = "-ra -q --strict-markers -m 'not live'"
testpaths = ["tests"]
markers = [
    "live: requires authenticated LinkedIn browser session via setup_session.py (run with: pytest -m live)",
]

[tool.ruff]
line-length = 100
target-version = "py313"

[tool.black]
line-length = 100
target-version = ["py313"]
```

Per CLAUDE.md: Python 3.13+, ruff + black + pytest already in `requirements.txt:20-23`.

---

### `references/dom-selectors.md` (NEW — human doc)

**Analog:** No doc-only file in repo (`.planning/*.md` are planning docs, not in-repo references). Closest "declarative reference" pattern is `app/db/schema.sql` (commented declarative DDL). For markdown shape, mirror table style used in `.planning/phases/01-coleta-funcional/01-RESEARCH.md` §Phase Requirements.

**Pattern (per D-01 — populated by spike):**
```markdown
# LinkedIn DOM Selectors — Phase 1 Spike Output

**Last validated:** YYYY-MM-DD via `pytest -m live`
**Profile sampled:** matheuszacche
**LinkedIn build hash:** (from `x-li-page-instance` header if available)

## Surface 1: Post card on /recent-activity/all/

| Property | Selector | Notes |
|----------|----------|-------|
| Card root | `div.feed-shared-update-v2[data-urn*='activity']` | Filters out `ugcPost`/`share` URNs (Pitfall 7) |
| URN attribute | `[data-urn]` on root | Critical (D-03) — raise if missing |
| Post text | `div.update-components-text` | Critical (D-03) |
| Timestamp | `time[datetime]` (use `datetime` attribute) | Critical (D-03) |

### Sample DOM snippet
```html
<div class="feed-shared-update-v2" data-urn="urn:li:activity:7012345">
  <div class="update-components-text">...</div>
  <time datetime="2026-05-12T14:00:00Z">2d</time>
</div>
```

## Surface 2: Metrics container
...

## Surface 3: Comments expander
...

## Surface 4: End-of-list sentinel
...
```

---

### `app/loaders/__init__.py` (NEW — package marker)

**Analog:** `tests/__init__.py` (empty marker file — confirmed via `ls`). Single-pattern, empty file.

---

## Shared Patterns

### Atomic File Write (apply: scraper, any per-post writer)
**Source:** RESEARCH.md §Pitfall 2 (lines 459-471). No existing analog — pattern from research.
**Apply to:** `scripts/scrape_my_activity.py` (save-as-you-go per D-05), tested by `tests/test_atomic_write.py`.
```python
fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
try:
    os.write(fd, data)
    os.fsync(fd)        # durability before replace
finally:
    os.close(fd)
os.replace(tmp, path)   # atomic on Win/POSIX 3.3+
```

### SQLite Connection + Foreign Keys + Row Factory
**Source:** `app/repo.py:24-32` (`_connect`)
**Apply to:** `app/loaders/activity.py` (loader opens its own connection per transaction)
```python
conn = sqlite3.connect(db_path)
conn.row_factory = sqlite3.Row
conn.execute("PRAGMA foreign_keys = ON")
```

### Parametrized SQL + Try/Finally Close
**Source:** `app/repo.py:50-68` (`upsert_post`)
**Apply to:** All SQL writes in `app/loaders/activity.py`, new `repo.insert_comment`
```python
conn = _connect(db_path)
try:
    conn.execute("INSERT ... VALUES (?, ?, ?)", (a, b, c))
    conn.commit()
finally:
    conn.close()
```
Never f-string SQL values (per ECC `python/security.md` + `common/security.md`).

### Frozen Dataclass DTO
**Source:** ECC `python/coding-style.md` Immutability section + RESEARCH.md §Pattern 3 + D-10
**Apply to:** `app/loaders/activity.py` `LoadReport`
```python
@dataclass(frozen=True)
class LoadReport:
    ... = 0
    warnings: tuple[str, ...] = ()  # tuple, not list — frozen-safe
```

### Logging (never `print`)
**Source:** `scripts/scrape_my_activity.py:43-47` (basicConfig + named logger)
**Apply to:** All new modules in `app/loaders/`, `scripts/load_run.py`
```python
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)
```
**Exception:** `scripts/init_db.py:29` uses `print` for "OK" status (CLI feedback). `scripts/setup_session.py` also uses `print` for interactive prompts. Both are user-facing CLI confirmations — acceptable for the same use case in `load_run.py` if needed, but prefer `log.info`.

### Circuit Breaker (live scraper only)
**Source:** `scripts/scrape_my_activity.py:51-99` (`ABORT_URL_PATTERNS`, `CHALLENGE_TEXT_PATTERNS`, `_check_circuit_breaker`)
**Apply to:** `scripts/scrape_my_activity.py` — call **before** goto and **after** comment expansion (per CONTEXT.md line 195 + RESEARCH.md Pitfall 4)

### `from __future__ import annotations`
**Source:** every `.py` in repo (e.g. `app/repo.py:6`, `scripts/scrape_my_activity.py:32`, `tests/test_repo_smoke.py:2`)
**Apply to:** Every new `.py` file.

### CLI Exit Code Pattern
**Source:** `scripts/init_db.py:30`, `scripts/scrape_my_activity.py:176`, `scripts/setup_session.py:53`
**Apply to:** `scripts/load_run.py`
```python
def main() -> int:
    ...
    return 0  # success; 2 = config error; 3 = circuit breaker; 4 = load aborted

if __name__ == "__main__":
    sys.exit(main())
```

### Pytest AAA + tmp_path + fresh_db
**Source:** `tests/test_repo_smoke.py:12-56`
**Apply to:** All new test files
```python
def test_<descriptive_behavior>(fresh_db: Path) -> None:
    # Arrange
    ...
    # Act
    result = under_test(...)
    # Assert
    assert ...
```

### Pytest Live Marker (gated)
**Source:** RESEARCH.md §Pattern 4 (lines 340-379)
**Apply to:** `tests/test_dom_selectors_live.py`, `pyproject.toml`
```python
@pytest.mark.live
def test_<behavior>(live_page):
    ...
```
+ `pyproject.toml` `addopts = "... -m 'not live'"` + `markers = ["live: ..."]`.

---

## No Analog Found

| File | Role | Reason |
|------|------|--------|
| `tests/fixtures/activity_sample.json` | JSON test fixture | No existing fixtures dir; shape comes from `scripts/scrape_my_activity.py:19-30` docstring |
| `references/dom-selectors.md` | Human reference doc | No `references/` dir or doc-style markdown in repo; pattern is per-D-01 design |
| `pyproject.toml` (TOML structure) | Tool config | Only `requirements.txt` exists for tool config; TOML structure derived from RESEARCH.md §Pattern 4 |
| `tests/test_extract_posts.py` (DOM-mock approach) | Mock-DOM unit test | No DOM-mock test exists; using `page.set_content(html)` is the chosen pattern (avoids file-fixture decay per D-01 rationale) |

For these, planner uses RESEARCH.md §Code Examples and §Patterns sections directly.

---

## Metadata

**Analog search scope:**
- `app/` (repo.py, db/schema.sql)
- `scripts/` (init_db.py, setup_session.py, scrape_my_activity.py)
- `tests/` (test_repo_smoke.py, __init__.py)
- `requirements.txt`

**Files scanned:** 7 in-repo files (full Read). 5 docs/research files for cross-reference.
**Pattern extraction date:** 2026-05-14
**Read budget:** 1 full pass on all primary analogs + 2 targeted reads of RESEARCH.md (lines 1-300, 300-650). No re-reads.
