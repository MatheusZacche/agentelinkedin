"""Pydantic models for messages.parse() output_format (CRIT-01..05).

Per RESEARCH §Code Examples Ex 2 (lines 940-958). The critic prompt asks for
JSON conforming to `CriticOutput`; `messages.parse(output_format=CriticOutput)`
guarantees the response either matches this schema or raises ValidationError
(propagated to the CLI which marks the stage failed).

Notes:
- DimensionScore.score is constrained to [0.0, 1.0] (Pydantic Field ge/le).
  Out-of-range LLM outputs trigger ValidationError per T-2b-17.
- edit_notes is required but may be an empty list (T-2b-18 acceptance: empty
  list = "no specific notes; rewriter falls back to general improvement").
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class DimensionScore(BaseModel):
    """A single scored dimension with rationale.

    Dimensions:
      - voice_match (CRIT-02)
      - hook_strength (CRIT-03 — judged on first 2 lines only)
      - specificity
      - predicted_engagement (D-2b-13 — informational only in v1)
    """

    score: float = Field(ge=0.0, le=1.0)
    rationale: str


class AntiPatternBreakdown(BaseModel):
    """LLM-judged half of the anti-pattern gate (D-2b-05).

    The deterministic regex half (hooks + vocab) lives in
    `app.critic.anti_patterns.check_anti_patterns`. The final
    `anti_pattern_pass` field on `ScoreReport` is the AND of:
      - regex_hooks_pass
      - regex_vocab_pass
      - llm_struct_pass (this field)
    """

    llm_struct_pass: bool
    llm_struct_rationale: str


class CriticOutput(BaseModel):
    """Top-level critic LLM response (CRIT-01..04 + needs_revision/edit_notes).

    The CLI uses this schema with messages.parse() so the SDK validates the
    LLM's JSON shape before returning. Bad shapes raise ValidationError —
    caller marks stage failed (no partial score file written for that draft).
    """

    anti_pattern_breakdown: AntiPatternBreakdown
    voice_match: DimensionScore
    hook_strength: DimensionScore
    specificity: DimensionScore
    predicted_engagement: DimensionScore
    needs_revision: bool
    edit_notes: list[str]
