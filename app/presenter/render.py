"""Pure-Python PT-BR markdown renderer for the presenter stage (PRES-02).

Implements CONTEXT.md schema lines 297-327 (top-3 section format) plus the
fallback header (lines 329-332) when no draft passed anti_pattern_pass.

PT-BR no-travessao convention:
  - Em-dash is allowed in section headers (`## #N — v0X (...)`) — that template
    is a fixed structural separator, not author-generated body content.
  - Body text (rationale lines, score breakdown bullets) NEVER uses em-dash;
    score-breakdown lines use `:` and parenthesized rationale instead.

CLAUDE.md global rule: "Sem travessao na escrita PT-BR".
"""
from __future__ import annotations

from app.presenter.ranking import RankedDraft


_HEADER_TEMPLATE = "# Drafts pra publicar — {slug}\n\n"
_STRATEGY_LINE = "Pilar: {pilar} | Angulo: {angulo} | Framework: {framework}\n\n"
_FALLBACK_HEADER = (
    "## Nenhum draft passou anti_pattern_pass apos 3 iters\n\n"
    "Os 3 drafts mais proximos seguem abaixo. Sugestao: rode "
    "`python -m app.copywriter --regenerate` pra novas variacoes ou edite manualmente.\n\n"
)


def _checkmark(passed: bool) -> str:
    """Visual mark for anti_pattern_pass in score breakdown."""
    return "OK" if passed else "X"


def _render_section(rank: int, draft: RankedDraft, *, is_top: bool) -> str:
    """Render one ranked section: header + rationale + body + score breakdown.

    Em-dash usage:
      - Section header (`## #N — v0X (...)`) IS the only place an em-dash
        appears (structural template literal).
      - Score breakdown uses `:` + `(rationale)` form — never an em-dash.
      - Trailing `---` is a horizontal rule (markdown structural element).
    """
    rationale_label = (
        "**Por que este e o melhor:**"
        if is_top
        else "**Por que esta variacao:**"
    )
    rationale = draft.rationale_one_liner or "(sem rationale disponivel)"

    header = (
        f"## #{rank} — {draft.draft_id} "
        f"(predicted_engagement: {draft.predicted_engagement:.2f}, "
        f"voice_match: {draft.voice_match:.2f})\n\n"
    )

    rationale_line = f"{rationale_label} {rationale}\n\n"

    body_block = draft.body.rstrip("\n") + "\n\n"

    breakdown = (
        "### Score breakdown (informativo)\n"
        f"- voice_match: {draft.voice_match:.2f}\n"
        f"- hook_strength: {draft.hook_strength:.2f}\n"
        f"- specificity: {draft.specificity:.2f}\n"
        f"- predicted_engagement: {draft.predicted_engagement:.2f}\n"
        f"- anti_pattern_pass: {_checkmark(draft.anti_pattern_pass)}\n\n"
        "---\n\n"
    )

    return header + rationale_line + body_block + breakdown


def render_presented_md(
    *,
    run_slug: str,
    strategy_meta: dict,
    ranked: list[RankedDraft],
    is_fallback: bool = False,
) -> str:
    """Render the full PT-BR presented.md body (PRES-02).

    Schema per CONTEXT.md lines 297-327:
      # Drafts pra publicar — <slug>

      Pilar: ... | Angulo: ... | Framework: ...

      [optional fallback header when is_fallback=True]

      ## #1 — v0X (predicted_engagement: X.XX, voice_match: Y.YY)
      **Por que este e o melhor:** <rationale>
      <body>
      ### Score breakdown (informativo)
      - ...
      ---
      ## #2 — ...

    Args:
        run_slug: the run identifier (frontmatter `slug` from strategy.md).
        strategy_meta: dict with pilar/angulo/framework (other keys ignored).
        ranked: list of RankedDraft (may be fewer than 3).
        is_fallback: True when no draft passed anti_pattern_pass (CONTEXT
            lines 329-332). Injects the warning + regenerate suggestion.

    Returns:
        Full markdown document as a single str (UTF-8 safe for PT-BR accents).
    """
    parts: list[str] = []
    parts.append(_HEADER_TEMPLATE.format(slug=run_slug))
    parts.append(
        _STRATEGY_LINE.format(
            pilar=strategy_meta.get("pilar", "(n/a)"),
            angulo=strategy_meta.get("angulo", "(n/a)"),
            framework=strategy_meta.get("framework", "(n/a)"),
        )
    )

    if is_fallback:
        parts.append(_FALLBACK_HEADER)

    for i, draft in enumerate(ranked, start=1):
        parts.append(_render_section(i, draft, is_top=(i == 1)))

    return "".join(parts)
