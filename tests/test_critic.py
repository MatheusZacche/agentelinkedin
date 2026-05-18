"""Tests for app/critic/critic.py (LLM scoring with Pydantic schema).

Wave 0 stub: real tests authored in Plan D (P2b-04) — VALIDATION.md.
"""
from __future__ import annotations

import pytest

critic = pytest.importorskip("app.critic.critic")


def test_module_collects_when_present() -> None:
    """Placeholder — skipped via importorskip while module unimplemented."""
    assert hasattr(critic, "__name__")


# Real tests added in Plan D — see VALIDATION.md §"Per-Task Verification Map"
