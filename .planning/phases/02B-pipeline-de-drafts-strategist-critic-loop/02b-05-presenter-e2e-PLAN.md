---
phase: 02B-pipeline-de-drafts-strategist-critic-loop
plan: 05
type: execute
wave: 4
depends_on: ["02B-01", "02B-02", "02B-03", "02B-04"]
files_modified:
  - app/presenter/__init__.py
  - app/presenter/__main__.py
  - app/presenter/ranking.py
  - app/presenter/render.py
  - prompts/presenter.md
  - tests/test_presenter.py                # replace stub from 02B-01 with real tests
  - tests/test_pipeline_e2e.py             # replace stub from 02B-01 with real tests
  - tests/fixtures/llm_responses/presenter_top3.json   # may need refinement (reserved for optional rationale)
  - pyproject.toml                          # ensure `live` marker registered + add `live-llm` if needed
autonomous: true
requirements: [PRES-01, PRES-02]

must_haves:
  truths:
    - "presenter ranks drafts that passed anti_pattern_pass by predicted_engagement DESC, tiebreak voice_match DESC (PRES-01)"
    - "presenter outputs PT-BR markdown to data/runs/<slug>/presented.md AND prints a summary to stdout (PRES-02)"
    - "Up to 3 top drafts shown with full text + score breakdown + 1-frase 'por que este e melhor' (PRES-02)"
    - "When 0 drafts passed anti_pattern_pass after 3 iters each, presenter shows the 3 closest drafts + reason + suggestion to regenerate (CONTEXT.md schema lines 329-332)"
    - "presenter is pure-Python in v1 (NO LLM call required); presenter_top3.json fixture is reserved for optional rationale call only"
    - "Defer guard: if run.json.status='deferred', presenter exits 5 with reason='strategist_deferred' (D-2b-10)"
    - "After success, run.json.stages.presenter = {status: ok, presented_count: N, completed_at: ISO}"
    - "End-to-end mocked test passes the full pipeline (strategist → copywriter → critic → rewriter → presenter) without crashes in <30s"
    - "End-to-end @pytest.mark.live test (gated by ANTHROPIC_API_KEY) runs against real API in <90s and produces presented.md"
  artifacts:
    - path: "app/presenter/ranking.py"
      provides: "rank_drafts() — pure-Python sort by (predicted_engagement, voice_match) DESC; filters anti_pattern_pass"
      exports: ["rank_drafts", "RankedDraft", "fallback_closest_three"]
    - path: "app/presenter/render.py"
      provides: "render_presented_md() — PT-BR markdown with top-3 + breakdown + rationale"
      exports: ["render_presented_md"]
    - path: "app/presenter/__main__.py"
      provides: "CLI thin (defer guard + load drafts/scores + rank + render + manifest update)"
      exports: ["main"]
    - path: "prompts/presenter.md"
      provides: "system prompt RESERVED for optional 'por que este e melhor' rationale (v1 NOT used; pure-Python sort)"
    - path: "tests/test_pipeline_e2e.py"
      provides: "Mocked happy path + defer flow + @pytest.mark.live real API smoke"
      exports: ["test_pipeline_e2e_mocked_happy_path", "test_defer_flow_propagates", "test_pipeline_e2e_live_real_api"]
  key_links:
    - from: "app/presenter/ranking.py"
      to: "scores/v*.json + drafts/v*.md"
      via: "filesystem reads from run_dir; matches scores to drafts by draft_id"
      pattern: "json.loads.*scores.*v.*\\.json"
    - from: "app/presenter/__main__.py"
      to: "app/presenter/ranking.py + app/presenter/render.py"
      via: "imports + calls rank_drafts() then render_presented_md()"
      pattern: "from app.presenter.(ranking|render) import"
    - from: "app/presenter/__main__.py"
      to: "app/runs/manifest.py"
      via: "read_manifest (defer guard) + update_stage_status + copy_to_latest"
      pattern: "from app.runs.manifest import"
    - from: "tests/test_pipeline_e2e.py"
      to: "all 5 stage CLIs"
      via: "subprocess invocation OR direct main() calls in sequence with mock_anthropic_client"
      pattern: "from app\\.(strategist|copywriter|critic|rewriter|presenter)\\.__main__ import main"
---

