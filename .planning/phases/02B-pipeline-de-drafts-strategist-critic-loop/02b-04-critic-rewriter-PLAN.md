---
phase: 02B-pipeline-de-drafts-strategist-critic-loop
plan: 04
type: execute
wave: 3
depends_on: ["02B-01", "02B-02", "02B-03"]
files_modified:
  - app/critic/__init__.py
  - app/critic/__main__.py
  - app/critic/critic.py
  - app/critic/anti_patterns.py
  - app/critic/schema.py
  - prompts/critic.md
  - app/rewriter/__init__.py
  - app/rewriter/__main__.py
  - app/rewriter/rewriter.py
  - app/rewriter/loop.py
  - prompts/rewriter.md
  - tests/test_anti_patterns.py             # replace stub from 02B-01 with real tests
  - tests/test_critic.py                    # replace stub from 02B-01 with real tests
  - tests/test_rewriter.py                  # replace stub from 02B-01 with real tests
  - tests/fixtures/llm_responses/critic_pass.json                 # may need refinement (parsed_output shape)
  - tests/fixtures/llm_responses/critic_fails_anti_pattern.json   # refine
  - tests/fixtures/llm_responses/critic_needs_revision.json       # refine
  - tests/fixtures/llm_responses/critic_pass_after_rewrite.json   # NEW
  - tests/fixtures/llm_responses/rewriter_fixed.json              # may need refinement
  - tests/fixtures/llm_responses/rewriter_attempt_2.json          # NEW (still failing)
  - tests/fixtures/llm_responses/rewriter_attempt_3.json          # NEW (final attempt)
  - tests/fixtures/anti_patterns_minimal.md                       # NEW (controlled fixture for parser unit tests)
autonomous: true
requirements: [CRIT-01, CRIT-02, CRIT-03, CRIT-04, CRIT-05, REFI-01, REFI-02, REFI-03]

must_haves:
  truths:
    - "anti_patterns parser extracts 3 sections (Hooks proibidos, Vocabulario saturado, Estruturas proibidas) from templates/anti_patterns.md"
    - "anti_pattern_pass = regex_hooks_pass AND regex_vocab_pass AND llm_struct_pass (D-2b-05)"
    - "Critic emits 5 dimensions per draft: anti_pattern_pass (BLOQUEANTE), voice_match, hook_strength, specificity, predicted_engagement (CRIT-01..04)"
    - "Critic uses messages.parse(output_format=CriticOutput) for guaranteed-valid JSON (RESEARCH §Pattern A schema branch)"
    - "scores/v0N.json written per draft with breakdown + edit_notes (CRIT-05)"
    - "Rewriter reads draft + scores/v0N.json + edit_notes; produces v0N-r1.md (REFI-01)"
    - "Loop terminates on (anti_pattern_pass=True AND needs_revision=False) OR after 3 rewrite iterations (REFI-02, REFI-03)"
    - "After 3 iterations still failing, scores/v0N-r3.json marks status='rejected_final' (Pitfall 3 invariant)"
    - "No v0N-r4.md file exists in any test run (Pitfall 3 invariant)"
    - "Defer guard: if run.json.status='deferred', critic and rewriter both exit 5 (D-2b-10)"
  artifacts:
    - path: "app/critic/anti_patterns.py"
      provides: "load_anti_patterns() + check_anti_patterns() — pure regex parser, no LLM"
      exports: ["AntiPatterns", "load_anti_patterns", "check_anti_patterns"]
    - path: "app/critic/schema.py"
      provides: "Pydantic models for messages.parse() output_format"
      exports: ["DimensionScore", "AntiPatternBreakdown", "CriticOutput"]
    - path: "app/critic/critic.py"
      provides: "score_draft() — combines regex anti-pattern + LLM score; writes scores/v0N.json"
      exports: ["score_draft", "ScoreReport", "write_score"]
    - path: "app/critic/__main__.py"
      provides: "CLI thin (defer guard + score-all-drafts loop + manifest update)"
      exports: ["main"]
    - path: "prompts/critic.md"
      provides: "system prompt with charter + 5-dimension scoring rubric + JSON output spec"
      contains: "Charter"
    - path: "app/rewriter/loop.py"
      provides: "rewrite_until_pass() — iteration control with hard cap at 3 (Pitfall 3)"
      exports: ["rewrite_until_pass", "MAX_ITERATIONS"]
    - path: "app/rewriter/rewriter.py"
      provides: "rewrite_draft() — single LLM call consuming edit_notes"
      exports: ["rewrite_draft"]
    - path: "app/rewriter/__main__.py"
      provides: "CLI thin (defer guard + per-draft loop + manifest update)"
      exports: ["main"]
    - path: "prompts/rewriter.md"
      provides: "system prompt focused on edit_notes execution"
      contains: "Charter"
  key_links:
    - from: "app/critic/critic.py"
      to: "app/critic/anti_patterns.py:check_anti_patterns"
      via: "regex hooks/vocab check before LLM call (deterministic gate)"
      pattern: "from app.critic.anti_patterns import"
    - from: "app/critic/critic.py"
      to: "app/llm/client.py:cached_message"
      via: "stage='critic', schema=CriticOutput (messages.parse path)"
      pattern: "cached_message.*stage=.critic.*schema=CriticOutput"
    - from: "app/rewriter/loop.py"
      to: "app/critic/critic.py:score_draft"
      via: "rewriter calls critic between iterations to check convergence"
      pattern: "from app.critic.critic import score_draft"
    - from: "app/critic/critic.py"
      to: "templates/anti_patterns.md"
      via: "load_anti_patterns(Path('templates/anti_patterns.md')) — canonical source"
      pattern: "templates/anti_patterns.md"
    - from: "app/critic/__main__.py + app/rewriter/__main__.py"
      to: "app/runs/manifest.py"
      via: "read_manifest (defer guard) + update_stage_status + copy_to_latest"
      pattern: "from app.runs.manifest import"
---

<objective>
Implement the critic and rewriter stages — the 5-dimension scoring engine + the bounded iterative refinement loop. Critic combines deterministic regex (hooks/vocab via `templates/anti_patterns.md` parser) with LLM-mediated scoring (voice_match, hook_strength, specificity, predicted_engagement, llm_struct_pass) using `messages.parse(output_format=CriticOutput)` for guaranteed-valid JSON. Rewriter consumes critic's `edit_notes` and produces revised drafts; the loop is hard-capped at 3 rewrite iterations per draft (Pitfall 3 invariant).

Implements: CRIT-01 (5-dimension scoring), CRIT-02 (voice_match LLM-based), CRIT-03 (hook_strength on first 2 lines), CRIT-04 (only anti_pattern_pass blocks), CRIT-05 (scores/v0N.json with breakdown + edit_notes), REFI-01 (rewriter reads draft+scores+edit_notes), REFI-02 (max 3 iterations), REFI-03 (loop terminates on anti_pattern_pass=True AND no needs_revision).

