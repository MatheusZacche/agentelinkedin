"""Gateway pro Ollama (backend local, gratis — alternativa ao Anthropic).

Mimetiza a interface de `app.llm.client.cached_message()` pra que estagios
(strategist, copywriter, critic, rewriter) possam alternar backend via env var
`LLM_BACKEND=ollama` sem mudar codigo.

Diferencas estruturais vs Anthropic:
  - **Sem prompt caching nativo:** Ollama nao tem cache_control. Os 3 blocos
    (system_md + few_shot_md + anti_patterns_md) sao concatenados num unico
    system message separados por `\n\n---\n\n`. Modelo local fica em RAM, entao
    cache do prompt e implicito (sem latencia extra na reutilizacao).
  - **JSON schema branch:** usa `format='json'` (modo JSON forcado do Ollama) +
    parse manual + validacao Pydantic. Anthropic.messages.parse() entrega
    objeto Pydantic ja validado; aqui validamos no fluxo.
  - **Usage dict:** Ollama retorna `prompt_eval_count` + `eval_count`. Mapeamos
    pro mesmo shape do Anthropic com `cache_read=0` + `cache_creation=0` sempre.

Env vars:
  - `OLLAMA_MODEL` (default: "qwen2.5:7b") — modelo escolhido por: PT-BR robusto,
    JSON mode confiavel pro critic, cabe em 5GB RAM.
  - `OLLAMA_HOST` (default: None — SDK usa http://localhost:11434).

Pitfalls:
  - Latencia: cada call dura 5-30s (CPU) ou 1-3s (GPU). Pipeline full ~5-15min.
  - JSON malformado: modelos pequenos eventualmente quebram format='json';
    Pydantic ValidationError propaga (caller decide retry vs fail).
"""
from __future__ import annotations

import json
import os
import re
from typing import Any

import ollama
from pydantic import BaseModel

_DEFAULT_MODEL: str = "qwen2.5:7b"
_TIMEOUT_S: float = 120.0  # Ollama local pode ser lento; 2min por call


def get_ollama_client() -> ollama.Client:
    """Retorna client Ollama configurado.

    Le `OLLAMA_HOST` do env (default http://localhost:11434). Nao requer chave
    de API; servico precisa estar rodando localmente.

    Raises:
        ConnectionError: se Ollama service nao acessivel (caller deve dar
            erro pedagogico apontando pra `ollama serve` ou pra app tray).
    """
    host = os.environ.get("OLLAMA_HOST")
    if host:
        return ollama.Client(host=host, timeout=_TIMEOUT_S)
    return ollama.Client(timeout=_TIMEOUT_S)


_CODE_FENCE_RE = re.compile(
    r"^\s*```(?:[a-zA-Z0-9_+-]+)?\s*\n(.*?)\n```\s*",
    re.DOTALL,
)


def _maybe_unwrap_code_fence(text: str) -> str:
    """Strip outer ```lang\\n...\\n``` wrapper se modelo envelopou output todo.

    Modelos pequenos (qwen2.5:7b, llama3.1:8b, etc.) frequentemente respondem
    a prompts pedindo markdown wrapping a resposta em code fence (``` yaml,
    ``` markdown). Strategist/copywriter precisam de frontmatter cru, nao
    envelopado, pra `frontmatter.loads()` parsear.

    Heuristica:
      - Se text comeca com ```lang\\n (ou ``` sozinho) E tem ``` fechando
        depois, extrai o conteudo do PRIMEIRO bloco. Texto apos o close-fence
        e descartado (modelos as vezes adicionam "ou alternativamente..." depois).
      - Caso contrario, retorna texto original.

    Anthropic SDK nao precisa desse strip — Claude segue o prompt fielmente.
    Por isso o helper vive aqui no ollama_client.
    """
    match = _CODE_FENCE_RE.match(text)
    if match:
        return match.group(1)
    return text


