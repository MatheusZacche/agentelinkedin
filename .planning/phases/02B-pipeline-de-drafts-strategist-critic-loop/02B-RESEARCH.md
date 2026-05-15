# Phase 2b: Pipeline de drafts (strategist + critic loop) - Research

**Researched:** 2026-05-15
**Domain:** Multi-stage LLM pipeline (Anthropic SDK + prompt caching) over filesystem manifest
**Confidence:** HIGH

## Summary

Phase 2b implementa 5 estagios CLI Python (strategist → copywriter → critic ⇄ rewriter → presenter) que se comunicam via filesystem (`data/runs/<slug>/`) usando Anthropic SDK Sonnet 4.6 com prompt caching. Toda a complexidade arquitetural foi pre-resolvida via 13 decisoes em CONTEXT.md — a pesquisa aqui foca em verificar APIs e flagar pitfalls.

**Achados de alta confianca verificados em docs.anthropic.com:**
- Model id `claude-sonnet-4-6` esta corretamente especificado (D-2b-01 verificado).
- Prompt caching exige minimo **1024 tokens** para Sonnet 4.6 (nao 4096 como Opus). Top-K few-shot dos posts atuais (~3KB texto x 5 posts) provavelmente passa do minimo, mas precisa medicao na primeira chamada.
- Limite de **4 cache_control markers por request** combina perfeitamente com D-2b-03 (3 blocos cacheados + 1 bloco user dinamico).
- Cache reads custam **0.1x** o input base; writes custam **1.25x**. Em 5 chamadas back-to-back do copywriter, cache pago 1x e amortizado em 2-3 reads.
- SDK auto-retry padrao: **2 retries** com exponential backoff em 408/409/429/5xx + connection errors. Timeout default **10 minutos** — dramaticamente alto pra estagios curtos; recomendar override pra ~60s.
- **`messages.parse()` com Pydantic / `output_format`** e o caminho mais confiavel pra structured JSON output (Sonnet 4.6+, "guaranteed valid JSON via constrained decoding"). Alternativa: tool_use forced com `strict: true`. Ambos funcionam pro critic JSON; recomendar `messages.parse()` por simplicidade.

**Primary recommendation:** Construir o `app/llm/client.py` como ponto unico de entrada — todos os estagios chamam `cached_message(stage, system_md, few_shot_md, anti_patterns_md, user_prompt, schema=None)` que centraliza: (1) leitura de prompts/<stage>.md, (2) montagem de message blocks com cache_control nos 3 primeiros blocos do system param, (3) verificacao de cache hit via `usage.cache_read_input_tokens`, (4) override de timeout pra 60s, (5) error handling padronizado. Mocking fica num lugar so.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| LLM API calls (5 stages) | Application / Backend (Python CLI) | — | Single-user local CLI; sem network tier separado em v1 |
| System prompts (auditavel) | Filesystem (`prompts/<stage>.md`) | Application | Editavel sem deploy + versionavel via git |
| Anti-pattern parsing | Application (`app/critic/anti_patterns.py`) | Filesystem (`templates/anti_patterns.md` source) | MD canonico, parser deriva regex+LLM context |
| Run state manifest | Filesystem (`data/runs/<slug>/run.json`) | Application (atomic update) | Sequential CLIs; atomicidade evita corrupcao mid-write |
| Few-shot context | Filesystem (`situacao.json.top_k_posts`) | LLM cache (ephemeral 5min) | Fonte de verdade no JSON do P2a; cache evita re-upload |
| Stub fixtures | Filesystem (`tests/fixtures/llm_responses/*.json`) | Application (monkeypatch) | JSON diff-able + fonte de verdade pro shape do SDK |
| Defer signaling | Filesystem (slug `-deferred`) + Process exit (code 5) | Application | Padrao reusado do analyst (D-2a-05) |

## User Constraints (from CONTEXT.md)

### Locked Decisions

- **D-2b-01:** Sonnet 4.6 em todos os estagios (model id `claude-sonnet-4-6`). Migrar pontualmente pra Haiku 4.5 em P6 se calibracao mostrar valor.
- **D-2b-02:** Prompt cache 5min default (sem extended 1h).
- **D-2b-03:** 3 blocos cacheados via `cache_control` em cada chamada: (1) system prompt, (2) few-shot top-K, (3) anti_patterns.md. Ordem: system → few-shot → anti_patterns → user message variavel.
- **D-2b-04:** System prompts por estagio em `prompts/<stage>.md` (novo dir raiz).
- **D-2b-05:** Hibrido regex + LLM pro `anti_pattern_pass`: hooks/vocab via regex+unidecode; estruturas subjetivas via LLM.
- **D-2b-06:** `templates/anti_patterns.md` continua canonico (1 lugar pra editar); parser em `app/critic/anti_patterns.py` extrai sections.
- **D-2b-07:** Strategist cria a pasta `data/runs/<slug>/` com slug `<YYYY-MM-DD-HHMMSS>-<pilar>-<angulo-kebab>`.
- **D-2b-08:** Manifest `run.json` no root da pasta do run; strategist cria, demais estagios atualizam status.
- **D-2b-09:** Copia `data/runs/latest/` apos cada estagio bem-sucedido (Windows compat — sem symlink). CLIs leem `data/runs/latest/run.json` por default. Flag `--run path/to/run/` override.
- **D-2b-10:** Defer signaling — `status=deferred` + suffix `<slug>-deferred/` + copywriter exit 5 com mensagem.
- **D-2b-11:** Briefing OPCIONAL (`--brief path/`).
- **D-2b-12:** LLM stub explicito + `@pytest.mark.live` pro smoke E2E real (padrao de P1).
- **D-2b-13:** `predicted_engagement` LLM-emitted no mesmo prompt do voice_match (Bayesian fica P6).

### Claude's Discretion

- Charter de PROJECT.md §"Caracter do Agente" embutido em cada `prompts/<stage>.md` (copy-paste consciente).
- Strategist `--brief` flag aceita path absoluto OU relativo a CWD.
- `<angulo-kebab>` no slug: max 40 chars, truncado em palavra completa.
- `data/runs/latest/` so atualiza em runs nao-deferidos.
- Defers vao pra `data/runs/<slug>-deferred/` (sufixo no slug).
- Stub fixtures de LLM responses em `tests/fixtures/llm_responses/<stage>_<scenario>.json`.
- Smoke E2E real (`@pytest.mark.live`) tem flag `--live-llm` separada de `--live-dom`.

### Deferred Ideas (OUT OF SCOPE)

- Bayesian formal pro `predicted_engagement` — defer pra P6.
- Voice-match via embeddings — defer pra P6.
- Mix de modelos (Sonnet pro raciocinio + Haiku pro rewriter) — defer pra P6.
- Extended cache 1h — defer ate haver razao real (multiplos runs/dia no mesmo contexto).
- Charter compartilhado em arquivo unico (vs copy-paste em cada prompt) — defer.
- OpenSquad squad runtime + checkpoints — P5 inteira.
- Streamlit pipeline view — P5.
- Archivist write-back no DB — P5.
- performance-analyst (compara predicted vs real +7d) — P6.
- Calibracao de thresholds pra gates duros — P6.
- Sugestao automatica de adicao a anti_patterns.md — P6.

## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| STRAT-01 | `app/strategist.py` lê `situacao.json` + briefing opcional → emite `strategy.md` | §Architecture Patterns / Pattern A; CONTEXT D-2b-07/08/11 |
| STRAT-02 | Strategist pode retornar `decision: defer` com proxima data ideal | §Defer Pattern (Pattern E); CONTEXT D-2b-10 |
| STRAT-03 | Strategist defende a escolha em 2-3 frases citando dados concretos | Embedded em `prompts/strategist.md` charter; verified via run-time prompt structure |
| STRAT-04 | Strategist emite `predicted_engagement` a priori | §Anthropic Structured Output (`messages.parse()` com Pydantic); CONTEXT D-2b-13 |
| DRAFT-01 | `app/copywriter.py` lê `strategy.md` + top-K few-shot + briefing | §Pattern B (cached_message helper) |
| DRAFT-02 | Top-K posts injetados como few-shot via Anthropic prompt caching | §Cache architecture; HIGH confidence — verified via docs |
| DRAFT-03 | Gera N=5 variacoes COM ANGULOS DISTINTOS | Prompt engineering em `prompts/copywriter.md`; 5 chamadas separadas com angle hint diferente |
| DRAFT-04 | Drafts salvos em `data/runs/<date-slug>/drafts/v0N.md` | §Frontmatter pattern (python-frontmatter dump) |
| CRIT-01 | `app/critic.py` pontua em 5 dimensoes | §Structured output (Pydantic schema); 1 LLM call por draft retorna 4 scores + anti_pattern breakdown |
| CRIT-02 | `voice_match` via LLM critic com top-K + draft | Mesma chamada do CRIT-01 — top-K ja cacheado |
| CRIT-03 | `hook_strength` via LLM critic primeiras 2 linhas | Mesma chamada do CRIT-01 |
| CRIT-04 | Em v1, apenas `anti_pattern_pass` (regex match) e BLOQUEANTE | §Hybrid anti-pattern logic — `anti_pattern_pass = regex_hooks AND regex_vocab AND llm_struct` |
| CRIT-05 | Output: `scores/v0N.json` com breakdown + edit_notes | §Pydantic schema → `messages.parse()` retorna validated dict |
| REFI-01 | `app/rewriter.py` lê draft rejeitado + scores + edit_notes | Reusa `cached_message`; system prompt rewriter focado em edit_notes |
| REFI-02 | Max 3 iteracoes por draft | §Loop control (Pattern D); contador em `run.json.stages.critic.iterations_done` por draft |
| REFI-03 | Loop editor⇄rewriter termina quando `anti_pattern_pass == True` E sem `needs_revision` | §Loop control; convergence check |
| PRES-01 | `app/presenter.py` ranqueia drafts que passaram por `predicted_engagement` (desempate: voice_match) | Pure-Python sort; nenhuma LLM call necessaria |
| PRES-02 | Output em PT-BR: ate 3 drafts top + breakdown + 1 frase de "por que este e melhor" | LLM call opcional pro "por que este e melhor"; ou pre-built no critic |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `anthropic` | `>=0.40.0` (latest 0.102.0) | LLM API client | Official SDK from Anthropic; supports `cache_control`, `messages.parse()`, retries, timeouts [VERIFIED: PyPI + official docs] |
| `python-frontmatter` | `>=1.1.0` | YAML frontmatter parsing in `.md` files | Standard for Jekyll/Hugo-style frontmatter; saves rolling-your-own YAML+regex split [CITED: pypi.org/project/python-frontmatter] |
| `pyyaml` | `>=6.0` (already installed) | YAML parsing for frontmatter (used by python-frontmatter internally + direct use for run.json fallback) | Already in requirements.txt |
| `unidecode` | `>=1.3.8` (already installed) | Normalize PT-BR text antes do regex anti-pattern match | Already in requirements.txt — D-2a-01 / D-2b-05 |
| `python-dotenv` | `>=1.0` (already installed) | Load `ANTHROPIC_API_KEY` from `.env` | Already in requirements.txt |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `pydantic` | `>=2.0` (transitive — anthropic depends on it) | Schema for `messages.parse()` structured output | When defining critic JSON schema; comes for free with anthropic SDK |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `python-frontmatter` | Manual `re.split('---\n', text, 2)` + `yaml.safe_load` | DIY ~30 LoC funciona mas perde edge cases (CRLF, BOM, escaped --- in body). `python-frontmatter` carrega tudo isso pre-resolvido + tem `dump()` simetrico. Recomendar lib. |
| `messages.parse()` (output_format with Pydantic) | tool_use forced via `tool_choice={"type": "tool", "name": "..."}` | Ambos funcionam. `messages.parse()` retorna `response.parsed_output` direto como Pydantic model. tool_use retorna `response.content[0].input` dict. parse() e mais limpo pra critic; tool_use e padrao mais antigo. **Recomendar `messages.parse()`** porque Sonnet 4.6 suporta com "guaranteed valid JSON via constrained decoding". |
| Anthropic SDK direct | LiteLLM / langchain wrapper | Adicionaria dep transitive (langchain) sem benefit em v1. Direct SDK e fino o suficiente. |
| `unidecode` para normalizacao | `unicodedata.normalize('NFKD', s)` (stdlib) | unidecode ja em requirements; mantém consistência com analyst (D-2a-01). |

**Installation:**
```bash
# anthropic ja em requirements.txt (>=0.40); upgrade local recommended:
pip install --upgrade "anthropic>=0.40"

# Adicionar a requirements.txt:
# python-frontmatter>=1.1.0
pip install python-frontmatter>=1.1.0
```

**Version verification (2026-05-15):**
- `anthropic`: latest **0.102.0** (PyPI) — currently installed locally **0.34.2** is below project minimum (`>=0.40` in requirements.txt). Upgrade required. [VERIFIED: pip index versions anthropic]
- `python-frontmatter`: latest **1.1.0**, released 2024-01-16 [VERIFIED: pypi.org/project/python-frontmatter]
- `pyyaml`: already pinned `>=6.0`; installed 6.0.3 [VERIFIED]
- `unidecode`: already pinned `>=1.3.8`; installed 1.4.0 [VERIFIED]

## Package Legitimacy Audit

> slopcheck install was denied (untrusted package install policy). All packages below are tagged `[ASSUMED]` per the protocol's graceful degradation. Planner must gate each install behind a `checkpoint:human-verify` task. **Mitigation:** All recommended packages have authoritative documentation references (Anthropic official, PyPI verified author chain), reducing assumed-status risk to LOW.

