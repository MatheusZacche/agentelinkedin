# Phase 2b: Pipeline de drafts (strategist + critic loop) - Pattern Map

**Mapped:** 2026-05-15
**Files analyzed:** 35 (5 stage packages × ~3 files + shared infra + prompts + tests + fixtures)
**Analogs found:** 27 / 35 (8 require fresh patterns from RESEARCH.md — Anthropic SDK + LLM mocking are greenfield)

---

## File Classification

### New stage packages (mirror `app/analyst/` shape)

| New File | Role | Data Flow | Closest Analog | Match Quality |
|----------|------|-----------|----------------|---------------|
| `app/strategist/__init__.py` | package init (empty) | n/a | `app/analyst/__init__.py` (empty file, 1 line) | exact |
| `app/strategist/__main__.py` | CLI thin | request-response (file-I/O + LLM) | `app/analyst/__main__.py` | exact-shape |
| `app/strategist/strategy.py` | service / report builder | transform | `app/analyst/report.py` (build → frozen dataclass) | exact |
| `app/strategist/slug.py` | utility (pure function) | transform | `app/analyst/themes.py:tokenize` (unidecode + regex) | role-match |
| `app/copywriter/__init__.py` | package init | n/a | `app/analyst/__init__.py` | exact |
| `app/copywriter/__main__.py` | CLI thin | request-response | `app/analyst/__main__.py` | exact-shape |
| `app/copywriter/copywriter.py` | service (N=5 LLM calls) | LLM + file-I/O | `app/analyst/report.py:build` (orchestration) + Pattern A from RESEARCH (LLM) | partial |
| `app/critic/__init__.py` | package init | n/a | `app/analyst/__init__.py` | exact |
| `app/critic/__main__.py` | CLI thin | request-response | `app/analyst/__main__.py` | exact-shape |
| `app/critic/critic.py` | service (LLM scoring → JSON) | LLM + file-I/O | Pattern A + Example 2 from RESEARCH (no codebase analog for `messages.parse`) | partial |
| `app/critic/anti_patterns.py` | utility (parser) | transform | `app/analyst/pillars.py` (load+parse YAML+regex) + `app/analyst/themes.py` (unidecode+regex) | role-match |
| `app/rewriter/__init__.py` | package init | n/a | `app/analyst/__init__.py` | exact |
| `app/rewriter/__main__.py` | CLI thin + loop control | request-response (loop) | `app/analyst/__main__.py` (CLI shape) — loop logic is fresh | partial |
| `app/rewriter/rewriter.py` | service (LLM call per draft) | LLM + file-I/O | Pattern A from RESEARCH | no analog |
| `app/presenter/__init__.py` | package init | n/a | `app/analyst/__init__.py` | exact |
| `app/presenter/__main__.py` | CLI thin | request-response | `app/analyst/__main__.py` | exact-shape |
| `app/presenter/presenter.py` | service (rank + render, no LLM) | transform | `app/analyst/report.py:build` (sort + tuple compose) | role-match |

### New shared infrastructure

| New File | Role | Data Flow | Closest Analog | Match Quality |
|----------|------|-----------|----------------|---------------|
| `app/llm/__init__.py` | package init | n/a | `app/analyst/__init__.py` | exact |
| `app/llm/client.py` | infra gateway (Anthropic SDK) | LLM request-response | `app/repo.py:_connect` (gateway pattern, hide infra) — **shape only**; SDK calls are fresh | role-match (shape) |
| `app/runs/__init__.py` | package init | n/a | `app/analyst/__init__.py` | exact |
| `app/runs/manifest.py` | infra (run.json CRUD + latest copy) | file-I/O | `app/analyst/__main__.py:130-137` (run dir + atomic write + shutil.copyfile to latest) | role-match |
| `app/_io.py` | utility (extract `_print_json`) | file-I/O | `app/analyst/__main__.py:38-46` (function to extract verbatim) | exact (extraction) |

### New prompts (markdown for LLM system prompts)

| New File | Role | Data Flow | Closest Analog | Match Quality |
|----------|------|-----------|----------------|---------------|
| `prompts/strategist.md` | config (LLM system prompt) | n/a | `templates/post_brief.md` (MD template) | role-match (format) |
| `prompts/copywriter.md` | config | n/a | `templates/post_brief.md` | role-match |
| `prompts/critic.md` | config | n/a | `templates/post_brief.md` + `templates/anti_patterns.md` | role-match |
| `prompts/rewriter.md` | config | n/a | `templates/post_brief.md` | role-match |
| `prompts/presenter.md` | config | n/a | `templates/post_brief.md` | role-match |

### New test infra

| New File | Role | Data Flow | Closest Analog | Match Quality |
|----------|------|-----------|----------------|---------------|
| `tests/conftest.py` (ADD fixture) | test fixture | n/a | `tests/conftest.py` (existing — extend) + `tests/analyst/conftest.py` (populated_db pattern) | exact-shape |
| `tests/fixtures/llm_responses/*.json` | test fixture (canned data) | n/a | `tests/fixtures/activity_sample.json` (canned JSON) + `tests/fixtures/pilares_sample.yaml` | role-match |
| `tests/fixtures/situacao_minimal.json` | test fixture | n/a | `tests/fixtures/activity_sample.json` | exact (canned JSON) |
| `tests/fixtures/strategy_minimal.md` | test fixture (frontmatter MD) | n/a | none in codebase — fresh from Pattern B (RESEARCH) | no analog |
| `tests/fixtures/draft_minimal.md` | test fixture | n/a | none — fresh from Pattern B | no analog |
| `tests/test_llm_client.py` | test (LLM mock validation) | test | `tests/test_atomic_write.py` (infra unit test shape) | role-match |
| `tests/test_manifest.py` | test (atomic update + latest copy) | test | `tests/test_atomic_write.py` (atomic write tests) | exact |
| `tests/test_anti_patterns.py` | test (pure unit, no LLM) | test | `tests/analyst/test_pillars.py` (parser + regex unit test) | exact |
| `tests/test_strategist.py` | test (mocked LLM stage) | test | `tests/analyst/test_analyst_e2e.py` (CLI e2e shape) + new mock fixture | partial |
| `tests/test_copywriter.py` | test (mocked LLM stage) | test | same as test_strategist | partial |
| `tests/test_critic.py` | test (mocked LLM stage) | test | same | partial |
| `tests/test_rewriter.py` | test (loop control + mocks) | test | same | partial |
| `tests/test_presenter.py` | test (pure-Python sort) | test | `tests/analyst/test_report.py` (data shape assertions) | exact |
| `tests/test_pipeline_e2e.py` | test (integration + `@pytest.mark.live`) | test | `tests/analyst/test_analyst_e2e.py` + `tests/test_dom_selectors_live.py` (`@pytest.mark.live` precedent) | role-match |

