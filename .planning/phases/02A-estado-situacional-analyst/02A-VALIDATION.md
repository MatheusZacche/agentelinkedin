---
phase: 2a
slug: estado-situacional-analyst
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-05-15
---

# Phase 2a — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.0.3 (installed via P1; declared >=8.0 in requirements.txt) |
| **Config file** | `pyproject.toml` — `[tool.pytest.ini_options]` (from P1 plan 01-01) |
| **Quick run command** | `python -m pytest tests/analyst -x -q` |
| **Full suite command** | `python -m pytest -m "not live" -x -q` |
| **Estimated runtime** | ~3-5 seconds (tests sao unit-level com SQLite in-memory + fresh_db fixture) |

---

## Sampling Rate

- **After every task commit:** Run `python -m pytest tests/analyst -x -q`
- **After every plan wave:** Run `python -m pytest -m "not live" -x -q` (full suite — incluindo P1 tests pra confirmar zero regression em schema/repo)
- **Before `/gsd-verify-work`:** Full suite green + manual E2E (`python -m app.analyst` contra `data/linkedin.sqlite3` populado pelo P1 smoke)
- **Max feedback latency:** ~5 segundos

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 2a-XX-W0 | TBD | 0 | infrastructure | — | N/A | wave-0 | `python -m pytest --collect-only tests/analyst -q` | ❌ W0 | ⬜ pending |
| 2a-XX-RZON-01 | TBD | 3 | RZON-01 | — | analyst le DB e emite JSON valido | integration | `python -m pytest tests/analyst/test_analyst_e2e.py::test_emits_situacao_json -x` | ❌ W0 | ⬜ pending |
| 2a-XX-RZON-02 | TBD | 2 | RZON-02 | — | situacao.json contem todos os campos schema | unit | `python -m pytest tests/analyst/test_report.py::test_situacao_schema -x` | ❌ W0 | ⬜ pending |
| 2a-XX-RZON-03 | TBD | 1 | RZON-03 | — | window_status correto pras 24h (cross-midnight incluso) | unit | `python -m pytest tests/analyst/test_window.py -x` | ❌ W0 | ⬜ pending |
| 2a-XX-RZON-04a | TBD | 2 | RZON-04 | T-2a-01 (refusal) | DB vazio: stdout JSON + exit 5 | unit | `python -m pytest tests/analyst/test_refusal.py::test_db_empty_refuses -x` | ❌ W0 | ⬜ pending |
| 2a-XX-RZON-04b | TBD | 2 | RZON-04 | T-2a-01 (refusal) | DB stale >7d: stdout JSON + exit 5 | unit | `python -m pytest tests/analyst/test_refusal.py::test_db_stale_refuses -x` | ❌ W0 | ⬜ pending |
| 2a-XX-RZON-05 | TBD | 2 | RZON-05 | — | top_k_posts ordenado desc por engagement, exclui unknown | unit | `python -m pytest tests/analyst/test_report.py::test_top_k_excludes_unknown -x` | ❌ W0 | ⬜ pending |
| 2a-XX-PILLAR-01 | TBD | 1 | (impl D-2a-01) | T-2a-02 (yaml integrity) | tie em pilar -> unknown (determinismo) | unit | `python -m pytest tests/analyst/test_pillars.py::test_tie_returns_unknown -x` | ❌ W0 | ⬜ pending |
| 2a-XX-PILLAR-02 | TBD | 1 | (impl D-2a-02) | — | backfill nao sobrescreve manual themes | unit | `python -m pytest tests/analyst/test_pillars.py::test_backfill_preserves_existing -x` | ❌ W0 | ⬜ pending |
| 2a-XX-THEMES | TBD | 1 | (impl D-2a-06) | — | audience_themes filtra stopwords pt-BR | unit | `python -m pytest tests/analyst/test_themes.py -x` | ❌ W0 | ⬜ pending |
| 2a-XX-EDGE | TBD | 2 | (impl edge) | — | 0 posts em 30d nao crasha (zero-div guard) | unit | `python -m pytest tests/analyst/test_report.py::test_zero_posts_30d_safe -x` | ❌ W0 | ⬜ pending |
| 2a-XX-MIDNIGHT | TBD | 1 | (impl edge) | — | cross-midnight (02:00 -> MADRUGADA) | unit | `python -m pytest tests/analyst/test_window.py::test_madrugada_cross_midnight -x` | ❌ W0 | ⬜ pending |
| 2a-XX-VALID-WINDOW | TBD | 1 | (impl edge) | — | window_status valido para todas as 24h | unit (parametrize) | `python -m pytest tests/analyst/test_window.py::test_every_hour_has_status -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/analyst/__init__.py` — package marker
- [ ] `tests/analyst/conftest.py` — fixtures especificas do analyst (DB com posts mockados + pillares.yaml temporario). Pode reusar `fresh_db` do `tests/conftest.py` global.
- [ ] `tests/analyst/test_window.py` — stubs para RZON-03 + cross-midnight + every-hour-coverage
- [ ] `tests/analyst/test_pillars.py` — stubs para D-2a-01 (tie-break) e D-2a-02 (backfill preserva)
- [ ] `tests/analyst/test_themes.py` — stub para D-2a-06 (stopwords filter)
- [ ] `tests/analyst/test_refusal.py` — stubs para RZON-04 (vazio + stale)
- [ ] `tests/analyst/test_report.py` — stubs para RZON-02 (schema) + RZON-05 (top-K) + edge (0 posts em 30d)
- [ ] `tests/analyst/test_analyst_e2e.py` — stub para RZON-01 (integration: DB real -> JSON real)
- [ ] `tests/analyst/fixtures/pilares.yaml` — fixture do YAML pra testes nao dependerem do `references/pilares.yaml` final

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Schema do situacao.json e human-readable | RZON-02 | Validar campos legiveis + pt-BR sem mojibake | Apos rodar `python -m app.analyst`, abrir `data/situacao-latest.json` em editor; conferir: pt-BR sem `Ã` (mojibake), datas legiveis ISO, top_k_posts.text legivel |
| Window message faz sentido pro horario atual | RZON-03 | Validacao subjetiva (texto humano) | Rodar `python -m app.analyst` em diferentes horarios (manha, almoco, tarde, noite, madrugada) e conferir que `window_message` faz sentido pro horario |
| Pillar classification tem precisao razoavel | D-2a-01 | Empirical accuracy | Apos run, conferir que pelo menos 80% dos 12 posts do P1 smoke foram classificados em pilar correto (manual review) |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 5s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
