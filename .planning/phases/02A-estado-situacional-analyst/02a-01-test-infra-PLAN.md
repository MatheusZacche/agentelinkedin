---
phase: 02a
plan: 01
type: execute
wave: 0
depends_on: []
files_modified:
  - tests/analyst/__init__.py
  - tests/analyst/conftest.py
  - tests/analyst/test_window.py
  - tests/analyst/test_pillars.py
  - tests/analyst/test_themes.py
  - tests/analyst/test_refusal.py
  - tests/analyst/test_report.py
  - tests/analyst/test_analyst_e2e.py
  - tests/fixtures/pilares_sample.yaml
  - references/pilares.yaml
  - app/analyst/__init__.py
autonomous: true
requirements: []  # Wave 0 scaffolding — RZON-01..05 sao claimed pelos plans 02-05 que implementam
tags: [analyst, test-infra, wave-0, yaml-config, package-marker]

must_haves:
  truths:
    - "pytest descobre todos os arquivos test_*.py em tests/analyst/ sem erro de import"
    - "Cada teste stub falha com xfail/skip marker (nao com NameError ou ImportError) ate impl chegar"
    - "references/pilares.yaml carrega via yaml.safe_load com 4 pilares (automacao/bi_dados/carreira/tendencias) e percentuais 40/30/20/10"
    - "tests/fixtures/pilares_sample.yaml tem keywords previsiveis pra asserts estaveis (incluindo cases pra tie-break e accented match)"
    - "app/analyst/__init__.py existe como package marker vazio (precedente: app/loaders/__init__.py)"
  artifacts:
    - path: "app/analyst/__init__.py"
      provides: "Python package marker para app.analyst (espelha app/loaders/__init__.py)"
      max_lines: 3
    - path: "tests/analyst/__init__.py"
      provides: "Python package marker para tests.analyst"
      max_lines: 3
    - path: "tests/analyst/conftest.py"
      provides: "populated_db fixture (fresh_db + 5 posts seeded) + canonical_pilares_yaml path constant"
      min_lines: 30
    - path: "tests/analyst/test_window.py"
      provides: "Stubs xfail/skip para RZON-03 cobrindo: every-hour-has-status, cross-midnight 02:00, boundary edges, JANELA_IDEAL pet, JANELA_FECHADA pet"
      min_lines: 40
    - path: "tests/analyst/test_pillars.py"
      provides: "Stubs xfail/skip para D-2a-01 (tie-break), D-2a-02 (backfill preserva), Pitfall 6 (accented match)"
      min_lines: 30
    - path: "tests/analyst/test_themes.py"
      provides: "Stubs xfail/skip para D-2a-06 (stopwords filter), Pitfall 10 (linkedin-domain words excluded)"
      min_lines: 20
    - path: "tests/analyst/test_refusal.py"
      provides: "Stubs xfail/skip para RZON-04 (db_empty + db_stale com timedelta 8 dias)"
      min_lines: 30
    - path: "tests/analyst/test_report.py"
      provides: "Stubs xfail/skip para RZON-02 (schema), RZON-05 (top-K exclui unknown), Pitfall 2 (zero-posts-30d safe), frozen-immutable contract"
      min_lines: 40
    - path: "tests/analyst/test_analyst_e2e.py"
      provides: "Stub xfail/skip para RZON-01 (E2E: main(argv) -> exit 0 + situacao.json existe)"
      min_lines: 15
    - path: "tests/fixtures/pilares_sample.yaml"
      provides: "Fixture YAML com 4 pilares e keywords estaveis pra asserts (ex: automacao tem 'python n8n airflow', bi_dados tem 'power bi sql dashboard', etc)"
      min_lines: 20
    - path: "references/pilares.yaml"
      provides: "Production YAML config carregado por app/analyst/pillars.py (D-2a-03). Keywords seedadas de linkedin-content-manager/references/perfil.md secao Pilares de Conteudo"
      min_lines: 25
  key_links:
    - from: "tests/analyst/conftest.py"
      to: "tests/conftest.py"
      via: "reuse fresh_db fixture (global) + extend com populated_db"
      pattern: "from .*fresh_db.*import|fresh_db: Path"
    - from: "tests/analyst/test_*.py"
      to: "app/analyst/__init__.py"
      via: "imports de stubs (xfail/skip referenciam app.analyst.window etc nao implementados ainda)"
      pattern: "from app.analyst"
    - from: "references/pilares.yaml"
      to: "linkedin-content-manager/references/perfil.md"
      via: "keywords semeadas da secao 'Pilares de Conteudo' (4 pilares, percentuais 40/30/20/10)"
      pattern: "ideal_percent: (40|30|20|10)"
---

<objective>
Wave 0 do Phase 2a: criar todo o esqueleto de teste (8 arquivos), fixture YAML pra testes, YAML de producao em references/, e package marker do analyst. Sem implementacao de logica — so stubs xfail/skip que cobrem as 5 requirements (RZON-01..05) + os pitfalls do 02A-RESEARCH.md.

