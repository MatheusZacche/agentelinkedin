---
phase: 02a
plan: 02
type: execute
wave: 1
depends_on: ["02a-01"]
files_modified:
  - app/analyst/window.py
  - app/analyst/themes.py
  - app/analyst/stopwords_pt.py
autonomous: true
requirements: [RZON-03]
tags: [analyst, window-status, audience-themes, pure-functions, stopwords-pt-br, parallel-wave-1]

must_haves:
  truths:
    - "Para qualquer hora 0..23, status_for(datetime) retorna tupla (status, message) com status definido (nao 'UNKNOWN')"
    - "Para hora 02:00 (madrugada), status_for retorna ('MADRUGADA', msg) — cross-midnight resolvido com OR logic (Pitfall 1)"
    - "count_audience_themes filtra stopwords pt-BR padrao (a, o, de, que) E LinkedIn-domain (obrigado, parabens, linkedin)"
    - "tokenize normaliza accents via unidecode + lowercase + filtra tokens com len<3"
    - "PT_BR_STOPWORDS e frozenset (O(1) lookup, immutable) com ~150 palavras"
    - "Todos os messages PT-BR em window.py NAO usam travessao (CLAUDE.md rule)"
  artifacts:
    - path: "app/analyst/window.py"
      provides: "WINDOW_TABLE constante (porta de linkedin-content-manager.md:84-95) + status_for(now: datetime) -> tuple[str, str]"
      min_lines: 50
      exports: ["WINDOW_TABLE", "status_for", "WindowEntry"]
    - path: "app/analyst/themes.py"
      provides: "tokenize(text) + count_audience_themes(comment_texts, top_k=10) -> list[{word, count}]"
      min_lines: 30
      exports: ["tokenize", "count_audience_themes"]
    - path: "app/analyst/stopwords_pt.py"
      provides: "PT_BR_STOPWORDS frozenset com ~150 palavras (lista base pt-BR + linkedin-domain jargon)"
      min_lines: 30
      exports: ["PT_BR_STOPWORDS"]
  key_links:
    - from: "app/analyst/themes.py"
      to: "app/analyst/stopwords_pt.py"
      via: "import PT_BR_STOPWORDS pra filter no count_audience_themes"
      pattern: "from app.analyst.stopwords_pt import PT_BR_STOPWORDS"
    - from: "app/analyst/themes.py"
      to: "unidecode"
      via: "normaliza accents antes do tokenize regex"
      pattern: "from unidecode import unidecode"
    - from: "app/analyst/window.py"
      to: "datetime"
      via: "pure function: recebe datetime, retorna tuple. NUNCA chama datetime.now() internamente (caller injeta)"
      pattern: "def status_for\\(now: datetime\\)"
---

<objective>
Wave 1 paralelo (1 de 2): implementa os 3 modulos PURE-FUNCTION do analyst — window status (RZON-03), audience themes tokenization (D-2a-06), stopwords frozenset (Pitfall 10). Todos sem dependencia de DB; testaveis isoladamente.

Purpose: Estes 3 modulos NAO tocam SQLite. Podem rodar em paralelo com Plan 02a-03 (pillars + refusal, que tocam DB). Zero overlap de arquivos. Wave 0 ja escreveu os tests stub; aqui implementa e os stubs viram PASSED.

Output: 3 arquivos novos em `app/analyst/`. ~120 linhas total. Cobertura: cada faixa horaria 24h (RZON-03 + Pitfall 1 cross-midnight), tokenize normaliza accents, count filtra stopwords (Pitfall 10).

Paralelo a: Plan 02a-03 (pillars.py + refusal.py — DB-backed)
</objective>

<execution_context>
@$HOME/.claude/get-shit-done/workflows/execute-plan.md
@$HOME/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/PROJECT.md
@.planning/ROADMAP.md
@.planning/STATE.md
@.planning/phases/02A-estado-situacional-analyst/02A-CONTEXT.md
@.planning/phases/02A-estado-situacional-analyst/02A-RESEARCH.md
@.planning/phases/02A-estado-situacional-analyst/02A-PATTERNS.md
@app/scrapers/atomic.py
@app/repo.py
@.claude/agents/linkedin-content-manager.md

