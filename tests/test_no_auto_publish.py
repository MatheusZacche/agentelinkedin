"""Audit: nenhum caminho de codigo publica automaticamente no LinkedIn.

Phase 5 Success Criteria #3: NENHUM caminho de codigo publica automaticamente
(teste de auditoria passa).

Heuristica: grep recursivo no app/ por padroes que indicam publicacao real:
  - URLs de share/publish do LinkedIn
  - Metodos de submit em frameworks de scraping (playwright .click em botoes
    de share, selenium .submit em forms de share)
  - APIs OAuth / linkedin-api / etc

Permissoes EXPLICITAS (whitelist):
  - URLs em comments / docstrings / strings em prompts (referencias)
  - Modulos que so LEEM o feed (scrapers) — nao mutam
  - Mensagens de erro mencionando publicacao manual

Se este teste falha, a regressao publicou-se acidentalmente em alguma feature.
"""
from __future__ import annotations

import re
from pathlib import Path

# Patterns que indicam tentativa de publicacao real.
# Cada tupla: (regex, descricao do risco)
PUBLISH_PATTERNS: list[tuple[str, str]] = [
    (
        r"linkedin\.com/(feed/post|sharing|posts|share)",
        "URL de publicacao do LinkedIn",
    ),
    (
        r"linkedin\.com/v\d/.*posts",
        "API REST do LinkedIn (posts endpoint)",
    ),
    (
        r"api\.linkedin\.com",
        "API publica do LinkedIn",
    ),
    (
        r"linkedin[_-]?api",
        "Biblioteca linkedin-api (publica via wrapper)",
    ),
    # Botoes / actions de share no DOM — playwright/selenium
    (
        r"['\"]share[_-]?button['\"]",
        "Seletor de botao de share",
    ),
    (
        r"\.click\(\s*['\"]post['\"]",
        "Click em botao 'post' (submit)",
    ),
    (
        r"submit_post|post_to_linkedin|publish_post",
        "Funcao com nome de publicacao",
    ),
]

# Arquivos que podem mencionar esses padroes SEM publicar (whitelist).
WHITELIST_FILES: set[str] = {
    "templates/anti_patterns.md",  # pode referenciar padroes em texto
    "tests/test_no_auto_publish.py",  # este proprio arquivo
}


def _scan_file(path: Path) -> list[tuple[str, str, int]]:
    """Scan a single file for publish patterns; return (pattern_desc, line, lineno)."""
    matches: list[tuple[str, str, int]] = []
    try:
        text = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return matches

    for pattern, desc in PUBLISH_PATTERNS:
        for line_no, line in enumerate(text.splitlines(), start=1):
            if re.search(pattern, line, re.IGNORECASE):
                matches.append((desc, line.strip(), line_no))
    return matches


def _collect_app_files() -> list[Path]:
    """Coleta arquivos relevantes em app/ + scripts/ (excluindo __pycache__)."""
    roots = [Path("app"), Path("scripts")]
    files: list[Path] = []
    for root in roots:
        if not root.exists():
            continue
        for path in root.rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            files.append(path)
    return files


def test_no_publish_pattern_in_production_code() -> None:
    """Audit core: zero matches dos PUBLISH_PATTERNS em app/ e scripts/."""
    findings: list[str] = []
    for path in _collect_app_files():
        rel = path.as_posix()
        if rel in WHITELIST_FILES:
            continue
        for desc, line, line_no in _scan_file(path):
            findings.append(f"{rel}:{line_no} [{desc}] -> {line[:120]}")

    assert not findings, (
        "AUDIT FAIL: caminhos de codigo que podem publicar automaticamente:\n"
        + "\n".join(findings)
        + "\n\nSe essa publicacao for intencional, adicione um whitelist explicito "
        "em tests/test_no_auto_publish.py:WHITELIST_FILES E justifique em comentario."
    )


def test_audit_scans_at_least_one_file() -> None:
    """Sanity: o audit nao esta passando trivialmente porque achou 0 arquivos."""
    files = _collect_app_files()
    assert len(files) > 5, "Audit corrompido: poucos arquivos coletados"


def test_audit_detects_real_publish_pattern() -> None:
    """Meta-test: garante que o regex captura um exemplo conhecido."""
    fake_content = "response = requests.post('https://api.linkedin.com/v2/ugcPosts', ...)"
    for pattern, _desc in PUBLISH_PATTERNS:
        if re.search(pattern, fake_content, re.IGNORECASE):
            return  # at least one pattern matched
    raise AssertionError(
        "Nenhum PUBLISH_PATTERN captura o exemplo conhecido; regex quebrado"
    )
