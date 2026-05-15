---
phase: 1
plan: 03
type: execute
wave: 0
depends_on: [01]
files_modified:
  - app/scrapers/__init__.py
  - app/scrapers/atomic.py
  - tests/test_atomic_write.py
autonomous: true
requirements: [SCRAPE-04]
tags: [atomic-write, filesystem, onedrive, crash-resilience, python]
must_haves:
  truths:
    - "`write_json_atomic(path, payload)` grava JSON via .tmp + os.fsync + os.replace (atomic em Windows + POSIX)"
    - "Crash apos write do .tmp mas antes do os.replace preserva arquivo original intacto (nao corrompido)"
    - "Write atomico de payload com caracteres pt-BR roundtrips corretamente via UTF-8 (ensure_ascii=False)"
    - "Test cobre 3 cenarios: write em arquivo novo, replace de arquivo existente, crash simulado pre-replace"
  artifacts:
    - path: "app/scrapers/atomic.py"
      provides: "write_json_atomic helper consumido pelo scraper em Wave 2"
      min_lines: 25
      contains: "def write_json_atomic"
    - path: "tests/test_atomic_write.py"
      provides: "validacao SCRAPE-04"
      min_lines: 40
    - path: "app/scrapers/__init__.py"
      provides: "package marker"
  key_links:
    - from: "tests/test_atomic_write.py"
      to: "app/scrapers/atomic.py"
      via: "import write_json_atomic"
      pattern: "from app.scrapers.atomic import write_json_atomic"
---

<objective>
Implementar o helper de escrita atomica de JSON (`write_json_atomic`) que sera consumido pelo scraper (Wave 2) para save-as-you-go por post (D-05). Inclui defesa contra crash mid-write (preserva original) e contra OneDrive sync interference (fsync antes do replace per Pitfall 2). Encapsulado em modulo proprio `app/scrapers/atomic.py` em vez de inline no scraper porque (a) precisa ser testavel sem browser, (b) e reusavel se Wave 2 quiser sub-arquivos.

Purpose: SCRAPE-04 — save-as-you-go. Crash mid-scroll nao perde posts ja extraidos. OneDrive em workspace path nao corrompe write.
Output: app/scrapers/atomic.py + test cobrindo write/replace/crash.
</objective>

<execution_context>
@$HOME/.claude/get-shit-done/workflows/execute-plan.md
@$HOME/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/phases/01-coleta-funcional/01-CONTEXT.md
@.planning/phases/01-coleta-funcional/01-RESEARCH.md
@.planning/phases/01-coleta-funcional/01-PATTERNS.md
@.planning/phases/01-coleta-funcional/01-VALIDATION.md

<interfaces>
<!-- Atomic write pattern (RESEARCH.md Pitfall 2 lines 459-471 + PATTERNS.md lines 86-102) -->

