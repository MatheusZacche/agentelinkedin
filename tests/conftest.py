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


def _dict_to_namespace(value: Any) -> Any:
    """Recursively convert nested dicts to SimpleNamespace for attr access.

    Used for messages.parse() parsed_output emulation (Plan 02B-04 critic).
    The real Pydantic CriticOutput instance supports attribute access at all
    depths (parsed.anti_pattern_breakdown.llm_struct_pass). Fixtures store
    parsed_output as plain JSON dicts; this helper makes attribute access work
    without forcing every test to import the Pydantic class.

    Leaves lists of strings alone; recurses into list-of-dicts (e.g.,
    edit_notes: list[str] stays a list, but nested structured items would
    be converted).
    """
    if isinstance(value, dict):
        return SimpleNamespace(**{k: _dict_to_namespace(v) for k, v in value.items()})
    if isinstance(value, list):
        return [_dict_to_namespace(v) for v in value]
    return value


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
        # Recursive nested-namespace conversion (Plan 02B-04 addition) so that
        # downstream callers can use parsed.anti_pattern_breakdown.llm_struct_pass
        # just like a real Pydantic model. List-of-strings (edit_notes) is left
        # alone. Backwards-compatible: prior tests that read parsed_output were
        # dict-indexing it; those tests have been updated or never accessed it
        # (the regression gate from Plan 02B-03 confirms this is safe).
        msg.parsed_output = _dict_to_namespace(fixture["parsed_output"])
    return msg


