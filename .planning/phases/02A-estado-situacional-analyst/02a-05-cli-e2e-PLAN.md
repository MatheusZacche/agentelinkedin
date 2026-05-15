---
phase: 02a
plan: 05
type: execute
wave: 3
depends_on: ["02a-04"]
files_modified:
  - app/analyst/__main__.py
autonomous: false
requirements: [RZON-01]
tags: [analyst, cli, e2e, exit-codes, refusal-json, situacao-output, wave-3]

must_haves:
  truths:
    - "python -m app.analyst (sem args) executa com defaults: --db data/linkedin.sqlite3, --pilares references/pilares.yaml, --top-k 5, --output-root data"
    - "Exit code 0 em sucesso, 2 em arg invalido (argparse default), 5 em refused (db_empty ou db_stale)"
    - "Em sucesso: grava data/runs/<YYYY-MM-DD-HHMMSS>/situacao.json E copia para data/situacao-latest.json"
    - "Em refusal: imprime JSON em stdout com schema {status:refused, reason, days_since_last_scrape, suggestion} e exit 5 — NAO escreve nenhum arquivo"
    - "JSON de sucesso impresso em stdout tambem (squad runtime depende — D-2a-05)"
    - "Timestamp dir usa segundos (HHMMSS) — Pitfall 7 prevention"
    - "now injectado para report.build via ZoneInfo('America/Sao_Paulo')"
    - "Path traversal mitigated em --db/--pilares/--output-root via _validate_path helper"
  artifacts:
    - path: "app/analyst/__main__.py"
      provides: "CLI thin wrapper sobre report.build — argparse + exit codes + refusal JSON + atomic write + copy latest"
      min_lines: 90
      exports: ["main"]
  key_links:
    - from: "app/analyst/__main__.py"
      to: "app/analyst/refusal.py"
      via: "check_db_state antes de qualquer trabalho — exit 5 + JSON stdout se !=ok"
      pattern: "from app.analyst.refusal import check_db_state"
    - from: "app/analyst/__main__.py"
      to: "app/analyst/report.py"
      via: "build(db, pilares, now, top_k=K) -> SituacaoReport"
      pattern: "from app.analyst.report import build"
    - from: "app/analyst/__main__.py"
      to: "app/scrapers/atomic.py"
      via: "write_json_atomic reutilizado (precedente P1, pure stdlib — nao quebra D-04)"
      pattern: "from app.scrapers.atomic import write_json_atomic"
    - from: "app/analyst/__main__.py"
      to: "zoneinfo.ZoneInfo"
      via: "now tz-aware America/Sao_Paulo injectado em report.build"
      pattern: "ZoneInfo\\(\"America/Sao_Paulo\"\\)"
---

<objective>
Wave 3: CLI entrypoint que conecta tudo. Wave 0-2 entregaram modulos isolados; Plan 05 amarra: argparse + path validation + refusal check + build + atomic write + copy latest + exit codes.

Purpose: Esta plan fecha o phase. Apos esta plan, `python -m app.analyst` roda end-to-end contra `data/linkedin.sqlite3` populado pelo P1 smoke e gera `data/situacao-latest.json` consumivel pelo Strategist (P2b). RZON-01 (E2E) fica verificavel.

Output: 1 arquivo (~90 linhas). Thin CLI seguindo precedente `scripts/load_run.py` (P1).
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
@.planning/phases/02A-estado-situacional-analyst/02a-04-report-PLAN.md
@scripts/load_run.py
@app/scrapers/atomic.py
@app/analyst/report.py
@app/analyst/refusal.py

<interfaces>
Wave 0 (Plan 02a-01) ja criou stubs de test_analyst_e2e.py (4 tests cobrindo emit, refuse-empty, refuse-stale, seconds-collision).

Tudo de Wave 1-2 entregue (consumido AQUI):
- `from app.analyst.refusal import check_db_state` (Plan 03)
- `from app.analyst.report import build` (Plan 04)
- `from app.scrapers.atomic import write_json_atomic` (P1, pure stdlib)

Stdlib (consumido AQUI):
- argparse, json, shutil, sys
- pathlib.Path
- datetime.datetime
- zoneinfo.ZoneInfo
- dataclasses.asdict

Pattern source-of-truth:
- scripts/load_run.py linhas 1-56 (thin CLI + argparse + exit codes + path validation precedent)
- RESEARCH Pattern D linhas 700-754 (analyst CLI canonico)

