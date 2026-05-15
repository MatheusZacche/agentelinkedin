---
phase: 1
plan: 05
type: execute
wave: 2
depends_on: [03, 04]
files_modified:
  - scripts/scrape_my_activity.py
  - tests/test_extract_posts.py
autonomous: true
requirements: [SCRAPE-01, SCRAPE-02, SCRAPE-03, SCRAPE-04]
tags: [playwright, extract-posts, comments, scraper, dom-parse]
must_haves:
  truths:
    - "`scripts/scrape_my_activity.py` implementa `_extract_posts(page, *, comment_limit, on_post_extracted)` parseando posts com tier critico/secundario (D-03)"
    - "Para cada card, scraper extrai post_id (urn), url, text, posted_at (criticos — raise se faltar) + reactions/comments/shares/media_type (secundarios — warning+null)"
    - "Scraper expande e coleta comentarios top-level por post, limit default 50 (D-08), na MESMA BrowserContext do scrape (D-06)"
    - "Save-as-you-go por post: cada post extraido aciona `on_post_extracted(post)` que escreve via `write_json_atomic` (D-05, integra Plan 03)"
    - "Circuit breaker chamado ANTES do goto E APOS expansao de comentarios (Pitfall 4)"
    - "CLI aceita `--comment-limit N` (D-08) alem dos flags existentes"
    - "comment_id e SEMPRE URN-shaped (urn:li:comment:...) — raise se DOM nao fornece URN estavel (D-12 idempotency dependency)"
    - "D-04 boundary preservada: scrape_my_activity.py NAO importa app.loaders nem app.scrapers.atomic.* alem de write_json_atomic"
  artifacts:
    - path: "scripts/scrape_my_activity.py"
      provides: "_extract_posts populado + _parse_card + _extract_top_level_comments + atomic write integrado + --comment-limit"
      contains: "def _extract_posts"
    - path: "tests/test_extract_posts.py"
      provides: "unit tests com DOM mock (page.set_content) cobrindo SCRAPE-02 tier critico + _parse_count"
      min_lines: 80
  key_links:
    - from: "scripts/scrape_my_activity.py::_extract_posts"
      to: "references/dom-selectors.md"
      via: "Selectors copiados do documento de spike"
      pattern: "feed-shared-update-v2"
    - from: "scripts/scrape_my_activity.py::run"
      to: "app/scrapers/atomic.py::write_json_atomic"
      via: "on_post_extracted callback escreve JSON parcial a cada post"
      pattern: "write_json_atomic"
    - from: "scripts/scrape_my_activity.py::run"
      to: "scripts/scrape_my_activity.py::_check_circuit_breaker"
      via: "chamada antes do goto E apos expansao de comments"
      pattern: "_check_circuit_breaker"
---

<objective>
Implementar a logica de extracao real do scraper, consumindo os selectors validados em `references/dom-selectors.md` (Plan 04) e o helper atomico de Plan 03. Cobre SCRAPE-01 (scraper abre /recent-activity/all/), SCRAPE-02 (`_extract_posts` parseia campos com tier), SCRAPE-03 (coleta de comentarios top-level por post), e SCRAPE-04 (save-as-you-go integrado via callback).

Purpose: Este e o coracao funcional da Phase 1. Tudo o que ja foi feito (test infra, schema, helpers) culmina aqui. Output deste plan e o JSON em `runs/<date-slug>/activity.json` que o loader (Plan 06) consumira.

Output: scrape_my_activity.py com `_extract_posts` + `_parse_card` + `_extract_top_level_comments` + integracao de `write_json_atomic` como callback per-post + flag `--comment-limit`. Test unitario `tests/test_extract_posts.py` usando `page.set_content(html)` para validar tier critico/secundario sem DOM real + tests de `_parse_count`.

Task 1 foi dividido em **Task 1a** (DOM extraction core: classes, types, `_parse_count`, `_parse_card`, `_detect_media_type`) e **Task 1b** (comments + run() integration) para reduzir complexidade por task e permitir verificacao incremental.
</objective>

<execution_context>
@$HOME/.claude/get-shit-done/workflows/execute-plan.md
@$HOME/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/PROJECT.md
@.planning/phases/01-coleta-funcional/01-CONTEXT.md
@.planning/phases/01-coleta-funcional/01-PATTERNS.md
@.planning/phases/01-coleta-funcional/01-RESEARCH.md
@references/dom-selectors.md
@scripts/scrape_my_activity.py
@app/scrapers/atomic.py

<interfaces>
<!-- _extract_posts skeleton (RESEARCH.md Example 1 lines 562-644) — adapt selectors to dom-selectors.md -->

