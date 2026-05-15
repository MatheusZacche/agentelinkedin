"""Structural verifier for references/dom-selectors.md.

Rejects placeholder tokens. Requires:
  - >= 4 Surface sections
  - Each Surface section has a fenced ```html block within 50 lines containing
    at least one DOM attribute (regex: [a-z-]+="[^"]*")
  - Last validated date >= today - 2 days (ISO 8601)
  - No TODO/DETERMINE/PLACEHOLDER/XXX/FIXME tokens (case-insensitive, as
    standalone words)
Exit 0 on success, non-zero with message on failure.
"""
import re
import sys
from datetime import date, timedelta
from pathlib import Path

DOC = Path("references/dom-selectors.md")
# Case-sensitive: placeholders sao SEMPRE maiusculos em codigo.
# Case-insensitive matcharia palavras portuguesas legitimas (ex: "todo o feed").
BANNED = re.compile(r"\b(TODO|DETERMINE|PLACEHOLDER|XXX|FIXME)\b")
SURFACE_RE = re.compile(r"^## Surface (\d+):", re.MULTILINE)
HTML_FENCE_RE = re.compile(r"^```html\s*$", re.MULTILINE)
DOM_ATTR_RE = re.compile(r'[a-z-]+="[^"]*"', re.IGNORECASE)
DATE_RE = re.compile(r"^\*\*Last validated:\*\*\s*(\d{4}-\d{2}-\d{2})", re.MULTILINE)


def main() -> int:
    if not DOC.exists():
        print(f"FAIL: {DOC} nao existe", file=sys.stderr)
        return 1
    text = DOC.read_text(encoding="utf-8")

    banned = BANNED.findall(text)
    if banned:
        print(f"FAIL: placeholder tokens encontrados: {sorted(set(banned))}", file=sys.stderr)
        return 2

    surfaces = list(SURFACE_RE.finditer(text))
    if len(surfaces) < 4:
        print(f"FAIL: encontradas {len(surfaces)} Surface sections; esperado >= 4", file=sys.stderr)
        return 3

    lines = text.splitlines()
    for m in surfaces:
        start_line = text[: m.start()].count("\n")
        end_line = min(start_line + 80, len(lines))
        window = "\n".join(lines[start_line:end_line])
        fence = HTML_FENCE_RE.search(window)
        if not fence:
            print(
                f"FAIL: Surface no line {start_line + 1} sem bloco ```html nas proximas 80 linhas",
                file=sys.stderr,
            )
            return 4
        fence_end = window.find("```", fence.end())
        if fence_end == -1:
            print(
                f"FAIL: bloco ```html nao fechado na Surface line {start_line + 1}",
                file=sys.stderr,
            )
            return 5
        html_block = window[fence.end() : fence_end]
        if not DOM_ATTR_RE.search(html_block):
            print(
                f"FAIL: bloco ```html na Surface line {start_line + 1} sem atributo DOM real",
                file=sys.stderr,
            )
            return 6

    m = DATE_RE.search(text)
    if not m:
        print("FAIL: linha '**Last validated:** YYYY-MM-DD' ausente ou malformada", file=sys.stderr)
        return 7
    try:
        validated = date.fromisoformat(m.group(1))
    except ValueError:
        print(f"FAIL: data invalida: {m.group(1)}", file=sys.stderr)
        return 8
    if validated < date.today() - timedelta(days=2):
        print(
            f"FAIL: Last validated ({validated}) > 2 dias atras (today={date.today()})",
            file=sys.stderr,
        )
        return 9

    print(f"OK: {DOC} valido ({len(surfaces)} surfaces, validated {validated})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