Interfaces que ESTE plan cria (consumidas externamente):

```python
# app/analyst/__main__.py
def main(argv: list[str] | None = None) -> int:
    """Returns exit code: 0=success, 5=refused (db_empty/db_stale). argparse handles 2=arg invalido."""
```

Invocacao:
- `python -m app.analyst` (defaults)
- `python -m app.analyst --db tmp.sqlite3 --top-k 3` (override)
- `from app.analyst.__main__ import main; main(["--db", str(p)])` (test invocation)
</interfaces>
</context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: app/analyst/__main__.py — CLI entrypoint (argparse + refusal + build + atomic write)</name>
  <files>app/analyst/__main__.py</files>
  <read_first>
    - scripts/load_run.py (precedente EXATO de thin CLI — argparse + path validation + exit codes)
    - .planning/phases/02A-estado-situacional-analyst/02A-RESEARCH.md (Pattern D linhas 700-754 — analyst CLI canonico)
    - .planning/phases/02A-estado-situacional-analyst/02A-CONTEXT.md (D-2a-05 refusal JSON schema + exit code 5, D-2a-09 output paths)
    - .planning/phases/02A-estado-situacional-analyst/02A-RESEARCH.md (Pitfall 7 linhas 462-468 — timestamp seconds, Open Question 5 — refusal NAO escreve latest)
    - .planning/phases/02A-estado-situacional-analyst/02A-PATTERNS.md (__main__.py secao — path validation reusada de load_run.py)
    - app/scrapers/atomic.py (write_json_atomic — pure stdlib, ok importar)
    - app/analyst/report.py (criado em Plan 04 — build())
    - app/analyst/refusal.py (criado em Plan 03 — check_db_state)
    - tests/analyst/test_analyst_e2e.py (criado em Plan 02a-01 — 4 tests definem contrato)
  </read_first>
  <behavior>
    - Test 1 (test_main_emits_situacao_json_to_output_root): main com populated_db retorna 0, cria `data/runs/<ts>/situacao.json` E `data/situacao-latest.json`. stdout e JSON valido com `status == "ok"`.
    - Test 2 (test_main_refuses_on_empty_db): main com fresh_db (vazio) retorna 5, stdout JSON `{status: refused, reason: db_empty, ...}`, situacao-latest.json NAO existe.
    - Test 3 (test_main_refuses_on_stale_db): main com populated_db + scraped_at = now-8d retorna 5, stdout `reason: db_stale`, `days_since_last_scrape: 8`.
    - Test 4 (test_main_uses_seconds_in_timestamp_dir): 2 runs consecutivos criam 2 dirs distintos (Pitfall 7 prevention — segundos resolvem colisao).
    - argparse handles --help, --db, --pilares, --top-k, --output-root
    - argparse default exit 2 em arg invalido (e.g., --top-k abc)
  </behavior>
  <action>
    Cria `app/analyst/__main__.py` seguindo Pattern D (RESEARCH linha 700) + scripts/load_run.py:

    Estrutura completa:

    1. Docstring pt-BR (linhas 1-7):
       ```python
       """CLI thin wrapper sobre app.analyst.report.build.

       D-04 boundary: este script NUNCA importa playwright. Pure ETL.
       D-2a-05: refusal JSON em stdout + exit code 5. Sucesso: JSON em stdout
                + arquivo em data/runs/<ts>/ + copy em data/situacao-latest.json.
       D-2a-09: output em data/runs/<YYYY-MM-DD-HHMMSS>/ (Pitfall 7: segundos).
       """
       ```
    2. `from __future__ import annotations`
    3. Imports:
       ```python
       import argparse
       import json
       import logging
       import shutil
       import sys
       from dataclasses import asdict
       from datetime import datetime
       from pathlib import Path
       from zoneinfo import ZoneInfo

       from app.analyst.refusal import check_db_state
       from app.analyst.report import build
       ```

    4. Logging setup (precedente load_run.py linha 18):
       ```python
       logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
       log = logging.getLogger("analyst")
       ```

    5. Constantes:
       ```python
       TZ_BR = ZoneInfo("America/Sao_Paulo")

       _EXIT_OK = 0
       _EXIT_REFUSED = 5  # D-2a-05
       ```

    6. Helper `_validate_path_argument(p: Path) -> Path` (precedente load_run.py:23-33 — T-2a-06 mitigation soft):
       ```python
       def _validate_path_argument(p: Path) -> Path:
           """T-2a-06 soft mitigation: resolve path; check scope (workspace ou home).

           Para single-user CLI local, scope check e suficiente. Hard rejection
           apenas se path escapa workspace E home.
           """
           resolved = p.resolve()
           root = Path.cwd().resolve()
           home = Path.home().resolve()
           if not (
               str(resolved).startswith(str(root))
               or str(resolved).startswith(str(home))
           ):
               raise ValueError(f"path fora do workspace/home: {p}")
           return resolved
       ```

    7. Funcao publica `main(argv: list[str] | None = None) -> int`:
       Docstring:
       ```python
       """Orquestracao do analyst CLI.

       Returns:
         0  sucesso (situacao.json gerado + copiado para latest)
         5  refused (db_empty | db_stale) — D-2a-05
         (argparse handle 2 default para args invalidos)
       """
       ```

       Implementacao:
       ```python
       parser = argparse.ArgumentParser(
           prog="python -m app.analyst",
           description="Analyst: le DB e emite situacao.json (RZON-01)",
       )
       parser.add_argument(
           "--db",
           type=Path,
           default=Path("data/linkedin.sqlite3"),
           help="caminho do DB SQLite (default: data/linkedin.sqlite3)",
       )
       parser.add_argument(
           "--pilares",
           type=Path,
           default=Path("references/pilares.yaml"),
           help="YAML com keywords por pilar (default: references/pilares.yaml)",
       )
       parser.add_argument(
           "--top-k",
           type=int,
           default=5,
           help="top-K posts por engagement_rate (default: 5)",
       )
       parser.add_argument(
           "--output-root",
           type=Path,
           default=Path("data"),
           help="raiz de saida (default: data); cria data/runs/<ts>/situacao.json + data/situacao-latest.json",
       )
       args = parser.parse_args(argv)

       # T-2a-06 soft path scope check
       db_path = _validate_path_argument(args.db)
       pilares_path = _validate_path_argument(args.pilares)
       output_root = _validate_path_argument(args.output_root)

       # Refusal check FIRST (D-2a-04 + Pitfall 8)
       state, info = check_db_state(db_path)
       if state != "ok":
           payload = {
               "status": "refused",
               "reason": state,
               "days_since_last_scrape": info.get("days_since_last_scrape"),
               "suggestion": (
                   "Rode `python scripts/scrape_my_activity.py --profile-slug <slug>` antes."
               ),
           }
           # Stdout para squad runtime (D-2a-05). NAO escreve situacao-latest.json (Open Question 5).
           print(json.dumps(payload, ensure_ascii=False, indent=2))
           return _EXIT_REFUSED

       # Build SituacaoReport — `now` tz-aware injectado (RZON-02 + D-2a-09 timezone)
       now = datetime.now(TZ_BR)
       report = build(db_path, pilares_path, now, top_k=args.top_k)
       payload = asdict(report)

       # Atomic write em data/runs/<YYYY-MM-DD-HHMMSS>/situacao.json (Pitfall 7: segundos)
       timestamp = now.strftime("%Y-%m-%d-%H%M%S")
       run_dir = output_root / "runs" / timestamp
       run_dir.mkdir(parents=True, exist_ok=True)
       situacao_target = run_dir / "situacao.json"
       # Reuse write_json_atomic (P1 precedent — pure stdlib, sem dep de scrapers)
       from app.scrapers.atomic import write_json_atomic  # noqa: E402 — local import keeps top imports clean
       write_json_atomic(situacao_target, payload)

       # Copy para latest (D-2a-09 — copy, nao symlink, Windows compat)
       latest_path = output_root / "situacao-latest.json"
       shutil.copyfile(situacao_target, latest_path)

       # Stdout JSON para squad runtime (D-2a-05)
       print(json.dumps(payload, ensure_ascii=False, indent=2))
       log.info(
           "Situacao emitida: %s + copia em %s (window=%s, days_since_last=%s)",
           situacao_target, latest_path, report.window_status, report.days_since_last_post,
       )
       return _EXIT_OK
       ```

    8. Module-level entrypoint:
       ```python
       if __name__ == "__main__":
           raise SystemExit(main())
       ```

    Boundary D-04: zero import de playwright. `app.scrapers.atomic` e pure stdlib (verified em PATTERNS.md secao Atomic JSON Write — explicit approval pra reuso).

    Boundary CLAUDE.md: PT-BR sem travessao em help strings, log messages, e refusal JSON `suggestion`.

    Boundary T-2a-06: path scope check em todos os 3 Path args.

    Boundary D-2a-05: refusal MUST imprimir JSON parseavel em stdout E retornar exit 5 (NAO escrever arquivo).

    Boundary Open Question 5 (RESEARCH): em refusal, NAO sobrescreve `situacao-latest.json` — strategist (P2b) deve falhar high se latest ausente, melhor que ler refusal silenciosamente.
  </action>
  <verify>
    <automated>python -m pytest tests/analyst/test_analyst_e2e.py -x -q</automated>
  </verify>
  <acceptance_criteria>
    - File `app/analyst/__main__.py` existe
    - Modulo executavel via `python -m app.analyst --help` exit 0 mostrando todas as 4 opcoes (--db, --pilares, --top-k, --output-root)
    - main() retorna 0 em sucesso, 5 em refused — testado em test_analyst_e2e.py
    - Refusal JSON em stdout tem schema exato (D-2a-05): `{status: refused, reason, days_since_last_scrape, suggestion}` — testado em test_main_refuses_on_empty_db
    - Refusal NAO escreve situacao-latest.json — verificado em test_main_refuses_on_empty_db (Open Question 5)
    - Em sucesso: data/runs/<ts>/situacao.json criado E data/situacao-latest.json criado — testado em test_main_emits_situacao_json_to_output_root
    - Pitfall 7 (segundos): 2 runs consecutivos criam 2 dirs distintos — testado em test_main_uses_seconds_in_timestamp_dir
    - Reuse atomic write: `grep "write_json_atomic" app/analyst/__main__.py | wc -l` retorna `>=1` (NAO reinventa P1 helper)
    - Reuse refusal: `grep "from app.analyst.refusal import check_db_state" app/analyst/__main__.py | wc -l` retorna `1`
    - Reuse build: `grep "from app.analyst.report import build" app/analyst/__main__.py | wc -l` retorna `1`
    - now tz-aware: `grep "ZoneInfo" app/analyst/__main__.py | wc -l` retorna `>=2`
    - shutil.copyfile usado (nao symlink): `grep "shutil.copyfile" app/analyst/__main__.py | wc -l` retorna `>=1`
    - Path validation (T-2a-06): `grep "_validate_path_argument" app/analyst/__main__.py | wc -l` retorna `>=4` (1 def + 3 calls)
    - Refusal check ANTES de build: `python -c "code = open('app/analyst/__main__.py', encoding='utf-8').read(); idx_refusal = code.find('check_db_state'); idx_build = code.find('build(db_path'); assert idx_refusal < idx_build; print('OK')"` imprime "OK"
    - `pytest tests/analyst/test_analyst_e2e.py -x -q` exit 0 com TODOS 4 tests PASSED
    - Zero import de playwright: `grep -E '(import playwright|from playwright)' app/analyst/__main__.py | wc -l` retorna `0`
    - PT-BR sem travessao: `grep -F '—' app/analyst/__main__.py | wc -l` retorna `0`
    - Full suite green: `python -m pytest -m "not live" -x -q` exit 0
  </acceptance_criteria>
  <done>
    Phase 2a fechado. `python -m app.analyst` roda end-to-end. RZON-01 (E2E) verificavel manualmente apos rodar contra `data/linkedin.sqlite3` populado pelo P1 smoke.
  </done>
