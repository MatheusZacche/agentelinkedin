"""Copywriter stage package — N=5 LLM calls com cache compartilhado.

Modulos:
  - generation: DraftReport dataclass + generate_drafts (orquestracao N calls).
  - draft_writer: render_few_shot (top-K formatting) + write_draft (atomic MD).
  - __main__: CLI thin (defer guard + 5-draft loop + manifest update).
"""