<interfaces>
Wave 0 (Plan 02a-01) ja criou os stubs de teste em:
- tests/analyst/test_window.py (~10 functions cobrindo cada faixa + cross-midnight)
- tests/analyst/test_themes.py (~7 functions cobrindo tokenize + count + frozenset)

Interfaces que ESTE plan cria (consumidas por Wave 2 Plan 04 report.py):

```python
# app/analyst/window.py
from typing import NamedTuple
from datetime import datetime

class WindowEntry(NamedTuple):
    start_h: int    # 0..23
    start_m: int    # 0..59
    end_h: int
    end_m: int
    status: str     # ex: "JANELA_IDEAL", "MADRUGADA"
    message: str    # pt-BR sem travessao

WINDOW_TABLE: tuple[WindowEntry, ...]

def status_for(now: datetime) -> tuple[str, str]:
    """Retorna (status, message). Caller injeta `now` tz-aware."""
```

```python
# app/analyst/themes.py
from typing import Iterable

def tokenize(text: str) -> list[str]:
    """lowercase + unidecode + alpha tokens >=3 chars."""

def count_audience_themes(comment_texts: Iterable[str], top_k: int = 10) -> list[dict]:
    """Returns [{'word': str, 'count': int}, ...] sorted by count desc."""
```

```python
# app/analyst/stopwords_pt.py
PT_BR_STOPWORDS: frozenset[str]  # ~150 lowercase ASCII tokens (post-unidecode)
```

