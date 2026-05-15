---
phase: 1
plan: 01
type: execute
wave: 0
depends_on: []
files_modified:
  - pyproject.toml
  - tests/conftest.py
  - tests/test_repo_smoke.py
  - tests/fixtures/activity_sample.json
  - tests/__init__.py
  - app/loaders/__init__.py
  - .gitignore
autonomous: true
requirements: []
tags: [pytest, fixtures, scaffolding, python]
must_haves:
  truths:
    - "Comando `pytest -m \"not live\" -q` exits 0 com smoke tests passando"
    - "Fixture `fresh_db` compartilhada via tests/conftest.py e reusable por outros tests"
    - "Marker `live` registrado em pyproject.toml; testes nao-live nao colidem com testes live ausentes"
    - "Fixture JSON `tests/fixtures/activity_sample.json` existe com 3 posts canonical (text/image/video) e comentarios"
    - "Diretorio `app/loaders/` existe com `__init__.py` vazio (preparado para Wave 3)"
  artifacts:
    - path: "pyproject.toml"
      provides: "pytest config + ruff/black config"
      contains: "[tool.pytest.ini_options]"
    - path: "tests/conftest.py"
      provides: "fresh_db fixture compartilhada"
      contains: "def fresh_db"
    - path: "tests/fixtures/activity_sample.json"
      provides: "canonical JSON com 3 posts + comments para loader tests"
      min_lines: 30
    - path: "app/loaders/__init__.py"
      provides: "package marker para Wave 3"
  key_links:
    - from: "tests/test_repo_smoke.py"
      to: "tests/conftest.py"
      via: "fresh_db fixture import implicito"
      pattern: "fresh_db"
---

<objective>
Estabelecer a fundacao de teste do Phase 1 (Wave 0). Cria `pyproject.toml` com pytest markers (especialmente `live` para gating do spike), consolida a fixture `fresh_db` em `tests/conftest.py` (extraida de `test_repo_smoke.py`), cria o JSON fixture canonical `activity_sample.json` que o loader test consumira, e prepara o package marker `app/loaders/__init__.py`. Sem este plan, nenhum outro test do phase pode rodar.

Purpose: Wave 0 e bloqueante porque playwright/pytest nao estao instalados, conftest nao existe, e nao ha pyproject.toml registrando o marker `live` — sem isso, `pytest -m live` falha com `--strict-markers`.
Output: pyproject.toml, conftest.py, fixture JSON, loaders package marker. Suite continua verde.
</objective>

<execution_context>
@$HOME/.claude/get-shit-done/workflows/execute-plan.md
@$HOME/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/PROJECT.md
@.planning/ROADMAP.md
@.planning/STATE.md
@.planning/phases/01-coleta-funcional/01-CONTEXT.md
@.planning/phases/01-coleta-funcional/01-PATTERNS.md
@.planning/phases/01-coleta-funcional/01-VALIDATION.md

<interfaces>
<!-- Existing fixture pattern in tests/test_repo_smoke.py:12-20 (will be EXTRACTED to conftest) -->

```python
@pytest.fixture()
def fresh_db(tmp_path: Path) -> Path:
    db = tmp_path / "test.sqlite3"
    schema_sql = Path("app/db/schema.sql").read_text(encoding="utf-8")
    conn = sqlite3.connect(db)
    conn.executescript(schema_sql)
    conn.commit()
    conn.close()
    return db
```

<!-- Target pyproject.toml shape (RESEARCH.md §Pattern 4 lines 348-358) -->

```toml
[tool.pytest.ini_options]
minversion = "8.0"
addopts = "-ra -q --strict-markers -m 'not live'"
testpaths = ["tests"]
markers = [
    "live: requires authenticated LinkedIn browser session via setup_session.py (run with: pytest -m live)",
]
```

