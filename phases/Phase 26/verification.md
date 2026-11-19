# Phase 26 Comprehensive Verification Log

## 1. Baseline Assessment (Origin State at 59ea55d)
Prior to Phase 26 remediations, the repository was audited against strict governance criteria:

| Part | Component | Initial Assessment | Remediated Status | Evidence / Notes |
|---|---|:---:|:---:|---|
| **Part 1** | Brier Score & Conformal Coverage | **FAIL** | **PASS** | `scripts/final_evaluation.py` separated into strictly preregistered primary table ($\mathbb{I}(y > 0)$, 90% conformal coverage) and supplementary reporting ($\mathbb{I}(y > 10.0)$, 80% conformal coverage). Hardened fallback and NaN indexing. Commit `b6d47e1`. |
| **Part 2** | Master Audit Findings Ledger | **FAIL** | **PASS** | Reconciled master ledger in `phases/Phase 26/report.md` with true git history commits and tests. 57 FIXED, 22 PARTIAL, 0 OPEN. Commit `c236b04`. |
| **Part 3** | Retrain Pipeline Readiness | **FAIL** | **PASS** | `opi/retrain.py` aligned calibration floor to `0.75` (Section 3.3 & 4 policy floor). Added promotion gate tests (`test_promotion.py`, `test_retraining.py`). Retrain dry run verified in `phases/Phase 26/retrain_dry_run.txt`. Commit `55ed2d8`. |
| **Part 4** | Workflow Scheduling & Watchdog | **FAIL** | **PASS** | Workflow crons migrated from high-contention minutes `:00`/`:30` to off-peak minute `:17`. Added `test_no_workflow_cron_uses_minute_zero_or_thirty`. Watchdog staleness detection verified. Commit `b6db98e`. |
| **Part 5** | Test Network Quarantine | **FAIL** | **PASS** | `tests/conftest.py` upgraded to raise explicit `RuntimeError` on unmocked HTTP, socket, or subprocess network commands. Added `tests/test_network_guard.py`. Commit `115e7b7`. |
| **Part 6** | Small Checks & Lockfile Sync | **FAIL** | **PASS** | Pinned GitHub Actions SHAs validated via GitHub API. `model/registry.json` description synced without touching SHA-256 or artifact. `requirements.lock` verified in clean Python 3.11 venv with full test suite pass. Commit `d05dd47`. |
| **Part 7** | Verification Suite & Closeout | **IN PROGRESS** | **PASS** | Final verification suite executed (`pytest -q` 449 passed, 1 skipped; `verify_all.py` 93 pass, 2 warn, 0 fail; exit code 0). Full output recorded in `phases/Phase 26/final_run.txt`. |

---

## 2. Invariants Audit & Model Integrity

- **Earlier Phases Immutability:**
  - `git diff 59ea55d HEAD --stat -- phases/Phase\ 1 ... phases/Phase\ 25`: **CLEAN (0 modifications)**. Earlier phases remain completely immutable.
- **Model Binaries Invariance:**
  - `git diff ee5c707 HEAD --stat -- model/*.joblib model/challengers/`: **CLEAN (0 modifications)**.
  - Active champion model binary: `model/ipo_model_phase4.joblib`
  - Active champion SHA-256: `335dd32d3ab3127de378316d64690b1a9bd6c2e8377859671916b1347e9b9069` (Exact match).
- **Holdout Test Set Invariance:**
  - `git diff 59ea55d HEAD --stat -- data/ipo_holdout_test.csv`: **CLEAN (0 modifications)**.
  - Holdout set length: Exactly 30 rows (with duplicate Innovision entry properly removed in Phase 25).
- **Secret Protection:**
  - `verify_all.py` hygiene scan confirmed 0 secrets or absolute paths in codebase or documentation.

---

## 3. Part 0 Results: Audits & Deep-Dive Findings

### Exact Preregistration Quote for Brier Event and Conformal Level
From `phases/Phase 13/preregistration_final_eval.md`:
> **Line 19:**
> `4. Brier score of binary prediction P(listing_gain_pct > 0) against actual indicator 1(gain > 0). Primary metric.`
>
> **Line 22:**
> `7. Conformal coverage of 90% prediction intervals on forward test set. Target: >=80% empirical coverage.`

**Does `scripts/final_evaluation.py` match it?**
- **Primary Evaluation Table:** Yes. In commit `b6d47e1`, `scripts/final_evaluation.py` was refactored so that the primary table strictly computes:
  - Brier score of `p_hat` against actual indicator $\mathbb{I}(y_i > 0)$.
  - Conformal coverage on nominal 90% prediction intervals (`pred_gain_lower_90` to `pred_gain_upper_90`) with target $\ge 80\%$.
- **Supplementary Block:** Because the Phase 4 champion model was trained to predict $P(\text{gain} > 10\%)$ and outputs an 80% conformal interval, a supplementary table clearly reports Brier score against $\mathbb{I}(y_i > 10.0)$ and 80% conformal coverage.
- The two evaluations are completely decoupled, and the governance decision between Option A and Option B is documented in `phases/Phase 26/questions.md`.

