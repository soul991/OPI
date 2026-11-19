# Phase 25: Planning & Goals

## Executive Summary
Phase 25 executes the comprehensive remaining audit remediation across Parts 0 through 6, fully resolving all remaining critical, high, medium, and low audit defects identified during the 2026-11-18 audit ahead of the live listing of Crystal Crop Protection (2026-11-26) and the monthly model retraining cycle (2026-12-01).

## Scope & Work Breakdown

### Part 0: Re-Verification & Audit Claims
- Validate Phase 24 baseline metrics (`383 passed, 1 skipped` in pytest, `96 pass` in `verify_all.py`).
- Preregistration audit of Brier score and Conformal Coverage definitions against `phases/Phase 13/preregistration_final_eval.md`.
- Working tree immutability verification across Phases 1 through 24.
- Retraining dry run execution saving output to `phases/Phase 25/retrain_dry_run.txt`.

### Part 1: Actuals, Logging, Market Data, and Alert Runners Hardening (Deadline: 2026-11-26)
- **`opi/actuals.py`**:
  - Keep NSE as primary exchange in `parse_source_value_metadata` when open prices are equal.
  - Count "Chittorgarh" and "Chittorgarh Quote" as one source family in 2-of-3 arbitration.
  - Fix live Tier 1 and Tier 2b paths to eliminate silent BSE defaults and preserve pending evidence on disagreement.
  - Enforce exchange match in Tier 2, eliminate asymmetric tolerance and division-by-zero, harmonize URLs, remove hardcoded URLs, and stop runaway pending evidence file creation.
- **`opi/log.py`**:
  - Log shadow-scoring errors instead of swallowing them.
  - Implement atomic CSV writes via temp file and `os.replace`.
  - Validate SHA-256 of model artifacts before loading.
  - Fix Decimal vs float comparison mismatch with `actuals.py`.
  - Fix 0-byte CSV edge cases and case-sensitive duplicate checking; add deduplication for `model_versions.csv`.
- **`opi/market.py`**:
  - Guard listing-day close recording against intraday 11:30 IST bars (only record final closes after 15:30 IST).
- **`opi/outcomes.py`**:
  - Prevent silent fail-open on `outcome_corrections.csv` load errors; validate `new_value`; return proper empty DataFrame schema; use IST timestamps.
- **`opi/stage_listing.py` & `scripts/preview_vs_forward.py`**:
  - Join companies using `normalize_company_name`, compare dates as date objects, handle `"nan"` string dates, eliminate `+nan%` output.
- **`opi/stage_preview.py`**:
  - Fix `+-X.X%` double sign formatting; use IST in `determine_prediction_mode()`; use robust numeric parser for price bands.
- **`opi/stage_announce.py`**:
  - Suppress `₹TBD` placeholder alerts; add offline-fixture guard.
- **`opi/alert_state.py`**:
  - Make alert state path cwd-independent; raise on CSV read corruption; deduplicate with `normalize_company_name`.
- **`catalyst/opi_trigger/main.py`**:
  - Resolve 4-minute listing/preview window collision; prevent silent unknown-stage fallback to "announce"; check `ok: true` on fallback Telegram dispatch.

### Part 2: Alert & Action Safety Simulation (Deadline: 2026-11-26)
- Comprehensive end-to-end lifecycle fixture simulation for Crystal Crop Protection: exactly 1 alert per stage (announce, preview, listing day), 0 on rerun, 0 on missing data.
- Comprehensive end-to-end lifecycle fixture simulation for Mahanadi Coalfields (closing 2026-11-23, listing 2026-11-27).

### Part 3: Retraining Readiness & Holdout Integrity (Deadline: 2026-12-01)
- Reconcile retrain pipeline against Part 0 dry run findings.
- Harden `.github/workflows/monthly_retrain.yml` with concurrency groups, pre-push rebase, alert management on failure, and strict gate promotion barriers.
- Harden holdout exclusion in `opi/retrain.py` via `normalize_company_name` and date matching.
- Eliminate listing price drift in `scripts/promote_forward_rows.py` via mandatory disk evidence validation.
- Audit Innovision Limited duplicate entries in `data/ipo_holdout_test.csv`.

### Part 4: CI, Ops & Supply Chain
- Eliminate Phase 15 file overwrite in `probe_sources.yml` and pin to Python 3.11.
- Expand `verify_all.py` hygiene scanning across `opi/`, `app/`, `catalyst/`, `docs/`; reject empty `gmp_sourced.csv`, reject NaN/NaT, enforce IST dates, and strengthen secret regex patterns.
- Exit non-zero on network errors in `scripts/verify_pages.py`.
- Remove 18 tracked `data/raw/` files from git cache while retaining local files.
- Regenerate pinned `requirements.lock` and declare `[project]` metadata in `pyproject.toml`.
- Pin all GitHub Actions to immutable commit SHAs with version comments.
- Implement exponential backoff honoring Telegram 429 `retry_after` in `opi/notify.py`.
- Sanitize `catalyst/ENV_SETUP.md`.

### Part 5: Test Quality & Mocking
- Eliminate ~20 live network calls in unit tests using mock fixtures; record runtime improvements.
- Remove swallowing `except Exception: pass` in `tests/test_data_integrity.py`.
- Replace live-state assertions with mock fixtures in `test_dashboard.py`, `test_reporting.py`, `test_opi_pipeline.py`.
- Rewrite hollow test assertions across governance and actuals suites; verify failure when defects are reintroduced.
- Add comprehensive test coverage for error paths in `run_daily.py`, `log.py`, `main.py`, and `verify_all.py`.

### Part 6: Legacy Code & Closeout
- Relocate legacy scripts to `scripts/legacy/` with README and add legacy header banners.
- Update `.gitignore` for `.build/`, `files/`, `files.zip`, `.DS_Store`, `.pytest_cache/`.
- Update `DEFECTS.md` with commit hashes and test citations.
- Run complete test suite and verification, generating `final_run.txt`.
- Author closeout artifacts (`2_building_and_execution.md`, `3_outcome_and_verdict.md`, `report.md`).
- Final git push to `origin/main`.