Purpose: Estabelece o gate Nyquist do phase. Apos esta plan rodar, `python -m pytest --collect-only tests/analyst -q` deve descobrir todos os tests stub sem ImportError. Cada plan subsequente (02, 03, 04, 05) so precisa trocar `xfail` por `pass` ao implementar.

Output: 11 arquivos novos. 0 modificacoes em arquivos existentes (zero risco de regressao P1).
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
@.planning/phases/02A-estado-situacional-analyst/02A-VALIDATION.md
@.planning/phases/01-coleta-funcional/01-01-SUMMARY.md
@app/loaders/__init__.py
@tests/conftest.py
@tests/__init__.py
@tests/fixtures/activity_sample.json
@pyproject.toml
@linkedin-content-manager/references/perfil.md

<interfaces>
Wave 0 stubs referenciam (intencionalmente nao existentes ainda) modulos que Waves 1-3 implementarao:

- `app.analyst.window.status_for(now: datetime) -> tuple[str, str]` (Wave 1, Plan 02)
- `app.analyst.themes.count_audience_themes(comment_texts: Iterable[str], top_k: int = 10) -> list[dict]` (Wave 1, Plan 02)
- `app.analyst.themes.tokenize(text: str) -> list[str]` (Wave 1, Plan 02)
- `app.analyst.stopwords_pt.PT_BR_STOPWORDS: frozenset[str]` (Wave 1, Plan 02)
- `app.analyst.pillars.load_pilares(yaml_path: Path) -> dict[str, dict]` (Wave 1, Plan 03)
- `app.analyst.pillars.classify_text(text: str, pilares: dict) -> str` (Wave 1, Plan 03)
- `app.analyst.pillars.backfill_themes(conn, pilares: dict) -> int` (Wave 1, Plan 03)
- `app.analyst.refusal.check_db_state(db_path: Path) -> tuple[str, dict]` (Wave 1, Plan 03)
- `app.analyst.report.SituacaoReport` frozen dataclass (Wave 2, Plan 04)
- `app.analyst.report.build(db_path, pilares_path, now, *, top_k) -> SituacaoReport` (Wave 2, Plan 04)
- `app.analyst.__main__.main(argv: list[str] | None = None) -> int` (Wave 3, Plan 05)

Stubs DEVEM usar `pytest.importorskip("app.analyst.<modulo>")` ou `@pytest.mark.xfail(reason="impl pending plan 02a-NN", strict=False)` para NAO quebrar collect-only quando o modulo ainda nao existe.

Project precedent (use directly):
- `tests/conftest.py:fresh_db` (fixture) — already global
- `tests/test_view_post_engagement.py` (DB-backed test pattern)
- `tests/test_atomic_write.py` (pure-helper test pattern)
- `app/loaders/__init__.py` (empty package marker shape)
</interfaces>
</context>

<tasks>

