"""Pillar classification.

Regex em keywords (D-2a-01) + backfill theme NULL (D-2a-02). Keywords carregadas
de references/pilares.yaml via yaml.safe_load com schema validation (D-2a-03 +
T-2a-01). Pitfall 5: tie-break determinístico. Pitfall 6: accent normalization
nos dois lados (text e keywords).
"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any

import yaml
from unidecode import unidecode


def _validate_pilares_schema(raw: Any) -> None:
    """Valida shape do YAML carregado. Raises ValueError com mensagem actionable."""
    if not isinstance(raw, dict) or "pilares" not in raw:
        raise ValueError("pilares.yaml: chave top-level 'pilares' ausente")
    if not isinstance(raw["pilares"], dict):
        raise ValueError("pilares.yaml: 'pilares' precisa ser dict")
    for pilar_name, cfg in raw["pilares"].items():
        if not isinstance(cfg, dict):
            raise ValueError(f"pilar {pilar_name}: cfg precisa ser dict")
        if "ideal_percent" not in cfg:
            raise ValueError(f"pilar {pilar_name}: 'ideal_percent' ausente")
        if "keywords" not in cfg:
            raise ValueError(f"pilar {pilar_name}: 'keywords' ausente")
        if not isinstance(cfg["keywords"], list):
            raise ValueError(f"pilar {pilar_name}: 'keywords' precisa ser lista")
        if not isinstance(cfg["ideal_percent"], (int, float)):
            raise ValueError(f"pilar {pilar_name}: 'ideal_percent' precisa ser numero")


def load_pilares(yaml_path: Path) -> dict[str, dict]:
    """Carrega references/pilares.yaml e normaliza keywords (lowercase + unidecode).

    Pitfall 6: keywords ficam ASCII lowercase para casar com texto normalizado.
    T-2a-01: yaml.safe_load (NUNCA yaml.load). Schema validation explicit.

    Returns dict shape: {pilar_name: {'ideal_percent': int|float, 'keywords': list[str]}}.
    Raises FileNotFoundError, ValueError.
    """
    raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    _validate_pilares_schema(raw)
    return {
        name: {
            "ideal_percent": cfg["ideal_percent"],
            "keywords": [unidecode(k.lower()) for k in cfg["keywords"]],
        }
        for name, cfg in raw["pilares"].items()
    }


def classify_text(text: str, pilares: dict[str, dict]) -> str:
    """Retorna nome do pilar para `text` OR 'unknown' (sem match ou empate).

    Pitfall 5: tie-break determinístico via sorted; empate retorna 'unknown'.
    Pitfall 6: normaliza `text` igual aos keywords antes do regex.
    """
    text_norm = unidecode(text.lower())
    scores: dict[str, int] = {}
    for pilar, cfg in pilares.items():
        score = sum(
            1
            for kw in cfg["keywords"]
            if re.search(rf"\b{re.escape(kw)}\b", text_norm)
        )
        if score > 0:
            scores[pilar] = score
    if not scores:
        return "unknown"
    # Order: score desc, then name asc (tie-break deterministico, Pitfall 5)
    ranked = sorted(scores.items(), key=lambda x: (-x[1], x[0]))
    if len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
        return "unknown"
    return ranked[0][0]


def backfill_themes(
    conn: sqlite3.Connection, pilares: dict[str, dict]
) -> int:
    """Classifica posts com theme IS NULL e UPDATE (D-2a-02 preservation guard).

    Caller commit conn. Single executemany evita N+1.
    Defense-in-depth: WHERE theme IS NULL no UPDATE preserva tags manuais
    mesmo se outro processo gravar entre SELECT e executemany.
    """
    rows = conn.execute(
        "SELECT post_id, text FROM posts WHERE theme IS NULL"
    ).fetchall()
    if not rows:
        return 0
    # Integer index funciona com qualquer row_factory (default tuple ou Row).
    updates = [(classify_text(r[1], pilares), r[0]) for r in rows]
    conn.executemany(
        "UPDATE posts SET theme = ? WHERE post_id = ? AND theme IS NULL",
        updates,
    )
    conn.commit()
    return len(updates)
