"""Tests for app/rewriter/rewriter.py (REFI-02 loop, max 3 iterations).

Wave 0 stub: real tests authored in Plan D (P2b-04) — VALIDATION.md.
"""
from __future__ import annotations

import pytest

rewriter = pytest.importorskip("app.rewriter.rewriter")


def test_module_collects_when_present() -> None:
    """Placeholder — skipped via importorskip while module unimplemented."""
    assert hasattr(rewriter, "__name__")


# Real tests added in Plan D — see VALIDATION.md §"Per-Task Verification Map"
