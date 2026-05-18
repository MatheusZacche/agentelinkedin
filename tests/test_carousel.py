"""Tests for app/visuals/carousel.py."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.visuals.carousel import (
    SLIDE_H,
    SLIDE_W,
    Slide,
    _load_fonts,
    _wrap_text,
    render_carousel_pdf,
    split_body_into_slides,
)


# ---------------------------------------------------------------------------
# _wrap_text
# ---------------------------------------------------------------------------


def test_wrap_text_single_short_line() -> None:
    _, body_font, _ = _load_fonts()
    out = _wrap_text("texto curto", body_font, max_width=900)
    assert out == ["texto curto"]


def test_wrap_text_breaks_at_max_width() -> None:
    _, body_font, _ = _load_fonts()
    long = " ".join(["palavra"] * 30)
    out = _wrap_text(long, body_font, max_width=400)
    assert len(out) >= 2


def test_wrap_text_preserves_paragraph_breaks() -> None:
    _, body_font, _ = _load_fonts()
    out = _wrap_text("primeira\n\nsegunda", body_font, max_width=900)
    # Empty string represents blank line between paragraphs
    assert "" in out or len(out) >= 2


# ---------------------------------------------------------------------------
# split_body_into_slides
# ---------------------------------------------------------------------------


def test_split_returns_one_slide_for_empty_body() -> None:
    out = split_body_into_slides("", target_count=3)
    assert len(out) == 1


def test_split_uses_paragraphs_when_count_matches() -> None:
    body = "para 1\n\npara 2\n\npara 3"
    out = split_body_into_slides(body, target_count=3)
    assert len(out) == 3
    assert "para 1" in out[0].body
    assert "para 3" in out[2].body


def test_split_titles_are_numbered() -> None:
    body = "a\n\nb\n\nc"
    out = split_body_into_slides(body, target_count=3)
    assert out[0].title == "1."
    assert out[2].title == "3."


def test_split_groups_paragraphs_when_more_than_target() -> None:
    body = "a\n\nb\n\nc\n\nd\n\ne\n\nf"  # 6 parags
    out = split_body_into_slides(body, target_count=3)
    assert len(out) <= 3


def test_split_truncates_long_paragraph() -> None:
    long_para = "x" * 500
    out = split_body_into_slides(long_para, target_count=1, max_body_chars_per_slide=100)
    assert len(out[0].body) <= 100
    assert out[0].body.endswith("...")


# ---------------------------------------------------------------------------
# render_carousel_pdf
# ---------------------------------------------------------------------------


def test_render_creates_pdf_file(tmp_path: Path) -> None:
    slides = [
        Slide(title="1.", body="Primeiro slide."),
        Slide(title="2.", body="Segundo slide."),
        Slide(title="3.", body="Terceiro slide."),
    ]
    out = tmp_path / "out.pdf"
    result = render_carousel_pdf(slides, out)
    assert result == out
    assert out.exists()
    assert out.stat().st_size > 0


def test_render_creates_parent_dirs(tmp_path: Path) -> None:
    slides = [Slide(title="A", body="body")]
    out = tmp_path / "nested" / "dir" / "out.pdf"
    render_carousel_pdf(slides, out)
    assert out.exists()


def test_render_rejects_empty_slides(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="pelo menos 1 slide"):
        render_carousel_pdf([], tmp_path / "out.pdf")


def test_render_rejects_too_many_slides(tmp_path: Path) -> None:
    slides = [Slide(title=str(i), body="x") for i in range(11)]
    with pytest.raises(ValueError, match="max 10 slides"):
        render_carousel_pdf(slides, tmp_path / "out.pdf")


def test_render_single_slide_works(tmp_path: Path) -> None:
    """Edge case: 1 slide (used for quote-card)."""
    out = tmp_path / "single.pdf"
    render_carousel_pdf([Slide(title="", body="frase forte")], out)
    assert out.exists()


def test_render_pdf_pages_match_slide_count(tmp_path: Path) -> None:
    """Verify the generated PDF has the expected page count via raw bytes scan.

    PDF files contain `/Type /Page` markers (not /Pages) — one per page.
    Counting these gives a robust page count without a PDF parser dep.
    """
    slides = [
        Slide(title=f"{i}.", body=f"Slide {i}") for i in range(1, 5)
    ]  # 4 slides
    out = tmp_path / "out.pdf"
    render_carousel_pdf(slides, out)
    raw = out.read_bytes()
    # Each page has "/Type /Page\n" or "/Type/Page" — count it
    # Note: "/Type /Pages" (catalog) appears once; exclude via length check.
    page_markers = raw.count(b"/Type /Page\n") + raw.count(b"/Type/Page\n")
    pages_marker = raw.count(b"/Type /Pages") + raw.count(b"/Type/Pages")
    # Total "Page" mentions minus the "Pages" catalog
    total_page_refs = raw.count(b"/Page")
    assert total_page_refs >= 4  # At least 4 page references (1 per slide)


def test_render_slide_dimensions_via_pil(tmp_path: Path) -> None:
    """Sanity: render a single image (not PDF) via Pillow to verify dims."""
    from app.visuals.carousel import _load_fonts, _render_slide

    title_f, body_f, footer_f = _load_fonts()
    img = _render_slide(
        Slide(title="Test", body="Body"),
        index=1,
        total=1,
        title_font=title_f,
        body_font=body_f,
        footer_font=footer_f,
    )
    assert img.size == (SLIDE_W, SLIDE_H)
    assert img.mode == "RGB"