Existing code reference (DO NOT modify):
- app/scrapers/atomic.py: `from __future__ import annotations` convention + module docstring pattern
- app/repo.py:16-17: `VALID_DRAFT_STATUSES = frozenset({...})` shape for frozenset constants
- linkedin-content-manager.md:84-95: tabela horaria fonte de WINDOW_TABLE
</interfaces>
</context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: app/analyst/window.py — WINDOW_TABLE + status_for (RZON-03)</name>
  <files>app/analyst/window.py</files>
  <read_first>
    - .claude/agents/linkedin-content-manager.md (linhas 84-95 — tabela horaria fonte de truth)
    - .planning/phases/02A-estado-situacional-analyst/02A-RESEARCH.md (Pattern B linhas 620-670 — implementacao canonica)
    - .planning/phases/02A-estado-situacional-analyst/02A-RESEARCH.md (Pitfall 1 linhas 384-395 — cross-midnight OR logic)
    - .planning/phases/02A-estado-situacional-analyst/02A-CONTEXT.md (Discretion: timezone America/Sao_Paulo)
    - app/scrapers/atomic.py (module docstring + from __future__ pattern)
    - tests/analyst/test_window.py (criado em Plan 02a-01 — define o contrato esperado)
  </read_first>
  <behavior>
    - Test 1 (test_pre_janela_at_0700): hora 07:00 retorna `("PRE_JANELA", msg)` com msg contendo "8h"
    - Test 2 (test_janela_ideal_at_0900): hora 09:00 retorna `("JANELA_IDEAL", msg)`
    - Test 3 (test_janela_aceitavel_at_1100): hora 11:00 retorna `("JANELA_ACEITAVEL", msg)`
    - Test 4 (test_secundaria_at_1300): hora 13:00 retorna `("SECUNDARIA", msg)`
    - Test 5 (test_janela_fechada_at_1500): hora 15:00 retorna `("JANELA_FECHADA", msg)`
    - Test 6 (test_noite_at_2000): hora 20:00 retorna `("NOITE", msg)`
    - Test 7 (test_madrugada_at_0200): hora 02:00 retorna `("MADRUGADA", msg)` — Pitfall 1 explicit
    - Test 8 (test_madrugada_at_2330): hora 23:30 retorna `("MADRUGADA", msg)`
    - Test 9 (test_every_hour_has_status): parametrize 24 horas — todas retornam status != "UNKNOWN"
    - Test 10 (PT-BR rule): nenhum msg contem `"—"` nem `" — "` (travessao Unicode)
    - Edge: hora 6:00 boundary entre MADRUGADA e PRE_JANELA — 6:00 sai de MADRUGADA, entra PRE_JANELA (start inclusive, end exclusive)
    - Edge: hora 8:00 boundary entre PRE_JANELA e JANELA_IDEAL — 8:00 entra JANELA_IDEAL
  </behavior>
  <action>
    Cria `app/analyst/window.py` seguindo Pattern B do 02A-RESEARCH.md linha 620:

    Estrutura:
    1. Docstring pt-BR (linha 1, multiline): `"""Window status detection — porta tabela horaria do agente v0 (RZON-03 + D-2a Discretion). Pitfall 1: cross-midnight resolvido com OR logic."""`
    2. `from __future__ import annotations`
    3. Imports: `from datetime import datetime`, `from typing import NamedTuple`
    4. Classe `WindowEntry(NamedTuple)` com campos: `start_h: int`, `start_m: int`, `end_h: int`, `end_m: int`, `status: str`, `message: str`
    5. Constante module-level `WINDOW_TABLE: tuple[WindowEntry, ...]` com 7 entradas (porta DIRETA de linkedin-content-manager.md:84-95):
       - `WindowEntry(6, 0, 8, 0, "PRE_JANELA", "A janela ideal abre as 8h. Quer preparar o post agora pra publicar daqui a pouco?")`
       - `WindowEntry(8, 0, 10, 0, "JANELA_IDEAL", "Estamos na janela ideal! Bom momento pra postar.")`
       - `WindowEntry(10, 0, 12, 0, "JANELA_ACEITAVEL", "A janela ideal ja passou, mas ainda e um bom horario.")`
       - `WindowEntry(12, 0, 14, 0, "SECUNDARIA", "Nao e o melhor horario, mas funciona pra segunda/sexta.")`
       - `WindowEntry(14, 0, 18, 0, "JANELA_FECHADA", "A janela de hoje ja fechou. Vamos preparar pra [proximo dia ideal]?")`
       - `WindowEntry(18, 0, 23, 0, "NOITE", "Hoje nao rola mais. Vamos preparar pra [proximo dia ideal]?")`
       - `WindowEntry(23, 0, 6, 0, "MADRUGADA", "Vamos planejar pra [proximo dia ideal na janela das 8h-10h]?")`
    6. Helper privado `_to_minutes(h: int, m: int) -> int` retorna `h * 60 + m`
    7. Funcao publica `status_for(now: datetime) -> tuple[str, str]`:
       - Docstring: `"""Pure function: datetime -> (status, message). Caller passes tz-aware now (America/Sao_Paulo). Pitfall 1: cross-midnight handled with OR logic when end <= start."""`
       - Calcula `now_min = _to_minutes(now.hour, now.minute)`
       - Itera WINDOW_TABLE; para cada entry:
         - `start = _to_minutes(entry.start_h, entry.start_m)`
         - `end = _to_minutes(entry.end_h, entry.end_m)`
         - Se `start <= end`: match condition `start <= now_min < end`
         - Se `start > end` (cross-midnight, ex: 23h..06h): match condition `now_min >= start OR now_min < end`
         - Se match, retorna `(entry.status, entry.message)`
       - Fallback final (nunca deveria executar): `return ("UNKNOWN", "Horario sem janela definida")`

    Regras CLAUDE.md a respeitar:
    - PT-BR sem travessao (`—`). Usar `-` ASCII se precisar de dash inline.
    - Sem print() — modulo pure, sem logging neste arquivo.

    Boundary D-04: zero import de playwright, zero import de DB.
  </action>
  <verify>
    <automated>python -m pytest tests/analyst/test_window.py -x -q</automated>
  </verify>
  <acceptance_criteria>
    - File `app/analyst/window.py` existe
    - Modulo importavel: `python -c "from app.analyst.window import WINDOW_TABLE, status_for, WindowEntry; print(len(WINDOW_TABLE))"` imprime "7"
    - `python -c "from datetime import datetime; from zoneinfo import ZoneInfo; from app.analyst.window import status_for; print(status_for(datetime(2026,5,15,2,0,tzinfo=ZoneInfo('America/Sao_Paulo'))))"` retorna tupla comecando com "MADRUGADA" (Pitfall 1 explicito)
    - `python -c "from app.analyst.window import status_for, WINDOW_TABLE; from datetime import datetime, timezone; assert all(status_for(datetime(2026,5,15,h,0,tzinfo=timezone.utc))[0] != 'UNKNOWN' for h in range(24)); print('OK')"` imprime "OK"
    - PT-BR rule: `grep -F '—' app/analyst/window.py | wc -l` retorna `0` (zero travessoes Unicode)
    - `pytest tests/analyst/test_window.py -x -q` retorna exit 0 com TODOS os tests stub (~10) PASSED
    - Zero imports de `playwright`, `app.repo`, `app.scrapers` neste arquivo (D-04 boundary)
    - `WINDOW_TABLE` e tuple (immutable), nao list
    - `WindowEntry` e NamedTuple (immutable + type-safe)
  </acceptance_criteria>
  <done>
    Stubs de test_window.py (Plan 02a-01) viram PASSED. Modulo pronto pra consumo por Wave 2 Plan 04 (report.py importa `status_for` pra preencher `window_status` + `window_message` no SituacaoReport).
  </done>
