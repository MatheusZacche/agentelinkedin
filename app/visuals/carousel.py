"""Pillow-based carousel PDF generator.

Recebe lista de slides (title + body), renderiza cada um como pagina 1080x1350
(formato LinkedIn carousel), exporta PDF. Sem dependencias externas alem de
Pillow (ja em requirements.txt).

Tipografia:
  - Title: Segoe UI Semibold 64pt (fallback Arial Bold)
  - Body: Segoe UI 36pt (fallback Arial)
  - Page number: Segoe UI 24pt no canto inferior direito
  - Cor: texto cinza escuro #1F2937 sobre background creme #FAFAFA
  - Accent: barra vertical esquerda #2563EB (azul sobrio)

Decisao: layout fixo simples > tentar template engine. Iteravel quando user
quiser variar visualmente — adicionar parametro `tone` mapeando pra paleta.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

from PIL import Image, ImageDraw, ImageFont

# Layout constants — LinkedIn carousel target.
SLIDE_W: int = 1080
SLIDE_H: int = 1350

# Cores
COLOR_BG: tuple[int, int, int] = (250, 250, 250)
COLOR_TEXT: tuple[int, int, int] = (31, 41, 55)
COLOR_ACCENT: tuple[int, int, int] = (37, 99, 235)
COLOR_MUTED: tuple[int, int, int] = (107, 114, 128)

# Padding e margens
PADDING_X: int = 80
PADDING_TOP: int = 120
PADDING_BOTTOM: int = 80
ACCENT_BAR_WIDTH: int = 8
ACCENT_BAR_HEIGHT: int = 100

# Font sizes
FONT_TITLE_PX: int = 64
FONT_BODY_PX: int = 36
FONT_FOOTER_PX: int = 24
LINE_SPACING_TITLE: int = 12
LINE_SPACING_BODY: int = 10


@dataclass(frozen=True)
class Slide:
    """Slide unit — title opcional + body."""

    title: str
    body: str


# ---------------------------------------------------------------------------
# Font loading — system fonts on Windows; fallback to PIL default if missing.
# ---------------------------------------------------------------------------


def _system_font_paths() -> tuple[Path, Path]:
    """Retorna (bold_path, regular_path); first existing pair wins."""
    candidates: list[tuple[Path, Path]] = []
    if sys.platform == "win32":
        win_fonts = Path("C:/Windows/Fonts")
        candidates = [
            (win_fonts / "seguisb.ttf", win_fonts / "segoeui.ttf"),
            (win_fonts / "arialbd.ttf", win_fonts / "arial.ttf"),
            (win_fonts / "calibrib.ttf", win_fonts / "calibri.ttf"),
        ]
    elif sys.platform == "darwin":
        candidates = [
            (
                Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
                Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
            ),
        ]
    else:  # linux
        candidates = [
            (
                Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
                Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            ),
        ]
    for bold, regular in candidates:
        if bold.exists() and regular.exists():
            return bold, regular
    # Fallback: usa o primeiro candidato (Pillow vai dar erro se faltar e
    # caller catches em load_fonts; otherwise default font)
    return candidates[0] if candidates else (Path("arial.ttf"), Path("arial.ttf"))


def _load_fonts(
    title_px: int = FONT_TITLE_PX,
    body_px: int = FONT_BODY_PX,
    footer_px: int = FONT_FOOTER_PX,
) -> tuple[ImageFont.ImageFont, ImageFont.ImageFont, ImageFont.ImageFont]:
    """Retorna (title_font, body_font, footer_font); fallback pra default se falhar."""
    bold_path, regular_path = _system_font_paths()
    try:
        title = ImageFont.truetype(str(bold_path), title_px)
        body = ImageFont.truetype(str(regular_path), body_px)
        footer = ImageFont.truetype(str(regular_path), footer_px)
        return title, body, footer
    except OSError:
        # Sem TTF disponivel; PIL default e bitmap, qualidade baixa mas valido.
        default = ImageFont.load_default()
        return default, default, default


# ---------------------------------------------------------------------------
# Word wrapping
# ---------------------------------------------------------------------------


def _wrap_text(
    text: str,
    font: ImageFont.ImageFont,
    max_width: int,
) -> list[str]:
    """Quebra `text` em linhas que cabem em `max_width` pixels usando font.getlength."""
    lines: list[str] = []
    for paragraph in text.split("\n"):
        if not paragraph.strip():
            lines.append("")
            continue
        words = paragraph.split()
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            try:
                width = font.getlength(candidate)
            except AttributeError:
                # PIL default font path; estimate via len
                width = len(candidate) * 10
            if width <= max_width:
                current = candidate
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)
    return lines


# ---------------------------------------------------------------------------
# Per-slide rendering
# ---------------------------------------------------------------------------


def _render_slide(
    slide: Slide,
    *,
    index: int,
    total: int,
    title_font: ImageFont.ImageFont,
    body_font: ImageFont.ImageFont,
    footer_font: ImageFont.ImageFont,
) -> Image.Image:
    """Renderiza um slide como PIL.Image."""
    img = Image.new("RGB", (SLIDE_W, SLIDE_H), color=COLOR_BG)
    draw = ImageDraw.Draw(img)

    # Accent bar (lateral esquerda no topo)
    draw.rectangle(
        [
            (PADDING_X - 16, PADDING_TOP - 16),
            (PADDING_X - 16 + ACCENT_BAR_WIDTH, PADDING_TOP - 16 + ACCENT_BAR_HEIGHT),
        ],
        fill=COLOR_ACCENT,
    )

    available_width = SLIDE_W - 2 * PADDING_X
    y = PADDING_TOP

    # Title
    if slide.title:
        title_lines = _wrap_text(slide.title, title_font, available_width)
        for line in title_lines:
            draw.text((PADDING_X, y), line, font=title_font, fill=COLOR_TEXT)
            y += FONT_TITLE_PX + LINE_SPACING_TITLE
        y += 40  # Gap entre title e body

    # Body
    body_lines = _wrap_text(slide.body, body_font, available_width)
    for line in body_lines:
        draw.text((PADDING_X, y), line, font=body_font, fill=COLOR_TEXT)
        y += FONT_BODY_PX + LINE_SPACING_BODY
        if y > SLIDE_H - PADDING_BOTTOM - 60:
            # Body excedeu — corta com elipse defensiva
            draw.text((PADDING_X, y - FONT_BODY_PX), "...", font=body_font, fill=COLOR_MUTED)
            break

    # Footer: "n / total" no canto inferior direito
    footer_text = f"{index} / {total}"
    try:
        footer_width = footer_font.getlength(footer_text)
    except AttributeError:
        footer_width = len(footer_text) * 8
    draw.text(
        (SLIDE_W - PADDING_X - int(footer_width), SLIDE_H - PADDING_BOTTOM),
        footer_text,
        font=footer_font,
        fill=COLOR_MUTED,
    )

    return img


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def render_carousel_pdf(slides: Sequence[Slide], output_path: Path) -> Path:
    """Renderiza N slides como PDF multi-pagina, salva em output_path.

    Args:
        slides: lista de Slide (title + body). Min 1, max 10.
        output_path: arquivo .pdf de destino.

    Returns:
        output_path resolvido. Levanta ValueError se slides vazio.
    """
    if not slides:
        raise ValueError("render_carousel_pdf requer pelo menos 1 slide")
    if len(slides) > 10:
        raise ValueError(f"max 10 slides; recebido {len(slides)}")

    title_font, body_font, footer_font = _load_fonts()

    images: list[Image.Image] = []
    total = len(slides)
    for idx, slide in enumerate(slides, start=1):
        images.append(
            _render_slide(
                slide,
                index=idx,
                total=total,
                title_font=title_font,
                body_font=body_font,
                footer_font=footer_font,
            )
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    # Pillow save de PDF multi-page: passa first image + append_images
    first, rest = images[0], images[1:]
    first.save(
        output_path,
        format="PDF",
        save_all=True,
        append_images=rest,
        resolution=150.0,
    )
    return output_path


def split_body_into_slides(
    body: str,
    *,
    target_count: int,
    max_body_chars_per_slide: int = 280,
) -> list[Slide]:
    """Split heuristico do body em N slides aproximadamente equilibrados.

    Estrategia:
      1. Tentar split por linhas em branco (paragrafos). Se #paragrafos == target,
         usa direto.
      2. Caso contrario, junta paragrafos consecutivos ate atingir target_count
         grupos balanceados por char count.
      3. Cada slide recebe titulo numerado simples (e.g., "1.", "2.") + body.

    Args:
        body: texto cru do post.
        target_count: numero de slides desejado.
        max_body_chars_per_slide: trim defensivo se um paragrafo for muito longo.

    Returns:
        Lista de Slide com len <= target_count.
    """
    paragraphs = [p.strip() for p in body.split("\n\n") if p.strip()]
    if not paragraphs:
        return [Slide(title="", body=body[:max_body_chars_per_slide])]

    if len(paragraphs) <= target_count:
        chunks = paragraphs
    else:
        # Junta paragrafos em target_count grupos balanceados
        per_group = max(1, len(paragraphs) // target_count)
        chunks = []
        for i in range(0, len(paragraphs), per_group):
            chunk_paras = paragraphs[i : i + per_group]
            chunks.append("\n\n".join(chunk_paras))
            if len(chunks) == target_count - 1:
                # Ultimo grupo: junta tudo que sobrou
                remaining = paragraphs[i + per_group :]
                if remaining:
                    chunks.append("\n\n".join(remaining))
                break

    slides: list[Slide] = []
    for idx, chunk in enumerate(chunks, start=1):
        trimmed = chunk if len(chunk) <= max_body_chars_per_slide else (
            chunk[: max_body_chars_per_slide - 3].rstrip() + "..."
        )
        slides.append(Slide(title=f"{idx}.", body=trimmed))
    return slides
