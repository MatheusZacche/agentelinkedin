"""Tests for app/performance_analyst (P6 LEARN-02 + LEARN-04).

Cobertura:
  - calibration row inserida quando todas condicoes batem
  - idempotency (UNIQUE constraint em draft_id)
  - skip: too_young, no_post_match, no_predicted
  - anti_pattern proposal: bombou + passou critico => grava .md
  - sem proposal: actual >= threshold OU critico ja falhou
  - URL normalization (trailing slash, fragmento)
  - CLI smoke + db_missing refusal
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.performance_analyst import run_calibration
from app.performance_analyst import __main__ as analyst_cli
from app.performance_analyst.analyst import PerformanceAnalystError


def _insert_draft(
    db: Path,
    *,
    text: str = "corpo do draft",
    predicted: float = 0.7,
    predicted_at: str | None = None,
    published_url: str = "https://linkedin.com/posts/abc",
    status: str = "published",
    anti_pattern_pass_at_approve: bool = True,
) -> int:
    if predicted_at is None:
        predicted_at = (datetime.now(timezone.utc) - timedelta(days=8)).isoformat()
    notes = json.dumps(
        {
            "run_slug": "test-slug",
            "draft_label": "v01",
            "anti_pattern_pass_at_approve": anti_pattern_pass_at_approve,
        }
    )
    conn = sqlite3.connect(db)
    try:
        cur = conn.execute(
            """
            INSERT INTO drafts (created_at, status, text, notes,
                                predicted_engagement, predicted_at, published_url)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (predicted_at, status, text, notes, predicted, predicted_at, published_url),
        )
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()