</task>

<task type="auto" tdd="true">
  <name>Task 2: app/analyst/stopwords_pt.py — PT_BR_STOPWORDS frozenset (Pitfall 10)</name>
  <files>app/analyst/stopwords_pt.py</files>
  <read_first>
    - app/repo.py linhas 16-17 (VALID_DRAFT_STATUSES + VALID_MEDIA_TYPES — frozenset constant precedent)
    - .planning/phases/02A-estado-situacional-analyst/02A-RESEARCH.md (Pitfall 10 linhas 485-489 — LinkedIn-domain stopwords)
    - .planning/phases/02A-estado-situacional-analyst/02A-PATTERNS.md (stopwords_pt.py secao — exact shape)
    - tests/analyst/test_themes.py (test_stopwords_includes_linkedin_jargon + test_stopwords_pt_is_frozenset definem contrato)
  </read_first>
  <behavior>
    - Test 1 (test_stopwords_pt_is_frozenset): `isinstance(PT_BR_STOPWORDS, frozenset)` True
    - Test 2 (test_stopwords_includes_linkedin_jargon): {"obrigado", "linkedin", "parabens", "post", "gente"} subset of PT_BR_STOPWORDS
    - Test 3 (filtering test indireto via themes.py): "a", "o", "de", "que", "e" em PT_BR_STOPWORDS
    - Membership lookup O(1): `"a" in PT_BR_STOPWORDS` retorna True instantaneo
    - Todos os tokens lowercase ASCII (post-unidecode) — ZERO acentos no conjunto
    - Tamanho aproximado ~150 palavras (range 100..200)
  </behavior>
  <action>
    Cria `app/analyst/stopwords_pt.py` exatamente como app/repo.py linhas 16-17 mas com conteudo expandido:

    Estrutura:
    1. Docstring pt-BR (multiline): `"""Stopwords pt-BR + LinkedIn-domain jargon (Pitfall 10). Lista ~150 palavras lowercase ASCII (post-unidecode). Base: gist.github.com/alopes/5358189 community-vetted. Augmented com termos comuns de LinkedIn pt-BR pra audience_themes (D-2a-06)."""`
    2. `from __future__ import annotations`
    3. `PT_BR_STOPWORDS: frozenset[str] = frozenset({...})` — frozenset literal multi-linha com:

    Bloco A — pt-BR padrao (~120 palavras, comment `# Pt-BR padrao (alopes/5358189)`):
    - artigos: a, o, as, os, um, uma, uns, umas
    - preposicoes: de, do, da, dos, das, em, no, na, nos, nas, para, por, com, sem, sob, sobre, ate, ante, apos, contra, desde, entre, perante, segundo, mediante, durante
    - conjuncoes: e, ou, mas, nem, porem, todavia, contudo, entretanto, porque, pois, portanto, logo, ja, que, se, quando, enquanto, embora, conforme, caso
    - pronomes: eu, tu, ele, ela, nos, vos, eles, elas, voce, voces, meu, minha, teu, tua, seu, sua, nosso, nossa, esse, essa, este, esta, isso, isto, aquele, aquela, aquilo, me, te, lhe, lhes, mim, ti
    - verbos auxiliares comuns: e (ser/estar 3p), foi, ser, sera, sao, esta, estao, estava, estavam, ter, tem, tinha, tinham, ha, havia, vai, vao, fazer
    - adverbios: nao, sim, ja, ainda, sempre, nunca, talvez, aqui, ali, la, agora, hoje, ontem, amanha, depois, antes, muito, pouco, mais, menos, tanto, bem, mal, so, tambem
    - palavras genericas: coisa, pessoa, gente (tambem em LinkedIn block), tudo, nada, algo, alguem, ninguem, todos, todas, qualquer, cada, varios

    Bloco B — LinkedIn-domain jargon (Pitfall 10, comment `# LinkedIn-domain jargon (Pitfall 10)`):
    - linkedin, post, posts, postagem, postar, publicar
    - rede, conexao, conexoes, conectar, networking
    - obrigado, obrigada, valeu, parabens, congrats
    - compartilhar, curtir, comentar, gostar
    - pessoal, gente, galera, gurizada, povo
    - artigo, conteudo

    4. Comment de manutencao no fim: `# Para tunar: rode `python -m app.analyst` em data real e observe audience_themes — palavras genericas no top-K viram candidatas a stopword.`

    Boundary D-04: zero imports alem de `__future__`.
  </action>
  <verify>
    <automated>python -c "from app.analyst.stopwords_pt import PT_BR_STOPWORDS; assert isinstance(PT_BR_STOPWORDS, frozenset); assert len(PT_BR_STOPWORDS) >= 100; assert {'a','o','de','que','e','linkedin','obrigado','parabens','post','gente'}.issubset(PT_BR_STOPWORDS); print('OK', len(PT_BR_STOPWORDS))"</automated>
  </verify>
  <acceptance_criteria>
    - File `app/analyst/stopwords_pt.py` existe
    - `PT_BR_STOPWORDS` e `frozenset[str]` (verify command checks `isinstance(..., frozenset)`)
    - `len(PT_BR_STOPWORDS) >= 100` E `<= 200` (faixa ~150)
    - LinkedIn-domain stopwords presentes (Pitfall 10): `{"linkedin", "obrigado", "parabens", "post", "gente", "pessoal"}` ⊆ PT_BR_STOPWORDS
    - Pt-BR padrao presentes: `{"a", "o", "de", "que", "e", "nao", "ser"}` ⊆ PT_BR_STOPWORDS
    - Todos os tokens lowercase ASCII (sem acentos): `python -c "from app.analyst.stopwords_pt import PT_BR_STOPWORDS; assert all(s == s.lower() and s.isascii() for s in PT_BR_STOPWORDS); print('OK')"` imprime "OK"
    - Modulo nao importa nada alem de `__future__`
  </acceptance_criteria>
  <done>
    Frozenset constante pronto pra themes.py. test_themes.py::test_stopwords_pt_is_frozenset e test_stopwords_includes_linkedin_jargon viram PASSED.
  </done>