<task type="auto">
  <name>Task 1: Package markers + YAML configs (production + test fixture)</name>
  <files>app/analyst/__init__.py, tests/analyst/__init__.py, tests/analyst/conftest.py, tests/fixtures/pilares_sample.yaml, references/pilares.yaml</files>
  <read_first>
    - app/loaders/__init__.py (analogo direto do package marker)
    - tests/__init__.py (analogo direto)
    - tests/conftest.py (fresh_db fixture — sera reusada)
    - tests/fixtures/activity_sample.json (precedente de fixture file naming)
    - linkedin-content-manager/references/perfil.md (fonte de keywords + percentuais)
    - .planning/phases/02A-estado-situacional-analyst/02A-CONTEXT.md (D-2a-03 shape do YAML)
    - .planning/phases/02A-estado-situacional-analyst/02A-RESEARCH.md (secao "Code Examples > Pattern A" linhas 565-617 — formato exato do dict pos-load)
  </read_first>
  <action>
    Cria 5 arquivos em ordem:

    1. `app/analyst/__init__.py` — arquivo vazio (precedente: app/loaders/__init__.py 1-line empty). Sem re-exports.

    2. `tests/analyst/__init__.py` — arquivo vazio (precedente: tests/__init__.py).

    3. `tests/analyst/conftest.py` — modulo com:
       - Docstring pt-BR: "Fixtures locais do analyst. Estende fresh_db (tests/conftest.py) com populated_db pre-seedado."
       - `from __future__ import annotations` (convencao P1)
       - Imports: `import sqlite3`, `from datetime import datetime, timezone, timedelta`, `from pathlib import Path`, `import pytest`
       - Constante module-level: `CANONICAL_PILARES_FIXTURE = Path("tests/fixtures/pilares_sample.yaml")`
       - Fixture `populated_db(fresh_db: Path) -> Path`: insere 5 posts em `fresh_db` com:
         * post 1: text contem "Python e n8n automatizam" -> classifica em automacao
         * post 2: text contem "Power BI dashboard SQL" -> classifica em bi_dados
         * post 3: text contem "transicao de carreira em dados" -> classifica em carreira
         * post 4: text contem "IA e tendencia de mercado" -> classifica em tendencias
         * post 5: text contem "post generico sem keywords" -> classifica em unknown
         * Todos com `scraped_at = datetime.now(timezone.utc).isoformat()` (DB fresh = nao stale)
         * `posted_at` espacado nos ultimos 20 dias (todos dentro de 30d)
       - Cada post via SQL INSERT direto (NAO via repo, conftest mantem-se sem dep de repo signatures)
       - Tambem insere 1 snapshot `post_metrics` por post (reactions=10..50 crescente pra top-K ordering ser previsivel)
       - Tambem insere 2 comments por post em `comments_received` com textos contendo `["dashboard", "automacao", "obrigado", "parabens"]` pra exercitar D-2a-06 + Pitfall 10
       - Commit + close, retorna `fresh_db` (path).

    4. `tests/fixtures/pilares_sample.yaml` — YAML pra testes com 4 pilares e keywords MINIMAS e estaveis (NAO copiar de producao — testes devem ter shape previsivel):
       ```yaml
       pilares:
         automacao:
           ideal_percent: 40
           keywords: [python, n8n, airflow, automatizam, automacao]
         bi_dados:
           ideal_percent: 30
           keywords: [power bi, sql, dashboard, kpi, dados]
         carreira:
           ideal_percent: 20
           keywords: [carreira, transicao, profissional, aprendizado]
         tendencias:
           ideal_percent: 10
           keywords: [ia, tendencia, mercado, ferramenta]
       ```

    5. `references/pilares.yaml` — YAML de PRODUCAO derivado de linkedin-content-manager/references/perfil.md secao "Pilares de Conteudo". Mesmos 4 pilares com percentuais 40/30/20/10 (D-2a-03). Keywords expandidas a partir do perfil:
       - automacao (40%): keywords inclui [python, n8n, airflow, automacao, automatizar, etl, script, pipeline, orquestracao]
       - bi_dados (30%): keywords inclui [power bi, sql, dashboard, kpi, dados, analytics, indicador, metrica]
       - carreira (20%): keywords inclui [carreira, transicao, profissional, aprendizado, junior, senior, bastidor, estagio]
       - tendencias (10%): keywords inclui [ia, inteligencia artificial, mercado, ferramenta, tendencia]
       - Header comment pt-BR sem travessao: "# Keywords por pilar (D-2a-03). Match insensitive a case + acentos (unidecode)."

    Boundary: NENHUM destes arquivos importa `app.analyst.window/pillars/themes/etc` ainda — esses modulos serao criados em Waves 1-3.
  </action>
  <verify>
    <automated>python -c "import yaml; r = yaml.safe_load(open('references/pilares.yaml', encoding='utf-8').read()); assert 'pilares' in r; assert set(r['pilares'].keys()) == {'automacao','bi_dados','carreira','tendencias'}; assert r['pilares']['automacao']['ideal_percent'] == 40; assert r['pilares']['bi_dados']['ideal_percent'] == 30; assert r['pilares']['carreira']['ideal_percent'] == 20; assert r['pilares']['tendencias']['ideal_percent'] == 10; print('OK')"</automated>
  </verify>
  <acceptance_criteria>
    - File `app/analyst/__init__.py` existe e e <=3 linhas (vazio ou apenas docstring uma linha)
    - File `tests/analyst/__init__.py` existe e e <=3 linhas
    - File `references/pilares.yaml` carrega via `yaml.safe_load` sem excecao e retorna dict com chave `pilares` contendo exatamente os 4 nomes: `automacao`, `bi_dados`, `carreira`, `tendencias`
    - `r['pilares']['automacao']['ideal_percent'] == 40`, `bi_dados == 30`, `carreira == 20`, `tendencias == 10` (totalizam 100%)
    - Cada pilar tem chave `keywords` que e `list` com >=5 strings
    - File `tests/fixtures/pilares_sample.yaml` carrega via `yaml.safe_load` com mesmo shape (4 pilares + ideal_percent + keywords list)
    - File `tests/analyst/conftest.py` define fixture `populated_db` com decorator `@pytest.fixture`
    - `populated_db` insere exatamente 5 posts (verificavel por `SELECT COUNT(*) FROM posts`)
    - `populated_db` insere >=10 comments (5 posts × 2 comments = 10) — verificavel por `SELECT COUNT(*) FROM comments_received`
    - `populated_db` insere 1 snapshot post_metrics por post (5 total) — verificavel por `SELECT COUNT(*) FROM post_metrics`
    - Todos os posts tem `scraped_at` <=1 minuto de `datetime.now(timezone.utc)` (DB nao-stale)
    - PT-BR sem travessao em comentarios YAML e docstrings (grep `python -c "import re; t=open('references/pilares.yaml',encoding='utf-8').read(); assert '—' not in t and ' — ' not in t"`)
  </acceptance_criteria>
  <done>
    Comando de verify acima retorna "OK" sem erro. `python -m pytest --collect-only tests/analyst -q` retorna exit 0 (os arquivos test_*.py nao existem ainda; collect-only nao reclama de diretorio sem testes). YAML configs prontos para Wave 1.
  </done>