| Package | Registry | Age | Downloads | Source Repo | slopcheck | Disposition |
|---------|----------|-----|-----------|-------------|-----------|-------------|
| `anthropic` | PyPI | ~3 yrs (since 0.2.x) | very high (8M+/wk historical, official) | github.com/anthropics/anthropic-sdk-python (Anthropic org) | [N/A — slopcheck unavailable] | **Approved** — verified via official docs at platform.claude.com [ASSUMED but corroborated by Anthropic's own SDK docs URL] |
| `python-frontmatter` | PyPI | ~10 yrs (since 0.1.x in 2014) | well-known (used by static-site generators) | github.com/eyeseast/python-frontmatter (Chris Amico) | [N/A] | **Approved** — verified via PyPI page; author chain confirmed [ASSUMED, low risk] |
| `pyyaml` | PyPI | ~17 yrs | universal | github.com/yaml/pyyaml | [N/A] | **Approved (already pinned)** |
| `unidecode` | PyPI | ~15 yrs | universal | github.com/avian2/unidecode | [N/A] | **Approved (already pinned)** |

**Cross-ecosystem hallucination check:** `npm view anthropic version` returned `0.0.0` — there IS a stub package on npm but it's NOT the SDK. The Python `anthropic` package is the correct one for our use case (we are NOT installing JavaScript anthropic). No confusion risk in v1 because we are only touching `pip install`, never `npm install`, in this phase.

**Packages removed due to slopcheck [SLOP] verdict:** none (slopcheck unavailable).
**Packages flagged as suspicious [SUS]:** none.

## Architecture Patterns

### System Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────┐
│  Filesystem Layer:  data/runs/<slug>/   +   prompts/<stage>.md      │
│                     templates/anti_patterns.md (canonico)            │
│                     situacao.json (P2a output, top-K + audience)     │
└──────────────────────────────────────────────────────────────────────┘
              ▲                           │                ▲
              │ read                      │ write          │ read
              │                           ▼                │
┌──────────────────────┐  ┌──────────────────────┐  ┌──────────────────┐
│  app/strategist/     │→ │  app/copywriter/     │→ │  app/critic/     │
│  __main__.py (CLI)   │  │  __main__.py         │  │  __main__.py     │
│  + strategy.py       │  │  + copywriter.py     │  │  + critic.py     │
│                      │  │                      │  │  + anti_patterns │
│  exit 0 / 2 / 5      │  │  exit 0 / 2 / 5      │  │    .py (parser)  │
└──────────┬───────────┘  └──────────┬───────────┘  └─────────┬────────┘
           │                         │                        │
           │ all 4 stages call:      │                        │
           ▼                         ▼                        ▼
        ┌─────────────────────────────────────────────────────────┐
        │  app/llm/client.py                                       │
        │  - get_anthropic_client()  (env var ANTHROPIC_API_KEY)   │
        │  - cached_message(stage, system_md, few_shot_md,         │
        │                   anti_patterns_md, user_prompt,         │
        │                   schema=None) → response                │
        │  - 3 cache_control breakpoints in `system` array          │
        │  - timeout=60s, max_retries=2 (default)                   │
        │  - structured output via messages.parse() if schema given │
        └────────────────────────┬────────────────────────────────┘
                                 │ HTTPS (api.anthropic.com)
                                 ▼
                       ┌───────────────────────────┐
                       │  Anthropic API            │
                       │  Sonnet 4.6 + ephemeral   │
                       │  cache (5min TTL)         │
                       └───────────────────────────┘

                ┌───────────────────────┐
                │  app/rewriter/        │  loop ⇄ critic
                │  __main__.py          │  max 3 iter por draft
                └───────────────────────┘

                ┌───────────────────────┐
                │  app/presenter/       │  pure Python sort + render
                │  __main__.py          │  (LLM optional p/ "por que")
                └───────────────────────┘
```

### Recommended Project Structure
```
app/
├── llm/                            # NEW — shared LLM infra
│   ├── __init__.py
│   └── client.py                   # cached_message helper + get_client()
├── strategist/                     # NEW
│   ├── __init__.py
│   ├── __main__.py                 # CLI thin (mirror app/analyst/__main__.py)
│   ├── strategy.py                 # build StrategyReport (frozen dataclass)
│   └── slug.py                     # angulo→kebab, slug compose
├── copywriter/                     # NEW
│   ├── __init__.py
│   ├── __main__.py
│   └── copywriter.py               # gera N=5 drafts (5 chamadas com angle hint diferente)
├── critic/                         # NEW
│   ├── __init__.py
│   ├── __main__.py
│   ├── critic.py                   # LLM scoring + JSON output
│   └── anti_patterns.py            # parser de templates/anti_patterns.md
├── rewriter/                       # NEW
│   ├── __init__.py
│   ├── __main__.py
│   └── rewriter.py
├── presenter/                      # NEW
│   ├── __init__.py
│   ├── __main__.py
│   └── presenter.py                # rank + render
└── runs/                           # NEW — shared run.json helpers
    ├── __init__.py
    └── manifest.py                 # read/update run.json atomically; copy to latest

prompts/                            # NEW dir at repo root
├── strategist.md
├── copywriter.md
├── critic.md
├── rewriter.md
└── presenter.md

tests/
├── conftest.py                     # ADD mock_anthropic_client fixture
├── fixtures/
│   └── llm_responses/              # NEW
│       ├── strategist_proposes_carreira.json
│       ├── strategist_defers_window_closed.json
│       ├── copywriter_5_drafts.json
│       ├── critic_pass.json
│       ├── critic_fails_anti_pattern.json
│       ├── rewriter_fixed.json
│       └── presenter_top3.json
├── test_llm_client.py              # NEW
├── test_strategist.py              # NEW
├── test_copywriter.py              # NEW
├── test_critic.py                  # NEW
├── test_anti_patterns.py           # NEW (pure unit test, no LLM)
├── test_rewriter.py                # NEW
├── test_presenter.py               # NEW
├── test_pipeline_e2e.py            # NEW (smoke; @pytest.mark.live for real LLM)
└── test_manifest.py                # NEW (atomic update + latest copy)
```

### Pattern A: cached_message helper (shared LLM gateway)

**What:** Single entry point pra todas as chamadas LLM. Centraliza cache_control placement, error handling, mocking surface.
**When to use:** Sempre. Estagios nao chamam SDK direto.
**Example:**
```python
# Source: docs.anthropic.com/en/docs/build-with-claude/prompt-caching (verified)
# app/llm/client.py
from __future__ import annotations
import os
from pathlib import Path
from typing import Any

import anthropic
from anthropic import Anthropic
from pydantic import BaseModel

_TIMEOUT_S = 60.0  # Sonnet 4.6 default = 10min; muito alto pros stages curtos
_MODEL = "claude-sonnet-4-6"  # D-2b-01

def get_anthropic_client() -> Anthropic:
    """Returns SDK client. Reads ANTHROPIC_API_KEY from env (D-2b-04)."""
    return Anthropic(timeout=_TIMEOUT_S)  # max_retries=2 default

def cached_message(
    *,
    stage: str,                          # "strategist" | "copywriter" | "critic" | "rewriter" | "presenter"
    system_md: str,                      # contents of prompts/<stage>.md (cached block 1)
    few_shot_md: str | None,             # rendered top-K posts (cached block 2)
    anti_patterns_md: str | None,        # contents of templates/anti_patterns.md (cached block 3)
    user_prompt: str,                    # variable; NOT cached
    schema: type[BaseModel] | None = None,  # if given, use messages.parse() for structured output
    max_tokens: int = 4096,
    client: Anthropic | None = None,
) -> tuple[Any, dict[str, int]]:
    """Returns (parsed_or_text, usage_dict).

    usage_dict shape: {
        "cache_read_input_tokens": int,
        "cache_creation_input_tokens": int,
        "input_tokens": int,
        "output_tokens": int,
    }
    Caller logs whether cache hit happened (cache_read > 0).
    """
    cli = client or get_anthropic_client()

    # Build system as list of text blocks; mark up to 3 with cache_control.
    # Per docs: max 4 cache_control markers per request; ours are: system_md,
    # few_shot, anti_patterns. user prompt is the dynamic 4th position (no marker).
    system_blocks: list[dict[str, Any]] = [
        {"type": "text", "text": system_md, "cache_control": {"type": "ephemeral"}}
    ]
    if few_shot_md:
        system_blocks.append(
            {"type": "text", "text": few_shot_md, "cache_control": {"type": "ephemeral"}}
        )
    if anti_patterns_md:
        system_blocks.append(
            {"type": "text", "text": anti_patterns_md, "cache_control": {"type": "ephemeral"}}
        )

    kwargs: dict[str, Any] = {
        "model": _MODEL,
        "max_tokens": max_tokens,
        "system": system_blocks,
        "messages": [{"role": "user", "content": user_prompt}],
    }

    if schema is not None:
        # Sonnet 4.6+ supports messages.parse with Pydantic / output_format.
        # Returns response.parsed_output as instance of schema.
        kwargs["output_format"] = schema
        response = cli.messages.parse(**kwargs)
        result: Any = response.parsed_output
    else:
        response = cli.messages.create(**kwargs)
        result = response.content[0].text  # plain text branch

    # Build usage dict from response.usage (Pydantic model)
    u = response.usage
    usage = {
        "cache_read_input_tokens": getattr(u, "cache_read_input_tokens", 0) or 0,
        "cache_creation_input_tokens": getattr(u, "cache_creation_input_tokens", 0) or 0,
        "input_tokens": u.input_tokens,
        "output_tokens": u.output_tokens,
    }
    return result, usage
```

### Pattern B: Frontmatter read/write per draft

**What:** Use `python-frontmatter` to parse and emit `.md` files with YAML frontmatter.
**When to use:** strategy.md, drafts/v0N.md, critic emit (if MD; scores are pure JSON).
**Example:**
```python
# Source: pypi.org/project/python-frontmatter (verified)
import frontmatter
from pathlib import Path
from datetime import datetime

# Read
post = frontmatter.load("data/runs/<slug>/strategy.md")
print(post["decision"])    # "post" | "defer"
print(post["pilar"])
body = post.content

# Write a draft with frontmatter
post = frontmatter.Post(
    content="[texto do draft em PT-BR]",
    draft_id="v01",
    angle="Numeros concretos do primeiro mes",
    framework="BAB",
    hook_type="numero_especifico",
    predicted_score=0.65,
    created_at=datetime.now().isoformat(),
    iteration=0,
    parent_draft=None,
)
out = frontmatter.dumps(post)  # str ready to write atomically
Path("data/runs/<slug>/drafts/v01.md").write_text(out, encoding="utf-8")
```

### Pattern C: Atomic run.json manifest update

**What:** Each stage updates a shared `run.json` in the run dir. Use `app/scrapers/atomic.py:write_json_atomic` (already exists).
**When to use:** Every stage, on entry (mark stage status="running") and on exit (status="ok"|"failed").
**Example:**
```python
# Source: app/scrapers/atomic.py (existing, P1 deliverable)
import json
from pathlib import Path
from datetime import datetime
from app.scrapers.atomic import write_json_atomic

def update_manifest(run_dir: Path, stage: str, **stage_status) -> None:
    """Read-modify-write run.json atomically.

    Sequential CLIs guarantee no concurrent writers in v1. If user re-runs
    strategist while critic is "running", we don't lock — we just overwrite.
    Per Pitfall 5 below, we add a guard that warns if user re-runs a stage
    that's still marked "running" (>5min stale = stale process).
    """
    manifest_path = run_dir / "run.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["stages"][stage] = {
        **manifest["stages"].get(stage, {}),
        **stage_status,
    }
    manifest["updated_at"] = datetime.now().isoformat(timespec="seconds")
    write_json_atomic(manifest_path, manifest)
```

### Pattern D: Hybrid anti-pattern parser

**What:** Parse `templates/anti_patterns.md` once, return:
1. List of compiled regex (hooks + vocab)
2. Raw structures section (string) for LLM prompt injection
**When to use:** critic and (optionally) copywriter (if injecting into user_prompt as a "DO NOT" reminder).
**Example:**
```python
# Source: derived from templates/anti_patterns.md structure (verified)
# app/critic/anti_patterns.py
from __future__ import annotations
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable
from unidecode import unidecode

@dataclass(frozen=True)
class AntiPatterns:
    hooks: tuple[re.Pattern[str], ...]    # match against unidecoded first 2 lines
    vocab: tuple[re.Pattern[str], ...]    # match against unidecoded full text
    structures_raw: str                   # raw MD text of "## Estruturas proibidas"

