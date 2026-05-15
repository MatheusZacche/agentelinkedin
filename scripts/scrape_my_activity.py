"""Raspa a atividade recente do proprio perfil no LinkedIn.

D-04 boundary: este modulo grava JSON e termina ai. NAO importar app.loaders.
              O loader (app/loaders/activity.py + scripts/load_run.py) le o JSON.

Pattern reaproveitado do buscarv/scripts/scrape_linkedin.py + adaptado aos
selectors validados em references/dom-selectors.md (spike 2026-05-15):
- launch_persistent_context apontando pra `.browser_profile/`
- circuit breaker (URL/texto de challenge) antes E apos extracao (Pitfall 4)
- save-as-you-go por post via write_json_atomic callback (D-05)
- mojibake fixer pra texto duplo-encoded
- comment_id URN-shaped enforced (D-12 idempotency)

Uso:
    python scripts/scrape_my_activity.py \\
        --profile-slug matheuszacche \\
        --max-scrolls 5 \\
        --comment-limit 50 \\
        --output runs/<run_id>/activity.json

Saida (cada item):
    {
      "post_id": "<urn:li:activity:...>",
      "url": "https://www.linkedin.com/feed/update/...",
      "posted_at": "2026-05-12T14:00:00Z",        # ISO; calculado de relativo
      "posted_at_precision": "relative",          # D-09 — precisao baixa em v1
      "text": "...",
      "media_type": "text|image|carousel|video|article",
      "reactions": 42,
      "comments": 7,
      "shares": 1,
      "impressions": null,                        # nao disponivel em /recent-activity/all/
      "comments_list": [{"comment_id": "urn:li:comment:(activity:X,Y)", ...}]
    }
"""
from __future__ import annotations

import argparse
import json
import logging
import random
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, TypedDict

# Garante que `app` e importavel ao rodar `python scripts/scrape_my_activity.py` direto
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.scrapers.atomic import write_json_atomic  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("scrape_my_activity")

PROFILE_DIR = Path(".browser_profile").resolve()

ABORT_URL_PATTERNS = [
    "/checkpoint/challenge",
    "/checkpoint/rm/sign-in-another-account",
    "/authwall",
    "/uas/login",
]
CHALLENGE_TEXT_PATTERNS = [
    "verificacao de seguranca",
    "security verification",
    "prove you are human",
    "confirme que voce nao e um robo",
]

# Selectors validados em references/dom-selectors.md (spike 2026-05-15)
CARD_SELECTOR = "div.feed-shared-update-v2[data-urn*='activity']"
TEXT_SELECTOR = "div.update-components-text"
SUBDESC_SELECTOR = ".update-components-actor__sub-description"
METRICS_LABEL_SELECTOR = ".social-details-social-counts [aria-label]"
COMMENT_ITEM_SELECTOR = "article.comments-comment-entity"
COMMENT_EXPANDER_SELECTOR = "button[aria-label*='omentário']"
SEE_MORE_PAT = re.compile(r"ver mais|see more", re.IGNORECASE)

# Parse patterns — pt-BR locale (locale lock documentado em dom-selectors.md)
_COUNT_K_RE = re.compile(r"^([\d.]+)k$")
_COUNT_M_RE = re.compile(r"^([\d.]+)m$")
# Reactions: "Voce e mais 34 pessoas" / "Bruna Teixeira e mais 12 pessoas" / "37 reacoes"
REACTIONS_NAMED_RE = re.compile(r"e\s+mais\s+(\d+)\s+pessoas?", re.IGNORECASE)
REACTIONS_DIRECT_RE = re.compile(r"^(\d+)\s+rea[cç]", re.IGNORECASE)
COMMENTS_LABEL_RE = re.compile(r"^(\d+)\s+coment[aá]ri", re.IGNORECASE)
SHARES_LABEL_RE = re.compile(r"^(\d+)\s+compartilhamento", re.IGNORECASE)
# Relative time pt-BR: "3 sem", "1 m", "11 m", "1 a", "1 a Editado"
RELATIVE_TIME_RE = re.compile(r"^(\d+)\s*(sem|m|a)\b", re.IGNORECASE)
# Comment URN: "urn:li:comment:(activity:X,Y)" — Surface 3 do dom-selectors.md
COMMENT_URN_RE = re.compile(r"^urn:li:comment:")


