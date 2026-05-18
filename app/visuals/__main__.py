"""Visuals CLI — `python -m app.visuals carousel --draft <path>`.

Le draft .md (frontmatter + body), chama art_director pra escolher tipo,
gera PDF carousel se aplicavel. Pula geracao quando art_director sugere
no-visual ou quote-card (este ultimo deferred — v1 nao implementa).

Exit codes (PATTERNS S3):
    0  sucesso (PDF gerado OU no-visual decidido sem erro)
    2  argparse invalido (default)
    5  refused (draft missing, draft sem body, etc)
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import frontmatter

from app._io import print_json
from app.visuals.art_director import DraftInput, decide_visual
from app.visuals.carousel import render_carousel_pdf, split_body_into_slides

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("visuals")

_EXIT_OK = 0
_EXIT_REFUSED = 5


def _validate_path_argument(p: Path) -> Path:
    """T-2b-04 mitigation: resolve + check workspace/home scope."""
    resolved = p.resolve()
    root = Path.cwd().resolve()
    home = Path.home().resolve()
    if not (
        str(resolved).startswith(str(root)) or str(resolved).startswith(str(home))
    ):
        raise ValueError(f"path fora do workspace/home: {p}")
    return resolved


def _load_draft(draft_path: Path) -> DraftInput:
    """Parse draft .md em DraftInput (subset com body + frontmatter relevant)."""
    post = frontmatter.load(str(draft_path))
    meta = dict(post.metadata)
    return DraftInput(
        body=post.content,
        angle=str(meta.get("angle", "(sem angulo)")),
        framework=str(meta.get("framework", "(sem framework)")),
        hook_type=str(meta.get("hook_type", "(n/a)")),
    )


def _cmd_carousel(args: argparse.Namespace) -> int:
    """Pipeline: load draft -> art_director -> carousel (se aplicavel)."""
    draft_path = _validate_path_argument(args.draft)
    if not draft_path.exists():
        print_json(
            {
                "status": "refused",
                "reason": "draft_missing",
                "path": str(draft_path),
                "suggestion": "rode `python -m app.presenter --run <run_dir>` primeiro",
            }
        )
        return _EXIT_REFUSED

    draft = _load_draft(draft_path)
    if not draft.body.strip():
        print_json(
            {
                "status": "refused",
                "reason": "empty_body",
                "path": str(draft_path),
            }
        )
        return _EXIT_REFUSED

    log.info("art_director analisando draft: %s", draft_path.name)
    direction = decide_visual(draft)

    output_path = _validate_path_argument(args.output)

    payload = {
        "status": "ok",
        "visual_type": direction.visual_type,
        "slide_count": direction.slide_count,
        "tone": direction.tone,
        "rationale": direction.rationale,
        "draft_path": str(draft_path),
    }

    if direction.visual_type == "no-visual":
        payload["asset_path"] = None
        payload["message"] = "art_director recomendou no-visual; nada renderizado"
        print_json(payload)
        log.info("no-visual: %s", direction.rationale)
        return _EXIT_OK

    if direction.visual_type == "quote-card":
        # v1: nao implementa quote_card; cai pra carousel-1 como aproximacao
        log.warning("quote-card deferido em v1; renderizando como carousel-1 slide")
        slides = [
            type(
                "Slide",
                (),
                {"title": "", "body": draft.body[:280]},
            )()
        ]
        from app.visuals.carousel import Slide as _S

        slides = [_S(title="", body=draft.body[:280])]
        render_carousel_pdf(slides, output_path)
        payload["asset_path"] = str(output_path)
        payload["message"] = "quote-card renderizado como carousel-1 (v1 fallback)"
        print_json(payload)
        return _EXIT_OK

    # carousel
    slides = split_body_into_slides(draft.body, target_count=direction.slide_count)
    render_carousel_pdf(slides, output_path)
    payload["asset_path"] = str(output_path)
    payload["actual_slide_count"] = len(slides)
    print_json(payload)
    log.info(
        "Carousel: %d slides -> %s (tom=%s)",
        len(slides),
        output_path,
        direction.tone,
    )
    return _EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.visuals",
        description="Visuals: art_director + carousel PDF generator (IMAGE-02..03; fal.ai deferred)",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    carousel = sub.add_parser(
        "carousel", help="Gera PDF carousel a partir de um draft.md"
    )
    carousel.add_argument(
        "--draft",
        type=Path,
        required=True,
        help="caminho do draft.md (frontmatter + body)",
    )
    carousel.add_argument(
        "--output",
        type=Path,
        default=Path("data/visuals/carousel.pdf"),
        help="path do PDF de saida (default: data/visuals/carousel.pdf)",
    )
    carousel.set_defaults(func=_cmd_carousel)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