```python
from typing import TypedDict, Callable

class PostRecord(TypedDict, total=False):
    post_id: str          # urn:li:activity:<id> (CRITICAL — raise if missing)
    url: str              # CRITICAL
    posted_at: str        # ISO 8601 (CRITICAL)
    text: str             # CRITICAL
    media_type: str       # secondary — null+warn if undetectable, default 'text'
    reactions: int | None # secondary
    comments: int | None  # secondary
    shares: int | None    # secondary
    impressions: int | None  # always null in v1 (only owner sees, not in /recent-activity/)
    comments_list: list[dict]  # top-level comments (D-07)


class _CriticalFieldMissing(RuntimeError):
    """Raised when a tier-1 (critical) field is missing per D-03."""


def _extract_posts(
    page,
    *,
    comment_limit: int = 50,
    on_post_extracted: Callable[[dict], None] | None = None,
) -> list[PostRecord]:
    """SCRAPE-02 + SCRAPE-03 + SCRAPE-04 (via callback).

    D-03: criticos (urn, text, posted_at, url) raise; secundarios warn+null.
    D-05: chama on_post_extracted(post) apos cada post para save-as-you-go.
    D-06: comentarios na mesma page (no novo context).
    D-08: comment_limit aplicado por post.
    """
    posts: list[PostRecord] = []
    cards = page.locator("<CARD_SELECTOR_FROM_DOM_DOC>")
    n = cards.count()
    log.info("Found %d post cards", n)
    for i in range(n):
        card = cards.nth(i)
        try:
            post = _parse_card(card, comment_limit=comment_limit)
        except _CriticalFieldMissing as exc:
            log.error("Critical field missing on card %d: %s", i, exc)
            raise
        posts.append(post)
        if on_post_extracted is not None:
            on_post_extracted(post)
    return posts
```

<!-- Comments extractor — D-06 (same page), D-07 (top-level only, is_reply=0), D-08 (limit) -->
<!-- D-12: comment_id MUST be URN-shaped — raise if DOM does not expose URN -->

```python
COMMENT_URN_RE = re.compile(r"^urn:li:comment:.+")

def _extract_top_level_comments(card, *, limit: int) -> list[dict]:
    """Expande e parseia comentarios top-level. is_reply sempre 0 em v1.

    D-12: comment_id MUST match urn:li:comment:.+ pattern. Hash-based fallback
    is NOT acceptable — quebra idempotency do loader. Raise _CriticalFieldMissing
    se DOM nao fornece URN estavel.
    """
    # 1. Click trigger (selector from Surface 3)
    # 2. Wait for comment list visible
    # 3. Iterate first `limit` comment items
    # 4. For each: extract comment_id from DOM attribute documented in dom-selectors.md
    #    If not URN-shaped → raise _CriticalFieldMissing("comment_id non-URN — re-spike")
    # 5. Return list (possibly empty)
```

<!-- Integration in run() — atomic write callback -->