Purpose: Block 3+4 of the pipeline. The critic/rewriter loop is where voice quality is enforced (regex hooks/vocab) and informational scores are emitted. Hard iteration cap prevents cost runaway (Pitfall 8 + threat T-2b-05).
Output: `app/critic/` + `app/rewriter/` packages + `prompts/critic.md` + `prompts/rewriter.md` + ~30 tests across 3 files (test_anti_patterns.py pure unit, test_critic.py mocked LLM, test_rewriter.py loop control).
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
@.planning/ARCHITECTURE.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02B-CONTEXT.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02B-PATTERNS.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02B-RESEARCH.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02b-01-SUMMARY.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02b-02-SUMMARY.md
@.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02b-03-SUMMARY.md
@app/copywriter/__main__.py
@app/copywriter/generation.py
@app/copywriter/draft_writer.py
@app/llm/client.py
@app/runs/manifest.py
@app/_io.py
@app/scrapers/atomic.py
@app/analyst/pillars.py
@templates/anti_patterns.md
@tests/fixtures/draft_minimal.md
@tests/analyst/test_pillars.py

<interfaces>
<!-- From earlier plans (already implemented and tested) -->

From app/llm/client.py:
```python
def cached_message(*, stage, system_md, few_shot_md, anti_patterns_md, user_prompt,
                   schema=None, max_tokens=4096, client=None) -> tuple[Any, dict[str, int]]: ...
# When schema is given, uses messages.parse() and returns (parsed_output, usage_dict).
# parsed_output is an instance of the Pydantic schema class.
```

From app/runs/manifest.py:
```python
def read_manifest(run_dir: Path) -> dict[str, Any]: ...
def update_stage_status(run_dir: Path, stage: str, **stage_status) -> None: ...
def copy_to_latest(run_dir: Path, latest_dir: Path) -> None: ...
```

From app/copywriter/draft_writer.py + generation.py:
```python
@dataclass(frozen=True)
class DraftReport:
    draft_id: str           # "v01" .. "v05" or "v01-r1" .. "v01-r3" for rewrites
    angle: str
    framework: str
    hook_type: str
    predicted_score: float
    created_at: str
    iteration: int = 0      # 0 = original, 1..3 = rewrite iterations
    parent_draft: str | None = None
    body: str = ""

def write_draft(draft: DraftReport, out_path: Path) -> None: ...
def render_few_shot(top_k_posts) -> str: ...
```

From app/scrapers/atomic.py:
```python
def write_json_atomic(target: Path, payload: dict) -> None: ...
def write_text_atomic(target: Path, content: str, *, encoding: str = "utf-8") -> None: ...
```

NEW interface for app/critic/anti_patterns.py (per RESEARCH §Pattern D, lines 421-505):
```python
@dataclass(frozen=True)
class AntiPatterns:
    hooks: tuple[re.Pattern[str], ...]    # match against unidecoded first 2 lines
    vocab: tuple[re.Pattern[str], ...]    # match against unidecoded full text
    structures_raw: str                   # raw MD text of "## Estruturas proibidas" section

def load_anti_patterns(path: Path) -> AntiPatterns: ...
def check_anti_patterns(draft_text: str, ap: AntiPatterns) -> dict[str, bool]:
    # Returns: {"regex_hooks_pass": bool, "regex_vocab_pass": bool}
```

NEW interface for app/critic/schema.py (per RESEARCH §Code Examples Ex 2, lines 940-958):
```python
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

NEW interface for app/critic/critic.py:
```python
@dataclass(frozen=True)
class ScoreReport:
    draft_id: str
    iteration: int
    scored_at: str
    anti_pattern_pass: bool                    # final = regex_hooks AND regex_vocab AND llm_struct
    anti_pattern_breakdown: dict[str, Any]     # {regex_hooks_pass, regex_vocab_pass, llm_struct_pass, llm_struct_rationale}
    scores_informativos: dict[str, dict]       # {voice_match: {score, rationale}, hook_strength: ..., specificity: ..., predicted_engagement: ...}
    needs_revision: bool
    edit_notes: tuple[str, ...]
    status: str = "scored"                     # "scored" | "rejected_final" (after 3 failed iters)

def score_draft(draft: DraftReport, *, situacao: dict, anti_patterns: AntiPatterns,
                now: datetime, llm_client=None) -> ScoreReport: ...

def write_score(score: ScoreReport, out_path: Path) -> None: ...
```

NEW interface for app/rewriter/rewriter.py:
```python
def rewrite_draft(draft: DraftReport, score: ScoreReport, *, strategy: dict,
                  situacao: dict, now: datetime, llm_client=None) -> DraftReport:
    # Returns new DraftReport with iteration=score.iteration+1, parent_draft=draft.draft_id,
    # draft_id = parent_id-r{iteration} (e.g., v01 -> v01-r1, v01-r1 -> v01-r2).
```

NEW interface for app/rewriter/loop.py:
```python
MAX_ITERATIONS: int = 3  # Pitfall 3 / REFI-02

def rewrite_until_pass(original_draft: DraftReport, original_score: ScoreReport, *,
                       run_dir: Path, strategy: dict, situacao: dict,
                       anti_patterns: AntiPatterns, now: datetime,
                       llm_client=None) -> tuple[DraftReport, ScoreReport]:
    # Iterates rewrite -> score until anti_pattern_pass AND not needs_revision, OR iteration > 3.
    # Each iteration writes drafts/v0N-rM.md AND scores/v0N-rM.json atomically.
    # Returns (final_draft, final_score) where final_score.status == "scored" or "rejected_final".
