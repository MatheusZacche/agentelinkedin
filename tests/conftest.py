"""Shared pytest fixtures for the test suite."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

FIXTURES = Path(__file__).parent / "fixtures" / "llm_responses"


@pytest.fixture()
def fresh_db(tmp_path: Path) -> Path:
    """Provision an empty DB with the current schema applied. Per-test isolation."""
    db = tmp_path / "test.sqlite3"
    schema_sql = Path("app/db/schema.sql").read_text(encoding="utf-8")
    conn = sqlite3.connect(db)
    conn.executescript(schema_sql)
    conn.commit()
    conn.close()
    return db


# ---------------------------------------------------------------------------
# LLM mocking infra (P2b T6) — used by tests/test_llm_client.py +
# tests/test_strategist.py / test_copywriter.py / etc. once those land.
#
# Pattern per RESEARCH §Pattern F (verified docs.anthropic.com Message shape).
# ---------------------------------------------------------------------------


def _load_fixture(name: str) -> dict[str, Any]:
    """Load tests/fixtures/llm_responses/<name>.json as dict."""
    path = FIXTURES / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8"))


class _FakeUsage(SimpleNamespace):
    """Mimics anthropic.types.Usage (attribute access on token counts)."""


class _FakeMessage(SimpleNamespace):
    """Mimics anthropic.types.Message (attribute access on .content, .usage, .parsed_output)."""

    def to_dict(self) -> dict[str, Any]:
        return self.__dict__


def _build_fake_response(fixture: dict[str, Any]) -> _FakeMessage:
    """Build a _FakeMessage matching SDK Message shape from a fixture dict."""
    u = fixture.get("usage", {})
    usage = _FakeUsage(
        input_tokens=u.get("input_tokens", 0),
        output_tokens=u.get("output_tokens", 0),
        cache_read_input_tokens=u.get("cache_read_input_tokens", 0),
        cache_creation_input_tokens=u.get("cache_creation_input_tokens", 0),
    )
    content = [SimpleNamespace(**block) for block in fixture.get("content", [])]
    msg = _FakeMessage(
        id=fixture.get("id", "msg_test_001"),
        role="assistant",
        model=fixture.get("model", "claude-sonnet-4-6"),
        stop_reason=fixture.get("stop_reason", "end_turn"),
        content=content,
        usage=usage,
    )
    if "parsed_output" in fixture:
        # Stored as plain dict; critic tests use dict indexing (per CONTEXT schema).
        msg.parsed_output = fixture["parsed_output"]
    return msg


class _FakeMessages:
    """Replaces Anthropic().messages — pre-loadable via set_next(fixture_name).

    Logs each call to ._call_log so tests can assert on cache_control placement,
    model id, etc.
    """

    def __init__(self) -> None:
        self._call_log: list[dict[str, Any]] = []
        self._pending: str = "strategist_proposes_carreira"

    def set_next(self, fixture_name: str) -> None:
        """Pre-load the fixture to return on the next create/parse call."""
        self._pending = fixture_name

    def create(self, **kwargs: Any) -> _FakeMessage:
        self._call_log.append({"method": "create", "kwargs": kwargs})
        return _build_fake_response(_load_fixture(self._pending))

    def parse(self, **kwargs: Any) -> _FakeMessage:
        self._call_log.append({"method": "parse", "kwargs": kwargs})
        return _build_fake_response(_load_fixture(self._pending))


class FakeAnthropic:
    """Replaces the Anthropic SDK class — ignores constructor kwargs (timeout, etc.)."""

    def __init__(self, **kwargs: Any) -> None:
        self._init_kwargs = kwargs
        self.messages = _FakeMessages()


@pytest.fixture
def mock_anthropic_client(monkeypatch: pytest.MonkeyPatch) -> FakeAnthropic:
    """Replace Anthropic with FakeAnthropic in both `anthropic` and `app.llm.client`.

    Tests can pre-load fixtures via `fake.messages.set_next('fixture_name')` BEFORE
    each call to `cached_message`. After the call, inspect `fake.messages._call_log`
    to assert on cache_control placement, model id, etc.

    Also sets ANTHROPIC_API_KEY=test-key so that CLI flows which call
    `get_anthropic_client()` internally (instead of receiving an injected client)
    do not raise KeyError during mocked tests.
    """
    fake = FakeAnthropic()
    monkeypatch.setattr("anthropic.Anthropic", lambda **kw: fake)
    monkeypatch.setattr("app.llm.client.Anthropic", lambda **kw: fake)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-used-mocked")
    return fake
