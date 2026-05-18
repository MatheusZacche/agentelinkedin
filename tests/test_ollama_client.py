"""Tests for app/llm/ollama_client.py — local LLM backend (free alternative).

Mirrors the shape of tests/test_llm_client.py but targets the Ollama gateway.
Fixtures live in tests/fixtures/llm_responses/ (shared with Anthropic mock —
the conftest fixture builder adapts shape per backend).
"""
from __future__ import annotations

import json

import pytest
from pydantic import BaseModel

from app.llm.ollama_client import (
    _build_system_text,
    _maybe_unwrap_code_fence,
    cached_message_ollama,
)


# ---------------------------------------------------------------------------
# _maybe_unwrap_code_fence — pure helper for small-model output normalization
# ---------------------------------------------------------------------------


def test_unwrap_code_fence_strips_yaml_block() -> None:
    text = "```yaml\n---\nslug: abc\n---\nbody\n```"
    assert _maybe_unwrap_code_fence(text) == "---\nslug: abc\n---\nbody"


def test_unwrap_code_fence_strips_no_lang_tag() -> None:
    text = "```\nplain content\n```"
    assert _maybe_unwrap_code_fence(text) == "plain content"


def test_unwrap_code_fence_passes_through_when_no_fence() -> None:
    text = "---\nslug: abc\n---\nbody"
    assert _maybe_unwrap_code_fence(text) == text


def test_unwrap_code_fence_discards_content_after_close_fence() -> None:
    """If model writes second alternative after closing fence, we keep only first block."""
    text = "```yaml\n---\nslug: a\n---\n```\n\nOr alternatively:\n```yaml\n---\nslug: b\n---\n```"
    out = _maybe_unwrap_code_fence(text)
    assert "slug: a" in out
    assert "slug: b" not in out


# ---------------------------------------------------------------------------
# _build_system_text — pure function (no mock needed)
# ---------------------------------------------------------------------------


def test_build_system_text_concatenates_three_blocks_in_order() -> None:
    out = _build_system_text("SYS", "FEW", "ANTI")
    assert out == "SYS\n\n---\n\nFEW\n\n---\n\nANTI"


def test_build_system_text_omits_few_shot_when_none() -> None:
    out = _build_system_text("SYS", None, "ANTI")
    assert out == "SYS\n\n---\n\nANTI"


def test_build_system_text_omits_anti_patterns_when_none() -> None:
    out = _build_system_text("SYS", "FEW", None)
    assert out == "SYS\n\n---\n\nFEW"


def test_build_system_text_only_system_md_when_others_none() -> None:
    out = _build_system_text("SYS", None, None)
    assert out == "SYS"


# ---------------------------------------------------------------------------
# cached_message_ollama — uses mock_ollama_client fixture
# ---------------------------------------------------------------------------


def test_cached_message_text_branch_returns_string(mock_ollama_client) -> None:
    mock_ollama_client.chat.set_next("strategist_proposes_carreira")
    result, usage = cached_message_ollama(
        stage="strategist",
        system_md="SYS",
        few_shot_md=None,
        anti_patterns_md=None,
        user_prompt="hi",
    )
    assert isinstance(result, str)
    assert len(result) > 0


def test_cached_message_text_branch_returns_usage_dict(mock_ollama_client) -> None:
    mock_ollama_client.chat.set_next("strategist_proposes_carreira")
    _, usage = cached_message_ollama(
        stage="strategist",
        system_md="SYS",
        few_shot_md=None,
        anti_patterns_md=None,
        user_prompt="hi",
    )
    assert usage["cache_read_input_tokens"] == 0
    assert usage["cache_creation_input_tokens"] == 0
    assert usage["input_tokens"] >= 0
    assert usage["output_tokens"] >= 0


def test_cached_message_passes_concatenated_system_text(mock_ollama_client) -> None:
    mock_ollama_client.chat.set_next("strategist_proposes_carreira")
    cached_message_ollama(
        stage="strategist",
        system_md="SYS",
        few_shot_md="FEW",
        anti_patterns_md="ANTI",
        user_prompt="hi",
    )
    call = mock_ollama_client.chat._call_log[-1]
    messages = call["kwargs"]["messages"]
    assert messages[0]["role"] == "system"
    assert "SYS" in messages[0]["content"]
    assert "FEW" in messages[0]["content"]
    assert "ANTI" in messages[0]["content"]
    assert messages[1]["role"] == "user"
    assert messages[1]["content"] == "hi"


def test_cached_message_omits_format_when_no_schema(mock_ollama_client) -> None:
    mock_ollama_client.chat.set_next("strategist_proposes_carreira")
    cached_message_ollama(
        stage="strategist",
        system_md="SYS",
        few_shot_md=None,
        anti_patterns_md=None,
        user_prompt="hi",
    )
    call = mock_ollama_client.chat._call_log[-1]
    assert "format" not in call["kwargs"]


def test_cached_message_sets_format_json_when_schema_given(mock_ollama_client) -> None:
    class _S(BaseModel):
        field: str

    captured: dict = {}

    def fake_chat(**kwargs):
        captured["kwargs"] = kwargs
        return {
            "message": {"role": "assistant", "content": '{"field": "x"}'},
            "prompt_eval_count": 1,
            "eval_count": 1,
        }

    mock_ollama_client.chat = fake_chat  # type: ignore[assignment]
    cached_message_ollama(
        stage="critic",
        system_md="SYS",
        few_shot_md=None,
        anti_patterns_md=None,
        user_prompt="hi",
        schema=_S,
    )
    assert captured["kwargs"].get("format") == "json"


