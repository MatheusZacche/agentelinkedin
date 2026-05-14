---
phase: 1
slug: coleta-funcional
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-05-14
---

# Phase 1 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.
> Extracted from `01-RESEARCH.md` §Validation Architecture.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.x (`requirements.txt` >=8.0) |
| **Config file** | `pyproject.toml` (a criar — Wave 0) |
| **Quick run command** | `pytest -m "not live" -q` |
| **Full suite command** | `pytest -m "not live"` (live tests rodam sob demanda via `pytest -m live`) |
| **Estimated runtime** | ~5s para `not live`; live tests precisam de browser autenticado |

---

## Sampling Rate

- **After every task commit:** `pytest -m "not live" -q`
- **After every plan wave:** `pytest -m "not live"`
- **Before `/gsd-verify-work`:** Full `not live` suite green + manual `pytest -m live` green com sessao autenticada
- **Max feedback latency:** 5s para unit; live e manual (sem SLA)

---

## Per-Task Verification Map

| Req ID | Wave | Behavior | Test Type | Automated Command | File Exists | Status |
|--------|------|----------|-----------|-------------------|-------------|--------|
| SCRAPE-01 | 1 | Scraper abre `/recent-activity/all/` autenticado, faz N scrolls | live (manual) | `pytest tests/test_dom_selectors_live.py -m live` | W0 | ⬜ pending |
| SCRAPE-02 | 1+2 | `_extract_posts` parseia criticos (raise) + secundarios (null+warn) | unit (DOM mock) + live | `pytest tests/test_extract_posts.py -x` + live counterpart | W0 | ⬜ pending |
| SCRAPE-03 | 2 | Captura comentarios top-level por post (max 50) | live + unit (loader) | `pytest tests/test_dom_selectors_live.py::test_comments_expander -m live` | W0 | ⬜ pending |
| SCRAPE-04 | 1 | Save-as-you-go atomico (crash mid-run preserva posts ja extraidos) | unit (simula crash) | `pytest tests/test_atomic_write.py -x` | W0 | ⬜ pending |
| SCRAPE-05 | 1 | Spike gera `references/dom-selectors.md` + live test passa | manual + live | `pytest -m live` + `ls references/dom-selectors.md` | W0 | ⬜ pending |
| METRICS-01 | 3 | Snapshot gravado em `post_metrics` | unit (loader) | `pytest tests/test_loader_activity.py::test_metric_appended -x` | W0 | ⬜ pending |
| METRICS-02 | 3 | Loader idempotente (upsert posts, dedupe metrics 24h, IGNORE comments) | unit (loader) | `pytest tests/test_loader_activity.py -x` | W0 | ⬜ pending |
| METRICS-03 | 3 | VIEW `post_engagement` aplica formula correta sobre snapshot mais recente | unit (SQL) | `pytest tests/test_view_post_engagement.py -x` | W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

Wave 0 e nao-trivial neste phase. RESEARCH.md flagou que:

- `playwright` e `pytest` NAO estao instalados (verificado via `pip list`)
- Nao existe venv
- Nao existe `pyproject.toml`
- `tests/conftest.py` nao existe (fixture `fresh_db` esta inline em `test_repo_smoke.py:13-20`)
- 5 novos arquivos de teste pra criar
- `references/` dir nao existe

Wave 0 checklist:

- [ ] Criar venv: `python -m venv .venv`
- [ ] `pip install -r requirements.txt` + `playwright install chromium`
- [ ] `pyproject.toml` com `[tool.pytest.ini_options]` + `markers = ["live: requires authenticated Chromium session"]` + `addopts = -m "not live"`
- [ ] `tests/conftest.py` consolidando fixture `fresh_db` (mover inline de `test_repo_smoke.py`)
- [ ] `tests/test_loader_activity.py` — METRICS-01..03 + SCRAPE-03 (loader path)
- [ ] `tests/test_dom_selectors_live.py` — SCRAPE-01, SCRAPE-02 criticos, SCRAPE-03 trigger (gated `@pytest.mark.live`)
- [ ] `tests/test_extract_posts.py` — SCRAPE-02 com DOM mock (Playwright route interception ou fixture HTML)
- [ ] `tests/test_atomic_write.py` — SCRAPE-04 simulando crash apos `.tmp` write
- [ ] `tests/test_view_post_engagement.py` — METRICS-03 com fixtures de snapshot
- [ ] `tests/fixtures/activity_sample.json` — 3 posts (texto/image/video) + comentarios variados
- [ ] `references/` dir criada; `references/dom-selectors.md` placeholder

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Spike DOM real contra LinkedIn ao vivo | SCRAPE-05 | Precisa sessao autenticada + DOM em producao; LinkedIn antifraud impede CI | Rodar `python scripts/setup_session.py`, fazer login, depois `pytest -m live` |
| Validar que circuit breaker dispara em challenge page | SCRAPE-01 | Requer ativar antifraud do LinkedIn (impossivel testar deterministicamente) | Observar log durante live run; documentar comportamento esperado em `dom-selectors.md` |
| Validar visualmente os 3 posts mais recentes ingeridos | METRICS-01..02 | Conferencia com a UI publica do LinkedIn | Apos primeiro scrape, comparar `SELECT text, reactions FROM posts ORDER BY posted_at DESC LIMIT 3` com o feed |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references (pyproject.toml, conftest.py, 5 test files, fixture, references/ dir)
- [ ] No watch-mode flags (`pytest -m "not live"` exits)
- [ ] Feedback latency < 5s para `not live` suite
- [ ] `nyquist_compliant: true` set in frontmatter apos Wave 0 completar

**Approval:** pending
