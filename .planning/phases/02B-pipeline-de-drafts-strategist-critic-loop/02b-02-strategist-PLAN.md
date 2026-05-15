---
phase: 02B-pipeline-de-drafts-strategist-critic-loop
plan: 02
type: execute
wave: 1
depends_on: ["02B-01"]
files_modified:
  - app/strategist/__init__.py
  - app/strategist/__main__.py
  - app/strategist/strategy.py
  - app/strategist/decision.py
  - app/strategist/slug.py
  - prompts/strategist.md
  - tests/test_strategist.py            # replace stub from 02B-01 with real tests
  - tests/fixtures/llm_responses/strategist_proposes_carreira.json    # may need updates
  - tests/fixtures/llm_responses/strategist_defers_window_closed.json # may need updates
  - tests/fixtures/llm_responses/strategist_proposes_with_brief.json  # NEW for --brief test
  - tests/fixtures/post_brief_minimal.md  # NEW for --brief test
autonomous: true
requirements: [STRAT-01, STRAT-02, STRAT-03, STRAT-04]

must_haves:
  truths:
    - "User can run `python -m app.strategist` and get a strategy.md back in data/runs/<slug>/"
    - "Strategist accepts an optional --brief path (D-2b-11) and records it in frontmatter"
    - "When window closed / postou hoje / pillar saturated, strategist returns decision: defer (STRAT-02)"
    - "strategy.md cites concrete data from situacao.json (gap, audience theme) — NOT generic claims (STRAT-03)"
    - "strategy.md frontmatter contains predicted_engagement_prior float in [0,1] (STRAT-04)"
    - "Defer runs land in data/runs/<slug>-deferred/ and DO NOT update data/runs/latest/ (D-2b-10)"
    - "Non-defer runs are copied to data/runs/latest/ via app/runs/manifest.copy_to_latest (D-2b-09)"
    - "Defer is exit code 0 (success); strategist refusing for missing inputs is exit 5"
  artifacts:
    - path: "app/strategist/strategy.py"
      provides: "StrategyReport frozen dataclass + build_strategy() orchestration"
      exports: ["StrategyReport", "build_strategy"]
    - path: "app/strategist/decision.py"
      provides: "should_defer() pre-LLM heuristic gate"
      exports: ["should_defer", "DeferReason"]
    - path: "app/strategist/slug.py"
      provides: "build_slug() + angulo_to_kebab()"
      exports: ["build_slug", "angulo_to_kebab"]
    - path: "app/strategist/__main__.py"
      provides: "CLI thin wrapper (mirror app/analyst/__main__.py)"
      exports: ["main"]
    - path: "prompts/strategist.md"
      provides: "system prompt with charter + role + output schema requirements"
      contains: "Charter"
  key_links:
    - from: "app/strategist/__main__.py"
      to: "app/strategist/strategy.py:build_strategy"
      via: "imports + calls with situacao+brief+now+llm_client"
      pattern: "from app.strategist.strategy import build_strategy"
    - from: "app/strategist/strategy.py"
      to: "app/llm/client.py:cached_message"
      via: "LLM call with stage='strategist', system_md=prompts/strategist.md, anti_patterns_md=templates/anti_patterns.md, no schema (returns text)"
      pattern: "cached_message.*stage=.strategist."
    - from: "app/strategist/__main__.py"
      to: "app/runs/manifest.py"
      via: "write_initial_manifest + copy_to_latest (only on non-defer)"
      pattern: "from app.runs.manifest import"
    - from: "app/strategist/__main__.py"
      to: "app/_io.py:print_json"
      via: "stdout JSON for squad runtime (P5 readiness)"
      pattern: "from app._io import print_json"
---

<objective>
Implement the strategist stage — first LLM stage of the pipeline. Reads `situacao.json` (+ optional briefing), proposes pilar/angulo/framework with rationale OR defers with reason, writes `data/runs/<slug>/strategy.md` + `run.json` manifest, and copies to `data/runs/latest/` when not deferring.

Implements: STRAT-01 (read situacao + emit strategy.md), STRAT-02 (decision: defer with proxima data ideal), STRAT-03 (defends choice citing concrete data), STRAT-04 (predicted_engagement_prior).