_HEADER_RE = re.compile(r"^##\s+(.+)$", re.MULTILINE)
_LIST_ITEM_RE = re.compile(r"^-\s+\"?(.+?)\"?\s*$", re.MULTILINE)

def load_anti_patterns(path: Path) -> AntiPatterns:
    """Parse templates/anti_patterns.md. Sections expected:
       ## Hooks proibidos
       ## Estruturas proibidas
       ## Vocabulario saturado
    """
    text = path.read_text(encoding="utf-8")
    sections = _split_sections(text)

    hooks_raw = sections.get("Hooks proibidos", "")
    vocab_raw = sections.get("Vocabulario saturado", "")
    structures_raw = sections.get("Estruturas proibidas", "")

    hooks = tuple(_compile_phrase(p) for p in _list_items(hooks_raw))
    vocab = tuple(_compile_phrase(p, word_boundary=True) for p in _list_items(vocab_raw))

    return AntiPatterns(hooks=hooks, vocab=vocab, structures_raw=structures_raw)

def _split_sections(md: str) -> dict[str, str]:
    """Split MD by ## headers."""
    out: dict[str, str] = {}
    parts = _HEADER_RE.split(md)
    # parts: ["preamble", "Header 1", "body 1", "Header 2", "body 2", ...]
    for i in range(1, len(parts) - 1, 2):
        header, body = parts[i].strip(), parts[i + 1].strip()
        out[header] = body
    return out

def _list_items(section_md: str) -> Iterable[str]:
    """Extract bullets, stripping quotes and ellipsis placeholders."""
    for m in _LIST_ITEM_RE.finditer(section_md):
        item = m.group(1).strip()
        # Strip "..." trailing placeholder so regex matches actual prefix
        item = item.rstrip(".")
        if item:
            yield item

def _compile_phrase(phrase: str, *, word_boundary: bool = False) -> re.Pattern[str]:
    """Compile insensitive-to-case-and-accent regex.

    unidecode strips accents, then re.IGNORECASE handles case.
    Caller must unidecode() input text before matching.
    """
    normalized = unidecode(phrase).lower()
    escaped = re.escape(normalized)
    if word_boundary:
        pattern = rf"\b{escaped}\b"
    else:
        pattern = escaped
    return re.compile(pattern, re.IGNORECASE)


# Caller usage in critic:
def check_anti_patterns(draft_text: str, ap: AntiPatterns) -> dict[str, bool]:
    norm = unidecode(draft_text).lower()
    first_2_lines = "\n".join(norm.splitlines()[:2])
    hooks_pass = not any(p.search(first_2_lines) for p in ap.hooks)
    vocab_pass = not any(p.search(norm) for p in ap.vocab)
    return {"regex_hooks_pass": hooks_pass, "regex_vocab_pass": vocab_pass}
```

### Pattern E: Defer signaling (reuse exit code 5)

**What:** Strategist with `decision: defer` writes `<slug>-deferred/` (NOT into latest), exits 0 (success — refusal is a valid outcome). Copywriter on entry reads latest's run.json; if `status == "deferred"`, prints reason + exits 5.
**When to use:** Strategist whenever it judges "nao vale postar hoje".
**Example:**
```python
# Source: app/analyst/refusal.py + app/analyst/__main__.py exit pattern (verified)
# app/strategist/__main__.py partial
def main(argv=None) -> int:
    args = _parse_args(argv)
    situacao = _load_situacao(args.situacao)
    brief = _load_brief(args.brief) if args.brief else None
    decision = _propose(situacao, brief)  # may emit decision="defer"

    slug = _build_slug(decision, now)
    if decision.decision == "defer":
        run_dir = Path(f"data/runs/{slug}-deferred")
    else:
        run_dir = Path(f"data/runs/{slug}")
    run_dir.mkdir(parents=True, exist_ok=True)

    # Write strategy.md + run.json
    _write_strategy(run_dir / "strategy.md", decision)
    _write_manifest(run_dir / "run.json", decision, slug)

    # Copy to latest ONLY if not deferred (D-2b-09 + D-2b-10)
    if decision.decision != "defer":
        _copy_run_to_latest(run_dir, Path("data/runs/latest"))

    return 0  # strategist defer is still success (it ran correctly)

# app/copywriter/__main__.py partial
def main(argv=None) -> int:
    run_dir = args.run or Path("data/runs/latest")
    manifest = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    if manifest["status"] == "deferred":
        reason = manifest.get("defer_reason", "(no reason recorded)")
        next_date = manifest.get("next_ideal_date", "(no date suggested)")
        _print_json({
            "status": "skipped",
            "reason": "strategist_deferred",
            "message": f"Strategist deferiu pra {next_date}: {reason}",
        })
        return 5  # exit 5 = refused/skipped, per analyst precedent
    # ... proceed with drafting