</task>

<task type="auto">
  <name>Task 2: Test stubs para window, pillars, themes, refusal (4 arquivos)</name>
  <files>tests/analyst/test_window.py, tests/analyst/test_pillars.py, tests/analyst/test_themes.py, tests/analyst/test_refusal.py</files>
  <read_first>
    - tests/test_view_post_engagement.py (precedente de DB-backed test com _insert_post helper)
    - tests/test_atomic_write.py (precedente de teste de pure helper)
    - tests/test_loader_activity.py (precedente de frozen-immutable test linhas 175-181)
    - tests/conftest.py (fixture fresh_db)
    - tests/analyst/conftest.py (criado em Task 1 — fixture populated_db + CANONICAL_PILARES_FIXTURE)
    - .planning/phases/02A-estado-situacional-analyst/02A-VALIDATION.md (tabela Per-Task Verification Map)
    - .planning/phases/02A-estado-situacional-analyst/02A-RESEARCH.md (Pitfalls 1, 5, 6, 8, 10)
  </read_first>
  <action>
    Cria 4 arquivos de teste. Cada teste:
    - Comeca com `from __future__ import annotations`
    - Docstring pt-BR cita decisoes/requirements cobertos
    - Usa `pytest.importorskip("app.analyst.<modulo>")` no topo OU `@pytest.mark.xfail(reason="impl pending in plan 02a-NN-..", strict=False)` em cada test fn
    - Importskip e PREFERIDO porque pytest pula limpo (sem ImportError); xfail e fallback se test precisa rodar a assercao mesmo sem modulo (raro neste plan)
    - Padrao AAA (Arrange/Act/Assert) com comentarios literais

    **A. `tests/analyst/test_window.py`** (RZON-03 + Pitfall 1):
    - Docstring: "Testes de app.analyst.window.status_for (RZON-03). Cobertura: cada faixa horaria do agente v0 + cross-midnight (Pitfall 1)."
    - Topo: `window = pytest.importorskip("app.analyst.window")`
    - Constante TZ_BR: `TZ_BR = ZoneInfo("America/Sao_Paulo")`
    - Tests (parametrize onde fizer sentido):
      * `test_pre_janela_at_0700_returns_pre_janela` — `status_for(datetime(2026,5,15,7,0,tzinfo=TZ_BR))` → `("PRE_JANELA", msg)`
      * `test_janela_ideal_at_0900_returns_janela_ideal` — hora 9 → `("JANELA_IDEAL", ...)`
      * `test_janela_aceitavel_at_1100` — hora 11 → `("JANELA_ACEITAVEL", ...)`
      * `test_secundaria_at_1300` — hora 13 → `("SECUNDARIA", ...)`
      * `test_janela_fechada_at_1500` — hora 15 → `("JANELA_FECHADA", ...)`
      * `test_noite_at_2000` — hora 20 → `("NOITE", ...)`
      * `test_madrugada_at_0200_cross_midnight` — hora 2 → `("MADRUGADA", ...)` (Pitfall 1 explicit cross-midnight)
      * `test_madrugada_at_2330_cross_midnight` — hora 23 min 30 → `("MADRUGADA", ...)`
      * `test_every_hour_has_status` — parametrize 24 horas, garante que `status_for` retorna tupla `(status, msg)` com status != "UNKNOWN" pra todas as 24 horas (cobertura 24h)
      * Assertion adicional: msg nao contem travessao Unicode (`"—" not in msg and " — " not in msg`) — verifica CLAUDE.md PT-BR rule

    **B. `tests/analyst/test_pillars.py`** (D-2a-01, D-2a-02, Pitfall 5, Pitfall 6):
    - Docstring: "Testes de app.analyst.pillars (D-2a-01 regex classify, D-2a-02 backfill preserva manual). Pitfalls 5 (tie-break) e 6 (accented match)."
    - Topo: `pillars_mod = pytest.importorskip("app.analyst.pillars")`
    - Helper local (top of file): `_insert_post(conn, post_id, text, theme=None)` — espelha test_view_post_engagement.py
    - Tests:
      * `test_load_pilares_returns_normalized_keywords(tmp_path)` — escreve YAML temp com keyword acentuada "automação", carrega via `load_pilares`, asserta que `result['automacao']['keywords']` contem "automacao" (post-unidecode lowercase)
      * `test_classify_text_matches_keyword(tmp_path)` — load `CANONICAL_PILARES_FIXTURE`, `classify_text("Python e n8n", pilares) == "automacao"`
      * `test_classify_text_no_match_returns_unknown` — `classify_text("texto generico sem palavras chave", pilares) == "unknown"`
      * `test_tie_returns_unknown` (Pitfall 5) — texto com exatamente 1 keyword de automacao E 1 de bi_dados ("python sql") → "unknown" (empate)
      * `test_classify_accented_text_matches_unaccented_keyword` (Pitfall 6) — `classify_text("Automação com Python", pilares)` → "automacao" mesmo com cedilha
      * `test_backfill_themes_updates_null_only(populated_db)` — populated_db tem 5 posts (3 com theme=NULL, 2 setados manualmente via UPDATE no setup do teste). Roda `backfill_themes`. Asserta:
        - Posts com theme!=NULL antes mantem o valor original
        - Posts com theme==NULL recebem classify_text(text, pilares)
      * `test_backfill_returns_count_of_updates(populated_db)` — `backfill_themes(conn, pilares)` retorna int = numero de posts atualizados (== 5 no caso fresh do populated_db)

    **C. `tests/analyst/test_themes.py`** (D-2a-06, Pitfall 10):
    - Docstring: "Testes de app.analyst.themes.count_audience_themes (D-2a-06). Pitfall 10: filtra LinkedIn-domain stopwords."
    - Topo: `themes = pytest.importorskip("app.analyst.themes")`; `stopwords = pytest.importorskip("app.analyst.stopwords_pt")`
    - Tests:
      * `test_tokenize_lowercases_and_normalizes_accents` — `tokenize("Automação É legal")` retorna ["automacao", "legal"] (sem "é" — 1 char filtrado, sem caps)
      * `test_count_filters_pt_br_stopwords` — input `["a casa é grande", "o cachorro é bonito"]` → top result NAO inclui "a", "o", "e"
      * `test_count_filters_linkedin_domain_stopwords` (Pitfall 10) — input `["obrigado pelo post", "parabens linkedin gente"]` → top result NAO inclui "obrigado", "parabens", "linkedin", "post", "gente"
      * `test_top_k_returns_at_most_k` — input com 20 palavras distintas, `count_audience_themes(texts, top_k=5)` retorna list de tamanho 5
      * `test_count_sorts_desc_by_count` — input com palavra X aparecendo 3x e Y 1x → result[0]['word'] == "X" e result[0]['count'] == 3
      * `test_stopwords_pt_is_frozenset` — `isinstance(stopwords.PT_BR_STOPWORDS, frozenset)` (matches `app/repo.py:VALID_DRAFT_STATUSES` shape)
      * `test_stopwords_includes_linkedin_jargon` (Pitfall 10) — asserta `"obrigado" in stopwords.PT_BR_STOPWORDS`, `"linkedin" in stopwords.PT_BR_STOPWORDS`, `"parabens" in stopwords.PT_BR_STOPWORDS`

    **D. `tests/analyst/test_refusal.py`** (RZON-04, Pitfall 8):
    - Docstring: "Testes de app.analyst.refusal.check_db_state (RZON-04). Two-tier: empty antes de stale (Pitfall 8)."
    - Topo: `refusal = pytest.importorskip("app.analyst.refusal")`
    - Tests:
      * `test_db_empty_returns_db_empty_state(fresh_db)` — fresh_db tem schema mas 0 posts. `check_db_state(fresh_db)` → `("db_empty", {"days_since_last_scrape": None})`
      * `test_db_with_fresh_posts_returns_ok(populated_db)` — `check_db_state(populated_db)` → `("ok", {"days_since_last_scrape": 0})` (populated_db setou scraped_at == now)
      * `test_db_stale_at_8_days_returns_db_stale(populated_db)` — UPDATE all posts SET scraped_at = (now - 8 days), depois `check_db_state` → `("db_stale", {"days_since_last_scrape": 8})`
      * `test_db_stale_at_7_days_returns_ok_boundary(populated_db)` — scraped_at = now - 7d → `("ok", ...)` (D-2a-04: ">7d" e o trigger, 7d exato passa)
      * `test_db_path_does_not_exist_raises(tmp_path)` — `check_db_state(tmp_path / "nonexistent.sqlite3")` → raises `FileNotFoundError` (precedente app/repo.py:_connect)

    Boundary: NENHUM teste importa `app.analyst.window/pillars/etc` no top-level (sempre via `importorskip` ou dentro da function body). Isso garante que collect-only roda mesmo sem implementacao.
  </action>
  <verify>
    <automated>python -m pytest --collect-only tests/analyst/test_window.py tests/analyst/test_pillars.py tests/analyst/test_themes.py tests/analyst/test_refusal.py -q 2>&1 | python -c "import sys; out = sys.stdin.read(); assert 'error' not in out.lower(); assert 'tests collected' in out or 'test' in out; print('OK')"</automated>
  </verify>
  <acceptance_criteria>
    - 4 arquivos criados nos paths exatos
    - Cada arquivo comeca com `from __future__ import annotations` (depois da docstring)
    - Cada arquivo usa `pytest.importorskip("app.analyst.<modulo>")` no module-level OU `@pytest.mark.xfail(strict=False)` em cada test
    - `python -m pytest --collect-only tests/analyst -q` retorna exit 0 (zero collect errors, mesmo sem `app.analyst.window/pillars/themes/refusal` implementados)
    - test_window.py contem >=8 functions test_* (uma por faixa horaria + cross-midnight + every_hour_has_status)
    - test_window.py tem assertion explicita `"—" not in msg` em pelo menos 1 test (PT-BR rule)
    - test_pillars.py contem function `test_tie_returns_unknown` (Pitfall 5 explicit)
    - test_pillars.py contem function `test_classify_accented_text_matches_unaccented_keyword` (Pitfall 6 explicit)
    - test_pillars.py contem function `test_backfill_themes_updates_null_only` (D-2a-02 explicit)
    - test_themes.py contem function `test_count_filters_linkedin_domain_stopwords` (Pitfall 10 explicit)
    - test_themes.py contem function `test_stopwords_pt_is_frozenset` (frozenset constant pattern)
    - test_refusal.py contem `test_db_empty_returns_db_empty_state` E `test_db_stale_at_8_days_returns_db_stale` (RZON-04 two-tier)
    - test_refusal.py contem `test_db_stale_at_7_days_returns_ok_boundary` (D-2a-04 ">7d" strict inequality)
    - Cada test usa fixture `fresh_db` ou `populated_db` apropriada
    - Padrao AAA com comentarios `# Arrange`, `# Act`, `# Assert` em pelo menos os tests DB-backed
  </acceptance_criteria>
  <done>
    pytest collect-only exit 0 sobre os 4 arquivos. Quando rodar `pytest tests/analyst/test_window.py -x`, tests serao SKIPPED (modulo nao existe) — comportamento esperado pre-Wave 1.
  </done>