</task>

<task type="auto" tdd="true">
  <name>Task 3: app/analyst/themes.py — tokenize + count_audience_themes (D-2a-06)</name>
  <files>app/analyst/themes.py</files>
  <read_first>
    - .planning/phases/02A-estado-situacional-analyst/02A-RESEARCH.md (Pattern C linhas 673-697 — implementacao canonica)
    - .planning/phases/02A-estado-situacional-analyst/02A-CONTEXT.md (D-2a-06 pipeline em 6 passos)
    - .planning/phases/02A-estado-situacional-analyst/02A-PATTERNS.md (themes.py secao — module-level regex constant)
    - app/loaders/activity.py linha 20-21 (module-level constant pattern `MAX_TEXT_LENGTH = 6000`)
    - app/analyst/stopwords_pt.py (criado em Task 2 — import PT_BR_STOPWORDS)
    - tests/analyst/test_themes.py (criado em Plan 02a-01 — define contrato)
  </read_first>
  <behavior>
    - Test 1 (test_tokenize_lowercases_and_normalizes_accents): `tokenize("Automação É legal")` retorna `["automacao", "legal"]` (E uma letra so → filtrada; Automação → automacao sem cedilha)
    - Test 2 (test_count_filters_pt_br_stopwords): comentarios `["a casa e grande", "o cachorro e bonito"]` → result NAO inclui "a", "o", "e"
    - Test 3 (test_count_filters_linkedin_domain_stopwords): `["obrigado pelo post", "parabens linkedin gente"]` → result NAO inclui "obrigado", "parabens", "linkedin", "post", "gente"
    - Test 4 (test_top_k_returns_at_most_k): top_k=5 → `len(result) <= 5`
    - Test 5 (test_count_sorts_desc_by_count): palavra X 3x, palavra Y 1x → `result[0]['word'] == "X"`, `result[0]['count'] == 3`
    - Test 6: cada item retornado e `{"word": str, "count": int}` (shape exato D-2a-06)
    - Edge: input vazio `[]` retorna `[]` (sem crash)
    - Edge: tokenize de string vazia retorna `[]`
  </behavior>
  <action>
    Cria `app/analyst/themes.py` seguindo Pattern C linha 673:

    Estrutura:
    1. Docstring pt-BR (multiline): `"""Audience themes extraction (D-2a-06 + Pitfall 10). Tokenize comments dos ultimos 30d -> Counter top-K. Sem LLM em v1; calibracao LLM-based fica deferida pra P6."""`
    2. `from __future__ import annotations`
    3. Imports:
       ```
       import re
       from collections import Counter
       from typing import Iterable

       from unidecode import unidecode

       from app.analyst.stopwords_pt import PT_BR_STOPWORDS
       ```
    4. Constante module-level (precedente app/loaders/activity.py:20 `MAX_TEXT_LENGTH = 6000`):
       `_TOKEN_RE: re.Pattern[str] = re.compile(r"[a-z]{3,}")` (lowercase apos normalizacao; >=3 chars exclui ruido como "e", "o", "ou" — ja capturados pelas stopwords mas defesa adicional)
       Comentario inline: `# Apos unidecode+lower, tokens sao ASCII lowercase. Min len 3 evita ruido (a, e, o, ou ja em stopwords mas defesa em profundidade).`
    5. Funcao `tokenize(text: str) -> list[str]`:
       - Docstring: `"""lowercase + unidecode + extract alpha tokens (len>=3). Pure function."""`
       - Implementacao: `normalized = unidecode(text.lower())` -> `return _TOKEN_RE.findall(normalized)`
    6. Funcao `count_audience_themes(comment_texts: Iterable[str], top_k: int = 10) -> list[dict]`:
       - Docstring: `"""Returns [{'word': str, 'count': int}] sorted by count desc, length <= top_k. Filtra PT_BR_STOPWORDS (pt-BR padrao + Pitfall 10 LinkedIn-domain)."""`
       - Implementacao:
         ```
         all_tokens: list[str] = []
         for text in comment_texts:
             all_tokens.extend(t for t in tokenize(text) if t not in PT_BR_STOPWORDS)
         counted = Counter(all_tokens).most_common(top_k)
         return [{"word": w, "count": c} for w, c in counted]
         ```

    Boundary D-04: zero imports de playwright, app.repo, app.scrapers, sqlite3.
    Tudo pure-function — testavel sem fixture DB.
  </action>
  <verify>
    <automated>python -m pytest tests/analyst/test_themes.py -x -q</automated>
  </verify>
  <acceptance_criteria>
    - File `app/analyst/themes.py` existe
    - Modulo importavel: `python -c "from app.analyst.themes import tokenize, count_audience_themes; print('OK')"` imprime "OK"
    - Tokenize normaliza accents: `python -c "from app.analyst.themes import tokenize; assert tokenize('Automação') == ['automacao']; print('OK')"` imprime "OK"
    - Tokenize filtra short tokens: `python -c "from app.analyst.themes import tokenize; assert 'e' not in tokenize('automatizar e simplificar'); print('OK')"` imprime "OK"
    - count_audience_themes shape: `python -c "from app.analyst.themes import count_audience_themes; r = count_audience_themes(['dashboard automacao', 'dashboard sql', 'dashboard kpi']); assert r[0] == {'word': 'dashboard', 'count': 3}; print('OK')"` imprime "OK"
    - Filtra stopwords pt-BR + LinkedIn: `python -c "from app.analyst.themes import count_audience_themes; r = count_audience_themes(['a casa', 'o cachorro', 'obrigado parabens linkedin gente']); words = {item['word'] for item in r}; assert words.isdisjoint({'a', 'o', 'obrigado', 'parabens', 'linkedin', 'gente'}); print('OK')"` imprime "OK"
    - Edge empty: `python -c "from app.analyst.themes import count_audience_themes; assert count_audience_themes([]) == []; print('OK')"` imprime "OK"
    - top_k respeitado: `python -c "from app.analyst.themes import count_audience_themes; r = count_audience_themes(['casa carro avenida prato livro'], top_k=3); assert len(r) <= 3; print('OK')"` imprime "OK"
    - `pytest tests/analyst/test_themes.py -x -q` retorna exit 0 com TODOS tests PASSED
    - Zero imports de `playwright`, `app.repo`, `app.scrapers`, `sqlite3` (D-04 boundary)
    - `_TOKEN_RE` e module-level constant (compilado uma vez) — verify `grep '_TOKEN_RE = re.compile' app/analyst/themes.py` retorna 1 match
  </acceptance_criteria>
  <done>
    Stubs de test_themes.py viram PASSED. count_audience_themes pronto pra ser chamado por Wave 2 Plan 04 (report.py importa pra preencher `audience_themes` no SituacaoReport).
  </done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

