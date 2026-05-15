---
phase: 02a
plan: 03
type: execute
wave: 1
depends_on: ["02a-01"]
files_modified:
  - app/analyst/pillars.py
  - app/analyst/refusal.py
autonomous: true
requirements: [RZON-04]
tags: [analyst, pillar-classification, db-stale-detection, yaml-config, parallel-wave-1, regex-classify]

must_haves:
  truths:
    - "load_pilares carrega references/pilares.yaml via yaml.safe_load e normaliza keywords (lowercase + unidecode)"
    - "classify_text retorna nome do pilar para texto com 1 match dominante; retorna 'unknown' para 0 matches ou empate"
    - "Tie-break determinístico (sorted): pilares com mesmo score caem em 'unknown' (Pitfall 5)"
    - "Texto acentuado e keyword nao-acentuada matcham (Pitfall 6) — ambos lados normalizados"
    - "backfill_themes UPDATE apenas posts com theme IS NULL (D-2a-02 preservation guard)"
    - "check_db_state retorna ('db_empty', ...) ANTES de checar stale (Pitfall 8 — MAX em empty seria NULL)"
    - "check_db_state retorna ('db_stale', ...) quando MAX(scraped_at) > 7d (D-2a-04 strict)"
    - "Boundary 7d exato: 7 dias retorna 'ok'; 8 dias retorna 'db_stale'"
  artifacts:
    - path: "app/analyst/pillars.py"
      provides: "load_pilares (yaml.safe_load + schema validation) + classify_text (regex + tie-break) + backfill_themes (executemany UPDATE WHERE theme IS NULL)"
      min_lines: 60
      exports: ["load_pilares", "classify_text", "backfill_themes"]
    - path: "app/analyst/refusal.py"
      provides: "check_db_state(db_path) -> tuple[str, dict] — two-tier check (empty then stale via julianday)"
      min_lines: 30
      exports: ["check_db_state"]
  key_links:
    - from: "app/analyst/pillars.py"
      to: "app/repo.py"
      via: "import _connect (NUNCA novo sqlite3.connect)"
      pattern: "from app.repo import _connect"
    - from: "app/analyst/pillars.py"
      to: "unidecode + yaml"
      via: "carregar YAML safe + normalizar keywords no load (Pitfall 6)"
      pattern: "yaml.safe_load|unidecode"
    - from: "app/analyst/refusal.py"
      to: "SQLite julianday()"
      via: "date arithmetic em SQL (Pitfall 8 — evita parse Z-suffix em Python)"
      pattern: "julianday\\('now'\\) - julianday"
    - from: "app/analyst/pillars.py:backfill_themes"
      to: "posts.theme column (schema.sql)"
      via: "UPDATE WHERE theme IS NULL (D-2a-02 preservation)"
      pattern: "UPDATE posts SET theme.*WHERE.*theme IS NULL"
---

<objective>
Wave 1 paralelo (2 de 2): implementa os 2 modulos DB-BACKED do analyst — pillar classification + persistencia (D-2a-01, D-2a-02, D-2a-03) e refusal detection (RZON-04 + D-2a-04, D-2a-05).

Purpose: Estes modulos sao os "writers" e "probes" do analyst. pillars classifica posts via regex e UPDATE `posts.theme` onde NULL (preserva tags manuais). refusal probe o DB pra decidir refusal antes de qualquer trabalho.

Output: 2 arquivos novos em `app/analyst/`. ~90 linhas total. Cobertura: tie-break determinístico (Pitfall 5), accent match em ambos lados (Pitfall 6), preservation guard (D-2a-02), two-tier refusal (Pitfall 8), boundary 7d/8d.

Paralelo a: Plan 02a-02 (window + themes + stopwords — pure functions). Zero file overlap.
</objective>

<execution_context>
@$HOME/.claude/get-shit-done/workflows/execute-plan.md
@$HOME/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/PROJECT.md
@.planning/ROADMAP.md
@.planning/STATE.md
@.planning/phases/02A-estado-situacional-analyst/02A-CONTEXT.md
@.planning/phases/02A-estado-situacional-analyst/02A-RESEARCH.md
@.planning/phases/02A-estado-situacional-analyst/02A-PATTERNS.md
@app/repo.py
@app/db/schema.sql
@references/pilares.yaml

