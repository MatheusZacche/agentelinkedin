"""Core archivist functions: approve_draft + publish_draft.

Pure-Python + SQL (sem LLM). Idempotente: aprovar 2x no mesmo run/draft
atualiza a linha existente em vez de duplicar.

Erros estruturados — caller (CLI) traduz pra exit code + JSON payload.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import frontmatter

from app.repo import DEFAULT_DB_PATH


class ArchivistError(Exception):
    """Erro estruturado: code + message + path. CLI traduz pra JSON payload."""

    def __init__(self, code: str, message: str, *, path: Path | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.path = path


@dataclass(frozen=True)
class ApproveResult:
    draft_id: int
    slug: str
    draft_label: str
    predicted_engagement: float | None
    anti_pattern_pass: bool


@dataclass(frozen=True)
class PublishResult:
    draft_id: int
    status: str
    published_url: str


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect(db_path: Path) -> sqlite3.Connection:
    if not db_path.exists():
        raise ArchivistError(
            "db_missing",
            f"DB nao existe em {db_path}. Rode `python scripts/init_db.py` primeiro.",
            path=db_path,
        )
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _read_strategy_meta(run_dir: Path) -> dict[str, Any]:
    strategy_path = run_dir / "strategy.md"
    if not strategy_path.exists():
        raise ArchivistError(
            "strategy_missing",
            f"strategy.md ausente em {strategy_path}. Rode o strategist.",
            path=strategy_path,
        )
    return dict(frontmatter.load(str(strategy_path)).metadata)


def _read_draft_text(run_dir: Path, draft_label: str) -> str:
    """Le drafts/<label>.md, descartando frontmatter (so o corpo)."""
    draft_path = run_dir / "drafts" / f"{draft_label}.md"
    if not draft_path.exists():
        raise ArchivistError(
            "draft_missing",
            f"Draft nao encontrado em {draft_path}.",
            path=draft_path,
        )
    post = frontmatter.load(str(draft_path))
    return post.content.strip()


def _read_score(run_dir: Path, draft_label: str) -> dict[str, Any]:
    """Le scores/<label>.json. Retorna o dict completo (parsed_output shape)."""
    score_path = run_dir / "scores" / f"{draft_label}.json"
    if not score_path.exists():
        raise ArchivistError(
            "score_missing",
            f"Score nao encontrado em {score_path}. Rode o critic primeiro.",
            path=score_path,
        )
    return json.loads(score_path.read_text(encoding="utf-8"))


def _find_existing_draft(
    conn: sqlite3.Connection, *, slug: str, draft_label: str
) -> int | None:
    """Procura draft ja inserido (idempotency). Match por marker em notes.

    Como `drafts` nao tem coluna de slug, gravamos um marker JSON em notes
    `{"run_slug":"...","draft_label":"v01"}` no approve. Re-approve atualiza
    a mesma linha em vez de duplicar.
    """
    marker = f'"run_slug": "{slug}"'
    marker_label = f'"draft_label": "{draft_label}"'
    row = conn.execute(
        "SELECT draft_id FROM drafts WHERE notes LIKE ? AND notes LIKE ? LIMIT 1",
        (f"%{marker}%", f"%{marker_label}%"),
    ).fetchone()
    return int(row["draft_id"]) if row else None


def approve_draft(
    *,
    run_dir: Path,
    draft_label: str,
    db_path: Path = DEFAULT_DB_PATH,
) -> ApproveResult:
    """Insere/atualiza draft em DB com status='approved' + predicted_engagement.

    Args:
        run_dir: data/runs/<slug>/ — deve ter strategy.md, drafts/<label>.md,
            scores/<label>.json.
        draft_label: ex "v01", "v02-r1" (post-rewrite).
        db_path: SQLite (default data/linkedin.sqlite3).

    Raises:
        ArchivistError: codes db_missing | strategy_missing | draft_missing |
            score_missing.

    Returns:
        ApproveResult com draft_id (autoincrement), slug, predicted_engagement.

    Comportamento (LEARN-01):
      - Se score.anti_pattern_pass = False, ainda aprova (decisao humana
        override informativo) mas grava warning em notes.
      - predicted_engagement = score.scores_informativos.predicted_engagement.score
        OU fallback pra strategy.predicted_engagement_prior se score ausente
        no campo (e.g. rewriter rejeitou).
      - Idempotente: re-approve do mesmo (slug, label) UPDATE em vez de INSERT.
    """
    strategy = _read_strategy_meta(run_dir)
    text = _read_draft_text(run_dir, draft_label)
    score = _read_score(run_dir, draft_label)

    pilar = strategy.get("pilar")
    hook_type = strategy.get("hook_type")
    slug = strategy.get("slug", run_dir.name)
    prior = strategy.get("predicted_engagement_prior")

    scores_info = score.get("scores_informativos") or {}
    pred_dim = scores_info.get("predicted_engagement") or {}
    predicted = pred_dim.get("score")
    if predicted is None and prior is not None:
        predicted = float(prior)
    anti_pattern_pass = bool(score.get("anti_pattern_pass", False))

    notes_payload: dict[str, Any] = {
        "run_slug": slug,
        "draft_label": draft_label,
        "anti_pattern_pass_at_approve": anti_pattern_pass,
    }
    if not anti_pattern_pass:
        notes_payload["warning"] = (
            "Approved override: anti_pattern_pass=False no momento do approve."
        )

    notes_json = json.dumps(notes_payload, ensure_ascii=False)
    now = _now_iso()

    conn = _connect(db_path)
    try:
        existing_id = _find_existing_draft(conn, slug=slug, draft_label=draft_label)
        if existing_id is not None:
            conn.execute(
                """
                UPDATE drafts
                SET text = ?,
                    status = 'approved',
                    theme = ?,
                    hook_pattern = ?,
                    notes = ?,
                    predicted_engagement = ?,
                    predicted_at = ?
                WHERE draft_id = ?
                """,
                (text, pilar, hook_type, notes_json, predicted, now, existing_id),
            )
            conn.commit()
            draft_id = existing_id
        else:
            cur = conn.execute(
                """
                INSERT INTO drafts (
                    created_at, status, theme, hook_pattern, text, notes,
                    predicted_engagement, predicted_at
                ) VALUES (?, 'approved', ?, ?, ?, ?, ?, ?)
                """,
                (now, pilar, hook_type, text, notes_json, predicted, now),
            )
            conn.commit()
            draft_id = int(cur.lastrowid)
    finally:
        conn.close()

    return ApproveResult(
        draft_id=draft_id,
        slug=slug,
        draft_label=draft_label,
        predicted_engagement=float(predicted) if predicted is not None else None,
        anti_pattern_pass=anti_pattern_pass,
    )


def publish_draft(
    *,
    draft_id: int,
    url: str,
    db_path: Path = DEFAULT_DB_PATH,
) -> PublishResult:
    """Marca draft como published + grava URL publica do LinkedIn.

    O performance_analyst usara `published_url` pra correlacionar com posts
    table (scraper popula posts.url quando passar pela activity feed).

    Raises:
        ArchivistError: codes db_missing | draft_not_found | not_approved.
    """
    if not url.strip():
        raise ArchivistError("invalid_url", "URL vazia.")
    conn = _connect(db_path)
    try:
        row = conn.execute(
            "SELECT draft_id, status FROM drafts WHERE draft_id = ?", (draft_id,)
        ).fetchone()
        if row is None:
            raise ArchivistError(
                "draft_not_found",
                f"draft_id={draft_id} nao existe. Rode `approve` primeiro.",
            )
        if row["status"] not in ("approved", "published"):
            raise ArchivistError(
                "not_approved",
                f"draft_id={draft_id} status='{row['status']}'. Aprove antes de publicar.",
            )
        conn.execute(
            "UPDATE drafts SET status = 'published', published_url = ? WHERE draft_id = ?",
            (url, draft_id),
        )
        conn.commit()
    finally:
        conn.close()

    return PublishResult(draft_id=draft_id, status="published", published_url=url)