### Modified files

| File | Modification | Reference |
|------|--------------|-----------|
| `requirements.txt` | bump `anthropic>=0.95` (already `>=0.40`); add `python-frontmatter>=1.1.0` | RESEARCH §Standard Stack |

---

## Pattern Assignments

### `app/strategist/__main__.py` (CLI thin, request-response + LLM + file-I/O)

**Analog:** `app/analyst/__main__.py` — clone the entire skeleton; replace ETL block with LLM block.

**Imports + module preamble pattern** (`app/analyst/__main__.py:1-32`):
```python
"""CLI thin wrapper sobre app.analyst.report.build.

D-04 boundary: este script NUNCA importa playwright. Pure ETL sobre SQLite.
D-2a-05: refusal JSON em stdout + exit code 5. Sucesso: JSON em stdout
         + arquivo em data/runs/<ts>/ + copy em data/situacao-latest.json.
"""
from __future__ import annotations

import argparse
import json
import logging
import shutil
import sys
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.analyst.refusal import check_db_state
from app.analyst.report import build
from app.scrapers.atomic import write_json_atomic

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("analyst")

TZ_BR = ZoneInfo("America/Sao_Paulo")

_EXIT_OK = 0
_EXIT_REFUSED = 5  # D-2a-05
```

**Adaptation for strategist:**
- Replace `from app.analyst.refusal import check_db_state` → `from app.runs.manifest import read_situacao, build_run_dir, write_manifest, copy_to_latest`
- Replace `from app.analyst.report import build` → `from app.strategist.strategy import build_strategy`
- Add `from app._io import print_json` (extracted helper — see `app/_io.py` section)
- Add `_EXIT_FAILED = 1` for LLM failures (RESEARCH Pitfall 2)

**Path validation pattern** (`app/analyst/__main__.py:49-63`) — **copy verbatim** to validate `--situacao`, `--brief`, `--run` flags:
```python
def _validate_path_argument(p: Path) -> Path:
    """T-2a-06 soft mitigation: resolve path e checa scope (workspace ou home)."""
    resolved = p.resolve()
    root = Path.cwd().resolve()
    home = Path.home().resolve()
    if not (
        str(resolved).startswith(str(root))
        or str(resolved).startswith(str(home))
    ):
        raise ValueError(f"path fora do workspace/home: {p}")
    return resolved
```

**Argparse + run-dir pattern** (`app/analyst/__main__.py:74-137`):
```python
parser = argparse.ArgumentParser(
    prog="python -m app.analyst",
    description="Analyst: le DB e emite situacao.json (RZON-01)",
)
parser.add_argument("--db", type=Path, default=Path("data/linkedin.sqlite3"), help="...")
# ...
args = parser.parse_args(argv)

# Refusal check FIRST
state, info = check_db_state(db_path)
if state != "ok":
    payload = {"status": "refused", "reason": state, ...}
    _print_json(payload)
    return _EXIT_REFUSED

# Build report
now = datetime.now(TZ_BR)
report = build(db_path, pilares_path, now, top_k=args.top_k)
payload = asdict(report)

# Atomic write em data/runs/<YYYY-MM-DD-HHMMSS>/situacao.json
timestamp = now.strftime("%Y-%m-%d-%H%M%S")
run_dir = output_root / "runs" / timestamp
run_dir.mkdir(parents=True, exist_ok=True)
situacao_target = run_dir / "situacao.json"
write_json_atomic(situacao_target, payload)

# Copy para latest (D-2a-09 — copy, nao symlink, Windows compat)
latest_path = output_root / "situacao-latest.json"
shutil.copyfile(situacao_target, latest_path)
```

**Adaptation:**
- Strategist accepts `--situacao path` (default `data/runs/latest/situacao.json`) and `--brief path` (optional, D-2b-11)
- Replace `check_db_state` with check that `situacao.json` exists + `status == "ok"`. If missing/refused, exit 5 with reason.
- Replace timestamp dir name with slug from `app/strategist/slug.py:build_slug(decision, now)` (D-2b-07).
- Defer branch: write to `<slug>-deferred/`, do NOT copy to `latest/` (D-2b-10), exit 0 (defer is success per RESEARCH Assumption A8).
- Non-defer branch: write strategy.md + run.json, copy run dir to `data/runs/latest/` via `app/runs/manifest.py:copy_to_latest`.

---

### `app/strategist/strategy.py` (service / report builder, transform)

**Analog:** `app/analyst/report.py` — clone the `SituacaoReport` frozen dataclass + `build()` orchestration shape.

**Frozen dataclass pattern** (`app/analyst/report.py:39-55`):
```python
@dataclass(frozen=True)
class SituacaoReport:
    """Top-level report. Frozen pra evitar mutacao acidental (precedente LoadReport)."""
    status: str = "ok"
    now: str = ""
    weekday: str = ""
    weekday_pt: str = ""
    window_status: str = ""
    window_message: str = ""
    days_since_last_scrape: int = 0
    last_post: dict[str, Any] | None = None
    days_since_last_post: int | None = None
    pillar_distribution_30d: dict[str, dict[str, Any]] = field(default_factory=dict)
    gaps: tuple[dict[str, Any], ...] = ()
    top_hooks_30d: tuple[dict[str, Any], ...] = ()
    audience_themes: tuple[dict[str, Any], ...] = ()
    top_k_posts: tuple[dict[str, Any], ...] = ()
```