<!-- JSON fixture shape (PATTERNS.md lines 707-732, derived from scrape_my_activity.py:19-30 docstring + D-07 comments structure) -->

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
      "text": "...",
      "media_type": "text",
      "reactions": 42,
      "comments": 7,
      "shares": 1,
      "impressions": null,
      "comments_list": [
        {"comment_id": "urn:li:comment:1", "author": "Fulano", "text": "Show!", "posted_at": "2026-05-12T15:00:00Z", "reactions": 2, "is_reply": 0}
      ]
    }
  ]
}
```
</interfaces>
</context>

<tasks>

<task type="auto" tdd="false">
  <name>Task 1: Criar pyproject.toml com pytest markers + ruff/black config</name>
  <files>pyproject.toml</files>
  <read_first>
    - .planning/phases/01-coleta-funcional/01-RESEARCH.md (lines 348-358 Pattern 4) — fonte da config canonica
    - .planning/phases/01-coleta-funcional/01-PATTERNS.md (lines 738-761) — pyproject.toml shape mapeado para este projeto
    - requirements.txt — confirmar pytest>=8.0, ruff, black ja declarados
    - .planning/phases/01-coleta-funcional/01-VALIDATION.md (Wave 0 Requirements lines 55-79)
  </read_first>
  <action>
    Criar `pyproject.toml` na raiz com:
    - `[tool.pytest.ini_options]`: `minversion = "8.0"`, `addopts = "-ra -q --strict-markers -m 'not live'"`, `testpaths = ["tests"]`, `markers = ["live: requires authenticated LinkedIn browser session via setup_session.py (run with: pytest -m live)"]`
    - `[tool.ruff]`: `line-length = 100`, `target-version = "py313"`
    - `[tool.black]`: `line-length = 100`, `target-version = ["py313"]`
    Per CLAUDE.md (Python 3.13+) + D-01 (live marker mandatorio para spike).
    NAO inserir secao `[project]` ou `[build-system]` — o repo nao e empacotavel ainda; manter so config tool.
  </action>
  <acceptance_criteria>
    - Arquivo `pyproject.toml` existe na raiz do repo
    - `grep -c "live: requires authenticated" pyproject.toml` retorna 1
    - `grep -c "addopts" pyproject.toml` retorna 1
    - `addopts` contem string `-m 'not live'` (default skip)
    - `target-version = "py313"` aparece em ambos `[tool.ruff]` e `[tool.black]`
  </acceptance_criteria>
  <verify>
    <automated>python -c "import tomllib; cfg = tomllib.loads(open('pyproject.toml','rb').read().decode('utf-8')); assert 'live' in str(cfg['tool']['pytest']['ini_options']['markers']); print('OK')"</automated>
  </verify>
  <done>pyproject.toml existe, parseavel, contem marker `live` registrado e default `-m 'not live'`.</done>
</task>

<task type="auto" tdd="false">
  <name>Task 2: Extrair fixture fresh_db para tests/conftest.py e ajustar tests/__init__.py</name>
  <files>tests/conftest.py, tests/test_repo_smoke.py, tests/__init__.py</files>
  <read_first>
    - tests/test_repo_smoke.py (linhas 12-20 — fixture inline a ser extraida)
    - tests/__init__.py (verificar se existe; se ja for marker vazio, manter)
    - .planning/phases/01-coleta-funcional/01-PATTERNS.md (lines 672-699 — pattern exato de conftest.py)
    - app/db/schema.sql (caminho usado pela fixture)
  </read_first>
  <action>
    Criar `tests/conftest.py` com a fixture `fresh_db(tmp_path) -> Path` exatamente copiada de `tests/test_repo_smoke.py:12-20`, mais o docstring "Shared pytest fixtures for the test suite." e os imports necessarios (`from __future__ import annotations`, `import sqlite3`, `from pathlib import Path`, `import pytest`). A fixture DEVE ler `app/db/schema.sql` a partir do diretorio atual e aplicar via `executescript`.
    Em `tests/test_repo_smoke.py`: DELETAR as linhas 12-20 (a definicao inline da fixture) e DELETAR o import `import sqlite3` se virar morto (manter `import pytest` porque outros tests podem precisar). Manter `from pathlib import Path` (usado nos type annotations). A fixture vira injetada via conftest automaticamente — testes existentes continuam funcionando sem mudancas alem da remocao da inline.
    Manter `tests/__init__.py` se ja existe; senao criar vazio.
  </action>
  <acceptance_criteria>
    - `tests/conftest.py` existe e contem `def fresh_db(tmp_path: Path) -> Path:`
    - `tests/test_repo_smoke.py` NAO contem mais a definicao `def fresh_db` (foi movida)
    - Rodando `python -m pytest tests/test_repo_smoke.py -q --no-header` exits 0 e mostra 3 testes passados
    - `grep -c "def fresh_db" tests/test_repo_smoke.py` retorna 0
    - `grep -c "def fresh_db" tests/conftest.py` retorna 1
  </acceptance_criteria>
  <verify>
    <automated>python -m pytest tests/test_repo_smoke.py -m "not live" -q</automated>
  </verify>
  <done>Fixture extraida, todos os 3 testes de test_repo_smoke.py continuam passando via conftest injection.</done>
</task>

<task type="auto" tdd="false">
  <name>Task 3: Criar tests/fixtures/activity_sample.json canonical (3 posts) + app/loaders/__init__.py</name>
  <files>tests/fixtures/activity_sample.json, app/loaders/__init__.py</files>
  <read_first>
    - .planning/phases/01-coleta-funcional/01-PATTERNS.md (lines 707-732 — JSON shape derivado do scraper docstring)
    - scripts/scrape_my_activity.py (linhas 19-30 — docstring documenta shape de saida)
    - .planning/phases/01-coleta-funcional/01-VALIDATION.md (linha 77 — "3 posts (texto/image/video)")
    - app/repo.py (linha 17 VALID_MEDIA_TYPES — text/image/carousel/video/article)
  </read_first>
  <action>
    Criar `tests/fixtures/activity_sample.json` com:
    - Top-level: `{scraped_at, profile, count: 3, posts: [...]}`
    - Post 1: `media_type: "text"`, urn `urn:li:activity:7012345001`, reactions 42, comments 7, shares 1, impressions null, `comments_list` com 2 top-level comments (`is_reply: 0`)
    - Post 2: `media_type: "image"`, urn `urn:li:activity:7012345002`, reactions 130, comments 12, shares 3, impressions 5000, `comments_list` com 1 comment
    - Post 3: `media_type: "video"`, urn `urn:li:activity:7012345003`, reactions 50, comments 0, shares 0, impressions null, `comments_list: []`
    - Cada comment tem `{comment_id: "urn:li:comment:N", post_id: <parent_urn>, author, text, posted_at, reactions, is_reply: 0}`
    - Use texto pt-BR com acentos legitimos (`ção`, `ã`, `é`) para validar UTF-8 round-trip em testes futuros.
    - Use `ensure_ascii: false` semantica (caracteres unicode literais, NAO escapados como `ç`).
    Cria tambem `app/loaders/__init__.py` vazio (package marker para Wave 3).
  </action>
  <acceptance_criteria>
    - `tests/fixtures/activity_sample.json` existe e parseia como JSON valido
    - `python -c "import json; d=json.load(open('tests/fixtures/activity_sample.json',encoding='utf-8')); assert len(d['posts'])==3; assert d['count']==3; assert {p['media_type'] for p in d['posts']}=={'text','image','video'}"` exits 0
    - `app/loaders/__init__.py` existe (vazio ou com docstring de 1 linha)
    - Arquivo contem caracteres pt-BR literais (nao escapados): `grep -c "ç\|ã\|é" tests/fixtures/activity_sample.json` retorna >= 1
    - Cada post tem `comments_list` (array, possivelmente vazio); todo comment tem `is_reply: 0` (D-07)
  </acceptance_criteria>
  <verify>
    <automated>python -c "import json; d=json.load(open('tests/fixtures/activity_sample.json',encoding='utf-8')); assert len(d['posts'])==3 and d['count']==3 and {p['media_type'] for p in d['posts']}=={'text','image','video'} and all(c['is_reply']==0 for p in d['posts'] for c in p.get('comments_list',[])); print('OK')"</automated>
  </verify>
  <done>Fixture canonical existe com 3 posts (text/image/video) + comentarios variados; app/loaders/__init__.py existe.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| test runner ↔ filesystem | tests leem fixtures e schema.sql; risco baixo (read-only em paths confinados) |

## STRIDE Threat Register

| Threat ID | Category | Component | Disposition | Mitigation Plan |
|-----------|----------|-----------|-------------|-----------------|
| T-05 | InfoDisclosure/LOW | tests/fixtures/activity_sample.json | accept | Fixture e dado sintetico (urns ficticias `7012345001..003`); nao expor PII real. Verificacao: nenhum dado de perfil real no fixture. |
| T-06 | Tampering/MEDIUM | tests/fixtures/activity_sample.json `text` field | mitigate | Texto < 6000 chars (sample tem < 500). Validar via `len(post['text']) < 6000` assertion no loader (Wave 3). |
</threat_model>

<verification>
- `python -m pytest tests/ -m "not live" -q` exits 0
- `pyproject.toml` parseavel via `python -c "import tomllib; tomllib.loads(open('pyproject.toml','rb').read().decode('utf-8'))"`
- `tests/conftest.py` exporta fixture `fresh_db`
- `tests/fixtures/activity_sample.json` parseavel + 3 posts canonical
- `app/loaders/__init__.py` existe
</verification>

<success_criteria>
- Pytest infra pronta para Wave 1 (live marker registrado), Wave 2 (DOM mock tests), Wave 3 (loader tests com fixture JSON + fresh_db)
- Nenhum teste existente quebrou
- Pattern de fixture compartilhada via conftest estabelecido
</success_criteria>

<output>
After completion, create `.planning/phases/01-coleta-funcional/01-01-SUMMARY.md` describing: pyproject.toml registered live marker; fresh_db fixture moved to conftest; canonical JSON fixture with 3 posts; loaders package marker created. Note any deviations.
</output>