Plan 02 e PURE COMPUTATION — sem trust boundary novo. Recebe `datetime` ou strings, retorna estruturas Python. Sem I/O.

## STRIDE Threat Register

| Threat ID | Category | Component | Disposition | Mitigation Plan |
|-----------|----------|-----------|-------------|-----------------|
| T-2a-03 | DoS | themes.count_audience_themes recebe input grande | mitigate | Caller (report.py) ja limita a 30d de comments + P1 enforce `MAX_TEXT_LENGTH = 6000` por comment (T-06 herdado). Tokenize regex bounded por input size; `_TOKEN_RE` compilado uma vez. Sem backtracking patologico (caracter class simples) |
| T-2a-04 | Information Disclosure | window.py mensagens contem placeholders `[proximo dia ideal]` | accept | Conteudo dos messages e literal markdown do agente v0; sem dados sensiveis. Strategist P2b consome e renderiza |
</threat_model>

<verification>
1. `python -m pytest tests/analyst/test_window.py -x -q` -> all stubs PASSED (~10 tests)
2. `python -m pytest tests/analyst/test_themes.py -x -q` -> all stubs PASSED (~7 tests)
3. `python -c "from app.analyst.stopwords_pt import PT_BR_STOPWORDS; assert isinstance(PT_BR_STOPWORDS, frozenset); print(len(PT_BR_STOPWORDS))"` -> imprime numero entre 100 e 200
4. D-04 boundary: `grep -E '(import playwright|from playwright|from app.repo|import sqlite3)' app/analyst/window.py app/analyst/themes.py app/analyst/stopwords_pt.py` retorna ZERO matches
5. PT-BR rule: `grep -F '—' app/analyst/window.py` retorna ZERO matches (sem travessao)
6. Full suite zero regressao: `python -m pytest -m "not live" -x -q` -> green (P1 tests ainda passando)
</verification>