Purpose: Block 1 of the pipeline. Sets the run.json contract that all downstream stages consume.
Output: `app/strategist/` package + `prompts/strategist.md` + 8-12 tests covering all 4 REQs.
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
@.planning/PROJECT.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02B-CONTEXT.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02B-PATTERNS.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02B-RESEARCH.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02b-01-SUMMARY.md
@app/analyst/__main__.py
@app/analyst/report.py
@app/llm/client.py
@app/runs/manifest.py
@app/_io.py
@app/scrapers/atomic.py
@templates/anti_patterns.md
@templates/post_brief.md
@tests/fixtures/situacao_minimal.json

<interfaces>
<!-- From Plan 02B-01 (Wave 0 deliverables — already implemented and tested) -->

From app/llm/client.py:
```python
def cached_message(*, stage, system_md, few_shot_md, anti_patterns_md, user_prompt,
                   schema=None, max_tokens=4096, client=None) -> tuple[Any, dict[str, int]]:
  # Returns (text_or_parsed, usage_dict)
  # Builds 3 cache_control blocks; client param injected for tests.
```

From app/runs/manifest.py:
```python
def write_initial_manifest(run_dir: Path, *, slug: str, pilar: str, angulo: str,
                           framework: str, formato: str, status: str,
                           created_at: str) -> dict[str, Any]: ...
def update_stage_status(run_dir: Path, stage: str, **stage_status) -> None: ...
def copy_to_latest(run_dir: Path, latest_dir: Path) -> None: ...
def read_manifest(run_dir: Path) -> dict[str, Any]: ...
```

From app/_io.py:
```python
def print_json(payload: dict) -> None: ...  # Windows cp1252-safe stdout
```

From app/scrapers/atomic.py (Plan 02B-01 added write_text_atomic):
```python
def write_json_atomic(target: Path, payload: dict) -> None: ...
def write_text_atomic(target: Path, content: str, *, encoding: str = "utf-8") -> None: ...
```

From app/analyst/report.py (situacao.json shape, RZON-02):
```python
@dataclass(frozen=True)
class SituacaoReport:
    status: str = "ok"
    now: str = ""                 # ISO with TZ
    weekday_pt: str = ""
    window_status: str = ""       # "JANELA_IDEAL" | "JANELA_OK" | "JANELA_FECHADA"
    window_message: str = ""
    days_since_last_scrape: int = 0
    last_post: dict | None = None
    days_since_last_post: int | None = None
    pillar_distribution_30d: dict[str, dict]  # {pilar: {count, percent, ideal_percent, gap_percent}}
    gaps: tuple[dict, ...]         # filtered gap_percent < -5, sorted by severity
    top_hooks_30d: tuple[dict, ...]
    audience_themes: tuple[dict, ...]
    top_k_posts: tuple[dict, ...]  # used by Plan C as few-shot
```

NEW interface for app/strategist/strategy.py:
```python
@dataclass(frozen=True)
class StrategyReport:
    slug: str
    decision: str                  # "post" | "defer"
    pilar: str
    angulo: str
    framework: str                 # "PAS" | "SLAY" | "BAB" | "AIDA"
    formato: str                   # "text" in v1
    hook_type: str
    predicted_engagement_prior: float  # [0, 1]
    briefing_used: str | None      # relative path or None
    created_at: str                # ISO with TZ
    rationale_md: str              # full body of strategy.md after frontmatter
    defer_reason: str | None = None
    next_ideal_date: str | None = None    # ISO date if deferred

def build_strategy(situacao: dict, *, brief_text: str | None,
                   now: datetime, llm_client=None) -> StrategyReport: ...
```

NEW interface for app/strategist/decision.py:
```python
@dataclass(frozen=True)
class DeferReason:
    code: str          # "window_closed" | "posted_today" | "pillars_saturated" | "stale_scrape"
    message: str
    next_ideal_date: str | None

def should_defer(situacao: dict, *, now: datetime) -> DeferReason | None:
    # Returns DeferReason if pre-LLM gate triggers; None means proceed to LLM.
```