<interfaces>
Wave 0 (Plan 02a-01) ja criou stubs de teste:
- tests/analyst/test_pillars.py (~7 tests: load, classify, tie-break, accents, backfill preservation)
- tests/analyst/test_refusal.py (~5 tests: empty, stale 8d, ok 7d boundary, missing file)

Interfaces que ESTE plan cria (consumidas por Wave 2 Plan 04 report.py + Wave 3 Plan 05 __main__.py):

```python
# app/analyst/pillars.py
from pathlib import Path
import sqlite3

def load_pilares(yaml_path: Path) -> dict[str, dict]:
    """Carrega YAML, normaliza keywords (lowercase + unidecode).
    Returns: {pilar_name: {'ideal_percent': int, 'keywords': list[str]}}
    Raises: FileNotFoundError, ValueError (schema invalido)."""

def classify_text(text: str, pilares: dict[str, dict]) -> str:
    """Returns pilar name (e.g., 'automacao') OR 'unknown' (no match or tie).
    Deterministic via sorted tie-break (Pitfall 5)."""

def backfill_themes(conn: sqlite3.Connection, pilares: dict[str, dict]) -> int:
    """UPDATE posts SET theme = classify(text) WHERE theme IS NULL.
    Returns number of posts updated. Caller commits conn."""
```

```python
# app/analyst/refusal.py
from pathlib import Path

def check_db_state(db_path: Path) -> tuple[str, dict]:
    """Two-tier check (Pitfall 8 — empty first):
    - DB nao existe: FileNotFoundError
    - count(posts) == 0: ('db_empty', {'days_since_last_scrape': None})
    - MAX(scraped_at) > 7d: ('db_stale', {'days_since_last_scrape': N})
    - otherwise: ('ok', {'days_since_last_scrape': N})"""
```

