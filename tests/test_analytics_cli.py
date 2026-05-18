"""E2E tests for app/analytics CLI + report.build."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from app.analytics.report import AnalyticsReport, build
from app.analytics import __main__ as cli

TZ_BR = ZoneInfo("America/Sao_Paulo")


def _seed_basic_data(db: Path) -> None:
    """Insert 2 posts + metrics + 2 comments for E2E flow."""
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            """INSERT INTO posts(post_id, url, posted_at, text, media_type, scraped_at)
               VALUES('p1', 'https://e/p1', '2026-04-24T17:00:00+00:00',
                      'Hook forte\\nbody do post', 'text', '2026-04-24T17:00:00+00:00')"""
        )
        conn.execute(
            """INSERT INTO post_metrics(post_id, captured_at, reactions, comments, shares, impressions)
               VALUES('p1', '2026-04-24T17:00:00+00:00', 30, 5, 0, 100)"""
        )
        conn.execute(
            """INSERT INTO posts(post_id, url, posted_at, text, media_type, scraped_at)
               VALUES('p2', 'https://e/p2', '2026-04-22T13:00:00+00:00',
                      'Outro hook\\nbody', 'text', '2026-04-22T13:00:00+00:00')"""
        )
        conn.execute(
            """INSERT INTO post_metrics(post_id, captured_at, reactions, comments, shares, impressions)
               VALUES('p2', '2026-04-22T13:00:00+00:00', 5, 1, 0, 100)"""
        )
        conn.execute(
            """INSERT INTO comments_received(comment_id, post_id, author, text)
               VALUES('c1', 'p1', 'alguem', 'comentario sobre carreira')"""
        )
        conn.execute(
            """INSERT INTO comments_received(comment_id, post_id, author, text)
               VALUES('c2', 'p1', 'outrem', 'reflexao carreira junior')"""
        )
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# AnalyticsReport.build
# ---------------------------------------------------------------------------


def test_build_aggregates_all_three_dimensions(fresh_db: Path) -> None:
    _seed_basic_data(fresh_db)
    now = datetime(2026, 5, 18, 12, 0, tzinfo=TZ_BR)
    report = build(fresh_db, now=now)

    assert isinstance(report, AnalyticsReport)
    assert report.post_count == 2
    assert report.comment_count == 2
    assert len(report.best_hours) >= 1
    assert len(report.top_hooks) >= 1
    assert len(report.top_themes) >= 1


def test_build_empty_db_returns_empty_lists(fresh_db: Path) -> None:
    now = datetime(2026, 5, 18, tzinfo=TZ_BR)
    report = build(fresh_db, now=now)
    assert report.post_count == 0
    assert report.comment_count == 0
    assert report.best_hours == []
    assert report.top_hooks == []
    assert report.top_themes == []


def test_build_missing_db_returns_zero_counts(tmp_path: Path) -> None:
    now = datetime(2026, 5, 18, tzinfo=TZ_BR)
    report = build(tmp_path / "missing.sqlite3", now=now)
    assert report.post_count == 0
    assert report.comment_count == 0


def test_report_to_dict_includes_generated_at(fresh_db: Path) -> None:
    now = datetime(2026, 5, 18, 14, 30, tzinfo=TZ_BR)
    report = build(fresh_db, now=now)
    payload = report.to_dict()
    assert payload["generated_at"] == now.isoformat()
    assert "db_path" in payload
    assert payload["post_count"] == 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def test_cli_weekly_db_missing_returns_5(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    db = tmp_path / "missing.sqlite3"
    exit_code = cli.main(["weekly", "--db", str(db)])
    assert exit_code == 5
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["status"] == "refused"
    assert payload["reason"] == "db_missing"


def test_cli_weekly_db_empty_returns_5(
    fresh_db: Path, capsys: pytest.CaptureFixture
) -> None:
    exit_code = cli.main(["weekly", "--db", str(fresh_db)])
    assert exit_code == 5
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["status"] == "refused"
    assert payload["reason"] == "no_posts"


def test_cli_weekly_populated_returns_0_with_report(
    fresh_db: Path, capsys: pytest.CaptureFixture
) -> None:
    _seed_basic_data(fresh_db)
    exit_code = cli.main(["weekly", "--db", str(fresh_db)])
    assert exit_code == 0
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["status"] == "ok"
    assert payload["post_count"] == 2
    assert payload["comment_count"] == 2
    assert len(payload["best_hours"]) >= 1
    assert len(payload["top_hooks"]) >= 1
    assert len(payload["top_themes"]) >= 1


def test_cli_weekly_respects_top_k(
    fresh_db: Path, capsys: pytest.CaptureFixture
) -> None:
    _seed_basic_data(fresh_db)
    exit_code = cli.main(["weekly", "--db", str(fresh_db), "--top-k", "1"])
    assert exit_code == 0
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert len(payload["best_hours"]) <= 1
    assert len(payload["top_hooks"]) <= 1


def test_cli_no_subcommand_fails(capsys: pytest.CaptureFixture) -> None:
    """Without subcommand, argparse should fail with exit 2."""
    with pytest.raises(SystemExit) as exc_info:
        cli.main([])
    assert exc_info.value.code == 2


def test_cli_invalid_subcommand_fails(capsys: pytest.CaptureFixture) -> None:
    with pytest.raises(SystemExit) as exc_info:
        cli.main(["bogus"])
    assert exc_info.value.code == 2