class _FakeMessages:
    """Replaces Anthropic().messages — pre-loadable via set_next(fixture_name).

    Logs each call to ._call_log so tests can assert on cache_control placement,
    model id, etc.

    Two pre-load modes (set per test, mutually exclusive in practice):
      - `set_next(name)`: single-shot, returns the same fixture on every call
        until set_next is called again. Backwards-compatible (used by Plan 02B-02
        strategist tests).
      - `set_next_queue([names])`: FIFO queue, returns each fixture once, in
        order. After queue exhausts, falls back to `_pending` (single-shot
        behavior). Used by Plan 02B-03 copywriter tests (5 distinct LLM calls).
    """

    def __init__(self) -> None:
        self._call_log: list[dict[str, Any]] = []
        self._pending: str = "strategist_proposes_carreira"
        self._pending_queue: list[str] = []

    def set_next(self, fixture_name: str) -> None:
        """Pre-load the fixture to return on the next create/parse call."""
        self._pending = fixture_name

    def set_next_queue(self, names: list[str]) -> None:
        """Pre-load a FIFO queue of fixture names — one per call, in order.

        Use for tests that exercise multiple LLM calls in a single test (e.g.,
        copywriter N=5 generation). When the queue empties, calls fall back to
        whatever was last set via `set_next` (or the default).
        """
        self._pending_queue = list(names)

    def _next_fixture_name(self) -> str:
        """Pop from queue if non-empty, else fall back to single-shot pending."""
        if self._pending_queue:
            return self._pending_queue.pop(0)
        return self._pending

    def create(self, **kwargs: Any) -> _FakeMessage:
        self._call_log.append({"method": "create", "kwargs": kwargs})
        return _build_fake_response(_load_fixture(self._next_fixture_name()))

    def parse(self, **kwargs: Any) -> _FakeMessage:
        self._call_log.append({"method": "parse", "kwargs": kwargs})
        return _build_fake_response(_load_fixture(self._next_fixture_name()))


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

    Also forces LLM_BACKEND=anthropic in case the shell/env has it set to ollama;
    backend dispatch in cached_message() should hit the Anthropic branch.
    """
    fake = FakeAnthropic()
    monkeypatch.setattr("anthropic.Anthropic", lambda **kw: fake)
    monkeypatch.setattr("app.llm.client.Anthropic", lambda **kw: fake)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-used-mocked")
    monkeypatch.setenv("LLM_BACKEND", "anthropic")
    return fake


# ---------------------------------------------------------------------------
# Ollama mocking infra (post-P2b, free-backend integration) — used by
# tests/test_ollama_client.py and any stage test that opts into ollama backend.
#
# Mirrors the Anthropic fake pattern but targets ollama.Client.chat() shape.
# ---------------------------------------------------------------------------


class _FakeOllamaChatResponse(dict):
    """Mimics ollama.chat response — dict with message.content + usage counters."""


def _build_fake_ollama_response(fixture: dict[str, Any]) -> _FakeOllamaChatResponse:
    """Build an Ollama-shaped response from the SAME fixture format used for Anthropic.

    Reuses tests/fixtures/llm_responses/*.json — content[0].text becomes message.content;
    parsed_output (when present) is JSON-serialized into message.content (matches
    Ollama format='json' behavior which returns JSON text in message.content).

    Token mapping:
      - input_tokens -> prompt_eval_count
      - output_tokens -> eval_count
      - cache_read/creation: not represented (Ollama has no prompt cache)
    """
    u = fixture.get("usage", {})

    # Choose content source: if fixture has parsed_output (schema path), serialize
    # it as JSON. Otherwise use content[0].text (free-text path).
    if "parsed_output" in fixture:
        content_text = json.dumps(fixture["parsed_output"], ensure_ascii=False)
    else:
        blocks = fixture.get("content", [])
        content_text = blocks[0]["text"] if blocks else ""

    return _FakeOllamaChatResponse(
        model=fixture.get("model", "qwen2.5:7b"),
        message={"role": "assistant", "content": content_text},
        done=True,
        done_reason="stop",
        prompt_eval_count=u.get("input_tokens", 0),
        eval_count=u.get("output_tokens", 0),
    )


class _FakeOllamaChat:
    """Replaces ollama.Client().chat — pre-loadable via set_next(fixture_name).

    Same surface area as _FakeMessages: set_next, set_next_queue, _call_log.
    Reuses tests/fixtures/llm_responses/*.json so fixtures are backend-agnostic.
    """

    def __init__(self) -> None:
        self._call_log: list[dict[str, Any]] = []
        self._pending: str = "strategist_proposes_carreira"
        self._pending_queue: list[str] = []

    def set_next(self, fixture_name: str) -> None:
        self._pending = fixture_name

    def set_next_queue(self, names: list[str]) -> None:
        self._pending_queue = list(names)

    def _next_fixture_name(self) -> str:
        if self._pending_queue:
            return self._pending_queue.pop(0)
        return self._pending

    def __call__(self, **kwargs: Any) -> _FakeOllamaChatResponse:
        """Ollama Client.chat is called as a method; this makes the fake callable."""
        self._call_log.append({"method": "chat", "kwargs": kwargs})
        return _build_fake_ollama_response(_load_fixture(self._next_fixture_name()))


class FakeOllamaClient:
    """Replaces ollama.Client — ignores constructor kwargs (host, timeout)."""

    def __init__(self, **kwargs: Any) -> None:
        self._init_kwargs = kwargs
        self.chat = _FakeOllamaChat()


@pytest.fixture
def mock_ollama_client(monkeypatch: pytest.MonkeyPatch) -> FakeOllamaClient:
    """Replace ollama.Client with FakeOllamaClient and force LLM_BACKEND=ollama.

    Tests pre-load fixtures via `fake.chat.set_next('fixture_name')` BEFORE
    each call. Inspect `fake.chat._call_log` to assert on system text composition,
    model id, format=json flag, etc.

    Fixtures live in tests/fixtures/llm_responses/ and are SHARED with the
    Anthropic mock — parsed_output is JSON-serialized into message.content
    when present (matches Ollama format='json' behavior).
    """
    fake = FakeOllamaClient()
    # ollama.Client is imported lazily inside app/llm/ollama_client.py, but
    # the module itself imports `import ollama` at top. Patching `ollama.Client`
    # (the attribute, not the class) means any subsequent `ollama.Client(...)`
    # call returns our fake.
    monkeypatch.setattr("app.llm.ollama_client.ollama.Client", lambda **kw: fake)
    monkeypatch.setenv("LLM_BACKEND", "ollama")
    return fake