</task>

<task type="checkpoint:human-verify" gate="blocking">
  <name>Task 2: Verificacao manual end-to-end contra DB real (P1 smoke)</name>
  <action>
    **Bloqueante manual.** Usuario executa 6 verificacoes (descritas em how-to-verify):
    1. `python -m app.analyst` contra DB real -> exit 0 + JSON valido + arquivos criados
    2. Schema human-readable do `situacao-latest.json` (RZON-02)
    3. Refusal em DB stale (UPDATE scraped_at -8d -> exit 5 + JSON refused)
    4. Restaurar scraped_at e re-rodar (exit 0)
    5. Pillar classification accuracy >= 80% nos 12 posts do P1 smoke
    6. Full test suite green (`python -m pytest -m "not live" -x -q`)

    Resume-signal `approved` fecha Phase 2a. Qualquer falha = revisao na Task/Plan correspondente.
  </action>
  <what-built>
    Phase 2a completo: 5 plans entregaram `app/analyst/` package (window, themes, stopwords_pt, pillars, refusal, report, __main__) + tests + configs.

    `python -m app.analyst` agora roda contra `data/linkedin.sqlite3` (populado pelo P1 smoke com 12 posts reais) e produz `data/situacao-latest.json` defensavel.
  </what-built>
  <how-to-verify>
    Execute em ordem:

    **Verificacao 1: Sucesso E2E contra DB real**
    ```bash
    python -m app.analyst
    ```
    Esperado:
    - Exit code 0
    - Stdout: JSON com `"status": "ok"`, todas as 14 chaves do schema D-2a-07/08
    - `data/runs/<YYYY-MM-DD-HHMMSS>/situacao.json` criado
    - `data/situacao-latest.json` existe e tem mesmo conteudo

    **Verificacao 2: Schema human-readable (RZON-02 manual check)**
    Abrir `data/situacao-latest.json` em editor. Conferir:
    - PT-BR sem mojibake (`Ã` em vez de `ç`)
    - `now` ISO com offset `-03:00` (ou `-02:00` se horario de verao, mas Brasil aboliu — entao `-03:00`)
    - `weekday_pt` em portugues (segunda, terca, quarta, quinta, sexta, sabado, domingo)
    - `pillar_distribution_30d` tem 5 chaves (4 pilares + unknown)
    - `top_k_posts` tem ate 5 items, nenhum com `"pilar": "unknown"`
    - `top_k_posts[0].text` legivel (nao truncado erroneamente)
    - `audience_themes` nao contem palavras genericas tipo "obrigado", "linkedin", "parabens" (Pitfall 10 verificado em data real)
    - `window_message` faz sentido pro horario atual em Sao Paulo

    **Verificacao 3: Refusal em DB stale**
    ```bash
    # Simular stale: UPDATE scraped_at pra 8 dias atras
    sqlite3 data/linkedin.sqlite3 "UPDATE posts SET scraped_at = datetime('now', '-8 days')"
    python -m app.analyst
    ```
    Esperado:
    - Exit code 5
    - Stdout: JSON com `"status": "refused"`, `"reason": "db_stale"`, `"days_since_last_scrape": 8`
    - `data/situacao-latest.json` NAO foi sobrescrito (mantem versao OK anterior)

    **Verificacao 4: Restaurar scraped_at e re-rodar**
    ```bash
    # Restaurar pro estado fresh
    sqlite3 data/linkedin.sqlite3 "UPDATE posts SET scraped_at = datetime('now')"
    python -m app.analyst
    ```
    Esperado: exit 0 novamente.

    **Verificacao 5: Pillar classification accuracy spot check**
    Apos run de Verificacao 4, abrir DB e conferir:
    ```bash
    sqlite3 data/linkedin.sqlite3 "SELECT post_id, theme, SUBSTR(text, 1, 80) FROM posts LIMIT 12"
    ```
    Manual: pelo menos 80% dos 12 posts devem estar classificados em pilar plausivel (e.g., post sobre Python n8n -> automacao; post sobre dashboard PowerBI -> bi_dados; post de "transicao de carreira" -> carreira). Aceitavel: posts genericos sem keywords claras -> unknown.

    **Verificacao 6: Full test suite green**
    ```bash
    python -m pytest -m "not live" -x -q
    ```
    Esperado: exit 0, todos os tests do P1 + 02a PASSED.
  </how-to-verify>
  <resume-signal>
    Digite "approved" se todos os 6 checks passam, OU descreva o que esta divergente (com output do comando que falhou).
  </resume-signal>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| argparse CLI args -> internal Paths | --db, --pilares, --output-root sao Path arbitrarios do user. _validate_path_argument restringe ao workspace+home |
