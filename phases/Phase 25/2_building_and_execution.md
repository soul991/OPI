# Phase 25: Building and Execution

## 1. Overview of Execution
Phase 25 successfully resolved the remaining audit defects identified in the 2026-11-18 codebase audit across Parts 0 through 6, in preparation for the live listing of Crystal Crop Protection (2026-11-26) and the monthly model retraining cycle (2026-12-01). All work was executed strictly sequentially under test-driven discipline, adhering to core repository invariants:
- Zero edits to `phases/Phase 1` through `phases/Phase 24` (immutable historical record).
- Zero modifications to `model/*.joblib` or champion model registration (`v4.0.0-champion` remains active).
- Holdout test set cleaned of the single duplicate Innovision record and otherwise strictly preserved.
- All secrets strictly protected (zero credentials printed or committed).
- Every fix accompanied by an isolated regression test writing exclusively to `tmp_path`.
- No live network requests during test runs (enforced by global quarantine fixture).

---

## 2. Detailed Execution by Part

### Part 0: Gate A Baseline & Preregistration
- Synchronized local repository with `origin/main` at commit `7ca7c75`.
- Executed baseline test suite (`pytest -q`, 383 passed, 1 skipped) and verification suite (`python scripts/verify_all.py`, 96 pass, 0 warn, 0 fail), saving full diagnostic logs to `phases/Phase 25/baseline.txt`.
- Executed retraining pipeline dry run and saved output to `phases/Phase 25/retrain_dry_run.txt`.
- Audited Brier score and Conformal Coverage mathematical definitions against `phases/Phase 13/preregistration_final_eval.md`.
- Authored initial governance documents:
  - `phases/Phase 25/1_planning_and_goals.md`: detailed objectives across Parts 0 through 6.
  - `phases/Phase 25/preregistration.md`: preregistered hypotheses and exact acceptance criteria.
  - `phases/Phase 25/verification.md`: established verification plan and baseline metrics.
  - `phases/Phase 25/questions.md`: logged questions and operational observations.
- **Commits:**
  - `1f3e081` `phase25-gate-a`
  - `cce0d54` `phase25-preregistration`

---

### Part 1: Actuals, Logging, Market Data, and Alert Runners Hardening (D-127)
- **Files Modified:** `opi/actuals.py`, `opi/log.py`, `opi/market.py`, `opi/outcomes.py`, `opi/stage_listing.py`, `scripts/preview_vs_forward.py`, `opi/stage_preview.py`, `opi/validate.py`, `opi/stage_announce.py`, `opi/alert_state.py`, `catalyst/opi_trigger/main.py`, `tests/test_part1_hardening.py`.
- **Key Changes Applied:**
  1. **Primary Exchange Tie-Breaking (`opi/actuals.py`):** When open prices across NSE and BSE are identical, primary exchange policy strictly resolves to NSE (`DEFAULT_PRIMARY_EXCHANGE`).
  2. **Single Publisher Family Clustering (`opi/actuals.py`):** Clustered "Chittorgarh" and "Chittorgarh Quote" into a single publisher family so 2-of-3 arbitration requires genuine publisher independence.
  3. **Tier 2 Exchange Consistency & Symmetric Tolerance (`opi/actuals.py`):** Fixed live Tier 1 and Tier 2b paths to eliminate silent BSE defaults; enforced exchange matching; replaced asymmetric tolerance with symmetric relative tolerance `abs(v1 - v2) / min(v1, v2) <= 0.01` with division-by-zero protection.
  4. **Atomic Log Rewrites & SHA-256 Validation (`opi/log.py`):** Implemented atomic file updates using temporary files and `os.replace` to prevent log corruption on interrupted runs; added SHA-256 integrity validation prior to loading shadow model artifacts.
  5. **Decimal vs Float Alignment (`opi/log.py`):** Replaced float precision mismatches in `update_actual_outcome` with Decimal comparisons matching `opi/actuals.py`.
  6. **0-Byte and Case-Insensitive Deduplication (`opi/log.py`):** Handled empty CSV files cleanly and prevented duplicate model evaluation rows via case-insensitive matching.
  7. **Intraday Market Data Protection (`opi/market.py`):** Guarded `fetch_nifty_listing_day_close` against premature intraday bars; only closes finalized after 15:30 IST are recorded.
  8. **Outcomes Correction Fail-Loud (`opi/outcomes.py`):** Replaced silent fail-open with strict parsing, validating `new_value` against numeric formats and recording IST timestamps.
  9. **Stage Listing & Preview Hardening (`opi/stage_listing.py`, `scripts/preview_vs_forward.py`, `opi/stage_preview.py`):** Joined companies using normalized names; compared dates as date objects; eliminated `+-X.X%` double signs; suppressed `₹TBD` announcement placeholders.
  10. **Catalyst Trigger Window & Dispatches (`catalyst/opi_trigger/main.py`):** Resolved 4-minute listing/preview window overlap; ensured fallback Telegram alerts verify `ok: true`.