**Build orchestration pattern** (`app/analyst/report.py:65-86`):
```python
def build(
    db_path: Path,
    pilares_path: Path,
    now: datetime,
    *,
    top_k: int = 5,
) -> SituacaoReport:
    """Build SituacaoReport completo (RZON-01/02/05).

    Orquestra:
      0. load_pilares + backfill_themes onde NULL
      1. days_since_last_scrape via julianday
      ...

    Caller injeta `now` tz-aware (America/Sao_Paulo).
    """
```

**Adaptation for `StrategyReport`:**
```python
@dataclass(frozen=True)
class StrategyReport:
    slug: str
    decision: str  # "post" | "defer"
    pilar: str
    angulo: str
    framework: str
    formato: str
    hook_type: str
    predicted_engagement_prior: float
    briefing_used: str | None
    created_at: str
    rationale_md: str  # full body of strategy.md (sections "Decisao", "Por que agora", etc.)
    defer_reason: str | None = None
    next_ideal_date: str | None = None
```

**Build signature:**
```python
def build_strategy(
    situacao: dict[str, Any],
    *,
    brief_text: str | None,
    now: datetime,
    llm_client: Any | None = None,  # Anthropic instance, injected for testability
) -> StrategyReport:
    """Calls cached_message(stage='strategist', ...) with situacao+brief in user_prompt.
    Parses LLM response (markdown with frontmatter) into StrategyReport.
    """
```

**Critical adaptation:** strategy.py is the bridge between deterministic file-I/O (situacao.json) and LLM call (Pattern A). Inject `llm_client` parameter for test mocking — same pattern as `app/analyst/report.py:build` accepting `now: datetime` for test injection (`tests/analyst/test_report.py:33`).

---

### `app/strategist/slug.py` (utility, pure function)

**Analog:** `app/analyst/themes.py:tokenize` (unidecode + regex) + `app/analyst/pillars.py:classify_text` (unidecode normalization).

**Tokenize pattern** (`app/analyst/themes.py:18-24`):
```python
_TOKEN_RE: re.Pattern[str] = re.compile(r"[a-z]{3,}")

def tokenize(text: str) -> list[str]:
    """lowercase + unidecode + extract alpha tokens (len>=3). Pure function."""
    normalized = unidecode(text.lower())
    return _TOKEN_RE.findall(normalized)
```

**Adaptation for slug builder:**
```python
# app/strategist/slug.py
from __future__ import annotations
import re
from datetime import datetime
from unidecode import unidecode

_KEBAB_TOKEN_RE = re.compile(r"[a-z0-9]+")
_MAX_ANGULO_CHARS = 40  # CONTEXT Discretion

def angulo_to_kebab(angulo: str, *, max_chars: int = _MAX_ANGULO_CHARS) -> str:
    """Reflexao 1 mes na Mobilli como junior -> reflexao-1-mes-na-mobilli (truncated to word boundary)."""
    normalized = unidecode(angulo.lower())
    tokens = _KEBAB_TOKEN_RE.findall(normalized)
    out_parts: list[str] = []
    used = 0
    for t in tokens:
        # +1 for hyphen if not first
        cost = len(t) + (1 if out_parts else 0)
        if used + cost > max_chars:
            break
        out_parts.append(t)
        used += cost
    return "-".join(out_parts)

def build_slug(*, now: datetime, pilar: str, angulo: str, deferred: bool = False) -> str:
    """2026-05-15-143012-carreira-junior-mobilli (D-2b-07)."""
    timestamp = now.strftime("%Y-%m-%d-%H%M%S")
    angulo_kebab = angulo_to_kebab(angulo)
    base = f"{timestamp}-{pilar}-{angulo_kebab}"
    return f"{base}-deferred" if deferred else base
```

---

### `app/copywriter/__main__.py` + `app/copywriter/copywriter.py` (CLI + LLM N=5 loop)

**CLI analog:** `app/analyst/__main__.py` — same skeleton. Defer guard pattern from RESEARCH Pattern E:
```python
# app/copywriter/__main__.py partial (RESEARCH §Pattern E:540-553)
def main(argv=None) -> int:
    run_dir = args.run or Path("data/runs/latest")
    manifest = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    if manifest["status"] == "deferred":
        reason = manifest.get("defer_reason", "(no reason recorded)")
        next_date = manifest.get("next_ideal_date", "(no date suggested)")
        _print_json({
            "status": "skipped",
            "reason": "strategist_deferred",
            "message": f"Strategist deferiu pra {next_date}: {reason}",
        })
        return 5  # exit 5 = refused/skipped, per analyst precedent
    # ... proceed with drafting
```

**Service analog:** No exact match — this stage makes 5 LLM calls with different angle hints. Closest shape: `app/analyst/themes.py:count_audience_themes` (loop accumulating into list of dicts).

**Build pattern (fresh from RESEARCH §Pattern A):**
```python
# app/copywriter/copywriter.py
from app.llm.client import cached_message

def generate_drafts(
    *,
    strategy: dict,
    situacao: dict,
    brief_text: str | None,
    n: int = 5,
    llm_client=None,
) -> list[dict]:
    """Returns N drafts as list of dicts with frontmatter + content fields.
    Each call passes a different `angle_hint` in user_prompt; system_md +
    few_shot_md + anti_patterns_md are CACHED across the 5 calls (D-2b-03).
    """
    system_md = Path("prompts/copywriter.md").read_text(encoding="utf-8")
    few_shot_md = _render_few_shot(situacao["top_k_posts"])
    anti_patterns_md = Path("templates/anti_patterns.md").read_text(encoding="utf-8")
    drafts = []
    for i in range(n):
        user_prompt = _build_user_prompt(strategy, brief_text, angle_idx=i)
        text, usage = cached_message(
            stage="copywriter",
            system_md=system_md,
            few_shot_md=few_shot_md,
            anti_patterns_md=anti_patterns_md,
            user_prompt=user_prompt,
            client=llm_client,
        )
        drafts.append(_parse_draft(text, draft_id=f"v{i+1:02d}"))
    return drafts
```