class _CriticalFieldMissing(RuntimeError):
    """D-03: raised when tier-1 critical field is missing."""


class PostRecord(TypedDict, total=False):
    post_id: str
    url: str
    posted_at: str
    posted_at_precision: str
    text: str
    media_type: str
    reactions: int | None
    comments: int | None
    shares: int | None
    impressions: int | None
    comments_list: list[dict[str, Any]]


VALID_MEDIA_TYPES_LOCAL = frozenset({"text", "image", "carousel", "video", "article"})


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _un_mojibake(s: str | None) -> str:
    """Desfaz mojibake UTF-8-via-Latin-1 (ex: Senior -> Senior)."""
    if not s or "Ã" not in s:
        return s or ""
    try:
        candidate = s.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s
    if candidate.count("Ã") < s.count("Ã"):
        return candidate
    return s


def _check_circuit_breaker(page) -> str | None:
    """Retorna pattern_name se aborto necessario, senao None."""
    url = page.url
    for pat in ABORT_URL_PATTERNS:
        if pat in url:
            return f"url_{pat.strip('/').replace('/', '_')}"
    try:
        body_text = (page.locator("body").inner_text(timeout=2000) or "").lower()
    except Exception:  # noqa: BLE001
        body_text = ""
    for pat in CHALLENGE_TEXT_PATTERNS:
        if pat in body_text:
            return f"text_{pat.replace(' ', '_')[:40]}"
    return None


def _parse_count(raw: str | None) -> int | None:
    """Parse LinkedIn count strings to int. Returns None if unparseable.

    Examples:
        '42' -> 42
        '1,234' -> 1234
        '1.2K' -> 1200
        '1.5M' -> 1500000
        '2k' -> 2000
        '' / '--' / 'N/A' / None -> None
    """
    if raw is None:
        return None
    s = raw.strip().lower().replace(",", "")
    if not s:
        return None
    m = _COUNT_K_RE.match(s)
    if m:
        try:
            return int(float(m.group(1)) * 1000)
        except ValueError:
            return None
    m = _COUNT_M_RE.match(s)
    if m:
        try:
            return int(float(m.group(1)) * 1_000_000)
        except ValueError:
            return None
    try:
        return int(s)
    except ValueError:
        return None


def _parse_metrics_label(label: str) -> dict[str, int | None]:
    """Parse aria-label de buttons em .social-details-social-counts.

    Retorna dict com chaves possiveis: 'reactions', 'comments', 'shares'.
    Soma de "X e mais N pessoas" e N+1 (X conta como 1 reactor).

    Per dom-selectors.md Surface 2.
    """
    out: dict[str, int | None] = {}
    if not label:
        return out
    m = REACTIONS_NAMED_RE.search(label)
    if m:
        out["reactions"] = int(m.group(1)) + 1
        return out
    m = REACTIONS_DIRECT_RE.match(label)
    if m:
        out["reactions"] = int(m.group(1))
        return out
    m = COMMENTS_LABEL_RE.match(label)
    if m:
        out["comments"] = int(m.group(1))
        return out
    m = SHARES_LABEL_RE.match(label)
    if m:
        out["shares"] = int(m.group(1))
        return out
    return out


def _parse_relative_time(raw: str | None, *, now: datetime | None = None) -> str | None:
    """Parse '3 sem', '1 m', '11 m', '1 a', '1 a Editado' -> ISO 8601 aproximado.

    Retorna None se nao parseavel. Precisao e baixa (delta em
    semanas/meses/anos); P6 calibrara melhor. Plan 01-05 anota
    `posted_at_precision='relative'` no JSON.

    Per dom-selectors.md Surface 1 caveat.
    """
    if not raw:
        return None
    m = RELATIVE_TIME_RE.match(raw.strip())
    if not m:
        return None
    n = int(m.group(1))
    unit = m.group(2).lower()
    base = now or datetime.now(timezone.utc)
    if unit == "sem":
        delta = timedelta(weeks=n)
    elif unit == "m":
        delta = timedelta(days=n * 30)  # aproximacao
    elif unit == "a":
        delta = timedelta(days=n * 365)  # aproximacao
    else:
        return None
    return (base - delta).isoformat()


