"""Art Director — decide tipo de visual a partir do draft.

Stage opcional do pipeline (P4). Le draft body + frontmatter, chama LLM via
`app.llm.client.cached_message` com schema Pydantic, retorna sugestao.

Sem dependencia em fal.ai ou outro servico pago — Apenas decide CATEGORIA.
A geracao do asset em si fica a cargo de `app.visuals.carousel` (Pillow PDF,
free) ou `app.visuals.quote_card` (Pillow single-image, free, deferred v1).
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.llm.client import cached_message


VisualType = Literal["carousel", "quote-card", "no-visual"]
Tone = Literal["sobrio", "didatico", "provocativo", "celebrativo"]


class VisualDirection(BaseModel):
    """Output schema do art director — Pydantic enforce no LLM."""

    visual_type: VisualType
    slide_count: int = Field(ge=1, le=7)
    tone: Tone
    rationale: str

    @field_validator("slide_count")
    @classmethod
    def _validate_count_per_type(cls, v: int, info) -> int:
        """quote-card e no-visual obrigam slide_count=1."""
        visual_type = info.data.get("visual_type")
        if visual_type in {"quote-card", "no-visual"} and v != 1:
            raise ValueError(
                f"visual_type='{visual_type}' exige slide_count=1, recebido {v}"
            )
        if visual_type == "carousel" and v < 3:
            raise ValueError(
                f"visual_type='carousel' exige slide_count >= 3, recebido {v}"
            )
        return v


@dataclass(frozen=True)
class DraftInput:
    """Subset do DraftReport usado pelo art director."""

    body: str
    angle: str
    framework: str
    hook_type: str


_PROMPT_PATH = Path("prompts/art_director.md")


@lru_cache(maxsize=1)
def _load_prompt() -> str:
    return _PROMPT_PATH.read_text(encoding="utf-8")


def _build_user_prompt(draft: DraftInput) -> str:
    """Monta user prompt com metadata + body do draft."""
    return (
        f"## Draft a decidir\n\n"
        f"**Angulo:** {draft.angle}\n"
        f"**Framework:** {draft.framework}\n"
        f"**Hook type:** {draft.hook_type}\n"
        f"**Char count:** {len(draft.body)}\n\n"
        f"### Body\n\n{draft.body}\n\n"
        f"Retorne APENAS o JSON com visual_type, slide_count, tone, rationale."
    )


def decide_visual(draft: DraftInput) -> VisualDirection:
    """Chama LLM com schema VisualDirection; retorna instancia Pydantic.

    Raises:
        pydantic.ValidationError: se LLM emitir JSON invalido (visual_type
            fora do conjunto, slide_count inconsistente, etc).
    """
    result, _usage = cached_message(
        stage="art_director",
        system_md=_load_prompt(),
        few_shot_md=None,
        anti_patterns_md=None,
        user_prompt=_build_user_prompt(draft),
        schema=VisualDirection,
        max_tokens=512,
    )
    return result
