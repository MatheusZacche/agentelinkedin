"""Tests for app/archivist (P6 LEARN-01).

Cobertura:
  - approve: insert + idempotency + predicted_engagement extraction +
    prior fallback + anti_pattern warning + 4 refusal codes
  - publish: status update + URL + 3 refusal codes
  - CLI smoke (approve + publish round-trip)
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from app.archivist import approve_draft, publish_draft
from app.archivist import __main__ as archivist_cli
from app.archivist.archive import ArchivistError


STRATEGY_MD = """---
angulo: Como N8N auxilia
briefing_used: null
created_at: '2026-05-18T14:35:40-03:00'
decision: post
formato: text
framework: SLAY
hook_type: benefit-description
pilar: automacao
predicted_engagement_prior: 0.65
slug: 2026-05-18-143540-automacao-n8n
---

## Decisao
Vamos postar.
"""

DRAFT_MD = """---
draft_id: v01
iteration: 0
---

Hoje liguei o N8N e em 20 minutos automatizei o envio de relatorios.
Antes eram 4h por semana. Agora zero. Comeca pelo workflow mais chato.
"""

SCORE_JSON = {
    "draft_id": "v01",
    "iteration": 0,
    "scored_at": "2026-05-18T14:40:00-03:00",
    "anti_pattern_pass": True,
    "anti_pattern_breakdown": {
        "regex_hooks_pass": True,
        "regex_vocab_pass": True,
        "llm_struct_pass": True,
        "llm_struct_rationale": "ok",
    },
    "scores_informativos": {
        "voice_match": {"score": 0.8, "rationale": "ok"},
        "hook_strength": {"score": 0.7, "rationale": "ok"},
        "specificity": {"score": 0.82, "rationale": "ok"},
        "predicted_engagement": {"score": 0.71, "rationale": "ok"},
    },
    "needs_revision": False,
    "edit_notes": [],
    "status": "scored",
}


def _seed_run(run_dir: Path, *, strategy: str = STRATEGY_MD, draft: str = DRAFT_MD,
              score: dict | None = None) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "strategy.md").write_text(strategy, encoding="utf-8")
    (run_dir / "drafts").mkdir(exist_ok=True)
    (run_dir / "drafts" / "v01.md").write_text(draft, encoding="utf-8")
    (run_dir / "scores").mkdir(exist_ok=True)
    payload = score if score is not None else SCORE_JSON
    (run_dir / "scores" / "v01.json").write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8"
    )


# ---------------------------------------------------------------------------
# approve_draft
# ---------------------------------------------------------------------------


def test_approve_inserts_draft_row(tmp_path: Path, fresh_db: Path) -> None:
    run_dir = tmp_path / "run1"
    _seed_run(run_dir)

    result = approve_draft(run_dir=run_dir, draft_label="v01", db_path=fresh_db)

    assert result.draft_id > 0
    assert result.draft_label == "v01"
    assert result.predicted_engagement == pytest.approx(0.71)
    assert result.anti_pattern_pass is True

    conn = sqlite3.connect(fresh_db)
    try:
        row = conn.execute(
            "SELECT status, theme, hook_pattern, predicted_engagement, predicted_at, "
            "text, notes FROM drafts WHERE draft_id = ?",
            (result.draft_id,),
        ).fetchone()
    finally:
        conn.close()
    assert row[0] == "approved"
    assert row[1] == "automacao"
    assert row[2] == "benefit-description"
    assert row[3] == pytest.approx(0.71)
    assert row[4] is not None  # predicted_at iso
    assert "Hoje liguei o N8N" in row[5]
    notes = json.loads(row[6])
    assert notes["run_slug"] == "2026-05-18-143540-automacao-n8n"
    assert notes["draft_label"] == "v01"
    assert notes["anti_pattern_pass_at_approve"] is True


def test_approve_idempotent_updates_same_row(tmp_path: Path, fresh_db: Path) -> None:
    run_dir = tmp_path / "run1"
    _seed_run(run_dir)

    r1 = approve_draft(run_dir=run_dir, draft_label="v01", db_path=fresh_db)
    r2 = approve_draft(run_dir=run_dir, draft_label="v01", db_path=fresh_db)

    assert r1.draft_id == r2.draft_id
    conn = sqlite3.connect(fresh_db)
    try:
        count = conn.execute("SELECT COUNT(*) FROM drafts").fetchone()[0]
    finally:
        conn.close()
    assert count == 1


def test_approve_falls_back_to_prior_when_predicted_missing(
    tmp_path: Path, fresh_db: Path
) -> None:
    run_dir = tmp_path / "run1"
    score = {**SCORE_JSON}
    score["scores_informativos"] = {
        k: v for k, v in SCORE_JSON["scores_informativos"].items()
        if k != "predicted_engagement"
    }
    _seed_run(run_dir, score=score)

    result = approve_draft(run_dir=run_dir, draft_label="v01", db_path=fresh_db)
    assert result.predicted_engagement == pytest.approx(0.65)  # from prior


def test_approve_records_warning_when_anti_pattern_fail(
    tmp_path: Path, fresh_db: Path
) -> None:
    run_dir = tmp_path / "run1"
    score = {**SCORE_JSON, "anti_pattern_pass": False}
    _seed_run(run_dir, score=score)

    result = approve_draft(run_dir=run_dir, draft_label="v01", db_path=fresh_db)
    assert result.anti_pattern_pass is False

    conn = sqlite3.connect(fresh_db)
    try:
        row = conn.execute(
            "SELECT notes FROM drafts WHERE draft_id = ?", (result.draft_id,)
        ).fetchone()
    finally:
        conn.close()
    notes = json.loads(row[0])
    assert "warning" in notes
    assert notes["anti_pattern_pass_at_approve"] is False


def test_approve_refuses_when_run_dir_missing_strategy(
    tmp_path: Path, fresh_db: Path
) -> None:
    run_dir = tmp_path / "empty"
    run_dir.mkdir()
    with pytest.raises(ArchivistError) as exc:
        approve_draft(run_dir=run_dir, draft_label="v01", db_path=fresh_db)
    assert exc.value.code == "strategy_missing"


def test_approve_refuses_when_draft_missing(tmp_path: Path, fresh_db: Path) -> None:
    run_dir = tmp_path / "run1"
    run_dir.mkdir()
    (run_dir / "strategy.md").write_text(STRATEGY_MD, encoding="utf-8")
    (run_dir / "scores").mkdir()
    (run_dir / "scores" / "v01.json").write_text(json.dumps(SCORE_JSON), encoding="utf-8")
    with pytest.raises(ArchivistError) as exc:
        approve_draft(run_dir=run_dir, draft_label="v01", db_path=fresh_db)
    assert exc.value.code == "draft_missing"


def test_approve_refuses_when_score_missing(tmp_path: Path, fresh_db: Path) -> None:
    run_dir = tmp_path / "run1"
    run_dir.mkdir()
    (run_dir / "strategy.md").write_text(STRATEGY_MD, encoding="utf-8")
    (run_dir / "drafts").mkdir()
    (run_dir / "drafts" / "v01.md").write_text(DRAFT_MD, encoding="utf-8")
    with pytest.raises(ArchivistError) as exc:
        approve_draft(run_dir=run_dir, draft_label="v01", db_path=fresh_db)
    assert exc.value.code == "score_missing"


def test_approve_refuses_when_db_missing(tmp_path: Path) -> None:
    run_dir = tmp_path / "run1"
    _seed_run(run_dir)
    with pytest.raises(ArchivistError) as exc:
        approve_draft(
            run_dir=run_dir,
            draft_label="v01",
            db_path=tmp_path / "nope.sqlite3",
        )
    assert exc.value.code == "db_missing"


# ---------------------------------------------------------------------------
# publish_draft
# ---------------------------------------------------------------------------


def test_publish_marks_status_and_records_url(tmp_path: Path, fresh_db: Path) -> None:
    run_dir = tmp_path / "run1"
    _seed_run(run_dir)
    approved = approve_draft(run_dir=run_dir, draft_label="v01", db_path=fresh_db)

    url = "https://linkedin.com/posts/example"
    result = publish_draft(draft_id=approved.draft_id, url=url, db_path=fresh_db)

    assert result.status == "published"
    assert result.published_url == url

    conn = sqlite3.connect(fresh_db)
    try:
        row = conn.execute(
            "SELECT status, published_url FROM drafts WHERE draft_id = ?",
            (approved.draft_id,),
        ).fetchone()
    finally:
        conn.close()
    assert row[0] == "published"
    assert row[1] == url


def test_publish_idempotent_on_already_published(
    tmp_path: Path, fresh_db: Path
) -> None:
    run_dir = tmp_path / "run1"
    _seed_run(run_dir)
    approved = approve_draft(run_dir=run_dir, draft_label="v01", db_path=fresh_db)
    publish_draft(
        draft_id=approved.draft_id, url="https://l/a", db_path=fresh_db
    )
    # Second call updates URL
    r2 = publish_draft(
        draft_id=approved.draft_id, url="https://l/b", db_path=fresh_db
    )
    assert r2.published_url == "https://l/b"


def test_publish_refuses_when_draft_not_found(fresh_db: Path) -> None:
    with pytest.raises(ArchivistError) as exc:
        publish_draft(draft_id=999, url="https://l/x", db_path=fresh_db)
    assert exc.value.code == "draft_not_found"


def test_publish_refuses_when_not_approved(fresh_db: Path) -> None:
    conn = sqlite3.connect(fresh_db)
    try:
        cur = conn.execute(
            "INSERT INTO drafts (created_at, status, text) VALUES "
            "('2026-05-19T00:00:00+00:00', 'generated', 'corpo')"
        )
        draft_id = cur.lastrowid
        conn.commit()
    finally:
        conn.close()

    with pytest.raises(ArchivistError) as exc:
        publish_draft(draft_id=draft_id, url="https://l/x", db_path=fresh_db)
    assert exc.value.code == "not_approved"


def test_publish_refuses_when_url_empty(fresh_db: Path) -> None:
    with pytest.raises(ArchivistError) as exc:
        publish_draft(draft_id=1, url="   ", db_path=fresh_db)
    assert exc.value.code == "invalid_url"


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def test_cli_approve_then_publish(tmp_path: Path, fresh_db: Path, capsys) -> None:
    run_dir = tmp_path / "run1"
    _seed_run(run_dir)

    code = archivist_cli.main(
        ["approve", "--run", str(run_dir), "--draft", "v01", "--db", str(fresh_db)]
    )
    assert code == 0
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["status"] == "ok"
    draft_id = payload["draft_id"]

    code = archivist_cli.main(
        [
            "publish",
            "--draft-id",
            str(draft_id),
            "--url",
            "https://linkedin.com/posts/x",
            "--db",
            str(fresh_db),
        ]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "ok"
    assert payload["published_url"] == "https://linkedin.com/posts/x"


def test_cli_approve_refuses_missing_run(tmp_path: Path, fresh_db: Path, capsys) -> None:
    code = archivist_cli.main(
        [
            "approve",
            "--run",
            str(tmp_path / "nope"),
            "--draft",
            "v01",
            "--db",
            str(fresh_db),
        ]
    )
    assert code == 5
    payload = json.loads(capsys.readouterr().out)
    assert payload["reason"] == "run_dir_missing"
