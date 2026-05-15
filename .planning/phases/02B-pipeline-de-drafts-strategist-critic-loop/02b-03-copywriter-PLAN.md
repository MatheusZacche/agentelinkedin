---
phase: 02B-pipeline-de-drafts-strategist-critic-loop
plan: 03
type: execute
wave: 2
depends_on: ["02B-01", "02B-02"]
files_modified:
  - app/copywriter/__init__.py
  - app/copywriter/__main__.py
  - app/copywriter/generation.py
  - app/copywriter/draft_writer.py
  - prompts/copywriter.md
  - tests/test_copywriter.py
  - tests/fixtures/llm_responses/copywriter_5_drafts.json     # may need refinement
  - tests/fixtures/llm_responses/copywriter_draft_v01.json   # NEW per-call fixture
  - tests/fixtures/llm_responses/copywriter_draft_v02.json   # NEW per-call fixture (different angle)
  - tests/fixtures/llm_responses/copywriter_draft_v03.json
  - tests/fixtures/llm_responses/copywriter_draft_v04.json
  - tests/fixtures/llm_responses/copywriter_draft_v05.json
autonomous: true
requirements: [DRAFT-01, DRAFT-02, DRAFT-03, DRAFT-04]

must_haves:
  truths:
    - "User can run `python -m app.copywriter` after strategist succeeds and get 5 drafts in data/runs/<slug>/drafts/v01.md..v05.md"
    - "Copywriter reads strategy.md + situacao.json (top-K) + optional brief (DRAFT-01)"
    - "Top-K posts are passed as the SECOND system block with cache_control (DRAFT-02)"
    - "5 LLM calls produce drafts with DISTINCT angles via per-call angle_hint in user_prompt (DRAFT-03)"
    - "Each draft has frontmatter: draft_id, angle, framework, hook_type, predicted_score, created_at, iteration: 0, parent_draft: null (DRAFT-04 schema)"
    - "Drafts saved atomically to data/runs/<slug>/drafts/v0N.md (DRAFT-04 location)"
    - "If strategist deferred (run.json.status='deferred'), copywriter prints reason + exits 5 (D-2b-10)"
    - "Cache hits engage by call #2 (cache_read_input_tokens > 0 in usage logs from call 2 onwards)"
    - "After success, run.json.stages.copywriter = {status: ok, drafts_count: 5, completed_at: ISO}"
  artifacts:
    - path: "app/copywriter/generation.py"
      provides: "generate_drafts() — N=5 LLM calls with shared cache + distinct angle hints"
      exports: ["generate_drafts", "DraftReport"]
    - path: "app/copywriter/draft_writer.py"
      provides: "write_draft() — frontmatter + atomic file write"
      exports: ["write_draft", "render_few_shot"]
    - path: "app/copywriter/__main__.py"
      provides: "CLI thin (defer guard + 5-draft loop + manifest update)"
      exports: ["main"]
    - path: "prompts/copywriter.md"
      provides: "system prompt with charter + 5-trait + DRAFT-03 distinct-angle instruction"
      contains: "Charter"
  key_links:
    - from: "app/copywriter/__main__.py"
      to: "app/copywriter/generation.py:generate_drafts"
      via: "imports + calls with strategy_meta + situacao + brief_text + n=5 + llm_client"
      pattern: "from app.copywriter.generation import generate_drafts"
    - from: "app/copywriter/generation.py"
      to: "app/llm/client.py:cached_message"
      via: "5 calls with stage='copywriter', few_shot_md=top-K rendered, anti_patterns_md=anti_patterns.md"
      pattern: "cached_message.*stage=.copywriter."
    - from: "app/copywriter/__main__.py"
      to: "app/runs/manifest.py"
      via: "read_manifest (defer guard) + update_stage_status + copy_to_latest"
      pattern: "from app.runs.manifest import"
    - from: "app/copywriter/draft_writer.py"
      to: "app/scrapers/atomic.py:write_text_atomic"
      via: "atomic markdown write"
      pattern: "from app.scrapers.atomic import write_text_atomic"
---

<objective>
Implement the copywriter stage — generates N=5 distinct draft variations from a strategy.md, anchored in the user's voice via cached top-K few-shot. Reads strategy + situacao.top_k_posts + optional briefing; writes 5 atomic markdown files with frontmatter; updates run.json.

