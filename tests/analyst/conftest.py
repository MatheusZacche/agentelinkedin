"""Fixtures locais do analyst.

Estende fresh_db (tests/conftest.py) com populated_db pre-seedado com:
- 5 posts (1 por pilar + 1 unknown) com texto previsivel para classificacao
- 1 snapshot post_metrics por post (reactions crescentes para top-K ordering estavel)
- 2 comments por post (texts misturando pt-BR generico, jargao LinkedIn e palavras especificas)
- Todos com scraped_at == now (DB nao-stale por default)
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

CANONICAL_PILARES_FIXTURE = Path("tests/fixtures/pilares_sample.yaml")


_SEED_POSTS = [
    {
        "post_id": "urn:li:activity:9000000001",
        "text": "Python e n8n automatizam pipelines ETL que economizam horas de trabalho manual",
        "expected_pilar": "automacao",
        "reactions": 50,
    },
    {
        "post_id": "urn:li:activity:9000000002",
        "text": "Power BI dashboard com SQL traz visibilidade real para indicadores financeiros",
        "expected_pilar": "bi_dados",
        "reactions": 40,
    },
    {
        "post_id": "urn:li:activity:9000000003",
        "text": "Transicao de carreira em dados exige aprendizado constante e paciencia",
        "expected_pilar": "carreira",
        "reactions": 30,
    },
    {
        "post_id": "urn:li:activity:9000000004",
        "text": "IA e tendencia de mercado que reorganiza ferramentas e profissoes",
        "expected_pilar": "tendencias",
        "reactions": 20,
    },
    {
        "post_id": "urn:li:activity:9000000005",
        "text": "Reflexao curta sem palavras chave especificas de algum pilar",
        "expected_pilar": "unknown",
        "reactions": 10,
    },
]

_SEED_COMMENTS_TEMPLATE = [
    {"author": "Comentador A", "text": "Show, dashboard incrivel"},
    {"author": "Comentador B", "text": "Obrigado por compartilhar parabens"},
]


@pytest.fixture
def populated_db(fresh_db: Path) -> Path:
    """Insere 5 posts + 10 comments + 5 metric snapshots em fresh_db.

    Posts tem `scraped_at` igual a agora (UTC); `posted_at` espacado nos
    ultimos 20 dias. Theme fica NULL para que backfill possa exercitar.
    """
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    conn = sqlite3.connect(fresh_db)
    try:
        for index, post in enumerate(_SEED_POSTS):
            posted_at = (now - timedelta(days=index * 4 + 1)).isoformat()
            conn.execute(
                "INSERT INTO posts (post_id, url, posted_at, text, media_type, "
                "theme, hook_pattern, scraped_at) "
                "VALUES (?, ?, ?, ?, 'text', NULL, NULL, ?)",
                (
                    post["post_id"],
                    f"https://www.linkedin.com/feed/update/{post['post_id']}/",
                    posted_at,
                    post["text"],
                    now_iso,
                ),
            )
            conn.execute(
                "INSERT INTO post_metrics "
                "(post_id, captured_at, reactions, comments, shares, impressions) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (post["post_id"], now_iso, post["reactions"], 2, 0, None),
            )
            for comment_index, template in enumerate(_SEED_COMMENTS_TEMPLATE):
                conn.execute(
                    "INSERT INTO comments_received "
                    "(comment_id, post_id, author, text, posted_at, reactions, is_reply) "
                    "VALUES (?, ?, ?, ?, ?, ?, 0)",
                    (
                        f"urn:li:comment:({post['post_id'][len('urn:li:activity:'):]},"
                        f"{comment_index})",
                        post["post_id"],
                        template["author"],
                        template["text"],
                        posted_at,
                        1,
                    ),
                )
        conn.commit()
    finally:
        conn.close()
    return fresh_db