```python
from app.scrapers.atomic import write_json_atomic

def _on_post_extracted_factory(output: Path, profile: str) -> Callable[[dict], None]:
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
```
</interfaces>
</context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1a: DOM extraction core — classes, _parse_count, _parse_card, _detect_media_type</name>
  <files>scripts/scrape_my_activity.py</files>
  <read_first>
    - scripts/scrape_my_activity.py (arquivo completo — esqueleto a preencher; linhas 102-114 stub do _extract_posts a SUBSTITUIR; linhas 51-99 circuit breaker; linhas 69-83 _un_mojibake)
    - references/dom-selectors.md (FONTE DE VERDADE dos selectors — copiar Surface 1/2)
    - .planning/phases/01-coleta-funcional/01-PATTERNS.md (lines 104-128 — _extract_posts skeleton)
    - .planning/phases/01-coleta-funcional/01-RESEARCH.md (lines 562-644 Example 1 + lines 232-254 Pattern 1 Locators)
    - .planning/phases/01-coleta-funcional/01-CONTEXT.md (D-03 tier rules)
    - app/repo.py (linha 17 VALID_MEDIA_TYPES — text/image/carousel/video/article)
  </read_first>
  <behavior>
    Task 1a entrega a infraestrutura de parsing de UM card (sem comments e sem run() ainda):
    - `_CriticalFieldMissing` exception (D-03)
    - `PostRecord` TypedDict (contract para o loader em Plan 06)
    - `VALID_MEDIA_TYPES_LOCAL` frozenset
    - `_parse_count(raw)` com **algoritmo completo** (issue #3):
      - Strip whitespace; lowercase
      - Replace `','` with `''` (locale thousand separator)
      - If ends with `'k'`: `int(float(prefix) * 1000)`
      - If ends with `'m'`: `int(float(prefix) * 1_000_000)`
      - Else: `int(value)` se parseia limpo, else None
      - Casos retornando None: `''`, `'--'`, `'N/A'`, `'abc'`
      - Casos retornando int: `'42'→42`, `'1,234'→1234`, `'1.2K'→1200`, `'1.5M'→1500000`, `'2k'→2000`
    - `_parse_card(card, *, comment_limit)` — extracao critico/secundario per D-03:
      - Critico: `post_id` via `data-urn` (deve comecar com `urn:li:activity:` per Pitfall 7); raise se ausente
      - Critico: `text` via Surface 1 text selector; raise se vazio
      - Critico: `posted_at` via `time[datetime]`; raise se ausente; validar parseavel via `datetime.fromisoformat`
      - Critico: `url` construido como `https://www.linkedin.com/feed/update/<urn>/`
      - Secundario: `media_type` via `_detect_media_type`; default 'text' + warning se indetectavel
      - Secundario: `reactions`/`comments`/`shares` via `_parse_count` sobre selectors da Surface 2; None + warning se ausente
      - `impressions` SEMPRE None em v1
      - NOTA: `comments_list` fica como `[]` aqui; Task 1b preenche
    - `_detect_media_type(card)` — heuristica sobre presenca de img/video/document; sempre retorna valor em VALID_MEDIA_TYPES_LOCAL ou 'text' default
  </behavior>
  <action>
    Editar `scripts/scrape_my_activity.py`:

    A) ADICIONAR imports no topo (apos imports existentes):
    ```python
    import re
    from typing import Any, Callable, TypedDict

    from app.scrapers.atomic import write_json_atomic
    ```

    B) ADICIONAR antes da posicao do `_extract_posts` antigo (linha 102):
    ```python
    class _CriticalFieldMissing(RuntimeError):
        """D-03: raised when tier-1 critical field is missing."""


    class PostRecord(TypedDict, total=False):
        post_id: str
        url: str
        posted_at: str
        text: str
        media_type: str
        reactions: int | None
        comments: int | None
        shares: int | None
        impressions: int | None
        comments_list: list[dict[str, Any]]


    VALID_MEDIA_TYPES_LOCAL = frozenset({"text", "image", "carousel", "video", "article"})

    _COUNT_K_RE = re.compile(r"^([\d.]+)k$")
    _COUNT_M_RE = re.compile(r"^([\d.]+)m$")


    def _parse_count(raw: str | None) -> int | None:
        """Parse LinkedIn count strings to int. Returns None if unparseable.

        Examples:
            '42' -> 42
            '1,234' -> 1234           (locale thousand separator)
            '1.2K' -> 1200            (K suffix multiplied by 1000)
            '1.5M' -> 1500000         (M suffix multiplied by 1_000_000)
            '2k' -> 2000              (case-insensitive)
            '' -> None
            '--' -> None
            'N/A' -> None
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


    def _detect_media_type(card) -> str:
        """Heuristic on card DOM. Always returns a value in VALID_MEDIA_TYPES_LOCAL.

        Order matters: video > carousel > image > article > text (default).
        Selectors come from references/dom-selectors.md Surface 1 'Media type' row.
        """
        if card.locator("video").count() > 0:
            return "video"
        if card.locator(".update-components-document").count() > 0:
            return "carousel"
        if card.locator("img.update-components-image__image-link").count() > 0:
            return "image"
        if card.locator("article, .update-components-article").count() > 0:
            return "article"
        return "text"


    def _parse_card(card, *, comment_limit: int) -> PostRecord:
        """D-03: tier critico (raise) vs secundario (warn+null).

        comment_limit nao e usado aqui — comments_list e preenchida em Task 1b
        via _extract_top_level_comments. Aqui retornamos comments_list=[].
        """
        # CRITICO: post_id via data-urn (Pitfall 7 filter)
        urn = card.get_attribute("data-urn")
        if not urn or not urn.startswith("urn:li:activity:"):
            raise _CriticalFieldMissing(f"data-urn ausente ou nao-activity: {urn!r}")

        # CRITICO: text via Surface 1 text selector
        text_loc = card.locator("div.update-components-text").first
        if text_loc.count() == 0:
            raise _CriticalFieldMissing(f"text ausente em {urn}")
        text = _un_mojibake(text_loc.inner_text().strip())
        if not text:
            raise _CriticalFieldMissing(f"text vazio em {urn}")
        if len(text) > 6000:  # T-06 mitigation
            log.warning("text > 6000 chars em %s — truncando", urn)
            text = text[:6000]

        # CRITICO: posted_at via time[datetime]
        time_loc = card.locator("time").first
        posted_at_raw = time_loc.get_attribute("datetime") if time_loc.count() > 0 else None
        if not posted_at_raw:
            raise _CriticalFieldMissing(f"posted_at ausente em {urn}")
        try:
            from datetime import datetime
            datetime.fromisoformat(posted_at_raw.replace("Z", "+00:00"))
        except ValueError as exc:
            raise _CriticalFieldMissing(f"posted_at nao-ISO em {urn}: {posted_at_raw!r}") from exc

        # CRITICO: url
        url = f"https://www.linkedin.com/feed/update/{urn}/"

        # SECUNDARIO: media_type (default 'text', warn se card vazio de media)
        media_type = _detect_media_type(card)
        if media_type not in VALID_MEDIA_TYPES_LOCAL:
            log.warning("media_type fora do whitelist em %s: %r — usando 'text'", urn, media_type)
            media_type = "text"

        # SECUNDARIO: reactions/comments/shares
        def _opt_count(selector: str, label: str) -> int | None:
            loc = card.locator(selector).first
            if loc.count() == 0:
                log.warning("metric %s ausente em %s (secundario)", label, urn)
                return None
            raw = loc.inner_text().strip()
            parsed = _parse_count(raw)
            if parsed is None:
                log.warning("metric %s nao parseavel em %s: %r", label, urn, raw)
            return parsed

        reactions = _opt_count("span.social-details-social-counts__reactions-count", "reactions")
        comments = _opt_count("li.social-details-social-counts__comments button", "comments")
        shares = _opt_count("li.social-details-social-counts__shares button", "shares")

        return PostRecord(
            post_id=urn,
            url=url,
            posted_at=posted_at_raw,
            text=text,
            media_type=media_type,
            reactions=reactions,
            comments=comments,
            shares=shares,
            impressions=None,
            comments_list=[],  # populated by Task 1b
        )
    ```
    - **PROIBIDO** usar selectors copiados de RESEARCH.md sem confirmar contra `references/dom-selectors.md` da Plan 04 — se Plan 04 tiver selectors diferentes, usar os do MD.

    C) NAO substituir ainda `_extract_posts` (linha 102 stub) — isso fica para Task 1b junto com comments + run() integration.

    Per ECC python/coding-style.md: type annotations completos, snake_case, `from __future__ import annotations` ja presente, sem `print` (usar `log`).
    Per ECC common/security.md: T-06 (text size) ja mitigado via truncate em 6000.

    NAO mexer em `_un_mojibake`, `_check_circuit_breaker`, `ABORT_URL_PATTERNS`, `CHALLENGE_TEXT_PATTERNS`, `PROFILE_DIR`, `_now_iso` — manter como estao.
  </action>
  <acceptance_criteria>
    - `grep -c "class _CriticalFieldMissing" scripts/scrape_my_activity.py` retorna 1
    - `grep -c "class PostRecord" scripts/scrape_my_activity.py` retorna 1
    - `grep -c "def _parse_count" scripts/scrape_my_activity.py` retorna 1
    - `grep -c "def _parse_card" scripts/scrape_my_activity.py` retorna 1
    - `grep -c "def _detect_media_type" scripts/scrape_my_activity.py` retorna 1
    - `grep -c "VALID_MEDIA_TYPES_LOCAL" scripts/scrape_my_activity.py` retorna >= 1
    - `grep -c "urn:li:activity:" scripts/scrape_my_activity.py` retorna >= 1 (filtro Pitfall 7)
    - `_parse_count` valida em smoke inline:
      ```
      python -c "
      import sys; sys.path.insert(0, '.')
      import importlib.util
      spec = importlib.util.spec_from_file_location('m', 'scripts/scrape_my_activity.py')
      m = importlib.util.module_from_spec(spec)
      spec.loader.exec_module(m)
      assert m._parse_count('42') == 42
      assert m._parse_count('1,234') == 1234
      assert m._parse_count('1.2K') == 1200
      assert m._parse_count('1.5M') == 1500000
      assert m._parse_count('2k') == 2000
      assert m._parse_count('--') is None
      assert m._parse_count('') is None
      assert m._parse_count('N/A') is None
      assert m._parse_count(None) is None
      print('OK')
      "
      ```
      exits 0
    - Modulo importavel: `python -c "import sys; sys.path.insert(0,'.'); from scripts.scrape_my_activity import _parse_card, _CriticalFieldMissing, PostRecord, _parse_count; print('OK')"` exits 0
  </acceptance_criteria>
  <verify>
    <automated>python -c "import sys; sys.path.insert(0,'.'); import importlib.util; spec=importlib.util.spec_from_file_location('m','scripts/scrape_my_activity.py'); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); assert m._parse_count('42')==42; assert m._parse_count('1,234')==1234; assert m._parse_count('1.2K')==1200; assert m._parse_count('1.5M')==1500000; assert m._parse_count('2k')==2000; assert m._parse_count('--') is None; assert m._parse_count('') is None; assert m._parse_count('N/A') is None; assert m._parse_count(None) is None; print('OK')"</automated>
  </verify>
  <done>Classes (_CriticalFieldMissing, PostRecord) + helpers (_parse_count com algoritmo completo, _parse_card sem comments, _detect_media_type) implementados. _parse_count testado inline com 9 casos. Modulo importavel.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 1b: Comments extractor (URN guard) + _extract_posts + run()/main() integration</name>
  <files>scripts/scrape_my_activity.py</files>
  <read_first>
    - scripts/scrape_my_activity.py (arquivo apos Task 1a — _parse_card ja existe, falta integrar)
    - references/dom-selectors.md (Surface 3 — comment_id ATTRIBUTE; Surface 4 — sentinel)
    - .planning/phases/01-coleta-funcional/01-PATTERNS.md (lines 86-102 — atomic write integration)
    - .planning/phases/01-coleta-funcional/01-CONTEXT.md (D-05, D-06, D-07, D-08, D-12)
    - app/scrapers/atomic.py (helper criado em Plan 03)
  </read_first>
  <behavior>
    Task 1b conecta os pieces de Task 1a, adiciona comments com URN guard (D-12), atomic write callback (D-05), e wire ao CLI:
    - `_extract_top_level_comments(card, *, limit)` — clicks expander, parseia top-level com `is_reply=0` (D-07), respeita limit (D-08), raise `_CriticalFieldMissing` se comment_id NAO matchar `urn:li:comment:.+` (D-12 dependency)
    - `_extract_posts(page, *, comment_limit, on_post_extracted)` — orchestrator: localiza cards via Surface 1 selector, chama `_parse_card`, depois `_extract_top_level_comments` (substituindo `comments_list=[]`), invoca callback
    - `_on_post_extracted_factory(output, profile)` — factory que retorna closure escrevendo JSON parcial a cada post via `write_json_atomic`
    - `run()` modificado: aceita `comment_limit`, chama `_check_circuit_breaker` antes do goto E apos o loop de extracao (Pitfall 4), passa callback factory
    - `main()` modificado: adiciona `--comment-limit` flag (D-08)
  </behavior>
  <action>
    Em `scripts/scrape_my_activity.py` (apos os helpers de Task 1a):

    A) ADICIONAR regex de URN guard no topo do arquivo (proximo das outras constantes):
    ```python
    COMMENT_URN_RE = re.compile(r"^urn:li:comment:.+")
    ```

    B) ADICIONAR funcao `_extract_top_level_comments(card, *, limit) -> list[dict]`:
    ```python
    def _extract_top_level_comments(card, *, limit: int) -> list[dict]:
        """D-06 (mesma page), D-07 (top-level apenas, is_reply=0), D-08 (limit).

        D-12: comment_id DEVE ser URN-shaped (urn:li:comment:...).
        Se DOM nao expoe URN, raise _CriticalFieldMissing — hash-based fallback
        quebra idempotencia do loader.
        """
        import random
        import time as _time

        # 1. Tentar achar e clicar trigger de comments (Surface 3 do dom-selectors.md)
        trigger_selectors = [
            "button[aria-label*='omentari']",  # pt-BR
            "button[aria-label*='omment']",     # en-US
            "li.social-details-social-counts__comments button",
        ]
        clicked = False
        for sel in trigger_selectors:
            loc = card.locator(sel).first
            if loc.count() > 0:
                try:
                    loc.click(timeout=2000)
                    clicked = True
                    break
                except Exception as exc:  # noqa: BLE001
                    log.debug("Trigger %r falhou: %s", sel, exc)
        if not clicked:
            log.warning("Nenhum trigger de comments encontrado neste card")
            return []

        # Jitter humano per Pitfall 4
        _time.sleep(random.uniform(0.8, 1.5))

        # 2. Iterar items (selector Surface 3 do dom-selectors.md)
        items = card.locator("article.comments-comment-item, div.comments-comment-item")
        n = min(items.count(), limit)
        out: list[dict] = []
        for i in range(n):
            item = items.nth(i)

            # CRITICO (D-12): comment_id como URN
            comment_id_raw = (
                item.get_attribute("data-urn")
                or item.get_attribute("data-id")
                or item.locator("[data-urn^='urn:li:comment:']").first.get_attribute("data-urn")
                if item.locator("[data-urn^='urn:li:comment:']").count() > 0
                else None
            )
            if not comment_id_raw or not COMMENT_URN_RE.match(comment_id_raw):
                raise _CriticalFieldMissing(
                    f"comment_id non-URN — re-spike (raw={comment_id_raw!r})"
                )

            author_loc = item.locator("span.comments-post-meta__name-text, .comments-comment-item__main-content .feed-shared-actor__name").first
            author = _un_mojibake(author_loc.inner_text().strip()) if author_loc.count() > 0 else None

            text_loc = item.locator("span.comments-comment-item__main-content, .update-components-text").first
            text = _un_mojibake(text_loc.inner_text().strip()) if text_loc.count() > 0 else ""
            if len(text) > 6000:
                text = text[:6000]

            time_loc = item.locator("time").first
            posted_at = time_loc.get_attribute("datetime") if time_loc.count() > 0 else None

            reactions_loc = item.locator("span.comments-comment-social-bar__reactions-count, .social-details-social-counts__reactions-count").first
            reactions = _parse_count(reactions_loc.inner_text().strip()) if reactions_loc.count() > 0 else 0

            out.append({
                "comment_id": comment_id_raw,
                "author": author,
                "text": text,
                "posted_at": posted_at,
                "reactions": reactions or 0,
                "is_reply": 0,  # D-07
            })
        return out
    ```

    C) SUBSTITUIR o stub `_extract_posts` (linhas 102-114 originais; agora em posicao posterior apos Task 1a) por:
    ```python
    def _extract_posts(
        page,
        *,
        comment_limit: int = 50,
        on_post_extracted: Callable[[dict], None] | None = None,
    ) -> list[PostRecord]:
        """SCRAPE-02 + SCRAPE-03 + SCRAPE-04 (via callback).

        Localiza cards via Surface 1 selector (de references/dom-selectors.md),
        chama _parse_card por card, depois _extract_top_level_comments para
        preencher comments_list. Save-as-you-go via on_post_extracted callback.
        """
        cards = page.locator("div.feed-shared-update-v2[data-urn*='activity']")
        n = cards.count()
        log.info("Found %d post cards", n)
        posts: list[PostRecord] = []
        for i in range(n):
            card = cards.nth(i)
            try:
                post = _parse_card(card, comment_limit=comment_limit)
                # Override comments_list with real extraction
                post["comments_list"] = _extract_top_level_comments(card, limit=comment_limit)
            except _CriticalFieldMissing as exc:
                log.error("Critical field missing on card %d: %s", i, exc)
                raise
            posts.append(post)
            if on_post_extracted is not None:
                on_post_extracted(dict(post))
        return posts
    ```

    D) ADICIONAR factory:
    ```python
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
    ```

    E) MODIFICAR `run()` (assinatura + corpo):
    - Adicionar parametro `comment_limit: int = 50` na assinatura
    - APOS o loop de scrolls, ANTES de chamar `_extract_posts`: garantir que `_check_circuit_breaker` ja foi chamado pre-goto (preservar comportamento existente) E ADICIONAR chamada apos o loop de extracao (Pitfall 4 — challenge as vezes aparece apos N interactions)
    - Passar callback: `on_post_extracted = _on_post_extracted_factory(output, profile_slug)`
    - REMOVER o `output.write_text(json.dumps(...))` final se ele fizer write nao-atomico — o callback ja escreveu. Para garantia, fazer um ultimo `write_json_atomic(output, final_payload)` consolidando contagem total
    - Chamar `_extract_posts(page, comment_limit=comment_limit, on_post_extracted=on_post_extracted)`

    F) MODIFICAR `main()`:
    ```python
    ap.add_argument("--comment-limit", type=int, default=50,
                    help="Max comentarios top-level por post (D-08)")
    # ...
    run(..., comment_limit=args.comment_limit)
    ```
  </action>
  <acceptance_criteria>
    - `grep -c "def _extract_top_level_comments" scripts/scrape_my_activity.py` retorna 1
    - `grep -c "def _on_post_extracted_factory" scripts/scrape_my_activity.py` retorna 1
    - `grep -c "COMMENT_URN_RE" scripts/scrape_my_activity.py` retorna >= 2 (definicao + uso)
    - `grep -c "urn:li:comment:" scripts/scrape_my_activity.py` retorna >= 1 (regex)
    - `grep -c "write_json_atomic" scripts/scrape_my_activity.py` retorna >= 2 (import + uso no factory + uso final)
    - `grep -c "from app.scrapers.atomic import" scripts/scrape_my_activity.py` retorna 1
    - `grep -c "comment-limit" scripts/scrape_my_activity.py` retorna >= 1 (CLI flag)
    - `grep -c "is_reply" scripts/scrape_my_activity.py` retorna >= 1 (sempre 0 em v1, D-07)
    - `scripts/scrape_my_activity.py --help` mostra `--comment-limit`: `python scripts/scrape_my_activity.py --help 2>&1 | grep -c "comment-limit"` retorna 1
    - **D-04 boundary (issue #7):** `grep -c "from app.loaders" scripts/scrape_my_activity.py` retorna 0
    - **D-04 boundary (issue #7):** `grep -c "from app.loaders" app/scrapers/atomic.py` retorna 0
    - Nenhuma string f"SELECT/INSERT/UPDATE" no arquivo (nao deve ter SQL direto): `grep -cE "f\"(SELECT|INSERT|UPDATE)" scripts/scrape_my_activity.py` retorna 0
    - Modulo importavel: `python -c "import sys; sys.path.insert(0,'.'); from scripts.scrape_my_activity import _extract_posts, _extract_top_level_comments, _on_post_extracted_factory; print('OK')"` exits 0
  </acceptance_criteria>
  <verify>
    <automated>python scripts/scrape_my_activity.py --help 2>&1 | grep -c "comment-limit"</automated>
  </verify>
  <done>_extract_top_level_comments com URN guard (D-12), _extract_posts orchestration completa, save-as-you-go callback wired, --comment-limit no CLI, circuit breaker apos extract loop (Pitfall 4), D-04 boundary preservada (nenhum import de app.loaders).</done>
</task>

<task type="auto" tdd="true">
  <name>Task 2: Criar tests/test_extract_posts.py com DOM mocks (page.set_content) + _parse_count unit tests</name>
  <files>tests/test_extract_posts.py</files>
  <read_first>
    - .planning/phases/01-coleta-funcional/01-PATTERNS.md (lines 507-559 — pattern do test com page.set_content)
    - .planning/phases/01-coleta-funcional/01-CONTEXT.md (D-03 tier rules)
    - scripts/scrape_my_activity.py (modulo recem implementado — funcoes a testar)
    - references/dom-selectors.md (selectors EXATOS para gerar HTML mock realistico)
  </read_first>
  <behavior>
    Inclui testes de DOM (Playwright `page.set_content`) E testes puros de `_parse_count` (sem Playwright):

    **_parse_count unit tests (puros, sem Playwright):**
    - Test `test_parse_count_simple_integers`: 42 → 42; 0 → 0
    - Test `test_parse_count_thousand_separator`: '1,234' → 1234
    - Test `test_parse_count_k_suffix`: '1.2K' → 1200; '2k' → 2000
    - Test `test_parse_count_m_suffix`: '1.5M' → 1500000
    - Test `test_parse_count_returns_none_on_unparseable`: '--' → None; '' → None; 'N/A' → None; None → None

    **_extract_posts DOM tests (com Playwright headless):**
    - Test 1 `test_extract_posts_parses_critical_fields`: HTML com 1 post card valido contendo data-urn, text, time. Resultado: 1 post extraido com fields criticos preenchidos corretamente.
    - Test 2 `test_extract_posts_returns_empty_when_no_cards`: HTML sem nenhum card. Resultado: lista vazia, sem raise.
    - Test 3 `test_extract_posts_raises_on_missing_urn`: HTML com card mas sem `data-urn` (ou data-urn que nao comeca com `urn:li:activity:` — ex `urn:li:ugcPost:...`). Resultado: raise `_CriticalFieldMissing`.
    - Test 4 `test_extract_posts_raises_on_missing_text`: HTML com data-urn correto mas sem `div.update-components-text`. Resultado: raise `_CriticalFieldMissing`.
    - Test 5 `test_extract_posts_raises_on_missing_timestamp`: HTML com card sem `time[datetime]`. Resultado: raise `_CriticalFieldMissing`.
    - Test 6 `test_extract_posts_secondary_fields_warn_when_missing`: HTML com card valido (criticos OK) mas SEM containers de metrics. Resultado: post extraido com fields None + warning logged. NAO raise. Use `caplog`.
    - Test 7 `test_extract_posts_calls_on_post_extracted_callback`: HTML com 2 cards validos. Callback registrado captura chamadas. Resultado: callback chamado 2 vezes.
    - Test 8 `test_extract_posts_constructs_url_from_urn`: HTML com 1 card. Verificar que `post['url'] == f"https://www.linkedin.com/feed/update/{urn}/"`.
  </behavior>
  <action>
    Criar `tests/test_extract_posts.py`:

    A) Imports e setup:
    ```python
    """Unit tests for _extract_posts using Playwright with mocked HTML (page.set_content).

    Includes pure _parse_count tests (no Playwright dependency) and DOM-mocked
    _extract_posts tests. Does NOT touch LinkedIn.
    """
    from __future__ import annotations

    import pytest

    from scripts.scrape_my_activity import _parse_count

    # Playwright optional — DOM tests skip if not installed
    _playwright = pytest.importorskip("playwright", reason="playwright nao instalado")
    from playwright.sync_api import sync_playwright

    from scripts.scrape_my_activity import (
        _extract_posts,
        _CriticalFieldMissing,
    )
    ```

    B) **_parse_count tests** (5 testes, sem Playwright):
    ```python
    @pytest.mark.parametrize("raw,expected", [
        ("42", 42),
        ("0", 0),
        ("1234", 1234),
    ])
    def test_parse_count_simple_integers(raw, expected):
        assert _parse_count(raw) == expected


    def test_parse_count_thousand_separator():
        assert _parse_count("1,234") == 1234
        assert _parse_count("12,345,678") == 12345678


    @pytest.mark.parametrize("raw,expected", [
        ("1.2K", 1200),
        ("2k", 2000),
        ("10K", 10000),
    ])
    def test_parse_count_k_suffix(raw, expected):
        assert _parse_count(raw) == expected


    @pytest.mark.parametrize("raw,expected", [
        ("1.5M", 1500000),
        ("3M", 3000000),
    ])
    def test_parse_count_m_suffix(raw, expected):
        assert _parse_count(raw) == expected


    @pytest.mark.parametrize("raw", ["--", "", "N/A", "abc", None])
    def test_parse_count_returns_none_on_unparseable(raw):
        assert _parse_count(raw) is None
    ```

    C) Fixture compartilhada `chromium_page` (scope module):
    ```python
    @pytest.fixture(scope="module")
    def chromium_page():
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            yield page
            browser.close()
    ```

    D) Constantes com HTML samples + 8 DOM tests conforme `<behavior>`, cada um:
    - Arrange: `chromium_page.set_content(SAMPLE_HTML_X)` + `chromium_page.wait_for_load_state("domcontentloaded")`
    - Act: `posts = _extract_posts(chromium_page, comment_limit=0)` (comment_limit=0 evita expander click que nao aplica em mock)
    - Assert: campo especifico do teste

    E) Test 6 usa `caplog` fixture do pytest.

    F) Test 7 usa lista local como sink do callback.

    G) Para cada teste: AAA pattern, nomes descritivos, NAO usar `@pytest.mark.live` (puramente DOM mock).

    NAO testar `_extract_top_level_comments` em isolamento aqui — DOM mock de comment expansion requer simular click + dynamic content, que e fragil. O comportamento de comments e validado pelo live test (Plan 04) + loader integration test (Plan 06).
  </action>
  <acceptance_criteria>
    - Arquivo `tests/test_extract_posts.py` existe
    - `python -m pytest tests/test_extract_posts.py -v -m "not live"` mostra >= 13 testes (5 _parse_count + 8 DOM) coletados
    - Todos passam (se Playwright instalado); caso contrario, DOM tests skipam mas _parse_count tests rodam
    - `grep -c "def test_parse_count" tests/test_extract_posts.py` retorna >= 5
    - `grep -c "def test_extract_posts" tests/test_extract_posts.py` retorna 8
    - `grep -c "pytest.raises(_CriticalFieldMissing)" tests/test_extract_posts.py` retorna >= 3
    - `grep -c "page.set_content" tests/test_extract_posts.py` retorna >= 5
    - `grep -c "caplog" tests/test_extract_posts.py` retorna >= 1
    - `grep -c "@pytest.mark.live" tests/test_extract_posts.py` retorna 0 (puramente unit)
  </acceptance_criteria>
  <verify>
    <automated>python -m pytest tests/test_extract_posts.py -v -m "not live"</automated>
  </verify>
  <done>13+ testes (5 _parse_count puros + 8 DOM mocks) cobrindo tier critico (raise), secundario (warn+null), callback, URL construction, e parse de counts. Rodando em headless sem network access.</done>
