"""Unit tests for scrape_my_activity helpers e _extract_posts.

5 testes puros (_parse_count) + 5 DOM mock tests (page.set_content) + 3 testes
puros dos novos parsers (_parse_metrics_label, _parse_relative_time).

Nao toca o LinkedIn real (sem .browser_profile/).
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

# Permite importar scripts/scrape_my_activity.py como modulo
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.scrape_my_activity import (  # noqa: E402
    _CriticalFieldMissing,
    _extract_posts,
    _parse_count,
    _parse_metrics_label,
    _parse_relative_time,
)


# ============================================================================
# _parse_count (5 testes)
# ============================================================================

@pytest.mark.parametrize("raw,expected", [
    ("42", 42),
    ("0", 0),
    ("1234", 1234),
])
def test_parse_count_simple_integers(raw, expected) -> None:
    assert _parse_count(raw) == expected


def test_parse_count_thousand_separator() -> None:
    assert _parse_count("1,234") == 1234
    assert _parse_count("12,345,678") == 12345678


@pytest.mark.parametrize("raw,expected", [
    ("1.2K", 1200),
    ("2k", 2000),
    ("10K", 10000),
])
def test_parse_count_k_suffix(raw, expected) -> None:
    assert _parse_count(raw) == expected


@pytest.mark.parametrize("raw,expected", [
    ("1.5M", 1500000),
    ("3M", 3000000),
])
def test_parse_count_m_suffix(raw, expected) -> None:
    assert _parse_count(raw) == expected


@pytest.mark.parametrize("raw", ["--", "", "N/A", "abc", None])
def test_parse_count_returns_none_on_unparseable(raw) -> None:
    assert _parse_count(raw) is None


# ============================================================================
# _parse_metrics_label (3 testes — Surface 2)
# ============================================================================

@pytest.mark.parametrize("label,expected", [
    ("Voce e mais 34 pessoas", {"reactions": 35}),
    ("Bruna Teixeira e mais 12 pessoas", {"reactions": 13}),
    ("37 reacoes", {"reactions": 37}),
])
def test_parse_metrics_label_reactions(label, expected) -> None:
    assert _parse_metrics_label(label) == expected


@pytest.mark.parametrize("label,expected", [
    ("3 comentarios sobre a publicacao de Matheus", {"comments": 3}),
    ("1 comentario sobre a publicacao de Matheus", {"comments": 1}),
])
def test_parse_metrics_label_comments(label, expected) -> None:
    assert _parse_metrics_label(label) == expected


@pytest.mark.parametrize("label,expected", [
    ("2 compartilhamentos da publicacao de Matheus", {"shares": 2}),
    ("1 compartilhamento da publicacao de Matheus", {"shares": 1}),
    ("", {}),
    ("texto qualquer sem padrao", {}),
])
def test_parse_metrics_label_shares_and_unknown(label, expected) -> None:
    assert _parse_metrics_label(label) == expected


# ============================================================================
# _parse_relative_time (3 testes — Surface 1 caveat)
# ============================================================================

def test_parse_relative_time_weeks() -> None:
    base = datetime(2026, 5, 15, 12, 0, 0, tzinfo=timezone.utc)
    r = _parse_relative_time("3 sem", now=base)
    assert r is not None
    parsed = datetime.fromisoformat(r)
    assert (base - parsed).days == 21


def test_parse_relative_time_months_and_years() -> None:
    base = datetime(2026, 5, 15, 12, 0, 0, tzinfo=timezone.utc)
    r_month = _parse_relative_time("1 m", now=base)
    r_year = _parse_relative_time("1 a", now=base)
    r_year_edited = _parse_relative_time("1 a Editado", now=base)
    assert r_month is not None and "2026-04" in r_month
    assert r_year is not None and r_year.startswith("2025-")
    # "Editado" sufix nao quebra parse
    assert r_year_edited is not None and r_year_edited.startswith("2025-")


@pytest.mark.parametrize("raw", ["", None, "xyz", "abc def", "ontem"])
def test_parse_relative_time_returns_none_on_unparseable(raw) -> None:
    assert _parse_relative_time(raw) is None


# ============================================================================
# _extract_posts DOM mocks (5 testes — usa Playwright headless + set_content)
# ============================================================================

_playwright = pytest.importorskip("playwright", reason="playwright nao instalado")
from playwright.sync_api import sync_playwright  # noqa: E402


@pytest.fixture(scope="module")
def chromium_page():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        yield page
        browser.close()


CARD_BASE = """
<!doctype html>
<html><body>
<div class="feed-shared-update-v2 feed-shared-update-v2--minimal-padding"
     data-urn="urn:li:activity:7012345001" id="ember99" role="article">
  <div class="update-components-actor__container">
    <span class="update-components-actor__sub-description">
      <span>3 sem &middot;</span>
    </span>
  </div>
  <div class="update-components-text">Texto do post de exemplo</div>
  <div class="social-details-social-counts">
    <button aria-label="Voce e mais 34 pessoas" type="button"></button>
    <button aria-label="3 comentarios sobre a publicacao de Matheus" type="button"></button>
    <button aria-label="1 compartilhamento da publicacao de Matheus" type="button"></button>
  </div>
