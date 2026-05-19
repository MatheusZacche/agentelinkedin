"""Core performance_analyst logic: pull metrics, compute calibration, propose anti_patterns.

Pure-Python + SQL (sem LLM). Idempotente: cada draft_id e unique em
model_calibration (UNIQUE INDEX). Re-rodar nao duplica linhas.

LEARN-02: grava model_calibration row.
LEARN-04: gera anti_pattern proposal quando draft passou critico mas bombou.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.repo import DEFAULT_DB_PATH

DEFAULT_MIN_AGE_DAYS = 7
DEFAULT_BOMB_THRESHOLD = 0.5  # actual engagement_rate < threshold => bombou
DEFAULT_PROPOSALS_DIR = Path("data/anti_pattern_proposals")


class PerformanceAnalystError(Exception):
    """Erro estruturado: code + message + path. CLI traduz pra JSON payload."""

    def __init__(self, code: str, message: str, *, path: Path | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.path = path


@dataclass(frozen=True)
class CalibrationOutcome:
    calibrated: int = 0
    skipped_no_post_match: int = 0
    skipped_too_young: int = 0
    skipped_already_done: int = 0
    skipped_no_predicted: int = 0
    proposals_written: list[str] = field(default_factory=list)
    rows: list[dict[str, Any]] = field(default_factory=list)


def _connect(db_path: Path) -> sqlite3.Connection:
    if not db_path.exists():
        raise PerformanceAnalystError(
            "db_missing",
            f"DB nao existe em {db_path}.",
            path=db_path,
        )
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _parse_iso(ts: str) -> datetime:
    """Parse ISO8601 com fallback pra 'Z' suffix (UTC)."""
    if ts.endswith("Z"):
        ts = ts[:-1] + "+00:00"
    return datetime.fromisoformat(ts)


def _match_post(conn: sqlite3.Connection, published_url: str) -> sqlite3.Row | None:
    """Procura post correspondente via URL. Match exato ou normalizado."""
    row = conn.execute(
        "SELECT post_id, posted_at FROM posts WHERE url = ? LIMIT 1",
        (published_url,),
    ).fetchone()
    if row is not None:
        return row
    # Normalizado: trim trailing slash + fragmento
    normalized = published_url.rstrip("/").split("#", 1)[0]
    return conn.execute(
        "SELECT post_id, posted_at FROM posts WHERE url = ? OR url = ? LIMIT 1",
        (normalized, normalized + "/"),
    ).fetchone()


def _engagement_for(
    conn: sqlite3.Connection, post_id: str
) -> tuple[float | None, str | None]:
    """Le engagement_rate + metrics_captured_at do post_engagement view."""
    row = conn.execute(
        "SELECT engagement_rate, metrics_captured_at FROM post_engagement WHERE post_id = ?",
        (post_id,),
    ).fetchone()
    if row is None:
        return None, None
    rate = row["engagement_rate"]
    return (float(rate) if rate is not None else None), row["metrics_captured_at"]


def _write_anti_pattern_proposal(
    *,
    proposals_dir: Path,
    draft_id: int,
    predicted: float,
    actual: float,
    draft_text: str,
    published_url: str,
    now_iso: str,
) -> Path:
    """Grava proposta de anti_pattern (LEARN-04) pra revisao humana.

    Formato: markdown human-readable. Usuario decide se merge em
    templates/anti_patterns.md (passo manual; LEARN-04 exige aprovacao humana).
    """
    proposals_dir.mkdir(parents=True, exist_ok=True)
    safe_ts = now_iso.replace(":", "-").replace("+", "-")
    out_path = proposals_dir / f"proposal-draft-{draft_id}-{safe_ts}.md"
    body = (
        f"# Anti-pattern candidato — draft_id={draft_id}\n\n"
        f"- predicted_engagement: {predicted:.3f}\n"
        f"- actual_engagement_rate: {actual:.3f}\n"
        f"- delta: {actual - predicted:+.3f}\n"
        f"- published_url: {published_url}\n"
        f"- detectado_em: {now_iso}\n\n"
        f"## Sinal\n\n"
        f"Draft passou anti_pattern_pass no critic mas teve engajamento real abaixo "
        f"do threshold de bombou. Pode haver padrao oculto (estrutura, vocabulario, "
        f"comprimento) que o critic atual nao detecta.\n\n"
        f"## Texto do draft\n\n"
        f"```\n{draft_text.strip()}\n```\n\n"
        f"## Acao sugerida\n\n"
        f"1. Ler o texto e identificar o padrao recorrente que pode estar puxando engajamento pra baixo.\n"
        f"2. Se confirmar, editar `templates/anti_patterns.md` adicionando o padrao (com regex se aplicavel).\n"
        f"3. Apagar este arquivo de proposta apos decidir (merge ou descartar).\n"
    )
    out_path.write_text(body, encoding="utf-8")
    return out_path


def _draft_anti_pattern_pass(notes: str | None) -> bool:
    """Le `anti_pattern_pass_at_approve` do JSON em drafts.notes (gravado pelo archivist)."""
    if not notes:
        return False
    try:
        payload = json.loads(notes)
    except (ValueError, TypeError):
        return False
    return bool(payload.get("anti_pattern_pass_at_approve", False))


def run_calibration(
    *,
    now: datetime | None = None,
    min_age_days: int = DEFAULT_MIN_AGE_DAYS,
    bomb_threshold: float = DEFAULT_BOMB_THRESHOLD,
    db_path: Path = DEFAULT_DB_PATH,
    proposals_dir: Path = DEFAULT_PROPOSALS_DIR,
) -> CalibrationOutcome:
    """Roda calibration loop em drafts published + idade>=min_age_days.

    Para cada candidato:
      1. Match published_url -> posts.url
      2. Se nao encontra: skipped_no_post_match (scraper ainda nao puxou)
      3. Se idade do approve < min_age_days: skipped_too_young
      4. Se draft_id ja em model_calibration: skipped_already_done
      5. Pull engagement_rate. Se NULL: skipped_no_post_match
      6. INSERT model_calibration row
      7. Se anti_pattern_pass_at_approve=True E actual < bomb_threshold:
         escreve proposal (LEARN-04).

    Returns:
        CalibrationOutcome com contadores + rows inseridas + paths das proposals.
    """
    if now is None:
        now = datetime.now(timezone.utc)
    now_iso = now.isoformat()

    outcome_rows: list[dict[str, Any]] = []
    proposal_paths: list[str] = []
    counters = {
        "calibrated": 0,
        "skipped_no_post_match": 0,
        "skipped_too_young": 0,
        "skipped_already_done": 0,
        "skipped_no_predicted": 0,
    }

    conn = _connect(db_path)
    try:
        # Candidatos: published + tem URL + tem predicted_at
        candidates = conn.execute(
            """
            SELECT draft_id, text, status, notes, predicted_engagement,
                   predicted_at, published_url
            FROM drafts
            WHERE status = 'published'
              AND published_url IS NOT NULL
              AND predicted_at IS NOT NULL
            """
        ).fetchall()

        for cand in candidates:
            draft_id = int(cand["draft_id"])

            if cand["predicted_engagement"] is None:
                counters["skipped_no_predicted"] += 1
                continue

            # Idade do approve (predicted_at e ISO UTC gravado pelo archivist).
            try:
                approved_at = _parse_iso(cand["predicted_at"])
            except ValueError:
                counters["skipped_no_predicted"] += 1
                continue

            if now - approved_at < timedelta(days=min_age_days):
                counters["skipped_too_young"] += 1
                continue

            # Idempotency: draft_id ja calibrado?
            existing = conn.execute(
                "SELECT calibration_id FROM model_calibration WHERE draft_id = ?",
                (draft_id,),
            ).fetchone()
            if existing is not None:
                counters["skipped_already_done"] += 1
                continue

            post_row = _match_post(conn, cand["published_url"])
            if post_row is None:
                counters["skipped_no_post_match"] += 1
                continue

            post_id = post_row["post_id"]
            actual, captured_at = _engagement_for(conn, post_id)
            if actual is None:
                counters["skipped_no_post_match"] += 1
                continue

            predicted = float(cand["predicted_engagement"])
            delta = actual - predicted
            abs_err = abs(delta)

            conn.execute(
                """
                INSERT INTO model_calibration
                (draft_id, predicted_engagement, actual_engagement, delta, abs_error,
                 captured_at, post_id)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (draft_id, predicted, actual, delta, abs_err, now_iso, post_id),
            )
            counters["calibrated"] += 1
            row_summary = {
                "draft_id": draft_id,
                "post_id": post_id,
                "predicted": predicted,
                "actual": actual,
                "delta": delta,
                "abs_error": abs_err,
            }
            outcome_rows.append(row_summary)

            # LEARN-04: anti_pattern proposal
            anti_pattern_passed = _draft_anti_pattern_pass(cand["notes"])
            if anti_pattern_passed and actual < bomb_threshold:
                proposal_path = _write_anti_pattern_proposal(
                    proposals_dir=proposals_dir,
                    draft_id=draft_id,
                    predicted=predicted,
                    actual=actual,
                    draft_text=cand["text"],
                    published_url=cand["published_url"],
                    now_iso=now_iso,
                )
                proposal_paths.append(str(proposal_path))

        conn.commit()
    finally:
        conn.close()

    return CalibrationOutcome(
        calibrated=counters["calibrated"],
        skipped_no_post_match=counters["skipped_no_post_match"],
        skipped_too_young=counters["skipped_too_young"],
        skipped_already_done=counters["skipped_already_done"],
        skipped_no_predicted=counters["skipped_no_predicted"],
        proposals_written=proposal_paths,
        rows=outcome_rows,
    )
