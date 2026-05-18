"""Presenter stage: pure-Python rank + render top-3 drafts (PRES-01..02).

Inputs: drafts/v*.md + scores/v*.json from a run dir.
Outputs: presented.md in PT-BR with top-3 ranked + score breakdown + rationale.

Pure-Python in v1 (no LLM call); prompts/presenter.md reserved for v2 rationale gen.
"""
