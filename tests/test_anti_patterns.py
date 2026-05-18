"""Tests for app/critic/anti_patterns.py (parser + regex check).

Wave 0 stub: real tests authored in Plan D (P2b-04) — VALIDATION.md §"Per-Task Verification Map".
The single placeholder test below ensures pytest collection resolves before module exists.
"""
from __future__ import annotations

import pytest

anti_patterns = pytest.importorskip("app.critic.anti_patterns")


def test_module_collects_when_present() -> None:
    """Placeholder — skipped via importorskip while module unimplemented."""
    assert hasattr(anti_patterns, "__name__")


# Real tests added in Plan D — see VALIDATION.md §"Per-Task Verification Map"