</task>

<task type="auto">
  <name>Task 3: Test stubs para report + e2e (2 arquivos)</name>
  <files>tests/analyst/test_report.py, tests/analyst/test_analyst_e2e.py</files>
  <read_first>
    - tests/test_loader_activity.py (precedente integration test + frozen-immutable test linhas 175-181)
    - tests/analyst/conftest.py (criado em Task 1 — populated_db + CANONICAL_PILARES_FIXTURE)
    - .planning/phases/02A-estado-situacional-analyst/02A-CONTEXT.md (schema completo D-2a-07/08 secao "Schema completo de situacao.json")
    - .planning/phases/02A-estado-situacional-analyst/02A-RESEARCH.md (Pitfall 2 zero-posts-30d, Pitfall 7 timestamp collision)
    - app/loaders/activity.py linhas 24-36 (LoadReport frozen precedent)
  </read_first>
  <action>
    Cria 2 arquivos de teste.

    **A. `tests/analyst/test_report.py`** (RZON-02 schema, RZON-05 top-K, frozen contract, Pitfall 2):
    - Docstring: "Testes de app.analyst.report.SituacaoReport + build (RZON-02, RZON-05). Pitfall 2 (zero-posts-30d safe), frozen-immutable contract."
    - Topo: `report = pytest.importorskip("app.analyst.report")`
    - Constante module-level: `CANONICAL_PILARES = Path("tests/fixtures/pilares_sample.yaml")`
    - Import: `from datetime import datetime; from zoneinfo import ZoneInfo; TZ_BR = ZoneInfo("America/Sao_Paulo")`
    - Tests:
      * `test_situacao_report_is_frozen_immutable` — espelha test_loader_activity.py:175-181:
        ```python
        rep = report.SituacaoReport(status="ok", now="...", weekday="wednesday")  # default-construct
        with pytest.raises(dataclasses.FrozenInstanceError):
            rep.status = "refused"
        ```
      * `test_situacao_schema_has_all_required_fields(populated_db)` (RZON-02) — roda `report.build(populated_db, CANONICAL_PILARES, datetime(2026,5,15,9,0,tzinfo=TZ_BR), top_k=5)`. Asserta que `asdict(result)` contem TODAS as chaves:
        - `status`, `now`, `weekday`, `weekday_pt`, `window_status`, `window_message`
        - `days_since_last_scrape`, `last_post`, `days_since_last_post`
        - `pillar_distribution_30d`, `gaps`, `top_hooks_30d`, `audience_themes`, `top_k_posts`
      * `test_pillar_distribution_30d_has_all_four_pilares_plus_unknown(populated_db)` (D-2a-07) — asserta keys `{automacao, bi_dados, carreira, tendencias, unknown}` em `result.pillar_distribution_30d`
      * `test_pillar_distribution_30d_entries_have_count_percent_ideal_gap(populated_db)` (D-2a-07) — cada entry tem 4 chaves: `count`, `percent`, `ideal_percent`, `gap_percent`
      * `test_gaps_filters_only_negative_below_minus_5(populated_db)` (D-2a-07 + Discretion) — `result.gaps` so contem pilares com `gap_percent < -5`, ordenado por `abs(gap_percent)` desc, severity classificado: `-10 a -5` = medium, `<-10` = high
      * `test_top_k_excludes_unknown(populated_db)` (RZON-05) — todos os items em `result.top_k_posts` tem `pilar != "unknown"` e `pilar is not None`
      * `test_top_k_ordered_desc_by_engagement_rate(populated_db)` (RZON-05) — `engagement_rate` em order decrescente
      * `test_top_k_respects_K_parameter(populated_db)` — `report.build(..., top_k=3)` retorna `len(result.top_k_posts) <= 3`
      * `test_top_k_hook_first_line_truncated(populated_db)` — cada item tem `hook_first_line` com `len <= 200` (Discretion Pattern 9 v1)
      * `test_zero_posts_30d_does_not_raise(fresh_db)` (Pitfall 2) — fresh_db (0 posts), seed 1 post com posted_at > 30d ago. `report.build(...)` NAO raise; `pillar_distribution_30d[<pilar>]['percent']` e `0.0` em vez de crash
      * `test_audience_themes_returns_list_of_word_count_dicts(populated_db)` (D-2a-06 shape) — cada item em `result.audience_themes` tem chaves `word` e `count`
      * `test_audience_themes_limited_to_10(populated_db)` — `len(result.audience_themes) <= 10` (D-2a-06)
      * `test_now_iso_includes_timezone(populated_db)` — `result.now` string ISO contem `+` ou `-` offset (nao acaba em `Z` nem naive)
      * `test_weekday_pt_is_portuguese(populated_db)` — `result.weekday_pt` em set: `{"segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo"}`

    **B. `tests/analyst/test_analyst_e2e.py`** (RZON-01 E2E):
    - Docstring: "Teste E2E do CLI app.analyst.__main__.main (RZON-01). Invoke direto via main(argv=...); asserta exit code + arquivos gerados."
    - Topo: `analyst_main = pytest.importorskip("app.analyst.__main__")`
    - Tests:
      * `test_main_emits_situacao_json_to_output_root(populated_db, tmp_path, capsys)` — args: `--db <populated_db> --pilares tests/fixtures/pilares_sample.yaml --output-root <tmp_path>`. Asserta:
        - `main(argv)` retorna 0
        - `tmp_path / "situacao-latest.json"` existe
        - `(tmp_path / "runs").iterdir()` tem exatamente 1 diretorio (formato `YYYY-MM-DD-HHMMSS`)
        - `situacao.json` dentro do run dir e parseavel JSON
        - stdout (capsys) e tambem JSON parseavel
        - JSON tem `status == "ok"`
      * `test_main_refuses_on_empty_db(fresh_db, tmp_path, capsys)` (RZON-04 + D-2a-05) — args com fresh_db (vazio). Asserta:
        - `main(argv)` retorna 5
        - stdout (capsys) e JSON com `status == "refused"` e `reason == "db_empty"`
        - `(tmp_path / "situacao-latest.json")` NAO existe (refusal nao escreve latest — Open Question 5 do RESEARCH resolvida)
      * `test_main_refuses_on_stale_db(populated_db, tmp_path, capsys)` — UPDATE posts SET scraped_at = now - 8d, depois roda main. Exit 5, stdout JSON com `reason == "db_stale"`, `days_since_last_scrape == 8`
      * `test_main_uses_seconds_in_timestamp_dir(populated_db, tmp_path, capsys)` (Pitfall 7) — roda main duas vezes em rapida sucessao. Asserta que `(tmp_path / "runs").iterdir()` tem 2 dirs distintos (segundos resolvem colisao)

    Boundary: Stubs usam importorskip — nenhuma falha de import quando modulos nao existem.
  </action>
  <verify>
    <automated>python -m pytest --collect-only tests/analyst/test_report.py tests/analyst/test_analyst_e2e.py -q 2>&1 | python -c "import sys; out = sys.stdin.read(); assert 'error' not in out.lower(); print('OK')"</automated>
  </verify>
  <acceptance_criteria>
    - 2 arquivos criados
    - Cada arquivo comeca com `from __future__ import annotations` (apos docstring)
    - Cada arquivo usa `pytest.importorskip` no module-level
    - `python -m pytest --collect-only tests/analyst -q` retorna exit 0 sobre os 8 test files (2 desta task + 4 da Task 2 + 2 package markers)
    - test_report.py contem `test_situacao_report_is_frozen_immutable` (frozen contract herdado de LoadReport)
    - test_report.py contem `test_situacao_schema_has_all_required_fields` cobrindo todas as 14 chaves do schema D-2a (status, now, weekday, weekday_pt, window_status, window_message, days_since_last_scrape, last_post, days_since_last_post, pillar_distribution_30d, gaps, top_hooks_30d, audience_themes, top_k_posts)
    - test_report.py contem `test_top_k_excludes_unknown` (RZON-05)
    - test_report.py contem `test_zero_posts_30d_does_not_raise` (Pitfall 2)
    - test_report.py contem `test_now_iso_includes_timezone` (verifica TZ-aware output)
    - test_analyst_e2e.py contem 4 tests: emit_situacao_json, refuses_on_empty_db, refuses_on_stale_db, uses_seconds_in_timestamp_dir
    - test_analyst_e2e.py asserta stdout (capsys.readouterr().out) e parseavel via `json.loads()`
    - test_analyst_e2e.py asserta `situacao-latest.json` NAO existe quando refusal acontece (Open Question 5 decision)
  </acceptance_criteria>
  <done>
    8 arquivos de teste existem em tests/analyst/, pytest descobre todos sem ImportError. Wave 0 completa: Waves 1-3 podem comecar implementacao e cada teste SKIPPED virara PASSED progressivamente.
  </done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| YAML config file → analyst loader | `references/pilares.yaml` lido em runtime; conteudo determina classificacao. Owned pelo dono do projeto, mas YAML mal-formado pode crashar o run |
