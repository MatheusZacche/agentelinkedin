---
phase: 1
plan: 04
type: execute
wave: 1
depends_on: [01, 03]
files_modified:
  - references/dom-selectors.md
  - tests/test_dom_selectors_live.py
  - scripts/_verify_dom_selectors.py
  - requirements.txt
autonomous: false
requirements: [SCRAPE-05]
tags: [playwright, dom-spike, selectors, live-test, blocking-checkpoint]
must_haves:
  truths:
    - "`references/dom-selectors.md` existe com 4 superficies documentadas (post card / metrics / comments expander / end-of-list sentinel) — D-02"
    - "Cada selector documentado tem teste em `tests/test_dom_selectors_live.py` (gated `@pytest.mark.live`)"
    - "Selectors foram validados via Playwright MCP em sessao autenticada do usuario, com browser real abrindo `/recent-activity/all/`"
    - "Documento inclui data de validacao + sample DOM snippet por superficie + nota sobre cadencia de re-validacao"
    - "Testes live registram >=1 elemento por selector critico contra DOM real"
    - "Smoke end-to-end com scraper real produz activity.json com N>=10 posts (Phase Success Criterion #1)"
  artifacts:
    - path: "references/dom-selectors.md"
      provides: "Contrato DOM canonical do LinkedIn /recent-activity/all/ para Wave 2 consumir"
      min_lines: 80
      contains: "Surface 1: Post card"
    - path: "tests/test_dom_selectors_live.py"
      provides: "Live regression test para detectar DOM drift"
      min_lines: 50
      contains: "@pytest.mark.live"
    - path: "scripts/_verify_dom_selectors.py"
      provides: "Verifier estrutural de dom-selectors.md (rejeita placeholders, valida regex e data)"
      min_lines: 30
  key_links:
    - from: "scripts/scrape_my_activity.py (Wave 2)"
      to: "references/dom-selectors.md"
      via: "Wave 2 implementa _extract_posts usando estes selectors"
      pattern: "feed-shared-update-v2"
    - from: "tests/test_dom_selectors_live.py"
      to: "references/dom-selectors.md"
      via: "Cada selector documentado e validado por 1 teste"
      pattern: "@pytest.mark.live"
---

<objective>
**Wave 1 — gated checkpoint.** Spike DOM ao vivo via Playwright MCP (sessao autenticada do usuario) para mapear os 4 selectors-superficie que o `_extract_posts` (Wave 2) consumira. Output triplo: (a) documento humano `references/dom-selectors.md` listando selector + proposito + snippet + data de validacao; (b) `tests/test_dom_selectors_live.py` que asserta `locator(sel).count() >= 1` para cada selector documentado, gated por `@pytest.mark.live`; (c) `scripts/_verify_dom_selectors.py` que valida estrutura do MD (rejeita placeholders, exige regex de DOM em cada Surface, exige data recente).

Purpose: D-01 + D-02 — DOM do LinkedIn muda a cada 4-8 semanas (RESEARCH Pitfall 1); sem spike, `_extract_posts` chuta selectors obsoletos e retorna lista vazia silenciosamente. Pesquisa formal foi feita (RESEARCH.md lists candidate selectors), mas confirmacao contra DOM real e o entregavel deste plan.

Adicionalmente, este plan fecha a Phase Success Criterion #1 (`N>=10 posts em activity.json`) via Task 5 — smoke end-to-end com scraper real, gated em human checkpoint para fornecer profile slug.

Output: `references/dom-selectors.md` com 4 superficies (post card, metrics container, comments expander, end-of-list sentinel); `tests/test_dom_selectors_live.py` com testes correspondentes; `scripts/_verify_dom_selectors.py` verifier estrutural; `requirements.txt` com playwright pinada (se ainda nao estiver instalada via Plan 01); ao final, smoke run com activity.json contendo >=10 posts.

**Por que `autonomous: false`:** Spike requer sessao autenticada (cookies frescos do usuario via `setup_session.py`), confirmacao visual de que o browser abriu na pagina certa, e revisao humana do documento `dom-selectors.md` antes de Wave 2 codificar. Live test so passa com `.browser_profile/` populado. Smoke end-to-end (Task 5) requer profile slug do usuario.
</objective>

