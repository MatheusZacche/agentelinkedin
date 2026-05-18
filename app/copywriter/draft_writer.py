"""Draft file writer + few-shot renderer (DRAFT-04 file location + Pitfall 7).

Modulos puros (sem chamada LLM):
  - `render_few_shot(top_k_posts)`: formata os top-K posts do autor como
    markdown para servir de few-shot cached. Limita a 5 posts (engagement
    desc), trunca texto a 500 chars.
  - `write_draft(draft, out_path)`: serializa DraftReport via python-frontmatter
    e escreve atomicamente. Pitfall 7: `created_at` SEMPRE como str (defensive).

DRAFT-04: drafts saved to `data/runs/<slug>/drafts/v0N.md`. Caller (CLI)
constroi o path; este modulo apenas escreve.
"""
from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

import frontmatter

from app.scrapers.atomic import write_text_atomic

_MAX_FEW_SHOT_POSTS = 5
_TEXT_TRUNCATE_CHARS = 500


def render_few_shot(top_k_posts: Any) -> str:
    """Renderiza top-K posts como markdown numerado para o few-shot cached.

    Ordena desc por `engagement_rate`, pega os primeiros 5, e formata como:

        # Top-K posts do autor (few-shot — engagement_rate mostrado)

        ## Post 1 (engagement_rate: 4.61)
        [texto truncado a 500 chars + "..." se maior]

        ## Post 2 (engagement_rate: 3.92)
        [texto]

    Args:
        top_k_posts: lista/tupla de dicts. Cada dict tem `text` (str) e
            `engagement_rate` (float). Outros campos sao ignorados.

    Returns:
        String markdown. Vazia se input vazio (copywriter procede sem few-shot
        nesse caso degenerado).
    """
    if not top_k_posts:
        return ""

    posts = list(top_k_posts)
    # Sort desc por engagement_rate (default 0.0 se ausente)
    posts.sort(key=lambda p: float(p.get("engagement_rate", 0.0) or 0.0), reverse=True)
    posts = posts[:_MAX_FEW_SHOT_POSTS]

    lines = ["# Top-K posts do autor (few-shot — engagement_rate mostrado)\n"]
    for i, p in enumerate(posts, start=1):
        text = str(p.get("text", "") or "")
        if len(text) > _TEXT_TRUNCATE_CHARS:
            text = text[:_TEXT_TRUNCATE_CHARS] + "..."
        engagement = float(p.get("engagement_rate", 0.0) or 0.0)
        lines.append(f"## Post {i} (engagement_rate: {engagement:.2f})")
        lines.append(text)
        lines.append("")  # blank line between posts

    return "\n".join(lines).rstrip() + "\n"


def write_draft(draft: Any, out_path: Path) -> None:
    """Escreve um DraftReport como markdown com frontmatter YAML, atomicamente.

    Pitfall 7: `created_at` precisa ser string serializavel em YAML — defensive
    `str(...)` cobre o caso de DraftReport receber datetime accidentalmente.

    Args:
        draft: DraftReport instance (frozen dataclass de
            `app.copywriter.generation`). Body via `draft.body`.
        out_path: caminho absoluto pro arquivo .md.
    """
    # Build metadata dict via asdict (drops body to content)
    meta = asdict(draft)
    body = str(meta.pop("body", ""))

    # Defensive: created_at must be str (Pitfall 7)
    if "created_at" in meta:
        meta["created_at"] = str(meta["created_at"])

    post = frontmatter.Post(content=body, **meta)
    text = frontmatter.dumps(post)

    write_text_atomic(out_path, text)