Existing code reference (DO NOT modify):
- app/repo.py:24-32: `_connect(db_path)` — use exatamente esta funcao (FileNotFoundError + foreign_keys + row_factory ja setados)
- app/repo.py:139-183: `record_metric_snapshot` — pattern de try/finally + conn.commit + conn.close
- app/db/schema.sql:9-19: tabela `posts` tem `theme TEXT` (nullable, sem FK) e `scraped_at TEXT NOT NULL`
- references/pilares.yaml: shape source-of-truth (criado em Plan 02a-01)
</interfaces>
</context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: app/analyst/pillars.py — load + classify + backfill (D-2a-01, 02, 03 + Pitfalls 4, 5, 6)</name>
  <files>app/analyst/pillars.py</files>
  <read_first>
    - .planning/phases/02A-estado-situacional-analyst/02A-RESEARCH.md (Pattern A linhas 564-617 — implementacao canonica)
    - .planning/phases/02A-estado-situacional-analyst/02A-RESEARCH.md (Pitfall 5 tie-break + Pitfall 6 accent match)
    - .planning/phases/02A-estado-situacional-analyst/02A-CONTEXT.md (D-2a-01 ambiguos -> unknown, D-2a-02 backfill apenas NULL, D-2a-03 yaml shape)
    - .planning/phases/02A-estado-situacional-analyst/02A-RESEARCH.md (Security Domain linhas 891-898 — schema validation YAML)
    - app/repo.py linhas 1-32 (module docstring + _connect pattern)
    - app/repo.py linhas 139-183 (record_metric_snapshot — try/finally + commit pattern)
    - tests/analyst/test_pillars.py (criado em Plan 02a-01 — contrato)
    - references/pilares.yaml (criado em Plan 02a-01 — shape esperado)
  </read_first>
  <behavior>
    - Test 1 (test_load_pilares_returns_normalized_keywords): YAML com "automação" como keyword carrega como "automacao" (lowercased + unidecoded)
    - Test 2 (test_classify_text_matches_keyword): texto "Python e n8n" classifica em "automacao"
    - Test 3 (test_classify_text_no_match_returns_unknown): texto generico retorna "unknown"
    - Test 4 (test_tie_returns_unknown — Pitfall 5): texto "python sql" (1 match cada pilar) retorna "unknown" (empate)
    - Test 5 (test_classify_accented_text_matches_unaccented_keyword — Pitfall 6): "Automação com Python" classifica em "automacao"
    - Test 6 (test_backfill_themes_updates_null_only — D-2a-02): backfill nao toca posts com theme=='manual_tag'
    - Test 7 (test_backfill_returns_count_of_updates): retorna int (numero de updates)
    - Schema validation: YAML sem chave 'pilares' raise ValueError com msg clara
    - Schema validation: pilar sem 'keywords' raise ValueError com nome do pilar
  </behavior>
  <action>
    Cria `app/analyst/pillars.py` seguindo Pattern A linha 564 do RESEARCH:

    Estrutura:
    1. Docstring pt-BR (multiline): `"""Pillar classification — regex em keywords (D-2a-01) + backfill theme NULL (D-2a-02). Keywords carregadas de references/pilares.yaml (D-2a-03). Pitfall 5 tie-break determinístico. Pitfall 6 accent normalization em ambos os lados."""`
    2. `from __future__ import annotations`
    3. Imports:
       ```
       import re
       import sqlite3
       from pathlib import Path
       from typing import Any

       import yaml
       from unidecode import unidecode
       ```
    4. Funcao privada `_validate_pilares_schema(raw: Any) -> None`:
       - Docstring: `"""Valida shape do YAML carregado. Raises ValueError com mensagem actionable."""`
       - Implementacao (Security Domain linhas 891-898):
         - Se `not isinstance(raw, dict) or "pilares" not in raw`: raise ValueError("pilares.yaml: chave top-level 'pilares' ausente")
         - Para cada `(pilar_name, cfg)` em `raw["pilares"].items()`:
           - Se `not isinstance(cfg, dict)`: raise ValueError(f"pilar {pilar_name}: cfg precisa ser dict")
           - Se `"ideal_percent" not in cfg`: raise ValueError(f"pilar {pilar_name}: 'ideal_percent' ausente")
           - Se `"keywords" not in cfg`: raise ValueError(f"pilar {pilar_name}: 'keywords' ausente")
           - Se `not isinstance(cfg["keywords"], list)`: raise ValueError(f"pilar {pilar_name}: 'keywords' precisa ser lista")
           - Se `not isinstance(cfg["ideal_percent"], (int, float))`: raise ValueError(f"pilar {pilar_name}: 'ideal_percent' precisa ser numero")

    5. Funcao `load_pilares(yaml_path: Path) -> dict[str, dict]`:
       - Docstring: `"""Carrega references/pilares.yaml via yaml.safe_load. Normaliza keywords: lowercase + unidecode (Pitfall 6 — match consistente). Returns dict shape: {pilar_name: {'ideal_percent': int, 'keywords': list[str_normalized]}}. Raises FileNotFoundError, ValueError."""`
       - Implementacao:
         - Le YAML: `raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))` (SEMPRE safe_load — T-2a-01 mitigation; nunca yaml.load)
         - Valida: `_validate_pilares_schema(raw)`
         - Retorna dict normalizado:
           ```
           return {
               name: {
                   "ideal_percent": cfg["ideal_percent"],
                   "keywords": [unidecode(k.lower()) for k in cfg["keywords"]],
               }
               for name, cfg in raw["pilares"].items()
           }
           ```

    6. Funcao `classify_text(text: str, pilares: dict[str, dict]) -> str`:
       - Docstring: `"""Returns pilar name OR 'unknown'. Deterministic via sorted tie-break (Pitfall 5). Accent-insensitive match (Pitfall 6 — text normalizado igual aos keywords)."""`
       - Implementacao (Pitfall 5 + Pitfall 6 explicit):
         ```
         text_norm = unidecode(text.lower())
         scores: dict[str, int] = {}
         for pilar, cfg in pilares.items():
             score = sum(
                 1 for kw in cfg["keywords"]
                 if re.search(rf"\b{re.escape(kw)}\b", text_norm)
             )
             if score > 0:
                 scores[pilar] = score
         if not scores:
             return "unknown"
         ranked = sorted(scores.items(), key=lambda x: (-x[1], x[0]))
         # Tie-break: se top 2 tem mesmo score, retorna unknown (D-2a-01 strict)
         if len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
             return "unknown"
         return ranked[0][0]
         ```
       - Inline comment apos sorted: `# Order: score desc, then name asc (tie-break deterministico, Pitfall 5)`

    7. Funcao `backfill_themes(conn: sqlite3.Connection, pilares: dict[str, dict]) -> int`:
       - Docstring: `"""Classifica posts onde theme IS NULL e UPDATE (D-2a-02 preservation guard). Returns count atualizado. Caller commit conn (consistency com app.repo pattern). Single executemany — evita N+1 (RESEARCH Pattern A)."""`
       - Implementacao:
         ```
         rows = conn.execute(
             "SELECT post_id, text FROM posts WHERE theme IS NULL"
         ).fetchall()
         if not rows:
             return 0
         updates = [(classify_text(r["text"], pilares), r["post_id"]) for r in rows]
         conn.executemany(
             "UPDATE posts SET theme = ? WHERE post_id = ? AND theme IS NULL",
             updates,
         )
         conn.commit()
         return len(updates)
         ```
       - Note: `WHERE theme IS NULL` REDUNDANTE (ja filtramos no SELECT) mas e defense-in-depth (D-2a-02): se outro processo fizer UPDATE entre SELECT e executemany, ainda nao sobrescreve. Comment inline: `# Defense-in-depth: WHERE theme IS NULL preserva tags manuais mesmo se race condition`

    Boundary D-04: zero import de playwright. Import de `sqlite3` permitido (DB ops). NAO importa `app.repo._connect` aqui porque `backfill_themes` recebe `conn` ja aberta (caller passa) — mais testavel + reusable. Plan 04 (report.py) sera o caller que abre `_connect`.

    Boundary CLAUDE.md: PT-BR sem travessao em docstrings/comments.
  </action>
  <verify>
    <automated>python -m pytest tests/analyst/test_pillars.py -x -q</automated>
  </verify>
  <acceptance_criteria>
    - File `app/analyst/pillars.py` existe
    - Modulo importavel: `python -c "from app.analyst.pillars import load_pilares, classify_text, backfill_themes; print('OK')"` imprime "OK"
    - load_pilares normaliza accents: `python -c "from app.analyst.pillars import load_pilares; from pathlib import Path; r = load_pilares(Path('references/pilares.yaml')); assert all(k == k.lower() and k.isascii() for kws in [r[p]['keywords'] for p in r] for k in kws); print('OK')"` imprime "OK"
    - load_pilares retorna 4 pilares: `python -c "from app.analyst.pillars import load_pilares; from pathlib import Path; r = load_pilares(Path('references/pilares.yaml')); assert set(r.keys()) == {'automacao','bi_dados','carreira','tendencias'}; print('OK')"` imprime "OK"
    - classify_text deterministico em tie: `python -c "from app.analyst.pillars import load_pilares, classify_text; from pathlib import Path; p = load_pilares(Path('tests/fixtures/pilares_sample.yaml')); assert classify_text('python sql', p) == 'unknown'; print('OK')"` imprime "OK" (1 match em automacao, 1 em bi_dados -> tie -> unknown — Pitfall 5)
    - classify_text accent insensitive: `python -c "from app.analyst.pillars import load_pilares, classify_text; from pathlib import Path; p = load_pilares(Path('tests/fixtures/pilares_sample.yaml')); assert classify_text('Automação', p) == 'automacao'; print('OK')"` imprime "OK" (Pitfall 6)
    - Schema validation raises: `python -c "import yaml; from pathlib import Path; from app.analyst.pillars import load_pilares; import tempfile; t = Path(tempfile.mkdtemp()) / 'bad.yaml'; t.write_text('foo: bar'); try: load_pilares(t); assert False, 'should raise'\nexcept ValueError as e: assert 'pilares' in str(e); print('OK')"` imprime "OK"
    - `pytest tests/analyst/test_pillars.py -x -q` retorna exit 0 com TODOS tests PASSED (incluindo test_tie_returns_unknown + test_classify_accented_text_matches_unaccented_keyword + test_backfill_themes_updates_null_only)
    - Zero `yaml.load` (apenas `yaml.safe_load`): `grep 'yaml.load' app/analyst/pillars.py | grep -v 'yaml.safe_load' | wc -l` retorna `0`
    - Zero f-string SQL: `grep -E 'f"(SELECT|UPDATE|INSERT|DELETE)' app/analyst/pillars.py | wc -l` retorna `0` (T-2a SQL injection mitigation — parameterized queries only)
    - PT-BR sem travessao: `grep -F '—' app/analyst/pillars.py | wc -l` retorna `0`
  </acceptance_criteria>
  <done>
    Stubs de test_pillars.py viram PASSED. Wave 2 Plan 04 (report.py) podera importar `load_pilares` + `classify_text` + `backfill_themes` pra assembly.
  </done>