def _detect_media_type(card) -> str:
    """Heuristica sobre presenca de img/video/document. Sempre retorna valor em
    VALID_MEDIA_TYPES_LOCAL. Order: video > carousel > article > image > text.

    Per dom-selectors.md Surface 1 row 'Media type'.
    """
    try:
        return card.evaluate(
            """el => {
                if (el.querySelector('video')) return 'video';
                if (el.querySelector('.update-components-document')) return 'carousel';
                if (el.querySelector('.update-components-article')) return 'article';
                if (el.querySelector('img.update-components-image__image-link, .update-components-image')) return 'image';
                return 'text';
            }"""
        )
    except Exception:  # noqa: BLE001
        return "text"


def _expand_see_more(card) -> bool:
    """Clica em '...ver mais' inline se houver. Retorna True se clicou.

    Per dom-selectors.md Surface 1 row 'Ver mais button'. 30/35 cards
    do spike tinham botao.
    """
    try:
        btn = card.get_by_role("button", name=SEE_MORE_PAT).first
        if btn.count() > 0:
            btn.click(timeout=1500)
            return True
    except Exception:  # noqa: BLE001
        pass
    try:
        span = card.locator("span:has-text('ver mais'), span:has-text('see more')").first
        if span.count() > 0:
            span.click(timeout=1500)
            return True
    except Exception:  # noqa: BLE001
        pass
    return False


def _parse_card(card, *, comment_limit: int) -> PostRecord:
    """D-03: tier critico (raise) vs secundario (warn+null).

    comment_limit nao e usado aqui — comments_list e preenchida pelo
    orchestrator via _extract_top_level_comments. Retornamos comments_list=[].
    """
    # CRITICO: post_id via data-urn (Pitfall 7)
    urn = card.get_attribute("data-urn")
    if not urn or not urn.startswith("urn:li:activity:"):
        raise _CriticalFieldMissing(f"data-urn ausente ou nao-activity: {urn!r}")

    # CRITICO: posted_at via subdesc (relativo, NAO existe <time datetime> em pt-BR)
    sub = card.locator(SUBDESC_SELECTOR).first
    posted_at_raw = sub.inner_text(timeout=2000) if sub.count() > 0 else None
    posted_at_iso = _parse_relative_time(posted_at_raw)
    if not posted_at_iso:
        raise _CriticalFieldMissing(
            f"posted_at nao parseavel em {urn}: subdesc={posted_at_raw!r}"
        )

    # Expandir "ver mais" antes de capturar texto (D-01 spike: 86% dos cards tem)
    _expand_see_more(card)

    # CRITICO: text
    text_loc = card.locator(TEXT_SELECTOR).first
    if text_loc.count() == 0:
        raise _CriticalFieldMissing(f"text ausente em {urn}")
    text = _un_mojibake(text_loc.inner_text(timeout=2000).strip())
    if not text:
        raise _CriticalFieldMissing(f"text vazio em {urn}")
    if len(text) > 6000:  # T-06
        log.warning("text > 6000 chars em %s — truncando", urn)
        text = text[:6000]

    # CRITICO: url
    url = f"https://www.linkedin.com/feed/update/{urn}/"

    # SECUNDARIO: media_type
    media_type = _detect_media_type(card)
    if media_type not in VALID_MEDIA_TYPES_LOCAL:
        log.warning("media_type fora do whitelist em %s: %r — usando 'text'", urn, media_type)
        media_type = "text"

    # SECUNDARIO: reactions/comments/shares via parse de aria-labels (Surface 2)
    reactions: int | None = None
    comments: int | None = None
    shares: int | None = None
    try:
        labels = card.evaluate(
            """el => {
                const arr = [];
                el.querySelectorAll('.social-details-social-counts [aria-label]').forEach(
                    n => arr.push(n.getAttribute('aria-label'))
                );
                return arr;
            }"""
        )
    except Exception as exc:  # noqa: BLE001
        log.warning("metrics aria-labels falharam em %s: %s", urn, exc)
        labels = []

    for lbl in labels or []:
        parsed = _parse_metrics_label(lbl)
        if "reactions" in parsed:
            reactions = parsed["reactions"]
        if "comments" in parsed:
            comments = parsed["comments"]
        if "shares" in parsed:
            shares = parsed["shares"]

    return PostRecord(
        post_id=urn,
        url=url,
        posted_at=posted_at_iso,
        posted_at_precision="relative",
        text=text,
        media_type=media_type,
        reactions=reactions,
        comments=comments,
        shares=shares,
        impressions=None,
        comments_list=[],  # preenchido por _extract_top_level_comments
    )


