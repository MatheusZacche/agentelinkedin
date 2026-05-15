# LinkedIn DOM Selectors — Phase 1 Spike Output

**Last validated:** 2026-05-15
**Profile sampled:** matheuszacche
**Spike scope:** 35 posts (full sweep apos scroll-to-stable); 30/35 com botao "ver mais" expandido
**Distribuicao de media_type observada:** text 16, image 14, article 3, video 2, carousel 0
**Locale observado:** pt-BR (`window.navigator.language` -> `pt-BR`; labels em portugues)
**Re-validacao:** rodar `pytest -m live tests/test_dom_selectors_live.py` mensalmente OU sempre que `_extract_posts` retornar 0 posts.

## Spike vs. Scraper de producao (D-08 nota)

Este spike processou TODOS os 35 cards do feed pra validar selectors em alta
variedade. O scraper de producao (Plan 01-05) NAO precisa fazer isso — pega
**top N posts** (N configuravel via `--max-scrolls`, default 5 cards). Spike
e auditoria one-shot; scraper e operacao recorrente. Cap de scrolls do
scraper protege contra antifraud (D-03 risk budget).

---

## Surface 1: Post card on /recent-activity/all/

| Property | Selector | Critical (D-03)? | Notes |
|----------|----------|------------------|-------|
| Card root | `div.feed-shared-update-v2[data-urn*='activity']` | yes (raise) | Filtra ugcPost/share (Pitfall 7). 35 matches em scroll-to-stable |
| URN | `[data-urn]` attribute no root | yes (raise) | Format `urn:li:activity:<numeric_id>` |
| Post text | `div.update-components-text` | yes (raise) | Use `.inner_text()`; texto pode estar truncado — ver caveat de expansao |
| "Ver mais" button | `button[name=/ver mais/i]` ou `span:has-text('ver mais')` | no (skip if absent) | 30/35 cards tinham botao; click expande inline (nao abre modal) |
| Timestamp (relativo) | `.update-components-actor__sub-description` | yes (raise) | **NAO existe `<time datetime>`** — DOM mostra "3 sem", "1 m", "2 m", "1 a Editado". Parsear via regex |
| Media type (heuristico) | `video` / `.update-components-document` / `.update-components-article` / `img.update-components-image__image-link` | no (default 'text') | text se nenhum bater |

### Caveat critico: timestamp absoluto

LinkedIn NAO renderiza `<time datetime="ISO">` no card. Subdesc tem texto
relativo abreviado em pt-BR ("3 sem", "1 m", "11 m", "1 a", "3 a Editado").
O scraper (Plan 01-05) DEVE:

1. Parsear regex `^(\d+)\s*(sem|m|a)` (semanas/meses/anos)
2. Calcular `posted_at = now - delta` aproximado
3. Anotar `posted_at_precision = 'relative'` no JSON (D-03 secundario; warning se falhar)

Alternativa futura: usar permalink de cada post (clicar no card abre URL com
timestamp embedded no URN snowflake-ish; nao explorado neste spike pra evitar
N=35 navegacoes adicionais).

### Sample DOM snippet (card real, urn:li:activity:7453056244233232385)

```html
<div class="feed-shared-update-v2 feed-shared-update-v2--minimal-padding ..." id="ember99" role="article" data-urn="urn:li:activity:7453056244233232385">
  <div class="update-components-actor__container ...">
    <a class="... update-components-actor__meta-link" href="https://www.linkedin.com/in/matheuszacche?..." data-test-app-aware-link="">
      <span class="update-components-actor__title"><span dir="ltr"><span>Matheus Zacche</span></span></span>
    </a>
    <span class="update-components-actor__sub-description text-body-xsmall t-black--light">
      <span>3 sem &middot; <li-icon type="globe-americas"></li-icon></span>
    </span>
  </div>
  <div class="update-components-text">Hoje faz 1 mes que estou na Mobilli Rentals como Analista de Dados ...</div>
</div>
```

---

## Surface 2: Metrics container

| Property | Selector | Critical (D-03)? | Notes |
|----------|----------|------------------|-------|
| Container | `.social-details-social-counts` | no (warn+0) | Ausente em posts com 0 reactions/comments/shares |
| Reactions count | `button[aria-label]` dentro do container (parsear aria-label) | no (warn+0) | 3 formatos: `"X e mais N pessoas"` (= N+1), `"Voce e mais N pessoas"` (= N+1), `"N reacoes"` (= N) |
| Comments count | `button[aria-label*='omentário']` (parsear aria-label) | no (warn+0) | `"N comentario(s) sobre a publicacao de..."` — extrair leading digit |
| Shares count | `button[aria-label*='ompartilhamento']` (parsear aria-label) | no (warn+0) | `"N compartilhamento(s) da publicacao de..."` |
| Impressions | NAO disponivel via DOM | n/a | LinkedIn nao expoe impressions em /recent-activity/all/. Sempre `null` no JSON. Conforme D-09 (VIEW usa floor 100) |