def test_cached_message_schema_branch_returns_pydantic_instance(mock_ollama_client) -> None:
    """When schema given, returns Pydantic instance parsed from JSON content."""

    class _Simple(BaseModel):
        ok: bool
        note: str

    # Build a fixture-like dict on the fly — but we need a stored fixture file.
    # Use a tiny inline approach: monkeypatch the fake to return a known JSON.
    payload = {"ok": True, "note": "hello"}
    # Override by setting the queue with a custom payload via fake.chat directly.
    # Easier: stash JSON into one of the existing fixtures by reusing structure.
    # The conftest fake uses parsed_output if present; otherwise content[0].text.
    # We'll inject by direct monkeypatch of the chat method for this single test.
    captured: dict = {}

    def fake_chat(**kwargs):
        captured["kwargs"] = kwargs
        return {
            "model": "qwen2.5:7b",
            "message": {"role": "assistant", "content": json.dumps(payload)},
            "done": True,
            "done_reason": "stop",
            "prompt_eval_count": 10,
            "eval_count": 5,
        }

    mock_ollama_client.chat = fake_chat  # type: ignore[assignment]

    result, _ = cached_message_ollama(
        stage="test",
        system_md="SYS",
        few_shot_md=None,
        anti_patterns_md=None,
        user_prompt="hi",
        schema=_Simple,
    )
    assert isinstance(result, _Simple)
    assert result.ok is True
    assert result.note == "hello"


def test_cached_message_uses_default_model_when_env_unset(
    mock_ollama_client, monkeypatch
) -> None:
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    mock_ollama_client.chat.set_next("strategist_proposes_carreira")
    cached_message_ollama(
        stage="strategist",
        system_md="SYS",
        few_shot_md=None,
        anti_patterns_md=None,
        user_prompt="hi",
    )
    call = mock_ollama_client.chat._call_log[-1]
    assert call["kwargs"]["model"] == "qwen2.5:7b"


def test_cached_message_respects_ollama_model_env(
    mock_ollama_client, monkeypatch
) -> None:
    monkeypatch.setenv("OLLAMA_MODEL", "llama3.1:8b")
    mock_ollama_client.chat.set_next("strategist_proposes_carreira")
    cached_message_ollama(
        stage="strategist",
        system_md="SYS",
        few_shot_md=None,
        anti_patterns_md=None,
        user_prompt="hi",
    )
    call = mock_ollama_client.chat._call_log[-1]
    assert call["kwargs"]["model"] == "llama3.1:8b"


def test_cached_message_passes_max_tokens_as_num_predict(mock_ollama_client) -> None:
    mock_ollama_client.chat.set_next("strategist_proposes_carreira")
    cached_message_ollama(
        stage="strategist",
        system_md="SYS",
        few_shot_md=None,
        anti_patterns_md=None,
        user_prompt="hi",
        max_tokens=2048,
    )
    call = mock_ollama_client.chat._call_log[-1]
    assert call["kwargs"]["options"]["num_predict"] == 2048


def test_cached_message_schema_branch_raises_on_invalid_json(mock_ollama_client) -> None:
    class _S(BaseModel):
        field: str

    def fake_chat(**kwargs):
        return {
            "message": {"role": "assistant", "content": "not valid json{"},
            "prompt_eval_count": 1,
            "eval_count": 1,
        }

    mock_ollama_client.chat = fake_chat  # type: ignore[assignment]
    with pytest.raises(json.JSONDecodeError):
        cached_message_ollama(
            stage="test",
            system_md="SYS",
            few_shot_md=None,
            anti_patterns_md=None,
            user_prompt="hi",
            schema=_S,
        )


# ---------------------------------------------------------------------------
# Backend dispatch test — verifies cached_message() in app.llm.client routes
# correctly when LLM_BACKEND=ollama is set.
# ---------------------------------------------------------------------------


def test_backend_dispatch_routes_to_ollama_when_env_set(mock_ollama_client) -> None:
    """When LLM_BACKEND=ollama (set by mock_ollama_client fixture), the unified
    cached_message() from app.llm.client should delegate to the Ollama backend
    instead of calling Anthropic.
    """
    from app.llm.client import cached_message

    mock_ollama_client.chat.set_next("strategist_proposes_carreira")
    result, usage = cached_message(
        stage="strategist",
        system_md="SYS",
        few_shot_md=None,
        anti_patterns_md=None,
        user_prompt="hi",
    )
    # Successful return + Ollama-shaped usage (cache fields are zero)
    assert isinstance(result, str)
    assert usage["cache_read_input_tokens"] == 0
    assert usage["cache_creation_input_tokens"] == 0
    # Verify the call actually went through the Ollama fake
    assert len(mock_ollama_client.chat._call_log) == 1


def test_backend_dispatch_raises_on_unknown_backend(monkeypatch) -> None:
    from app.llm.client import cached_message

    monkeypatch.setenv("LLM_BACKEND", "gpt5_imaginary")
    with pytest.raises(ValueError, match="LLM_BACKEND='gpt5_imaginary' invalido"):
        cached_message(
            stage="x",
            system_md="SYS",
            few_shot_md=None,
            anti_patterns_md=None,
            user_prompt="hi",
        )