def _extract_top_level_comments(card, *, limit: int) -> list[dict]:
    """D-06 (mesma page), D-07 (top-level apenas, is_reply=0), D-08 (limit).

    D-12: comment_id DEVE ser URN-shaped (urn:li:comment:...).
    Raise _CriticalFieldMissing se DOM nao expoe URN — hash fallback nao aceitavel.

    Per dom-selectors.md Surface 3.
    """
    if limit <= 0:
        return []

    expander = card.locator(COMMENT_EXPANDER_SELECTOR).first
    if expander.count() == 0:
        return []
    try:
        expander.click(timeout=3000)
    except Exception as exc:  # noqa: BLE001
        log.debug("Expander click falhou: %s", exc)
        return []

    time.sleep(random.uniform(0.8, 1.5))  # jitter humano

    items = card.locator(COMMENT_ITEM_SELECTOR)
    try:
        n = min(items.count(), limit)
    except Exception:  # noqa: BLE001
        return []

    out: list[dict] = []
    for i in range(n):
        item = items.nth(i)
        cid = item.get_attribute("data-id")
        if not cid or not COMMENT_URN_RE.match(cid):
            raise _CriticalFieldMissing(
                f"comment_id non-URN — re-spike (raw={cid!r})"
            )

        author_loc = item.locator(
            "span.comments-comment-meta__description-title, h3.comments-comment-meta__description span"
        ).first
        author = _un_mojibake(author_loc.inner_text(timeout=1500).strip()) if author_loc.count() > 0 else None

        text_loc = item.locator(
            ".comments-comment-item__main-content, span.comments-comment-item__main-content"
        ).first
        if text_loc.count() == 0:
            # Fallback: pegar o texto do article inteiro removendo o meta
            text = _un_mojibake(item.inner_text(timeout=1500).strip())
        else:
            text = _un_mojibake(text_loc.inner_text(timeout=1500).strip())
        if len(text) > 6000:  # T-06
            text = text[:6000]

        time_loc = item.locator("time.comments-comment-meta__data").first
        # Comments tambem usam relativo
        if time_loc.count() > 0:
            posted_at_raw = time_loc.inner_text(timeout=1500).strip()
            posted_at = _parse_relative_time(posted_at_raw)
        else:
            posted_at = None

        out.append({
            "comment_id": cid,
            "author": author,
            "text": text,
            "posted_at": posted_at,
            "reactions": 0,  # nao parseavel via aria-label confiavel em comments; default 0
            "is_reply": 0,   # D-07
        })

    return out


def _extract_posts(
    page,
    *,
    comment_limit: int = 50,
    on_post_extracted: Callable[[dict], None] | None = None,
    max_posts: int | None = None,
) -> list[PostRecord]:
    """SCRAPE-02 + SCRAPE-03 + SCRAPE-04 (via callback).

    Localiza cards via Surface 1 selector, chama _parse_card por card,
    depois _extract_top_level_comments para preencher comments_list.
    Save-as-you-go via on_post_extracted callback (D-05).

    `max_posts` cap permite limitar o sweep (spike processou 35; scraper
    de producao usa default top-N pequeno — D-03 risk budget).
    """
    cards = page.locator(CARD_SELECTOR)
    try:
        n = cards.count()
    except Exception:  # noqa: BLE001
        n = 0
    if max_posts is not None:
        n = min(n, max_posts)
    log.info("Found %d post cards (max_posts=%s)", n, max_posts)

    posts: list[PostRecord] = []
    for i in range(n):
        card = cards.nth(i)
        try:
            try:
                card.scroll_into_view_if_needed(timeout=2000)
            except Exception:  # noqa: BLE001
                pass
            post = _parse_card(card, comment_limit=comment_limit)
            post["comments_list"] = _extract_top_level_comments(card, limit=comment_limit)
        except _CriticalFieldMissing as exc:
            log.error("Critical field missing on card %d: %s", i, exc)
            raise
        posts.append(post)
        if on_post_extracted is not None:
            on_post_extracted(dict(post))
    return posts