| Test fixture YAML → test runtime | `tests/fixtures/pilares_sample.yaml` so executa em pytest; baixo risco mas mesma mitigation |

## STRIDE Threat Register

| Threat ID | Category | Component | Disposition | Mitigation Plan |
|-----------|----------|-----------|-------------|-----------------|
| T-2a-01 | Tampering / EoP | references/pilares.yaml load | mitigate | YAML carregado APENAS via `yaml.safe_load` em Wave 1 Plan 03 (pillars.py); este plan apenas declara/cria o arquivo com conteudo controlado pelo dono do projeto |
| T-2a-02 | Information disclosure | tests/fixtures/pilares_sample.yaml | accept | Fixture commit-able sem secrets; conteudo de teste publico ja documentado em CONTEXT.md |
</threat_model>

<verification>
1. `python -c "import yaml; r = yaml.safe_load(open('references/pilares.yaml', encoding='utf-8').read()); assert 'pilares' in r and len(r['pilares']) == 4 and sum(p['ideal_percent'] for p in r['pilares'].values()) == 100; print('YAML OK')"` -> "YAML OK"
2. `python -m pytest --collect-only tests/analyst -q` -> exit 0
3. `python -m pytest tests/analyst -x -q --co --no-header` -> lista todos os testes como collected (skipped esperado, sem errors)
4. `ls app/analyst/__init__.py tests/analyst/__init__.py tests/analyst/conftest.py` -> 3 files
5. Run full P1 suite pra confirmar zero regressao: `python -m pytest -m "not live" -x -q` -> green
</verification>