def _build_system_text(
    system_md: str,
    few_shot_md: str | None,
    anti_patterns_md: str | None,
) -> str:
    """Concatena os 3 blocos canonicos num unico system message.

    Ordem importa pra coerencia do modelo (mesma do Anthropic D-2b-03):
      1. system_md (charter + role)
      2. few_shot_md (top-K posts, opcional)
      3. anti_patterns_md (catalog de proibicoes, opcional)

    Separador `\n\n---\n\n` ajuda modelos a tratarem cada bloco como secao
    distinta sem precisar de cache_control.
    """
    blocks: list[str] = [system_md]
    if few_shot_md:
        blocks.append(few_shot_md)
    if anti_patterns_md:
        blocks.append(anti_patterns_md)
    return "\n\n---\n\n".join(blocks)


def cached_message_ollama(
    *,
    stage: str,
    system_md: str,
    few_shot_md: str | None,
    anti_patterns_md: str | None,
    user_prompt: str,
    schema: type[BaseModel] | None = None,
    max_tokens: int = 4096,
    client: ollama.Client | None = None,
) -> tuple[Any, dict[str, int]]:
    """Chamada unica pro Ollama com mesma interface de cached_message (Anthropic).

    Args:
        stage: nome do estagio (auditavel; nao afeta API call).
        system_md: prompt-base do estagio (sempre presente).
        few_shot_md: top-K posts ou None (concatenado se nao-vazio).
        anti_patterns_md: catalog de anti-patterns ou None (concatenado se nao-vazio).
        user_prompt: parte volatil da chamada (vai em `messages` como user).
        schema: se dado, forca format='json' + parseia + valida com Pydantic;
                retorna instance do schema. Caso contrario, retorna texto puro.
        max_tokens: limite de tokens na resposta (mapeia pra options.num_predict).
        client: instancia Ollama injetada (testes). Se None, cria via get_ollama_client().

    Returns:
        Tupla (resultado, usage_dict):
            - resultado: str (modo text) OU instancia Pydantic (modo schema)
            - usage_dict: {cache_read_input_tokens (always 0),
                          cache_creation_input_tokens (always 0),
                          input_tokens, output_tokens}

    Raises:
        ollama.ResponseError: erro do servidor Ollama (modelo nao baixado, etc).
        pydantic.ValidationError: schema branch + JSON mal-formado pelo LLM.
        json.JSONDecodeError: schema branch + resposta nao-JSON.
        ConnectionError: Ollama service nao acessivel.
    """
    cli = client if client is not None else get_ollama_client()
    model = os.environ.get("OLLAMA_MODEL", _DEFAULT_MODEL)

    system_text = _build_system_text(system_md, few_shot_md, anti_patterns_md)

    messages: list[dict[str, str]] = [
        {"role": "system", "content": system_text},
        {"role": "user", "content": user_prompt},
    ]

    options: dict[str, Any] = {"num_predict": max_tokens}

    chat_kwargs: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "options": options,
    }

    if schema is not None:
        # Ollama 0.6+: `format` aceita schema dict; modelos pequenos sao mais
        # confiaveis com `format='json'` + parse + Pydantic validate.
        chat_kwargs["format"] = "json"

    response = cli.chat(**chat_kwargs)
    content: str = response["message"]["content"]

    if schema is not None:
        # Pode levantar JSONDecodeError ou ValidationError — propaga pro caller.
        # Tambem unwrap code fence caso modelo ignore `format='json'` e wrap em ```.
        payload = json.loads(_maybe_unwrap_code_fence(content))
        result: Any = schema.model_validate(payload)
    else:
        # Text branch: modelos pequenos as vezes envelopam markdown em
        # ```yaml/```md fences. Strip se presente pra strategist/copywriter
        # parserem frontmatter sem erros.
        result = _maybe_unwrap_code_fence(content)

    usage: dict[str, int] = {
        "cache_read_input_tokens": 0,
        "cache_creation_input_tokens": 0,
        "input_tokens": int(response.get("prompt_eval_count", 0) or 0),
        "output_tokens": int(response.get("eval_count", 0) or 0),
    }

    return result, usage