<execution_context>
@$HOME/.claude/get-shit-done/workflows/execute-plan.md
@$HOME/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/PROJECT.md
@.planning/phases/01-coleta-funcional/01-CONTEXT.md
@.planning/phases/01-coleta-funcional/01-RESEARCH.md
@.planning/phases/01-coleta-funcional/01-PATTERNS.md
@scripts/setup_session.py
@scripts/scrape_my_activity.py

<interfaces>
<!-- Candidate selectors from RESEARCH.md (must validate via spike) -->

```
Surface 1 — Post card:
  Card root:    div.feed-shared-update-v2[data-urn*='activity']
  URN attr:     data-urn on root
  Post text:    div.update-components-text
  Timestamp:    time[datetime] (use `datetime` attribute, not text)

Surface 2 — Metrics container:
  Reactions:    span.social-details-social-counts__reactions-count
  Comments:     li.social-details-social-counts__comments button
  Shares:       li.social-details-social-counts__shares button

Surface 3 — Comments expander:
  Expand btn:   button[aria-label*="Loa"] or similar — DETERMINE VIA SPIKE
  Comment list: div.comments-comment-item (or current LinkedIn class)
  Comment text: span.comments-comment-item__main-content
  Comment author: span.comments-post-meta__name-text (or similar)
  Comment ID:   MUST be URN-shaped (urn:li:comment:...) — capture EXACT attribute

Surface 4 — End-of-list sentinel:
  Text "Voce viu tudo" / "You're all caught up" / similar — DETERMINE VIA SPIKE
  Or: scroll height stops growing after N attempts
```

<!-- Live test pattern (PATTERNS.md lines 448-503) -->

```python
@pytest.fixture(scope="module")
def live_page():
    if not PROFILE_DIR.exists():
        pytest.skip("run `python scripts/setup_session.py` first")
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=False,
            viewport={"width": 1280, "height": 1024},
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(f"https://www.linkedin.com/in/{PROFILE_SLUG}/recent-activity/all/")
        page.wait_for_load_state("domcontentloaded")
        yield page
        ctx.close()

@pytest.mark.live
def test_post_card_locator_finds_at_least_one(live_page):
    cards = live_page.locator("div.feed-shared-update-v2[data-urn*='activity']")
    assert cards.count() >= 1
```
</interfaces>
</context>

<tasks>

<task type="checkpoint:human-action" gate="blocking">
  <name>Task 1: Confirmar/instalar deps + sessao Playwright autenticada</name>
  <files>requirements.txt, .browser_profile/</files>
  <read_first>
    - requirements.txt (confirmar playwright>=1.46 declarado)
    - scripts/setup_session.py (script ja existente — passos manuais de login)
    - .planning/phases/01-coleta-funcional/01-RESEARCH.md (Pitfall 6 — Playwright + Python 3.14 compat)
  </read_first>
  <what-built>
    Esta task NAO e automatica. Antes do Spike rodar, o ambiente Python precisa:
    1. Ter venv ativo (`.venv` criado e ativado)
    2. Ter playwright + pytest instalados via `pip install -r requirements.txt`
    3. Ter Chromium baixado via `playwright install chromium`
    4. Ter `.browser_profile/` populado com sessao LinkedIn ativa (cookies validos)
    Per RESEARCH.md Pitfall 6: se `pip install playwright` falhar em Python 3.14 (sem wheel), fallback para venv 3.13.
  </what-built>
  <how-to-verify>
    Rodar os seguintes comandos e confirmar exit 0 em todos:

    1. Verificar venv ativo (PowerShell): `python -c "import sys; assert '.venv' in sys.executable or 'venv' in sys.executable; print('venv ativo:', sys.executable)"`
       - Se nao: `python -m venv .venv` + `.\.venv\Scripts\Activate.ps1`

    2. Instalar deps + browser:
       ```
       pip install -r requirements.txt
       playwright install chromium
       ```

    3. Confirmar imports:
       ```
       python -c "from playwright.sync_api import sync_playwright; import pytest; print('OK')"
       ```

    4. Setup sessao autenticada (interativo — abre browser, usuario faz login):
       ```
       python scripts/setup_session.py
       ```
       - Browser abre, navegar para linkedin.com, fazer login com 2FA, FECHAR o script (Ctrl+C ou esperar timeout)
       - Confirmar `.browser_profile/` populado: `python -c "from pathlib import Path; assert Path('.browser_profile').exists(); print('OK')"`

    5. Smoke check: abrir page manualmente e confirmar URL chegou em `/feed/`:
       - Apos `setup_session.py`, antes de fechar, verificar visualmente que o feed do LinkedIn carregou autenticado (avatar do usuario visivel no canto superior direito).
  </how-to-verify>
  <resume-signal>
    Apos confirmar 5 itens acima, responder com `approved — playwright OK, sessao ativa em .browser_profile/` ou descrever bloqueio especifico (ex: "playwright failed pip install em 3.14, fallback 3.13 needed"). NAO prosseguir para Task 2 sem isso.
  </resume-signal>