<success_criteria>
- [ ] `app/analyst/__init__.py` existe (package marker, <=3 linhas)
- [ ] `tests/analyst/__init__.py` existe (package marker, <=3 linhas)
- [ ] `tests/analyst/conftest.py` existe com fixture `populated_db` que seedia 5 posts + 10 comments + 5 metric snapshots
- [ ] `tests/fixtures/pilares_sample.yaml` existe e e valido (4 pilares, keywords previsiveis pra tests)
- [ ] `references/pilares.yaml` existe e e valido (4 pilares com keywords production-grade, percentuais 40/30/20/10 totalizando 100%)
- [ ] 6 arquivos test_*.py criados em `tests/analyst/`: test_window, test_pillars, test_themes, test_refusal, test_report, test_analyst_e2e
- [ ] Cada test_*.py usa `pytest.importorskip` (nao quebra collect quando modulos nao existem)
- [ ] pytest collect-only sobre tests/analyst/ retorna exit 0 sem ImportError
- [ ] Suite P1 ainda verde (sem regressao): `python -m pytest -m "not live" -x -q` -> green
- [ ] Sem travessao (`—` nem ` — `) em arquivos pt-BR (`references/pilares.yaml`, conftest.py docstrings, test docstrings)
- [ ] Wave 0 Nyquist gate aberto: Waves 1-3 podem comecar implementacao
</success_criteria>

<output>
After completion, create `.planning/phases/02A-estado-situacional-analyst/02a-01-SUMMARY.md` seguindo o template em `~/.claude/get-shit-done/templates/summary.md`. Inclui:
- requirements-completed: [] (este plan e infrastructure, requirements completam em Plans 02-05)
- patterns-established: [pytest-importorskip-for-future-modules, populated-db-fixture-extends-fresh-db, yaml-config-domain-data-vs-test-fixture]
- key-decisions:
  * "Stubs usam pytest.importorskip em vez de xfail strict=False — collect-only nao quebra; tests skipped limpos ate impl chegar"
  * "populated_db estende fresh_db (precedente P1) — seedia dados PREVISIVEIS pra asserts estaveis, nao usa repo helpers (mantem fixture independente de signatures)"
  * "references/pilares.yaml vs tests/fixtures/pilares_sample.yaml: separados porque test fixture tem keywords minimas e estaveis; production tem keywords expansivas derivadas do perfil.md"
</output>
