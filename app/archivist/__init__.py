"""Archivist (P6 LEARN-01) — persiste drafts approved + predicted_engagement.

Quando o usuario aprova um draft via `python -m app.archivist approve --run X
--draft v0N`, o archivist:
  1. Le drafts/v0N.md (text)
  2. Le scores/v0N.json (predicted_engagement, anti_pattern_pass)
  3. Le strategy.md (pilar, hook_pattern)
  4. INSERT em drafts table com status='approved'
  5. Atualiza run.json (global status='approved', stage archivist=ok)

`publish --draft-id N --url <linkedin-url>` move pra status='published' e
grava published_url pra performance_analyst correlacionar +7d depois.
"""
from app.archivist.archive import (
    approve_draft,
    publish_draft,
)

__all__ = ["approve_draft", "publish_draft"]