<success_criteria>
- [ ] `app/analyst/window.py` existe com WINDOW_TABLE (7 entries) + status_for (cross-midnight handled)
- [ ] `app/analyst/themes.py` existe com tokenize + count_audience_themes (filtra stopwords)
- [ ] `app/analyst/stopwords_pt.py` existe com PT_BR_STOPWORDS frozenset (~150 palavras, inclui LinkedIn-domain)
- [ ] RZON-03 verificada: pytest tests/analyst/test_window.py -x -q green
- [ ] D-2a-06 verificada: pytest tests/analyst/test_themes.py -x -q green
- [ ] Pitfall 1 (cross-midnight) testado explicitamente: test_madrugada_at_0200 PASSED
- [ ] Pitfall 10 (LinkedIn stopwords) testado explicitamente: test_count_filters_linkedin_domain_stopwords PASSED
- [ ] D-04 boundary: zero imports de playwright/sqlite3 nos 3 modulos
- [ ] PT-BR rule: zero travessoes (`—`) em window.py messages
- [ ] Suite full sem regressao: pytest -m "not live" -x -q green
- [ ] Paralelizavel com Plan 02a-03 (zero overlap de `files_modified`)
</success_criteria>

<output>
After completion, create `.planning/phases/02A-estado-situacional-analyst/02a-02-SUMMARY.md`. Inclui:
- requirements-completed: [RZON-03]
- patterns-established: [pure-function-window-status, cross-midnight-OR-logic, module-level-regex-constant, frozenset-stopwords-pt-br]
- key-decisions:
  * "WINDOW_TABLE em tuple[WindowEntry, ...] em vez de YAML configuravel (deferred ja decidido em CONTEXT)"
  * "status_for aceita `now` como parametro (nunca datetime.now() interno) — testavel sem mock"
  * "PT_BR_STOPWORDS combinado em 1 arquivo (sem split entre pt-BR e LinkedIn-domain) — single source of truth"
</output>
