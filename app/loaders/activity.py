"""Activity loader — JSON path -> SQLite via app.repo. Pure ETL, no browser.

D-04: stage 2 of 2-step pipeline (scraper -> JSON -> loader -> SQLite).
      Este modulo NAO importa playwright nem nada de scraping.
D-10: novo modulo, entrypoint load_activity_json -> LoadReport.
D-11: snapshot dedupe semantico via repo.record_metric_snapshot (choke-point).
D-12: comments idempotent via repo.insert_comment (INSERT OR IGNORE).
"""
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app import repo

log = logging.getLogger(__name__)

DEFAULT_DEDUPE_WINDOW_HOURS = 24
MAX_TEXT_LENGTH = 6000  # T-06 mitigation
CRITICAL_POST_FIELDS = ("post_id", "url", "posted_at", "text")


@dataclass(frozen=True)
class LoadReport:
    posts_upserted: int = 0
    metrics_appended: int = 0
    metrics_skipped_duplicate: int = 0
    comments_inserted: int = 0
    comments_skipped_duplicate: int = 0
    warnings: tuple[str, ...] = ()
    aborted_reason: str | None = None

    @property
    def succeeded(self) -> bool:
        return self.aborted_reason is None


def _validate_critical_fields(post: dict[str, Any]) -> list[str]:
    """Retorna lista de campos criticos AUSENTES (vazios contam como ausente)."""
    return [f for f in CRITICAL_POST_FIELDS if not post.get(f)]


def load_activity_json(
    json_path: Path,
    db_path: Path,
    *,
    dedupe_window_hours: int = DEFAULT_DEDUPE_WINDOW_HOURS,
) -> LoadReport:
    """D-04 / D-10 / D-11 / D-12. Pure ETL — no browser, no network.

    Snapshot dedupe DELEGADO ao repo.record_metric_snapshot (D-11 choke-point);
    loader nao abre conexao SQLite diretamente para post_metrics.
    """
    if not json_path.exists():
        return LoadReport(aborted_reason=f"json nao existe: {json_path}")
    if not db_path.exists():
        return LoadReport(
            aborted_reason=f"db nao existe: {db_path}. Rode scripts/init_db.py"
        )

    try:
        payload = json.loads(json_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as ex:
        return LoadReport(aborted_reason=f"json invalido: {ex}")

    posts = payload.get("posts") or []
    if not posts:
        return LoadReport(aborted_reason="JSON vazio (count=0)")

    posts_upserted = 0
    metrics_appended = 0
    metrics_skipped_duplicate = 0
    comments_inserted = 0
    comments_skipped_duplicate = 0
    warnings: list[str] = []

    for post in posts:
        missing = _validate_critical_fields(post)
        if missing:
            pid = post.get("post_id") or "<sem post_id>"
            warnings.append(f"post {pid} skipped: criticos faltando {missing}")
            continue

        post_id = post["post_id"]
        text = post["text"]
        if len(text) > MAX_TEXT_LENGTH:
            warnings.append(
                f"post {post_id} text truncado de {len(text)} para {MAX_TEXT_LENGTH} chars (T-06)"
            )
            text = text[:MAX_TEXT_LENGTH]

        media_type = post.get("media_type") or "text"
        try:
            repo.upsert_post(
                post_id,
                url=post["url"],
                posted_at=post["posted_at"],
                text=text,
                media_type=media_type,
                db_path=db_path,
            )
        except ValueError as ex:
            warnings.append(f"post {post_id} upsert rejeitado: {ex}")
            continue
        posts_upserted += 1

        result = repo.record_metric_snapshot(
            post_id,
            reactions=post.get("reactions"),
            comments=post.get("comments"),
            shares=post.get("shares"),
            impressions=post.get("impressions"),
            dedupe_window_hours=dedupe_window_hours,
            db_path=db_path,
        )
        if result == "appended":
            metrics_appended += 1
        elif result == "skipped":
            metrics_skipped_duplicate += 1

        for comment in post.get("comments_list") or []:
            cid = comment.get("comment_id")
            ctext = comment.get("text")
            if not cid or not ctext:
                warnings.append(f"comment skipped (post {post_id}): comment_id ou text ausente")
                continue
            if len(ctext) > MAX_TEXT_LENGTH:
                warnings.append(
                    f"comment {cid} text truncado de {len(ctext)} para {MAX_TEXT_LENGTH} chars (T-06)"
                )
                ctext = ctext[:MAX_TEXT_LENGTH]
            inserted = repo.insert_comment(
                cid,
                post_id=post_id,
                author=comment.get("author"),
                text=ctext,
                posted_at=comment.get("posted_at"),
                reactions=comment.get("reactions") or 0,
                is_reply=comment.get("is_reply") or 0,
                db_path=db_path,
            )
            if inserted:
                comments_inserted += 1
            else:
                comments_skipped_duplicate += 1

    log.info(
        "Loaded %d posts (%d appended, %d skipped); %d comments (%d inserted, %d ignored); %d warnings",
        posts_upserted,
        metrics_appended,
        metrics_skipped_duplicate,
        comments_inserted,
        comments_skipped_duplicate,
        len(warnings),
    )

    return LoadReport(
        posts_upserted=posts_upserted,
        metrics_appended=metrics_appended,
        metrics_skipped_duplicate=metrics_skipped_duplicate,
        comments_inserted=comments_inserted,
        comments_skipped_duplicate=comments_skipped_duplicate,
        warnings=tuple(warnings),
    )