NEW interface for app/strategist/slug.py:
```python
def angulo_to_kebab(angulo: str, *, max_chars: int = 40) -> str: ...
def build_slug(*, now: datetime, pilar: str, angulo: str, deferred: bool = False) -> str: ...
```
</interfaces>
</context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: Create app/strategist/slug.py + app/strategist/decision.py with full unit tests</name>
  <files>app/strategist/__init__.py, app/strategist/slug.py, app/strategist/decision.py, tests/test_strategist.py</files>
  <behavior>
    slug.py:
    - test_angulo_to_kebab_strips_accents: "Reflexao 1 mes na Mobilli como junior" -> "reflexao-1-mes-na-mobilli-como-junior" (truncated within 40 chars at word boundary).
    - test_angulo_to_kebab_truncates_at_word_boundary: angulo > 40 chars truncates at last full token; never mid-word; never trailing hyphen.
    - test_angulo_to_kebab_handles_punctuation: "BI/Power BI: 3 dashboards" -> "bi-power-bi-3-dashboards".
    - test_angulo_to_kebab_handles_only_acentos: "Automação ETL com Pandas" -> "automacao-etl-com-pandas".
    - test_angulo_to_kebab_empty_returns_empty: "" -> "" (no crash).
    - test_build_slug_full_format: now=2026-05-15 14:30:12, pilar="carreira", angulo="..." -> "2026-05-15-143012-carreira-..." (HHMMSS not HHMM, D-2b-07).
    - test_build_slug_with_deferred_appends_suffix: deferred=True -> ends with "-deferred".
    - test_build_slug_pilar_in_snake_case: pilar="bi_dados" preserved (matches situacao.json pillar_distribution_30d keys).

    decision.py:
    - test_should_defer_window_closed: situacao.window_status="JANELA_FECHADA" -> DeferReason(code="window_closed", next_ideal_date is the next IDEAL window per WINDOW_TABLE).
    - test_should_defer_posted_today: situacao.days_since_last_post=0 -> DeferReason(code="posted_today").
    - test_should_defer_pillars_saturated: ALL gaps in situacao.gaps are >= 0 (no pillar in deficit) -> DeferReason(code="pillars_saturated").
    - test_should_not_defer_when_window_ideal_and_gaps_present: situacao.window_status="JANELA_IDEAL", days_since_last_post=21, gaps non-empty -> returns None (proceed).
    - test_should_defer_stale_scrape: situacao.days_since_last_scrape > 7 -> DeferReason(code="stale_scrape") — even though analyst should already refuse, defense-in-depth gate.
  </behavior>
  <action>
    PART A — Create `app/strategist/__init__.py` empty.

    PART B — Create `app/strategist/slug.py` per PATTERNS.md "app/strategist/slug.py" section (lines 280-311) verbatim, with these adjustments:
    - Module docstring referencing D-2b-07 + Discretion (max 40 chars, word-boundary truncation).
    - `_KEBAB_TOKEN_RE = re.compile(r"[a-z0-9]+")` (compile once at module level, mirror analyst pattern).
    - `_MAX_ANGULO_CHARS = 40` constant.
    - Use `unidecode` for accent normalization (already in requirements.txt).
    - `angulo_to_kebab(angulo: str, *, max_chars: int = _MAX_ANGULO_CHARS) -> str`: lowercase + unidecode + tokenize + greedy join with hyphen until next token would exceed max_chars; never trailing hyphen.
    - `build_slug(*, now: datetime, pilar: str, angulo: str, deferred: bool = False) -> str`: timestamp via `now.strftime("%Y-%m-%d-%H%M%S")` + pilar + angulo_to_kebab; append "-deferred" if deferred.

    PART C — Create `app/strategist/decision.py`:
    - Module docstring: "Pre-LLM heuristic gate. Some defers are deterministic (window closed, postou hoje, all pilares saturated) — short-circuit before paying LLM cost."
    - Imports: `from dataclasses import dataclass; from datetime import datetime, timedelta`. Import `WINDOW_TABLE` and `status_for` from `app.analyst.window` (existing P2a module) to compute `next_ideal_date`.
    - `@dataclass(frozen=True) class DeferReason: code: str; message: str; next_ideal_date: str | None`.
    - `_DEFER_CODES = {"window_closed", "posted_today", "pillars_saturated", "stale_scrape"}`.
    - Helper `_next_ideal_window_date(now: datetime) -> str`: scan forward day-by-day (max 14 days) calling `status_for(candidate_now)` until status=="JANELA_IDEAL"; return ISO date string. If none in 14 days, return ISO date 7 days out as fallback.
    - `should_defer(situacao: dict, *, now: datetime) -> DeferReason | None`:
      - First gate: situacao["days_since_last_scrape"] > 7 -> stale_scrape (defense-in-depth).
      - Second: situacao["window_status"] == "JANELA_FECHADA" -> window_closed with next_ideal_date.
      - Third: situacao["days_since_last_post"] == 0 -> posted_today with next_ideal_date.
      - Fourth: all entries in situacao["gaps"] empty AND all pillar_distribution_30d entries have gap_percent >= 0 -> pillars_saturated.
      - Otherwise: return None.
    - Each DeferReason.message is PT-BR, citing the specific data point (e.g., "window_status=JANELA_FECHADA, agora 23h" or "days_since_last_post=0").

    PART D — Create `tests/test_strategist.py` (REPLACE stub from Plan 02B-01). Use `pytest.importorskip("app.strategist.slug")` and `pytest.importorskip("app.strategist.decision")` at top. Add the 13 tests above. For decision tests, build a minimal `situacao` dict inline (not the full fixture) to test each branch in isolation. For window-related tests, mock `now=datetime(2026,5,15,14,0,0,tzinfo=ZoneInfo("America/Sao_Paulo"))` for deterministic results.
  </action>
  <verify>
    <automated>python -m pytest tests/test_strategist.py -x -q -k "slug or defer"</automated>
  </verify>
  <done>app/strategist/slug.py + decision.py exist with documented exports; 13 tests green; both modules pure (no LLM calls).</done>