**Frontmatter write** (RESEARCH §Pattern B:362-389) — use `python-frontmatter`:
```python
import frontmatter
from datetime import datetime
post = frontmatter.Post(
    content=draft_text,
    draft_id="v01",
    angle="Numeros concretos do primeiro mes",
    framework="BAB",
    hook_type="numero_especifico",
    predicted_score=0.65,
    created_at=datetime.now().isoformat(),  # str, not datetime — Pitfall 7
    iteration=0,
    parent_draft=None,
)
out = frontmatter.dumps(post)
Path("data/runs/<slug>/drafts/v01.md").write_text(out, encoding="utf-8")
```

---

### `app/critic/critic.py` (service, LLM with structured JSON output)

**Analog:** No codebase match for `messages.parse()`. Use RESEARCH §Code Examples Ex 2 verbatim:

```python
# Source: RESEARCH §Code Examples Ex 2 (verified docs.anthropic.com)
from pydantic import BaseModel, Field

class DimensionScore(BaseModel):
    score: float = Field(ge=0.0, le=1.0)
    rationale: str

class AntiPatternBreakdown(BaseModel):
    llm_struct_pass: bool
    llm_struct_rationale: str

class CriticOutput(BaseModel):
    anti_pattern_breakdown: AntiPatternBreakdown
    voice_match: DimensionScore
    hook_strength: DimensionScore
    specificity: DimensionScore
    predicted_engagement: DimensionScore
    needs_revision: bool
    edit_notes: list[str]
```

Critic combines (a) deterministic regex from `app/critic/anti_patterns.py:check_anti_patterns` + (b) LLM call via `cached_message(stage='critic', ..., schema=CriticOutput)`. Final `anti_pattern_pass` = `regex_hooks_pass AND regex_vocab_pass AND llm_struct_pass` (D-2b-05).

**Output shape:** scores/v0N.json — schema in CONTEXT.md §"Schema dos scores" (lines 262-285). Use `app/scrapers/atomic.py:write_json_atomic` to persist (precedent: `app/analyst/__main__.py:133`).

---

### `app/critic/anti_patterns.py` (utility, parser)

**Analog A (parser shape):** `app/analyst/pillars.py:load_pilares` (file → frozen-style dict + schema validation + raises ValueError).
**Analog B (regex + unidecode normalization):** `app/analyst/pillars.py:classify_text` (lines 58-80) and `app/analyst/themes.py:tokenize`.

**Pillars normalization pattern** (`app/analyst/pillars.py:38-55`):
```python
def load_pilares(yaml_path: Path) -> dict[str, dict]:
    """Carrega references/pilares.yaml e normaliza keywords (lowercase + unidecode).
    Pitfall 6: keywords ficam ASCII lowercase para casar com texto normalizado.
    """
    raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    _validate_pilares_schema(raw)
    return {
        name: {
            "ideal_percent": cfg["ideal_percent"],
            "keywords": [unidecode(k.lower()) for k in cfg["keywords"]],
        }
        for name, cfg in raw["pilares"].items()
    }
```

**Classify pattern with unidecode regex match** (`app/analyst/pillars.py:58-80`):
```python
def classify_text(text: str, pilares: dict[str, dict]) -> str:
    text_norm = unidecode(text.lower())
    scores: dict[str, int] = {}
    for pilar, cfg in pilares.items():
        score = sum(
            1
            for kw in cfg["keywords"]
            if re.search(rf"\b{re.escape(kw)}\b", text_norm)
        )
        if score > 0:
            scores[pilar] = score
```

**Adaptation for `app/critic/anti_patterns.py`** — see RESEARCH §Pattern D for full template (verified):
```python
@dataclass(frozen=True)
class AntiPatterns:
    hooks: tuple[re.Pattern[str], ...]    # match against unidecoded first 2 lines
    vocab: tuple[re.Pattern[str], ...]    # match against unidecoded full text
    structures_raw: str                   # raw MD for LLM injection

_HEADER_RE = re.compile(r"^##\s+(.+)$", re.MULTILINE)
_LIST_ITEM_RE = re.compile(r"^-\s+\"?(.+?)\"?\s*$", re.MULTILINE)

def load_anti_patterns(path: Path) -> AntiPatterns: ...
def check_anti_patterns(draft_text: str, ap: AntiPatterns) -> dict[str, bool]: ...
```

**Schema validation pattern** (`app/analyst/pillars.py:19-35`) — use this shape for validating that `templates/anti_patterns.md` has the 3 required `## Hooks proibidos` / `## Estruturas proibidas` / `## Vocabulario saturado` headers. Raise ValueError with actionable message if missing (caller-friendly precedent).

---

### `app/rewriter/__main__.py` (CLI thin + loop control, fresh logic)

**CLI shape analog:** `app/analyst/__main__.py` (argparse + exit codes + `_print_json`).

**Loop control:** No analog. Fresh logic per RESEARCH §Pitfall 3:
- Original = iteration 0 (`v0N.md`)
- Rewriter writes `v0N-r1.md` (iteration 1), `v0N-r2.md` (iteration 2), `v0N-r3.md` (iteration 3)
- Hard stop: after r3 still failing → `rejected_final` in `scores/v0N-r3.json`
- Loop terminates when `anti_pattern_pass=True AND needs_revision=False` OR iteration > 3

Test invariant: `tests/test_rewriter.py::test_stops_at_3_iterations` MUST assert no `v0N-r4.md` exists.

---

### `app/presenter/presenter.py` (service, pure-Python rank + render, NO LLM)

**Analog:** `app/analyst/report.py:build` — sort + tuple compose. Specifically the `top_hooks_30d` block (lines 199-215):

```python
top_hooks_30d = tuple(
    {
        "hook_pattern": hook,
        "count": len(eng_list),
        "avg_engagement": round(sum(eng_list) / len(eng_list), 4),
    }
    for hook, eng_list in sorted(
        hook_buckets.items(),
        key=lambda kv: (-len(kv[1]), -(sum(kv[1]) / len(kv[1]))),
    )
)
```

**Adaptation:** Sort drafts by `predicted_engagement` desc, tiebreak `voice_match` desc:
```python
def rank_drafts(scored_drafts: list[dict]) -> list[dict]:
    eligible = [d for d in scored_drafts if d["scores"]["anti_pattern_pass"]]
    return sorted(
        eligible,
        key=lambda d: (
            -d["scores"]["scores_informativos"]["predicted_engagement"]["score"],
            -d["scores"]["scores_informativos"]["voice_match"]["score"],
        ),
    )[:3]
```