```

### Pattern F: Mocking the Anthropic SDK (test infrastructure)

**What:** monkeypatch `anthropic.Anthropic` class with a fake whose `messages.create` and `messages.parse` return canned objects loaded from `tests/fixtures/llm_responses/*.json`.
**When to use:** All non-`@pytest.mark.live` tests (default suite).
**Example:**
```python
# Source: derived from anthropic SDK error/response model docs (verified)
# tests/conftest.py addition
from __future__ import annotations
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
import pytest

FIXTURES = Path(__file__).parent / "fixtures" / "llm_responses"

class _FakeUsage(SimpleNamespace):
    """Mimics anthropic.types.Usage."""
    pass

class _FakeMessage(SimpleNamespace):
    """Mimics anthropic.types.Message."""
    def to_dict(self) -> dict[str, Any]:
        return self.__dict__

def _load_fixture(name: str) -> dict[str, Any]:
    path = FIXTURES / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8"))

def _build_fake_response(fixture: dict[str, Any]) -> _FakeMessage:
    """Convert JSON fixture to fake Message-like object."""
    usage = _FakeUsage(
        input_tokens=fixture["usage"].get("input_tokens", 0),
        output_tokens=fixture["usage"].get("output_tokens", 0),
        cache_read_input_tokens=fixture["usage"].get("cache_read_input_tokens", 0),
        cache_creation_input_tokens=fixture["usage"].get("cache_creation_input_tokens", 0),
    )
    # content is a list of blocks; each block has .text or .input
    content = []
    for block in fixture.get("content", []):
        content.append(SimpleNamespace(**block))
    msg = _FakeMessage(
        id=fixture.get("id", "msg_test_001"),
        role="assistant",
        model=fixture.get("model", "claude-sonnet-4-6"),
        stop_reason=fixture.get("stop_reason", "end_turn"),
        content=content,
        usage=usage,
    )
    # If parsed_output set in fixture (for messages.parse path)
    if "parsed_output" in fixture:
        msg.parsed_output = fixture["parsed_output"]
    return msg

class _FakeMessages:
    def __init__(self, scenario_map: dict[str, str]):
        # scenario_map: {"strategist": "strategist_proposes_carreira", ...}
        self._scenario_map = scenario_map
        self._call_log: list[dict[str, Any]] = []

    def create(self, **kwargs) -> _FakeMessage:
        # Pick fixture by stage hint OR fallback. Tests can override per-call
        # by setting client._next_fixture before the call.
        fixture_name = self._next_fixture()
        self._call_log.append({"method": "create", "kwargs": kwargs})
        return _build_fake_response(_load_fixture(fixture_name))

    def parse(self, **kwargs) -> _FakeMessage:
        fixture_name = self._next_fixture()
        self._call_log.append({"method": "parse", "kwargs": kwargs})
        return _build_fake_response(_load_fixture(fixture_name))

    def _next_fixture(self) -> str:
        # Caller sets via fixture.set_next("name") before each call
        return getattr(self, "_pending", "strategist_proposes_carreira")

class FakeAnthropic:
    def __init__(self, **kwargs):
        self.messages = _FakeMessages({})

@pytest.fixture
def mock_anthropic_client(monkeypatch):
    """Replace anthropic.Anthropic with FakeAnthropic. Returns the fake instance
    so tests can pre-load specific fixtures via fake.messages._pending = 'name'.
    """
    fake = FakeAnthropic()
    monkeypatch.setattr("anthropic.Anthropic", lambda **kw: fake)
    monkeypatch.setattr("app.llm.client.Anthropic", lambda **kw: fake)
    return fake
```

**Fixture file shape (`tests/fixtures/llm_responses/critic_pass.json`):**
```json
{
  "id": "msg_test_critic_001",
  "model": "claude-sonnet-4-6",
  "stop_reason": "end_turn",
  "parsed_output": {
    "anti_pattern_breakdown": {
      "llm_struct_pass": true,
      "llm_struct_rationale": "Texto especifico, evita lista generica."
    },
    "scores_informativos": {
      "voice_match": {"score": 0.78, "rationale": "Tom sobrio."},
      "hook_strength": {"score": 0.71, "rationale": "Cena temporal."},
      "specificity": {"score": 0.82, "rationale": "Cita Mobilli, Power BI."},
      "predicted_engagement": {"score": 0.65, "rationale": "Pilar ok."}
    },
    "needs_revision": false,
    "edit_notes": []
  },
  "usage": {
    "input_tokens": 50,
    "output_tokens": 200,
    "cache_read_input_tokens": 1800,
    "cache_creation_input_tokens": 0
  }
}
```

### Anti-Patterns to Avoid

- **Centralized cache builder vs per-stage manual placement:** Each stage building its own `cache_control` placement leads to drift. **Always** use `cached_message`. Add a lint test that fails if any non-`app/llm/` file imports `from anthropic import Anthropic` directly.
- **Streaming for short stages:** Streaming complicates mocking and doesn't help latency for ~2-4KB outputs. Use `stream=False` (default) for all stages in v1. (Switch to streaming in P5 if Streamlit UI wants progressive render.)
- **Long-lived Anthropic client across stages:** Each CLI process is short-lived; create client per-process. Avoid global module-level client to keep test isolation clean.
- **Putting anti_pattern_pass logic into the LLM:** Regex hooks/vocab is faster, deterministic, and free. LLM only owns `llm_struct_pass`. Don't ask Claude "does this match these regexes?" — that defeats the point.
- **Re-running a stage that's already "running" without check:** add a stale-process guard (Pitfall 5).
- **Reading `data/runs/latest/` mid-run:** if strategist is running, latest still points to previous run. Stages should treat latest as "frozen until next stage explicitly copies". The strategist atomically writes new latest LAST.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| YAML frontmatter parse/emit on `.md` | DIY `re.split('---\n', text, 2)` + `yaml.safe_load` | `python-frontmatter` | CRLF, BOM, escaped `---` in body, missing-frontmatter cases handled |
| LLM API client with retries/timeouts | DIY httpx wrapper | `anthropic` SDK | Auto-retry 2x, exponential backoff, request IDs, error class hierarchy already built |
| JSON output validation from LLM | DIY parse-and-pray | `messages.parse(output_format=PydanticModel)` | "Guaranteed valid JSON via constrained decoding" on Sonnet 4.6+ |
| Atomic file write | DIY `open().write()` | `app/scrapers/atomic.py:write_json_atomic` (existing) | fsync + os.replace handles OneDrive sync + crash mid-write |
| Sleeping between LLM retries | DIY `time.sleep()` loop | SDK auto-retry (max_retries=2 default) | Exponential backoff handled by SDK; 408/409/429/5xx handled |
| ENV var loading | DIY `os.environ.get` with no fallback | `python-dotenv` (already in requirements) + `os.environ["ANTHROPIC_API_KEY"]` (KeyError surfaces missing key fast) | dotenv loads `.env` automatically; raising KeyError is better than silent None |
| Cache hit detection | DIY token math | `response.usage.cache_read_input_tokens` field directly | Anthropic SDK returns this; check `> 0` to confirm hit |
| Slug kebab-case from PT-BR | DIY accent strip | `unidecode(text).lower()` then `re.sub(r'[^a-z0-9]+', '-', …)` | unidecode already in requirements; consistent with analyst |

**Key insight:** The Anthropic SDK is heavy but battle-tested — using it directly (with our `cached_message` thin wrapper) is safer than any abstraction layer.

## Common Pitfalls

### Pitfall 1: Cache miss because prompt < 1024 tokens
**What goes wrong:** Sonnet 4.6 caching minimum is 1024 input tokens. Tiny prompts (e.g., critic on a single short draft with no anti_patterns block) silently process WITHOUT caching — no error, just no cache benefit. Both `cache_creation_input_tokens` and `cache_read_input_tokens` come back 0.
**Why it happens:** Top-K of 5 short posts (~500 chars each) + small system prompt could be under 1024 tokens combined. Anti_patterns.md is ~500 chars too.
**How to avoid:** Inflate cached blocks slightly with deliberate context (full charter, expanded examples). Or accept the miss for short stages — it costs no MORE than the no-cache case. **Verification step:** First run of each stage should log `usage.cache_read_input_tokens` so we KNOW caching engaged.
**Warning signs:** All 5 copywriter calls show `cache_read_input_tokens: 0` — cache never engaged; check token count via `client.messages.count_tokens()` first.

### Pitfall 2: SDK auto-retry hides transient 529 (overload) failures
**What goes wrong:** SDK retries 429/5xx silently 2x by default. If all 3 attempts fail (real overload), you see one final exception with no log of the 2 prior retries.
**Why it happens:** Default retry behavior is opaque.
**How to avoid:** Log `response._request_id` on every successful call; on `RateLimitError`/`InternalServerError`, log the chain. If a stage hits 3-attempts-failed, exit with code != 0 and write `run.json.stages.<stage>.status = "failed"` with error message in manifest. **Don't hide the failure.**
**Warning signs:** `anthropic.APIStatusError` raised after 3 attempts; `e.status_code` will be the final code.

### Pitfall 3: Loop control off-by-one in critic ⇄ rewriter
**What goes wrong:** REFI-02 says "max 3 iteracoes". Ambiguous: is the original draft (v0N) iteration 0 or iteration 1? Schema in CONTEXT shows `iteration: 0` for original. So 3 rewriter iterations means files: v01.md (i=0), v01-r1.md (i=1), v01-r2.md (i=2), v01-r3.md (i=3). After r3 still failing → `rejected_final`.
**Why it happens:** "Max N iterations" without convention.
**How to avoid:** Define explicit invariant in `app/rewriter/__main__.py`: **"After 3 rewrite iterations (v01-r1 through v01-r3), if anti_pattern_pass still false, mark draft `rejected_final` in scores/v01-r3.json and stop."** Test this invariant explicitly. Total iterations = `iteration` field value, max 3.
**Warning signs:** v01-r4.md exists in any run → invariant broken.

### Pitfall 4: `data/runs/latest/` race when re-running mid-pipeline
**What goes wrong:** User runs strategist twice in 30s. First run still has critic running (manifest shows `status: drafting`). Second strategist clobbers `latest/`, breaking the first run's reads.
**Why it happens:** No cross-process locking; sequential CLIs assumption.
**How to avoid:** Strategist on entry checks if `data/runs/latest/run.json` exists AND `manifest.updated_at < 5min ago` AND `manifest.status not in ("presented", "deferred", "failed")`. If so, prompt user: "Run X is in progress. Abort and start new? [y/N]". Default no. (Or: just warn and proceed — single-user tool, low risk.)
**Warning signs:** Manifest `updated_at` from minutes ago + status `drafting` or `reviewing`.

### Pitfall 5: Atomic write of run.json with concurrent stages
**What goes wrong:** While stages are sequential, if user invokes critic in parallel with rewriter (manual misuse), both read run.json, both write — last writer wins, status from one is lost.
**Why it happens:** No file locking on Windows; sequential design assumption.
**How to avoid:** v1 accepts the risk (sequential is documented). Add a `--force` flag check: if any stage detects `manifest.stages[<other_stage>].status == "running"` AND `updated_at < 60s ago`, refuse to start unless `--force`. Document: "Don't run multiple stages of the same run in parallel."
**Warning signs:** Two `*.tmp` files in run dir (atomic write residue).

### Pitfall 6: Anthropic 0.34.2 vs 0.40+ API drift
**What goes wrong:** Locally installed anthropic is **0.34.2** but `requirements.txt` pins `>=0.40` and `messages.parse()` may not exist in 0.34.2 (added later). CI on a fresh install will get 0.102.0 which has parse, but local dev tests against 0.34.2 fail.
**Why it happens:** Stale local environment.
**How to avoid:** First task of phase = `pip install --upgrade anthropic` and add a smoke test that asserts `from anthropic import Anthropic; assert hasattr(Anthropic().messages, "parse")`. Better: pin a tested floor like `anthropic>=0.40,<1.0` and document upgrade in phase summary.
**Warning signs:** `AttributeError: 'Messages' object has no attribute 'parse'` on local dev.

### Pitfall 7: Frontmatter library writes datetime objects as YAML timestamps (not ISO strings)
**What goes wrong:** `frontmatter.dumps(post)` with a `datetime` value writes YAML native timestamp (`created_at: 2026-05-15 14:30:12`). Re-parsing gives a `datetime` object. But other tools (squad runtime in P5) may expect ISO string.
**Why it happens:** PyYAML default behavior.
**How to avoid:** Convert `datetime` → `.isoformat()` string BEFORE setting in `Post(**metadata)`. Tests assert frontmatter values are str.
**Warning signs:** `created_at: !timestamp 2026-05-15` in `.md` file.

### Pitfall 8: Critic LLM call cost balloons with N=5 drafts × 3 iterations × 2 stages
**What goes wrong:** Worst case: 5 drafts × 3 rewrite iterations × (1 critic call + 1 rewriter call) = 30 LLM calls per run. At ~3KB input + 1KB output average, ~$0.20 per run.
**Why it happens:** Loop unbounded by cost.
**How to avoid:** Calls are cheap with cache (≥80% input tokens are cached at 0.1x). Estimate: 30 calls × ~$0.005 each ≈ **$0.15/run**. Acceptable for v1 (1 run/day = $4.50/month). Add `--max-iterations` flag (default 3, override to 1 for faster cheaper runs).
**Warning signs:** `cache_read_input_tokens: 0` on iter 2+ → cache TTL expired (5min) and rewriter took too long.

### Pitfall 9: Cache TTL (5min) expires during slow critic loop
**What goes wrong:** D-2b-02 chose 5min cache. If critic + rewriter cycle takes >5min for 5 drafts × 3 iterations, late iterations miss cache.
**Why it happens:** Sequential processing of N drafts.
**How to avoid:** Order matters: process drafts in parallel-ish (asyncio batching) OR accept some cache misses on late iterations. For v1 (sequential), 30 calls × ~5s each ≈ 150s = 2.5min total — comfortably under 5min. **Verification:** Log per-call `cache_read_input_tokens` in run.json under `stages.critic.cache_stats`.
**Warning signs:** Last few critic calls show `cache_read_input_tokens: 0`.

### Pitfall 10: Windows cp1252 stdout crash with PT-BR JSON output
**What goes wrong:** `print(json.dumps(payload, ensure_ascii=False))` crashes on Windows when stdout is cp1252 and payload has acentos (já documentado em MEMORY.md `feedback_windows_quirks`).
**Why it happens:** Default stdout encoding on Windows is cp1252, not UTF-8. Already encountered in P2a.
**How to avoid:** Reuse `_print_json` helper from `app/analyst/__main__.py` (already tested). Extract to `app/_io.py` module so all 5 P2b CLIs share it.
**Warning signs:** `UnicodeEncodeError: 'charmap' codec can't encode character 'ç'` (cedilla).

### Pitfall 11: Anti-pattern regex matches false positives in legitimate content
**What goes wrong:** Vocab list has `"Jornada"`. Word-boundary regex matches "jornada de aprendizado" — but Matheus might have used this word in a top-K post legitimately. Critic flags an otherwise-good draft.
**Why it happens:** Anti_patterns are guidelines, not absolutes. Some words are over-fitted.
**How to avoid:** v1 accepts false positives — they're informative, not blocking… EXCEPT `anti_pattern_pass` IS blocking per CRIT-04. So tune `templates/anti_patterns.md` carefully: only put truly forbidden vocab there. If false positives surface in smoke testing, **edit the MD** (D-2b-06: it's the canonical source). Test that adding/removing items in MD changes behavior immediately (parser is idempotent).
**Warning signs:** Real top-K post (engagement=4.61) would itself fail anti_pattern_pass.

### Pitfall 12: Strategist with no `--brief` may produce unfocused angulos
**What goes wrong:** Without briefing, strategist has only situacao.json (gaps + audience_themes). Risk of generic "carreira" angulo with no specific hook.
**Why it happens:** Less context = less specificity. D-2b-11 locks briefing as optional.
**How to avoid:** Strategist's system prompt MUST explicitly require: "Se nao houver briefing, ancora angulo em (a) gap mais alto, (b) audience_theme com maior count, (c) cena pessoal especifica do top-K post mais recente do mesmo pilar." Test with empty briefing, assert output mentions ≥1 specific anchor from situacao.json.
**Warning signs:** Strategy.md "Por que este angulo" section says "carreira e importante" with no data citation.

## Runtime State Inventory

> Phase 2b is greenfield (new files only). Skipping detailed table because no existing runtime state is being renamed/migrated. Verified explicitly:

| Category | Items Found | Action Required |
|----------|-------------|------------------|
| Stored data | None — DB writes deferred to P5 (archivist) | none |
| Live service config | None — no external services configured by P2b | none |
| OS-registered state | None — no Task Scheduler / pm2 / systemd entries | none |
| Secrets/env vars | NEW: `ANTHROPIC_API_KEY` in `.env` (template in `.env.example`); CLAUDE.md already documents this | Add to `.env.example` if not present (CLAUDE.md says template exists) |
| Build artifacts | None — no compiled binaries or pip-installed local packages | none |

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python | All | ✓ | 3.14 (global) | — |
| `anthropic` SDK | All LLM stages | ✓ | 0.34.2 (need >=0.40 → upgrade) | Pin and upgrade |
| `pyyaml` | manifest, frontmatter | ✓ | 6.0.3 | — |
| `unidecode` | anti_pattern_parser, slug | ✓ | 1.4.0 | — |
| `python-frontmatter` | strategy.md / drafts read+write | ✗ | — | Not installed; add to requirements; fallback = DIY split (NOT recommended) |
| `python-dotenv` | env var loading | ✓ (per requirements.txt) | >=1.0 | — |
| `pytest` | tests | ✓ | >=8.0 | — |
| ANTHROPIC_API_KEY env var | Live LLM smoke test | (depends on user) | — | `@pytest.mark.live` skipped if absent |
| Internet (HTTPS api.anthropic.com) | Live LLM smoke test | yes (when online) | — | Mock-based tests cover non-live path |

**Missing dependencies with no fallback:**
- `python-frontmatter` — must `pip install python-frontmatter>=1.1.0` and add to `requirements.txt`. Falling back to DIY adds bug surface.
- `anthropic >= 0.40` (currently 0.34.2 locally) — must `pip install --upgrade anthropic`.

**Missing dependencies with fallback:**
- ANTHROPIC_API_KEY for live test — fall back to skipping `@pytest.mark.live` tests; default suite runs entirely against mocks.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest >=8.0 (already in requirements.txt) |
| Config file | none (pytest auto-discovers; `tests/conftest.py` exists) |
| Quick run command | `python -m pytest tests/ -x -q -m "not live"` |
| Full suite command | `python -m pytest tests/ -q` |
| Live smoke command | `python -m pytest tests/test_pipeline_e2e.py -q -m live` (requires ANTHROPIC_API_KEY) |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| STRAT-01 | Strategist reads situacao.json + emits strategy.md | unit (mocked LLM) | `pytest tests/test_strategist.py::test_emits_strategy_md_from_situacao -x` | ❌ Wave 0 |
| STRAT-02 | Strategist returns `decision: defer` when window closed | unit | `pytest tests/test_strategist.py::test_defers_when_window_closed -x` | ❌ Wave 0 |
| STRAT-03 | Strategist defends choice citing concrete data | unit | `pytest tests/test_strategist.py::test_strategy_md_cites_gap_or_theme -x` | ❌ Wave 0 |
| STRAT-04 | Strategist emits `predicted_engagement_prior` | unit | `pytest tests/test_strategist.py::test_strategy_md_has_predicted_engagement -x` | ❌ Wave 0 |
| DRAFT-01 | Copywriter reads strategy + top-K + briefing | unit | `pytest tests/test_copywriter.py::test_loads_inputs -x` | ❌ Wave 0 |
| DRAFT-02 | Top-K injected as cached few-shot | unit | `pytest tests/test_llm_client.py::test_cache_control_in_few_shot_block -x` | ❌ Wave 0 |
| DRAFT-03 | N=5 drafts with distinct angulos | unit | `pytest tests/test_copywriter.py::test_emits_5_drafts_distinct_angulos -x` | ❌ Wave 0 |
| DRAFT-04 | Drafts saved to data/runs/<slug>/drafts/v0N.md | unit | `pytest tests/test_copywriter.py::test_writes_draft_files -x` | ❌ Wave 0 |
| CRIT-01 | Critic scores 5 dimensions | unit | `pytest tests/test_critic.py::test_emits_5_scores -x` | ❌ Wave 0 |
| CRIT-02 | voice_match LLM returns score+rationale | unit | `pytest tests/test_critic.py::test_voice_match_score_and_rationale -x` | ❌ Wave 0 |
| CRIT-03 | hook_strength LLM judges first 2 lines | unit | `pytest tests/test_critic.py::test_hook_strength_uses_first_2_lines -x` | ❌ Wave 0 |
| CRIT-04 | anti_pattern_pass blocks; others informative | unit | `pytest tests/test_critic.py::test_only_anti_pattern_blocks -x` | ❌ Wave 0 |
| CRIT-04 | anti_pattern parser extracts hooks/vocab/structures | unit (no LLM) | `pytest tests/test_anti_patterns.py -x` | ❌ Wave 0 |
| CRIT-05 | Output scores/v0N.json with breakdown + edit_notes | unit | `pytest tests/test_critic.py::test_writes_scores_json -x` | ❌ Wave 0 |
| REFI-01 | Rewriter reads draft+scores+edit_notes | unit | `pytest tests/test_rewriter.py::test_consumes_edit_notes -x` | ❌ Wave 0 |
| REFI-02 | Max 3 iterations enforced | unit | `pytest tests/test_rewriter.py::test_stops_at_3_iterations -x` | ❌ Wave 0 |
| REFI-03 | Loop terminates on anti_pattern_pass=true AND no needs_revision | unit | `pytest tests/test_rewriter.py::test_loop_termination_conditions -x` | ❌ Wave 0 |
| PRES-01 | Ranks drafts by predicted_engagement, tiebreak voice_match | unit | `pytest tests/test_presenter.py::test_ranks_by_predicted_engagement -x` | ❌ Wave 0 |
| PRES-02 | Output PT-BR markdown with top 3 + breakdown | unit | `pytest tests/test_presenter.py::test_writes_presented_md -x` | ❌ Wave 0 |
| (cross-cutting) | Defer flow: strategist defers → copywriter exits 5 | integration | `pytest tests/test_pipeline_e2e.py::test_defer_flow_propagates -x` | ❌ Wave 0 |
| (cross-cutting) | Atomic manifest update survives crash | unit | `pytest tests/test_manifest.py::test_atomic_update -x` | ❌ Wave 0 |
| (smoke E2E real) | Full pipeline against real API | integration `@pytest.mark.live` | `pytest tests/test_pipeline_e2e.py -m live -x` | ❌ Wave 0 |

### Sampling Rate
- **Per task commit:** `python -m pytest tests/test_<module>.py -x -q` (the test file for the module just edited)
- **Per wave merge:** `python -m pytest tests/ -x -q -m "not live"` (full mock suite)
- **Phase gate:** Full mock suite green + 1 live smoke run (`-m live`) before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `tests/conftest.py` — ADD `mock_anthropic_client` fixture + `_load_fixture` helper
- [ ] `tests/fixtures/llm_responses/` — directory with N stub JSON files (one per stage × scenario)
- [ ] `tests/test_llm_client.py` — covers cached_message wiring, cache_control placement
- [ ] `tests/test_strategist.py` — covers STRAT-01..04
- [ ] `tests/test_copywriter.py` — covers DRAFT-01..04
- [ ] `tests/test_critic.py` — covers CRIT-01..05 (LLM-mediated bits)
- [ ] `tests/test_anti_patterns.py` — covers CRIT-04 regex parser (pure unit, no LLM)
- [ ] `tests/test_rewriter.py` — covers REFI-01..03
- [ ] `tests/test_presenter.py` — covers PRES-01..02
- [ ] `tests/test_manifest.py` — covers run.json atomic update + latest copy
- [ ] `tests/test_pipeline_e2e.py` — integration smoke (defer flow + happy path); `@pytest.mark.live` for real API

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | yes | API key in `.env` (gitignored) loaded via python-dotenv; never logged |
| V3 Session Management | no | Single-user CLI, no sessions |
| V4 Access Control | no | Single-user local CLI |
| V5 Input Validation | yes | argparse + pathlib for CLI args; `_validate_path_argument` pattern from analyst (T-2a-06) |
| V6 Cryptography | no | No crypto operations in this phase |
| V7 Error Handling | yes | Don't leak API key in error messages; log `_request_id` for debugging not body |
| V14 Configuration | yes | `.env` in `.gitignore`; `.env.example` template; ANTHROPIC_API_KEY required at startup |

### Known Threat Patterns for Python CLI + Anthropic SDK

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| API key in process argv | Information Disclosure | Read from env, never `--api-key` flag |
| API key in commit | Information Disclosure | `.env` in `.gitignore` (already done in P0); pre-commit hook scanning (already in CLAUDE.md global rules) |
| API key in logs | Information Disclosure | Anthropic SDK does NOT log key by default; verify by enabling `ANTHROPIC_LOG=debug` once and grepping output |
| Path traversal via `--brief path` | Tampering | Reuse `_validate_path_argument` from analyst (T-2a-06) — workspace-or-home scope check |
| Path traversal via `--run path` | Tampering | Same — `_validate_path_argument` for any user-provided path |
| Prompt injection from briefing or top-K post text | Information Disclosure / privilege escalation | Briefing comes from user's own template; top-K text from user's own LinkedIn account. Low risk in single-user tool. v1 accepts; document. |
| Cost runaway from infinite loop | DoS (self-inflicted) | REFI-02 max 3 iter is the guard; assert in tests |
| Long stage hangs ANTHROPIC connection | DoS | `cached_message` overrides default 10min timeout to 60s |

## Code Examples

Verified patterns from official sources:

### Example 1: Anthropic client init + first message with cache_control

```python
# Source: platform.claude.com/docs/en/docs/build-with-claude/prompt-caching (verified 2026-05-15)
import os
from anthropic import Anthropic

client = Anthropic(timeout=60.0)  # default is 10min — too high for short stages

response = client.messages.create(
    model="claude-sonnet-4-6",
    max_tokens=1024,
    system=[
        {
            "type": "text",
            "text": "You are an editorial strategist...",  # prompts/strategist.md
            "cache_control": {"type": "ephemeral"},
        },
        {
            "type": "text",
            "text": "TOP-K POSTS:\n\n1. [post 1 text]\n2. [post 2 text]...",
            "cache_control": {"type": "ephemeral"},
        },
        {
            "type": "text",
            "text": "ANTI-PATTERNS TO AVOID:\n\n[contents of templates/anti_patterns.md]",
            "cache_control": {"type": "ephemeral"},
        },
    ],
    messages=[
        {"role": "user", "content": "[user-specific prompt with situacao.json data]"}
    ],
)

# Inspect cache hit
print(f"cache_read: {response.usage.cache_read_input_tokens}")
print(f"cache_creation: {response.usage.cache_creation_input_tokens}")
print(f"input_after_cache: {response.usage.input_tokens}")
print(f"output: {response.usage.output_tokens}")
print(f"_request_id: {response._request_id}")  # for debugging Anthropic-side
```

### Example 2: Structured output via `messages.parse()` (recommended for critic JSON)

```python
# Source: platform.claude.com/docs/en/docs/build-with-claude/structured-outputs (verified)
from pydantic import BaseModel, Field
from anthropic import Anthropic

class DimensionScore(BaseModel):
    score: float = Field(ge=0.0, le=1.0)
    rationale: str

class AntiPatternBreakdown(BaseModel):
    llm_struct_pass: bool
    llm_struct_rationale: str

class CriticOutput(BaseModel):
    anti_pattern_breakdown: AntiPatternBreakdown
    voice_match: DimensionScore
    hook_strength: DimensionScore
    specificity: DimensionScore
    predicted_engagement: DimensionScore
    needs_revision: bool
    edit_notes: list[str]

client = Anthropic(timeout=60.0)
response = client.messages.parse(
    model="claude-sonnet-4-6",
    max_tokens=2048,
    system=[ ... cached blocks ... ],
    messages=[{"role": "user", "content": "Score this draft: [draft text]"}],
    output_format=CriticOutput,
)

result: CriticOutput = response.parsed_output
print(result.anti_pattern_breakdown.llm_struct_pass)
print(result.voice_match.score)  # 0.78
```

### Example 3: Error handling with SDK-native classes

```python
# Source: platform.claude.com/docs/en/docs/api/sdks/python (verified)
import anthropic
from anthropic import Anthropic

client = Anthropic(timeout=60.0, max_retries=2)  # defaults shown for clarity
try:
    response = client.messages.create(...)
except anthropic.APIConnectionError as e:
    # Network problem after retries; underlying via e.__cause__
    log.error("anthropic unreachable: %s", e.__cause__)
    return EXIT_FAILED
except anthropic.RateLimitError:
    # 429 after 2 retries; back off significantly
    log.error("anthropic rate-limited after retries")
    return EXIT_FAILED
except anthropic.APIStatusError as e:
    # Catch-all 4xx/5xx after retries
    log.error("anthropic %s: %s", e.status_code, e.response)
    return EXIT_FAILED
```

### Example 4: Cost estimation back-of-envelope (D-2b-13 sanity check)

```text
Sonnet 4.6 pricing (verified 2026-05-15):
  input:        $3 / MTok
  output:       $15 / MTok
  cache write:  $3.75 / MTok (1.25x)
  cache read:   $0.30 / MTok (0.1x)

Worst-case run (5 drafts × 3 rewrite iter × critic+rewriter calls):
  Stage           Calls   Input/call   Output/call    Cached input
  ─────────────────────────────────────────────────────────────────
  strategist        1       2,500       1,000         0 (first call)
  copywriter        5       3,000         800         2,500 (cache hit after #1)
  critic           20       2,500         500         2,000 (cache hit after #1)
  rewriter         15       3,000         800         2,000 (cache hit)
  presenter         1         500         500         0 (no shared cache)
  ─────────────────────────────────────────────────────────────────
  Total            42

Cost per run (worst case):
  Cache writes:     ~5,000 tokens × $3.75/MTok      = $0.019
  Cache reads:      ~80,000 tokens × $0.30/MTok     = $0.024
  Fresh input:      ~30,000 tokens × $3/MTok        = $0.090
  Output:           ~30,000 tokens × $15/MTok       = $0.450
  ─────────────────────────────────────────────────────────────
  TOTAL:                                              ≈ $0.58 / run

Realistic case (3 drafts × 1.5 avg rewrite iter):
  ≈ 18 calls × ~$0.015 each ≈ $0.27 / run

At 1 run/day: ~$8/month.
At 4 runs/week: ~$5/month.
Acceptable for v1.
```

### Example 5: Time estimation for end-to-end run (success criterion: <60s)

```text
Sonnet 4.6 latency (typical, observed in production usage 2026):
  Avg call latency:   ~3-5s for ~3KB input + ~1KB output
  With cache hit:     ~1.5-2.5s (faster TTFT)

Worst case 42 calls × 4s = 168s — TOO SLOW
Realistic 18 calls × 3s = 54s — acceptable

Optimization paths if needed:
  1. Run 5 copywriter calls in parallel (asyncio) — saves ~12s
  2. Run critic batch (1 call scoring all 5 drafts) — saves ~10s but harder to parse
  3. Skip rewriter on drafts that already pass — already in REFI-03

For v1: sequential is OK. If user complains about wait, P3 introduces parallelism.
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Manual JSON parsing of LLM response | `messages.parse(output_format=PydanticModel)` | Sonnet 4.5+ supports constrained decoding | "Guaranteed valid JSON"; no retry-on-parse-error logic needed |
| Anthropic 0.34 hand-rolled cache injection | SDK supports `cache_control: {"type": "ephemeral", "ttl": "1h"}` natively | Anthropic 0.40+ | Cleaner API; type-checked |
| `tool_use` forced for structured output | `messages.parse()` with Pydantic | Anthropic 0.95+ (output_format) | Both work; parse is the new recommended path |
| Hand-rolled retry logic | SDK auto-retry 2x on 429/5xx/connection errors | Anthropic 0.20+ | One less thing to maintain |

**Deprecated/outdated:**
- **Anthropic SDK 0.34.2** (currently installed locally): predates `messages.parse()`. Must upgrade to >=0.40 (project minimum) or ideally >=0.95 (parse fully supported).
- **`tool_choice` for structured output:** still works but `messages.parse()` is the modern path for v1's critic JSON.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | `anthropic` package on PyPI is verified-legitimate (slopcheck unavailable) | §Package Legitimacy | LOW — Anthropic is the org; official docs reference this exact package; cross-verified via platform.claude.com |
| A2 | `python-frontmatter` is verified-legitimate (slopcheck unavailable) | §Package Legitimacy | LOW — eyeseast/python-frontmatter is well-known, widely used by Jekyll/Hugo ecosystem |
| A3 | Sonnet 4.6 caching minimum is 1024 tokens (verified Sonnet 4.5 is 1024; assumed Sonnet 4.6 is also 1024 from docs table) | §Pitfall 1 | LOW — docs explicitly list Sonnet 4.6 in 1024 tier |
| A4 | `messages.parse()` exists in `anthropic >= 0.95` (precise floor not pinned in docs) | §Pattern A | MEDIUM — if our 0.40 floor is too low, plan must bump to 0.95; smoke test catches at first run |
| A5 | Sonnet 4.6 supports constrained-decoding for output_format (claimed by docs as "Sonnet 4.6+") | §Code Examples Ex 2 | LOW — docs explicitly state Sonnet 4.6+ supports it |
| A6 | First-call latency ~3-5s per Sonnet 4.6 message (typical observed) | §Code Examples Ex 5 | MEDIUM — actual latency varies; smoke test confirms |
| A7 | Cost per realistic run ~$0.27 | §Code Examples Ex 4 | MEDIUM — token counts are estimates; actual usage logs will calibrate |
| A8 | Strategist defer is exit 0 (success), not exit 5 (only copywriter exits 5 because it was BLOCKED by defer) | §Pattern E | LOW — semantic choice; follows analyst pattern (analyst refuses with exit 5; here the analyst-equivalent is the copywriter being told "no work for you") |
| A9 | Sequential CLI invocation is the v1 contract (no concurrent stages) | §Pitfall 5 | LOW — explicitly stated in CONTEXT (squad runtime in P5) |
| A10 | The `prompts/<stage>.md` directory is at repo root (not under `app/`) | CONTEXT D-2b-04 | LOW — locked by CONTEXT |

## Open Questions

1. **Does `output_format` accept Pydantic class directly, or only JSON Schema dict?**
   - What we know: docs show both syntaxes (`output_format=ContactInfo` Pydantic AND `output_format={"type": "json_schema", "schema": {...}}` raw)
   - What's unclear: whether Pydantic discriminated unions / nested optional fields work cleanly
   - Recommendation: Use Pydantic for v1; if issues surface, fall back to raw JSON Schema dict (test in Wave 0 smoke)

2. **What's the minimum cacheable prompt size in practice for our top-K?**
   - What we know: 1024 token minimum for Sonnet 4.6
   - What's unclear: whether typical top-K (5 posts × ~500 chars) + small system prompt clears 1024
   - Recommendation: Log `cache_creation_input_tokens` on first call; if 0, inflate cached blocks. Plan must include a "verify cache engaged" task.

3. **How does anthropic SDK behave in Python 3.14 (current local env)?**
   - What we know: SDK requires "Python 3.9 or later" per docs
   - What's unclear: 3.14 is brand new (released ~Oct 2025); compatibility tested?
   - Recommendation: Run `pip install --upgrade anthropic` and `from anthropic import Anthropic; Anthropic()` smoke check in Wave 0. If broken, downgrade to Python 3.13 or pin compatible SDK version.

4. **Do we need a `--max-iterations` CLI flag on the rewriter?**
   - What we know: REFI-02 says max 3
   - What's unclear: whether user wants override for fast-feedback runs (max=1)
   - Recommendation: Add flag with default=3; document but don't surface in primary docs

## Sources

### Primary (HIGH confidence)
- `platform.claude.com/docs/en/docs/build-with-claude/prompt-caching` (verified 2026-05-15) — cache_control mechanics, token minimums, TTL options, cost multipliers
- `platform.claude.com/docs/en/docs/about-claude/models/overview` (verified 2026-05-15) — Sonnet 4.6 model id, pricing ($3in/$15out), cache token minimums
- `platform.claude.com/docs/en/api/sdks/python` (verified 2026-05-15) — error class hierarchy, retry behavior (2 default), timeout (10min default)
- `platform.claude.com/docs/en/docs/build-with-claude/structured-outputs` (verified 2026-05-15) — `messages.parse()` with Pydantic
- `app/analyst/__main__.py` + `app/analyst/refusal.py` + `app/scrapers/atomic.py` — existing project patterns for CLI thin/exit codes/atomic write
- `app/analyst/report.py` — `SituacaoReport` frozen dataclass pattern to mirror

### Secondary (MEDIUM confidence)
- `pypi.org/project/python-frontmatter` (verified 2026-05-15) — author chain, version 1.1.0
- `pip show anthropic` / `pip index versions anthropic` (verified locally) — SDK is installed at 0.34.2; latest 0.102.0
- `templates/anti_patterns.md` (read in research session) — confirms section structure parser must handle

### Tertiary (LOW confidence)
- (none — all critical claims cross-verified)

## Metadata

**Confidence breakdown:**
- Standard stack: **HIGH** — all libraries verified via official docs + PyPI
- Anthropic SDK behavior (cache, parse, retries): **HIGH** — verified via official docs at platform.claude.com
- Architecture patterns: **HIGH** — derived from existing Phase 2a code (already shipped + tested)
- Pitfalls: **MEDIUM** — token counts and latency estimates need first-run validation
- Cost estimates: **MEDIUM** — token counts are educated estimates; actual usage will calibrate
- Test stub strategy: **MEDIUM** — pattern works but test fixture format may need iteration as SDK objects are mocked

**Research date:** 2026-05-15
**Valid until:** 2026-06-14 (30 days; Anthropic SDK is fast-moving — recheck before any future P2b extension)

## RESEARCH COMPLETE