</task>

<task type="auto" tdd="true">
  <name>Task 2: Author prompts/strategist.md + create app/strategist/strategy.py with build_strategy()</name>
  <files>prompts/strategist.md, app/strategist/strategy.py, tests/test_strategist.py, tests/fixtures/llm_responses/strategist_proposes_carreira.json, tests/fixtures/llm_responses/strategist_defers_window_closed.json, tests/fixtures/llm_responses/strategist_proposes_with_brief.json, tests/fixtures/post_brief_minimal.md</files>
  <behavior>
    - test_build_strategy_returns_strategy_report_when_llm_proposes (STRAT-01): given situacao_minimal.json + no brief + mocked LLM (set_next "strategist_proposes_carreira"), returns StrategyReport(decision="post", pilar="carreira", framework="BAB", predicted_engagement_prior > 0, briefing_used=None).
    - test_build_strategy_records_briefing_used_when_brief_passed: with brief_text loaded from post_brief_minimal.md and set_next "strategist_proposes_with_brief", StrategyReport.briefing_used is the brief path passed in (relative).
    - test_build_strategy_returns_defer_when_pre_llm_gate_triggers (STRAT-02): situacao with window_status="JANELA_FECHADA" -> StrategyReport(decision="defer", defer_reason matches DeferReason.message, next_ideal_date set, NO LLM call made — assert mock_anthropic_client.messages._call_log is empty).
    - test_build_strategy_returns_defer_when_llm_proposes_defer: pre-LLM gate passes (window=IDEAL) BUT mocked LLM returns frontmatter `decision: defer` (set_next "strategist_defers_window_closed") — StrategyReport.decision="defer".
    - test_strategy_md_cites_gap_or_theme (STRAT-03): given situacao_minimal.json with gaps[0].pilar="carreira", LLM proposes carreira -> rationale_md contains either "gap" OR a theme keyword from situacao.audience_themes (regex: `(gap|theme|tema|deficit|carreira)`). NOTE: this asserts on the FIXTURE LLM response shape, since LLM is mocked. Fixture must be authored to include this anchor.
    - test_strategy_md_has_predicted_engagement (STRAT-04): StrategyReport.predicted_engagement_prior is float in [0, 1]; reflects fixture value 0.62.
    - test_build_strategy_passes_correct_cache_blocks_to_llm: assert mock_anthropic_client.messages._call_log[0].kwargs["system"] is a list of 3 blocks with cache_control on each, in order: prompts/strategist.md content, top_k_posts as few-shot, anti_patterns.md raw.
    - test_build_strategy_uses_charter_in_system_prompt: prompts/strategist.md text passed as first system block contains the 5 charter traits (regex matches "honesto" + "recusar" + "raciocinio" + "pessimista" + "sobrio").
  </behavior>
  <action>
    PART A — Create `prompts/strategist.md` per CONTEXT D-2b-04 + Discretion (charter embedded). Sections (use `## ` H2 headers):

    ```
    # Strategist do agente LinkedIn

    [Charter: 5 traits embutidos do PROJECT.md §Caracter do Agente — copy-paste consciente]
    Voce e:
    1. Honesto: prefere recusar se nao tem dados
    2. Pode recusar: defer e uma opcao valida
    3. Mostra raciocinio: defende escolhas em 2-3 linhas citando dados concretos
    4. Pessimista no critico: avalia se o tema bate em pilar saturado ou se voz esta diluida
    5. Tom sobrio: sem hype, sem game-changer, sem mindset

    ## Papel
    Decidir SE postar hoje, e SE sim, qual pilar/angulo/framework usar — defendendo a escolha com dados de situacao.json.

    ## Inputs disponiveis (cached)
    1. Top-K posts do autor (few-shot — voz, hooks que funcionaram)
    2. Anti-padroes de estilo (templates/anti_patterns.md — evitar na proposta)

    ## Output esperado
    Markdown com frontmatter YAML. Schema obrigatorio (NAO mudar nomes de campos):

    ---
    slug: <YYYY-MM-DD-HHMMSS-pilar-angulo-kebab>  # construido pelo CLI, voce nao precisa preencher
    decision: post | defer
    pilar: automacao | bi_dados | carreira | tendencias
    angulo: <frase curta descrevendo o angulo>
    framework: PAS | SLAY | BAB | AIDA
    formato: text
    hook_type: <descricao curta>
    predicted_engagement_prior: <float 0..1>
    briefing_used: null | <path relativo>
    created_at: <ISO 8601 com TZ>
    ---

    ## Decisao
    [1-2 frases: o que voce decidiu]

    ## Por que agora
    [Cite gap_percent especifico de situacao.gaps OU audience_theme com count especifico OU window_status. NAO use frases genericas como "carreira e importante".]

    ## Por que este angulo
    [Ancore em (a) gap mais alto, (b) audience_theme com maior count, (c) cena pessoal especifica do top-K post mais recente do mesmo pilar — Pitfall 12]

    ## Predicao
    predicted_engagement_prior: 0.XX (justificativa: pilar+horario+framework+hook)

    ## Riscos
    - [risco 1, ex: hook similar ao top post recente — variar]

    ## Regras
    - Use PT-BR no body
    - Frontmatter SEMPRE em ingles (slug, decision, pilar, angulo, framework, formato, hook_type, predicted_engagement_prior, briefing_used, created_at)
    - Se decidir defer, substitua "Por que este angulo"+"Predicao"+"Riscos" por:
      ## Por que NAO postar hoje
      ## Proxima data ideal
      next_ideal_date: <YYYY-MM-DD>
    - Sem travessao em PT-BR (CLAUDE.md)
    - Sem hooks proibidos (anti_patterns.md secao "Hooks proibidos")
    ```

    PART B — Create `app/strategist/strategy.py`:
    - Module docstring referencing STRAT-01..04 and D-2b-04/D-2b-08/D-2b-11.
    - Imports: dataclass, datetime, json, frontmatter, Path, Any, ZoneInfo. From `app.llm.client import cached_message`. From `app.strategist.decision import should_defer, DeferReason`. From `app.strategist.slug import build_slug`. From `app.analyst.window import status_for`.
    - `@dataclass(frozen=True) class StrategyReport` per the interface above (11 fields including 2 optional defer fields).
    - `_render_few_shot(top_k_posts: tuple[dict, ...]) -> str`: helper rendering top-K posts as numbered markdown bullets with text+engagement (max 5).
    - `_load_prompt() -> str`: reads `prompts/strategist.md` (cached on first call via module-level `@functools.lru_cache(maxsize=1)`).
    - `_load_anti_patterns() -> str`: reads `templates/anti_patterns.md` raw.
    - `_build_user_prompt(situacao: dict, brief_text: str | None, now: datetime) -> str`: formats user message with key situacao fields (window_status, gaps, audience_themes top 3, days_since_last_post, weekday_pt) + brief_text section if present.
    - `_parse_strategy_md(text: str) -> dict`: uses `frontmatter.loads(text)` returning dict of frontmatter + body via `.metadata` and `.content`.
    - `build_strategy(situacao: dict, *, brief_text: str | None, now: datetime, llm_client=None) -> StrategyReport`:
      1. Pre-LLM gate: `defer = should_defer(situacao, now=now)`. If non-None: build slug with deferred=True, build StrategyReport with decision="defer", defer_reason=defer.message, next_ideal_date=defer.next_ideal_date, rationale_md generated locally (no LLM call) with sections "## Por que NAO postar hoje" + "## Proxima data ideal". Return immediately.
      2. LLM call: `text, usage = cached_message(stage="strategist", system_md=_load_prompt(), few_shot_md=_render_few_shot(situacao["top_k_posts"]), anti_patterns_md=_load_anti_patterns(), user_prompt=_build_user_prompt(...), client=llm_client)`.
      3. Parse response: `meta, body = _parse_strategy_md(text)`. Extract pilar, angulo, framework, formato, hook_type, predicted_engagement_prior, decision (default "post" if missing).
      4. Build slug: `build_slug(now=now, pilar=meta["pilar"], angulo=meta["angulo"], deferred=(meta.get("decision")=="defer"))`.
      5. Construct StrategyReport. briefing_used = the path str if brief_text was passed, else None (caller must supply path; for unit tests, accept the path as a separate parameter — adjust signature to `build_strategy(..., brief_path: str | None = None)` and use it for briefing_used).
      6. Convert datetime to ISO string for created_at (Pitfall 7).
      7. If LLM returns decision="defer" without pre-gate trigger, set defer_reason from body and next_ideal_date if present in frontmatter; rationale_md = body.

    PART C — Update fixtures (Plan 02B-01 created stubs; refine to match actual schema):
    - `tests/fixtures/llm_responses/strategist_proposes_carreira.json`: ensure content[0].text body cites "gap" + "audience_theme" or theme keyword (for STRAT-03 test).
    - `tests/fixtures/llm_responses/strategist_defers_window_closed.json`: ensure body has `## Por que NAO postar hoje` + `## Proxima data ideal` + frontmatter `decision: defer`.
    - NEW `tests/fixtures/llm_responses/strategist_proposes_with_brief.json`: same as proposes_carreira but body mentions the briefing topic.
    - NEW `tests/fixtures/post_brief_minimal.md`: copy from `templates/post_brief.md` shape, with topic="Reflexao sobre primeiros 30 dias na Mobilli".

    PART D — Add 8 new tests to `tests/test_strategist.py` per the behavior list above. Use `mock_anthropic_client` fixture from conftest. For tests that should NOT call the LLM (pre-gate defer), assert `len(mock_anthropic_client.messages._call_log) == 0`.
  </action>
  <verify>
    <automated>python -m pytest tests/test_strategist.py -x -q -k "build_strategy or strategy_md or charter or cache_blocks"</automated>
  </verify>
  <done>prompts/strategist.md exists with 5-trait charter + schema; app/strategist/strategy.py exports StrategyReport + build_strategy; 8 new build_strategy tests green; total tests in test_strategist.py >= 21 (13 from Task 1 + 8 here); all fixtures parseable.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 3: Create app/strategist/__main__.py CLI + end-to-end tests</name>
  <files>app/strategist/__main__.py, tests/test_strategist.py</files>
  <behavior>
    - test_main_emits_strategy_md_to_run_dir: mock_anthropic_client + situacao_minimal.json at tmp_path/situacao.json + argv=["--situacao", path, "--output-root", str(tmp_path)] -> exit 0; tmp_path/runs/<slug>/strategy.md exists; tmp_path/runs/<slug>/run.json exists; tmp_path/runs/latest/ exists with same files.
    - test_main_with_brief_records_path: argv adds "--brief tests/fixtures/post_brief_minimal.md" -> strategy.md frontmatter briefing_used is the path (relative or absolute per Discretion).
    - test_main_defer_run_lands_in_deferred_dir: situacao.json with window_status=JANELA_FECHADA (override field in fixture or write a tweaked situacao at tmp_path) -> exit 0; tmp_path/runs/<slug>-deferred/ exists; tmp_path/runs/latest/ does NOT exist (D-2b-10).
    - test_main_returns_exit_5_when_situacao_missing: --situacao path/that/does/not/exist -> exit 5; print_json output has status=refused with reason="situacao_missing".
    - test_main_returns_exit_5_when_situacao_status_not_ok: situacao at tmp_path with status="refused" -> exit 5 (defense-in-depth; analyst should have caught this).
    - test_main_argparse_invalid_arg_returns_2: unknown flag -> exit 2 (argparse default).
    - test_main_validates_paths_against_workspace_or_home: --brief /etc/passwd (or platform equivalent) -> raises ValueError per _validate_path_argument (T-2a-06 reuse).
    - test_main_writes_run_json_with_5_stage_skeleton: after success, tmp_path/runs/<slug>/run.json has all 5 stages (strategist=ok, others=pending).
    - test_main_prints_json_with_strategy_summary: capsys.readouterr().out is valid JSON with at least keys: slug, decision, pilar, run_dir.
  </behavior>
  <action>
    Create `app/strategist/__main__.py` mirroring `app/analyst/__main__.py` skeleton (PATTERNS.md "app/strategist/__main__.py" section, lines 82-180):

    - Module docstring referencing STRAT-01..04 + D-2b-09 + D-2b-10. Doc usage: `python -m app.strategist`, `--situacao path`, `--brief path`, `--output-root path`, `--run path`.
    - Imports: argparse, json, logging, sys, dataclasses.asdict, datetime, pathlib.Path, ZoneInfo. From `app._io import print_json`. From `app.analyst.__main__ import _validate_path_argument` (REUSE — do not duplicate; or copy verbatim if circular import risk — check first; PATTERNS.md S4 says "copy verbatim"; recommend copying to avoid coupling P2b on analyst CLI internals).
    - From `app.runs.manifest import write_initial_manifest, copy_to_latest`.
    - From `app.strategist.strategy import build_strategy`.
    - Constants: TZ_BR = ZoneInfo("America/Sao_Paulo"). Logger name="strategist". `_EXIT_OK = 0`, `_EXIT_REFUSED = 5`, `_EXIT_FAILED = 1` (RESEARCH Pitfall 2).
    - Re-define `_validate_path_argument` locally (copy from analyst per PATTERNS S4 — keeps stages independent).
    - `main(argv: list[str] | None = None) -> int`:
      1. Argparse: `--situacao` (default `Path("data/runs/latest/situacao.json")`), `--brief` (default None), `--output-root` (default `Path("data")`), `--run` (default None — for re-running existing run dir; not used in v1 for strategist but reserved for symmetry).
      2. Validate every path arg via `_validate_path_argument`.
      3. Refusal check: if not `args.situacao.exists()`, print_json({"status":"refused","reason":"situacao_missing","suggestion":"rode `python -m app.analyst`"}) and return 5.
      4. Load situacao: `situacao = json.loads(args.situacao.read_text(encoding="utf-8"))`. If `situacao.get("status") != "ok"`, print refusal and return 5.
      5. Load brief if --brief: `brief_text = args.brief.read_text(encoding="utf-8")`. Else None.
      6. Build now=datetime.now(TZ_BR).
      7. Call `report = build_strategy(situacao, brief_text=brief_text, brief_path=str(args.brief) if args.brief else None, now=now)`.
      8. Determine run_dir: `output_root / "runs" / report.slug` (slug already includes -deferred suffix if applicable).
      9. mkdir parents=True.
      10. Write strategy.md atomically: frontmatter dict + body via `python-frontmatter` (`frontmatter.dumps(Post(content=report.rationale_md, **{ten frontmatter keys from StrategyReport}))`) -> `write_text_atomic(run_dir / "strategy.md", text)`.
      11. Build status: "deferred" if report.decision=="defer" else "drafting".
      12. `write_initial_manifest(run_dir, slug=report.slug, pilar=..., angulo=..., framework=..., formato=..., status=status, created_at=report.created_at)`.
      13. If decision != "defer": `copy_to_latest(run_dir, output_root / "runs" / "latest")`.
      14. Build payload dict: {status, slug, decision, pilar, angulo, framework, run_dir: str(run_dir), defer_reason (if any), next_ideal_date (if any)}.
      15. `print_json(payload)` + log info line.
      16. Return _EXIT_OK.
    - Wrap LLM-call section (build_strategy) in try/except per RESEARCH Code Examples Ex 3: catch `anthropic.APIConnectionError`, `RateLimitError`, `APIStatusError` -> log + print_json({status:"failed", reason, message}) + return _EXIT_FAILED. (Import `anthropic` at top.)
    - `if __name__ == "__main__": sys.exit(main())`.

    Add 9 e2e tests to `tests/test_strategist.py` per behavior list. Use `mock_anthropic_client` + tmp_path. For "situacao with status=refused" test, write a minimal `{"status":"refused","reason":"db_empty"}` JSON to tmp_path. For path traversal test, on Windows use `Path("C:/Windows/System32/drivers/etc/hosts")` — outside cwd AND outside home — assert main returns nonzero AND ValueError raised in path validation (or argparse exits 2; test the actual behavior).
  </action>
  <verify>
    <automated>python -m pytest tests/test_strategist.py -x -q</automated>
  </verify>
  <done>app/strategist/__main__.py implements full CLI; 9 e2e tests green; full test_strategist.py suite (~30 tests) green; `python -m app.strategist --help` shows usage; all 4 REQ test commands from VALIDATION.md pass.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| user CLI args -> file paths | --situacao, --brief paths user-supplied; validated via _validate_path_argument |