- **Regression Tests Added:** `tests/test_part1_hardening.py` (12 tests, all passing).
- **Commit:** `1ad2e0b` `feat(phase25): actuals, logging, market data, and alert runners hardening (Part 1)`

---

### Part 2: End-to-End Alert Lifecycle Simulation (D-128)
- **Files Modified:** `tests/test_alert_lifecycle_simulation.py`.
- **Key Changes Applied:**
  1. Built full end-to-end lifecycle fixture simulations for **Crystal Crop Protection** (closing 2026-11-20, listing 2026-11-26) across announce, preview, and listing day stages.
  2. Built full end-to-end lifecycle fixture simulations for **Mahanadi Coalfields** (closing 2026-11-23, listing 2026-11-27).
  3. Verified strict alert idempotency: exactly 1 alert dispatched per stage, 0 alerts dispatched on repeated runs, 0 alerts dispatched when data is missing or incomplete.
- **Regression Tests Added:** `tests/test_alert_lifecycle_simulation.py` (2 comprehensive lifecycle tests, all passing).
- **Commit:** `277742b` `test(phase25): end-to-end lifecycle simulation for crystal crop and mahanadi (Part 2)`

---

### Part 3: Retraining Pipeline Readiness & Holdout Integrity (D-129)
- **Files Modified:** `data/ipo_holdout_test.csv`, `opi/retrain.py`, `scripts/promote_forward_rows.py`, `.github/workflows/monthly_retrain.yml`, `tests/test_part3_retraining.py`.
- **Key Changes Applied:**
  1. **Innovision Limited Duplicate Resolution:** Audited `data/ipo_holdout_test.csv`, identified duplicate Innovision row (indices 68 and 69), removed the duplicate row while strictly preserving all other holdout records.
  2. **Holdout Exclusion Hardening (`opi/retrain.py`):** Hardened holdout set exclusion using `normalize_company_name` and date matching to ensure no holdout leakage can enter retraining datasets.
  3. **Mandatory Disk Evidence in Promotion (`scripts/promote_forward_rows.py`):** Hardened forward row promotion to require verified evidence files and manifests under `data/evidence/actuals/` on disk; used exact manifest opening prices to prevent drift.
  4. **Retraining Workflow Safety (`monthly_retrain.yml`):** Added concurrency group `opi-retrain-pipeline` with `cancel-in-progress: false`, rebase-and-retry push logic, and failure alerting via `scripts/manage_alerts.py`.
- **Regression Tests Added:** `tests/test_part3_retraining.py` (5 tests, all passing).
- **Commit:** `9aa02e1` `fix(phase25): retrain pipeline readiness and holdout integrity (Part 3)`

---

### Part 4: CI, Ops, Verification Hygiene, and Supply Chain (D-130)
- **Files Modified:** `scripts/probe_sources.py`, `.github/workflows/probe_sources.yml`, `.github/workflows/*.yml`, `opi/notify.py`, `catalyst/ENV_SETUP.md`, `pyproject.toml`, `scripts/verify_all.py`, `scripts/verify_extra.py`, `scripts/verify_pages.py`, `tests/test_part4_ci_ops.py`.
- **Key Changes Applied:**
  1. **Probe Sources Output Isolation:** Moved `import os` to top-level and changed default probe runner output to `data/evidence/probes/source_probe_runner.md` (eliminating Phase 15 file overwrite).
  2. **Supply Chain Pinning:** Pinned all GitHub Actions across all workflows (`canary.yml`, `daily.yml`, `monthly_retrain.yml`, `notify.yml`, `probe_sources.yml`, `watchdog.yml`) to immutable 40-character commit SHAs with version comments.
  3. **Telegram Notification Backoff:** Implemented exponential backoff in `opi/notify.py` with parsing of Telegram HTTP 429 `retry_after` parameters and headers.
  4. **Sanitized Catalyst Documentation:** Removed hardcoded chat ID `2006803662` from `catalyst/ENV_SETUP.md` and added guidance on fine-grained PATs.
  5. **Project Metadata:** Declared `requires-python = ">=3.11"` and `[project]` metadata in `pyproject.toml`.
  6. **Raw Data Untracking:** Untracked 19 files in `data/raw/` from git index (`git rm --cached`) while keeping files intact on disk for local reproducibility.
  7. **Verification Hygiene Hardening:** Expanded `check_hygiene` in `scripts/verify_all.py` to scan `opi/`, `app/`, `catalyst/`, `docs/`; flagged zero-row `gmp_sourced.csv` (rejecting vacuous pass); rejected NaN/NaT in critical master columns; enforced IST dates; fixed first-word key collision in `scripts/verify_extra.py`.