Implements: DRAFT-01 (reads strategy + top-K + brief), DRAFT-02 (top-K cached few-shot), DRAFT-03 (N=5 distinct angles), DRAFT-04 (saved to data/runs/<slug>/drafts/v0N.md).

Purpose: Block 2 of the pipeline. Validates the 3-cache-block architecture under real LLM-call repetition (D-2b-03 cache hits prove themselves here).
Output: `app/copywriter/` package + `prompts/copywriter.md` + ~12 tests covering all 4 REQs + 5 per-call LLM fixtures.
</objective>

<execution_context>
@$HOME/.claude/get-shit-done/workflows/execute-plan.md
@$HOME/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@CLAUDE.md
@.planning/STATE.md
@.planning/REQUIREMENTS.md
@.planning/PROJECT.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02B-CONTEXT.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02B-PATTERNS.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02B-RESEARCH.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02b-01-SUMMARY.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02b-02-SUMMARY.md
@app/strategist/__main__.py
@app/strategist/strategy.py
@app/llm/client.py
@app/runs/manifest.py
@app/_io.py
@app/scrapers/atomic.py
@templates/anti_patterns.md
@tests/fixtures/strategy_minimal.md
@tests/fixtures/situacao_minimal.json

<interfaces>
<!-- From earlier plans (already implemented and tested) -->

From app/llm/client.py:
```python
def cached_message(*, stage, system_md, few_shot_md, anti_patterns_md, user_prompt,
                   schema=None, max_tokens=4096, client=None) -> tuple[Any, dict[str, int]]: ...
```

From app/runs/manifest.py:
```python
def read_manifest(run_dir: Path) -> dict[str, Any]: ...
def update_stage_status(run_dir: Path, stage: str, **stage_status) -> None: ...
def copy_to_latest(run_dir: Path, latest_dir: Path) -> None: ...
```

From app/strategist/strategy.py (StrategyReport schema — copywriter consumes via frontmatter parse):
```python
@dataclass(frozen=True)
class StrategyReport:
    slug: str
    decision: str           # "post" | "defer" — copywriter must check
    pilar: str
    angulo: str
    framework: str
    formato: str
    hook_type: str
    predicted_engagement_prior: float
    briefing_used: str | None
    created_at: str
    rationale_md: str
    defer_reason: str | None
    next_ideal_date: str | None
```

NEW interface for app/copywriter/generation.py:
```python
@dataclass(frozen=True)
class DraftReport:
    draft_id: str           # "v01" .. "v05"
    angle: str
    framework: str
    hook_type: str
    predicted_score: float  # LLM-estimated; calibrated against critic in P6
    created_at: str         # ISO with TZ
    iteration: int = 0
    parent_draft: str | None = None
    body: str = ""

def generate_drafts(*, strategy: dict, situacao: dict, brief_text: str | None,
                    n: int = 5, now: datetime, llm_client=None) -> list[DraftReport]: ...
```