Render PT-BR markdown to `data/runs/<slug>/presented.md` (schema in CONTEXT.md §"Schema do output do presenter" lines 297-327). Plain string concatenation OK; no template engine needed.

---

### `app/llm/client.py` (infra gateway)

**Shape analog:** `app/repo.py:_connect` (gateway hides infra details, returns configured client).

**`_connect` pattern** (`app/repo.py:24-32`):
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

**Adaptation — full implementation from RESEARCH §Pattern A (verified docs.anthropic.com):**
```python
# app/llm/client.py
from __future__ import annotations
import os
from pathlib import Path
from typing import Any

import anthropic
from anthropic import Anthropic
from pydantic import BaseModel

_TIMEOUT_S = 60.0
_MODEL = "claude-sonnet-4-6"  # D-2b-01

def get_anthropic_client() -> Anthropic:
    """Returns SDK client. Reads ANTHROPIC_API_KEY from env (D-2b-04)."""
    if "ANTHROPIC_API_KEY" not in os.environ:
        raise KeyError("ANTHROPIC_API_KEY ausente. Configure em .env (template em .env.example).")
    return Anthropic(timeout=_TIMEOUT_S)

def cached_message(
    *,
    stage: str,
    system_md: str,
    few_shot_md: str | None,
    anti_patterns_md: str | None,
    user_prompt: str,
    schema: type[BaseModel] | None = None,
    max_tokens: int = 4096,
    client: Anthropic | None = None,
) -> tuple[Any, dict[str, int]]:
    """Returns (parsed_or_text, usage_dict). See RESEARCH §Pattern A for full shape."""
    cli = client or get_anthropic_client()
    system_blocks: list[dict[str, Any]] = [
        {"type": "text", "text": system_md, "cache_control": {"type": "ephemeral"}}
    ]
    if few_shot_md:
        system_blocks.append({"type": "text", "text": few_shot_md, "cache_control": {"type": "ephemeral"}})
    if anti_patterns_md:
        system_blocks.append({"type": "text", "text": anti_patterns_md, "cache_control": {"type": "ephemeral"}})
    kwargs: dict[str, Any] = {
        "model": _MODEL,
        "max_tokens": max_tokens,
        "system": system_blocks,
        "messages": [{"role": "user", "content": user_prompt}],
    }
    if schema is not None:
        kwargs["output_format"] = schema
        response = cli.messages.parse(**kwargs)
        result: Any = response.parsed_output
    else:
        response = cli.messages.create(**kwargs)
        result = response.content[0].text
    u = response.usage
    usage = {
        "cache_read_input_tokens": getattr(u, "cache_read_input_tokens", 0) or 0,
        "cache_creation_input_tokens": getattr(u, "cache_creation_input_tokens", 0) or 0,
        "input_tokens": u.input_tokens,
        "output_tokens": u.output_tokens,
    }
    return result, usage
```

**Error handling pattern** (RESEARCH §Code Examples Ex 3) — wrap call sites in stages:
```python
import anthropic
try:
    response = client.messages.create(...)
except anthropic.APIConnectionError as e:
    log.error("anthropic unreachable: %s", e.__cause__)
    return _EXIT_FAILED
except anthropic.RateLimitError:
    log.error("anthropic rate-limited after retries")
    return _EXIT_FAILED
except anthropic.APIStatusError as e:
    log.error("anthropic %s: %s", e.status_code, e.response)
    return _EXIT_FAILED
```

---

### `app/runs/manifest.py` (infra, run.json CRUD + latest copy)

**Analog A (atomic write):** `app/scrapers/atomic.py:write_json_atomic` (already exists — DO NOT reimplement).

**Analog B (run dir + latest copy):** `app/analyst/__main__.py:130-137`:
```python
# Atomic write em data/runs/<YYYY-MM-DD-HHMMSS>/situacao.json (Pitfall 7)
timestamp = now.strftime("%Y-%m-%d-%H%M%S")
run_dir = output_root / "runs" / timestamp
run_dir.mkdir(parents=True, exist_ok=True)
situacao_target = run_dir / "situacao.json"
write_json_atomic(situacao_target, payload)

# Copy para latest (D-2a-09 — copy, nao symlink, Windows compat)
latest_path = output_root / "situacao-latest.json"
shutil.copyfile(situacao_target, latest_path)
```

**Adaptation for run.json manifest:**
```python
# app/runs/manifest.py
import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from app.scrapers.atomic import write_json_atomic

LATEST_DIR_NAME = "latest"

def write_initial_manifest(run_dir: Path, *, slug: str, pilar: str, angulo: str,
                           framework: str, formato: str, status: str,
                           created_at: str) -> dict[str, Any]:
    """Strategist creates run.json (D-2b-08). Returns the manifest dict for caller logging."""
    manifest = {
        "slug": slug,
        "pilar": pilar,
        "angulo": angulo,
        "framework": framework,
        "formato": formato,
        "status": status,  # "planned" | "deferred" | etc.
        "created_at": created_at,
        "updated_at": created_at,
        "stages": {
            "strategist": {"status": "ok", "completed_at": created_at},
            "copywriter": {"status": "pending"},
            "critic": {"status": "pending"},
            "rewriter": {"status": "pending"},
            "presenter": {"status": "pending"},
        },
    }
    write_json_atomic(run_dir / "run.json", manifest)
    return manifest

def update_stage_status(run_dir: Path, stage: str, **stage_status) -> None:
    """Read-modify-write run.json atomically (RESEARCH Pattern C)."""
    manifest_path = run_dir / "run.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["stages"][stage] = {
        **manifest["stages"].get(stage, {}),
        **stage_status,
    }
    manifest["updated_at"] = datetime.now().isoformat(timespec="seconds")
    write_json_atomic(manifest_path, manifest)

def copy_to_latest(run_dir: Path, latest_dir: Path) -> None:
    """Copy entire run dir to data/runs/latest/ (D-2b-09, Windows compat).
    NOT called when run is deferred (D-2b-10).
    """
    if latest_dir.exists():
        shutil.rmtree(latest_dir)
    shutil.copytree(run_dir, latest_dir)
```