</task>

<task type="auto" tdd="true">
  <name>Task 2: app/analyst/refusal.py — check_db_state two-tier (RZON-04 + D-2a-04, D-2a-05 + Pitfall 8)</name>
  <files>app/analyst/refusal.py</files>
  <read_first>
    - .planning/phases/02A-estado-situacional-analyst/02A-RESEARCH.md (Pattern 3 linhas 291-316 — two-tier refusal canonico)
    - .planning/phases/02A-estado-situacional-analyst/02A-RESEARCH.md (Pitfall 8 linhas 471-477 — MAX em empty + Z-suffix)
    - .planning/phases/02A-estado-situacional-analyst/02A-RESEARCH.md (Query 5 linhas 556-562 — SQL two-tier)
    - .planning/phases/02A-estado-situacional-analyst/02A-CONTEXT.md (D-2a-04 ">7d strict", D-2a-05 schema refusal JSON)
    - app/repo.py linhas 24-32 (_connect — usar este, nao sqlite3.connect direto)
    - app/repo.py linhas 158-183 (try/finally + close pattern)
    - tests/analyst/test_refusal.py (criado em Plan 02a-01 — contrato com test_db_stale_at_7_days_returns_ok_boundary)
  </read_first>
  <behavior>
    - Test 1 (test_db_empty_returns_db_empty_state): fresh_db (0 posts) -> `('db_empty', {'days_since_last_scrape': None})`
    - Test 2 (test_db_with_fresh_posts_returns_ok): populated_db (posts com scraped_at recente) -> `('ok', {'days_since_last_scrape': 0})`
    - Test 3 (test_db_stale_at_8_days_returns_db_stale): UPDATE scraped_at = now-8d -> `('db_stale', {'days_since_last_scrape': 8})`
    - Test 4 (test_db_stale_at_7_days_returns_ok_boundary): scraped_at = now-7d -> `('ok', ...)` (D-2a-04 STRICT ">7d")
    - Test 5 (test_db_path_does_not_exist_raises): caminho inexistente -> FileNotFoundError
    - Edge: Pitfall 8 (empty antes de MAX) — TESTADO implicitamente pelo Test 1; SELECT MAX em tabela vazia retorna NULL e crasharia comparacao Python
    - Edge: Pitfall 8 (Z-suffix) — `julianday()` SQL aceita formato ISO Z nativamente
  </behavior>
  <action>
    Cria `app/analyst/refusal.py` seguindo Pattern 3 linha 291 do RESEARCH:

    Estrutura:
    1. Docstring pt-BR (multiline): `"""DB stale detection — two-tier check (RZON-04 + D-2a-04). Pitfall 8: empty check ANTES de stale (MAX em empty seria NULL). SQL julianday() em vez de Python parse — evita Z-suffix bug (precedente repo.py:170)."""`
    2. `from __future__ import annotations`
    3. Imports:
       ```
       from pathlib import Path
       from typing import Any

       from app.repo import _connect
       ```
    4. Funcao publica `check_db_state(db_path: Path) -> tuple[str, dict[str, Any]]`:
       - Docstring: `"""Two-tier DB state probe (D-2a-04 + RZON-04). Returns: ('ok', {'days_since_last_scrape': N}) | ('db_empty', {'days_since_last_scrape': None}) | ('db_stale', {'days_since_last_scrape': N}). Pitfall 8: count(*)==0 check ANTES de MAX(scraped_at). Raises FileNotFoundError (propaga de _connect) se DB nao existe."""`
       - Implementacao:
         ```
         conn = _connect(db_path)
         try:
             # Tier 1: empty check (Pitfall 8 — MAX em empty retorna NULL e quebra Tier 2)
             count_row = conn.execute("SELECT COUNT(*) FROM posts").fetchone()
             count = count_row[0]
             if count == 0:
                 return ("db_empty", {"days_since_last_scrape": None})

             # Tier 2: stale check via SQL julianday (Pitfall 8 — evita Python ISO Z-suffix parse)
             days_row = conn.execute(
                 "SELECT CAST(julianday('now') - julianday(MAX(scraped_at)) AS INTEGER) "
                 "FROM posts"
             ).fetchone()
             days = days_row[0]
             # D-2a-04: ">7d" trigger (strict inequality). 7 dias exato passa, 8 dias e stale.
             if days > 7:
                 return ("db_stale", {"days_since_last_scrape": days})
             return ("ok", {"days_since_last_scrape": days})
         finally:
             conn.close()
         ```
       - Inline comment apos `if days > 7`: `# Boundary 7d strict (D-2a-04): 7d exato e ok, 8d virou stale.`

    Boundary D-04: import de `app.repo._connect` permitido (gateway DB do projeto, pure stdlib sqlite3, sem deps de playwright). Zero import de scrapers/playwright.

    Boundary CLAUDE.md: PT-BR sem travessao.

    Boundary T-2a: parameterized queries APENAS — SELECT acima usa string literals sem interpolation (SQL static).
  </action>
  <verify>
    <automated>python -m pytest tests/analyst/test_refusal.py -x -q</automated>
  </verify>
  <acceptance_criteria>
    - File `app/analyst/refusal.py` existe
    - Modulo importavel: `python -c "from app.analyst.refusal import check_db_state; print('OK')"` imprime "OK"
    - Two-tier order verificavel: SELECT COUNT antes de SELECT MAX no codigo (grep): `python -c "code = open('app/analyst/refusal.py', encoding='utf-8').read(); idx_count = code.find('COUNT(*)'); idx_max = code.find('MAX(scraped_at)'); assert idx_count >= 0 and idx_max >= 0 and idx_count < idx_max; print('OK')"` imprime "OK" (Pitfall 8 explicit)
    - SQL date arithmetic: `grep "julianday" app/analyst/refusal.py | wc -l` retorna `>=2` (julianday('now') e julianday(MAX(scraped_at)))
    - Reuse _connect: `grep "from app.repo import _connect" app/analyst/refusal.py | wc -l` retorna `1` (precedente, nao sqlite3.connect direto)
    - try/finally pattern: `grep -E '(try:|finally:|conn.close)' app/analyst/refusal.py | wc -l` retorna `>=3`
    - `pytest tests/analyst/test_refusal.py -x -q` retorna exit 0 com TODOS tests PASSED:
      * test_db_empty_returns_db_empty_state
      * test_db_with_fresh_posts_returns_ok
      * test_db_stale_at_8_days_returns_db_stale (8d > 7d trigger)
      * test_db_stale_at_7_days_returns_ok_boundary (7d == 7d nao trigger — D-2a-04 strict)
      * test_db_path_does_not_exist_raises (FileNotFoundError propaga de _connect)
    - Zero f-string SQL: `grep -E 'f"(SELECT|UPDATE|INSERT)' app/analyst/refusal.py | wc -l` retorna `0`
    - PT-BR sem travessao: `grep -F '—' app/analyst/refusal.py | wc -l` retorna `0`
  </acceptance_criteria>
  <done>
    Stubs de test_refusal.py viram PASSED. check_db_state pronto pra ser chamado pelo CLI em Wave 3 Plan 05 (__main__.py invoca refusal antes de qualquer trabalho — exit 5 se !=ok).
  </done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| references/pilares.yaml -> pillars.load_pilares | YAML arbitrary file. Owned pelo projeto mas conteudo determina classificacao. Schema validation + safe_load mitigam |