</task>

<task type="auto" tdd="false">
  <name>Task 2: Spike DOM via Playwright MCP em 4 superficies + criar references/dom-selectors.md + verifier script</name>
  <files>references/dom-selectors.md, scripts/_verify_dom_selectors.py</files>
  <read_first>
    - .planning/phases/01-coleta-funcional/01-CONTEXT.md (D-02 — 4 superficies obrigatorias)
    - .planning/phases/01-coleta-funcional/01-RESEARCH.md (lines 562-644 Example 1 — candidate selectors a confirmar)
    - .planning/phases/01-coleta-funcional/01-PATTERNS.md (lines 765-802 — markdown template do documento)
    - .planning/phases/01-coleta-funcional/01-RESEARCH.md (Pitfall 1 + Pitfall 7 — DOM drift e `urn:li:activity` vs `urgcPost` distinction)
  </read_first>
  <action>
    Usar **Playwright MCP** (server `mcp__playwright__*` se disponivel) OU script Python interativo para abrir `.browser_profile/` autenticado e inspecionar DOM da pagina `https://www.linkedin.com/in/<USER_SLUG>/recent-activity/all/`.

    Para cada uma das 4 superficies (D-02):

    **Surface 1 — Post card no feed:**
    1. Localizar 1 card de post (qualquer post na pagina)
    2. Capturar: outerHTML do card root, atributo `data-urn`, selector estavel para post text, selector estavel para `time[datetime]` (timestamp ISO)
    3. Confirmar que `data-urn` comeca com `urn:li:activity:` (NAO `ugcPost` ou `share` per Pitfall 7)
    4. Se houver cards com URN diferente (ugcPost/share), documentar que selector deve filtrar via `[data-urn*='activity']`

    **Surface 2 — Metrics container dentro do card:**
    1. Dentro do card, localizar a barra inferior com reactions / comments / shares
    2. Capturar selectors para cada contagem (`span` ou `button` text content)
    3. Documentar formato do numero (ex: "42", "1.2K", "1,234") — se houver "K"/"M" abreviado, scraper precisara parsear
    4. Notar se algum campo nao aparece quando count == 0 (ausencia vs "0")

    **Surface 3 — Comments expander + lista:**
    1. Clicar no botao "comentarios" (ou expander inline) num post com comentarios
    2. Capturar: selector do botao trigger, selector do container de comments, selector do texto de cada comment, selector do author
    3. **CRITICAL — comment_id stability (D-12 dependency):** Para cada comment item, capturar QUAL atributo HTML carrega o URN estavel do comment (ex: `data-urn` no item, OU `data-id`, OU URN dentro do link de "Curtir/Responder"). O valor DEVE matchar regex `urn:li:comment:\((activity:\d+|fsd_comment):\S+\)` OU `urn:li:comment:.+`. SE NENHUM atributo retorna URN, ANOTAR explicitamente em Caveats: "comment_id NAO disponivel via DOM — Plan 05 DEVE raise no extractor". Hash-based fallback NAO e aceitavel (quebra D-12 idempotency).
    4. Documentar se expansao e inline ou em modal/sidebar
    5. Documentar mecanismo para "carregar mais" se houver paginacao

    **Surface 4 — End-of-list sentinel:**
    1. Scrollar ate o fim da pagina (5-10 scrolls)
    2. Capturar texto/selector do indicador "voce viu tudo" / "you're all caught up" (idioma depende do locale do usuario)
    3. Documentar comportamento alternativo: se nao houver texto sentinel, scrollHeight estabiliza apos N tentativas

    Criar `references/dom-selectors.md` com a seguinte estrutura (PATTERNS.md lines 765-802):

    ```
    # LinkedIn DOM Selectors — Phase 1 Spike Output

    **Last validated:** YYYY-MM-DD
    **Profile sampled:** <slug>
    **LinkedIn build hash:** <se disponivel via header x-li-page-instance>
    **Locale observado:** pt-BR (ou en-US)
    **Re-validacao:** rodar `pytest -m live tests/test_dom_selectors_live.py` mensalmente ou apos warning de selector quebrado

    ## Surface 1: Post card on /recent-activity/all/

    | Property | Selector | Critical (D-03)? | Notes |
    |----------|----------|------------------|-------|
    | Card root | `div.feed-shared-update-v2[data-urn*='activity']` | yes (raise) | Filtra ugcPost/share (Pitfall 7) |
    | URN | `[data-urn]` on root | yes (raise) | Format: `urn:li:activity:<id>` |
    | Post text | `div.update-components-text` | yes (raise) | Use `.inner_text()` (Playwright auto-decodes) |
    | Timestamp | `time` (use `datetime` attribute) | yes (raise) | ISO 8601 |
    | Media type | (heuristic — ver Notes) | no (warn+null) | image: `img.update-components-image__image-link`; video: `video`; carousel: `.update-components-document` |

    ### Sample DOM snippet
    ```html
    <!-- COLAR AQUI snippet real capturado -->
    ```

    ## Surface 2: Metrics container
    (mesma estrutura)

    ## Surface 3: Comments expander + list
    (mesma estrutura — incluir trigger + container + texto + author + COMMENT_ID ATTRIBUTE)

    ## Surface 4: End-of-list sentinel
    (mesma estrutura — texto + fallback de scrollHeight)

    ## Caveats observados
    - (anotar surpresas: ex. "posts com video usam `urn:li:share` em vez de `urn:li:activity` — filtrar")
    - (anotar formato de numeros abreviados: "1.2K" → parser deve multiplicar)
    - (anotar locale: pt-BR x en-US — sentinel text difere)
    - (anotar status do comment_id: "URN-shaped disponivel via [attr]" OU "NAO disponivel — Plan 05 deve raise")

    ## Re-validation
    Rodar `pytest -m live tests/test_dom_selectors_live.py` mensalmente OU sempre que `_extract_posts` retornar 0 posts apesar de scroll completo.
    ```

    IMPORTANTE: Documento DEVE conter snippets DOM REAIS capturados, NAO os candidatos teoricos de RESEARCH.md. Se algum selector teorico nao bater com DOM atual, ATUALIZAR no documento e anotar em Caveats. PROIBIDO usar tokens `TODO`, `DETERMINE`, `PLACEHOLDER`, `XXX`, `FIXME` no documento final — esses sao rejeitados pelo verifier (Task 2 parte B).

    Se Playwright MCP nao estiver disponivel, usar script Python interativo equivalente: abrir `launch_persistent_context`, navegar para a URL, fazer `page.pause()` para inspecionar DOM via DevTools, OU usar `page.evaluate("document.querySelector('div.feed-shared-update-v2').outerHTML")` para capturar snippets.

    **Parte B — Criar `scripts/_verify_dom_selectors.py`** (verifier estrutural, rejeita placeholders e exige formato canonico):

    ```python
    """Structural verifier for references/dom-selectors.md.

    Rejects placeholder tokens. Requires:
      - >= 4 Surface sections
      - Each Surface section has a fenced ```html block within 50 lines containing
        at least one DOM attribute (regex: [a-z-]+="[^"]*")
      - Last validated date >= today - 2 days (ISO 8601)
      - No TODO/DETERMINE/PLACEHOLDER/XXX/FIXME tokens (case-insensitive)
    Exit 0 on success, non-zero with message on failure.
    """
    from __future__ import annotations

    import re
    import sys
    from datetime import date, timedelta
    from pathlib import Path

    DOC = Path("references/dom-selectors.md")
    BANNED = re.compile(r"\b(TODO|DETERMINE|PLACEHOLDER|XXX|FIXME)\b", re.IGNORECASE)
    SURFACE_RE = re.compile(r"^## Surface (\d+):", re.MULTILINE)
    HTML_FENCE_RE = re.compile(r"^```html\s*$", re.MULTILINE)
    DOM_ATTR_RE = re.compile(r'[a-z-]+="[^"]*"', re.IGNORECASE)
    DATE_RE = re.compile(r"^\*\*Last validated:\*\*\s*(\d{4}-\d{2}-\d{2})", re.MULTILINE)


    def main() -> int:
        if not DOC.exists():
            print(f"FAIL: {DOC} nao existe", file=sys.stderr)
            return 1
        text = DOC.read_text(encoding="utf-8")

        # 1. No placeholder tokens
        banned = BANNED.findall(text)
        if banned:
            print(f"FAIL: placeholder tokens encontrados: {set(banned)}", file=sys.stderr)
            return 2

        # 2. >= 4 Surface sections
        surfaces = list(SURFACE_RE.finditer(text))
        if len(surfaces) < 4:
            print(f"FAIL: encontradas {len(surfaces)} Surface sections; esperado >= 4", file=sys.stderr)
            return 3

        lines = text.splitlines()
        # 3. Each Surface has html fence with DOM attr within 50 lines of section start
        for m in surfaces:
            start_line = text[:m.start()].count("\n")
            end_line = min(start_line + 50, len(lines))
            window = "\n".join(lines[start_line:end_line])
            fence = HTML_FENCE_RE.search(window)
            if not fence:
                print(f"FAIL: Surface no line {start_line+1} sem bloco ```html nas proximas 50 linhas", file=sys.stderr)
                return 4
            # Find content between this ```html and next ```
            fence_end = window.find("```", fence.end())
            if fence_end == -1:
                print(f"FAIL: bloco ```html nao fechado na Surface line {start_line+1}", file=sys.stderr)
                return 5
            html_block = window[fence.end():fence_end]
            if not DOM_ATTR_RE.search(html_block):
                print(f"FAIL: bloco ```html na Surface line {start_line+1} sem atributo DOM real", file=sys.stderr)
                return 6

        # 4. Last validated date >= today - 2 days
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
            print(f"FAIL: Last validated ({validated}) > 2 dias atras (today={date.today()})", file=sys.stderr)
            return 9

        print(f"OK: {DOC} valido ({len(surfaces)} surfaces, validated {validated})")
        return 0


    if __name__ == "__main__":
        sys.exit(main())
    ```
  </action>
  <acceptance_criteria>
    - `references/dom-selectors.md` existe
    - `scripts/_verify_dom_selectors.py` existe e e executavel
    - `python scripts/_verify_dom_selectors.py` exits 0 (TODOS os checks passam: 4+ surfaces, html fences com DOM attrs reais, data recente, zero placeholders)
    - `grep -c "^## Surface" references/dom-selectors.md` retorna >= 4
    - `grep -ciE "\\b(TODO|DETERMINE|PLACEHOLDER|XXX|FIXME)\\b" references/dom-selectors.md` retorna 0 (nenhum placeholder textual)
    - Selector do card root usa `data-urn*='activity'` (Pitfall 7): `grep -c "data-urn\*='activity'" references/dom-selectors.md` retorna >= 1
    - Surface 3 documenta explicitamente o status do comment_id (URN-shaped disponivel OU NAO disponivel): `grep -ciE "comment.?id|urn:li:comment" references/dom-selectors.md` retorna >= 1
  </acceptance_criteria>
  <verify>
    <automated>python scripts/_verify_dom_selectors.py</automated>
  </verify>
  <done>references/dom-selectors.md gerado com 4 superficies, selectors validados contra DOM real, snippets capturados, caveats anotados (incluindo status do comment_id URN); verifier estrutural passa.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 3: Criar tests/test_dom_selectors_live.py com testes live por selector</name>
  <files>tests/test_dom_selectors_live.py</files>
  <read_first>
    - references/dom-selectors.md (recem criado em Task 2 — fonte de verdade)
    - .planning/phases/01-coleta-funcional/01-PATTERNS.md (lines 448-503 — pattern completo do live test)
    - .planning/phases/01-coleta-funcional/01-RESEARCH.md (lines 360-379 Pattern 4 — pytest live marker)
    - scripts/setup_session.py (linhas 34-40 — persistent_context bootstrap pattern)
  </read_first>
  <behavior>
    - Fixture `live_page` (scope module): launch persistent_context, goto activity URL, yield page, close ctx. Skip se `.browser_profile/` nao existe.
    - Test 1 `test_post_card_locator_finds_at_least_one` (SCRAPE-01): card selector retorna count >= 1
    - Test 2 `test_post_card_has_urn_activity` (SCRAPE-02 critical): pelo menos 1 card tem `data-urn` comecando com `urn:li:activity:`
    - Test 3 `test_post_text_present` (SCRAPE-02 critical): pelo menos 1 card tem texto via `div.update-components-text`
    - Test 4 `test_post_timestamp_attribute` (SCRAPE-02 critical): pelo menos 1 card tem `time[datetime]` com valor ISO 8601-like
    - Test 5 `test_metrics_container_present` (SCRAPE-02 secondary): selectors da Surface 2 retornam count >= 0 (warning se 0; nao bloqueia)
    - Test 6 `test_comments_expander_present` (SCRAPE-03): selector do trigger de comments existe em pelo menos 1 card
    - Test 7 `test_end_of_list_sentinel_or_scrollheight_stable` (SCRAPE-04 fim): apos N scrolls, ou sentinel text aparece OU scrollHeight estabiliza
    - Todos os 7 testes com `@pytest.mark.live`
  </behavior>
  <action>
    Criar `tests/test_dom_selectors_live.py`:
    - Header docstring: "Live DOM selector tests. Requires authenticated browser (run setup_session.py first). Run with: pytest -m live tests/test_dom_selectors_live.py"
    - Imports: `from __future__ import annotations`, `import os`, `from pathlib import Path`, `import pytest`, `from playwright.sync_api import sync_playwright`.
    - Constantes no topo: `PROFILE_DIR = Path(".browser_profile").resolve()`, `PROFILE_SLUG = os.environ.get("LINKEDIN_PROFILE_SLUG", "matheuszacche")` (env var override + default).
    - Fixture `live_page` (scope="module") conforme `<interfaces>` template — abre persistent_context, goto URL, yield page, close ctx. **PRIMEIRA LINHA:** `if not PROFILE_DIR.exists(): pytest.skip("run scripts/setup_session.py first")`.
    - 7 testes conforme `<behavior>`, todos com `@pytest.mark.live`.
    - Use selectors EXATOS de `references/dom-selectors.md` (Task 2) — nao copiar de RESEARCH.md.
    - Para Test 4, validar via regex que o atributo `datetime` parece ISO 8601: `re.match(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", value)` (apenas parcial — full ISO parse no scraper).
    - Para Test 7, fazer 5-7 scrolls com sleep(1) entre cada, depois checar `page.evaluate("document.body.scrollHeight")` antes/depois — se igual em 2 chamadas consecutivas, sentinel detectado por stability.
    - NAO interagir agressivamente (clicks em comments expander apenas no Test 6, NAO em todos); circuit breaker do scraper (Wave 2) ainda nao esta neste arquivo.

    Verificar via `pytest --collect-only -m live tests/test_dom_selectors_live.py` que 7 testes sao coletados (sem rodar).
  </action>
  <acceptance_criteria>
    - `tests/test_dom_selectors_live.py` existe
    - `grep -c "@pytest.mark.live" tests/test_dom_selectors_live.py` retorna >= 7
    - `grep -c "def test_" tests/test_dom_selectors_live.py` retorna 7
    - `grep -c "live_page" tests/test_dom_selectors_live.py` retorna >= 7 (cada test recebe a fixture)
    - `grep -c "pytest.skip" tests/test_dom_selectors_live.py` retorna >= 1 (fixture skipa se .browser_profile/ ausente)
    - `python -m pytest --collect-only -m live tests/test_dom_selectors_live.py -q` lista 7 testes coletados (no actual run)
    - `python -m pytest -m "not live" tests/test_dom_selectors_live.py -q` exits 0 (zero testes rodados pois sao all gated)
    - **Manual (gate este plano):** Usuario roda `python -m pytest -m live tests/test_dom_selectors_live.py -v` apos confirmar `.browser_profile/` populado, e TODOS os 7 testes passam (ou anotam falhas em `references/dom-selectors.md` Caveats e ajustam selectors ate passar).
  </acceptance_criteria>
  <verify>
    <automated>python -m pytest --collect-only -m live tests/test_dom_selectors_live.py -q</automated>
  </verify>
  <done>7 testes live coletaveis, cada um com selector documentado em `references/dom-selectors.md`. Usuario executou suite com browser ativo e todos passam.</done>
</task>

<task type="checkpoint:human-verify" gate="blocking">
  <name>Task 4: Usuario revisa references/dom-selectors.md + roda live suite</name>
  <files>references/dom-selectors.md, tests/test_dom_selectors_live.py</files>
  <what-built>
    - `references/dom-selectors.md` com 4 superficies validadas contra DOM real
    - `tests/test_dom_selectors_live.py` com 7 testes live gated `@pytest.mark.live`
    - `scripts/_verify_dom_selectors.py` confirmou estrutura do MD (zero placeholders, data recente, html fences com DOM attrs)
    - Sessao Playwright autenticada confirmada (Task 1 ja feita)
    Wave 2 (`_extract_posts`) sera codificada CONTRA estes selectors. Se selectors estiverem errados, Wave 2 vira lixo.
  </what-built>
  <how-to-verify>
    1. Ler `references/dom-selectors.md` completo. Verificar:
       - 4 superficies presentes
       - Snippets DOM HTML reais (nao placeholders)
       - Data de validacao = hoje
       - Caveats anotam surpresas observadas durante spike, incluindo status do comment_id URN
       - Verifier passa: `python scripts/_verify_dom_selectors.py` exits 0

    2. Com `.browser_profile/` ativo, rodar:
       ```
       python -m pytest -m live tests/test_dom_selectors_live.py -v
       ```
       - 7 testes coletados
       - 7 testes verdes contra DOM real (ou anotar falhas em Caveats + iterar Task 2/3)

    3. Confirmar que o documento e auditavel para um colaborador futuro: e claro qual selector usar, por que e critico (D-03 tier), e como re-validar (cadencia mensal ou apos warning).

    4. Aprovar: este sera o contrato que Wave 2 implementa.
  </how-to-verify>
  <resume-signal>
    Responder com:
    - `approved — selectors validados, 7/7 testes live verdes` (prosseguir para Task 5 — live smoke do scraper)
    - `needs revision: <descrever>` (voltar para Task 2 ou 3)
  </resume-signal>
</task>

<task type="checkpoint:human-verify" gate="blocking">
  <name>Task 5: Live end-to-end smoke do scraper — gate da Phase Success Criterion #1 (N>=10 posts)</name>
  <files>runs/smoke/activity.json</files>
  <what-built>
    Esta task fecha o gate do Phase Success Criterion #1 ("scraper coleta N>=10 posts em activity.json contra LinkedIn real").
    Pre-requisitos:
      - Plan 05 (Wave 2) ja foi executado (scrape_my_activity.py com _extract_posts implementado)
      - `.browser_profile/` ativo (Task 1)
      - `references/dom-selectors.md` aprovado (Task 4)
    NOTA: Este task e ordenado por wave (wave 1) mas, em runtime, e o ULTIMO checkpoint do plan e BLOQUEIA a finalizacao. Roda APOS Plan 05 (wave 2). Se a equipe preferir mover este task para Plan 06 wave 3, e aceitavel — a obrigatoriedade e que ele exista ANTES do phase ser marcado complete.
    Output: `runs/smoke/activity.json` contendo >=10 posts com campos criticos preenchidos (urn, text, posted_at, url).
  </what-built>
  <how-to-verify>
    1. Confirmar que Plan 05 ja foi mergeado (Wave 2 completo). Se nao, aguardar.

    2. Pedir profile slug ao usuario (ex: "matheuszacche" — o slug do perfil pessoal do LinkedIn que aparece em `linkedin.com/in/<slug>/`).

    3. Com `.browser_profile/` ativo, rodar o scraper:
       ```
       python scripts/scrape_my_activity.py --profile-slug <slug> --max-scrolls 5 --comment-limit 20 --output runs/smoke/activity.json
       ```
       - Browser abre, scrapper roda, save-as-you-go grava `runs/smoke/activity.json` a cada post

    4. Validar via Python:
       ```
       python -c "import json; d=json.load(open('runs/smoke/activity.json',encoding='utf-8')); n=len(d.get('posts',[])); assert n>=10, f'apenas {n} posts (Phase Success Criterion #1 exige >=10)'; missing=[p['post_id'] for p in d['posts'] if not all(k in p for k in ('post_id','text','posted_at','url'))]; assert not missing, f'posts com criticos faltando: {missing}'; print(f'OK: {n} posts, criticos completos')"
       ```
       - Exit 0 = sucesso
       - AssertionError = scraper falhou em algum criterio; voltar para Plan 05 ou checar selectors

    5. Inspecao visual: abrir `runs/smoke/activity.json` em editor e conferir 3-5 posts random tem `text` legivel (sem mojibake), `posted_at` ISO 8601, e `url` no formato `https://www.linkedin.com/feed/update/urn:li:activity:.../`.
  </how-to-verify>
  <resume-signal>
    Responder com:
    - `approved — smoke OK, N=<numero> posts coletados` (Phase Success Criterion #1 fechado — phase pode avancar para Plan 06 loader UAT)
    - `failed: N=<numero> < 10, ou criticos faltando — issue: <descrever>` (voltar para Plan 05 ou Plan 04 Task 2 para reparar selectors)
  </resume-signal>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| browser ↔ LinkedIn | sessao autenticada do usuario; antifraud risk |
| Playwright MCP ↔ filesystem | spike grava snippets em markdown; risco baixo |
| test runner ↔ .browser_profile/ | testes live abrem persistent_context com cookies do usuario |

## STRIDE Threat Register

| Threat ID | Category | Component | Disposition | Mitigation Plan |
|-----------|----------|-----------|-------------|-----------------|
| T-04 | Repudiation/HIGH | Playwright session interacting with LinkedIn | mitigate | Spike e UNICO run (≤2/semana cap respeitado). Live test e sob demanda, nao em CI. Jitter natural entre clicks (humano operando). Circuit breaker do scraper ainda nao aplica aqui — operador humano decide quando parar se challenge aparece. |
| T-02 | InfoDisclosure/MEDIUM | references/dom-selectors.md | mitigate | Documento NAO grava cookies, headers de auth, ou PII real. Sample DOM snippets devem ser de posts publicos (textos curtos) ou serem sanitizados antes de commit. Verificacao no checkpoint humano. |
| T-05 | InfoDisclosure/LOW | .browser_profile/ | mitigate | Ja gitignored (`.gitignore:24-35` confirmado por RESEARCH.md). Live test verifica `if not PROFILE_DIR.exists(): skip` — nao escreve fora desse path. |
</threat_model>

<verification>
- `references/dom-selectors.md` existe e tem 4 superficies validadas contra DOM real
- `python scripts/_verify_dom_selectors.py` exits 0 (estrutura valida, zero placeholders, data recente, DOM attrs em cada Surface)
- `tests/test_dom_selectors_live.py` coletavel via `pytest --collect-only -m live` mostra 7 testes
- Usuario executou `pytest -m live` apos confirmar `.browser_profile/` populado, e 7/7 testes passaram
- `tests/test_dom_selectors_live.py` NAO contribui pra suite default (`pytest -m "not live"` ignora 100% dos testes deste arquivo)
- Documento revisado e aprovado pelo usuario antes de Wave 2 comecar
- `runs/smoke/activity.json` produzido com N>=10 posts apos smoke run (Task 5)
</verification>

<success_criteria>
- SCRAPE-05 satisfeito (spike + dom-selectors.md + live tests)
- Wave 2 tem contrato DOM concreto para implementar `_extract_posts` sem chutar
- DOM drift sera detectavel via `pytest -m live` no futuro (re-validacao mensal)
- Pitfall 1 (DOM drift silencioso) mitigado: warning se selectors quebrarem
- Phase Success Criterion #1 (N>=10 posts em activity.json) fechado via Task 5 smoke end-to-end
</success_criteria>

<output>
After completion, create `.planning/phases/01-coleta-funcional/01-04-SUMMARY.md` describing: spike executed against live LinkedIn DOM; 4 surfaces documented in references/dom-selectors.md with snippets + caveats (incluindo status do comment_id URN); 7 live tests created (gated @pytest.mark.live); structural verifier script created and passes; user validated all green; smoke end-to-end run produced runs/smoke/activity.json with N>=10 posts (Phase Success Criterion #1 closed). Note any selector that differs from RESEARCH.md candidates (these were starting points, spike is source of truth).
</output>