</task>

<task type="auto" tdd="false">
  <name>Task 3: D-04 boundary check — assertir que scraper NAO importa loader</name>
  <files>scripts/scrape_my_activity.py</files>
  <read_first>
    - scripts/scrape_my_activity.py (arquivo apos Tasks 1a/1b — verificar imports)
    - .planning/phases/01-coleta-funcional/01-CONTEXT.md (D-04 — boundary)
  </read_first>
  <action>
    Esta task NAO modifica codigo. E uma **gate de acceptance** D-04 (boundary):
    1. Confirmar que `scripts/scrape_my_activity.py` NAO importa `app.loaders` (nenhuma rota; loader e estagio 2 D-04).
    2. Confirmar que `app/scrapers/atomic.py` NAO importa `app.loaders` (o helper deve ser puramente FS).
    3. Adicionar comentario no header de `scripts/scrape_my_activity.py`:
       ```
       # D-04 boundary: este modulo grava JSON e termina ai. NAO importar app.loaders.
       #               O loader (app/loaders/activity.py + scripts/load_run.py) le o JSON.
       ```
    Se algum import proibido for encontrado, REMOVER e refatorar.
  </action>
  <acceptance_criteria>
    - `grep -c "from app.loaders" scripts/scrape_my_activity.py` retorna 0 (D-04)
    - `grep -c "import app.loaders" scripts/scrape_my_activity.py` retorna 0
    - `grep -c "from app.loaders" app/scrapers/atomic.py` retorna 0
    - `grep -c "import app.loaders" app/scrapers/atomic.py` retorna 0
    - Header de `scripts/scrape_my_activity.py` contem comentario "D-04 boundary": `grep -c "D-04 boundary" scripts/scrape_my_activity.py` retorna >= 1
  </acceptance_criteria>
  <verify>
    <automated>python -c "import subprocess; r=subprocess.run(['grep','-c','from app.loaders','scripts/scrape_my_activity.py'],capture_output=True,text=True); print(r.stdout.strip()); assert r.stdout.strip() in ('0','') ; r2=subprocess.run(['grep','-c','from app.loaders','app/scrapers/atomic.py'],capture_output=True,text=True); assert r2.stdout.strip() in ('0','') ; print('OK')"</automated>
  </verify>
  <done>D-04 boundary verificada: scraper e atomic helper nao tem rotas para o loader; comentario de boundary presente no header do scraper.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| LinkedIn DOM → scraper | untrusted HTML (LinkedIn pode injetar payloads); extracao deve ser robusta |
