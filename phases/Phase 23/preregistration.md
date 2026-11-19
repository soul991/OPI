# Phase 23: Pre-Registration

**Pre-Registration Date:** 2026-11-19  
**Execution Scope:** Phase 23 Remediation (Parts 1 to 5)

## 1. Planned Changes and Commit Plan

1. **Commit 1 (`phase23-gate-a`):** Part 0 baseline verification and re-verification ledger.
2. **Commit 2 (`phase23-preregistration`):** Planning, goals, and preregistration documentation.
3. **Commit 3 (Part 1):** `feat(phase23): alert safety, listing actuals, token redaction, and race prevention (Part 1)`
   - Files: `opi/stage_listing.py`, `opi/notify.py`, `catalyst/opi_trigger/main.py`, `opi/notify_run.py`, `scripts/manage_alerts.py`, `.github/workflows/*.yml`, `scripts/watchdog.py`, `tests/test_stage_listing.py`, `tests/test_notify.py`, `tests/test_watchdog.py`.
4. **Commit 4 (Part 2):** `feat(phase23): research agent hardening, prompt defense, and scoring inputs (Part 2)`
   - Files: `opi/research_agent.py`, `opi/collect.py`, `scripts/score_ipo.py`, `app/main.py`, `tests/test_research_agent.py`, `tests/test_collect.py`, `tests/test_score_ipo.py`.
5. **Commit 5 (Part 3):** `fix(phase23): data parsing fixes for comma prices, date anchors, and validation (Part 3)`
   - Files: `opi/actuals.py`, `opi/outcomes.py`, `opi/ingest.py`, `opi/discover.py`, `opi/validate.py`, `opi/schema.py`, `tests/test_actuals.py`, `tests/test_ingest.py`, `tests/test_discover.py`, `tests/test_validate.py`.
6. **Commit 6 (Part 4):** `feat(phase23): retraining calibration, promotion gates, and registry metadata (Part 4)`
   - Files: `opi/retrain.py`, `scripts/retrain_challenger.py`, `model/registry.json`, `model/feature_ranges.json`, `tests/test_retraining.py`, `tests/test_promotion.py`.
7. **Commit 7 (Part 5):** `feat(phase23): dashboard html escaping, timezone correction, and dynamic intervals (Part 5)`
   - Files: `opi/report.py`, `scripts/verify_pages.py`, `tests/test_dashboard.py`, `tests/test_reporting.py`.
8. **Commit 8 (Part 6):** `docs(phase23): closeout report, verdict, and final verification (Part 6)`
   - Files: `phases/Phase 23/2_building_and_execution.md`, `phases/Phase 23/3_outcome_and_verdict.md`, `phases/Phase 23/final_run.txt`, `phases/Phase 23/report.md`.

## 2. Invariants & Guardrails
- `phases/Phase 1` through `Phase 22` are immutable.
- Champion model artifact `ipo_model.joblib` is preserved.
- `data/ipo_holdout_test.csv` is untouched.
- Every change is backed by an automated regression test.
- Tests write only to `tmp_path` and never pollute production directories.