| SQLite DB -> refusal.check_db_state | DB nasce do scraper (P1). Probe via SELECT count/MAX, sem mutacao |
| pillars.backfill_themes -> posts.theme | UPDATE preserva manual tags via WHERE theme IS NULL (D-2a-02) |

## STRIDE Threat Register

| Threat ID | Category | Component | Disposition | Mitigation Plan |
|-----------|----------|-----------|-------------|-----------------|
| T-2a-01 | Tampering / EoP | pillars.load_pilares lendo YAML arbitrario | mitigate | SEMPRE `yaml.safe_load` (nunca `yaml.load`). Schema validation explicit via `_validate_pilares_schema` antes de usar. Test verifica raise em YAML mal-formado |
| T-2a-02 | Tampering | pillars.backfill_themes sobrescrevendo theme manual | mitigate | UPDATE com `WHERE theme IS NULL` (defense-in-depth: SELECT + WHERE no UPDATE). Test test_backfill_themes_updates_null_only verifica preservation |
| T-2a-05 | Tampering | SQL injection via pilar/post_id em pillars | mitigate | Parameterized queries (?) APENAS. Zero f-string SQL — verificado por grep no acceptance |
| T-2a-06 | Tampering | refusal.check_db_state recebe path arbitrario | accept | Single-user local tool. argparse type=Path no caller (Plan 05). _connect raises FileNotFoundError em path invalido. Sem path traversal exploit pra single-user offline CLI |
</threat_model>