```python
"""Atomic JSON writes — survives crash + OneDrive sync."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    """Write JSON atomically. .tmp + fsync + os.replace.

    Per Pitfall 2 (RESEARCH.md): fsync before replace ensures durability
    even if OS or OneDrive sync interferes. os.replace is atomic on Win/POSIX 3.3+.
    Per D-05: caller uses this for per-post save-as-you-go.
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
</interfaces>
</context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: Criar app/scrapers/atomic.py com write_json_atomic + package marker</name>
  <files>app/scrapers/atomic.py, app/scrapers/__init__.py</files>
  <read_first>
    - .planning/phases/01-coleta-funcional/01-RESEARCH.md (lines 437-471 — Pitfall 2 + Recommended pattern)
    - .planning/phases/01-coleta-funcional/01-PATTERNS.md (lines 86-102 e 814-825 — Shared Patterns Atomic File Write)
    - .planning/phases/01-coleta-funcional/01-CONTEXT.md (D-05 rationale)
    - scripts/scrape_my_activity.py (linha 164 — write_text atual sera substituido por chamada a este helper em Wave 2)
  </read_first>
  <behavior>
    - Funcao `write_json_atomic(path: Path, payload: dict[str, Any]) -> None`
    - Cria parent dir se nao existe
    - Escreve em `<path>.tmp` via low-level `os.open`/`os.write`
    - Chama `os.fsync(fd)` (CRITICAL — durabilidade antes do replace) per Pitfall 2
    - Fecha fd em finally (mesmo se write/fsync falhar)
    - Chama `os.replace(tmp, path)` (atomic em Windows + POSIX desde Python 3.3)
    - JSON serializado com `ensure_ascii=False, indent=2` (caracteres pt-BR preservados, T-02 mitigation)
    - Encoding `utf-8` explicit (`.encode("utf-8")`)
  </behavior>
  <action>
    Criar `app/scrapers/__init__.py` vazio (package marker).

    Criar `app/scrapers/atomic.py` com:
    - Header docstring "Atomic JSON writes — survives crash + OneDrive sync."
    - `from __future__ import annotations`
    - Imports: `json`, `os`, `from pathlib import Path`, `from typing import Any`
    - Funcao `write_json_atomic(path: Path, payload: dict[str, Any]) -> None` com docstring referenciando D-05 + Pitfall 2.
    - Implementacao EXATAMENTE como em `<interfaces>` (preserve `os.fsync(fd)` na ordem write→fsync→close→replace).
    NAO adicionar logging neste helper — fica pure function, testavel sem mock de logger.
    NAO adicionar tratamento de IOError — propagar para o caller que decide.
    NAO usar `tempfile.NamedTemporaryFile` (per RESEARCH.md Alternatives Considered: `os.replace` direto sobre `.tmp` mantem atomicidade cross-filesystem; `shutil.move` cairia em copy+delete).
  </action>
  <acceptance_criteria>
    - `app/scrapers/atomic.py` existe
    - `app/scrapers/__init__.py` existe (vazio ou docstring 1 linha)
    - `python -c "from app.scrapers.atomic import write_json_atomic; import inspect; sig=inspect.signature(write_json_atomic); assert sig.return_annotation is None; print('OK')"` exits 0
    - `grep -c "os.fsync" app/scrapers/atomic.py` retorna 1 (Pitfall 2 mitigation presente)
    - `grep -c "os.replace" app/scrapers/atomic.py` retorna 1
    - `grep -c "ensure_ascii=False" app/scrapers/atomic.py` retorna 1
    - Nenhum import nao-usado (`python -c "import ast; src=open('app/scrapers/atomic.py').read(); ast.parse(src)"` exits 0)
  </acceptance_criteria>
  <verify>
    <automated>python -c "from app.scrapers.atomic import write_json_atomic; from pathlib import Path; import tempfile,json; d=tempfile.mkdtemp(); p=Path(d)/'a.json'; write_json_atomic(p,{'pt':'ção é açúcar'}); assert json.loads(p.read_text(encoding='utf-8'))=={'pt':'ção é açúcar'}; print('OK')"</automated>
  </verify>
  <done>Helper escreve JSON atomico com fsync+replace, roundtrips pt-BR, e pure-Python sem dependencies externas.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 2: Criar tests/test_atomic_write.py cobrindo SCRAPE-04 (3 cenarios)</name>
  <files>tests/test_atomic_write.py</files>
  <read_first>
    - .planning/phases/01-coleta-funcional/01-PATTERNS.md (lines 567-612 — pattern do test de atomic write)
    - tests/test_repo_smoke.py (uso de tmp_path)
    - app/scrapers/atomic.py (modulo recem criado)
  </read_first>
  <behavior>
    - Test 1 `test_atomic_write_creates_new_file`: tmp_path/a.json nao existe; chamar `write_json_atomic(p, {"x": 1, "pt": "ção"})`; arquivo final existe, parseia JSON correto com pt-BR intacto, `.tmp` nao existe (limpo via rename).
    - Test 2 `test_atomic_write_replaces_existing_file`: arquivo pre-existente com `{"old": true}`; chamar `write_json_atomic(p, {"new": True, "posts": []})`; conteudo final e `{"new": True, "posts": []}`, `.tmp` nao existe.
    - Test 3 `test_atomic_write_survives_simulated_crash_before_replace`: arquivo pre-existente com `{"old": true}`; monkeypatch `os.replace` para raise `RuntimeError("simulated crash")`; chamar `write_json_atomic(...)` dentro de `pytest.raises(RuntimeError)`; ASSERT original intacto (conteudo == `{"old": true}`); ASSERT `.tmp` PODE existir mas o `path` original NAO foi corrompido.
  </behavior>
  <action>
    Criar `tests/test_atomic_write.py`:
    - Imports: `from __future__ import annotations`, `import json`, `import os`, `from pathlib import Path`, `import pytest`, `from app.scrapers.atomic import write_json_atomic`.
    - 3 testes conforme `<behavior>` acima.
    - Use builtin `tmp_path` fixture do pytest (nao precisa fresh_db, este teste e puramente FS).
    - Para Test 3, use `monkeypatch.setattr(os, "replace", crash_func)` onde `crash_func(*args, **kwargs)` faz `raise RuntimeError("simulated crash")`. Importante: a monkeypatch deve afetar `os.replace` GLOBALMENTE; `write_json_atomic` chama `os.replace` (nao `os.replace` re-importado). Se for problematico, pode tambem usar `monkeypatch.setattr("app.scrapers.atomic.os.replace", crash_func)` para escopar so ao modulo.
    - Para todos os tests, fim do teste: assert que arquivo final tem conteudo esperado via `json.loads(path.read_text(encoding="utf-8"))`.
    - AAA pattern, nomes descritivos, docstrings curtos referenciando SCRAPE-04 + D-05.
    NAO criar test que tenta simular OneDrive (out of scope; documentar em comentario que mitigation e via `os.fsync` per Pitfall 2 + manual user action de excluir `runs/` de OneDrive sync).
  </action>
  <acceptance_criteria>
    - Arquivo `tests/test_atomic_write.py` existe
    - `python -m pytest tests/test_atomic_write.py -v -m "not live"` mostra 3 testes coletados, todos passando
    - `grep -c "def test_atomic_write" tests/test_atomic_write.py` retorna 3
    - Test 3 demonstra que crash preserva original: `grep -c "monkeypatch" tests/test_atomic_write.py` retorna >= 1
    - Teste de crash usa `pytest.raises(RuntimeError)`: `grep -c "pytest.raises" tests/test_atomic_write.py` retorna >= 1
  </acceptance_criteria>
  <verify>
    <automated>python -m pytest tests/test_atomic_write.py -v -m "not live"</automated>
  </verify>
  <done>3 testes verdes provando atomicidade em criar/replace/crash-recovery; SCRAPE-04 satisfeito ao nivel de helper.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| scraper (Wave 2) → filesystem | scraper escreve JSON com dados de LinkedIn em `runs/<date-slug>/activity.json` |

## STRIDE Threat Register

| Threat ID | Category | Component | Disposition | Mitigation Plan |
|-----------|----------|-----------|-------------|-----------------|
| T-03 | Tampering/MEDIUM | write_json_atomic `path` argument | accept | Helper nao valida `path` — caller (scrape_my_activity.py em Wave 2) e responsavel por validar `--output` esta sob workspace root. Documentar em docstring que helper assume path validado. |
| T-06 | Tampering/MEDIUM | payload contents | accept | Helper nao valida payload; serializacao usa `json.dumps` com `ensure_ascii=False` (caracteres legais preservados). Validacao de tamanho/conteudo e responsabilidade do caller. |
</threat_model>

<verification>
- `python -m pytest tests/test_atomic_write.py tests/test_repo_smoke.py tests/test_view_post_engagement.py -m "not live" -q` exits 0
- Modulo importavel: `python -c "from app.scrapers.atomic import write_json_atomic; print('OK')"` exits 0
- Helper roundtripa pt-BR sem mojibake (test inline acima)
- Sem dependencies externas alem de stdlib (`grep -E "^import|^from" app/scrapers/atomic.py` mostra apenas json/os/pathlib/typing/__future__)
</verification>

<success_criteria>
- SCRAPE-04 cumprido ao nivel de helper (Wave 2 integra no `_extract_posts` loop)
- Pitfall 2 (OneDrive interference) mitigado via `os.fsync` antes do replace
- Pure function testavel sem browser; rodada de teste < 1s
</success_criteria>

<output>
After completion, create `.planning/phases/01-coleta-funcional/01-03-SUMMARY.md` describing: write_json_atomic helper module created with fsync+replace; 3 tests covering create/replace/crash-recovery; ready for Wave 2 to use as per-post save-as-you-go callback. Reference D-05 + Pitfall 2.
</output>