### Parse hints (Plan 01-05 implementara)

```python
import re

REACTIONS_RE = re.compile(r"^(?:Voce|[\w ]+)\s+e\s+mais\s+(\d+)\s+pessoas?$|^(\d+)\s+reaco")
COMMENTS_RE = re.compile(r"^(\d+)\s+comentari")
SHARES_RE = re.compile(r"^(\d+)\s+compartilhamento")

def parse_reactions(label: str) -> int:
    m = REACTIONS_RE.match(label)
    if not m:
        return 0
    # group 1: "Voce e mais N pessoas" / "X e mais N pessoas" -> N + 1
    # group 2: "N reacoes" -> N
    if m.group(1):
        return int(m.group(1)) + 1
    return int(m.group(2))
```

### Sample aria-labels observados (spike v5, 35 cards)

```text
"Voce e mais 34 pessoas"                                    -> 35 reactions
"Bruna Teixeira e mais 12 pessoas"                         -> 13 reactions
"37 reacoes"                                                -> 37 reactions
"3 comentarios sobre a publicacao de Matheus Zacche"       -> 3 comments
"1 comentario sobre a publicacao de Matheus Zacche"        -> 1 comment
"2 compartilhamentos da publicacao de Matheus Zacche"      -> 2 shares
"1 compartilhamento da publicacao de Matheus Zacche"       -> 1 share
```

### Sample DOM snippet (metrics container)

```html
<div class="social-details-social-counts social-details-social-counts--no-vertical-padding">
  <ul class="display-flex flex-wrap">
    <li class="social-details-social-counts__item social-details-social-counts__reactions">
      <button data-reaction-details="" aria-label="Voce e mais 34 pessoas" type="button" class="...">
        <span aria-hidden="true" data-social-proof-fallback="" class="social-details-social-counts__social-proof-fallback-number">35</span>
      </button>
    </li>
    <li data-non-reaction-details="" class="display-flex flex-grow-1 max-full-width">
      <ul>
        <li class="social-details-social-counts__item social-details-social-counts__comments">
          <button aria-label="3 comentarios sobre a publicacao de Matheus Zacche" type="button" class="...">
            <span aria-hidden="true">3 comentarios</span>
          </button>
        </li>
      </ul>
    </li>
  </ul>
</div>
```

---

## Surface 3: Comments expander + list

| Property | Selector | Critical (D-03)? | Notes |
|----------|----------|------------------|-------|
| Expander trigger | `button[aria-label*='omentário']` dentro de `.social-details-social-counts` | no (skip card if absent) | Match "omentário" cobre upper/lower variants. Click expande inline DENTRO do card (nao modal) |
| Comment item | `article.comments-comment-entity` | yes (raise se expandiu) | Filtrar `:not([contenteditable])` evita pegar o editor (`.comments-comment-box`) |
| Comment URN (PK) | `data-id` attribute no `article.comments-comment-entity` | **yes (raise — D-12 idempotency dependency)** | Format `urn:li:comment:(activity:<post_id>,<comment_local_id>)`. Validado em 2/2 comments do card 0 |
| Comment author name | `h3.comments-comment-meta__description > span.comments-comment-meta__description-title` | no (warn+null) | Texto puro, sem HTML |
| Comment author URL | `a.comments-comment-meta__image-link[href]` | no (warn+null) | Format `https://www.linkedin.com/in/<slug>` |
| Comment text | `.comments-comment-item__main-content` ou heuristico (texto dentro do article ignorando dropdown de opcoes) | yes (raise se expandiu) | Selector exato a confirmar em Plan 01-05; spike capturou article inteiro |
| Comment timestamp | `time.comments-comment-meta__data` | no (warn+null) | Texto relativo ("3 sem"), sem datetime ISO — mesmo caveat de Surface 1 |
| is_reply | `[data-test-id*='reply']` ou children de `.comments-comment-entity` | no (default 0) | D-07: v1 NAO captura replies; loader sempre passa 0 |

### Status do comment_id (CRITICAL — D-12 idempotency)

**URN-shaped disponivel:** `data-id="urn:li:comment:(activity:<post_urn_id>,<comment_local_id>)"`

Validado contra `urn:li:activity:7453056244233232385`:
- Comment 1: `urn:li:comment:(activity:7453056244233232385,7453056720945348609)`
- Comment 2: `urn:li:comment:(activity:7453056244233232385,7453099003635851264)`

**D-12 idempotency OK** — `repo.insert_comment(comment_id=...)` recebe o valor inteiro do `data-id` e usa como PK no `INSERT OR IGNORE`. Hash-based fallback NAO necessario.

### Sample DOM snippet (comment item)