| situacao.json -> strategist | Trusted (P2a output, written by analyst we control); still validates status=="ok" |
| brief file -> LLM prompt | User-controlled text; flows into LLM prompt — prompt injection risk |
| LLM response -> strategy.md | LLM-generated text; parsed via frontmatter; written to disk |

## STRIDE Threat Register

| Threat ID | Category | Component | Disposition | Mitigation Plan |
|-----------|----------|-----------|-------------|-----------------|
| T-2b-04 | Tampering | Path traversal via --brief / --situacao | mitigate | `_validate_path_argument` per PATTERNS S4 (workspace-or-home scope check, T-2a-06 reuse) |
| T-2b-08 | Information Disclosure / privilege escalation | Prompt injection via briefing text | accept | Single-user tool; brief comes from user's own template; v1 accepts per RESEARCH §Security Domain table |
| T-2b-09 | Tampering | LLM emits malformed frontmatter that crashes frontmatter.loads | mitigate | Wrap `_parse_strategy_md` in try/except YAMLError; on failure, return _EXIT_FAILED with "llm_output_unparseable" reason |
| T-2b-10 | Information Disclosure | API key in error logs | mitigate | Inherit from Plan 02B-01 — `app/llm/client.py:get_anthropic_client` reads env only; SDK doesn't log key by default |
| T-2b-11 | DoS | LLM hang | mitigate | Inherit `Anthropic(timeout=60.0)` from `app/llm/client.py` |
| T-2b-12 | Tampering | Defer logic bypass (LLM forced to "post" against pre-gate) | mitigate | Pre-LLM gate `should_defer` runs FIRST and short-circuits — LLM cannot override hard gates (window_closed, posted_today, stale_scrape) |
</threat_model>