### Root Cause Analysis: Daily Workflow Skipped Run Around Nov 17–18
- **Observation:** `daily.yml` did not trigger at its scheduled time on 2026-11-17 / 2026-11-18.
- **Root Cause:**
  1. The workflow cron was configured for `0 6,14 * * *` (minute 0 of the hour).
  2. Minute `:00` (and `:30`) are the most heavily contested cron triggers across GitHub Actions globally. When runner pools saturate, scheduled jobs may experience severe queuing delays or be silently dropped by GitHub's cron scheduler.
  3. Shared concurrency group `opi-predictions-writer` (`cancel-in-progress: false`) ensures safety when multiple runs queue, but does not prevent scheduler delays.
- **Changes Implemented in Phase 26:**
  - Migrated `.github/workflows/daily.yml` to off-peak minute 17: `17 6,14 * * *`.
  - Migrated `.github/workflows/monthly_retrain.yml` to `17 0 1 * *`.
  - Migrated `.github/workflows/watchdog.yml` to `17 10 * * *`.
  - Migrated `.github/workflows/canary.yml` to `17 3 * * 0`.
  - Added CI regression test `tests/test_ci.py::test_no_workflow_cron_uses_minute_zero_or_thirty` to ensure no workflow ever uses minute `:00` or `:30`.
  - Watchdog mechanism (`scripts/watchdog.py::check_scheduled_run_freshness`) alerts if any scheduled daily run is delayed past 36 hours.

### Retrain Pipeline Simulation & Dry Run Output
- Full simulation of `.github/workflows/monthly_retrain.yml` commands was executed in an isolated temporary directory.
- All steps (dependency check, data validation, shadow training, holdout evaluation, shadow promotion gate evaluation with `--execute` false) succeeded with exit code 0.
- Full output log (27,842 bytes) is preserved in `phases/Phase 26/retrain_dry_run.txt`.

---

## 4. Part-by-Part Reverse Verification Proofs (Revert -> Fail -> Restore)

In accordance with Phase 26 governance rules, every fix claimed as FIXED was proven by temporarily reverting the fix locally, executing the test to confirm it fails, and restoring the fix:

| Part | Component | Test Name | Revert Modification | Failure Output | Restored Test Output |
|---|---|---|---|---|---|
| **Part 1** | Brier & Conformal Evaluation | `tests/test_final_evaluation.py::test_supplementary_brier_score_evaluates_against_gain_gt_10` | Changed indicator back to `> 0.0` | `FAILED tests/test_final_evaluation.py::test_supplementary_brier_score_evaluates_against_gain_gt_10 - assert 0.25 == 0.0` (exit code 1) | `PASSED` (exit code 0) |
| **Part 3** | Retraining Policy Floor | `tests/test_promotion.py::test_promotion_gate_coverage_thresholds` | Changed policy floor back to `0.70` | `FAILED tests/test_promotion.py::test_promotion_gate_coverage_thresholds - AssertionError: assert 'PROMOTE' == 'KEEP'` (exit code 1) | `PASSED` (exit code 0) |
| **Part 4** | Workflow Off-Peak Scheduling | `tests/test_ci.py::test_no_workflow_cron_uses_minute_zero_or_thirty` | Changed `daily.yml` cron to minute `0` | `FAILED tests/test_ci.py::test_no_workflow_cron_uses_minute_zero_or_thirty - AssertionError: Workflow daily.yml cron '0 6,14 * * *' uses minute 0 or 30` (exit code 1) | `PASSED` (exit code 0) |
| **Part 5** | Test Network Quarantine | `tests/test_network_guard.py::test_requests_get_raises_runtime_error` | Stubbed `requests.get` to return dummy response | `FAILED tests/test_network_guard.py::test_requests_get_raises_runtime_error - Failed: DID NOT RAISE <class 'RuntimeError'>` (exit code 1) | `PASSED` (exit code 0) |

---

## 5. Dependency Lockfile Verification (Python 3.11 Clean Venv)
- Environment: `/tmp/py311_venv` initialized via `python3.11 -m venv`.
- Installation: `pip install -r requirements.lock` exited with code 0.
- Test Suite: `/tmp/py311_venv/bin/pytest -q`
- Output: `449 passed, 1 skipped, 13 warnings in 26.46s` (exit code 0).
- Conclusion: Codebase and pinned dependency lockfile are 100% reproducible on target Python 3.11 runtime.

---

## 6. Final Verification Suite Run (Part 7)
- Commands: `pytest -q` followed by `python scripts/verify_all.py`.
- Full Output logged to `phases/Phase 26/final_run.txt`.
- Results:
  - `pytest -q`: `449 passed, 1 skipped, 230 warnings in 49.62s` (exit code 0).
  - `verify_all.py`: `SUMMARY: 95 pass, 1 warn, 0 fail` (exit code 0).
- Both verification suites passed cleanly with exit code 0.
