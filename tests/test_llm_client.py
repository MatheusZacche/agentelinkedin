"""Testes do gateway LLM (app/llm/client.py).

Cobre 9 comportamentos do `cached_message` + `get_anthropic_client`:
  1. cache_control nos 3 blocos system na ordem certa (system -> few_shot -> anti_patterns)
  2. cache_control marker presente no bloco few_shot quando nao-vazio (DRAFT-02 cache)
  3. Omite blocos quando few_shot_md / anti_patterns_md sao None
  4. Branch texto: retorna (str, usage_dict) quando schema=None
  5. Branch parse: retorna (parsed_output, usage_dict) quando schema dado
  6. usage_dict tem as 4 chaves (cache_read, cache_creation, input, output)
  7. Usa model="claude-sonnet-4-6" (D-2b-01)
  8. Anthropic instanciado com timeout=60.0 (Pitfall: default 10min)
  9. get_anthropic_client raises KeyError se ANTHROPIC_API_KEY ausente

Tests use mock_anthropic_client fixture (added in tests/conftest.py Task 6).
Module pulled via importorskip until app/llm/client.py exists.
"""
from __future__ import annotations

from typing import Any

import pytest
from pydantic import BaseModel

llm_client = pytest.importorskip("app.llm.client")


class _SchemaUnderTest(BaseModel):
    field: str


# ---------------------------------------------------------------------------
# cache_control placement (D-2b-03 — 3 cached blocks)
# ---------------------------------------------------------------------------


def test_cache_control_in_system_blocks(mock_anthropic_client: Any) -> None:
    """`system` deve ser list de 3 dicts, cada um com cache_control ephemeral.
    Ordem: system_md primeiro, few_shot_md segundo, anti_patterns_md terceiro.
    user_prompt vai em `messages` (NAO em system), sem cache_control."""
    mock_anthropic_client.messages.set_next("strategist_proposes_carreira")

    _, _ = llm_client.cached_message(
        stage="strategist",
        system_md="SYSTEM",
        few_shot_md="FEW_SHOT",
        anti_patterns_md="ANTI",
        user_prompt="USER",
        client=mock_anthropic_client,
    )

    call = mock_anthropic_client.messages._call_log[-1]
    system_blocks = call["kwargs"]["system"]
    assert isinstance(system_blocks, list)
    assert len(system_blocks) == 3
    assert system_blocks[0]["text"] == "SYSTEM"
    assert system_blocks[1]["text"] == "FEW_SHOT"
    assert system_blocks[2]["text"] == "ANTI"
    for block in system_blocks:
        assert block["cache_control"] == {"type": "ephemeral"}

    # user_prompt em messages, sem cache_control
    messages = call["kwargs"]["messages"]
    assert messages == [{"role": "user", "content": "USER"}]


def test_cache_control_in_few_shot_block(mock_anthropic_client: Any) -> None:
    """O segundo bloco system equivale a few_shot_md e tem cache_control marker."""
    mock_anthropic_client.messages.set_next("strategist_proposes_carreira")

    _, _ = llm_client.cached_message(
        stage="copywriter",
        system_md="SYS",
        few_shot_md="TOP-K POSTS",
        anti_patterns_md=None,
        user_prompt="prompt",
        client=mock_anthropic_client,
    )

    call = mock_anthropic_client.messages._call_log[-1]
    blocks = call["kwargs"]["system"]
    assert blocks[1]["text"] == "TOP-K POSTS"
    assert blocks[1]["cache_control"] == {"type": "ephemeral"}


def test_omits_cached_blocks_when_none(mock_anthropic_client: Any) -> None:
    """few_shot_md=None + anti_patterns_md=None -> system tem so 1 bloco."""
    mock_anthropic_client.messages.set_next("strategist_proposes_carreira")

    _, _ = llm_client.cached_message(
        stage="strategist",
        system_md="ONLY-SYSTEM",
        few_shot_md=None,
        anti_patterns_md=None,
        user_prompt="user",
        client=mock_anthropic_client,
    )

    call = mock_anthropic_client.messages._call_log[-1]
    assert len(call["kwargs"]["system"]) == 1
    assert call["kwargs"]["system"][0]["text"] == "ONLY-SYSTEM"