```
</interfaces>
</context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: Create app/critic/anti_patterns.py — pure-regex parser + tests (no LLM)</name>
  <files>app/critic/__init__.py, app/critic/anti_patterns.py, tests/test_anti_patterns.py, tests/fixtures/anti_patterns_minimal.md</files>
  <behavior>
    Parser:
    - test_load_anti_patterns_extracts_3_sections: minimal MD with 3 headers (Hooks proibidos, Vocabulario saturado, Estruturas proibidas) → returns AntiPatterns with len(hooks)>=1, len(vocab)>=1, "Lista numerada" substring in structures_raw.
    - test_load_anti_patterns_raises_on_missing_section: MD missing "Hooks proibidos" header → raises ValueError mentioning the missing section name (mirror app/analyst/pillars.py:_validate_pilares_schema pattern, actionable message).
    - test_load_anti_patterns_skips_blank_bullets: MD with "- \n- valid item" → only the valid item compiled.
    - test_load_anti_patterns_compiles_canonical_file: load_anti_patterns(Path("templates/anti_patterns.md")) → returns >=8 hooks (all bullets in canonical file), >=8 vocab items.

    check_anti_patterns:
    - test_check_anti_patterns_flags_hook_in_first_2_lines: draft text starting with "Perdi 3 horas fazendo X\n\n[body]" → regex_hooks_pass=False (the "Perdi N horas" hook from canonical file matches with N as digit; the parser strips trailing dots on "Perdi N horas...").
    - test_check_anti_patterns_does_not_flag_hook_after_line_2: "Linha 1\nLinha 2\nPerdi 3 horas no resto do post" → regex_hooks_pass=True (only first 2 lines checked, D-2b-05).
    - test_check_anti_patterns_flags_vocab_anywhere: "Bom dia\n\nIsso foi um game changer pra mim" → regex_vocab_pass=False ("game changer" matches anywhere).
    - test_check_anti_patterns_word_boundary_for_vocab: "mindsethacker" (no boundary) → regex_vocab_pass=True; "mindset hacker" → False (word boundary, D-2b-05).
    - test_check_anti_patterns_unidecode_normalization: text with "automação" + vocab="automacao" → matches; canonical "Jornada" matches body "jornada" + body "Jornada" + body "jornadá" (Pitfall 11 false-positive risk acknowledged).
    - test_check_anti_patterns_handles_first_2_lines_with_blank: "Linha 1\n\nPerdi 3 horas..." (line 2 blank, line 3 has hook) → first_2_lines logic: split by lines, take 2 — "Linha 1\n" → hook NOT found in first 2 lines → regex_hooks_pass=True. Document this edge case in test name.

    Note: parser is pure-Python (no LLM). Tests do NOT use mock_anthropic_client.
  </behavior>
  <action>
    PART A — Create `app/critic/__init__.py` empty.

    PART B — Create `tests/fixtures/anti_patterns_minimal.md` (controlled fixture for unit tests, separate from canonical `templates/anti_patterns.md` which evolves):
    ```markdown
    # Test anti-patterns

    ## Hooks proibidos
    - "Perdi N horas fazendo X..."
    - "Ninguem te conta isso, mas..."

    ## Estruturas proibidas
    - Lista numerada generica sem contexto pessoal
    - Pergunta final vaga ("o que voces acham?")

    ## Vocabulario saturado
    - Game changer
    - Mindset
    - Jornada
    ```

    PART C — Create `app/critic/anti_patterns.py` per RESEARCH §Pattern D verbatim (lines 421-505) with these adjustments:
    - Module docstring referencing CRIT-04 (anti_pattern_pass = regex AND llm_struct), D-2b-05 (hybrid), D-2b-06 (canonical MD source).
    - Imports: `from __future__ import annotations`, `re`, `dataclass`, `Path`, `Iterable`, `unidecode` (already in requirements).
    - `@dataclass(frozen=True) class AntiPatterns` with `hooks: tuple[re.Pattern[str], ...]`, `vocab: tuple[re.Pattern[str], ...]`, `structures_raw: str`.
    - Module-level: `_HEADER_RE = re.compile(r"^##\s+(.+)$", re.MULTILINE)`, `_LIST_ITEM_RE = re.compile(r'^-\s+\"?(.+?)\"?\s*$', re.MULTILINE)`, `_REQUIRED_SECTIONS = ("Hooks proibidos", "Estruturas proibidas", "Vocabulario saturado")`.
    - `_validate_sections(sections: dict[str, str]) -> None`: raise ValueError if any required section missing, listing all missing with actionable message ("Edite templates/anti_patterns.md para incluir secao '## Hooks proibidos'").
    - `_split_sections(md: str) -> dict[str, str]`: per RESEARCH lines 465-472.
    - `_list_items(section_md: str) -> Iterable[str]`: per RESEARCH lines 475-481; strip trailing "..." and trailing dots; skip empty.
    - `_compile_phrase(phrase: str, *, word_boundary: bool = False) -> re.Pattern[str]`: per RESEARCH lines 484-496. Replace digit placeholders ("N") with `\d+` regex BEFORE escape — handle "Perdi N horas" -> `Perdi \d+ horas` regex. Implementation: `phrase_with_digits = re.sub(r'\bN\b', '\\\\d+', normalized)`; then escape parts NOT matching `\d+` and stitch — OR simpler: substitute "N" with a placeholder marker, escape the rest, swap marker for `\d+`. Document this digit-substitution in docstring (Pitfall 11 partial mitigation).
    - `load_anti_patterns(path: Path) -> AntiPatterns`: read file → split sections → validate → compile hooks (no word boundary, since hooks anchor at line start) and vocab (with word boundary).
    - `check_anti_patterns(draft_text: str, ap: AntiPatterns) -> dict[str, bool]`:
      - `norm = unidecode(draft_text).lower()`.
      - `first_2_lines = "\n".join(norm.splitlines()[:2])`.
      - `hooks_pass = not any(p.search(first_2_lines) for p in ap.hooks)`.
      - `vocab_pass = not any(p.search(norm) for p in ap.vocab)`.
      - Return `{"regex_hooks_pass": hooks_pass, "regex_vocab_pass": vocab_pass}`.

    PART D — Replace `tests/test_anti_patterns.py` stub with the 9 behaviors above. Use `tests/fixtures/anti_patterns_minimal.md` for parser tests; use `templates/anti_patterns.md` for the "compiles canonical file" test (validates MD edits are caught immediately — D-2b-06). Mirror `tests/analyst/test_pillars.py` shape.
  </action>
  <verify>
    <automated>python -m pytest tests/test_anti_patterns.py -x -q</automated>
  </verify>
  <done>app/critic/anti_patterns.py exports AntiPatterns + load_anti_patterns + check_anti_patterns; 9 tests green; canonical templates/anti_patterns.md parses without errors; pure unit (no LLM imports).</done>
</task>

<task type="auto" tdd="true">
  <name>Task 2: Author prompts/critic.md + create app/critic/schema.py + app/critic/critic.py with score_draft + write_score</name>
  <files>prompts/critic.md, app/critic/schema.py, app/critic/critic.py, tests/test_critic.py, tests/fixtures/llm_responses/critic_pass.json, tests/fixtures/llm_responses/critic_fails_anti_pattern.json, tests/fixtures/llm_responses/critic_needs_revision.json</files>
  <behavior>
    schema.py:
    - test_critic_output_validates_score_range: instantiating DimensionScore(score=1.5, rationale="x") raises ValidationError (Pydantic Field ge/le constraint).
    - test_critic_output_round_trips: build CriticOutput → model_dump() → CriticOutput.model_validate(dump) → equal.

    score_draft (CRIT-01..05):
    - test_score_draft_calls_llm_with_schema (CRIT-01 plumbing): mock_anthropic_client.messages._call_log[0].kwargs has "output_format" key set to CriticOutput class.
    - test_score_draft_returns_5_dimensions (CRIT-01): ScoreReport.scores_informativos has keys voice_match, hook_strength, specificity, predicted_engagement; ScoreReport.anti_pattern_pass is bool.
    - test_score_draft_anti_pattern_pass_combines_regex_and_llm (CRIT-04 + D-2b-05): for a draft with NO regex hits + LLM struct_pass=True (set_next "critic_pass") → anti_pattern_pass=True. For a draft with regex hook hit (body starts with "Perdi 3 horas...") + LLM set_next "critic_pass" → anti_pattern_pass=False (regex blocks even when LLM passes).
    - test_score_draft_voice_match_score_and_rationale (CRIT-02): scores_informativos["voice_match"] is dict {score: float, rationale: str}; score in [0,1].
    - test_score_draft_hook_strength_uses_first_2_lines (CRIT-03): the user_prompt sent to LLM contains the FIRST 2 LINES of the draft body explicitly highlighted (e.g., "PRIMEIRAS 2 LINHAS:\n{lines}").
    - test_score_draft_only_anti_pattern_blocks (CRIT-04 semantic): with mocked critic_pass (all scores high) AND regex hits → anti_pattern_pass=False AND needs_revision=True; voice_match/hook_strength still present in output (not stripped).
    - test_score_draft_writes_scores_json (CRIT-05): write_score(score, out_path) → out_path is valid JSON; round-trip equals ScoreReport.asdict() modulo type changes.
    - test_score_draft_emits_edit_notes_when_needs_revision: set_next "critic_needs_revision" → ScoreReport.edit_notes is non-empty tuple of strings.
    - test_score_draft_passes_top_k_in_few_shot_block: assert kwargs["system"][1] is the rendered top-K (cache_control on it).
    - test_score_draft_passes_anti_patterns_in_third_block: kwargs["system"][2] text equals templates/anti_patterns.md content.
  </behavior>
  <action>
    PART A — Author `prompts/critic.md` (D-2b-04 + D-2b-13 + Charter):
    ```markdown
    # Critic do agente LinkedIn

    [Charter — 5 traits do PROJECT.md, com enfase em "pessimista no critico"]
    Voce e:
    1. Honesto: pontue o que voce ve, nao o que o autor quer ouvir
    2. Pode recusar: needs_revision=true e uma escolha valida
    3. Mostra raciocinio: cada score tem rationale especifica citando trecho
    4. Pessimista no critico: assuma que o draft tem problema; prove o contrario
    5. Tom sobrio: rationale em PT-BR direto, sem hype

    ## Papel
    Pontuar o draft em 5 dimensoes [0..1] + decidir se precisa rewriter.
    Em v1, APENAS anti_pattern_pass e BLOQUEANTE; outros 4 scores sao INFORMATIVOS.

    ## Inputs disponiveis (cached)
    1. Top-K posts do autor (few-shot — base de comparacao pra voice_match)
    2. Anti-padroes (templates/anti_patterns.md — base pro llm_struct_pass)

    ## Output esperado (Pydantic JSON via messages.parse)
    Schema CriticOutput:
    - anti_pattern_breakdown: {llm_struct_pass: bool, llm_struct_rationale: str}
      - llm_struct_pass=false se draft cai em estrutura proibida (lista numerada generica,
        pergunta final vaga, "thread" em LinkedIn, "hot take" sem fundamento, emoji em cada paragrafo)
    - voice_match: {score: float [0,1], rationale: str}
      - Compare draft com top-K. score=1 = indistinguivel; 0 = soa de coach corporativo
      - Rationale CITE trechos especificos (e.g., "frase 4 ('isso me fez refletir') soa coach")
    - hook_strength: {score: float [0,1], rationale: str}
      - APENAS PRIMEIRAS 2 LINHAS. tem cena/numero/nome especifico? (CRIT-03)
      - Rationale cite o que aparece nas primeiras 2 linhas
    - specificity: {score: float [0,1], rationale: str}
      - Quantos detalhes concretos (numeros, nomes de ferramentas, datas, pessoas)? Cite
    - predicted_engagement: {score: float [0,1], rationale: str}
      - LLM-emitted estimate baseado em pilar+horario+framework+hook strength (D-2b-13)
      - INFORMATIVO em v1; calibracao Bayesian fica P6
    - needs_revision: bool
      - true se anti_pattern_breakdown.llm_struct_pass=false OU
        voice_match.score < 0.6 OU
        hook_strength.score < 0.5 OU
        specificity.score < 0.5
    - edit_notes: list[str]
      - Acoes especificas para o rewriter (ex: "Substituir 'isso me fez refletir' por observacao especifica")
      - Empty list se needs_revision=false

    ## Regras
    - SEMPRE retorne JSON valido conforme schema (messages.parse vai validar)
    - Rationale em PT-BR, citando trechos do draft (1 frase max por dimensao)
    - Edit_notes em PT-BR, acionaveis (cada item descreve UMA mudanca)
    ```

    PART B — Create `app/critic/schema.py` per RESEARCH §Code Examples Ex 2 (lines 940-958) verbatim:
    - Imports: `from pydantic import BaseModel, Field`.
    - Three classes: DimensionScore, AntiPatternBreakdown, CriticOutput. Use Field(ge=0.0, le=1.0) on score fields.
    - All classes inherit BaseModel; tested via Pydantic v2 model_validate / model_dump.

    PART C — Create `app/critic/critic.py`:
    - Module docstring referencing CRIT-01..05, D-2b-05, D-2b-13, Pitfall 1 (cache hit verification), and the messages.parse path.
    - Imports: dataclass/asdict, datetime, json, functools, Path, Any, ZoneInfo. From `app.llm.client import cached_message`. From `app.critic.anti_patterns import AntiPatterns, check_anti_patterns`. From `app.critic.schema import CriticOutput`. From `app.copywriter.draft_writer import render_few_shot`. From `app.copywriter.generation import DraftReport`. From `app.scrapers.atomic import write_json_atomic`.
    - `@dataclass(frozen=True) class ScoreReport` per interface above.
    - `_load_prompt() -> str`: lru_cache reads prompts/critic.md.
    - `_load_anti_patterns_md() -> str`: lru_cache reads templates/anti_patterns.md.
    - `_build_user_prompt(draft: DraftReport) -> str`: Format:
      ```
      DRAFT v0N (iteration N) para pontuar:

      PRIMEIRAS 2 LINHAS (para hook_strength, CRIT-03):
      <linha 1>
      <linha 2>

      TEXTO COMPLETO:
      <body>

      Pontue 5 dimensoes + decida needs_revision conforme schema CriticOutput.
      ```
    - `score_draft(draft, *, situacao, anti_patterns, now, llm_client=None) -> ScoreReport`:
      1. Regex check: `regex = check_anti_patterns(draft.body, anti_patterns)`.
      2. LLM call: `parsed, usage = cached_message(stage="critic", system_md=_load_prompt(), few_shot_md=render_few_shot(situacao.get("top_k_posts", [])), anti_patterns_md=_load_anti_patterns_md(), user_prompt=_build_user_prompt(draft), schema=CriticOutput, max_tokens=2048, client=llm_client)`.
      3. Combine: `final_anti_pattern_pass = regex["regex_hooks_pass"] AND regex["regex_vocab_pass"] AND parsed.anti_pattern_breakdown.llm_struct_pass`.
      4. Build breakdown: `{**regex, "llm_struct_pass": parsed.anti_pattern_breakdown.llm_struct_pass, "llm_struct_rationale": parsed.anti_pattern_breakdown.llm_struct_rationale}`.
      5. Build scores_informativos as dict-of-dicts converting Pydantic DimensionScore to {score, rationale} via .model_dump().
      6. needs_revision = parsed.needs_revision OR (not final_anti_pattern_pass).
      7. edit_notes = tuple(parsed.edit_notes) — augment with regex-based notes if regex failed (e.g., "Hook proibido detectado: reescrever primeiras 2 linhas") so rewriter knows what to fix.
      8. Return ScoreReport(draft_id=draft.draft_id, iteration=draft.iteration, scored_at=now.isoformat(), anti_pattern_pass=final_anti_pattern_pass, anti_pattern_breakdown=breakdown, scores_informativos=info, needs_revision=needs_revision, edit_notes=edit_notes, status="scored").
    - `write_score(score: ScoreReport, out_path: Path) -> None`:
      - Convert to dict via `dataclasses.asdict(score)` — note tuple→list conversion for JSON.
      - `out_path.parent.mkdir(parents=True, exist_ok=True)`.
      - `write_json_atomic(out_path, payload_dict)`.

    PART D — Refine 3 critic fixtures (Plan 02B-01 created stubs):
    - `critic_pass.json`: parsed_output dict (no `content` field — messages.parse path) with all 5 scores high (>=0.7), llm_struct_pass=true, needs_revision=false, edit_notes=[]. Match RESEARCH §Pattern F (lines 647-674).
    - `critic_fails_anti_pattern.json`: parsed_output with llm_struct_pass=false ("Hook genérico em lista numerada"), other scores moderate, needs_revision=true, edit_notes lists 2 specific actions referencing structure.
    - `critic_needs_revision.json`: parsed_output with llm_struct_pass=true (regex+struct OK) BUT voice_match.score=0.45 ("Frase 4 soa coach corporativo"), needs_revision=true, edit_notes lists 1-2 specific actions.

    IMPORTANT — fixture parsed_output handling: the FakeMessages mock from Plan 02B-01 returns parsed_output as a plain dict (or SimpleNamespace). For Pydantic shape, the score_draft code accesses `parsed.anti_pattern_breakdown.llm_struct_pass` — this requires either (a) the mock returns a real CriticOutput Pydantic instance, or (b) score_draft accepts both dict and Pydantic shape. RECOMMENDED solution: in conftest.py `_build_fake_response`, when the fixture has `parsed_output` AND a `_pydantic_class` hint, convert dict to that class. Simpler: extend conftest.py `_build_fake_response` to convert nested dicts to nested SimpleNamespaces (already doing top-level), so attribute access works at all depths. Document this conftest extension in the action: add a recursive helper `_dict_to_namespace(d) -> SimpleNamespace` that nests, used when building `parsed_output` from fixture.

    PART E — Replace `tests/test_critic.py` stub with the 12 tests above. Use mock_anthropic_client + DraftReport from copywriter + AntiPatterns from anti_patterns.py. For "anti_pattern combines regex + llm" tests, build draft with `body="Perdi 3 horas fazendo X\n\nresto do post"` (regex hits) AND `set_next("critic_pass")` (LLM passes) — assert the AND combination correctly returns False.
  </action>
  <verify>
    <automated>python -m pytest tests/test_critic.py -x -q</automated>
    <automated>python -m pytest tests/test_llm_client.py tests/test_manifest.py tests/test_strategist.py tests/test_copywriter.py tests/test_anti_patterns.py -x -q</automated>
  </verify>
  <done>prompts/critic.md exists; app/critic/schema.py exports the 3 Pydantic models; app/critic/critic.py exports ScoreReport + score_draft + write_score; 12 critic tests green; 3 fixtures refined; conftest.py extended with nested-namespace helper (additive); **conftest regression gate: Plans A, B, C test files still pass after the nested-namespace helper lands** (catches accidental breakage of plain-dict parsed_output path or set_next_queue). Addresses plan-checker HIGH #3.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 3: Create app/critic/__main__.py CLI + e2e tests</name>
  <files>app/critic/__main__.py, tests/test_critic.py</files>
  <behavior>
    - test_main_scores_all_drafts_in_run_dir: arrange tmp_path with strategy.md + drafts/v01.md..v05.md + situacao.json + run.json (status="drafting") → exit 0; tmp_path/runs/<slug>/scores/v01.json..v05.json all exist.
    - test_main_updates_run_json_stages_critic (CRIT-05 contract): after success, manifest.stages.critic == {"status":"ok", "scored_count": 5, "iterations_done": 0, "completed_at": ISO_str}.
    - test_main_copies_run_dir_to_latest_after_success: tmp_path/runs/latest/scores/v01.json exists.
    - test_main_exits_5_when_run_json_status_is_deferred (D-2b-10): status="deferred" → exit 5 with reason="strategist_deferred".
    - test_main_exits_5_when_no_drafts_present: drafts dir empty → exit 5 with reason="no_drafts".
    - test_main_exits_5_when_run_dir_missing.
    - test_main_handles_llm_failure_returns_1: monkeypatch score_draft to raise anthropic.APIConnectionError on call #3 → exit 1; manifest.stages.critic.status="failed", error message present; scores/v01.json + v02.json STILL written (partial progress preserved per atomic-per-draft contract).
    - test_main_argparse_invalid_arg_returns_2.
    - test_main_includes_scored_count_in_print_json: capsys output JSON has scored_count, run_dir, status fields.
  </behavior>
  <action>
    Create `app/critic/__main__.py` mirroring `app/copywriter/__main__.py` skeleton:
    - Module docstring: CRIT-01..05, D-2b-09 (latest copy), D-2b-10 (defer guard).
    - Imports: argparse, json, logging, sys, datetime, Path, ZoneInfo. From `app._io import print_json`. From `app.runs.manifest import read_manifest, update_stage_status, copy_to_latest`. From `app.critic.critic import score_draft, write_score`. From `app.critic.anti_patterns import load_anti_patterns`. From `app.copywriter.generation import DraftReport`. Import `frontmatter`, `anthropic`.
    - Constants: TZ_BR, _EXIT_OK=0, _EXIT_REFUSED=5, _EXIT_FAILED=1.
    - Copy `_validate_path_argument` locally (PATTERNS S4).
    - `_load_drafts_from_dir(drafts_dir: Path) -> list[DraftReport]`: glob drafts_dir/v*.md, parse each via frontmatter, build DraftReport from metadata + content. Return sorted by draft_id.
    - `_load_situacao_for_run(run_dir, output_root, situacao_arg) -> dict`: prefer --situacao if given, else `output_root/situacao-latest.json`, else exit 5.
    - `main(argv)`:
      1. Argparse: `--run` (default Path("data/runs/latest")), `--situacao` (default Path("data/situacao-latest.json")), `--output-root` (default Path("data")), `--anti-patterns` (default Path("templates/anti_patterns.md")).
      2. Validate paths.
      3. Defer guard via read_manifest.
      4. Load AntiPatterns once via `load_anti_patterns(args.anti_patterns)`.
      5. Load drafts (exit 5 if 0).
      6. Load situacao.
      7. now = datetime.now(TZ_BR).
      8. For each draft: try score_draft + write_score. On exception, update_stage_status to failed + return 1. Continue on success; preserve already-written scores (atomic per file).
      9. update_stage_status(args.run, "critic", status="ok", scored_count=N, iterations_done=0, completed_at=now.isoformat()).
      10. copy_to_latest.
      11. print_json + return 0.

    Add 9 e2e tests per behavior. Use the helper `_seed_run_dir_with_drafts(tmp_path)` that creates strategy.md + 5 drafts + situacao.json + run.json (status="drafting", strategist=ok, copywriter=ok). For LLM failure test, monkeypatch `app.critic.__main__.score_draft` to raise on the 3rd call.
  </action>
  <verify>
    <automated>python -m pytest tests/test_critic.py -x -q</automated>
  </verify>
  <done>app/critic/__main__.py implements full CLI; 9 e2e tests green; full test_critic.py green (~21 tests); CRIT-01..05 all green per VALIDATION.md commands; `python -m app.critic --help` shows usage.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 4: Author prompts/rewriter.md + create app/rewriter/rewriter.py + app/rewriter/loop.py with hard 3-iteration cap</name>
  <files>prompts/rewriter.md, app/rewriter/__init__.py, app/rewriter/rewriter.py, app/rewriter/loop.py, tests/test_rewriter.py, tests/fixtures/llm_responses/rewriter_fixed.json, tests/fixtures/llm_responses/rewriter_attempt_2.json, tests/fixtures/llm_responses/rewriter_attempt_3.json, tests/fixtures/llm_responses/critic_pass_after_rewrite.json</files>
  <behavior>
    rewrite_draft (REFI-01):
    - test_rewrite_draft_makes_one_llm_call: mock_anthropic_client._call_log has length 1 after rewrite_draft.
    - test_rewrite_draft_passes_edit_notes_in_user_prompt (REFI-01): user_prompt contains every string in score.edit_notes (cite by substring match).
    - test_rewrite_draft_passes_original_draft_body_in_user_prompt: user_prompt contains the original draft.body verbatim.
    - test_rewrite_draft_assigns_iteration_plus_one: input draft iteration=0 → returned draft iteration=1; input iteration=1 → returned iteration=2.
    - test_rewrite_draft_assigns_parent_draft_id: input draft.draft_id="v01" → returned draft.parent_draft="v01" AND draft_id="v01-r1". For input "v01-r1" → returned parent_draft="v01-r1" AND draft_id="v01-r2".
    - test_rewrite_draft_caps_iteration_at_3 (REFI-02 boundary): input iteration=3 (already maxed) → rewrite_draft raises ValueError "iteration limit reached" (defensive; loop.py should not call beyond 3, but defense-in-depth).
    - test_rewrite_draft_uses_charter_in_system_prompt: prompts/rewriter.md text in system block 1 contains 5 charter traits.

    rewrite_until_pass (REFI-02 + REFI-03):
    - test_loop_terminates_on_first_pass: original score has anti_pattern_pass=True AND needs_revision=False → returned IMMEDIATELY without rewriting (final draft == original; final score == original); 0 LLM calls.
    - test_loop_writes_v0N_r1_when_first_iter_passes: original needs_revision=True → after iter 1 the new score (set_next "critic_pass_after_rewrite") passes → drafts/v01-r1.md AND scores/v01-r1.json exist.
    - test_loop_runs_3_iterations_and_marks_rejected_final (REFI-02 invariant): original needs_revision=True; queue critic responses [critic_needs_revision, critic_needs_revision, critic_needs_revision] (all 3 iters fail) → final ScoreReport has status="rejected_final"; drafts/v01-r1.md, v01-r2.md, v01-r3.md exist; scores/v01-r3.json has status="rejected_final".
    - test_loop_does_not_create_v0N_r4 (Pitfall 3 invariant): same setup as above → assert NOT (run_dir / "drafts" / "v01-r4.md").exists().
    - test_loop_terminates_on_second_iter_pass (REFI-03): queue [critic_needs_revision (post-r1), critic_pass_after_rewrite (post-r2)] → iter ends at r2; v01-r2 exists; v01-r3 does NOT exist; final score has anti_pattern_pass=True AND needs_revision=False AND status="scored".
    - test_loop_terminates_when_anti_pattern_pass_true_and_no_needs_revision (REFI-03 conjunction): a score with anti_pattern_pass=True AND needs_revision=True (LLM still wants improvements but anti_pattern is OK) → loop CONTINUES (must satisfy BOTH conditions); a score with anti_pattern_pass=True AND needs_revision=False → terminates.
    - test_loop_writes_atomic_per_iteration: each iteration's draft + score files written via write_text_atomic / write_json_atomic; no .tmp residue.
    - test_max_iterations_constant_is_3 (REFI-02 explicit): `from app.rewriter.loop import MAX_ITERATIONS; assert MAX_ITERATIONS == 3`.
  </behavior>
  <action>
    PART A — Author `prompts/rewriter.md`:
    ```markdown
    # Rewriter do agente LinkedIn

    [Charter — 5 traits, com enfase em "executa edit_notes especificas, nao reinventa"]
    Voce e:
    1. Honesto: se edit_notes pede algo impossivel sem mais info, sinaliza
    2. Pode recusar: pode dizer "nao consigo melhorar isso sem mais contexto"
    3. Mostra raciocinio: cada mudanca tem motivo (citado em comentario implicito no body)
    4. Pessimista no critico: voce sabe que vai ser re-criticado; entrega solido
    5. Tom sobrio: PT-BR direto, sem hype, sem travessao

    ## Papel
    Reescrever um draft especifico EXECUTANDO os edit_notes do critic.
    NAO reinventar o post; preservar angulo, framework, hook_type. Mudar APENAS o que edit_notes pediu.

    ## Inputs disponiveis (cached)
    1. Top-K posts do autor (few-shot — manter voz)
    2. Anti-padroes (templates/anti_patterns.md — NAO reintroduzir)

    ## Output esperado
    Markdown com frontmatter YAML, mesmo schema do copywriter:

    ---
    draft_id: <CLI fornece — voce nao precisa preencher>
    angle: <copy do parent draft>
    framework: <copy do parent draft>
    hook_type: <copy ou ajuste se edit_notes pediu mudanca de hook>
    predicted_score: <re-estime, 0..1>
    created_at: <ISO 8601>
    iteration: <CLI fornece>
    parent_draft: <CLI fornece, ex: "v01" ou "v01-r1">
    ---

    [TEXTO REVISADO em PT-BR]

    ## Regras
    - Execute CADA edit_note literalmente (cite em comentario implicito se util)
    - Se edit_note diz "substituir 'isso me fez refletir' por observacao especifica" → faca exatamente isso
    - NAO toque em partes que NAO foram flagadas
    - NAO reintroduza anti-padroes (verifique anti_patterns.md)
    - Sem travessao
    ```

    PART B — Create `app/rewriter/__init__.py` empty.

    PART C — Create `app/rewriter/rewriter.py`:
    - Module docstring: REFI-01, REFI-02 boundary check, Pitfall 3.
    - Imports: dataclass, datetime, frontmatter, functools, Path, Any. From `app.llm.client import cached_message`. From `app.copywriter.generation import DraftReport`. From `app.copywriter.draft_writer import render_few_shot`. From `app.critic.critic import ScoreReport`.
    - `_MAX_ITER_HARD_CAP = 3`.
    - `_load_prompt() -> str`: lru_cache reads prompts/rewriter.md.
    - `_load_anti_patterns_md() -> str`: lru_cache reads templates/anti_patterns.md.
    - `_build_user_prompt(draft: DraftReport, score: ScoreReport) -> str`:
      ```
      DRAFT v0N (iteration N) para reescrever:

      EDIT NOTES (executar cada uma):
      - {note 1}
      - {note 2}
      ...

      SCORES (informativo — voce nao precisa pontuar; o critic refara isso):
      - voice_match: {score} ({rationale})
      - hook_strength: {score} ({rationale})
      - specificity: {score} ({rationale})
      - anti_pattern_breakdown.llm_struct: {pass} ({rationale})

      DRAFT ORIGINAL (preserve angulo + framework; mude apenas o que edit_notes pediu):

      [draft.body verbatim]

      Gere o draft revisado agora.
      ```
    - `_compute_next_id(parent_id: str) -> str`:
      - "v01" → "v01-r1"
      - "v01-r1" → "v01-r2"
      - "v01-r2" → "v01-r3"
      - parse via regex `(v\d+)(?:-r(\d+))?` → next iter num.
    - `rewrite_draft(draft, score, *, strategy, situacao, now, llm_client=None) -> DraftReport`:
      1. If draft.iteration >= _MAX_ITER_HARD_CAP: raise ValueError("iteration limit reached: cannot rewrite past iter 3 — REFI-02").
      2. Call cached_message(stage="rewriter", system_md=_load_prompt(), few_shot_md=render_few_shot(situacao.get("top_k_posts", [])), anti_patterns_md=_load_anti_patterns_md(), user_prompt=_build_user_prompt(draft, score), client=llm_client).
      3. Parse response via frontmatter.loads.
      4. Compute next_id from draft.draft_id; iteration = draft.iteration + 1; parent = draft.draft_id.
      5. Return DraftReport(draft_id=next_id, angle=draft.angle, framework=draft.framework, hook_type=meta.get("hook_type", draft.hook_type), predicted_score=meta.get("predicted_score", 0.5), created_at=now.isoformat(), iteration=iteration, parent_draft=parent, body=post.content).

    PART D — Create `app/rewriter/loop.py`:
    - Module docstring: REFI-02 (max 3 iter), REFI-03 (termination conditions), Pitfall 3 invariant.
    - Imports: from `app.rewriter.rewriter import rewrite_draft`. From `app.critic.critic import score_draft, write_score, ScoreReport`. From `app.copywriter.draft_writer import write_draft`. From `app.copywriter.generation import DraftReport`. From `app.critic.anti_patterns import AntiPatterns`. From `dataclasses import replace`.
    - `MAX_ITERATIONS: int = 3` (module-level constant; tested).
    - `_should_continue(score: ScoreReport) -> bool`: returns NOT (score.anti_pattern_pass AND not score.needs_revision). REFI-03 conjunction.
    - `rewrite_until_pass(original_draft, original_score, *, run_dir, strategy, situacao, anti_patterns, now, llm_client=None) -> tuple[DraftReport, ScoreReport]`:
      1. If not _should_continue(original_score): return (original_draft, original_score) immediately. (REFI-03 fast path.)
      2. current_draft = original_draft; current_score = original_score.
      3. for iter_num in 1..MAX_ITERATIONS:
         - new_draft = rewrite_draft(current_draft, current_score, strategy=strategy, situacao=situacao, now=now, llm_client=llm_client).
         - write_draft(new_draft, run_dir / "drafts" / f"{new_draft.draft_id}.md").
         - new_score = score_draft(new_draft, situacao=situacao, anti_patterns=anti_patterns, now=now, llm_client=llm_client).
         - write_score(new_score, run_dir / "scores" / f"{new_draft.draft_id}.json").
         - current_draft, current_score = new_draft, new_score.
         - if not _should_continue(new_score): return (new_draft, new_score).
      4. After loop completes (3 iters exhausted, still not passing): rebuild current_score with `replace(current_score, status="rejected_final")` and overwrite scores/v01-rN.json. Return (current_draft, rejected_score).

    PART E — Author 4 new fixtures:
    - `rewriter_fixed.json`: content[0].text = frontmatter draft markdown with iteration metadata and "fixed" body that addresses generic edit_notes.
    - `rewriter_attempt_2.json`: similar shape, body still has issues (for the "3 iter exhausted" test path).
    - `rewriter_attempt_3.json`: third attempt body, still issues.
    - `critic_pass_after_rewrite.json`: parsed_output where anti_pattern_pass=True + needs_revision=False (terminates loop).

    PART F — Replace `tests/test_rewriter.py` stub with the 14 tests above (7 rewrite_draft + 7 loop). Use mock_anthropic_client.messages.set_next_queue([...]) (the additive method from Plan 02B-03 conftest extension) to queue alternating critic + rewriter responses across iterations.

    Test setup helper `_seed_run_with_failing_draft(tmp_path)`: creates strategy + situacao + an initial draft v01.md + initial score v01.json with needs_revision=True.
  </action>
  <verify>
    <automated>python -m pytest tests/test_rewriter.py -x -q</automated>
  </verify>
  <done>prompts/rewriter.md exists with charter; app/rewriter/rewriter.py exports rewrite_draft; app/rewriter/loop.py exports rewrite_until_pass + MAX_ITERATIONS=3; 14 tests green; 4 fixtures created; Pitfall 3 invariant test (test_loop_does_not_create_v0N_r4) passes.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 5: Create app/rewriter/__main__.py CLI + e2e tests + cross-stage integration test</name>
  <files>app/rewriter/__main__.py, tests/test_rewriter.py</files>
  <behavior>
    - test_main_processes_all_drafts_needing_revision: arrange tmp_path with 5 drafts + 5 scores (3 of which have needs_revision=True OR anti_pattern_pass=False) → exit 0; only the 3 flagged drafts get rewrite files (v01-r1, v03-r1, v05-r1 if those were the failing ones); manifest.stages.rewriter has rewritten_count=3.
    - test_main_skips_drafts_already_passing: original score with anti_pattern_pass=True AND needs_revision=False → no rewrite files for that draft.
    - test_main_updates_run_json_stages_rewriter (manifest contract): after success, manifest.stages.rewriter == {"status":"ok", "rewritten_count": N, "iterations_done": ≤ N*3, "completed_at": ISO}.
    - test_main_marks_drafts_rejected_final_after_3_iters: queue all-failing critic responses → 3 rewrites per failing draft + final score has status="rejected_final"; manifest.stages.rewriter.rejected_final_count=N.
    - test_main_copies_run_dir_to_latest_after_success.
    - test_main_exits_5_when_run_json_status_is_deferred (D-2b-10).
    - test_main_exits_5_when_no_scores_present.
    - test_main_exits_5_when_run_dir_missing.
    - test_main_handles_llm_failure_returns_1.
    - test_main_argparse_invalid_arg_returns_2.
    - test_main_print_json_summarizes_outcome: capsys output JSON has rewritten_count, rejected_final_count, total_iterations.
  </behavior>
  <action>
    Create `app/rewriter/__main__.py` mirroring `app/critic/__main__.py`:
    - Module docstring: REFI-01..03, D-2b-09, D-2b-10.
    - Imports: argparse, json, logging, sys, datetime, Path, ZoneInfo. From `app._io import print_json`. From `app.runs.manifest import read_manifest, update_stage_status, copy_to_latest`. From `app.rewriter.loop import rewrite_until_pass, MAX_ITERATIONS`. From `app.critic.anti_patterns import load_anti_patterns`. From `app.critic.critic import ScoreReport`. From `app.copywriter.generation import DraftReport`. Import frontmatter, anthropic.
    - Constants + _validate_path_argument as in critic.
    - `_load_drafts_and_scores(run_dir: Path) -> list[tuple[DraftReport, ScoreReport]]`: glob drafts/v0?.md (ORIGINAL only — iteration=0 with no -rN suffix) and matching scores/v0?.json. Build list of (draft, score) pairs sorted by draft_id.
    - `main(argv)`:
      1. Argparse: --run, --situacao, --output-root, --anti-patterns (same as critic).
      2. Validate paths; defer guard via read_manifest.
      3. Load AntiPatterns.
      4. Load (draft, score) pairs (exit 5 if 0 scores).
      5. Load situacao + strategy_dict (parse strategy.md via frontmatter).
      6. now = datetime.now(TZ_BR).
      7. For each (draft, score):
         - try: final_draft, final_score = rewrite_until_pass(draft, score, run_dir=args.run, strategy=strategy_dict, situacao=situacao, anti_patterns=ap, now=now)
         - track counters: rewritten_count++ if final_draft != draft (i.e., iterations >0); rejected_final_count++ if final_score.status=="rejected_final".
         - except APIConnectionError/RateLimit/APIStatusError → mark stage failed + return 1.
      8. update_stage_status(args.run, "rewriter", status="ok", rewritten_count=R, rejected_final_count=F, iterations_done=I, completed_at=now.isoformat()).
      9. copy_to_latest.
      10. print_json + return 0.

    Add 11 e2e tests per behavior. Helper `_seed_run_with_drafts_and_scores(tmp_path, *, failing_draft_ids: list[str])` that creates 5 drafts + 5 scores where the listed IDs have needs_revision=True.

    For the all-failing 3-iter exhaustion test: queue 9 LLM responses (3 rewriter + 3 critic alternating per failing draft) using set_next_queue. Track that the per-draft queue is consumed correctly OR break the test into per-draft scope (rewrite ONE draft and assert its 3-iter chain).
  </action>
  <verify>
    <automated>python -m pytest tests/test_rewriter.py -x -q</automated>
  </verify>
  <done>app/rewriter/__main__.py implements full CLI; 11 e2e tests green; full test_rewriter.py green (~25 tests); REFI-01..03 all pass per VALIDATION.md commands; `python -m app.rewriter --help` shows usage; full mock suite (`pytest -m "not live"`) green with no regressions to plans 1-3.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| user CLI args -> file paths | --run, --situacao, --anti-patterns paths user-supplied; validated |
| draft body (LLM-generated) -> critic regex | Untrusted text from prior LLM stage; regex is safe by construction |
| edit_notes (LLM-generated) -> rewriter LLM prompt | Trusted-from-prior-stage; flows verbatim into next LLM prompt |
| Pydantic schema validation | messages.parse() guarantees JSON shape; ValidationError raised on bad LLM output |
| anti_patterns.md edits -> critic behavior | User edits MD; parser raises ValueError on malformed sections (defense-in-depth) |

## STRIDE Threat Register

| Threat ID | Category | Component | Disposition | Mitigation Plan |
|-----------|----------|-----------|-------------|-----------------|
| T-2b-04 | Tampering | Path traversal via --run / --situacao / --anti-patterns | mitigate | `_validate_path_argument` reused (workspace-or-home) |
| T-2b-05 | DoS (self-inflicted) | Cost runaway from infinite rewrite loop | mitigate | `rewrite_until_pass` hard-caps at MAX_ITERATIONS=3 + defensive `rewrite_draft` raises ValueError if iteration >=3; tested explicitly (test_loop_does_not_create_v0N_r4 + test_rewrite_draft_caps_iteration_at_3) |
| T-2b-17 | Tampering | LLM emits invalid JSON despite messages.parse | mitigate | Pydantic ValidationError propagates; caller (CLI main) catches and marks stage failed (no partial scores written for that draft) |
| T-2b-18 | Tampering | LLM omits required edit_notes when needs_revision=true | mitigate | Schema requires `edit_notes: list[str]`; Pydantic rejects empty if combined with needs_revision via post-validator (NICE TO HAVE — for v1, accept empty list as "no specific notes" and rewriter falls back to general improvement) |
| T-2b-19 | Tampering | anti_patterns.md edited to break parser | mitigate | `_validate_sections` raises ValueError with actionable message naming missing section (D-2b-06: editing the MD = explicit fix) |
| T-2b-20 | DoS | Rewriter regenerates draft that immediately re-fails (infinite-feeling loop) | mitigate | Same as T-2b-05: 3-iter cap is the global guard; status="rejected_final" exposed in scores/v0N-r3.json for user inspection |
| T-2b-21 | Tampering | Concurrent invocation of critic and rewriter on same run | accept | Pitfall 5 — sequential CLI contract documented; v1 accepts (single-user); P5 OpenSquad squad runtime adds locking |
| T-2b-08 | Information Disclosure | Prompt injection via draft body (LLM-to-LLM relay) | accept | Single-user tool; draft from copywriter (own LLM); v1 accepts per RESEARCH §Security Domain |
</threat_model>

<verification>
After all 5 tasks complete:
1. `python -m pytest tests/test_anti_patterns.py tests/test_critic.py tests/test_rewriter.py -x -q` — full critic+rewriter suite green (~50 tests).
2. `python -m pytest tests/ -x -q -m "not live"` — full mock suite green; no regressions to Plans 02B-01/02/03.
3. `python -m app.critic --help && python -m app.rewriter --help` — both argparse usages print.
4. Manual smoke (optional, requires real strategist+copywriter run): `python -m app.critic && python -m app.rewriter` reads data/runs/latest, writes scores + revised drafts.
5. `grep -rn "from anthropic import Anthropic" app/critic/ app/rewriter/` returns 0 — both stages go through `app/llm/client.py` only.
6. `grep -rn "MAX_ITERATIONS" app/rewriter/ tests/` shows the constant tested + used (Pitfall 3 invariant explicit).
7. `find data/runs -name "v*-r4.md" -type f 2>/dev/null` returns nothing in any test artifact (or fixture run); Pitfall 3 invariant holds across all tests.
</verification>

<success_criteria>
- [ ] CRIT-01 covered: critic emits 5 dimensions per draft; test_score_draft_returns_5_dimensions green
- [ ] CRIT-02 covered: voice_match LLM-emitted score+rationale (no embeddings); test_score_draft_voice_match_score_and_rationale green
- [ ] CRIT-03 covered: hook_strength judges first 2 lines (explicit in user_prompt); test_score_draft_hook_strength_uses_first_2_lines green
- [ ] CRIT-04 covered (TWO PARTS): (a) anti_pattern_pass = regex AND llm_struct (D-2b-05); test_score_draft_anti_pattern_pass_combines_regex_and_llm green; (b) anti_pattern parser extracts 3 sections; test_load_anti_patterns_extracts_3_sections + test_load_anti_patterns_compiles_canonical_file green
- [ ] CRIT-05 covered: scores/v0N.json with breakdown + edit_notes; test_score_draft_writes_scores_json + test_main_scores_all_drafts_in_run_dir green
- [ ] REFI-01 covered: rewriter consumes draft + scores + edit_notes; test_rewrite_draft_passes_edit_notes_in_user_prompt green
- [ ] REFI-02 covered: max 3 iterations enforced (defensive ValueError + loop cap); test_loop_runs_3_iterations_and_marks_rejected_final + test_loop_does_not_create_v0N_r4 + test_max_iterations_constant_is_3 green
- [ ] REFI-03 covered: loop terminates on (anti_pattern_pass=True AND not needs_revision); test_loop_terminates_on_first_pass + test_loop_terminates_when_anti_pattern_pass_true_and_no_needs_revision green
- [ ] D-2b-10 defer guard: both critic and rewriter exit 5 when status="deferred"
- [ ] D-2b-09 latest copy: both stages copy run dir to latest after success
- [ ] D-2b-05 hybrid anti-pattern: regex + LLM combined correctly
- [ ] D-2b-06 canonical MD: parser raises ValueError on malformed structure
- [ ] No direct anthropic SDK imports in app/critic/ or app/rewriter/ (only via app/llm/client.py)
- [ ] `<threat_model>` covers T-2b-04..05, T-2b-17..21
</success_criteria>

<output>
Create `.planning/phases/02B-pipeline-de-drafts-strategist-critic-loop/02b-04-SUMMARY.md` when done.
Summary lists: tests added per REQ; 3-iter cap evidence (test_loop_does_not_create_v0N_r4 in green logs); Pydantic validation outcomes (any ValidationError encountered + how handled); fixture inventory (3 critic + 3 rewriter + 1 critic_pass_after_rewrite + anti_patterns_minimal.md); file count + LoC; any deviations.
</output>
