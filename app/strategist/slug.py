"""Slug builder pro run dir (D-2b-07).

Formato canonico: `<YYYY-MM-DD-HHMMSS>-<pilar>-<angulo-kebab>` com sufixo
opcional `-deferred` (D-2b-10). HHMMSS (nao HHMM) evita colisao em runs
consecutivos no mesmo minuto.

Discretion (02B-CONTEXT §Discretion):
  - `<angulo-kebab>` = lowercase + unidecode + tokenize ASCII alfanumerico
    + truncar em palavra completa <= 40 chars, nunca trailing hyphen.
"""
from __future__ import annotations

import re
from datetime import datetime

from unidecode import unidecode

_KEBAB_TOKEN_RE: re.Pattern[str] = re.compile(r"[a-z0-9]+")
_MAX_ANGULO_CHARS: int = 40  # 02B-CONTEXT Discretion


def angulo_to_kebab(angulo: str, *, max_chars: int = _MAX_ANGULO_CHARS) -> str:
    """Normaliza um angulo livre pra slug kebab-case ASCII.

    Exemplos:
      'Reflexao 1 mes na Mobilli como junior' -> 'reflexao-1-mes-na-mobilli-como-junior'
        (truncado em palavra completa <= 40 chars)
      'Automação ETL com Pandas' -> 'automacao-etl-com-pandas'
      'BI/Power BI: 3 dashboards' -> 'bi-power-bi-3-dashboards'
      '' -> ''

    Algoritmo:
      1. unidecode + lowercase
      2. extrai tokens [a-z0-9]+ (descarta pontuacao e acento)
      3. greedy join com hifen ate o proximo token ultrapassar max_chars
      4. nunca trailing hyphen, nunca mid-word
    """
    normalized = unidecode(angulo.lower())
    tokens = _KEBAB_TOKEN_RE.findall(normalized)
    out_parts: list[str] = []
    used = 0
    for t in tokens:
        # custo = len(t) + 1 hifen se nao for o primeiro
        cost = len(t) + (1 if out_parts else 0)
        if used + cost > max_chars:
            break
        out_parts.append(t)
        used += cost
    return "-".join(out_parts)


def build_slug(
    *,
    now: datetime,
    pilar: str,
    angulo: str,
    deferred: bool = False,
) -> str:
    """Constroi o slug canonico do run.

    Exemplo: now=2026-05-15 14:30:12, pilar='carreira', angulo='Reflexao...'
             -> '2026-05-15-143012-carreira-reflexao-1-mes-na-mobilli'

    Se `deferred=True`, sufixo `-deferred` adicionado (D-2b-10).
    `pilar` e preservado as-is (snake_case esperado: bi_dados, carreira, etc.,
    matching keys de situacao.json.pillar_distribution_30d).
    """
    timestamp = now.strftime("%Y-%m-%d-%H%M%S")
    angulo_kebab = angulo_to_kebab(angulo)
    base = f"{timestamp}-{pilar}-{angulo_kebab}" if angulo_kebab else f"{timestamp}-{pilar}"
    return f"{base}-deferred" if deferred else base
