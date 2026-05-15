"""Live DOM selector tests.

Requires authenticated browser (run `python scripts/setup_session.py` first).
Run with: pytest -m live tests/test_dom_selectors_live.py

Cada teste assert que selector documentado em references/dom-selectors.md
ainda funciona contra o DOM real do LinkedIn. Falha aqui = DOM drift —
atualizar dom-selectors.md (re-rodar `_dom_spike_v5_full.py`).

Estes testes NAO contribuem pra suite default (`pytest -m "not live"`).
"""
import os
import re
import time
from pathlib import Path

import pytest

# Imports de playwright sao opcionais — testes sao skipados se nao instalado
playwright = pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright  # noqa: E402

PROFILE_DIR = Path(".browser_profile").resolve()
PROFILE_SLUG = os.environ.get("LINKEDIN_PROFILE_SLUG", "matheuszacche")
ACTIVITY_URL = f"https://www.linkedin.com/in/{PROFILE_SLUG}/recent-activity/all/"

CARD_SELECTOR = "div.feed-shared-update-v2[data-urn*='activity']"


@pytest.fixture(scope="module")
def live_page():
    """Persistent context apontando para .browser_profile/. Skipa se ausente."""
    if not PROFILE_DIR.exists():
        pytest.skip(
            "run `python scripts/setup_session.py` primeiro para popular .browser_profile/"
        )
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=False,
            viewport={"width": 1280, "height": 900},
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(ACTIVITY_URL, wait_until="domcontentloaded")
        page.wait_for_timeout(3000)
        yield page
        ctx.close()


@pytest.mark.live
def test_post_card_locator_finds_at_least_one(live_page) -> None:
    """SCRAPE-01: card selector retorna >= 1 elemento."""
    cards = live_page.locator(CARD_SELECTOR)
    assert cards.count() >= 1, "nenhum card encontrado — selector quebrou OU sessao expirou"


@pytest.mark.live
def test_post_card_has_urn_activity(live_page) -> None:
    """SCRAPE-02 critical: pelo menos 1 card tem data-urn comecando com urn:li:activity:"""
    cards = live_page.locator(CARD_SELECTOR)
    found_activity = False
    for i in range(min(cards.count(), 10)):
        urn = cards.nth(i).get_attribute("data-urn")
        if urn and urn.startswith("urn:li:activity:"):
            found_activity = True
            break
    assert found_activity, "nenhum card com data-urn=urn:li:activity:* — Pitfall 7"


@pytest.mark.live
def test_post_text_present(live_page) -> None:
    """SCRAPE-02 critical: pelo menos 1 card tem texto via div.update-components-text."""
    cards = live_page.locator(CARD_SELECTOR)
    found_text = False
    for i in range(min(cards.count(), 10)):
        text_loc = cards.nth(i).locator("div.update-components-text").first
        if text_loc.count() > 0:
            txt = text_loc.inner_text(timeout=2000).strip()
            if len(txt) > 10:
                found_text = True
                break
    assert found_text, "nenhum card com div.update-components-text contendo texto"


@pytest.mark.live
def test_post_subdescription_has_relative_time(live_page) -> None:
    """SCRAPE-02 critical: subdesc tem timestamp relativo ('3 sem', '1 m', '1 a').

    NAO existe `<time datetime>` no card (caveat documentado em dom-selectors.md).
    """
    relative_pat = re.compile(r"\b\d+\s*(sem|m|a)\b", re.IGNORECASE)
    cards = live_page.locator(CARD_SELECTOR)
    found = False
    for i in range(min(cards.count(), 10)):
        sub = cards.nth(i).locator(".update-components-actor__sub-description").first
        if sub.count() > 0:
            txt = sub.inner_text(timeout=2000)
            if relative_pat.search(txt):
                found = True
                break
    assert found, "nenhum card com subdesc no formato relativo (ex: '3 sem'/'1 m'/'1 a')"


@pytest.mark.live
def test_metrics_container_aria_labels_parseable(live_page) -> None:
    """SCRAPE-02 secondary: aria-labels do social-details-social-counts seguem
    pelo menos UM dos 3 formatos esperados (reactions/comments/shares)."""
    expected_pats = [
        re.compile(r"e mais \d+ pessoas?", re.IGNORECASE),     # "Voce e mais 34 pessoas"
        re.compile(r"\d+ reaco", re.IGNORECASE),                # "37 reacoes"
        re.compile(r"\d+ comentari", re.IGNORECASE),            # "3 comentarios..."
        re.compile(r"\d+ compartilhamento", re.IGNORECASE),     # "1 compartilhamento..."
    ]
    cards = live_page.locator(CARD_SELECTOR)
    found_match = False
    for i in range(min(cards.count(), 10)):
        labels = cards.nth(i).evaluate(
            """el => {
                const arr = [];
                el.querySelectorAll('.social-details-social-counts [aria-label]').forEach(
                    n => arr.push(n.getAttribute('aria-label'))
                );
                return arr;
            }"""
        )
        if any(pat.search(lbl) for lbl in labels for pat in expected_pats):
            found_match = True
            break
    assert found_match, "nenhum card com aria-label de metrics nos formatos esperados"


@pytest.mark.live
def test_comment_entity_has_urn_data_id(live_page) -> None:
    """D-12 critical: ao expandir comments de 1 post com >0 comments, o
    article.comments-comment-entity tem data-id URN-shaped."""
    cards = live_page.locator(CARD_SELECTOR)
    urn_pat = re.compile(r"^urn:li:comment:")
    for i in range(min(cards.count(), 10)):
        card = cards.nth(i)
        expander = card.locator("button[aria-label*='omentário']").first
        if expander.count() == 0:
            continue
        try:
            card.scroll_into_view_if_needed(timeout=2000)
            expander.click(timeout=3000)
            live_page.wait_for_timeout(2500)
        except Exception:
            continue
        items = card.locator("article.comments-comment-entity")
        if items.count() == 0:
            continue
        for j in range(min(items.count(), 5)):
            data_id = items.nth(j).get_attribute("data-id")
            if data_id and urn_pat.match(data_id):
                return  # passou
    pytest.fail(
        "nenhum article.comments-comment-entity com data-id URN-shaped — "
        "D-12 idempotency em risco (hash fallback nao aceitavel)"
    )


@pytest.mark.live
def test_end_of_list_sentinel_or_scrollheight_stable(live_page) -> None:
    """SCRAPE-04 fim: apos N scrolls, scrollHeight estabiliza em 2 leituras
    consecutivas OU texto sentinel aparece."""
    sentinel_texts = [
        "Voce viu tudo", "voce viu tudo", "Voce esta atualizado",
        "You're all caught up", "End of feed", "todas as atualizacoes",
    ]
    last_h = -1
    stable = 0
    for _ in range(10):
        h = live_page.evaluate("() => document.body.scrollHeight")
        if h == last_h:
            stable += 1
            if stable >= 2:
                return  # passou
        else:
            stable = 0
        last_h = h
        live_page.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
        time.sleep(2.5)

    for snippet in sentinel_texts:
        if live_page.get_by_text(snippet, exact=False).count() > 0:
            return

    pytest.fail(
        f"scrollHeight nao estabilizou em 10 scrolls (last={last_h}) e nenhum "
        f"texto sentinel apareceu — fim do feed nao detectavel"
    )