NEW interface for app/copywriter/draft_writer.py:
```python
def write_draft(draft: DraftReport, out_path: Path) -> None: ...
def render_few_shot(top_k_posts: tuple[dict, ...] | list[dict]) -> str: ...
```
</interfaces>
</context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: Author prompts/copywriter.md + create app/copywriter/draft_writer.py + render_few_shot</name>
  <files>app/copywriter/__init__.py, app/copywriter/draft_writer.py, prompts/copywriter.md, tests/test_copywriter.py</files>
  <behavior>
    render_few_shot:
    - test_render_few_shot_uses_max_5_posts: input list of 7 posts -> output mentions only first 5 (sorted by engagement desc).
    - test_render_few_shot_includes_text_and_engagement: each rendered entry contains the post text (truncated to 500 chars) AND engagement_rate value.
    - test_render_few_shot_handles_empty: input=[] -> returns empty string (not crash; copywriter should still proceed without few-shot in degenerate case).
    - test_render_few_shot_handles_unicode_acentos: post text with "ção" in it survives the rendering (no UnicodeEncodeError).

    write_draft:
    - test_write_draft_emits_full_frontmatter: write_draft + frontmatter.load round-trip yields all 8 keys (draft_id, angle, framework, hook_type, predicted_score, created_at, iteration, parent_draft).
    - test_write_draft_writes_atomically: tmp_path/drafts/v01.md created; no .tmp residue (mirrors test_atomic_write).
    - test_write_draft_created_at_is_string_not_datetime (Pitfall 7): frontmatter.load returns `created_at` as str, not datetime.datetime.
    - test_write_draft_parent_draft_is_null_for_iteration_zero: iteration=0 -> parent_draft=None in frontmatter (PyYAML emits as `null`).
    - test_write_draft_handles_pt_br_body: body contains "ç" + "ã" + travessao-free PT-BR -> file readable as utf-8.
  </behavior>
  <action>
    PART A — Create `app/copywriter/__init__.py` empty.

    PART B — Author `prompts/copywriter.md` (D-2b-04 + Discretion: charter embedded). Sections:

    ```
    # Copywriter do agente LinkedIn

    [Charter — 5 traits do PROJECT.md §Caracter do Agente]
    Voce e:
    1. Honesto: nao inventa numeros; se strategy.md nao tem o numero, nao chuta
    2. Pode recusar: se o angulo nao tem como ser especifico, sinaliza no draft
    3. Mostra raciocinio: cada draft tem um angulo declarado no frontmatter
    4. Pessimista no critico: voce sabe que vai ser criticado em seguida; entrega solido
    5. Tom sobrio: PT-BR direto, sem hype, sem game-changer, sem mindset, sem travessao

    ## Papel
    Gerar drafts de post LinkedIn no estilo do autor, ancorado em:
    - Strategy do strategist (pilar, angulo geral, framework)
    - Briefing opcional do usuario
    - Top-K posts do autor (few-shot — voz, estrutura)

    ## Inputs disponiveis (cached)
    1. Top-K posts do autor (few-shot — match a voz, hooks que funcionaram)
    2. Anti-padroes (templates/anti_patterns.md — NUNCA usar)

    ## Output esperado
    Markdown com frontmatter YAML. Schema OBRIGATORIO:

    ---
    draft_id: v01    # informado pelo CLI; voce recebe
    angle: <frase curta descrevendo ESTE angulo especifico (DIFERENTE dos outros 4 drafts)>
    framework: <herde do strategy>
    hook_type: <descricao curta — cena_temporal_especifica | numero_concreto | pergunta_especifica | ...>
    predicted_score: <float 0..1 — sua propria estimativa de engagement>
    created_at: <ISO 8601>
    iteration: 0
    parent_draft: null
    ---

    [TEXTO DO POST EM PT-BR, sem travessao]

    ## Regras
    - DISTINCT ANGLES: cada chamada recebe um angle_hint diferente; respeite
    - Hook: primeiras 2 linhas devem ter cena/numero/nome especifico (nunca generico)
    - Voz: imite o padrao de voz dos top-K posts (sintaxe, ritmo, recursos)
    - Anti-padroes: NUNCA use os hooks/vocabulario listados em templates/anti_patterns.md
    - Tamanho: 600-1500 chars (sweet spot LinkedIn)
    - Sem travessao (CLAUDE.md: "Sem travessao na escrita PT-BR")
    - Sem pergunta final generica
    ```

    PART C — Create `app/copywriter/draft_writer.py`:
    - Module docstring referencing DRAFT-04 (file location) and Pitfall 7 (datetime as ISO string).
    - Imports: `frontmatter`, `from pathlib import Path`, `from app.scrapers.atomic import write_text_atomic`, `from app.copywriter.generation import DraftReport` (forward ref OK).
    - `render_few_shot(top_k_posts) -> str`: takes list/tuple of dicts (each has `text` + `engagement_rate` per situacao schema). Sort desc by engagement_rate, take first 5, format as numbered markdown:
      ```
      # Top-K posts do autor (few-shot — engagement_rate mostrado)

      ## Post 1 (engagement_rate: 4.61)
      [text truncated to 500 chars + "..." if longer]

      ## Post 2 (engagement_rate: 3.92)
      [text]
      ```
      Return "" if input empty (degenerate case allowed; copywriter proceeds without few-shot).
    - `write_draft(draft: DraftReport, out_path: Path) -> None`:
      - Build dict from dataclasses.asdict(draft); pop `body`.
      - All values must be serializable (ensure created_at is str — caller's responsibility but defensive `str(draft.created_at)`).
      - `post = frontmatter.Post(content=draft.body, **metadata)`.
      - `text = frontmatter.dumps(post)`.
      - `out_path.parent.mkdir(parents=True, exist_ok=True)`.
      - `write_text_atomic(out_path, text)`.

    PART D — Replace stub `tests/test_copywriter.py` with new test file. Add 9 tests above. For write_draft tests, construct a DraftReport via `DraftReport(draft_id="v01", angle="x", framework="BAB", hook_type="numero", predicted_score=0.7, created_at="2026-05-15T14:32:01-03:00", body="post body com ção")`.
    Note: DraftReport is defined in generation.py created in Task 2. For Task 1 tests, either declare a temporary inline dataclass with same fields OR move the dataclass to draft_writer.py and re-export from generation.py. Recommendation: define DraftReport in `app/copywriter/generation.py` (Task 2) and use forward import in draft_writer.py — Task 1 tests use `pytest.importorskip("app.copywriter.generation")` so they skip until Task 2 lands. Order Task 1 to NOT depend on DraftReport: render_few_shot tests don't need DraftReport. Move write_draft tests to Task 2 where DraftReport exists. Adjust: Task 1 tests = render_few_shot (4 tests) + 1 placeholder for write_draft import-only. Task 2 tests add the 5 write_draft tests.
  </action>
  <verify>
    <automated>python -m pytest tests/test_copywriter.py -x -q -k "few_shot or import"</automated>
  </verify>
  <done>prompts/copywriter.md exists with schema + charter + DISTINCT ANGLES rule; app/copywriter/draft_writer.py exports render_few_shot + write_draft; 4 render_few_shot tests green; module imports cleanly.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 2: Create app/copywriter/generation.py — generate_drafts() with N=5 LLM calls</name>
  <files>app/copywriter/generation.py, tests/test_copywriter.py, tests/fixtures/llm_responses/copywriter_draft_v01.json, tests/fixtures/llm_responses/copywriter_draft_v02.json, tests/fixtures/llm_responses/copywriter_draft_v03.json, tests/fixtures/llm_responses/copywriter_draft_v04.json, tests/fixtures/llm_responses/copywriter_draft_v05.json</files>
  <behavior>
    - test_generate_drafts_makes_n_calls (DRAFT-03 partial): n=5 -> mock_anthropic_client.messages._call_log has length 5.
    - test_generate_drafts_returns_n_drafts_with_distinct_angles (DRAFT-03): with 5 fixtures (v01..v05) each authored with different angle, returned list has len==5 AND set(d.angle for d in drafts) has len==5 (no duplicates).
    - test_generate_drafts_passes_top_k_as_few_shot_block (DRAFT-02): each call's kwargs["system"] is a list of 3 blocks; second block text equals render_few_shot(situacao["top_k_posts"]); each block has cache_control={"type":"ephemeral"}.
    - test_generate_drafts_passes_anti_patterns_as_third_block: third system block text equals contents of templates/anti_patterns.md.
    - test_generate_drafts_passes_strategy_in_user_prompt (DRAFT-01): each call's kwargs["messages"][0]["content"] (user_prompt) contains strategy["pilar"] AND strategy["angulo"] AND strategy["framework"].
    - test_generate_drafts_includes_brief_in_user_prompt_when_passed (DRAFT-01): brief_text="Foco em primeiros 30 dias" -> at least one call's user_prompt contains "primeiros 30 dias".
    - test_generate_drafts_passes_distinct_angle_hint_per_call (DRAFT-03 mechanism): user_prompt for call N contains "Angulo #N" or unique hint string per call (assert 5 different angle hints in the 5 user_prompts).
    - test_generate_drafts_assigns_iteration_zero_and_no_parent: every returned DraftReport has iteration==0 and parent_draft is None.
    - test_generate_drafts_assigns_v01_through_v0N_ids: returned drafts have draft_id v01, v02, v03, v04, v05 in order.
    - test_generate_drafts_handles_empty_top_k_gracefully: situacao["top_k_posts"]=[] -> calls still made; few_shot_md is "" (or None — tests assert second system block omitted OR empty).
    - test_draft_report_dataclass_is_frozen: instantiating then attempting to set attribute raises FrozenInstanceError.
    - 5 write_draft tests from Task 1 (moved here): emits full frontmatter, atomic write, created_at=str (Pitfall 7), parent_draft=None for iter 0, PT-BR body round-trip.
  </behavior>
  <action>
    PART A — Author 5 per-call LLM fixtures (v01..v05). Each is a `tests/fixtures/llm_responses/copywriter_draft_v0N.json`:
    - Top-level fields per Plan 02B-01 fixture shape: id, model, stop_reason, content, usage.
    - content[0].text = a frontmatter draft markdown:
      - v01: angle="Numeros concretos do primeiro mes", hook_type="numero_especifico", body opens with "8 dashboards entregues nas primeiras 4 semanas..."
      - v02: angle="Reflexao sobre mudanca de ferramenta", hook_type="cena_pessoal", body opens with "Ate fevereiro eu mexia em planilha. Hoje em Power BI..."
      - v03: angle="Comparacao antes vs depois", hook_type="contraste_temporal", body opens with "1 mes atras eu nao sabia o que era um data mart..."
      - v04: angle="Tres aprendizados especificos", hook_type="lista_curta_especifica", body has 3 numbered items with concrete examples (NOT generic).
      - v05: angle="Pergunta especifica para o time", hook_type="pergunta_concreta", body opens with cena ending in a specific Q like "Qual foi a metrica que voce so entendeu depois de errar?".
    - Each fixture frontmatter includes draft_id v0N + framework: BAB + iteration: 0 + parent_draft: null + predicted_score (varies 0.6..0.78 across drafts to make ranking interesting in Plan E).
    - Usage: cache_read_input_tokens=0 for v01 (cache write); cache_read_input_tokens=1800 for v02..v05 (cache hits validate D-2b-02).

    PART B — Create `app/copywriter/generation.py`:
    - Module docstring referencing DRAFT-01..04 + D-2b-03 (3 cache blocks) + D-2b-13 (cache hit tracking).
    - Imports: dataclass, datetime, frontmatter, functools, Path, Any. From `app.llm.client import cached_message`. From `app.copywriter.draft_writer import render_few_shot`.
    - `@dataclass(frozen=True) class DraftReport` per interface above.
    - `_load_prompt() -> str`: `@functools.lru_cache(maxsize=1)` reads `prompts/copywriter.md`.
    - `_load_anti_patterns() -> str`: same caching for `templates/anti_patterns.md`.
    - `_DEFAULT_ANGLE_HINTS = ("numero concreto", "cena temporal especifica", "comparacao antes vs depois", "tres aprendizados nominais", "pergunta especifica ancorada em cena")` — these become per-call angle hints (DRAFT-03 mechanism).
    - `_build_user_prompt(strategy: dict, brief_text: str | None, angle_idx: int, total: int) -> str`:
      - Format: "Strategy: pilar={pilar}, angulo geral={angulo}, framework={framework}, hook_type sugerido={hook_type}.\n\nAngle hint para esta variacao (#N de M): {hint}.\n\n[Brief: {brief}]\n\nGere o draft v0N agora."
      - hint = _DEFAULT_ANGLE_HINTS[angle_idx] if angle_idx < len(hints) else f"variacao livre #{angle_idx+1}".
    - `_parse_draft_response(text: str, draft_id: str, now: datetime) -> DraftReport`:
      - `post = frontmatter.loads(text)`.
      - Extract angle, framework, hook_type, predicted_score, iteration (default 0), parent_draft (default None) from post.metadata.
      - Override draft_id to caller's draft_id (LLM may emit wrong id; trust caller).
      - Override created_at to `now.isoformat()` (Pitfall 7 — always str).
      - Return DraftReport(body=post.content, ...).
    - `generate_drafts(*, strategy: dict, situacao: dict, brief_text: str | None, n: int = 5, now: datetime, llm_client=None) -> list[DraftReport]`:
      - Build `system_md = _load_prompt()`.
      - Build `few_shot_md = render_few_shot(situacao.get("top_k_posts", []))`. If empty string, pass None to cached_message (avoids empty cache block).
      - Build `anti_patterns_md = _load_anti_patterns()`.
      - Loop `for i in range(n)`: build user_prompt with angle_idx=i; call cached_message; parse; append to list. Set draft_id=f"v{i+1:02d}".
      - Return list.

    PART C — Add 12 tests to `tests/test_copywriter.py` per behavior list. Use `mock_anthropic_client` fixture. For per-call fixture switching, call `mock_anthropic_client.messages.set_next("copywriter_draft_v01")` then call generate_drafts which internally calls the mock 5 times. Strategy here: extend `_FakeMessages` to accept a list/queue OR have the test loop manually.

    BETTER STRATEGY (less invasive): extend the existing FakeMessages class in conftest.py to support `set_next_queue([f1, f2, f3, f4, f5])` that pops fixtures FIFO per call. If the conftest fixture from Plan 02B-01 only supports single set_next, extend it here as a tiny additive change (preserve set_next behavior; add set_next_queue method to _FakeMessages). Document this conftest extension explicitly in this task's action so executor remembers.

    Add to `_FakeMessages` class in `tests/conftest.py` (additive — keep set_next):
    ```python
    def set_next_queue(self, names: list[str]) -> None:
        self._pending_queue = list(names)
    def _next_fixture_name(self) -> str:
        if getattr(self, "_pending_queue", None):
            return self._pending_queue.pop(0)
        return getattr(self, "_pending", "strategist_proposes_carreira")
    # Update create() and parse() to use _next_fixture_name()
    ```

    For "test_generate_drafts_returns_n_drafts_with_distinct_angles":
    ```python
    mock_anthropic_client.messages.set_next_queue([
        "copywriter_draft_v01", "copywriter_draft_v02",
        "copywriter_draft_v03", "copywriter_draft_v04", "copywriter_draft_v05",
    ])
    drafts = generate_drafts(strategy=strategy_dict, situacao=situacao_dict,
                             brief_text=None, n=5, now=NOW)
    assert len({d.angle for d in drafts}) == 5
    ```
  </action>
  <verify>
    <automated>python -m pytest tests/test_copywriter.py -x -q -k "generate or draft_report or write_draft"</automated>
    <automated>python -m pytest tests/test_llm_client.py tests/test_manifest.py tests/test_strategist.py -x -q</automated>
  </verify>
  <done>app/copywriter/generation.py exports DraftReport + generate_drafts; 5 LLM fixtures created; conftest.py extended with set_next_queue (additive — set_next still works); 12+ tests green; full test_copywriter.py green; **conftest regression gate: Plan A and Plan B test files still pass after the conftest extension** (catches accidental breakage of the set_next single-call branch). Addresses plan-checker HIGH #3.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 3: Create app/copywriter/__main__.py CLI + defer guard + manifest update + e2e tests</name>
  <files>app/copywriter/__main__.py, tests/test_copywriter.py</files>
  <behavior>
    - test_main_writes_5_drafts_after_strategist_success: arrange a tmp_path with strategy_minimal.md + situacao_minimal.json + run.json (status="drafting", strategist=ok, others=pending) -> exit 0; tmp_path/runs/<slug>/drafts/v01.md..v05.md exist.
    - test_main_updates_run_json_stages_copywriter (DRAFT-04 manifest contract): after success, read_manifest(run_dir).stages.copywriter == {"status":"ok", "drafts_count": 5, "completed_at": ISO_str}.
    - test_main_copies_run_dir_to_latest_after_success: tmp_path/runs/latest/drafts/v01.md exists after main returns 0.
    - test_main_exits_5_when_run_json_status_is_deferred (D-2b-10): pre-populate run.json with status="deferred", defer_reason="window_closed", next_ideal_date="2026-05-17" -> main returns 5; print_json output has status="skipped", reason="strategist_deferred", message contains "2026-05-17".
    - test_main_exits_5_when_run_dir_missing: --run path/that/does/not/exist -> exit 5 with reason="run_dir_missing".
    - test_main_exits_5_when_strategy_md_missing: run dir exists but no strategy.md -> exit 5 with reason="strategy_missing".
    - test_main_uses_data_runs_latest_by_default: argv=[] (no --run) -> reads from data/runs/latest/. Mock cwd or use tmp_path indirection; OR use --output-root + symlink-equivalent (here tmp_path/runs/latest/).
    - test_main_argparse_invalid_arg_returns_2.
    - test_main_validates_run_path_argument: --run /etc/whatever (outside workspace+home) -> raises ValueError or returns nonzero.
    - test_main_handles_llm_failure_returns_1: monkeypatch generate_drafts to raise anthropic.APIConnectionError -> main returns 1; run.json.stages.copywriter status="failed" with error message.
  </behavior>
  <action>
    Create `app/copywriter/__main__.py` per PATTERNS.md "app/copywriter/__main__.py" section (lines 318-333) + Pattern E defer guard:

    - Module docstring referencing DRAFT-01..04, D-2b-09 (latest copy), D-2b-10 (defer guard), Pitfall 4 (latest race — accept v1).
    - Imports: argparse, json, logging, sys, datetime, pathlib.Path, ZoneInfo. From `app._io import print_json`. From `app.runs.manifest import read_manifest, update_stage_status, copy_to_latest`. From `app.copywriter.generation import generate_drafts`. From `app.copywriter.draft_writer import write_draft`. Import `anthropic` for error handling. Import `frontmatter` for parsing strategy.md.
    - Constants: TZ_BR, _EXIT_OK=0, _EXIT_REFUSED=5, _EXIT_FAILED=1.
    - Copy `_validate_path_argument` from app/strategist/__main__.py (per PATTERNS S4 — independent stages).
    - `_load_strategy(run_dir: Path) -> dict | None`: reads strategy.md via frontmatter.load, returns dict {pilar, angulo, framework, hook_type, formato, ...metadata}. Returns None if missing.
    - `_load_situacao(run_dir: Path) -> dict | None`: reads run_dir/situacao.json if present; if not, falls back to `data/runs/latest/situacao.json` from output-root; if neither, returns None and copywriter exits 5 with reason="situacao_missing".
      Note: situacao.json is NOT copied by strategist into the run dir by default (analyst writes it to its own run dir then copies to latest). Decide here: copywriter reads from `output_root/situacao-latest.json` (path used by analyst) by default. Add `--situacao` flag for override (mirrors strategist).
    - `main(argv)`:
      1. Argparse: `--run` (default `Path("data/runs/latest")`), `--situacao` (default `Path("data/situacao-latest.json")`), `--output-root` (default `Path("data")`), `--n` (default 5; allows fewer for fast iteration).
      2. Validate paths.
      3. Defer guard: if `args.run / "run.json"` exists, read it; if `manifest["status"] == "deferred"`, print_json({"status":"skipped","reason":"strategist_deferred","message":f"Strategist deferiu pra {manifest.get('next_ideal_date','(no date)')}: {manifest.get('defer_reason','(no reason)')}"}) and return 5 (PATTERNS Pattern E lines 540-553).
      4. If manifest missing OR strategy.md missing, exit 5 with reason.
      5. Load strategy_dict + situacao_dict.
      6. now = datetime.now(TZ_BR).
      7. Try: drafts = generate_drafts(strategy=strategy_dict, situacao=situacao_dict, brief_text=None, n=args.n, now=now).
         Except anthropic.APIConnectionError / RateLimitError / APIStatusError: log + update_stage_status(args.run, "copywriter", status="failed", error=str(e), updated_at=now.isoformat()) + print_json({"status":"failed","reason":"llm_error","message":str(e)}) + return _EXIT_FAILED.
      8. Write drafts: for d in drafts: write_draft(d, args.run / "drafts" / f"{d.draft_id}.md").
      9. update_stage_status(args.run, "copywriter", status="ok", drafts_count=len(drafts), completed_at=now.isoformat()).
      10. copy_to_latest(args.run, args.output_root / "runs" / "latest").
      11. print_json({"status":"ok","slug":strategy_dict["slug"],"drafts_count":len(drafts),"run_dir":str(args.run)}).
      12. Return _EXIT_OK.

    Add 10 e2e tests per behavior. For test setup, use a helper `_seed_run_dir(tmp_path)` that creates strategy.md + run.json + situacao.json mirroring the post-strategist state.
  </action>
  <verify>
    <automated>python -m pytest tests/test_copywriter.py -x -q</automated>
  </verify>
  <done>app/copywriter/__main__.py implements full CLI with defer guard; 10 e2e tests green; full test_copywriter.py green (~25 tests); `python -m app.copywriter --help` shows usage; all 4 DRAFT REQ test commands from VALIDATION.md pass.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| user CLI args -> file paths | --run, --situacao paths user-supplied; validated |
| strategy.md (LLM-generated) -> copywriter | Trusted-from-prior-stage; still validates via frontmatter parse |
| run.json defer status -> copywriter exit | Pre-condition contract enforced (D-2b-10) |
| LLM responses x5 -> draft files | Each parsed via frontmatter; failure on any => stage failed (defensive) |

## STRIDE Threat Register

| Threat ID | Category | Component | Disposition | Mitigation Plan |
|-----------|----------|-----------|-------------|-----------------|
| T-2b-04 | Tampering | Path traversal via --run / --situacao | mitigate | `_validate_path_argument` reused (workspace-or-home) |
| T-2b-13 | Tampering | LLM emits malformed frontmatter in 1+ of 5 drafts | mitigate | Each `_parse_draft_response` wrapped: on YAMLError, log + raise to outer try/except in __main__ -> stage failed, no partial writes |
| T-2b-14 | DoS | Cost runaway from N=5 calls × oversize max_tokens | mitigate | max_tokens=4096 default in cached_message; --n flag allows reducing to 1 for fast iteration |
| T-2b-15 | DoS | LLM hang on any of 5 calls | mitigate | Inherits 60s timeout from app/llm/client.py; SDK retries 2x within timeout |
| T-2b-16 | Information Disclosure | Defer reason text leaks user data | accept | Defer reasons are user-facing (their own data); no third-party leakage; v1 accepts |
| T-2b-08 | Information Disclosure | Prompt injection via top-K post text | accept | Top-K is user's own posts; single-user tool; v1 accepts per RESEARCH §Security Domain |
</threat_model>

<verification>
After all 3 tasks complete:
1. `python -m pytest tests/test_copywriter.py -x -q` — full copywriter suite green (~25 tests).
2. `python -m pytest tests/ -x -q -m "not live"` — no regressions to other plans.
3. `python -m app.copywriter --help` — argparse usage prints.
4. Manual smoke (optional, requires real strategist run): `python -m app.copywriter` reads data/runs/latest, produces 5 drafts.
5. `grep -rn "from anthropic import Anthropic" app/copywriter/` returns 0 — copywriter goes through `app/llm/client.py` only.
6. `grep -n "set_next_queue" tests/conftest.py` shows the additive method (no breakage to existing set_next users).
</verification>

<success_criteria>
- [ ] DRAFT-01 covered: copywriter reads strategy.md + situacao.top_k_posts + optional brief; tests test_main_writes_5_drafts_after_strategist_success + test_generate_drafts_passes_strategy_in_user_prompt + test_generate_drafts_includes_brief_in_user_prompt_when_passed green
- [ ] DRAFT-02 covered: top-K is the SECOND system block with cache_control; test_generate_drafts_passes_top_k_as_few_shot_block green
- [ ] DRAFT-03 covered: 5 calls produce 5 distinct angles via per-call angle_hint; test_generate_drafts_returns_n_drafts_with_distinct_angles + test_generate_drafts_passes_distinct_angle_hint_per_call green
- [ ] DRAFT-04 covered: drafts written atomically to data/runs/<slug>/drafts/v0N.md with full frontmatter; test_main_writes_5_drafts_after_strategist_success + test_write_draft_emits_full_frontmatter green
- [ ] D-2b-10 defer guard: copywriter exits 5 when manifest.status=="deferred"; test_main_exits_5_when_run_json_status_is_deferred green
- [ ] D-2b-09 latest copy: copywriter copies run dir to latest after success; test_main_copies_run_dir_to_latest_after_success green
- [ ] run.json.stages.copywriter contract: {status:"ok", drafts_count, completed_at} after success; test_main_updates_run_json_stages_copywriter green
- [ ] Pitfall 7 enforced: created_at always ISO string; test_write_draft_created_at_is_string_not_datetime green
- [ ] No direct anthropic SDK imports in app/copywriter/ (only via app/llm/client.py)
- [ ] tests/conftest.py:set_next_queue additive — old set_next still works (test_strategist.py untouched and still green)
- [ ] `<threat_model>` covers T-2b-04, T-2b-13..16
</success_criteria>

<output>
Create `.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02b-03-SUMMARY.md` when done.
Summary lists: tests added per REQ, conftest.py extension diff, fixture inventory (5 per-call), file count + LoC, any deviations.
</output>