</div>
</body></html>
"""


def test_extract_posts_parses_critical_fields(chromium_page) -> None:
    chromium_page.set_content(CARD_BASE)
    chromium_page.wait_for_load_state("domcontentloaded")
    posts = _extract_posts(chromium_page, comment_limit=0)
    assert len(posts) == 1
    p = posts[0]
    assert p["post_id"] == "urn:li:activity:7012345001"
    assert p["url"] == "https://www.linkedin.com/feed/update/urn:li:activity:7012345001/"
    assert p["text"].startswith("Texto do post")
    assert p["posted_at"] is not None
    assert p["posted_at_precision"] == "relative"
    assert p["reactions"] == 35
    assert p["comments"] == 3
    assert p["shares"] == 1
    assert p["impressions"] is None
    assert p["comments_list"] == []  # comment_limit=0


def test_extract_posts_returns_empty_when_no_cards(chromium_page) -> None:
    chromium_page.set_content("<!doctype html><html><body><p>sem cards</p></body></html>")
    chromium_page.wait_for_load_state("domcontentloaded")
    posts = _extract_posts(chromium_page, comment_limit=0)
    assert posts == []


def test_extract_posts_filters_non_activity_urn(chromium_page) -> None:
    """Pitfall 7: cards com data-urn=urn:li:ugcPost:... sao filtrados pelo
    seletor (CARD_SELECTOR exige data-urn*='activity'), entao _extract_posts
    retorna lista vazia em vez de raise."""
    html = CARD_BASE.replace(
        'data-urn="urn:li:activity:7012345001"',
        'data-urn="urn:li:ugcPost:7012345001"',
    )
    chromium_page.set_content(html)
    chromium_page.wait_for_load_state("domcontentloaded")
    posts = _extract_posts(chromium_page, comment_limit=0)
    assert posts == []


def test_extract_posts_raises_on_missing_text(chromium_page) -> None:
    html = CARD_BASE.replace(
        '<div class="update-components-text">Texto do post de exemplo</div>',
        "",
    )
    chromium_page.set_content(html)
    chromium_page.wait_for_load_state("domcontentloaded")
    with pytest.raises(_CriticalFieldMissing, match="text ausente"):
        _extract_posts(chromium_page, comment_limit=0)


def test_extract_posts_raises_on_unparseable_subdesc(chromium_page) -> None:
    """Spike: subdesc tem '3 sem'/'1 m'/'1 a'. Se nao casar, raise."""
    html = CARD_BASE.replace(
        "<span>3 sem &middot;</span>",
        "<span>ontem</span>",  # nao casa RELATIVE_TIME_RE
    )
    chromium_page.set_content(html)
    chromium_page.wait_for_load_state("domcontentloaded")
    with pytest.raises(_CriticalFieldMissing, match="posted_at"):
        _extract_posts(chromium_page, comment_limit=0)


def test_extract_posts_secondary_fields_none_when_metrics_missing(chromium_page, caplog) -> None:
    """D-03: criticos OK + sem metrics -> reactions/comments/shares = None, sem raise."""
    html = CARD_BASE.replace(
        '<div class="social-details-social-counts">',
        '<div class="empty-counts" style="display:none">',
    ).replace(
        '<button aria-label="Voce e mais 34 pessoas" type="button"></button>',
        "",
    ).replace(
        '<button aria-label="3 comentarios sobre a publicacao de Matheus" type="button"></button>',
        "",
    ).replace(
        '<button aria-label="1 compartilhamento da publicacao de Matheus" type="button"></button>',
        "",
    )
    chromium_page.set_content(html)
    chromium_page.wait_for_load_state("domcontentloaded")
    with caplog.at_level("WARNING"):
        posts = _extract_posts(chromium_page, comment_limit=0)
    assert len(posts) == 1
    assert posts[0]["reactions"] is None
    assert posts[0]["comments"] is None
    assert posts[0]["shares"] is None


def test_extract_posts_calls_on_post_extracted_callback(chromium_page) -> None:
    """D-05: callback chamado 1x por post (mesmo se 1 card aqui)."""
    chromium_page.set_content(CARD_BASE)
    chromium_page.wait_for_load_state("domcontentloaded")
    sink: list[dict] = []
    _extract_posts(chromium_page, comment_limit=0, on_post_extracted=sink.append)
    assert len(sink) == 1
    assert sink[0]["post_id"] == "urn:li:activity:7012345001"


def test_extract_posts_constructs_url_from_urn(chromium_page) -> None:
    chromium_page.set_content(CARD_BASE)
    chromium_page.wait_for_load_state("domcontentloaded")
    posts = _extract_posts(chromium_page, comment_limit=0)
    assert posts[0]["url"].endswith("/urn:li:activity:7012345001/")