<verification>
1. `python -m pytest tests/analyst/test_pillars.py -x -q` -> all stubs PASSED (~7 tests)
2. `python -m pytest tests/analyst/test_refusal.py -x -q` -> all stubs PASSED (~5 tests)
3. D-04 boundary: `grep -E '(import playwright|from playwright|app.scrapers)' app/analyst/pillars.py app/analyst/refusal.py` retorna ZERO matches
4. SQL safety: `grep -E 'f"(SELECT|UPDATE|INSERT|DELETE)' app/analyst/pillars.py app/analyst/refusal.py` retorna ZERO matches
5. YAML safety: `grep -E 'yaml.load[^_]' app/analyst/pillars.py` retorna ZERO matches (so yaml.safe_load)
6. PT-BR rule: `grep -F '—' app/analyst/pillars.py app/analyst/refusal.py` retorna ZERO matches
7. Full suite zero regressao: `python -m pytest -m "not live" -x -q` -> green (P1 + Wave 0 + Plan 02 ainda passando)
</verification>

<success_criteria>
- [ ] `app/analyst/pillars.py` existe com load_pilares + classify_text + backfill_themes
- [ ] `app/analyst/refusal.py` existe com check_db_state two-tier
- [ ] D-2a-01 (regex classify) verificada: pytest tests/analyst/test_pillars.py -x -q green
- [ ] D-2a-02 (backfill preserva manual) verificada: test_backfill_themes_updates_null_only PASSED
- [ ] D-2a-03 (YAML load) verificada: load_pilares carrega references/pilares.yaml com schema validation
- [ ] RZON-04 (refusal) verificada: pytest tests/analyst/test_refusal.py -x -q green
- [ ] D-2a-04 boundary (7d/8d strict) testado explicitamente: test_db_stale_at_7_days_returns_ok_boundary PASSED
- [ ] Pitfall 5 (tie-break) testado: test_tie_returns_unknown PASSED
- [ ] Pitfall 6 (accent match) testado: test_classify_accented_text_matches_unaccented_keyword PASSED
- [ ] Pitfall 8 (two-tier order) verificado por grep: count antes de max no codigo
- [ ] T-2a-01 mitigation: yaml.safe_load exclusivo + schema validation
- [ ] T-2a-05 mitigation: zero f-string SQL (grep verifica)
- [ ] D-04 boundary: zero imports de playwright/scrapers
- [ ] PT-BR rule: zero travessoes
- [ ] Suite full sem regressao: pytest -m "not live" -x -q green
- [ ] Paralelizavel com Plan 02a-02 (zero overlap de files_modified)
</success_criteria>

<output>
After completion, create `.planning/phases/02A-estado-situacional-analyst/02a-03-SUMMARY.md`. Inclui:
- requirements-completed: [RZON-04]
- patterns-established: [yaml-safe-load-with-schema-validation, two-tier-refusal-with-julianday, executemany-batch-update-with-null-guard, defense-in-depth-where-clause-redundant]
- key-decisions:
  * "backfill_themes recebe `conn` ja aberta (caller commit) — mais testavel + reusable que abrir _connect internamente"
  * "WHERE theme IS NULL aparece tanto no SELECT quanto no UPDATE — defense-in-depth contra race conditions"
  * "SQL date arithmetic via julianday em vez de Python datetime parse (Pitfall 8 prevention)"
  * "Schema validation explicit (_validate_pilares_schema) em vez de implicit KeyError — mensagens actionable"
</output>
