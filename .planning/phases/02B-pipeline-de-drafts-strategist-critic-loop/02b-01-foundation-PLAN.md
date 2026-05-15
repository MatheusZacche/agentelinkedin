---
phase: 02B-pipeline-de-drafts-strategist-critic-loop
plan: 01
type: execute
wave: 0
depends_on: []
files_modified:
  - requirements.txt
  - app/_io.py
  - app/analyst/__main__.py          # extract _print_json helper
  - app/llm/__init__.py
  - app/llm/client.py
  - app/runs/__init__.py
  - app/runs/manifest.py
  - app/scrapers/atomic.py            # add write_text_atomic
  - tests/conftest.py                 # extend (don't rewrite)
  - tests/fixtures/situacao_minimal.json
  - tests/fixtures/strategy_minimal.md
  - tests/fixtures/draft_minimal.md
  - tests/fixtures/llm_responses/strategist_proposes_carreira.json
  - tests/fixtures/llm_responses/strategist_defers_window_closed.json
  - tests/fixtures/llm_responses/copywriter_5_drafts.json
  - tests/fixtures/llm_responses/critic_pass.json
  - tests/fixtures/llm_responses/critic_fails_anti_pattern.json
  - tests/fixtures/llm_responses/critic_needs_revision.json
  - tests/fixtures/llm_responses/rewriter_fixed.json
  - tests/fixtures/llm_responses/presenter_top3.json
  - tests/test_llm_client.py
  - tests/test_manifest.py
  - tests/test_anti_patterns.py        # stub (importorskip until Plan D)
  - tests/test_strategist.py           # stub (importorskip until Plan B)
  - tests/test_copywriter.py           # stub (importorskip until Plan C)
  - tests/test_critic.py               # stub (importorskip until Plan D)
  - tests/test_rewriter.py             # stub (importorskip until Plan D)
  - tests/test_presenter.py            # stub (importorskip until Plan E)
  - tests/test_pipeline_e2e.py         # stub (importorskip until Plan E)
autonomous: false                      # 1 blocking checkpoint for ANTHROPIC_API_KEY upgrade verification
requirements: []                       # Foundation plan — no REQ items implemented; enables all subsequent REQs
user_setup:
  - service: anthropic
    why: "LLM client for all 5 stages (Sonnet 4.6 + prompt caching, D-2b-01..04)"
    env_vars:
      - name: ANTHROPIC_API_KEY
        source: "console.anthropic.com -> Settings -> API Keys -> Create Key"
    dashboard_config: []

must_haves:
  truths:
    - "Anthropic SDK 0.95+ installed; messages.parse() exists"
    - "python-frontmatter installed; round-trips a draft .md without data loss"
    - "cached_message() builds 3 cache_control blocks in correct order (system -> few-shot -> anti-patterns)"
    - "run.json manifest can be created, atomically updated stage-by-stage, and copied to data/runs/latest/ on Windows"
    - "Tests run green offline via mock_anthropic_client fixture (no API calls)"
    - "All 9 test stubs (1 LLM + 1 manifest + 7 stage stubs) collect without errors"
  artifacts:
    - path: "app/llm/client.py"
      provides: "cached_message() + get_anthropic_client() gateway"
      exports: ["cached_message", "get_anthropic_client"]
    - path: "app/runs/manifest.py"
      provides: "run.json CRUD + copy_to_latest"
      exports: ["write_initial_manifest", "update_stage_status", "copy_to_latest", "read_manifest"]
    - path: "app/_io.py"
      provides: "print_json() shared Windows cp1252 helper"
      exports: ["print_json"]
    - path: "tests/conftest.py"
      provides: "mock_anthropic_client fixture + _load_fixture helper"
      contains: "mock_anthropic_client"
    - path: "tests/fixtures/llm_responses/"
      provides: "8 stub JSON files matching SDK Message shape"
    - path: "requirements.txt"
      contains: "anthropic>=0.95"
  key_links:
    - from: "app/llm/client.py"
      to: "anthropic.Anthropic"
      via: "import + monkeypatch surface"
      pattern: "from anthropic import Anthropic"
    - from: "tests/conftest.py"
      to: "app.llm.client"
      via: "monkeypatch.setattr('app.llm.client.Anthropic', ...)"
      pattern: "monkeypatch.setattr.*app\\.llm\\.client\\.Anthropic"
    - from: "app/runs/manifest.py"
      to: "app/scrapers/atomic.py:write_json_atomic"
      via: "import + reuse (no reimplementation)"
      pattern: "from app.scrapers.atomic import write_json_atomic"
    - from: "all 5 future P2b CLIs"
      to: "app/_io.py:print_json"
      via: "shared import (Pitfall 10 — Windows cp1252)"
      pattern: "from app._io import print_json"
---

<objective>
Build the Wave 0 foundation infrastructure that all subsequent P2b plans depend on:
1. Bump anthropic>=0.95 + add python-frontmatter; verify SDK upgrade with smoke check
2. Create `app/llm/client.py` — single LLM gateway (cached_message with 3 cache_control blocks)
3. Create `app/runs/manifest.py` — run.json CRUD + atomic update + copy_to_latest
4. Extract `app/_io.py:print_json` (Windows cp1252 helper) from `app/analyst/__main__.py`
5. Add `write_text_atomic` to `app/scrapers/atomic.py` (markdown counterpart of write_json_atomic)
6. Extend `tests/conftest.py` with `mock_anthropic_client` fixture + `_load_fixture` helper
7. Author 8 stub LLM response fixtures + 3 minimal MD/JSON fixtures
8. Create test stubs (importorskip) for all 5 future stages so REQ test commands resolve