# ---------------------------------------------------------------------------
# return shape — text vs parsed
# ---------------------------------------------------------------------------


def test_returns_text_branch_when_no_schema(mock_anthropic_client: Any) -> None:
    """schema=None -> chama messages.create, retorna (str, usage_dict)."""
    mock_anthropic_client.messages.set_next("strategist_proposes_carreira")

    text, usage = llm_client.cached_message(
        stage="strategist",
        system_md="s",
        few_shot_md=None,
        anti_patterns_md=None,
        user_prompt="u",
        client=mock_anthropic_client,
        schema=None,
    )

    assert isinstance(text, str)
    assert text  # nao vazio
    assert isinstance(usage, dict)
    # Verifica que foi messages.create (NAO parse)
    call = mock_anthropic_client.messages._call_log[-1]
    assert call["method"] == "create"


def test_returns_parsed_branch_when_schema_given(mock_anthropic_client: Any) -> None:
    """schema dado -> chama messages.parse(output_format=schema), retorna parsed_output."""
    mock_anthropic_client.messages.set_next("critic_pass")

    parsed, usage = llm_client.cached_message(
        stage="critic",
        system_md="s",
        few_shot_md=None,
        anti_patterns_md=None,
        user_prompt="u",
        client=mock_anthropic_client,
        schema=_SchemaUnderTest,
    )

    # Foi messages.parse com output_format
    call = mock_anthropic_client.messages._call_log[-1]
    assert call["method"] == "parse"
    assert call["kwargs"]["output_format"] is _SchemaUnderTest
    assert isinstance(usage, dict)
    # parsed deve ser o dict do fixture (parsed_output)
    assert parsed is not None


def test_usage_dict_shape(mock_anthropic_client: Any) -> None:
    """usage dict tem exatamente as 4 chaves canonicas."""
    mock_anthropic_client.messages.set_next("strategist_proposes_carreira")

    _, usage = llm_client.cached_message(
        stage="strategist",
        system_md="s",
        few_shot_md=None,
        anti_patterns_md=None,
        user_prompt="u",
        client=mock_anthropic_client,
    )

    assert set(usage.keys()) == {
        "cache_read_input_tokens",
        "cache_creation_input_tokens",
        "input_tokens",
        "output_tokens",
    }


# ---------------------------------------------------------------------------
# model + timeout config
# ---------------------------------------------------------------------------


def test_uses_claude_sonnet_4_6_model(mock_anthropic_client: Any) -> None:
    """kwargs ao SDK contem model='claude-sonnet-4-6' (D-2b-01)."""
    mock_anthropic_client.messages.set_next("strategist_proposes_carreira")

    _, _ = llm_client.cached_message(
        stage="strategist",
        system_md="s",
        few_shot_md=None,
        anti_patterns_md=None,
        user_prompt="u",
        client=mock_anthropic_client,
    )

    call = mock_anthropic_client.messages._call_log[-1]
    assert call["kwargs"]["model"] == "claude-sonnet-4-6"


def test_overrides_default_timeout_to_60s(monkeypatch: pytest.MonkeyPatch) -> None:
    """Anthropic constructor chamado com timeout=60.0 (RESEARCH Pitfall: default 10min)."""
    captured: dict[str, Any] = {}

    class _FakeMessages:
        def create(self, **kw: Any) -> Any:
            raise RuntimeError("should not be called in this test")

        def parse(self, **kw: Any) -> Any:
            raise RuntimeError("should not be called in this test")

    class _FakeAnthropic:
        def __init__(self, **kwargs: Any) -> None:
            captured["kwargs"] = kwargs
            self.messages = _FakeMessages()

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr("app.llm.client.Anthropic", _FakeAnthropic)

    cli = llm_client.get_anthropic_client()
    assert captured["kwargs"].get("timeout") == 60.0
    assert cli is not None


def test_get_anthropic_client_raises_when_env_var_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """KeyError quando ANTHROPIC_API_KEY ausente (mensagem cita .env)."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(KeyError, match=r"\.env"):
        llm_client.get_anthropic_client()
