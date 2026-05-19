"""Tests for app/critic/anti_patterns.py (pure-regex parser + checker).

Covers:
- CRIT-04 deterministic gate: regex hooks/vocab pre-filter
- D-2b-05 hybrid: regex part of anti_pattern_pass = regex AND llm_struct
- D-2b-06 canonical MD: parser raises actionable ValueError on malformed structure
- Pitfall 11 partial mitigation: unidecode normalization + word boundary
- Plan-checker REVISE: minimal fixture isolates parser from canonical MD evolution
"""
from __future__ import annotations

from pathlib import Path

import pytest

from app.critic.anti_patterns import (
    AntiPatterns,
    check_anti_patterns,
    load_anti_patterns,
)


FIXTURES_DIR = Path(__file__).parent / "fixtures"
MINIMAL_AP = FIXTURES_DIR / "anti_patterns_minimal.md"
CANONICAL_AP = Path("templates/anti_patterns.md")


# ---------------------------------------------------------------------------
# Parser tests (load_anti_patterns)
# ---------------------------------------------------------------------------


def test_load_anti_patterns_extracts_3_sections() -> None:
    """Minimal MD has Hooks proibidos, Estruturas proibidas, Vocabulario saturado."""
    ap = load_anti_patterns(MINIMAL_AP)

    assert isinstance(ap, AntiPatterns)
    assert len(ap.hooks) >= 1
    assert len(ap.vocab) >= 1
    assert "Lista numerada" in ap.structures_raw