<objective>
Implement the presenter stage (final block of the pipeline) AND the end-to-end pipeline smoke tests. Presenter is pure-Python — reads drafts that passed `anti_pattern_pass` plus their scores, ranks them by `predicted_engagement` DESC with `voice_match` DESC tiebreak, and renders a PT-BR markdown file showing the top 3 drafts with full text + score breakdown + 1-frase "por que este e melhor" rationale (sourced from the critic's existing rationale, not a new LLM call). Falls back gracefully when 0 drafts passed by showing the 3 closest + suggestion. End-to-end tests validate the full chain mocked (default suite, ~6s) and live against real API (`@pytest.mark.live`, gated by ANTHROPIC_API_KEY, ~90s, ~$0.27/run).

Implements: PRES-01 (ranking by predicted_engagement, tiebreak voice_match), PRES-02 (PT-BR output with top 3 + breakdown + rationale). Closes Phase 2b Success Criteria #5 (presenter shows top 3) AND #6 (end-to-end test with briefing produces valid drafts in <60s).

Purpose: Pipeline closure. Validates the entire chain works together AND the user-facing artifact (presented.md) is readable + actionable.
Output: `app/presenter/` package + `prompts/presenter.md` (reserved/unused in v1) + ~12 presenter tests + 3 e2e tests (mocked happy + defer flow + live real API).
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
@.planning/ROADMAP.md
@.planning/ARCHITECTURE.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02B-CONTEXT.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02B-PATTERNS.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02B-RESEARCH.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02b-01-SUMMARY.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02b-02-SUMMARY.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02b-03-SUMMARY.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02b-04-SUMMARY.md
@app/strategist/__main__.py
@app/copywriter/__main__.py
@app/critic/__main__.py
@app/rewriter/__main__.py
@app/llm/client.py
@app/runs/manifest.py
@app/_io.py
@app/scrapers/atomic.py
@app/analyst/report.py

<interfaces>
<!-- From earlier plans (already implemented) -->

From app/runs/manifest.py:
```python
def read_manifest(run_dir: Path) -> dict[str, Any]: ...
def update_stage_status(run_dir: Path, stage: str, **stage_status) -> None: ...
def copy_to_latest(run_dir: Path, latest_dir: Path) -> None: ...
```

From app/scrapers/atomic.py:
```python
def write_text_atomic(target: Path, content: str, *, encoding: str = "utf-8") -> None: ...
```

ScoreReport JSON shape (written by Plan 02B-04 critic / rewriter):
```json
{
  "draft_id": "v01",
  "iteration": 0,                          // or 1..3 for rewrites
  "scored_at": "2026-05-15T14:32:30-03:00",
  "anti_pattern_pass": true,
  "anti_pattern_breakdown": {
    "regex_hooks_pass": true,
    "regex_vocab_pass": true,
    "llm_struct_pass": true,
    "llm_struct_rationale": "..."
  },
  "scores_informativos": {
    "voice_match": {"score": 0.78, "rationale": "..."},
    "hook_strength": {"score": 0.71, "rationale": "..."},
    "specificity": {"score": 0.82, "rationale": "..."},
    "predicted_engagement": {"score": 0.65, "rationale": "..."}
  },
  "needs_revision": false,
  "edit_notes": [],
  "status": "scored"                       // or "rejected_final" after 3 failed iters
}
```

Draft frontmatter shape (written by Plan 02B-03 copywriter / 02B-04 rewriter):
```yaml
---
draft_id: v01            # or v01-r1 / v01-r2 / v01-r3
angle: ...
framework: BAB
hook_type: ...
predicted_score: 0.65    # copywriter's own estimate (predates critic)
created_at: ISO
iteration: 0             # or 1..3
parent_draft: null       # or v01 / v01-r1 etc.
---

[body]
```

NEW interface for app/presenter/ranking.py:
```python
@dataclass(frozen=True)
class RankedDraft:
    draft_id: str
    iteration: int
    body: str
    angle: str
    framework: str
    hook_type: str
    predicted_engagement: float
    voice_match: float
    hook_strength: float
    specificity: float
    anti_pattern_pass: bool
    rationale_one_liner: str   # extracted from critic's voice_match.rationale or hook_strength.rationale

def rank_drafts(drafts_dir: Path, scores_dir: Path, *, top_k: int = 3) -> list[RankedDraft]:
    # Filters anti_pattern_pass=True; sorts by (predicted_engagement DESC, voice_match DESC); returns top_k.

def fallback_closest_three(drafts_dir: Path, scores_dir: Path) -> list[RankedDraft]:
    # If 0 drafts passed, returns the 3 highest-scored REJECTED drafts (ranked by predicted_engagement)
    # for user to inspect + manually edit. CONTEXT.md schema lines 329-332.
```

NEW interface for app/presenter/render.py:
```python
def render_presented_md(*, run_slug: str, strategy_meta: dict, ranked: list[RankedDraft],
                        is_fallback: bool = False) -> str:
    # Returns full PT-BR markdown body matching CONTEXT.md schema (lines 297-327).
    # When is_fallback=True, includes the regenerate suggestion.
```
</interfaces>
</context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: Create app/presenter/ranking.py — pure-Python sort + RankedDraft + fallback path</name>
  <files>app/presenter/__init__.py, app/presenter/ranking.py, tests/test_presenter.py</files>
  <behavior>
    - test_rank_drafts_filters_anti_pattern_fail: 5 drafts where 2 have anti_pattern_pass=False → returned list has only 3 entries.
    - test_rank_drafts_sorts_by_predicted_engagement_desc (PRES-01 primary): 3 passing drafts with predicted_engagement [0.65, 0.78, 0.71] → returned order is [0.78, 0.71, 0.65].
    - test_rank_drafts_tiebreaks_by_voice_match_desc (PRES-01 tiebreak): 2 drafts with same predicted_engagement=0.70 and voice_match [0.65, 0.82] → returned order is [v_match=0.82, v_match=0.65].
    - test_rank_drafts_returns_top_k_only: 5 passing drafts + top_k=3 → len(result)==3.
    - test_rank_drafts_handles_fewer_than_k_passing: only 1 draft passes → returns list of length 1 (no padding).
    - test_rank_drafts_handles_zero_passing: 0 drafts pass → returns empty list (caller falls back).
    - test_rank_drafts_uses_latest_iteration_per_draft_family: drafts dir has v01.md AND v01-r1.md AND v01-r2.md (rewriter chain); scores has v01.json (fail) + v01-r1.json (fail) + v01-r2.json (pass) → ranking includes v01-r2 ONLY (latest passing iteration represents the family); does NOT include v01 or v01-r1.
    - test_rank_drafts_extracts_rationale_one_liner: rationale_one_liner is the critic's voice_match.rationale (1 sentence) — fallback to hook_strength.rationale if voice_match empty.
    - test_rank_drafts_loads_body_from_md_file: returned RankedDraft.body equals the markdown file content (without frontmatter).
    - test_fallback_closest_three_returns_top_3_rejected: 5 drafts ALL with anti_pattern_pass=False, varying predicted_engagement → returns top 3 by predicted_engagement DESC.
    - test_fallback_closest_three_handles_fewer_than_3: only 2 drafts in run → returns list of length 2.
    - test_fallback_closest_three_uses_latest_iteration_per_family: same as rank_drafts but for failed; v01-r3 (rejected_final) chosen over v01.
  </behavior>
  <action>
    PART A — Create `app/presenter/__init__.py` empty.

    PART B — Create `app/presenter/ranking.py`:
    - Module docstring: PRES-01 (ranking + tiebreak); pure-Python (no LLM); CONTEXT.md schema lines 297-327 + 329-332 (fallback).
    - Imports: dataclass, frontmatter, json, re, Path, Any. From `app.scrapers.atomic` (no — read-only here).
    - `@dataclass(frozen=True) class RankedDraft` per interface above (12 fields).
    - Module-level: `_DRAFT_ID_RE = re.compile(r"^(v\d+)(?:-r(\d+))?$")` — parses "v01" → ("v01", None) or "v01-r2" → ("v01", "2").
    - `_family_id(draft_id: str) -> str`: returns the "v0N" base (e.g., "v01-r2" → "v01").
    - `_iteration_from_id(draft_id: str) -> int`: 0 for "v01"; N for "v01-rN".
    - `_load_score(scores_dir: Path, draft_id: str) -> dict | None`: reads scores/{draft_id}.json if present.
    - `_load_draft_body(drafts_dir: Path, draft_id: str) -> tuple[dict, str]`: reads drafts/{draft_id}.md via frontmatter; returns (metadata, content).
    - `_extract_rationale_one_liner(score: dict) -> str`: prefer score["scores_informativos"]["voice_match"]["rationale"], fallback to ["hook_strength"]["rationale"], truncate to first sentence (split on first ". " or 200 chars).
    - `_collect_all_drafts(drafts_dir: Path, scores_dir: Path) -> list[tuple[str, dict, dict, str]]`:
      - Glob drafts_dir/v*.md. For each, load score + frontmatter + body. Skip drafts without score.
      - Returns list of (draft_id, metadata, score_dict, body).
    - `_select_latest_per_family(items) -> list`:
      - Group by _family_id; within each family, pick the entry with the HIGHEST iteration that ALSO has score.anti_pattern_pass=True. If no entry in family passes, pick the entry with highest iteration (latest, regardless of pass) for fallback path.
      - Two variants needed: `_select_latest_passing_per_family` (only passing), `_select_latest_per_family` (any).
    - `rank_drafts(drafts_dir, scores_dir, *, top_k: int = 3) -> list[RankedDraft]`:
      1. Collect all drafts via `_collect_all_drafts`.
      2. Filter to anti_pattern_pass=True via `_select_latest_passing_per_family`.
      3. Build RankedDraft for each (extract scores from score dict, body from md).
      4. Sort by `(-predicted_engagement, -voice_match)` (DESC both).
      5. Return first top_k.
    - `fallback_closest_three(drafts_dir, scores_dir) -> list[RankedDraft]`:
      1. Collect all + use `_select_latest_per_family`.
      2. Build RankedDraft (anti_pattern_pass may be False).
      3. Sort by `-predicted_engagement` DESC.
      4. Return first 3.

    PART C — Replace `tests/test_presenter.py` stub with the 12 tests above. Use a helper `_seed_run_with_drafts_and_scores(tmp_path, *, configurations: list[dict])` that creates drafts + scores per config (each config: {draft_id, iteration, predicted_engagement, voice_match, anti_pattern_pass, body}). For "latest iteration per family" tests, seed v01.md + v01-r1.md + v01-r2.md with explicit pass/fail status across iterations.
  </action>
  <verify>
    <automated>python -m pytest tests/test_presenter.py -x -q -k "rank or fallback"</automated>
  </verify>
  <done>app/presenter/ranking.py exports RankedDraft + rank_drafts + fallback_closest_three; 12 tests green; module is pure-Python (no anthropic import); families with rewrite chains correctly resolved to latest iteration.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 2: Create app/presenter/render.py + author prompts/presenter.md (reserved/unused) + render tests</name>
  <files>app/presenter/render.py, prompts/presenter.md, tests/test_presenter.py</files>
  <behavior>
    - test_render_presented_md_includes_title_with_slug (PRES-02): output starts with `# Drafts pra publicar — {slug}`.
    - test_render_presented_md_includes_strategy_summary_line: output has line `Pilar: {pilar} | Angulo: {angulo} | Framework: {framework}` (CONTEXT line 305).
    - test_render_presented_md_renders_top_3_in_order (PRES-02): given 3 RankedDrafts in [score 0.78, 0.71, 0.65] order → output has `## #1 — v0X` BEFORE `## #2 — v0Y` BEFORE `## #3 — v0Z` matching the input order.
    - test_render_presented_md_includes_predicted_engagement_in_section_header: each `## #N — v0X` line has `(predicted_engagement: 0.XX, voice_match: 0.YY)` per CONTEXT line 308.
    - test_render_presented_md_includes_por_que_este_e_melhor (PRES-02): for `## #1`, output has `**Por que este e o melhor:** {rationale}` line; for `## #2/3` uses `**Por que esta variacao:**` (subtle distinction).
    - test_render_presented_md_includes_full_draft_body: each section contains the draft.body verbatim (assert by substring match of first sentence).
    - test_render_presented_md_includes_score_breakdown (PRES-02): each section has `### Score breakdown (informativo)` with 5 bullets (voice_match, hook_strength, specificity, predicted_engagement, anti_pattern_pass:✓).
    - test_render_presented_md_handles_fewer_than_3: input has 1 draft → output renders only `## #1`; no `## #2` line.
    - test_render_presented_md_fallback_mode_includes_warning (CONTEXT lines 329-332): is_fallback=True → output has section "## Nenhum draft passou anti_pattern_pass apos 3 iters" + sugestao "rode `python -m app.copywriter --regenerate` pra novas variacoes ou edite manualmente".
    - test_render_presented_md_pt_br_no_travessao: full output has 0 occurrences of "—" (em-dash) in the GENERATED text — the slug+title may have dashes, but the rationale + body sections use ":" or "(" instead per CLAUDE.md global rules ("Sem travessao na escrita PT-BR"). Note: the section header pattern `## #1 — v0X` USES em-dash; whitelist that template literal in the assertion (test asserts NO em-dash in the rationale lines specifically, not the entire output).
    - test_render_presented_md_handles_pt_br_acentos: render with body containing "ção" + "ã" + "é" → output is valid utf-8 string round-trippable.
  </behavior>
  <action>
    PART A — Author `prompts/presenter.md` (D-2b-04 — even though presenter is pure-Python in v1, create the file as RESERVED for optional rationale generation; presenter_top3.json fixture from Plan 02B-01 is also reserved). Body:
    ```markdown
    # Presenter do agente LinkedIn

    > **NOTA v1:** Em v1, o presenter eh pure-Python (sort + render). Esta prompt esta
    > RESERVADA para uso opcional em v2+ se decidirmos gerar a frase "por que este e melhor"
    > via LLM em vez de extrair do critic.rationale.

    [Charter — 5 traits do PROJECT.md]
    Voce e:
    1. Honesto: rationale deve ser baseado no que esta NO draft, nao em hype
    2. Pode recusar: se 2 drafts sao indistinguiveis, diga isso
    3. Mostra raciocinio: cite trecho especifico
    4. Pessimista no critico: enfatize o que poderia melhorar mesmo no top
    5. Tom sobrio: PT-BR direto, 1 frase, sem hype, sem travessao

    ## Papel
    Gerar uma frase ("por que este e melhor") para cada um dos top 3 drafts.

    ## Inputs
    - Os 3 RankedDrafts ja ranqueados (predicted_engagement + voice_match)
    - Score breakdown completo (voice_match.rationale, hook_strength.rationale, etc.)

    ## Output
    JSON {por_que_este_e_melhor: list[str]} com 3 frases, uma por draft top.

    ## Regras
    - 1 frase por draft, max 200 chars
    - Cite UM detalhe especifico do draft (numero, hook, framework)
    - Sem travessao em PT-BR
    ```

    PART B — Create `app/presenter/render.py`:
    - Module docstring: PRES-02 (PT-BR output schema), CONTEXT.md schema lines 297-327, fallback lines 329-332.
    - Imports: from `app.presenter.ranking import RankedDraft`.
    - Module-level constants:
      - `_HEADER_TEMPLATE = "# Drafts pra publicar — {slug}\n"`
      - `_STRATEGY_LINE = "Pilar: {pilar} | Angulo: {angulo} | Framework: {framework}\n"`
      - `_FALLBACK_HEADER = "## Nenhum draft passou anti_pattern_pass apos 3 iters\n\nOs 3 drafts mais proximos seguem abaixo. Sugestao: rode `python -m app.copywriter --regenerate` pra novas variacoes ou edite manualmente.\n"`
    - `_render_section(rank: int, draft: RankedDraft, *, is_top: bool) -> str`:
      - Header: `## #{rank} — {draft.draft_id} (predicted_engagement: {pe:.2f}, voice_match: {vm:.2f})\n`
      - Por que line: `**Por que este e o melhor:** {rationale}\n` if is_top else `**Por que esta variacao:** {rationale}\n`
      - Body: `{draft.body}\n`
      - Score breakdown subsection:
        ```
        ### Score breakdown (informativo)
        - voice_match: {vm:.2f} — "{vm_rationale}"
        - hook_strength: {hs:.2f} — "{hs_rationale}"
        - specificity: {sp:.2f} — "{sp_rationale}"
        - predicted_engagement: {pe:.2f} — "{pe_rationale}"
        - anti_pattern_pass: {checkmark or X}
        ```
        Note: the bullet uses an em-dash in the breakdown lines per CONTEXT.md schema; this is also a known em-dash exception. The "no travessao" test must whitelist the breakdown lines OR this template should switch to ":" e.g., "voice_match: 0.78 (rationale)". Pick ONE convention: use ":" ALWAYS, no em-dash anywhere except section headers. UPDATE template accordingly: `"- voice_match: {vm:.2f} (\"{vm_rationale}\")\n"`.
      - Trailing: `\n---\n\n`
    - `render_presented_md(*, run_slug: str, strategy_meta: dict, ranked: list[RankedDraft], is_fallback: bool = False) -> str`:
      1. parts = [_HEADER_TEMPLATE.format(slug=run_slug)]
      2. parts.append(_STRATEGY_LINE.format(pilar=..., angulo=..., framework=...))
      3. if is_fallback: parts.append(_FALLBACK_HEADER)
      4. for i, draft in enumerate(ranked, start=1): parts.append(_render_section(i, draft, is_top=(i==1)))
      5. return "".join(parts)

    PART C — Add 11 render tests to `tests/test_presenter.py`. Use a helper `_make_ranked_draft(**overrides)` that builds RankedDraft with sane defaults so tests can override one field at a time.
  </action>
  <verify>
    <automated>python -m pytest tests/test_presenter.py -x -q -k "render"</automated>
  </verify>
  <done>prompts/presenter.md exists (reserved); app/presenter/render.py exports render_presented_md; 11 render tests green; PT-BR no-travessao convention enforced (only em-dash in section headers, never in body content); full test_presenter.py green (~23 tests).</done>
</task>

<task type="auto" tdd="true">
  <name>Task 3: Create app/presenter/__main__.py CLI + presenter e2e tests</name>
  <files>app/presenter/__main__.py, tests/test_presenter.py</files>
  <behavior>
    - test_main_writes_presented_md_to_run_dir (PRES-02): seed run with strategy + drafts + scores (3 passing) → exit 0; tmp_path/runs/<slug>/presented.md exists with title containing slug.
    - test_main_prints_summary_to_stdout (PRES-02): capsys.out has full presented.md OR a short JSON summary; the rendered MD goes to file, summary JSON to stdout (decision: stdout = JSON {status, slug, presented_count, run_dir, presented_path}).
    - test_main_uses_fallback_when_zero_drafts_pass: seed 3 drafts ALL with anti_pattern_pass=False → exit 0; presented.md contains "Nenhum draft passou" header; presented_count=3 (the closest 3) but anti_pattern_pass field shows X for each.
    - test_main_updates_run_json_stages_presenter (manifest contract): after success, manifest.stages.presenter == {"status":"ok", "presented_count": N, "completed_at": ISO}.
    - test_main_global_status_set_to_presented: after success, manifest top-level "status" updated from "drafting"/"reviewing" to "presented" (terminal state per D-2b-08).
    - test_main_copies_run_dir_to_latest_after_success: tmp_path/runs/latest/presented.md exists.
    - test_main_exits_5_when_run_json_status_is_deferred (D-2b-10): manifest.status="deferred" → exit 5 with reason="strategist_deferred".
    - test_main_exits_5_when_no_scores_present.
    - test_main_exits_5_when_run_dir_missing.
    - test_main_argparse_invalid_arg_returns_2.
    - test_main_validates_run_path: --run /etc/whatever → ValueError.
  </behavior>
  <action>
    Create `app/presenter/__main__.py` mirroring `app/critic/__main__.py`:
    - Module docstring: PRES-01..02, D-2b-09 (latest copy), D-2b-10 (defer guard).
    - Imports: argparse, json, logging, sys, datetime, Path, ZoneInfo. From `app._io import print_json`. From `app.runs.manifest import read_manifest, update_stage_status, copy_to_latest`. From `app.presenter.ranking import rank_drafts, fallback_closest_three`. From `app.presenter.render import render_presented_md`. From `app.scrapers.atomic import write_text_atomic`. Import `frontmatter` for strategy.md parse.
    - Constants + _validate_path_argument as before.
    - `_load_strategy_meta(run_dir: Path) -> dict | None`: reads strategy.md frontmatter; returns dict with slug/pilar/angulo/framework or None if missing.
    - `_global_status_for_outcome(presented_count: int, used_fallback: bool) -> str`:
      - If used_fallback OR presented_count == 0: "presented_with_fallback".
      - Else: "presented".
    - `main(argv)`:
      1. Argparse: --run, --output-root, --top-k (default 3).
      2. Validate paths; defer guard via read_manifest.
      3. Load strategy_meta (exit 5 if missing).
      4. drafts_dir = args.run / "drafts"; scores_dir = args.run / "scores".
      5. If not scores_dir.exists() OR no .json files in it → exit 5 with reason="no_scores".
      6. ranked = rank_drafts(drafts_dir, scores_dir, top_k=args.top_k).
      7. used_fallback = False; if not ranked: ranked = fallback_closest_three(drafts_dir, scores_dir); used_fallback = True.
      8. md_text = render_presented_md(run_slug=strategy_meta["slug"], strategy_meta=strategy_meta, ranked=ranked, is_fallback=used_fallback).
      9. presented_path = args.run / "presented.md"; write_text_atomic(presented_path, md_text).
      10. now = datetime.now(TZ_BR); update_stage_status(args.run, "presenter", status="ok", presented_count=len(ranked), completed_at=now.isoformat()).
      11. Update top-level manifest status: read manifest, set manifest["status"] = _global_status_for_outcome(len(ranked), used_fallback), write_json_atomic back. (Or extend update_stage_status with optional global_status param — additive.)
      12. copy_to_latest.
      13. print_json({"status":"ok","slug":strategy_meta["slug"],"presented_count":len(ranked),"run_dir":str(args.run),"presented_path":str(presented_path),"used_fallback":used_fallback}).
      14. Return _EXIT_OK.

    Add 11 e2e tests per behavior. Use `_seed_run_for_presenter(tmp_path, *, draft_configs)` helper (extends Task 1 helper). For "global status updated" test, assert manifest["status"]=="presented" (or "presented_with_fallback") AFTER main returns.
  </action>
  <verify>
    <automated>python -m pytest tests/test_presenter.py -x -q</automated>
  </verify>
  <done>app/presenter/__main__.py implements full CLI; 11 e2e tests green; full test_presenter.py green (~34 tests); PRES-01..02 all pass per VALIDATION.md commands; `python -m app.presenter --help` shows usage; manifest global status correctly updates to "presented".</done>
</task>

<task type="auto" tdd="true">
  <name>Task 4: Create tests/test_pipeline_e2e.py — mocked happy path + defer flow + @pytest.mark.live real API smoke</name>
  <files>tests/test_pipeline_e2e.py, pyproject.toml</files>
  <behavior>
    - test_pipeline_e2e_mocked_happy_path: Full chain (strategist → copywriter → critic → rewriter → presenter) with mock_anthropic_client returning a coherent fixture sequence (set_next_queue across stages):
      1. Arrange: tmp_path with situacao.json (status=ok, JANELA_IDEAL); set_next_queue=[strategist_proposes_carreira, copywriter_draft_v01..v05, critic_pass × 5, presenter_top3 (unused)].
      2. Act: invoke each main() in sequence, all with --output-root tmp_path.
      3. Assert: tmp_path/runs/latest/presented.md exists; manifest.status=="presented"; all 5 stages have status="ok"; total elapsed wall time < 30s (mocked).
    - test_defer_flow_propagates: strategist defers (set_next "strategist_defers_window_closed") → copywriter exits 5; critic exits 5; rewriter exits 5; presenter exits 5; tmp_path/runs/<slug>-deferred/ exists; tmp_path/runs/latest/ does NOT exist.
    - test_pipeline_partial_failure_preserves_state: strategist + copywriter succeed; critic fails on draft 3 (monkeypatch score_draft to raise on 3rd call). Assert: scores/v01.json + v02.json exist (partial progress preserved); manifest.stages.critic.status="failed"; rewriter not invoked; presenter exits 5 (no_scores path won't trigger because some scores exist — test the actual behavior; if presenter runs anyway, assert it presents the 2 scored drafts only).
    - @pytest.mark.live test_pipeline_e2e_live_real_api: ONLY runs with `pytest -m live`. Requires ANTHROPIC_API_KEY env var (skip with `pytest.skip` if absent). Uses a REAL situacao.json fixture (the existing tests/fixtures/situacao_minimal.json). Invokes all 5 stages in sequence, no mocking. Asserts: presented.md generated; full chain in <90s; cost LOG (not assert) via `manifest.stages.*.cache_stats` (Pitfall 9 verification).
    - test_pipeline_e2e_writes_run_json_with_all_5_stages_ok: after mocked happy path, manifest has all 5 stages with status="ok" + completed_at timestamps.
  </behavior>
  <action>
    PART A — Replace `tests/test_pipeline_e2e.py` stub with the 5 tests above.

    Imports:
    - `import pytest`, `import json`, `import os`, `from pathlib import Path`, `from datetime import datetime`, `from zoneinfo import ZoneInfo`, `import shutil`.
    - `from app.strategist.__main__ import main as strategist_main`.
    - `from app.copywriter.__main__ import main as copywriter_main`.
    - `from app.critic.__main__ import main as critic_main`.
    - `from app.rewriter.__main__ import main as rewriter_main`.
    - `from app.presenter.__main__ import main as presenter_main`.

    Helper `_seed_situacao_at(tmp_path: Path) -> Path`:
    - Copy `tests/fixtures/situacao_minimal.json` to `tmp_path/data/situacao-latest.json`.
    - Return the path.

    Helper `_run_full_pipeline_mocked(tmp_path, mock_client, *, fixture_queue) -> dict`:
    - mock_client.messages.set_next_queue(fixture_queue).
    - Set situacao at tmp_path/data/situacao-latest.json.
    - Invoke each main() with `--output-root str(tmp_path/"data")` (so all stages share same data dir).
    - Strategist: argv=["--situacao", str(situacao_path), "--output-root", str(tmp_path/"data")] → returns strategist_main exit code.
    - Copywriter: argv=["--run", str(tmp_path/"data"/"runs"/"latest"), "--situacao", str(situacao_path), "--output-root", str(tmp_path/"data")] → exit code.
    - Critic, Rewriter, Presenter: same pattern with --run pointing at latest.
    - Collect exit codes per stage; return dict {strategist: 0, copywriter: 0, critic: 0, rewriter: 0, presenter: 0, run_dir: ...}.

    For test_pipeline_e2e_mocked_happy_path:
    - fixture_queue = ["strategist_proposes_carreira"] + ["copywriter_draft_v01", "copywriter_draft_v02", "copywriter_draft_v03", "copywriter_draft_v04", "copywriter_draft_v05"] + ["critic_pass"] * 5 (one per draft from critic stage) + (rewriter NOT called because all critic_pass means no needs_revision).
    - Assert exit codes all 0.
    - Read manifest from tmp_path/data/runs/latest/run.json.
    - Assert manifest["status"] == "presented", all stages.status == "ok".
    - Assert presented.md exists.
    - **LLM call count assertion (addresses plan-checker HIGH #4):** assert `len(mock_anthropic_client.messages._call_log) == 11` (1 strategist + 5 copywriter + 5 critic; rewriter zero because all drafts pass first-shot). If this assertion fails, EITHER the rewriter is making LLM calls when it shouldn't, OR critic_pass fixture has needs_revision=True. Either way, the e2e contract is broken — fail loud, not silent. If `_call_log` attribute doesn't exist on the mock yet, add it in Plan 02B-01 conftest extension as part of HIGH #4 remediation: `_FakeMessages` should append `(method, kwargs)` to `self._call_log` on every `create()` and `parse()` call.

    For test_defer_flow_propagates:
    - Replace situacao.json window_status with "JANELA_FECHADA" before strategist runs (mutate the copy in tmp_path).
    - fixture_queue=[]. Strategist's pre-LLM gate (should_defer) triggers without LLM call.
    - strategist_main returns 0; subsequent stages all return 5.
    - Assert latest/ does NOT exist; deferred dir DOES exist.

    For test_pipeline_partial_failure_preserves_state:
    - Use monkeypatch to make app.critic.__main__.score_draft raise APIConnectionError on call #3.
    - fixture_queue includes 5 copywriter + 2 critic_pass (calls 1+2 succeed, call 3 raises).
    - Assert: critic_main returns 1; scores/v01.json + v02.json exist; v03/v04/v05 do not; manifest.stages.critic.status=="failed".

    For test_pipeline_e2e_live_real_api:
    ```python
    @pytest.mark.live
    def test_pipeline_e2e_live_real_api(tmp_path):
        if not os.environ.get("ANTHROPIC_API_KEY"):
            pytest.skip("ANTHROPIC_API_KEY not set")
        # Use REAL Anthropic — no mock fixture
        situacao_path = _seed_situacao_at(tmp_path)
        argv_base = ["--output-root", str(tmp_path / "data")]
        # Invoke each stage sequentially.
        rc = strategist_main(["--situacao", str(situacao_path)] + argv_base)
        assert rc == 0
        # ... copywriter, critic, rewriter, presenter
        assert (tmp_path / "data" / "runs" / "latest" / "presented.md").exists()
        # Log cache_stats for Pitfall 9 verification (don't assert; just print)
        manifest = json.loads((tmp_path / "data" / "runs" / "latest" / "run.json").read_text())
        for stage in ["copywriter", "critic"]:
            cache = manifest.get("stages", {}).get(stage, {}).get("cache_stats", {})
            print(f"{stage} cache: {cache}")
    ```

    PART B — `pyproject.toml` updates:
    - Verify `[tool.pytest.ini_options]` has `markers` list including `"live"` (registered in Plan 02B-01). If not, add: `markers = ["live: tests against real APIs (skipped by default; pass -m live to run)"]`.
    - Per CONTEXT Discretion (line 346): consider adding separate `live-llm` marker. Decision for v1: use SINGLE `live` marker for both DOM (P1 precedent) and LLM. Document in pyproject.toml comment that `pytest -m "live and not dom"` selects LLM-only tests if needed.
    - Confirm by running `pytest --markers | grep live`.
  </action>
  <verify>
    <automated>python -m pytest tests/test_pipeline_e2e.py -x -q -m "not live"</automated>
  </verify>
  <done>tests/test_pipeline_e2e.py has 5 tests (4 mocked + 1 @pytest.mark.live); 4 mocked tests green; live test skips when ANTHROPIC_API_KEY absent (auto-skip behavior verified); pyproject.toml has `live` marker registered (no PytestUnknownMarkWarning); full mock suite (`pytest -m "not live"`) green with 0 regressions.</done>
</task>

<task type="checkpoint:human-verify" gate="blocking-human">
  <name>Task 5: Manual smoke — run live pipeline once + verify presented.md is human-readable</name>
  <what-built>
    Full P2b pipeline (strategist → copywriter → critic → rewriter → presenter) runs end-to-end. All 5 CLIs implemented + manifest contract + defer flow + ranking + render. The `@pytest.mark.live` test in tests/test_pipeline_e2e.py validates real API behavior; this manual check validates the artifact is HUMAN-READABLE and useful.
  </what-built>
  <how-to-verify>
    1. Confirm `ANTHROPIC_API_KEY` is set in `.env` (or `$env:ANTHROPIC_API_KEY` for current PS session).
    2. Confirm `data/runs/latest/situacao.json` exists from a recent analyst run (if not, run `python -m app.analyst` first).
    3. Run the full pipeline:
       ```powershell
       python -m app.strategist
       # If exit code 5 (deferred), check the deferred reason — it may be legitimately deferred (window closed, postou hoje).
       # If deferred, this manual check stops here — defer-path validated separately by automated test_defer_flow_propagates.

       # If strategist returned 0 (proposed):
       python -m app.copywriter
       python -m app.critic
       python -m app.rewriter
       python -m app.presenter
       ```
    4. Check exit codes: each should be 0.
    5. Open `data/runs/latest/presented.md` in your editor.
    6. Read the top draft (`## #1`). Ask yourself in 5 seconds:
       - Does this sound like ME (Matheus voice — sobrio, especifico, primeira pessoa)?
       - Does the rationale ("Por que este e o melhor") cite something concrete from the draft?
       - Does the score breakdown make sense (high voice_match correlates with reading "feels like me")?
    7. (Optional, calibration) Compare with `data/runs/latest/scores/v0N.json` for the top-ranked draft — does the critic's voice_match.rationale match what you'd say?
    8. If the output is unreadable, contains travessao em-dash in body text (CLAUDE.md violation), is missing the "Por que este e o melhor" line, or score breakdown is malformed → reject and tell Claude what's wrong.
    9. Optional cost check: `python -m pytest tests/test_pipeline_e2e.py::test_pipeline_e2e_live_real_api -m live -x -s` and read the printed cache_stats for copywriter/critic — `cache_read_input_tokens > 0` from call #2 onwards confirms D-2b-03 caching engaged (Pitfall 9 verification). Cost should be ~$0.27 per RESEARCH §Code Examples Ex 4.
  </how-to-verify>
  <resume-signal>Type "approved" if presented.md reads naturally and matches voice expectations, OR describe specific issues (e.g., "voice_match high but draft sounds robotic", "presented.md missing top draft body", "cost was $0.80 not $0.27").</resume-signal>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| user CLI args -> file paths | --run, --output-root paths user-supplied; validated |
| scores/*.json (LLM-generated chain) -> presenter ranking | Trusted-from-prior-stage; JSON shape validated by structure (KeyError on bad shape → exit 5) |
| presented.md output -> user filesystem | Markdown only; no code execution; safe to write |
| live test -> real Anthropic API | Real network call; ANTHROPIC_API_KEY required; skipped if absent |

## STRIDE Threat Register

| Threat ID | Category | Component | Disposition | Mitigation Plan |
|-----------|----------|-----------|-------------|-----------------|
| T-2b-04 | Tampering | Path traversal via --run / --output-root | mitigate | `_validate_path_argument` reused (workspace-or-home) |
| T-2b-22 | Tampering | Score JSON malformed (missing keys) | mitigate | rank_drafts uses `.get(..., default)` for optional fields; missing required (e.g., predicted_engagement) raises KeyError → CLI catches and exits 5 with reason="malformed_score" |
| T-2b-23 | Information Disclosure | presented.md content includes user's own data | accept | User's drafts about user's life on user's machine; no third-party leakage |
| T-2b-24 | DoS | Live test consumes real API budget | mitigate | `@pytest.mark.live` ONLY runs with explicit `-m live` flag; default suite never hits API; cost cap implicit via 1 run = ~$0.27 (RESEARCH Ex 4) |
| T-2b-25 | Tampering | Live test commits API responses to git | mitigate | tmp_path fixture used for all runs; no git-tracked artifacts produced; cache_stats logged via stdout, not file |
| T-2b-26 | Confidentiality | ANTHROPIC_API_KEY accidentally logged in test output | mitigate | SDK does not log key by default; live test does NOT print os.environ["ANTHROPIC_API_KEY"]; assert in code review |
| T-2b-08 | Information Disclosure | Prompt injection via prior LLM stages relayed into presenter | accept (presenter does not call LLM in v1) | Pure-Python sort + render; no LLM call → no injection surface |
</threat_model>

<verification>
After all 5 tasks complete:
1. `python -m pytest tests/test_presenter.py tests/test_pipeline_e2e.py -x -q -m "not live"` — full presenter + e2e mocked suite green (~38 tests).
2. `python -m pytest tests/ -x -q -m "not live"` — full mock suite green; 0 regressions to Plans 02B-01..04.
3. `python -m app.presenter --help` — argparse usage prints.
4. `python -m pytest --markers | grep live` — live marker registered (no PytestUnknownMarkWarning).
5. (Optional, costs ~$0.27) `python -m pytest tests/test_pipeline_e2e.py -m live -x` — live smoke test runs against real API; presented.md generated.
6. `grep -rn "from anthropic import Anthropic" app/presenter/` returns 0 — presenter is pure-Python.
7. Manual checkpoint approved (Task 5).
8. **Phase 2b Success Criteria #5 + #6 verified:** presenter shows top 3 drafts with breakdown; end-to-end live test produces valid drafts in <60s (Success Criteria #6 actual time logged in checkpoint).
</verification>

<success_criteria>
- [ ] PRES-01 covered: rank_drafts sorts by predicted_engagement DESC, tiebreaks by voice_match DESC; test_rank_drafts_sorts_by_predicted_engagement_desc + test_rank_drafts_tiebreaks_by_voice_match_desc green
- [ ] PRES-02 covered: PT-BR markdown with up to 3 drafts + score breakdown + "por que este e melhor"; test_render_presented_md_includes_por_que_este_e_melhor + test_main_writes_presented_md_to_run_dir green
- [ ] D-2b-10 defer guard: presenter exits 5 when status="deferred"
- [ ] D-2b-09 latest copy: presenter copies run dir to latest after success
- [ ] CONTEXT.md fallback (lines 329-332): when 0 drafts pass, fallback_closest_three + render flag is_fallback=True; test_main_uses_fallback_when_zero_drafts_pass green
- [ ] manifest global status updated to "presented" (or "presented_with_fallback") after presenter succeeds
- [ ] presenter is pure-Python (no anthropic SDK imports)
- [ ] tests/test_pipeline_e2e.py: 4 mocked tests + 1 @pytest.mark.live test (auto-skips without API key)
- [ ] mocked happy path completes <30s (test_pipeline_e2e_mocked_happy_path timing)
- [ ] live test (when run) completes <90s with presented.md generated and cache_stats logged
- [ ] PT-BR no-travessao convention enforced in render output (only section headers use em-dash; body uses ":" / "(")
- [ ] Manual smoke checkpoint approved (Task 5) — presented.md is human-readable + matches voice expectations
- [ ] Phase 2b Success Criteria #1-#6 ALL met (verified by combination of automated tests + manual checkpoint)
- [ ] `<threat_model>` covers T-2b-04, T-2b-08, T-2b-22..26
</success_criteria>

<output>
Create `.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02b-05-SUMMARY.md` when done.
Summary lists: tests added per REQ; live test cost (if run) + observed latency; cache_stats from live test (Pitfall 9 verification); fallback path triggered count (if any); presented.md format sample (1-3 lines excerpt); file count + LoC; any deviations from plan. Phase 2b CLOSURE: confirm all 19 REQs covered + Success Criteria 1-6 met.
</output>