Purpose: Plans B-E block on this. Foundation right = downstream stages slot in mechanically.
Output: 1 plan-A worth of infra, all 136 existing tests still green, 2 new test files
        (`test_llm_client.py`, `test_manifest.py`) green, 7 stage test stubs collected.
</objective>

<execution_context>
@$HOME/.claude/get-shit-done/workflows/execute-plan.md
@$HOME/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@CLAUDE.md
@.planning/STATE.md
@.planning/REQUIREMENTS.md
@.planning/ROADMAP.md
@.planning/ARCHITECTURE.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02B-CONTEXT.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02B-RESEARCH.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02B-PATTERNS.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02B-VALIDATION.md
@app/analyst/__main__.py
@app/scrapers/atomic.py
@tests/conftest.py
@templates/anti_patterns.md
@requirements.txt

<interfaces>
<!-- Existing exports the new infra MUST integrate with -->

From app/scrapers/atomic.py (P1 deliverable, ALREADY EXISTS — extend, don't reimplement):
```python
def write_json_atomic(target: Path, payload: dict) -> None: ...
# ADD in this plan:
def write_text_atomic(target: Path, content: str) -> None: ...
```

From app/analyst/__main__.py (lines 38-46) — _print_json TO BE EXTRACTED to app/_io.py:
```python
def _print_json(payload: dict) -> None:
    """Imprime JSON com pt-BR via UTF-8 buffer (Windows cp1252 fallback)."""
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    try:
        sys.stdout.buffer.write(text.encode("utf-8") + b"\n")
        sys.stdout.buffer.flush()
    except AttributeError:
        print(text)
```

NEW interface to define in app/llm/client.py (verbatim from RESEARCH §Pattern A):
```python
def get_anthropic_client() -> Anthropic: ...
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
) -> tuple[Any, dict[str, int]]: ...
# Returns (parsed_or_text, usage_dict).
# usage_dict shape: {cache_read_input_tokens, cache_creation_input_tokens, input_tokens, output_tokens}
```

NEW interface to define in app/runs/manifest.py:
```python
def write_initial_manifest(run_dir: Path, *, slug: str, pilar: str, angulo: str,
                           framework: str, formato: str, status: str,
                           created_at: str) -> dict[str, Any]: ...
def update_stage_status(run_dir: Path, stage: str, **stage_status) -> None: ...
def read_manifest(run_dir: Path) -> dict[str, Any]: ...
def copy_to_latest(run_dir: Path, latest_dir: Path) -> None: ...
```
</interfaces>
</context>

<tasks>

<task type="checkpoint:human-verify" gate="blocking-human">
  <name>Task 0: Verify package legitimacy before install (T-2b-SC)</name>
  <what-built>
    Per RESEARCH §Package Legitimacy Audit, slopcheck was unavailable; both `anthropic>=0.95` and `python-frontmatter>=1.1.0` are tagged [ASSUMED]. User must verify before pip install.
  </what-built>
  <how-to-verify>
    1. Open https://pypi.org/project/anthropic/ — confirm publisher is "Anthropic" (not a fork). Confirm latest version is in the 0.9x-1.x range and recently updated.
    2. Open https://pypi.org/project/python-frontmatter/ — confirm author is "Chris Amico" / eyeseast on GitHub. Confirm version 1.1.0 exists.
    3. (Optional) Run `pip index versions anthropic` and `pip index versions python-frontmatter` locally.
    4. Confirm both look legitimate. If either looks SLOP/SUS, abort and tell Claude.
  </how-to-verify>
  <resume-signal>Type "approved" to proceed with pip install, or "reject &lt;package&gt;" to halt.</resume-signal>
</task>

<task type="auto" tdd="false">
  <name>Task 1: Bump anthropic + add python-frontmatter; smoke-verify SDK upgrade</name>
  <files>requirements.txt</files>
  <action>
    Edit `requirements.txt`:
    - Change `anthropic>=0.40` to `anthropic>=0.95,&lt;1.0` (per RESEARCH Pitfall 6 + A4 — local 0.34.2 needs upgrade for `messages.parse()`)
    - Add new line `python-frontmatter>=1.1.0` directly under the anthropic line, with comment `# YAML frontmatter parsing in .md files (D-2b-08, RESEARCH Don't Hand-Roll)`
    - Keep all other lines intact (do NOT touch playwright, httpx, pytest, etc.)

    Then run `pip install --upgrade -r requirements.txt` in the project venv (or global Python 3.14 per MEMORY user_profile).

    Then execute the smoke check exactly: `python -c "from anthropic import Anthropic; assert hasattr(Anthropic().messages, 'parse'), 'messages.parse missing — SDK still too old'; print('SDK OK:', __import__('anthropic').__version__)"`.
    Note: this instantiates `Anthropic()` which requires `ANTHROPIC_API_KEY` to be present in env even though no API call is made. If ANTHROPIC_API_KEY is missing, set a placeholder via `$env:ANTHROPIC_API_KEY="placeholder"` (PowerShell) for the smoke check ONLY — the smoke check makes no network call.

    **API-shape smoke (addresses plan-checker HIGH #1 + #2):** Run additional introspection to confirm `messages.parse()` accepts the parameter `cached_message` will pass (`output_format=PydanticClass` per RESEARCH; some SDK versions use `response_format`). If the parameter name differs, ALL of Plan D fails at runtime even though mocked tests pass. Run:

    ```python
    python -c "
    import inspect
    from anthropic import Anthropic
    sig = inspect.signature(Anthropic().messages.parse)
    params = set(sig.parameters.keys())
    print('messages.parse params:', sorted(params))
    accepted = {'output_format', 'response_format'}
    assert params & accepted, f'messages.parse has neither output_format nor response_format: {params}'
    "
    ```

    If output names a parameter OTHER than `output_format` (e.g., `response_format`), STOP and update `app/llm/client.py:cached_message` in Task 3 to use the correct name. Do not proceed to Plan B until this is reconciled.

    **Model id smoke (paid; opt-in):** Model id `claude-sonnet-4-6` is hard-coded across all 5 plans. If wrong, every stage breaks at first real API call (only surfaced at Plan E T5 manual checkpoint). If `ANTHROPIC_API_KEY` is REAL (not placeholder) AND user wants pre-flight verification, run:
    ```python
    python -c "
    import os
    if os.environ.get('ANTHROPIC_API_KEY','placeholder') == 'placeholder':
        print('SKIP: real key not set; model id verification deferred to Plan E T5')
    else:
        from anthropic import Anthropic
        r = Anthropic().messages.create(model='claude-sonnet-4-6', max_tokens=5, messages=[{'role':'user','content':'hi'}])
        print('model OK:', r.model, 'usage:', r.usage)
    "
    ```
    If model id is rejected (404), update `_MODEL` in Task 3 + all fixture `model` fields in Task 5 BEFORE proceeding.

    Also verify python-frontmatter: `python -c "import frontmatter; p = frontmatter.Post('body', x=1); s = frontmatter.dumps(p); p2 = frontmatter.loads(s); assert p2['x'] == 1; print('frontmatter OK:', frontmatter.__version__)"`.
  </action>
  <verify>
    <automated>python -c "from anthropic import Anthropic; assert hasattr(Anthropic().messages, 'parse')" && python -c "import inspect; from anthropic import Anthropic; assert {'output_format','response_format'} &amp; set(inspect.signature(Anthropic().messages.parse).parameters.keys())" && python -c "import frontmatter; assert frontmatter.__version__"</automated>
  </verify>
  <done>requirements.txt pinned correctly; both smoke checks print "OK"; `messages.parse` signature contains `output_format` OR `response_format` (note which); pip install completed without errors. If model id pre-flight ran (real key), confirmed `claude-sonnet-4-6` resolves.</done>
</task>

<task type="auto" tdd="false">
  <name>Task 2: Extract print_json to app/_io.py + add write_text_atomic to app/scrapers/atomic.py</name>
  <files>app/_io.py, app/analyst/__main__.py, app/scrapers/atomic.py, tests/test_atomic_write.py</files>
  <action>
    PART A — Create `app/_io.py`:
    - Module docstring: "Shared I/O helpers for CLI stages. Extracted from app/analyst/__main__.py (Pitfall 10 — Windows cp1252 stdout)."
    - Single function `print_json(payload: dict) -> None` — copy verbatim from `app/analyst/__main__.py:38-46`, drop the leading underscore (now public shared API). Imports: `import json, sys`. Type-annotate.

    PART B — Edit `app/analyst/__main__.py`:
    - Remove the local `_print_json` function definition (lines 38-46).
    - Add import: `from app._io import print_json` (alphabetical position with other `from app.*` imports).
    - Replace both call sites `_print_json(payload)` with `print_json(payload)` (lines 120, 139).
    - Verify: existing 136 tests still pass (specifically `tests/analyst/test_analyst_e2e.py`).

    PART C — Add `write_text_atomic` to `app/scrapers/atomic.py`:
    - Mirror the shape of `write_json_atomic`: write to `target.with_suffix(target.suffix + '.tmp')`, fsync, then `os.replace(tmp, target)`.
    - Signature: `def write_text_atomic(target: Path, content: str, *, encoding: str = "utf-8") -> None`.
    - Used by Plans B-E to write `strategy.md`, drafts, presented.md atomically.

    PART D — Extend `tests/test_atomic_write.py`:
    - Add 2 tests for `write_text_atomic`: (a) `test_write_text_atomic_creates_new_file` writing PT-BR content with acentos, asserts read-back equals input; (b) `test_write_text_atomic_survives_simulated_crash_before_replace` mirroring the existing `test_atomic_write_survives_simulated_crash_before_replace` shape.
  </action>
  <verify>
    <automated>python -m pytest tests/test_atomic_write.py tests/analyst/test_analyst_e2e.py -x -q</automated>
  </verify>
  <done>
    app/_io.py exists with `print_json` exported; app/analyst/__main__.py imports from it (no local helper); app/scrapers/atomic.py has `write_text_atomic`; all existing tests still green; 2 new atomic tests green.
  </done>
</task>

<task type="auto" tdd="true">
  <name>Task 3: Create app/llm/client.py + tests/test_llm_client.py</name>
  <files>app/llm/__init__.py, app/llm/client.py, tests/test_llm_client.py</files>
  <behavior>
    - test_cache_control_in_system_blocks: cached_message builds `system` as a list of 3 text blocks, each with `cache_control={"type":"ephemeral"}` — order: system_md FIRST, few_shot_md SECOND, anti_patterns_md THIRD. user_prompt goes in `messages` (not `system`), no cache_control.
    - test_cache_control_in_few_shot_block (DRAFT-02 dependency): assert that when few_shot_md is non-empty, the second system block's text equals few_shot_md AND has `cache_control` marker.
    - test_omits_cached_blocks_when_none: if few_shot_md=None and anti_patterns_md=None, system list has length 1 (only system_md block).
    - test_returns_text_branch_when_no_schema: with schema=None, returns (str, usage_dict) where str is response.content[0].text.
    - test_returns_parsed_branch_when_schema_given: with a Pydantic schema, calls `messages.parse(output_format=schema)` and returns (parsed_output, usage_dict).
    - test_usage_dict_shape: usage dict has the 4 keys: cache_read_input_tokens, cache_creation_input_tokens, input_tokens, output_tokens.
    - test_uses_claude_sonnet_4_6_model: kwargs passed to messages.create include `model="claude-sonnet-4-6"` (D-2b-01).
    - test_overrides_default_timeout_to_60s: `Anthropic` constructor called with `timeout=60.0` (Pitfall: default 10min too high).
    - test_get_anthropic_client_raises_when_env_var_missing: when ANTHROPIC_API_KEY is removed from os.environ, `get_anthropic_client()` raises KeyError with message mentioning .env (security guideline + RESEARCH §Don't Hand-Roll ENV row).
  </behavior>
  <action>
    PART A — Create `app/llm/__init__.py` empty (mirrors `app/analyst/__init__.py`).

    PART B — Create `app/llm/client.py` per RESEARCH §Pattern A (lines 268-356) verbatim, with these adaptations:
    - Module docstring referencing D-2b-01 (Sonnet 4.6), D-2b-02 (5min cache), D-2b-03 (3 cache_control blocks).
    - Constants: `_TIMEOUT_S = 60.0`, `_MODEL = "claude-sonnet-4-6"`.
    - `get_anthropic_client()` reads `os.environ["ANTHROPIC_API_KEY"]` (KeyError on miss per RESEARCH Don't Hand-Roll), constructs `Anthropic(timeout=_TIMEOUT_S)`. NEVER read from CLI argv (Security Domain row).
    - `cached_message(*, stage, system_md, few_shot_md, anti_patterns_md, user_prompt, schema=None, max_tokens=4096, client=None)`:
      - Build `system_blocks: list[dict]` starting with system_md (always cached); conditionally append few_shot_md and anti_patterns_md blocks (each cached). Max 3 blocks (matches the 4-marker SDK ceiling minus the user message).
      - If `schema` given: `kwargs["output_format"] = schema`, call `cli.messages.parse(**kwargs)`, return `response.parsed_output`.
      - Else: call `cli.messages.create(**kwargs)`, return `response.content[0].text`.
      - Build `usage` dict from `response.usage` getattr-with-fallback for cache_read/creation tokens (older SDK Message shapes may omit when 0).
    - Wrap nothing in try/except here — let exceptions propagate; stages handle per RESEARCH Code Examples Ex 3.

    PART C — Create `tests/test_llm_client.py` with the 9 behaviors above using the `mock_anthropic_client` fixture (created in Task 6 below — but write the tests now using `pytest.importorskip("app.llm.client")` so they collect independently).
    - Use a tiny Pydantic model in the parse test: `class _TestSchema(BaseModel): field: str`.
    - For env-var test, use `monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)`.
  </action>
  <verify>
    <automated>python -m pytest tests/test_llm_client.py -x -q</automated>
  </verify>
  <done>
    app/llm/client.py exports cached_message + get_anthropic_client; all 9 tests green; module imports cleanly via `python -c "from app.llm.client import cached_message"`.
  </done>
</task>

<task type="auto" tdd="true">
  <name>Task 4: Create app/runs/manifest.py + tests/test_manifest.py</name>
  <files>app/runs/__init__.py, app/runs/manifest.py, tests/test_manifest.py</files>
  <behavior>
    - test_write_initial_manifest_includes_5_stages_pending: after write_initial_manifest, run.json has top-level slug/pilar/angulo/framework/formato/status/created_at/updated_at; `stages` dict has all 5 keys (strategist, copywriter, critic, rewriter, presenter) with strategist={"status":"ok","completed_at":...} and others={"status":"pending"}.
    - test_write_initial_manifest_with_deferred_status: status="deferred" supports defer flow (D-2b-10).
    - test_update_stage_status_preserves_other_stages: write initial → update copywriter to running → assert critic/rewriter/presenter still pending; updated_at changed.
    - test_update_stage_status_merges_existing_keys: stage already has {"status":"running","iterations_done":1}; update with iterations_done=2 → merged result has status="running" AND iterations_done=2.
    - test_read_manifest_returns_dict: round-trip read of a written manifest equals the input modulo updated_at.
    - test_copy_to_latest_replaces_existing_dir: pre-populate latest with stale `run.json` + `strategy.md` → call copy_to_latest → old files gone, new files present.
    - test_copy_to_latest_preserves_subdirs: source has drafts/v01.md and scores/v01.json → copy → all subdirs replicated.
    - test_update_stage_status_atomic_under_simulated_crash: monkeypatch os.replace inside app.scrapers.atomic to raise → original manifest preserved (mirrors tests/test_atomic_write.py:test_atomic_write_survives_simulated_crash_before_replace).
  </behavior>
  <action>
    PART A — Create `app/runs/__init__.py` empty.

    PART B — Create `app/runs/manifest.py` per PATTERNS.md "app/runs/manifest.py" section (lines 645-702):
    - Imports: `import json, shutil; from datetime import datetime; from pathlib import Path; from typing import Any; from app.scrapers.atomic import write_json_atomic` (DO NOT reimplement atomic write).
    - Module-level constant: `LATEST_DIR_NAME = "latest"`.
    - `write_initial_manifest(run_dir, *, slug, pilar, angulo, framework, formato, status, created_at) -> dict[str, Any]`:
      - Build manifest dict with 5-stage skeleton — strategist preset to `{"status":"ok","completed_at":created_at}`, others to `{"status":"pending"}`.
      - `write_json_atomic(run_dir / "run.json", manifest)`.
      - Return manifest (caller logs).
    - `update_stage_status(run_dir, stage, **stage_status) -> None`:
      - read-modify-write: load run.json, merge stage_status into manifest["stages"][stage] (keep existing keys), update top-level updated_at to `datetime.now().isoformat(timespec="seconds")`, atomic-write back.
    - `read_manifest(run_dir) -> dict`: simple json.loads of run.json.
    - `copy_to_latest(run_dir, latest_dir) -> None`: if latest_dir exists, `shutil.rmtree(latest_dir)` then `shutil.copytree(run_dir, latest_dir)`.

    PART C — Create `tests/test_manifest.py` with the 8 behaviors above. Use `tmp_path` for run_dir + latest_dir. Mirror the shape of `tests/test_atomic_write.py` (existing analog).
    - For atomic crash test: `monkeypatch.setattr("app.scrapers.atomic.os.replace", lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("simulated crash")))` then assert original manifest unchanged after the failed update.
  </action>
  <verify>
    <automated>python -m pytest tests/test_manifest.py -x -q</automated>
  </verify>
  <done>
    app/runs/manifest.py exports the 4 functions; all 8 manifest tests green; reuses write_json_atomic (no atomic-write reimplementation grep `os.replace` in manifest.py returns 0 hits).
  </done>
</task>

<task type="auto" tdd="false">
  <name>Task 5: Author 8 LLM stub fixtures + 3 minimal data fixtures</name>
  <files>tests/fixtures/llm_responses/strategist_proposes_carreira.json, tests/fixtures/llm_responses/strategist_defers_window_closed.json, tests/fixtures/llm_responses/copywriter_5_drafts.json, tests/fixtures/llm_responses/critic_pass.json, tests/fixtures/llm_responses/critic_fails_anti_pattern.json, tests/fixtures/llm_responses/critic_needs_revision.json, tests/fixtures/llm_responses/rewriter_fixed.json, tests/fixtures/llm_responses/presenter_top3.json, tests/fixtures/situacao_minimal.json, tests/fixtures/strategy_minimal.md, tests/fixtures/draft_minimal.md</files>
  <action>
    Create tests/fixtures/llm_responses/ directory.

    PART A — 8 LLM stub JSONs matching SDK Message shape (per RESEARCH §Pattern F lines 647-674 + CONTEXT schemas). Each file MUST contain top-level fields: `id`, `model` (always "claude-sonnet-4-6"), `stop_reason` ("end_turn"), `content` (list of {"type":"text","text":...} blocks) OR `parsed_output` (dict for messages.parse path), and `usage` ({input_tokens, output_tokens, cache_read_input_tokens, cache_creation_input_tokens}).

    1. `strategist_proposes_carreira.json` — content[0].text = a strategy.md body with frontmatter `decision: post`, pilar: carreira, angulo: "Reflexao 1 mes na Mobilli como junior", framework: BAB, predicted_engagement_prior: 0.62, briefing_used: null, plus rationale section "Por que agora" citing `gaps[0]` and `audience_themes`. Usage: cache_read_input_tokens: 0 (first call), cache_creation_input_tokens: 1500.

    2. `strategist_defers_window_closed.json` — content[0].text = strategy.md body with `decision: defer`, "Por que NAO postar hoje" citing `window_status=JANELA_FECHADA`, `next_ideal_date: 2026-05-17`. Usage: typical.

    3. `copywriter_5_drafts.json` — single LLM response producing 1 draft (the test will call set_next 5x for 5 drafts; this fixture is the per-call shape). content[0].text = a frontmatter draft v01 with angle: "Numeros concretos do primeiro mes", framework: BAB, hook_type: numero_especifico. Use cache_read_input_tokens: 1800 (cache hit after first call).

    4. `critic_pass.json` — exact shape from RESEARCH lines 647-674 (parsed_output path, not content). All scores >0.7, anti_pattern_breakdown.llm_struct_pass=true, needs_revision=false, edit_notes=[].

    5. `critic_fails_anti_pattern.json` — parsed_output with anti_pattern_breakdown.llm_struct_pass=false ("Hook genérico"), voice_match=0.65, needs_revision=true, edit_notes=["Reescrever hook abandonando lista numerada generica"].

    6. `critic_needs_revision.json` — anti_pattern_breakdown.llm_struct_pass=true (regex+struct OK) BUT needs_revision=true because voice_match=0.45 with rationale "Frase 4 soa coach corporativo". edit_notes lists 1-2 specific actions.

    7. `rewriter_fixed.json` — content[0].text = frontmatter draft `v01-r1` with iteration: 1, parent_draft: v01, edited body. Usage: cache hit.

    8. `presenter_top3.json` — UNUSED IN V1 (presenter is pure-Python sort, no LLM call per RESEARCH line 96). Create a minimal stub anyway in case Plan E adds optional LLM rationale: parsed_output dict with `por_que_este_e_melhor: "Hook abre com numero concreto"`. Note in fixture: `// note: presenter is pure-Python in v1; this stub reserved for optional rationale call`.

    PART B — 3 minimal data fixtures:

    9. `tests/fixtures/situacao_minimal.json` — minimum viable situacao.json matching `app/analyst/report.py:SituacaoReport` shape (RZON-02). Required fields: status: "ok", now (ISO with TZ), weekday/weekday_pt, window_status: "JANELA_IDEAL", window_message, days_since_last_scrape: 1, last_post (date/pilar/engagement), days_since_last_post: 21, pillar_distribution_30d (dict with 4 pilares — automacao/bi_dados/carreira/tendencias — each with count/percent/ideal_percent/gap_percent), gaps (carreira gap_percent: -8.9), top_hooks_30d, audience_themes (top theme: "junior" count=8), top_k_posts (3-5 entries with text+engagement).

    10. `tests/fixtures/strategy_minimal.md` — strategy.md with full frontmatter per CONTEXT schema (lines 188-202): slug, decision: post, pilar: carreira, angulo, framework: BAB, formato: text, hook_type, predicted_engagement_prior, briefing_used: null, created_at. Body has 4 sections: "## Decisao", "## Por que agora", "## Por que este angulo", "## Predicao", "## Riscos".

    11. `tests/fixtures/draft_minimal.md` — draft v01 with frontmatter per CONTEXT schema (lines 240-258): draft_id, angle, framework, hook_type, predicted_score, created_at, iteration: 0, parent_draft: null. Body is a short PT-BR draft (3-5 lines, with acentos to test cp1252 path).
  </action>
  <verify>
    <automated>python -c "import json; from pathlib import Path; [json.loads(p.read_text(encoding='utf-8')) for p in Path('tests/fixtures/llm_responses').glob('*.json')]; print('all LLM fixtures parse')" && python -c "import frontmatter; p=frontmatter.load('tests/fixtures/strategy_minimal.md'); assert p['decision']=='post'; p2=frontmatter.load('tests/fixtures/draft_minimal.md'); assert p2['draft_id']=='v01'; import json; s=json.loads(open('tests/fixtures/situacao_minimal.json',encoding='utf-8').read()); assert s['status']=='ok'; print('OK')"</automated>
  </verify>
  <done>11 fixture files created; all parse cleanly; situacao_minimal.json passes shape check (status=ok, all RZON-02 keys present); strategy_minimal.md and draft_minimal.md parse via python-frontmatter with expected keys.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 6: Extend tests/conftest.py with mock_anthropic_client + _load_fixture</name>
  <files>tests/conftest.py</files>
  <behavior>
    - Existing fresh_db fixture remains untouched and still works for all P1/P2a tests.
    - mock_anthropic_client fixture replaces both `anthropic.Anthropic` and `app.llm.client.Anthropic` with a FakeAnthropic class.
    - FakeAnthropic instance exposes `messages.set_next("fixture_name")` so tests can pre-load which response to return.
    - FakeAnthropic.messages.create AND FakeAnthropic.messages.parse both consume the queued fixture name and return a SimpleNamespace mimicking anthropic.types.Message (with .content as list of SimpleNamespace, .usage as SimpleNamespace, optional .parsed_output).
    - FakeAnthropic.messages._call_log accumulates {method, kwargs} per call for tests to assert on cache_control placement.
    - _load_fixture(name) reads tests/fixtures/llm_responses/{name}.json and returns the parsed dict.
  </behavior>
  <action>
    APPEND to existing `tests/conftest.py` (do NOT rewrite — preserve `fresh_db` fixture per Wave 0 requirement). Per PATTERNS.md "tests/conftest.py" section (lines 774-838) verbatim with these adaptations:

    - Imports to add: `import json`, `from types import SimpleNamespace`, `from typing import Any`.
    - Module-level constant: `FIXTURES = Path(__file__).parent / "fixtures" / "llm_responses"` (after existing imports).
    - `_load_fixture(name: str) -> dict[str, Any]` — reads `FIXTURES / f"{name}.json"`.
    - `_FakeUsage(SimpleNamespace)` and `_FakeMessage(SimpleNamespace)` classes — mimics anthropic.types.Usage / Message.
    - `_build_fake_response(fixture: dict[str, Any]) -> _FakeMessage` — builds the response object: usage from fixture["usage"], content as list of SimpleNamespace per fixture["content"] blocks, optional `parsed_output` if fixture has the key (then it can be a Pydantic-like attribute access OR a plain dict — tests will do `result.parsed_output` so SimpleNamespace works for nested dicts only if explicitly converted; for v1, set `parsed_output` to whatever the fixture dict says — tests for messages.parse path use `parsed_output` as a plain dict and access via [] indexing in the critic — CONFIRM with critic test author).
    - `_FakeMessages` class with `_call_log: list`, `_pending: str = "strategist_proposes_carreira"`, `set_next(name)`, `create(**kwargs)`, `parse(**kwargs)` — both methods log the call and return _build_fake_response(_load_fixture(self._pending)).
    - `FakeAnthropic` class — `__init__(self, **kwargs)` ignores all kwargs (timeout, etc.), `self.messages = _FakeMessages()`.
    - `@pytest.fixture` `mock_anthropic_client(monkeypatch)` — monkeypatches BOTH `anthropic.Anthropic` AND `app.llm.client.Anthropic` to `lambda **kw: fake`. Returns the fake instance.

    Verify nothing else changes by running existing tests via the verify command.
  </action>
  <verify>
    <automated>python -m pytest tests/ -x -q -m "not live" --collect-only 2>&amp;1 | tail -5 &amp;&amp; python -m pytest tests/ -x -q -m "not live"</automated>
  </verify>
  <done>tests/conftest.py has both fresh_db AND mock_anthropic_client fixtures; collection shows >=136 tests (no regressions); full mock suite green; mock fixture importable via `from tests.conftest import mock_anthropic_client` (or just used as test param).</done>
</task>

<task type="auto" tdd="false">
  <name>Task 7: Create 7 stage-test stubs (importorskip) so REQ test commands resolve</name>
  <files>tests/test_anti_patterns.py, tests/test_strategist.py, tests/test_copywriter.py, tests/test_critic.py, tests/test_rewriter.py, tests/test_presenter.py, tests/test_pipeline_e2e.py</files>
  <action>
    Each stub file is ~15 lines: docstring + `pytest.importorskip("app.{stage}")` at top + ONE placeholder test that imports the module via `importorskip` and just asserts `True` (so the file collects but the suite reports a single test that auto-skips when the module doesn't yet exist). This makes the VALIDATION.md test commands (e.g., `pytest tests/test_strategist.py::test_emits_strategy_md_from_situacao -x`) parseable by pytest's collector — they'll error with "test does not exist" instead of "file not found" until Plans B-E add real tests, which is the desired Wave 0 signaling per VALIDATION.md.

    Per PATTERNS.md §S9 (`pytest.importorskip` pattern from `tests/analyst/test_report.py:17`):

    1. `tests/test_anti_patterns.py` — `pytest.importorskip("app.critic.anti_patterns")`. One test `test_module_collects_when_present`.
    2. `tests/test_strategist.py` — `pytest.importorskip("app.strategist.strategy")`. One test stub.
    3. `tests/test_copywriter.py` — `pytest.importorskip("app.copywriter.generation")`. One test stub.
    4. `tests/test_critic.py` — `pytest.importorskip("app.critic.critic")`. One test stub.
    5. `tests/test_rewriter.py` — `pytest.importorskip("app.rewriter.rewriter")`. One test stub.
    6. `tests/test_presenter.py` — `pytest.importorskip("app.presenter.presenter")`. One test stub.
    7. `tests/test_pipeline_e2e.py` — `pytest.importorskip("app.strategist.strategy")`. One test stub for the mocked happy path; ALSO declare `pytestmark = pytest.mark.live` ONLY on a single placeholder `test_pipeline_e2e_live_real_api` — wrapped in `@pytest.mark.live` decorator on that one test alone (NOT module-level mark, so non-live tests in the file still run). For Wave 0, both tests are `pytest.skip("Plan E: pipeline E2E")` placeholders.

    Each file ends with a comment: `# Real tests added in Plan {B|C|D|E} — see VALIDATION.md §"Per-Task Verification Map"`.

    Also register the `live` marker if not already (check `pytest.ini` / `pyproject.toml` / `conftest.py`). If the `live` marker raises a PytestUnknownMarkWarning when pytest collects, add `markers = ["live: tests against real APIs (skipped by default)"]` to `pyproject.toml` `[tool.pytest.ini_options]` section. Skip this step if marker already registered (grep `live:` in pyproject/pytest.ini/conftest first).
  </action>
  <verify>
    <automated>python -m pytest tests/ -q -m "not live" --collect-only 2>&amp;1 | grep -E "(test_anti_patterns|test_strategist|test_copywriter|test_critic|test_rewriter|test_presenter|test_pipeline_e2e)" &amp;&amp; python -m pytest tests/ -x -q -m "not live"</automated>
  </verify>
  <done>7 new test files exist; all collect; full mock suite green (existing 136 + 2 new test_atomic + N new test_llm_client + 8 new test_manifest + 7 placeholder skips = no regressions); `live` marker registered (no warnings).</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| local CLI -> Anthropic API | API key crosses HTTPS to api.anthropic.com |
| user CLI args -> file paths | --situacao, --brief, --run paths user-supplied (validated via _validate_path_argument in stages) |
| pytest fixture -> mock SDK | Fake replaces real Anthropic; no network from tests |

## STRIDE Threat Register

| Threat ID | Category | Component | Disposition | Mitigation Plan |
|-----------|----------|-----------|-------------|-----------------|
| T-2b-01 | Information Disclosure | API key in process argv | mitigate | `get_anthropic_client()` reads `os.environ["ANTHROPIC_API_KEY"]` ONLY; no `--api-key` CLI flag in this plan or any P2b plan |
| T-2b-02 | Information Disclosure | API key in commit | mitigate | `.env` already in `.gitignore` (P0); no API key in any test fixture |
| T-2b-03 | Information Disclosure | API key in error logs | mitigate | Anthropic SDK does not log key by default; verify via `ANTHROPIC_LOG=debug` smoke (Wave 0 Task 1) |
| T-2b-04 | Tampering | Path traversal via --brief / --run | mitigate | All P2b CLIs (Plans B-E) reuse `_validate_path_argument` from `app/analyst/__main__.py:49-63` (T-2a-06 pattern) |
| T-2b-05 | DoS (self-inflicted) | Cost runaway from infinite loop | mitigate | REFI-02 max 3 iter (enforced in Plan D) + SDK timeout override 60s in `app/llm/client.py` |
| T-2b-06 | DoS | Long stage hangs anthropic connection | mitigate | `Anthropic(timeout=60.0)` in `get_anthropic_client()` (default 10min too high, RESEARCH §Pitfall 2) |
| T-2b-SC | Tampering | npm/pip install supply chain (anthropic, python-frontmatter) | mitigate | Task 0 blocking-human checkpoint verifies legitimacy via pypi.org; both packages tagged [ASSUMED] in RESEARCH §Package Legitimacy Audit |
| T-2b-07 | Information Disclosure | Stub fixtures contain real API responses with metadata | accept | Fixtures are synthetic; no real `_request_id` or PII; safe to commit |
</threat_model>

<verification>
After all 7 tasks complete:
1. `python -m pytest tests/ -x -q -m "not live"` — full mock suite green; >=136 existing tests + new tests = no regressions.
2. `python -c "from app.llm.client import cached_message, get_anthropic_client; from app.runs.manifest import write_initial_manifest, update_stage_status, copy_to_latest, read_manifest; from app._io import print_json; from app.scrapers.atomic import write_text_atomic; print('all imports OK')"` — all foundation modules importable.
3. `python -c "import anthropic; from anthropic import Anthropic; assert hasattr(Anthropic.__init__, '__doc__'); assert hasattr(Anthropic().messages, 'parse'); print('SDK >= 0.95 confirmed:', anthropic.__version__)"` — SDK upgrade confirmed (uses placeholder ANTHROPIC_API_KEY, no network).
4. `ls tests/fixtures/llm_responses/` shows 8 JSON files; `ls tests/fixtures/` shows situacao_minimal.json + strategy_minimal.md + draft_minimal.md + existing P1/P2a fixtures.
5. `grep -rn "from anthropic import Anthropic" app/ | grep -v "app/llm/"` returns 0 results — only `app/llm/client.py` imports SDK directly (RESEARCH Anti-Pattern guard).
</verification>

<success_criteria>
- [ ] requirements.txt pins anthropic>=0.95,&lt;1.0 and python-frontmatter>=1.1.0
- [ ] Both packages installed in active env; SDK smoke check passes (`messages.parse` exists)
- [ ] app/_io.py created with `print_json`; analyst/__main__.py refactored to use it; all existing tests still green
- [ ] app/scrapers/atomic.py has new `write_text_atomic`; 2 new tests in test_atomic_write.py green
- [ ] app/llm/client.py exports `cached_message` + `get_anthropic_client`; 9 tests in test_llm_client.py green
- [ ] app/runs/manifest.py exports 4 functions (write_initial_manifest, update_stage_status, read_manifest, copy_to_latest); 8 tests in test_manifest.py green
- [ ] tests/conftest.py extended with `mock_anthropic_client` + `_load_fixture` (fresh_db preserved)
- [ ] tests/fixtures/llm_responses/ has 8 JSONs; tests/fixtures/ has situacao_minimal.json + strategy_minimal.md + draft_minimal.md
- [ ] 7 stage test stubs (importorskip) exist and collect; `live` marker registered
- [ ] Full mock suite (`pytest -m "not live"`) green; existing 136 tests have ZERO regressions
- [ ] `<threat_model>` covers T-2b-01..07 + T-2b-SC; package legitimacy checkpoint approved
</success_criteria>

<output>
Create `.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02b-01-SUMMARY.md` when done.
Summary MUST list: SDK version installed, frontmatter version, file count by category (lib/test/fixture), test count delta, and any deviations from plan.
</output>