def test_load_anti_patterns_raises_on_missing_section(tmp_path: Path) -> None:
    """Missing 'Hooks proibidos' header -> ValueError actionable per D-2b-06."""
    bad = tmp_path / "bad.md"
    bad.write_text(
        "# Anti\n\n"
        "## Vocabulario saturado\n- Game changer\n\n"
        "## Estruturas proibidas\n- Lista numerada generica\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError) as exc:
        load_anti_patterns(bad)
    assert "Hooks proibidos" in str(exc.value)


def test_load_anti_patterns_skips_blank_bullets(tmp_path: Path) -> None:
    """Empty bullets ('- ') are skipped — only real items compile."""
    md = tmp_path / "blanks.md"
    md.write_text(
        "## Hooks proibidos\n- \n- Perdi N horas fazendo X\n\n"
        "## Estruturas proibidas\n- Lista numerada generica\n\n"
        "## Vocabulario saturado\n- Game changer\n",
        encoding="utf-8",
    )
    ap = load_anti_patterns(md)
    # Only 1 hook compiled (the blank bullet skipped)
    assert len(ap.hooks) == 1


def test_load_anti_patterns_compiles_canonical_file() -> None:
    """Canonical templates/anti_patterns.md must parse with >=8 hooks + >=8 vocab.

    D-2b-06 invariant: editing the canonical MD is the only way to change behavior;
    parse errors surface immediately.
    """
    ap = load_anti_patterns(CANONICAL_AP)
    assert len(ap.hooks) >= 8, f"expected >=8 hooks, got {len(ap.hooks)}"
    assert len(ap.vocab) >= 8, f"expected >=8 vocab, got {len(ap.vocab)}"


# ---------------------------------------------------------------------------
# check_anti_patterns tests
# ---------------------------------------------------------------------------


def test_check_anti_patterns_flags_hook_in_first_2_lines() -> None:
    """'Perdi 3 horas fazendo X' in line 1 -> regex_hooks_pass=False (digit N -> \\d+)."""
    ap = load_anti_patterns(MINIMAL_AP)
    draft = "Perdi 3 horas fazendo X\n\nresto do post sobre BI"
    result = check_anti_patterns(draft, ap)
    assert result["regex_hooks_pass"] is False
    assert result["regex_vocab_pass"] is True


def test_check_anti_patterns_does_not_flag_hook_after_line_2() -> None:
    """Hook na linha 3+ NAO conta (D-2b-05: hook check is first 2 lines only)."""
    ap = load_anti_patterns(MINIMAL_AP)
    draft = "Linha 1\nLinha 2\nPerdi 3 horas no resto do post"
    result = check_anti_patterns(draft, ap)
    assert result["regex_hooks_pass"] is True


def test_check_anti_patterns_flags_vocab_anywhere() -> None:
    """'game changer' anywhere in text -> regex_vocab_pass=False."""
    ap = load_anti_patterns(MINIMAL_AP)
    draft = "Bom dia\n\nIsso foi um game changer pra mim"
    result = check_anti_patterns(draft, ap)
    assert result["regex_vocab_pass"] is False
    assert result["regex_hooks_pass"] is True


def test_check_anti_patterns_word_boundary_for_vocab() -> None:
    """'mindsethacker' (no boundary) passes; 'mindset hacker' (boundary) fails.

    Pitfall 11: word boundary on vocab regex avoids false positives on
    compound words.
    """
    ap = load_anti_patterns(MINIMAL_AP)

    no_boundary = check_anti_patterns("falando de mindsethacker hoje", ap)
    assert no_boundary["regex_vocab_pass"] is True

    with_boundary = check_anti_patterns("falando de mindset hacker hoje", ap)
    assert with_boundary["regex_vocab_pass"] is False


def test_check_anti_patterns_unidecode_normalization() -> None:
    """'jornada' / 'Jornada' / accented variants all match canonical 'Jornada'."""
    ap = load_anti_patterns(MINIMAL_AP)

    lower = check_anti_patterns("comecei a jornada hoje", ap)
    assert lower["regex_vocab_pass"] is False

    cap = check_anti_patterns("Comecei a Jornada hoje", ap)
    assert cap["regex_vocab_pass"] is False

    accented = check_anti_patterns("comecei a jornadá hoje", ap)
    assert accented["regex_vocab_pass"] is False


def test_canonical_catches_rhetorical_question_hooks() -> None:
    """Regression test 2026-05-19: real pipeline gerou v01 com hook
    'Voce ja se perguntou quantos minutos voce perde...' que regex literal
    'Perdi N horas' nao pegava. Patterns adicionados: variacoes interrogativas.
    """
    ap = load_anti_patterns(CANONICAL_AP)

    rhetorical = "Voce ja se perguntou quantos minutos voce perde por semana?\nresto"
    assert check_anti_patterns(rhetorical, ap)["regex_hooks_pass"] is False

    time_waste = "Quantas horas voce gasta atualizando dashboards?\nresto"
    assert check_anti_patterns(time_waste, ap)["regex_hooks_pass"] is False

    pause_think = "Voce ja parou pra pensar nisso?\nresto"
    assert check_anti_patterns(pause_think, ap)["regex_hooks_pass"] is False


def test_canonical_catches_fake_link_shorteners() -> None:
    """Regression test 2026-05-19: LLM as vezes inventa shorteners
    `lnkd.in/<token>` ou `bit.ly/<token>`. Vocab regex pega.
    """
    ap = load_anti_patterns(CANONICAL_AP)

    fake_lnkd = "Texto qualquer\n\nVeja mais: https://lnkd.in/gZBcrJbr"
    assert check_anti_patterns(fake_lnkd, ap)["regex_vocab_pass"] is False

    fake_bitly = "Texto qualquer\n\nLink: bit.ly/abc123"
    assert check_anti_patterns(fake_bitly, ap)["regex_vocab_pass"] is False


def test_canonical_catches_salva_esse_post_clickbait() -> None:
    """Regression test 2026-05-19: padrao clickbait 'Salva esse post' /
    'Salve esse post' apareceu em prompts de save-for-later.
    """
    ap = load_anti_patterns(CANONICAL_AP)

    salva = "Texto qualquer\n\nSalva esse post pra consultar depois"
    assert check_anti_patterns(salva, ap)["regex_vocab_pass"] is False

    salve = "Texto qualquer\n\nSalve esse post pra quando precisar"
    assert check_anti_patterns(salve, ap)["regex_vocab_pass"] is False


def test_check_anti_patterns_handles_first_2_lines_with_blank() -> None:
    """If line 2 is blank, hook on line 3 NOT flagged (first 2 lines literal).

    Edge case documented per D-2b-05: 'first 2 lines' is split(lines)[:2],
    not 'first 2 non-blank lines'.
    """
    ap = load_anti_patterns(MINIMAL_AP)
    draft = "Linha 1\n\nPerdi 3 horas no proximo paragrafo"
    result = check_anti_patterns(draft, ap)
    assert result["regex_hooks_pass"] is True
