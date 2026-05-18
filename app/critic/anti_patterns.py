"""Anti-pattern parser + regex checker (pure Python, no LLM).

Covers:
  - CRIT-04: anti_pattern_pass deterministic gate = regex_hooks AND regex_vocab
    AND llm_struct (D-2b-05 hybrid; this module owns the regex half).
  - D-2b-06: canonical source is `templates/anti_patterns.md`; this module
    parses it on demand and raises ValueError with actionable message on
    malformed structure (defense-in-depth — user edits MD => parser yells).

Mirror of `app/analyst/pillars.py:_validate_pilares_schema` validation idiom.

Pitfall 11 partial mitigation:
  - vocab regex applies word boundaries (avoid 'mindsethacker' false positive).
  - hooks regex does NOT apply word boundaries (hooks anchor at line start
    semantically; first-2-lines window is the boundary).
  - Both sides unidecoded + lowercased before match (accent normalization).
  - Digit placeholder 'N' in hook phrases (e.g., "Perdi N horas") substituted
    by `\\d+` regex to match concrete counts ("Perdi 3 horas").
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from unidecode import unidecode


# -----------------------------------------------------------------------------
# Public dataclass
# -----------------------------------------------------------------------------


@dataclass(frozen=True)
class AntiPatterns:
    """Compiled anti-pattern catalog parsed from templates/anti_patterns.md.

    Attributes:
        hooks: tuple of regex patterns matched against the FIRST 2 LINES of a
            draft (lowercased + unidecoded). Used for `regex_hooks_pass`.
        vocab: tuple of regex patterns matched against the FULL TEXT of a draft
            (lowercased + unidecoded). Word boundaries applied. Used for
            `regex_vocab_pass`.
        structures_raw: raw markdown body of the "## Estruturas proibidas"
            section. Forwarded to the LLM via the anti_patterns.md system block
            so the LLM can judge `llm_struct_pass` (D-2b-05 LLM half).
    """

    hooks: tuple[re.Pattern[str], ...]
    vocab: tuple[re.Pattern[str], ...]
    structures_raw: str


# -----------------------------------------------------------------------------
# Module-level regex + constants
# -----------------------------------------------------------------------------

_HEADER_RE = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)
_LIST_ITEM_RE = re.compile(r'^-\s+"?(.+?)"?\s*$', re.MULTILINE)

# Section headers that MUST exist in the MD; missing -> ValueError.
_REQUIRED_SECTIONS: tuple[str, ...] = (
    "Hooks proibidos",
    "Estruturas proibidas",
    "Vocabulario saturado",
)

# Placeholder marker used during digit-substitution. Any string unlikely to
# appear in user text; survives re.escape() because it has no regex metachars.
_DIGIT_MARKER = "__DIGITS__"


# -----------------------------------------------------------------------------
# Internal parsing helpers
# -----------------------------------------------------------------------------


def _split_sections(md: str) -> dict[str, str]:
    """Split markdown by '## Header' into {header_text: section_body}.

    Header text is matched exactly (case-sensitive) against `_REQUIRED_SECTIONS`.
    Body extends from after the header line to the next '## ' or EOF.
    """
    sections: dict[str, str] = {}
    matches = list(_HEADER_RE.finditer(md))
    for i, m in enumerate(matches):
        header = m.group(1).strip()
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(md)
        sections[header] = md[start:end]
    return sections


def _validate_sections(sections: dict[str, str]) -> None:
    """Raise ValueError actionable if any required section header is missing.

    Mirrors `app/analyst/pillars.py:_validate_pilares_schema` — actionable error
    naming the file the user must edit (D-2b-06).
    """
    missing = [name for name in _REQUIRED_SECTIONS if name not in sections]
    if missing:
        raise ValueError(
            "templates/anti_patterns.md: secao(oes) obrigatoria(s) ausente(s): "
            + ", ".join(missing)
            + ". Edite o arquivo e adicione cada secao com prefixo '## '."
        )


def _list_items(section_md: str) -> Iterable[str]:
    """Yield non-empty list items from a section body.

    Strips trailing '...' ellipses + trailing dots so phrases like
    "Perdi N horas fazendo X..." compile cleanly to /perdi \\d+ horas fazendo x/.
    Skips empty bullets (e.g. "- " by itself).
    """
    for m in _LIST_ITEM_RE.finditer(section_md):
        raw = m.group(1).strip()
        # Strip trailing ellipses + dots
        cleaned = raw.rstrip(".")
        cleaned = cleaned.strip()
        if not cleaned:
            continue
        yield cleaned


def _compile_phrase(phrase: str, *, word_boundary: bool = False) -> re.Pattern[str]:
    """Compile a phrase into a regex with optional word boundaries.

    Normalization steps (applied in order):
      1. unidecode + lower the phrase so accents don't matter.
      2. Substitute digit placeholders 'N' with `_DIGIT_MARKER` (a literal
         string with no regex metachars so it survives re.escape).
      3. re.escape the phrase to neutralize other metachars.
      4. Swap back `_DIGIT_MARKER` -> `\\d+`.
      5. If word_boundary, wrap with `\\b...\\b`.
    """
    normalized = unidecode(phrase).lower().strip()
    # Step 2: substitute standalone 'N' (digit placeholder) with marker.
    with_marker = re.sub(r"\bn\b", _DIGIT_MARKER, normalized)
    # Step 3: escape regex metachars.
    escaped = re.escape(with_marker)
    # Step 4: swap marker -> digit class.
    final = escaped.replace(re.escape(_DIGIT_MARKER), r"\d+")
    # Step 5: word boundaries.
    if word_boundary:
        pattern = rf"\b{final}\b"
    else:
        pattern = final
    return re.compile(pattern)


# -----------------------------------------------------------------------------
# Public API
# -----------------------------------------------------------------------------


def load_anti_patterns(path: Path) -> AntiPatterns:
    """Parse the canonical anti-pattern MD and compile regex patterns.

    Args:
        path: path to templates/anti_patterns.md (or fixture for tests).

    Raises:
        FileNotFoundError: if `path` does not exist.
        ValueError: if any required section header is missing (D-2b-06).
    """
    md = path.read_text(encoding="utf-8")
    sections = _split_sections(md)
    _validate_sections(sections)

    hooks = tuple(
        _compile_phrase(item, word_boundary=False)
        for item in _list_items(sections["Hooks proibidos"])
    )
    vocab = tuple(
        _compile_phrase(item, word_boundary=True)
        for item in _list_items(sections["Vocabulario saturado"])
    )
    structures_raw = sections["Estruturas proibidas"].strip()

    return AntiPatterns(hooks=hooks, vocab=vocab, structures_raw=structures_raw)


def check_anti_patterns(draft_text: str, ap: AntiPatterns) -> dict[str, bool]:
    """Apply deterministic regex check (CRIT-04 + D-2b-05 regex half).

    Process:
      1. Normalize draft via unidecode + lower (matches `_compile_phrase`).
      2. Restrict hook check to first 2 LINES (CRIT-03 — hook anchors line 1-2).
      3. Vocab check spans the full normalized text.

    Returns:
        {"regex_hooks_pass": bool, "regex_vocab_pass": bool}
        Both True == draft passes the deterministic gate. LLM struct check is
        added by the caller (critic.score_draft).
    """
    normalized = unidecode(draft_text).lower()
    # First 2 lines (literal split by \n, take 2; blank lines count).
    first_2_lines = "\n".join(normalized.splitlines()[:2])

    hooks_pass = not any(p.search(first_2_lines) for p in ap.hooks)
    vocab_pass = not any(p.search(normalized) for p in ap.vocab)

    return {"regex_hooks_pass": hooks_pass, "regex_vocab_pass": vocab_pass}
