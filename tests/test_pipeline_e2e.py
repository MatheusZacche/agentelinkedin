"""End-to-end pipeline tests (5 stages mocked happy path + live API smoke).

Wave 0 stub: real tests authored in Plan E (P2b-05) — VALIDATION.md.

Two test sets live here:
  - test_pipeline_e2e_mocked_happy_path: 5 stages with mocked LLM (default).
  - test_pipeline_e2e_live_real_api: gated by @pytest.mark.live (paid, opt-in).
"""
from __future__ import annotations

import pytest

# Wave 0: only depends on app.strategist.strategy (first stage to land in Plan B).
strategy = pytest.importorskip("app.strategist.strategy")


def test_pipeline_e2e_mocked_happy_path() -> None:
    """Placeholder — full mocked pipeline assertion added in Plan E."""
    pytest.skip("Plan E: pipeline E2E (mocked) — VALIDATION.md")


@pytest.mark.live
def test_pipeline_e2e_live_real_api() -> None:
    """Paid smoke against real Anthropic API — verifies prompt caching + model id.

    Run with: pytest -m live tests/test_pipeline_e2e.py::test_pipeline_e2e_live_real_api
    """
    pytest.skip("Plan E: live API smoke — VALIDATION.md")


# Real tests added in Plan E — see VALIDATION.md §"Per-Task Verification Map"