| Stdout -> Squad runtime (P5 future) | JSON em stdout e consumed por OpenSquad em P5; schema estavel (D-2a-05) e obrigatorio |
| Filesystem -> data/runs/ | atomic write garante consistency mesmo em crash mid-write (precedente P1 atomic.py) |

## STRIDE Threat Register

| Threat ID | Category | Component | Disposition | Mitigation Plan |
|-----------|----------|-----------|-------------|-----------------|
| T-2a-10 | Tampering | Path traversal via --output-root | mitigate | _validate_path_argument resolve + check scope (workspace ou home) — espelha scripts/load_run.py T-03 mitigation |
| T-2a-11 | DoS | Run consecutivo no mesmo segundo (Pitfall 7) | mitigate | Timestamp com segundos (%H%M%S) — colisao requer 2 runs no mesmo segundo, extremamente raro em CLI single-user. mkdir(exist_ok=True) seguraria mas perderia 1 run |
| T-2a-12 | Repudiation | Sem log file persistente | accept | log.info via logging stdlib vai pra stderr/stdout. Audit trail = situacao.json no run dir (timestamped). Suficiente pra single-user; P5 OpenSquad adiciona audit |
| T-2a-13 | Information Disclosure | situacao.json em data/situacao-latest.json (path bem conhecido) | accept | data/ ja e gitignored (.env, .browser_profile/, runs/). Tool local single-user. Nao expoe via network |
</threat_model>