<verification>
After all 3 tasks complete:
1. `python -m pytest tests/test_strategist.py -x -q` — full strategist suite green (~30 tests).
2. `python -m pytest tests/ -x -q -m "not live"` — no regressions to other plans/files.
3. `python -m app.strategist --help` — argparse usage prints all 4 flags.
4. Manual smoke (optional, requires real situacao.json from P2a): `python -m app.strategist --situacao data/runs/latest/situacao.json` — produces a strategy.md you can read.
5. `grep -rn "from anthropic import Anthropic" app/strategist/` returns 0 results — strategist goes through `app/llm/client.py` only.
</verification>

<success_criteria>
- [ ] STRAT-01 covered: `python -m app.strategist --situacao path` produces strategy.md; test_main_emits_strategy_md_to_run_dir green
- [ ] STRAT-02 covered: defer flow lands in `<slug>-deferred/`, no latest update; tests test_main_defer_run_lands_in_deferred_dir + test_should_defer_* green
- [ ] STRAT-03 covered: rationale_md cites concrete gap/theme; test_strategy_md_cites_gap_or_theme green
- [ ] STRAT-04 covered: predicted_engagement_prior float in [0,1] in frontmatter; test_strategy_md_has_predicted_engagement green
- [ ] CLI exit codes: 0=success (incl. defer), 5=refused (situacao missing/refused), 2=argparse, 1=LLM failure
- [ ] `prompts/strategist.md` contains 5-trait charter + schema spec + defer alternative
- [ ] All 5 stages present in run.json after strategist runs (strategist=ok, others=pending)
- [ ] data/runs/latest/ updated only on non-defer runs
- [ ] No direct anthropic SDK imports in app/strategist/ (only via app/llm/client.py)
- [ ] `<threat_model>` covers T-2b-04, T-2b-08..12
</success_criteria>

<output>
Create `.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02b-02-SUMMARY.md` when done.
Summary lists: tests added per REQ, defer path counts (pre-LLM vs LLM-decided), file count + LoC, any deviations.
</output>
