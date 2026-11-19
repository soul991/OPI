# Phase 25: Preregistration & Invariant Contract

## 1. Governance & Execution Rules
1. **Commit Cadence:** Strictly one git commit per logical phase part (`part1`, `part2`, `part3`, `part4`, `part5`, `part6`).
2. **Prior Phase Immutability:** No modifications to any file under `phases/Phase 1` through `phases/Phase 24`.
3. **Model Invariance:** The active champion model artifact (`model/champion_v4.joblib` and registry designation `v4.0.0-champion`) shall not be altered, replaced, or retired.
4. **Holdout Set Integrity:** `data/ipo_holdout_test.csv` is immutable except for evidence-backed duplicate deduplication of Innovision Limited in Part 3.
5. **Zero Secret Leakage:** No tokens, API keys, or chat IDs committed or logged.
6. **Test Isolation:** All unit tests must write strictly to `tmp_path`, make zero unmocked network calls, and leave `data/`, `model/`, `dashboard/`, and `predictions/` completely untouched.

## 2. Planned Changes by Part
- **Part 1 (Actuals, Logging, Market Data, Stage Alert Runners):**
  - Files: `opi/actuals.py`, `opi/log.py`, `opi/market.py`, `opi/outcomes.py`, `opi/stage_listing.py`, `opi/stage_preview.py`, `opi/stage_announce.py`, `opi/alert_state.py`, `catalyst/opi_trigger/main.py`, `scripts/preview_vs_forward.py`.
- **Part 2 (End-to-End Alert Simulation):**
  - Files: `tests/test_alert_lifecycle_simulation.py`.
- **Part 3 (Retrain Pipeline & Holdout):**
  - Files: `opi/retrain.py`, `.github/workflows/monthly_retrain.yml`, `scripts/promote_forward_rows.py`, `data/ipo_holdout_test.csv`.
- **Part 4 (CI, Ops, Supply Chain):**
  - Files: `.github/workflows/probe_sources.yml`, `scripts/probe_sources.py`, `scripts/verify_all.py`, `scripts/verify_extra.py`, `scripts/verify_pages.py`, `requirements.lock`, `pyproject.toml`, `.github/workflows/*.yml`, `opi/notify.py`, `catalyst/ENV_SETUP.md`.
- **Part 5 (Test Mocking & Test Suite Quality):**
  - Files: `tests/test_data_integrity.py`, `tests/test_dashboard.py`, `tests/test_reporting.py`, `tests/test_opi_pipeline.py`, `tests/test_governance.py`, `tests/test_actuals_*.py`, etc.
- **Part 6 (Legacy Reorganization & Closeout):**
  - Files: `scripts/legacy/*`, `model/train.py`, `model/predict.py`, `model/evaluate_holdout.py`, `.gitignore`, `DEFECTS.md`, `phases/Phase 25/*`.

## 3. Success Criteria
- Zero test failures across all pytest suites.
- `verify_all.py` reports `Ran 96 checks: 96 pass, 0 warn, 0 fail`.
- Working tree clean after test runs.
