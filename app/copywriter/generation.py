"""Copywriter orchestration: N=5 LLM calls com shared cache (DRAFT-01..04).

Implements:
  - DRAFT-01: copywriter recebe strategy + situacao.top_k_posts + brief_text
  - DRAFT-02: top-K injetado como SEGUNDO bloco system com cache_control
  - DRAFT-03: N=5 chamadas LLM produzem drafts com angulos distintos via
    per-call `angle_hint` no user_prompt
  - DRAFT-04: drafts retornados como DraftReport frozen dataclass; CLI escreve
    em `data/runs/<slug>/drafts/v0N.md` via draft_writer.write_draft

Cache strategy (D-2b-03 + D-2b-13):
  Call 1: cache_creation_input_tokens > 0 (escreve cache)
  Calls 2..5: cache_read_input_tokens > 0 (cache hits, ~10x mais barato)

Charter (PROJECT.md):
  - Honesto: nao inventa numero; se strategy.md nao traz, usa cena/observacao.
  - Pode recusar: angle_hint inviavel -> sinaliza no body em vez de generico.
  - Mostra raciocinio: `angle` declarado no frontmatter (DIFERENTE em cada draft).
  - Pessimista: produz solido sabendo que critic vai criticar.
  - Tom sobrio: PT-BR direto, sem hype, sem travessao.
"""
from __future__ import annotations

import functools
import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import frontmatter
import yaml

log = logging.getLogger("copywriter")

from app.copywriter.draft_writer import render_few_shot
from app.llm.client import cached_message

_PROMPT_PATH = Path("prompts/copywriter.md")
_ANTI_PATTERNS_PATH = Path("templates/anti_patterns.md")

# DRAFT-03 mechanism: per-call angle hints garantem que 5 chamadas LLM
# produzam 5 angulos distintos. Ordem corresponde a v01..v05.
_DEFAULT_ANGLE_HINTS: tuple[str, ...] = (
    "numero concreto (X dashboards, N reunioes, T minutos de refresh)",
    "cena temporal especifica (ate fevereiro X, hoje Y — ponto de virada)",
    "comparacao antes vs depois (1 mes atras eu nao sabia, hoje desenhei N)",
    "tres aprendizados nominais com exemplo (cada um ancorado em situacao real)",
    "pergunta especifica ancorada em cena (qual foi a metrica que voce so entendeu apos errar?)",
)


@dataclass(frozen=True)
class DraftReport:
    """Frozen dataclass — uma variacao de draft gerada pelo copywriter.

    Mirrors frontmatter de drafts/v0N.md (DRAFT-04 schema, 8 campos canonicos).
    `body` carrega o texto PT-BR do post (apos frontmatter); nao e parte do
    schema do frontmatter mas e necessario pra escrita no arquivo.
    """

    draft_id: str  # "v01" .. "v05"
    angle: str  # frase descrevendo este angulo especifico (distinto dos outros)
    framework: str  # herdado de strategy.framework
    hook_type: str  # numero_especifico | cena_temporal | comparacao_antes_depois | ...
    predicted_score: float  # [0,1] estimativa do proprio copywriter
    created_at: str  # ISO 8601 com TZ (Pitfall 7: SEMPRE str, nao datetime)
    iteration: int = 0  # 0 = original, 1+ = rewrite passes (REFI-02)
    parent_draft: str | None = None  # v0N do parent quando iteration > 0
    body: str = ""  # PT-BR text do post


@functools.lru_cache(maxsize=1)
def _load_prompt() -> str:
    """Cache leitura do prompt no primeiro hit."""
    return _PROMPT_PATH.read_text(encoding="utf-8")


@functools.lru_cache(maxsize=1)
def _load_anti_patterns() -> str:
    """Cache leitura do anti_patterns.md."""
    return _ANTI_PATTERNS_PATH.read_text(encoding="utf-8")


def _build_user_prompt(
    strategy: dict[str, Any],
    brief_text: str | None,
    angle_idx: int,
    total: int,
    draft_id: str,
) -> str:
    """Monta user_prompt: strategy resumo + angle hint per-call + brief opcional + cmd.

    O angle_hint e o mecanismo DRAFT-03: cada uma das N chamadas LLM recebe um
    hint diferente, forcando 5 angulos distintos.
    """
    hint = (
        _DEFAULT_ANGLE_HINTS[angle_idx]
        if angle_idx < len(_DEFAULT_ANGLE_HINTS)
        else f"variacao livre #{angle_idx + 1}"
    )

    pilar = strategy.get("pilar", "(n/a)")
    angulo_geral = strategy.get("angulo", "(n/a)")
    framework = strategy.get("framework", "BAB")
    hook_type = strategy.get("hook_type", "(n/a)")
    raw_created = strategy.get("created_at", "")
    today_str = str(raw_created)[:10] if raw_created else "(sem data)"

    parts = [
        f"# Contexto temporal",
        f"Hoje e {today_str}. NAO invente datas, meses ou referencias temporais "
        "especificas que nao venham do briefing ou do top-K. Se precisar de "
        "tempo passado, use referencias relativas ('mes passado', "
        "'recentemente', 'ultimas semanas').",
        "",
        f"# Strategy do strategist",
        f"- pilar: {pilar}",
        f"- angulo geral: {angulo_geral}",
        f"- framework: {framework}",
        f"- hook_type sugerido: {hook_type}",
        "",
        f"# Angulo hint para esta variacao (#{angle_idx + 1} de {total})",
        hint,
        "",
    ]

    if brief_text:
        parts.extend(
            [
                "# Briefing fornecido pelo usuario",
                brief_text,
                "",
            ]
        )

    parts.extend(
        [
            f"# Tarefa",
            f"Gere o draft {draft_id} agora. Frontmatter `draft_id: {draft_id}`. "
            "Respeite o angle hint acima — angulo distinto das outras variacoes. "
            "Hook concreto nas 2 primeiras linhas. PT-BR, sem travessao, "
            "600-1500 caracteres.",
        ]
    )
    return "\n".join(parts)


