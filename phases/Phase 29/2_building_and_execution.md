# Phase 29: Building and Execution

**Branch:** `phase-29-remediation-3` (branched from `phase-28-remediation-2` at `994bcee`)  
**Interpreter:** `/opt/anaconda3/bin/python` (conda base)

---

## 1. Execution Timeline & Commits

1. **Part 1 Verification & Pre-Gate Fixes (`2035be7`, `b1a51a6`, `76442db`):**
   - Verified clean baseline on `phase-28-remediation-2` (`533 passed`, `verify_all.py`: `100 pass, 1 warn, 0 fail`), audited `D-139` and `D-148..D-155` commit histories and tests, and fixed `phases/Phase 28/1_planning_and_goals.md` commit citation (`a2d288b` -> `f47c545`, `2035be7`).
   - Hardened `A01` future-date validation in `scripts/score_ipo.py::score_and_log_ipo` (rejecting `close_date > today_ist` before ingestion or market fetches, including `dry_run=True`) and `opi/stage_preview.py::run_preview_stage` (`as_of_date > today_ist`) in `b1a51a6`.
   - Deduplicated `MarketDataUnavailable` logging in `opi/run_daily.py` and added clean `MarketDataUnavailable` / `ValueError` CLI exit handling in `scripts/score_ipo.py::main()` in `76442db` (`D-160`).
2. **Gate A & Pre-Registration (`b9cd4dc`, `97e8725`):**
   - Committed `DEFECTS.md` (reopening `D-144` as `PARTIAL`, registering `D-156..D-159` `OPEN` and `D-160` `FIXED`) and `phases/Phase 29/prev_phase_check.md` under `phase29-gate-a` (`b9cd4dc`).
   - Committed `phases/Phase 29/1_planning_and_goals.md` and `phases/Phase 29/preregistration.md` under `phase29-preregistration` (`97e8725`).
3. **Wave B (`e9041b7`, `86935c7`, `f19e080`, `80aadf3`):**
   - `e9041b7`: Completed `A03` / `D-150` / `D-151` — migrated `opi/market.py` and `opi/actuals.py` (`record_actual_from_exchange`, `record_actual_from_tier2`, Tier 1 live raw-JSON `_extract_json_open` verification) to `write_immutable` + `write_manifest_revision` + `latest_manifest`; deprecated `scripts/apply_paras_correction.py` and `scripts/score_oct19_ipos.py` with explicit `RuntimeError("deprecated, writes mutable evidence")`; added `.gitattributes` (`data/evidence/** -text binary`) and CRLF read-back test; added AST write guard `find_unguarded_evidence_writes` / `check_evidence_write_guard` to `scripts/verify_all.py` and `tests/test_evidence_write_guard.py`.
   - `86935c7`: Implemented `opi/net_guard.py` (`A05`), removed `if html_fixtures:` bypass in `opi/research_agent.py`, wired `opi/collect.py`, `opi/ingest.py`, `opi/discover.py`, `opi/gmp.py`, `opi/outcomes.py`, `opi/stage_announce.py`, `scripts/probe_sources.py`, and `scripts/download_all_raw_data.py` through `guarded_get` (while leaving `yfinance` untouched), and updated `tests/conftest.py` `socket.getaddrinfo` quarantine.
   - `f19e080`: Implemented `ModelIntegrityError`, `verify_model_artifact`, and `verified_joblib_load` in `opi/score.py` (`A12` / `D-158`), removed the `model/ipo_model.joblib` silent fallback, enforced fail-closed SHA-256 verification before every `joblib.load` in `opi/score.py`, `opi/log.py`, and `opi/retrain.py`, and added `tests/test_model_integrity.py`.
   - `80aadf3`: Cleaned literal banned-pattern prose in `phases/Phase 29/prev_phase_check.md` and `docs/superpowers/plans/2026-12-01-phase29-remediation-plan.md` to keep `test_r7_no_absolute_user_links` and `verify_all.py::check_hygiene` green.
4. **Wave C (`b2440c4`, `bd6d019`, `ae4ae32`):**
   - `b2440c4`: Wired remaining `requests.get` calls in `opi/actuals.py` through `opi.net_guard.guarded_get` and added 22 SSRF/redirect/rebinding tests to `tests/test_actuals_offline.py`.
   - `bd6d019`: Gated `app/main.py` research execution strictly behind `"Analyze IPO"` click (`if analyze_btn:`), added broad exception catching with server-side logging and sanitized/safe UI messages, dynamically displayed `active_champion` from `model/registry.json` with updated `model-promotion` caption, and rewrote `tests/test_app.py` (`7` `AppTest` tests) (`A13` / `D-159`, superseding `D-137`).
   - `ae4ae32`: Split `.github/workflows/monthly_retrain.yml` into read-only `monthly-shadow-audit` and manual `workflow_dispatch` `model-promotion` (under GitHub Environment `model-promotion`, creating a PR via `gh pr create --base main`), added `validate_execute_environment()` (`OPI_PROMOTION_APPROVED=1` + refusing `GITHUB_EVENT_NAME=schedule`) and read-only default dry-run in `opi/retrain.py`, created `docs/audits/governance_decision_D-156.md`, aligned `docs/retraining_policy.md`, `docs/AUTOPILOT.md`, `README.md`, and `scripts/retrain_challenger.py`, and updated `tests/test_retraining.py`, `tests/test_promotion.py`, and `tests/test_governance.py`.

---

## 2. Safeguard & Boundary Checks

- `git diff 994bcee..HEAD --stat -- data/ "phases/Phase 13/preregistration_final_eval.md" model/registry.json` returned empty output: historical data, legacy evidence, Phase 13 final-eval preregistration, and `model/registry.json` were not mutated.
- Neither `opi.retrain --execute` nor model promotion was executed against production artifacts or `main`.
- Detailed technical findings, allowlists, DNS rebinding strategy, GitHub Environment setup instructions, and registry verification output are recorded in `phases/Phase 29/report.md`.