```html
<article class="comments-comment-entity" data-id="urn:li:comment:(activity:7453056244233232385,7453056720945348609)" id="ember303" tabindex="-1">
  <div class="comments-comment-meta__container comments-comment-meta__container--parent">
    <div class="comments-comment-meta__actor">
      <a class="... comments-comment-meta__image-link" href="https://www.linkedin.com/in/felipehulle" aria-label="Ver link do grafico de Felipe Martins Hulle">
        <img alt="Ver link do grafico de Felipe Martins Hulle" src="https://media.licdn.com/...">
      </a>
      <a class="... comments-comment-meta__description-container" href="https://www.linkedin.com/in/felipehulle">
        <h3 class="comments-comment-meta__description">
          <span class="comments-comment-meta__description-title">Felipe Martins Hulle</span>
        </h3>
        <div class="comments-comment-meta__description-subtitle">Engenheiro de Dados | Python | SQL | dbt | AWS | Databricks | PySpark</div>
      </a>
    </div>
    <div class="comments-comment-meta__info">
      <time class="comments-comment-meta__data">3 sem</time>
    </div>
  </div>
</article>
```

---

## Surface 4: End-of-list sentinel

| Property | Selector / Sinal | Critical (D-03)? | Notes |
|----------|------------------|------------------|-------|
| Sentinel text (pt-BR) | `page.get_by_text(/voce viu tudo|estoja atualizado|todas as atualizacoes/i)` | no (fallback to stability) | **NAO encontrado neste perfil** (apos 11 scrolls). Pode aparecer em outros perfis com feed mais curto |
| scrollHeight stability | `document.body.scrollHeight` igual em 2 leituras consecutivas | yes (only fallback) | Confirmado em 32016 / 32016 apos 11 scrolls |

### Sample DOM snippet (estimativa — NAO observado neste spike)

Sentinel text NAO apareceu para `matheuszacche`. Em outros perfis com feed
mais curto, o LinkedIn historicamente renderiza algo na linha de:

```html
<div class="scaffold-finite-scroll__content" data-finite-scroll-hotkey-context="LIST">
  <p class="t-14 t-black--light t-normal text-align-center">
    Voce viu todas as atualizacoes recentes
  </p>
</div>
```

Como o sinal primario e `scrollHeight` estavel, o texto e fallback opcional.

### Algoritmo de detecao (Plan 01-05 implementara)

```python
last_h, stable = -1, 0
for i in range(max_scrolls):
    h = page.evaluate("() => document.body.scrollHeight")
    if h == last_h:
        stable += 1
        if stable >= 2:  # 2 leituras iguais consecutivas
            break
    else:
        stable = 0
    last_h = h
    page.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
    time.sleep(2.5)  # esperar lazy-load
```

`max_scrolls=5` no scraper de producao (top 5 posts e suficiente pro v1).
Spike usou 15 pra mapear comportamento ate o fim.

---

## Caveats observados

1. **Timestamp absoluto ausente em todo o feed**: LinkedIn renderiza so texto relativo abreviado em pt-BR (`3 sem`, `1 m`, `1 a`, `1 a Editado`). Plan 01-05 DEVE parsear via regex + calcular relativo a `datetime.now(UTC)`. Anotar `posted_at_precision = 'relative'` no JSON pra que P6 (calibracao) saiba que a precisao e baixa.

2. **Botao "ver mais"**: 30/35 cards (~86%) tem botao "...ver mais" inline. Sem clique, `update-components-text.inner_text()` retorna so o primeiro paragrafo. Plan 01-05 DEVE clicar antes de extrair texto.

3. **Carrossel NAO testado**: 0 cards de `.update-components-document` neste perfil. Plan 01-05 podera precisar de spike adicional se carrossel aparecer em algum post futuro.

4. **Texto sentinel "voce viu tudo" NAO aparece**: Pelo menos nao para este perfil/locale ate scroll 11. Stability de scrollHeight e o sinal primario; texto sentinel e fallback opcional.

5. **comment_id URN-shaped disponivel via `data-id`**: D-12 idempotency garantida. Format observado `urn:li:comment:(activity:X,Y)` onde X = post URN id, Y = comment local id. NAO confundir com `urn:li:fsd_comment:...` (outro format do Voyager API; nao usado no DOM aqui).

6. **Impressions NAO disponivel em /recent-activity/all/**: VIEW `post_engagement` usa floor 100 quando impressions e NULL (D-09). Scraper sempre passa `impressions=None`.

7. **Locale lock**: aria-labels sao em pt-BR. Se rodar em locale diferente, regex de parse vai falhar. Plan 01-05 DEVE assertir locale do navegador antes de extrair, OU normalizar via i18n table.

8. **Spike sample N=35 != populacao**: Selectors validados contra 35 cards de UM perfil. Re-validacao mensal via `pytest -m live` confirma persistencia.

## Re-validation

Rodar `pytest -m live tests/test_dom_selectors_live.py` mensalmente OU sempre
que `_extract_posts` retornar 0 posts apesar de scroll completo. Se algum
teste live falhar, reabrir este documento, refazer spike (`scripts/_dom_spike_v5_full.py`)
e atualizar selectors + data de `Last validated`.
