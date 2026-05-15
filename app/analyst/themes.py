"""Audience themes extraction (D-2a-06 + Pitfall 10).

Tokeniza comments dos ultimos 30d e retorna top-K palavras via Counter.
Sem LLM em v1; calibracao LLM-based fica deferida pra P6.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Iterable

from unidecode import unidecode

from app.analyst.stopwords_pt import PT_BR_STOPWORDS

# Apos unidecode+lower, tokens sao ASCII lowercase. Min len 3 evita ruido
# (a, e, o, ou ja em stopwords mas defesa em profundidade).
_TOKEN_RE: re.Pattern[str] = re.compile(r"[a-z]{3,}")


def tokenize(text: str) -> list[str]:
    """lowercase + unidecode + extract alpha tokens (len>=3). Pure function."""
    normalized = unidecode(text.lower())
    return _TOKEN_RE.findall(normalized)


def count_audience_themes(
    comment_texts: Iterable[str], top_k: int = 10
) -> list[dict]:
    """Retorna [{'word': str, 'count': int}] ordenado por count desc, len <= top_k.

    Filtra PT_BR_STOPWORDS (pt-BR padrao + Pitfall 10 LinkedIn-domain).
    """
    all_tokens: list[str] = []
    for text in comment_texts:
        all_tokens.extend(t for t in tokenize(text) if t not in PT_BR_STOPWORDS)
    counted = Counter(all_tokens).most_common(top_k)
    return [{"word": w, "count": c} for w, c in counted]