<verification>
1. `python -m app.analyst --help` -> exit 0, mostra todas opcoes
2. `python -m pytest tests/analyst/test_analyst_e2e.py -x -q` -> all 4 tests PASSED
3. `python -m pytest -m "not live" -x -q` -> full suite green (P1 + Wave 0/1/2/3)
4. Manual end-to-end (Task 2 checkpoint): aprovado pelo usuario
5. D-04 boundary: `grep -E '(import playwright|from playwright)' app/analyst/__main__.py` retorna ZERO matches
6. PT-BR rule: `grep -F '—' app/analyst/__main__.py` retorna ZERO matches
</verification>

<success_criteria>
- [ ] `app/analyst/__main__.py` existe e e executavel via `python -m app.analyst`
- [ ] RZON-01 verificada: pytest tests/analyst/test_analyst_e2e.py -x -q green (4 tests)
- [ ] RZON-01 verificada E2E: `python -m app.analyst` contra data/linkedin.sqlite3 real produz situacao-latest.json (Task 2 checkpoint)
- [ ] D-2a-05 verificada: refusal exit 5 + JSON stdout schema correto; sucesso exit 0 + JSON stdout
- [ ] D-2a-09 verificada: data/runs/<YYYY-MM-DD-HHMMSS>/situacao.json + data/situacao-latest.json criados; copy nao symlink
- [ ] Pitfall 7 verificada: timestamp com segundos (test_main_uses_seconds_in_timestamp_dir PASSED)
- [ ] Open Question 5 implementada: refusal NAO escreve situacao-latest.json
- [ ] Reuse de write_json_atomic (P1) — sem reimplementar
- [ ] Reuse de _connect (via refusal + report) — sem novo sqlite3.connect direto
- [ ] T-2a-10 mitigation: _validate_path_argument em 3 args
- [ ] D-04 boundary preservada: zero import de playwright
- [ ] PT-BR sem travessao em help/log/refusal JSON
- [ ] Full suite green zero regressao
- [ ] Phase 2a Success Criteria oficiais (ROADMAP) fechados:
  * (1) python -m app.analyst emite situacao.json com todos campos: VERIFICADO em Task 2 checkpoint
  * (2) DB vazio/desatualizado >7d -> RECUSA com erro estruturado: VERIFICADO em test_refusal + Task 2
  * (3) Top-K posts por engagement_rate exportados: VERIFICADO em test_report::test_top_k_ordered_desc_by_engagement_rate + Task 2
</success_criteria>

<output>
After completion, create `.planning/phases/02A-estado-situacional-analyst/02a-05-SUMMARY.md`. Inclui:
- requirements-completed: [RZON-01]
- patterns-established: [thin-cli-with-argparse-and-exit-codes, path-validation-for-local-cli, refusal-stdout-no-file-write, timestamp-with-seconds-for-collision-safety, late-local-import-for-cleanliness]
- key-decisions:
  * "Refusal NAO escreve situacao-latest.json (Open Question 5 resolved) — strategist em P2b falha alto se latest ausente, melhor que ler refusal silenciosamente"
  * "Timestamp dir usa segundos %H%M%S (Pitfall 7) — colisao em 2 runs no mesmo segundo e cenario inviavel pra CLI single-user"
  * "atomic.write_json_atomic reusado de P1 (pure stdlib, sem dep de scrapers) — Architectural Responsibility Map explicit approval"
  * "argparse type=int para --top-k da default exit 2 em arg invalido — sem custom handling"
- phase_2a_closed: true
</output>