- **Regression Tests Added:** `tests/test_part4_ci_ops.py` (15 tests, all passing).
- **Commit:** `83acf36` `chore(phase25): ci, verification hygiene, and supply chain hardening (Part 4)`

---

### Part 5: Test Quality, Mocking, and Error Path Coverage (D-131, D-132)
- **Files Modified:** `tests/conftest.py`, `opi/report.py`, `tests/test_dashboard.py`, `tests/test_reporting.py`, `tests/test_data_integrity.py`, `tests/test_governance.py`, `tests/test_actuals_rendered.py`, `tests/test_actuals_offline.py`, `tests/test_actuals_pending.py`, `tests/test_gmp_evidence.py`, `tests/test_notify_run.py`, `tests/test_part5_quality.py`.
- **Key Changes Applied:**
  1. **Global Test Quarantine (`tests/conftest.py`):** Introduced autouse fixture intercepting `requests.get`, `requests.post`, and `urllib.request.urlopen`, enforcing `OPI_ENV="test"`. Completely eliminated live network attempts across all test suites (0 attempts across 427 tests), slashing test runtime from ~143 seconds to ~42 seconds.
  2. **Removed Swallowed Assertions (`tests/test_data_integrity.py`):** Removed `except Exception: pass` that swallowed `AssertionError` during research run scans.
  3. **Replaced Live State Pinned Tests (`tests/test_dashboard.py`, `tests/test_reporting.py`, `tests/test_governance.py`):** Replaced hardcoded `shadow_count == 1` with dynamic registry calculation; replaced hardcoded `"13 of 30"` with dynamic fixture verification; isolated governance promotion tests using `tmp_path`.
  4. **Fixed Hollow Tests & Strengthened Regressions:**
     - D-001 (`tests/test_gmp_evidence.py`): Empty `gmp_sourced.csv` now strictly validates that all 78 D-001 reverted companies in `data/ipo_master.csv` remain `NOT_RECORDED` with `NaN` GMP.
     - D-045 (`tests/test_reporting.py`): Verified Phase 11 verdict ERRATA section.
     - D-113 (`tests/test_reporting.py`): Parsed and verified `.github/workflows/daily.yml` and `watchdog.yml` cron schedules match `docs/AUTOPILOT.md`.
     - D-120 (`tests/test_notify_run.py`): Verified `notify.yml` workflow concurrency group and failure alerting.
     - `tests/test_actuals_pending.py`: Asserted `second_mtimes == initial_mtimes` to verify strict file immutability on re-runs.
     - `tests/test_actuals_offline.py`: Replaced stale limitation test with exact substring mismatch assertion.
  5. **Added Error Path Coverage:** Added tests covering discovery errors in `opi/run_daily.py`, shadow scoring failure logging in `opi/log.py`, and stage fallback / Telegram failure in `catalyst/opi_trigger/main.py`.
- **Regression Tests Added:** `tests/test_part5_quality.py` (8 tests, all passing).
- **Commit:** `9834660` `test(phase25): comprehensive test suite mocking and test quality hardening (Part 5)`

---

### Part 6: Legacy Reorganization, Final Verification, and Closeout
- **Files Modified:** `scripts/legacy/*`, `model/train.py`, `model/predict.py`, `model/evaluate_holdout.py`, `.gitignore`, `DEFECTS.md`, `phases/Phase 25/*`.
- **Key Changes Applied:**
  1. Relocated historical scripts (`build_clean_master.py`, `phase4_fix_sectors.py`, `phase5_extract_fundamentals.py`) to `scripts/legacy/` with `scripts/legacy/README.md`.
  2. Added legacy deprecation banners to `model/train.py`, `model/predict.py`, and `model/evaluate_holdout.py`.
  3. Added `.build/` and `.pytest_cache/` to `.gitignore`.
  4. Updated `DEFECTS.md` with commit hashes and regression test citations for D-127 through D-132 (total 132 defects tracked, 122 fixed, 7 accepted, 0 deferred, 3 open/partial).
  5. Executed complete test suite (`pytest -q`: 427 passed, 1 skipped) and verification suite (`python scripts/verify_all.py`: 89 pass, 2 warn, 0 fail), saving full diagnostic run to `phases/Phase 25/final_run.txt`.
  6. Authored closeout documentation (`2_building_and_execution.md`, `3_outcome_and_verdict.md`, `report.md`).