| scraper → JSON file | extracted data atravessa para FS (consumido pelo loader em Wave 3) |
| scraper → LinkedIn (browser interaction) | clicks/scrolls geram fingerprint observavel |

## STRIDE Threat Register

| Threat ID | Category | Component | Disposition | Mitigation Plan |
|-----------|----------|-----------|-------------|-----------------|
| T-02 | InfoDisclosure/MEDIUM | log statements em _extract_posts | mitigate | Logs usam `log.warning("media_type indetectavel em %s", urn)` — passar URN nao expoe cookies/headers. `_un_mojibake` aplicado SO em text fields (post text, comment text, author). |
| T-04 | Repudiation/HIGH | comment expansion triggers LinkedIn antifraud | mitigate | (a) `_check_circuit_breaker` antes do goto E apos cada `_extract_top_level_comments` call (Pitfall 4); (b) jitter aleatorio (`random.uniform(0.8, 1.5)`) entre clicks de comment trigger; (c) `--comment-limit 50` default (D-08) corta posts longos; (d) save-as-you-go (D-05) preserva posts ja extraidos se challenge dispara mid-run. |
| T-06 | Tampering/MEDIUM | post text content (size, malicious payload) | mitigate | Schema da v1 armazena raw text (sem render em P1). Validar `len(text) < 6000` no _parse_card; se exceder, truncar com warning. Per security_threat_model do CONTEXT. |
| T-04 | Repudiation/HIGH | excessive scrolls/interactions | mitigate | `--max-scrolls` default 5 (existente); jitter `random.uniform(1.5, 3.5)` entre scrolls (existente); operacional <=2 runs/semana (LOCKED por CONTEXT/CLAUDE). |
</threat_model>