def _parse_draft_response(
    text: str, draft_id: str, now: datetime, framework_fallback: str
) -> DraftReport:
    """Parseia resposta do LLM (frontmatter MD) -> DraftReport.

    Defesas:
      - draft_id e created_at SEMPRE overridos pelo caller (LLM pode emitir
        valores divergentes; trust caller).
      - Campos numericos castados defensivamente.
      - iteration default 0, parent_draft default None (DRAFT-04 schema).
      - Frontmatter YAML invalido (modelos pequenos as vezes emitem `:` em
        valores sem aspas): fallback usa o texto todo como body + defaults
        nos meta fields. Pipeline continua em vez de crashar (D-2b-05).
    """
    try:
        post = frontmatter.loads(text)
        meta = dict(post.metadata)
        body = post.content
    except (yaml.YAMLError, yaml.scanner.ScannerError) as exc:
        log.warning(
            "frontmatter YAML invalido em %s (%s) — usando body integral + meta default",
            draft_id,
            exc.__class__.__name__,
        )
        meta = {}
        body = text

    angle = str(meta.get("angle", "(sem angulo)"))
    framework = str(meta.get("framework", framework_fallback))
    hook_type = str(meta.get("hook_type", "(n/a)"))
    predicted_score = float(meta.get("predicted_score", 0.0) or 0.0)
    iteration_raw = meta.get("iteration", 0)
    iteration = int(iteration_raw) if iteration_raw is not None else 0

    parent_raw = meta.get("parent_draft", None)
    if parent_raw in (None, "null", "None", ""):
        parent_draft: str | None = None
    else:
        parent_draft = str(parent_raw)

    return DraftReport(
        draft_id=draft_id,  # caller's authority (DRAFT-04 enumeration)
        angle=angle,
        framework=framework,
        hook_type=hook_type,
        predicted_score=predicted_score,
        created_at=now.isoformat(),  # Pitfall 7: ISO string, not datetime
        iteration=iteration,
        parent_draft=parent_draft,
        body=body,
    )


def generate_drafts(
    *,
    strategy: dict[str, Any],
    situacao: dict[str, Any],
    brief_text: str | None,
    n: int = 5,
    now: datetime,
    llm_client: Any | None = None,
) -> list[DraftReport]:
    """Gera N variacoes de draft via N chamadas LLM com cache compartilhado.

    Mecanica de cache (D-2b-03 + D-2b-13):
      - system_md (prompts/copywriter.md): cached.
      - few_shot_md (rendered top-K): cached. Se vazio, omitido (None).
      - anti_patterns_md (templates/anti_patterns.md): cached.
      - user_prompt: VOLATIL — muda em cada call (angle_hint per i).

    Chamada 1 escreve cache; chamadas 2..N leem cache (verificavel via
    `usage.cache_read_input_tokens > 0`).

    Args:
        strategy: dict com pilar/angulo/framework/hook_type (vem de strategy.md
            frontmatter parse no caller).
        situacao: dict de situacao.json (precisamos de `top_k_posts`).
        brief_text: opcional, briefing do usuario (D-2b-11).
        n: numero de drafts (default 5 — DRAFT-03).
        now: tz-aware datetime injetado pelo caller (testabilidade).
        llm_client: Anthropic instance injetado pra testes; None -> default.

    Returns:
        Lista de N DraftReport instances com draft_id v01..v0N.

    Raises:
        Excecoes do SDK propagam (caller __main__ trata como _EXIT_FAILED).
    """
    system_md = _load_prompt()

    # Few-shot rendering: vazio -> None pra evitar bloco vazio no cache.
    top_k = situacao.get("top_k_posts", []) or []
    few_shot_rendered = render_few_shot(top_k)
    few_shot_md: str | None = few_shot_rendered if few_shot_rendered else None

    anti_patterns_md = _load_anti_patterns()
    framework_fallback = str(strategy.get("framework", "BAB"))

    drafts: list[DraftReport] = []
    for i in range(n):
        draft_id = f"v{i + 1:02d}"
        user_prompt = _build_user_prompt(
            strategy=strategy,
            brief_text=brief_text,
            angle_idx=i,
            total=n,
            draft_id=draft_id,
        )

        text, _usage = cached_message(
            stage="copywriter",
            system_md=system_md,
            few_shot_md=few_shot_md,
            anti_patterns_md=anti_patterns_md,
            user_prompt=user_prompt,
            client=llm_client,
        )

        drafts.append(
            _parse_draft_response(
                text=text,
                draft_id=draft_id,
                now=now,
                framework_fallback=framework_fallback,
            )
        )

    return drafts