def _insert_post(
    db: Path,
    *,
    post_id: str = "urn:post:1",
    url: str = "https://linkedin.com/posts/abc",
    posted_at: str = "2026-05-10T12:00:00+00:00",
    reactions: int = 100,
    comments: int = 10,
    shares: int = 2,
    impressions: int = 100,
) -> None:
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            """INSERT INTO posts(post_id, url, posted_at, text, media_type, scraped_at)
               VALUES (?, ?, ?, 'texto', 'text', ?)""",
            (post_id, url, posted_at, posted_at),
        )
        conn.execute(
            """INSERT INTO post_metrics(post_id, captured_at, reactions, comments, shares, impressions)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (post_id, posted_at, reactions, comments, shares, impressions),
        )
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# happy path + skips
# ---------------------------------------------------------------------------


def test_calibrates_one_draft_when_all_conditions_met(
    tmp_path: Path, fresh_db: Path
) -> None:
    draft_id = _insert_draft(fresh_db, predicted=0.7)
    _insert_post(fresh_db, reactions=80, comments=5, shares=1, impressions=100)

    outcome = run_calibration(
        db_path=fresh_db, proposals_dir=tmp_path / "proposals"
    )

    assert outcome.calibrated == 1
    assert outcome.skipped_too_young == 0
    assert outcome.skipped_no_post_match == 0

    conn = sqlite3.connect(fresh_db)
    try:
        row = conn.execute(
            "SELECT draft_id, predicted_engagement, actual_engagement, "
            "delta, abs_error, post_id FROM model_calibration"
        ).fetchone()
    finally:
        conn.close()
    assert row[0] == draft_id
    assert row[1] == pytest.approx(0.7)
    # actual: (80 + 5*5 + 10*1) / 100 = 1.15
    assert row[2] == pytest.approx(1.15)
    assert row[3] == pytest.approx(1.15 - 0.7)
    assert row[4] == pytest.approx(abs(1.15 - 0.7))
    assert row[5] == "urn:post:1"


def test_idempotent_does_not_double_insert(tmp_path: Path, fresh_db: Path) -> None:
    _insert_draft(fresh_db)
    _insert_post(fresh_db)

    o1 = run_calibration(db_path=fresh_db, proposals_dir=tmp_path / "p1")
    o2 = run_calibration(db_path=fresh_db, proposals_dir=tmp_path / "p2")

    assert o1.calibrated == 1
    assert o2.calibrated == 0
    assert o2.skipped_already_done == 1


def test_skipped_when_too_young(tmp_path: Path, fresh_db: Path) -> None:
    young = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    _insert_draft(fresh_db, predicted_at=young)
    _insert_post(fresh_db)

    outcome = run_calibration(
        db_path=fresh_db, proposals_dir=tmp_path / "p", min_age_days=7
    )
    assert outcome.calibrated == 0
    assert outcome.skipped_too_young == 1


def test_skipped_when_no_post_match(tmp_path: Path, fresh_db: Path) -> None:
    _insert_draft(fresh_db, published_url="https://linkedin.com/posts/missing")
    _insert_post(fresh_db, url="https://linkedin.com/posts/different")

    outcome = run_calibration(db_path=fresh_db, proposals_dir=tmp_path / "p")
    assert outcome.calibrated == 0
    assert outcome.skipped_no_post_match == 1


def test_url_match_normalization_trailing_slash(
    tmp_path: Path, fresh_db: Path
) -> None:
    _insert_draft(fresh_db, published_url="https://linkedin.com/posts/abc/")
    _insert_post(fresh_db, url="https://linkedin.com/posts/abc")

    outcome = run_calibration(db_path=fresh_db, proposals_dir=tmp_path / "p")
    assert outcome.calibrated == 1


def test_url_match_normalization_fragment(tmp_path: Path, fresh_db: Path) -> None:
    _insert_draft(
        fresh_db, published_url="https://linkedin.com/posts/abc#comments"
    )
    _insert_post(fresh_db, url="https://linkedin.com/posts/abc")

    outcome = run_calibration(db_path=fresh_db, proposals_dir=tmp_path / "p")
    assert outcome.calibrated == 1


# ---------------------------------------------------------------------------
# LEARN-04: anti_pattern proposals
# ---------------------------------------------------------------------------


def test_writes_anti_pattern_proposal_when_bombou(
    tmp_path: Path, fresh_db: Path
) -> None:
    proposals = tmp_path / "proposals"
    _insert_draft(
        fresh_db,
        predicted=0.7,
        anti_pattern_pass_at_approve=True,
        text="texto que passou no critico mas bombou na real",
    )
    # actual = (5 + 5*0 + 10*0) / 100 = 0.05 (bombou)
    _insert_post(fresh_db, reactions=5, comments=0, shares=0, impressions=100)

    outcome = run_calibration(
        db_path=fresh_db, proposals_dir=proposals, bomb_threshold=0.5
    )
    assert outcome.calibrated == 1
    assert len(outcome.proposals_written) == 1
    proposal_path = Path(outcome.proposals_written[0])
    assert proposal_path.exists()
    body = proposal_path.read_text(encoding="utf-8")
    assert "texto que passou no critico" in body
    assert "actual_engagement_rate: 0.050" in body


def test_no_proposal_when_critic_already_failed(
    tmp_path: Path, fresh_db: Path
) -> None:
    proposals = tmp_path / "proposals"
    _insert_draft(fresh_db, anti_pattern_pass_at_approve=False)
    _insert_post(fresh_db, reactions=5, comments=0, shares=0, impressions=100)

    outcome = run_calibration(
        db_path=fresh_db, proposals_dir=proposals, bomb_threshold=0.5
    )
    assert outcome.calibrated == 1
    assert outcome.proposals_written == []


def test_no_proposal_when_actual_above_threshold(
    tmp_path: Path, fresh_db: Path
) -> None:
    proposals = tmp_path / "proposals"
    _insert_draft(fresh_db, anti_pattern_pass_at_approve=True)
    # actual ~= 1.15
    _insert_post(fresh_db, reactions=80, comments=5, shares=1, impressions=100)

    outcome = run_calibration(
        db_path=fresh_db, proposals_dir=proposals, bomb_threshold=0.5
    )
    assert outcome.calibrated == 1
    assert outcome.proposals_written == []


# ---------------------------------------------------------------------------
# refusals / CLI
# ---------------------------------------------------------------------------


def test_db_missing_refusal(tmp_path: Path) -> None:
    with pytest.raises(PerformanceAnalystError) as exc:
        run_calibration(
            db_path=tmp_path / "nope.sqlite3",
            proposals_dir=tmp_path / "p",
        )
    assert exc.value.code == "db_missing"


def test_cli_smoke_run(tmp_path: Path, fresh_db: Path, capsys) -> None:
    _insert_draft(fresh_db)
    _insert_post(fresh_db)

    code = analyst_cli.main(
        [
            "run",
            "--db",
            str(fresh_db),
            "--proposals-dir",
            str(tmp_path / "proposals"),
        ]
    )
    assert code == 0
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["status"] == "ok"
    assert payload["calibrated"] == 1


def test_cli_smoke_db_missing_refusal(tmp_path: Path, capsys) -> None:
    code = analyst_cli.main(
        [
            "run",
            "--db",
            str(tmp_path / "nope.sqlite3"),
            "--proposals-dir",
            str(tmp_path / "p"),
        ]
    )
    assert code == 5
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["reason"] == "db_missing"