<verification>
- `python -m pytest tests/ -m "not live" -q` exits 0 (todos os testes anteriores + 13 novos do extract)
- `scripts/scrape_my_activity.py --help` mostra `--comment-limit`
- Modulo importavel sem erro: `python -c "import sys; sys.path.insert(0,'.'); from scripts.scrape_my_activity import _extract_posts, _CriticalFieldMissing, _parse_count; print('OK')"`
- D-04 boundary: `grep -c "from app.loaders" scripts/scrape_my_activity.py app/scrapers/atomic.py` retorna 0
- Save-as-you-go testado: ao terminar 3 scrolls, `runs/<date>/activity.json` deve existir com posts (mesmo que crash apos)
- Live smoke (Plan 04 Task 5) e quem fecha o gate de "N >= 10 posts em activity.json" (Phase Success Criterion #1)
</verification>

<success_criteria>
- SCRAPE-01 satisfeito (scraper abre /recent-activity/all/ com sessao persistente, scrolla N vezes)
- SCRAPE-02 satisfeito (criticos raise, secundarios null+warn) — validado por 8 testes unitarios
- SCRAPE-03 satisfeito (comments expandidos por post na mesma BrowserContext, limit 50 default, comment_id URN-shaped enforced)
- SCRAPE-04 satisfeito (save-as-you-go via write_json_atomic a cada post)
- Pitfall 4 mitigado (circuit breaker antes E apos comment expansion)
- Pitfall 7 mitigado (filtro `urn:li:activity:` validado em test)
- D-04 boundary preservada (acceptance criterion em Task 3)
- D-12 dependency satisfied (comment_id URN-shaped — raise se DOM nao fornece)
</success_criteria>

<output>
After completion, create `.planning/phases/01-coleta-funcional/01-05-SUMMARY.md` describing: _extract_posts implemented with tier critico/secundario per D-03 (Task 1a + Task 1b split); _parse_count com algoritmo completo K/M suffix; comment expansion via same-page (D-06, D-07, D-08) com URN guard D-12; save-as-you-go integrated via write_json_atomic callback (D-05); circuit breaker calls added pre-goto and post-comment-expansion (Pitfall 4); 13+ unit tests (5 _parse_count + 8 DOM mocks) passing; D-04 boundary verificada (Task 3). Reference all selectors used vs dom-selectors.md.
</output>