---

### `app/_io.py` (utility, extract `_print_json`)

**Analog:** Extract verbatim from `app/analyst/__main__.py:38-46`:
```python
def _print_json(payload: dict) -> None:
    """Imprime JSON com pt-BR via UTF-8 buffer (Windows cp1252 fallback)."""
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    try:
        sys.stdout.buffer.write(text.encode("utf-8") + b"\n")
        sys.stdout.buffer.flush()
    except AttributeError:
        # Stdin/stdout pode estar wrapped em pytest capsys — fallback pra print
        print(text)
```

**Adaptation:**
1. Move to `app/_io.py` and rename to public `print_json` (drop leading underscore — it's now shared API).
2. Update `app/analyst/__main__.py` line 38 to `from app._io import print_json` and remove the local helper.
3. All 5 P2b CLIs import from `app._io` (RESEARCH Pitfall 10).

---

### `prompts/<stage>.md` (config — LLM system prompts)

**Analog:** `templates/post_brief.md` (markdown with section headers `## Topico`, `## Angulo / hook`, etc.) — use the same MD structure to make prompts auditable + tweakable without code change (D-2b-04).

**Pattern (template/post_brief.md format):**
```markdown
# [Stage] do agente LinkedIn

[Charter PROJECT.md §"Caracter do Agente" embedded — 5 traits]

## Papel
[1-2 lines: o que este estagio faz]

## Inputs disponiveis (cached)
1. Top-K posts do autor (few-shot)
2. Anti-padroes de estilo (`templates/anti_patterns.md`)

## Output esperado
[Schema esperado, ex. frontmatter YAML + secoes markdown]

## Regras
- [regras especificas do estagio]
```

Each `prompts/<stage>.md` is read by `cached_message(system_md=...)` and cached as block 1 (D-2b-03).

---

### `tests/conftest.py` (ADD fixtures — extend, do not replace)

**Analog:** Existing `tests/conftest.py` (`fresh_db` fixture, lines 10-19) — extend with new fixtures.

**Existing fixture pattern:**
```python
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

**Adaptation — add LLM mock fixtures (RESEARCH §Pattern F:557-645):**
```python
# Append to existing tests/conftest.py
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

FIXTURES = Path(__file__).parent / "fixtures" / "llm_responses"

def _load_fixture(name: str) -> dict[str, Any]:
    path = FIXTURES / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8"))

class _FakeUsage(SimpleNamespace): pass
class _FakeMessage(SimpleNamespace):
    def to_dict(self) -> dict[str, Any]: return self.__dict__

def _build_fake_response(fixture: dict[str, Any]) -> _FakeMessage:
    usage = _FakeUsage(
        input_tokens=fixture["usage"].get("input_tokens", 0),
        output_tokens=fixture["usage"].get("output_tokens", 0),
        cache_read_input_tokens=fixture["usage"].get("cache_read_input_tokens", 0),
        cache_creation_input_tokens=fixture["usage"].get("cache_creation_input_tokens", 0),
    )
    content = [SimpleNamespace(**block) for block in fixture.get("content", [])]
    msg = _FakeMessage(
        id=fixture.get("id", "msg_test_001"),
        role="assistant",
        model=fixture.get("model", "claude-sonnet-4-6"),
        stop_reason=fixture.get("stop_reason", "end_turn"),
        content=content,
        usage=usage,
    )
    if "parsed_output" in fixture:
        msg.parsed_output = fixture["parsed_output"]
    return msg

class _FakeMessages:
    def __init__(self):
        self._call_log: list[dict[str, Any]] = []
        self._pending: str = "strategist_proposes_carreira"
    def set_next(self, fixture_name: str) -> None:
        self._pending = fixture_name
    def create(self, **kwargs):
        self._call_log.append({"method": "create", "kwargs": kwargs})
        return _build_fake_response(_load_fixture(self._pending))
    def parse(self, **kwargs):
        self._call_log.append({"method": "parse", "kwargs": kwargs})
        return _build_fake_response(_load_fixture(self._pending))

class FakeAnthropic:
    def __init__(self, **kwargs):
        self.messages = _FakeMessages()

@pytest.fixture
def mock_anthropic_client(monkeypatch):
    """Replace Anthropic with FakeAnthropic. Tests can pre-load fixtures via
    fake.messages.set_next('strategist_proposes_carreira') before each call.
    """
    fake = FakeAnthropic()
    monkeypatch.setattr("anthropic.Anthropic", lambda **kw: fake)
    monkeypatch.setattr("app.llm.client.Anthropic", lambda **kw: fake)
    return fake
```

---

### `tests/test_anti_patterns.py` (pure unit, no LLM)

**Analog:** `tests/analyst/test_pillars.py` — exact-match shape (regex parser unit tests):

**Pattern** (`tests/analyst/test_pillars.py:19-58`):
```python
def test_load_pilares_returns_normalized_keywords(tmp_path: Path) -> None:
    """Keywords acentuadas no YAML viram unaccented lowercase pos-load."""
    yaml_path = tmp_path / "pilares.yaml"
    yaml_path.write_text(
        "pilares:\n"
        "  automacao:\n"
        "    ideal_percent: 40\n"
        "    keywords: [Automação, Python]\n",
        encoding="utf-8",
    )
    result = pillars_mod.load_pilares(yaml_path)
    assert "automacao" in result["automacao"]["keywords"]

def test_classify_accented_text_matches_unaccented_keyword() -> None:
    """Pitfall 6: 'Automação' (com cedilha) deve casar 'automacao' (sem)."""
    pilares = pillars_mod.load_pilares(CANONICAL_PILARES_FIXTURE)
    assert pillars_mod.classify_text("Automação com Python", pilares) == "automacao"
```

**Adaptation for `test_anti_patterns.py`:**
```python
def test_load_anti_patterns_extracts_3_sections(tmp_path: Path) -> None:
    md = tmp_path / "ap.md"
    md.write_text(
        "## Hooks proibidos\n- \"Perdi N horas...\"\n\n"
        "## Estruturas proibidas\n- Lista numerada generica\n\n"
        "## Vocabulario saturado\n- Game changer\n",
        encoding="utf-8",
    )
    ap = anti_patterns.load_anti_patterns(md)
    assert len(ap.hooks) == 1
    assert len(ap.vocab) == 1
    assert "Lista numerada" in ap.structures_raw

def test_check_anti_patterns_flags_accented_hook() -> None:
    """unidecode normalization: hook 'Perdi N horas' deve casar 'Perdí N horas...'."""
    ap = anti_patterns.load_anti_patterns(Path("templates/anti_patterns.md"))
    result = anti_patterns.check_anti_patterns("Perdi 3 horas fazendo isso\nLinha 2", ap)
    assert result["regex_hooks_pass"] is False
```

---

### `tests/test_manifest.py` (atomic update + latest copy)

**Analog:** `tests/test_atomic_write.py` — exact match shape (3 scenarios: create new, replace, crash mid-write).

**Pattern** (`tests/test_atomic_write.py:22-60`):
```python
def test_atomic_write_creates_new_file(tmp_path: Path) -> None:
    target = tmp_path / "activity.json"
    payload = {"x": 1, "pt": "ção é açúcar", "posts": []}
    write_json_atomic(target, payload)
    assert target.exists()
    assert json.loads(target.read_text(encoding="utf-8")) == payload
    assert not target.with_suffix(target.suffix + ".tmp").exists()

def test_atomic_write_survives_simulated_crash_before_replace(tmp_path, monkeypatch):
    target = tmp_path / "activity.json"
    target.write_text(json.dumps({"old": True}), encoding="utf-8")
    def crash(*args, **kwargs): raise RuntimeError("simulated crash")
    monkeypatch.setattr("app.scrapers.atomic.os.replace", crash)
    with pytest.raises(RuntimeError, match="simulated crash"):
        write_json_atomic(target, {"new": True, "posts": []})
    assert json.loads(target.read_text(encoding="utf-8")) == {"old": True}
```

**Adaptation:**
- `test_write_initial_manifest_includes_5_stages_pending` — assert all 5 stage keys present with status="pending" except strategist="ok"
- `test_update_stage_status_preserves_other_stages` — write initial → update copywriter → assert critic/rewriter/presenter still pending
- `test_copy_to_latest_replaces_existing_dir` — create latest with stale data → call `copy_to_latest` → assert old files gone
- `test_update_stage_status_atomic_under_simulated_crash` — same monkeypatch trick on `os.replace`

---

### `tests/test_strategist.py` + `test_copywriter.py` + `test_critic.py` + `test_rewriter.py` + `test_presenter.py` (mocked LLM stages)

**CLI e2e analog:** `tests/analyst/test_analyst_e2e.py:18-110`:
```python
def test_main_emits_situacao_json_to_output_root(
    populated_db: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = [
        "--db", str(populated_db),
        "--pilares", "tests/fixtures/pilares_sample.yaml",
        "--output-root", str(tmp_path),
    ]
    exit_code = analyst_main.main(argv)
    assert exit_code == 0
    latest = tmp_path / "situacao-latest.json"
    assert latest.exists()
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data["status"] == "ok"

def test_main_refuses_on_empty_db(fresh_db: Path, tmp_path: Path, capsys):
    argv = ["--db", str(fresh_db), "--pilares", "...", "--output-root", str(tmp_path)]
    exit_code = analyst_main.main(argv)
    assert exit_code == 5
    data = json.loads(captured.out)
    assert data["status"] == "refused"
    assert data["reason"] == "db_empty"
```

**Adaptation for stage tests:**
```python
# tests/test_strategist.py
def test_strategist_emits_strategy_md_from_situacao(
    mock_anthropic_client, tmp_path, capsys
):
    # Arrange: situacao.json fixture + pre-load LLM response fixture
    situacao_path = tmp_path / "situacao.json"
    situacao_path.write_text(Path("tests/fixtures/situacao_minimal.json").read_text())
    mock_anthropic_client.messages.set_next("strategist_proposes_carreira")

    argv = ["--situacao", str(situacao_path), "--output-root", str(tmp_path)]
    exit_code = strategist_main.main(argv)
    assert exit_code == 0

    # Assert run dir created with slug, strategy.md present
    runs = list((tmp_path / "runs").iterdir())
    assert len(runs) == 1
    assert (runs[0] / "strategy.md").exists()
    assert (runs[0] / "run.json").exists()

def test_strategist_defers_when_window_closed(mock_anthropic_client, tmp_path):
    # Arrange situacao.json with window_status="JANELA_FECHADA"
    mock_anthropic_client.messages.set_next("strategist_defers_window_closed")
    # ... assert run dir has -deferred suffix; latest NOT updated
```

---

### `tests/test_pipeline_e2e.py` (integration smoke + `@pytest.mark.live`)

**Analog A (`@pytest.mark.live` precedent):** `tests/test_dom_selectors_live.py` (already uses the marker for DOM live tests).

**Analog B (e2e shape):** `tests/analyst/test_analyst_e2e.py`.

**Adaptation:** Two test sets in same file:
- `test_pipeline_e2e_mocked_happy_path` — 5 stages with mocked LLM, asserts presented.md generated
- `test_defer_flow_propagates` — strategist defer → copywriter exits 5 with reason
- `@pytest.mark.live` `test_pipeline_e2e_live_real_api` — gated by `--live-llm` flag (Discretion: separate from `--live-dom`)

---

## Shared Patterns

### Pattern S1: Frozen dataclass for reports
**Source:** `app/analyst/report.py:39-55` (`SituacaoReport`) + `app/loaders/activity.py:24-37` (`LoadReport`)
**Apply to:** `StrategyReport`, `DraftReport`, `ScoreReport`, `PresentationReport`, `AntiPatterns` dataclass
```python
@dataclass(frozen=True)
class XxxReport:
    """Frozen pra evitar mutacao acidental (precedente LoadReport/SituacaoReport)."""
    field_a: str = ""
    field_b: tuple[dict[str, Any], ...] = ()  # tuples for collections (immutable)
```

### Pattern S2: Atomic file write
**Source:** `app/scrapers/atomic.py:write_json_atomic` (already exists, P1 deliverable)
**Apply to:** ALL writes of `run.json`, `strategy.md`, `drafts/v0N.md`, `scores/v0N.json`, `presented.md`
```python
from app.scrapers.atomic import write_json_atomic
write_json_atomic(target_path, payload_dict)
# For markdown files (frontmatter), wrap in dict + write_text + os.replace OR
# write the rendered string atomically via a sister helper.
```

**Gap:** `write_json_atomic` only handles dict→JSON. P2b also writes markdown (`strategy.md`, drafts). Two options:
1. Add `app/scrapers/atomic.py:write_text_atomic(path: Path, content: str)` mirroring shape (3 LoC change).
2. Stages reuse the same fsync+os.replace pattern inline.

**Recommendation:** Option 1 — add `write_text_atomic` to `atomic.py` for symmetry. Test in `tests/test_atomic_write.py` (extend, don't duplicate).

### Pattern S3: Exit codes 0/2/5
**Source:** `app/analyst/__main__.py:34-35`
```python
_EXIT_OK = 0
_EXIT_REFUSED = 5  # D-2a-05
# argparse handles 2 default for invalid args
```
**Apply to:** All 5 P2b CLIs. Add `_EXIT_FAILED = 1` for LLM failures (RESEARCH Pitfall 2).
- Strategist defer = exit 0 (success — RESEARCH Assumption A8)
- Copywriter on deferred latest = exit 5 (skipped)
- LLM call fails after retries = exit 1

### Pattern S4: Path validation (T-2a-06)
**Source:** `app/analyst/__main__.py:49-63` (`_validate_path_argument`)
**Apply to:** Any CLI flag accepting path: `--situacao`, `--brief`, `--run`, `--output-root`. Copy verbatim.

### Pattern S5: TZ-aware datetime injection
**Source:** `app/analyst/__main__.py:32` (`TZ_BR = ZoneInfo("America/Sao_Paulo")`) + `app/analyst/report.py:65-86` (`build(... now: datetime ...)`)
**Apply to:** `app/strategist/strategy.py:build_strategy(now=...)` — inject for testability. All `created_at`/`updated_at` timestamps use `datetime.now(TZ_BR).isoformat()` (string, not datetime — RESEARCH Pitfall 7).

### Pattern S6: Print JSON to stdout (Windows cp1252)
**Source:** `app/analyst/__main__.py:38-46`
**Apply to:** All 5 P2b CLIs via `app/_io.py:print_json` (extracted shared helper).

### Pattern S7: Logging setup
**Source:** `app/analyst/__main__.py:29-30`
```python
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("analyst")
```
**Apply to:** Each CLI replaces logger name (`"strategist"`, `"copywriter"`, etc.).

### Pattern S8: Fixture file location
**Source:** `tests/fixtures/activity_sample.json`, `tests/fixtures/pilares_sample.yaml`
**Apply to:** `tests/fixtures/situacao_minimal.json`, `tests/fixtures/strategy_minimal.md`, `tests/fixtures/draft_minimal.md`, `tests/fixtures/llm_responses/*.json`

### Pattern S9: `pytest.importorskip` at top of test file
**Source:** `tests/analyst/test_report.py:17` (`report = pytest.importorskip("app.analyst.report")`)
**Apply to:** All P2b test files for new modules — tests don't fail collection if module not yet implemented (TDD-friendly).

---

## No Analog Found (use RESEARCH.md patterns instead)

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `app/llm/client.py` (Anthropic SDK calls) | infra | LLM | No existing LLM integration in codebase. Use RESEARCH §Pattern A verbatim (verified docs.anthropic.com). |
| `app/critic/critic.py` (`messages.parse()` with Pydantic) | service | LLM | No structured-output LLM in codebase. Use RESEARCH §Code Examples Ex 2 verbatim. |
| `app/copywriter/copywriter.py` (N=5 LLM call loop with shared cache) | service | LLM | New pattern. Use RESEARCH §Pattern A + cache_control placement. |
| `app/rewriter/__main__.py` (loop control: max 3 iterations, off-by-one guard) | CLI loop | LLM | No iterative loop in codebase. Use RESEARCH §Pitfall 3 invariant explicitly. |
| `tests/conftest.py` `mock_anthropic_client` fixture | test infra | n/a | No LLM mocking in codebase (only DB and DOM mocks). Use RESEARCH §Pattern F verbatim. |
| `tests/fixtures/llm_responses/*.json` shape | test fixture | n/a | No prior LLM response stubs. Use RESEARCH §Pattern F fixture file shape (lines 647-674). |
| `tests/fixtures/strategy_minimal.md`, `tests/fixtures/draft_minimal.md` | test fixture | n/a | No frontmatter-MD fixtures. Use `python-frontmatter.dumps()` to seed during test setup OR commit a hand-written sample. |
| `prompts/<stage>.md` content | config | n/a | New prompts. Author per CONTEXT.md §Schema specs + PROJECT.md §Caracter do Agente charter (D-2b-04 — copy-paste consciously). |

---

## Metadata

**Analog search scope:**
- `app/**/*.py` (15 files)
- `tests/**/*.py` (16 files)
- `templates/*.md` (2 files)
- `requirements.txt`
- `.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02B-CONTEXT.md`
- `.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02B-RESEARCH.md`

**Files scanned:** 35

**Pattern extraction date:** 2026-05-15

**Strongest analog cluster:** `app/analyst/` package — provides exact-match templates for all 5 stage packages (CLI shape, frozen dataclass, exit codes, path validation, timestamp dirs, latest copy, _print_json helper). The new packages should be near-mechanical clones of the analyst skeleton with the ETL-block replaced by an LLM-block (`cached_message` from `app/llm/client.py`).

**Greenfield risk:** Anthropic SDK integration (`app/llm/client.py`, `app/critic/critic.py` structured output, mock fixture). All three have HIGH-confidence patterns from RESEARCH.md verified against `docs.anthropic.com` — risk is LOW provided planner cites RESEARCH lines explicitly.