def _on_post_extracted_factory(output: Path, profile: str) -> Callable[[dict], None]:
    """D-05: save-as-you-go via write_json_atomic apos cada post."""
    posts_so_far: list[dict] = []

    def _callback(post: dict) -> None:
        posts_so_far.append(post)
        payload = {
            "scraped_at": _now_iso(),
            "profile": profile,
            "count": len(posts_so_far),
            "posts": posts_so_far,
        }
        write_json_atomic(output, payload)

    return _callback


def run(
    profile_slug: str,
    max_scrolls: int,
    output: Path,
    headless: bool,
    *,
    comment_limit: int = 50,
    max_posts: int | None = None,
) -> int:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        log.error("Playwright nao instalado. Rode `pip install -r requirements.txt && playwright install chromium`")
        return 2

    if not PROFILE_DIR.exists():
        log.error("Profile %s nao existe. Rode `python scripts/setup_session.py` primeiro.", PROFILE_DIR)
        return 2

    output.parent.mkdir(parents=True, exist_ok=True)
    activity_url = f"https://www.linkedin.com/in/{profile_slug}/recent-activity/all/"

    log.info("Abrindo %s", activity_url)
    posts: list[dict] = []

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=headless,
            viewport={"width": 1280, "height": 1024},
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(activity_url, wait_until="domcontentloaded")

        time.sleep(2)
        breaker = _check_circuit_breaker(page)
        if breaker:
            log.error("Circuit breaker (pre-scroll): %s. Aborte e refaca login.", breaker)
            ctx.close()
            return 3

        last_h = -1
        stable = 0
        for i in range(max_scrolls):
            log.info("Scroll %d/%d", i + 1, max_scrolls)
            try:
                h = page.evaluate("() => document.body.scrollHeight")
                if h == last_h:
                    stable += 1
                    if stable >= 2:
                        log.info("scrollHeight estavel — fim do feed detectado")
                        break
                else:
                    stable = 0
                last_h = h
            except Exception:  # noqa: BLE001
                pass
            page.evaluate("window.scrollBy(0, document.body.scrollHeight)")
            time.sleep(random.uniform(1.5, 3.5))

        # Circuit breaker apos scrolls (Pitfall 4)
        breaker = _check_circuit_breaker(page)
        if breaker:
            log.error("Circuit breaker (pos-scroll): %s. Save-as-you-go preservou parciais.", breaker)
            ctx.close()
            return 3

        page.evaluate("() => window.scrollTo(0, 0)")
        time.sleep(1)

        callback = _on_post_extracted_factory(output, profile_slug)
        posts = _extract_posts(
            page,
            comment_limit=comment_limit,
            on_post_extracted=callback,
            max_posts=max_posts,
        )

        # Circuit breaker apos extracao (Pitfall 4)
        breaker = _check_circuit_breaker(page)
        if breaker:
            log.warning("Circuit breaker pos-extract: %s. JSON ja salvo via save-as-you-go.", breaker)

        ctx.close()

    # Write final consolidado (idempotente — callback ja escreveu)
    payload = {
        "scraped_at": _now_iso(),
        "profile": profile_slug,
        "count": len(posts),
        "posts": posts,
    }
    write_json_atomic(output, payload)
    log.info("Salvo %d posts em %s", len(posts), output)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile-slug", required=True, help="Ex: matheuszacche")
    ap.add_argument("--max-scrolls", type=int, default=5)
    ap.add_argument("--comment-limit", type=int, default=50,
                    help="Max comentarios top-level por post (D-08)")
    ap.add_argument("--max-posts", type=int, default=None,
                    help="Limita N posts (default = todos visiveis apos scrolls)")
    ap.add_argument("--output", type=Path, default=Path("runs/latest/activity.json"))
    ap.add_argument("--headless", action="store_true")
    args = ap.parse_args()
    return run(
        args.profile_slug,
        args.max_scrolls,
        args.output,
        args.headless,
        comment_limit=args.comment_limit,
        max_posts=args.max_posts,
    )


if __name__ == "__main__":
    sys.exit(main())
