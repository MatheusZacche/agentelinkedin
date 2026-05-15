"""Testes de app.analyst.pillars.

D-2a-01 regex classify + tie-break (Pitfall 5).
D-2a-02 backfill preserva manual themes.
Pitfall 6: accented text matches unaccented keywords.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

pillars_mod = pytest.importorskip("app.analyst.pillars")

from tests.analyst.conftest import CANONICAL_PILARES_FIXTURE  # noqa: E402


def test_load_pilares_returns_normalized_keywords(tmp_path: Path) -> None:
    """Keywords acentuadas no YAML viram unaccented lowercase pos-load."""
    # Arrange
    yaml_path = tmp_path / "pilares.yaml"
    yaml_path.write_text(
        "pilares:\n"
        "  automacao:\n"
        "    ideal_percent: 40\n"
        "    keywords: [Automação, Python]\n",
        encoding="utf-8",
    )
    # Act
    result = pillars_mod.load_pilares(yaml_path)
    # Assert
    assert "automacao" in result["automacao"]["keywords"]
    assert "python" in result["automacao"]["keywords"]


def test_classify_text_matches_keyword() -> None:
    pilares = pillars_mod.load_pilares(CANONICAL_PILARES_FIXTURE)
    assert pillars_mod.classify_text("Python e n8n", pilares) == "automacao"


def test_classify_text_no_match_returns_unknown() -> None:
    pilares = pillars_mod.load_pilares(CANONICAL_PILARES_FIXTURE)
    assert pillars_mod.classify_text("texto generico sem palavras chave", pilares) == "unknown"


def test_tie_returns_unknown() -> None:
    """Pitfall 5: empate em scoring -> unknown (deterministico)."""
    pilares = pillars_mod.load_pilares(CANONICAL_PILARES_FIXTURE)
    # python casa automacao, sql casa bi_dados -> 1-1 -> unknown
    assert pillars_mod.classify_text("python sql", pilares) == "unknown"


def test_classify_accented_text_matches_unaccented_keyword() -> None:
    """Pitfall 6: 'Automação' (com cedilha) deve casar 'automacao' (sem)."""
    pilares = pillars_mod.load_pilares(CANONICAL_PILARES_FIXTURE)
    assert pillars_mod.classify_text("Automação com Python", pilares) == "automacao"


def _set_theme(db_path: Path, post_id: str, theme: str | None) -> None:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("UPDATE posts SET theme = ? WHERE post_id = ?", (theme, post_id))
        conn.commit()
    finally:
        conn.close()


def _get_theme(db_path: Path, post_id: str) -> str | None:
    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT theme FROM posts WHERE post_id = ?", (post_id,)
        ).fetchone()
        return row[0] if row else None
    finally:
        conn.close()


def test_backfill_themes_updates_null_only(populated_db: Path) -> None:
    """D-2a-02: backfill nao sobrescreve theme ja preenchido manualmente."""
    # Arrange: marca 2 posts como theme manual antes do backfill
    manual_theme = "manual_marker"
    _set_theme(populated_db, "urn:li:activity:9000000001", manual_theme)
    _set_theme(populated_db, "urn:li:activity:9000000002", manual_theme)
    pilares = pillars_mod.load_pilares(CANONICAL_PILARES_FIXTURE)
    # Act
    conn = sqlite3.connect(populated_db)
    try:
        pillars_mod.backfill_themes(conn, pilares)
        conn.commit()
    finally:
        conn.close()
    # Assert: manuais preservados, NULL atualizados
    assert _get_theme(populated_db, "urn:li:activity:9000000001") == manual_theme
    assert _get_theme(populated_db, "urn:li:activity:9000000002") == manual_theme
    assert _get_theme(populated_db, "urn:li:activity:9000000003") == "carreira"


def test_backfill_returns_count_of_updates(populated_db: Path) -> None:
    pilares = pillars_mod.load_pilares(CANONICAL_PILARES_FIXTURE)
    conn = sqlite3.connect(populated_db)
    try:
        n = pillars_mod.backfill_themes(conn, pilares)
        conn.commit()
    finally:
        conn.close()
    # 5 posts, todos com theme NULL -> 5 updates
    assert n == 5
