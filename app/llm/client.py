"""Gateway unico pro Anthropic SDK (D-2b-01, D-2b-02, D-2b-03).

Pontos chave (PROJECT.md + RESEARCH.md):
  - **D-2b-01:** todos os estagios usam `claude-sonnet-4-6`. Migrar pontualmente
    pra Haiku 4.5 em P6 se calibracao mostrar valor pro rewriter.
  - **D-2b-02:** prompt cache ephemeral 5min (sem extended 1h).
  - **D-2b-03:** 3 blocos cacheados via `cache_control`:
      1. system_md (prompts/<stage>.md)
      2. few_shot_md (situacao.json.top_k_posts ou None)
      3. anti_patterns_md (templates/anti_patterns.md ou None)
    Ordem importa pra cache hit. user_prompt vai em `messages` (volatil, NAO cacheado).

Pitfalls cobertos:
  - Timeout default do SDK = 10 min. Sobrescrevemos pra 60s (RESEARCH §Pitfall 2).
  - ANTHROPIC_API_KEY lido via os.environ (NUNCA argv — T-2b-01).
  - KeyError ruidoso aponta pro .env (security best practice).
"""
from __future__ import annotations

import os
from typing import Any

from anthropic import Anthropic
from dotenv import load_dotenv
from pydantic import BaseModel

# Carrega .env automaticamente no import. Idempotente, no-op se arquivo nao existe.
# Necessario pra que `os.environ.get("LLM_BACKEND")` veja o backend escolhido em
# `.env` sem o usuario precisar exportar via shell toda sessao.
load_dotenv()

_TIMEOUT_S: float = 60.0
_MODEL: str = "claude-sonnet-4-6"  # D-2b-01


def get_anthropic_client() -> Anthropic:
    """Retorna SDK client configurado.

    Le `ANTHROPIC_API_KEY` do env (SDK pega automaticamente). Override de timeout
    pra 60s (Pitfall: default 10min e alto demais pro nosso caso de uso).

    Raises:
        KeyError: se ANTHROPIC_API_KEY nao esta em os.environ. Mensagem aponta .env.
    """
    if "ANTHROPIC_API_KEY" not in os.environ:
        raise KeyError(
            "ANTHROPIC_API_KEY ausente. Configure em .env (template em .env.example). "
            "NUNCA passe via CLI argv (T-2b-01)."
        )
    return Anthropic(timeout=_TIMEOUT_S)


def cached_message(
    *,
    stage: str,
    system_md: str,
    few_shot_md: str | None,
    anti_patterns_md: str | None,
    user_prompt: str,
    schema: type[BaseModel] | None = None,
    max_tokens: int = 4096,
    client: Anthropic | None = None,
) -> tuple[Any, dict[str, int]]:
    """Chamada unica com prompt caching nos 3 blocos canonicos.

    Backend dispatch via env var `LLM_BACKEND`:
      - `anthropic` (default): chama Anthropic Sonnet 4.6 com prompt cache real
        (D-2b-01..03). Custo: ~$0.27/run pipeline completo.
      - `ollama`: delega pra `app.llm.ollama_client.cached_message_ollama` —
        backend local gratis (qwen2.5:7b default). Sem prompt cache nativo;
        latencia maior (5-30s/call). Same interface, same return shape.

    Args:
        stage: nome do estagio (auditavel; nao afeta API call).
        system_md: prompt-base do estagio (sempre cacheado, ALWAYS presente).
        few_shot_md: top-K posts ou None (cacheado se nao-vazio).
        anti_patterns_md: templates/anti_patterns.md ou None (cacheado se nao-vazio).
        user_prompt: parte volatil da chamada (NAO cacheado).
        schema: se dado, chama `messages.parse(output_format=schema)` e retorna parsed_output.
                Caso contrario, chama `messages.create` e retorna response.content[0].text.
        max_tokens: limite de tokens na resposta.
        client: instancia Anthropic injetada (testes). Se None, cria via get_anthropic_client().
                IGNORADO quando LLM_BACKEND=ollama (Ollama tem seu proprio client).

    Returns:
        Tupla (resultado, usage_dict):
            - resultado: str (modo text) OU parsed_output (modo schema)
            - usage_dict: {cache_read_input_tokens, cache_creation_input_tokens,
                          input_tokens, output_tokens}
            Quando backend=ollama, cache_read/creation sao sempre 0.

    Excecoes do SDK (APIConnectionError, RateLimitError, APIStatusError) propagam —
    callers (estagios) tratam per RESEARCH §Code Examples Ex 3.
    """
    backend = os.environ.get("LLM_BACKEND", "anthropic").lower()
    if backend == "ollama":
        # Import lazy: ollama_client importa o SDK 'ollama'; nao queremos forcar
        # dep instalado quando user so usa anthropic.
        from app.llm.ollama_client import cached_message_ollama

        return cached_message_ollama(
            stage=stage,
            system_md=system_md,
            few_shot_md=few_shot_md,
            anti_patterns_md=anti_patterns_md,
            user_prompt=user_prompt,
            schema=schema,
            max_tokens=max_tokens,
            client=None,  # ollama_client tem seu proprio default
        )
    if backend != "anthropic":
        raise ValueError(
            f"LLM_BACKEND='{backend}' invalido. Use 'anthropic' (default) ou 'ollama'."
        )

    cli = client if client is not None else get_anthropic_client()

    # Constroi system_blocks na ordem D-2b-03; cada um com cache_control ephemeral.
    system_blocks: list[dict[str, Any]] = [
        {"type": "text", "text": system_md, "cache_control": {"type": "ephemeral"}}
    ]
    if few_shot_md:
        system_blocks.append(
            {"type": "text", "text": few_shot_md, "cache_control": {"type": "ephemeral"}}
        )
    if anti_patterns_md:
        system_blocks.append(
            {
                "type": "text",
                "text": anti_patterns_md,
                "cache_control": {"type": "ephemeral"},
            }
        )

    kwargs: dict[str, Any] = {
        "model": _MODEL,
        "max_tokens": max_tokens,
        "system": system_blocks,
        "messages": [{"role": "user", "content": user_prompt}],
    }

    if schema is not None:
        kwargs["output_format"] = schema
        response = cli.messages.parse(**kwargs)
        result: Any = response.parsed_output
    else:
        response = cli.messages.create(**kwargs)
        result = response.content[0].text

    u = response.usage
    usage: dict[str, int] = {
        "cache_read_input_tokens": getattr(u, "cache_read_input_tokens", 0) or 0,
        "cache_creation_input_tokens": getattr(u, "cache_creation_input_tokens", 0) or 0,
        "input_tokens": u.input_tokens,
        "output_tokens": u.output_tokens,
    }

    return result, usage
