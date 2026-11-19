# Phase 22: Outcome and Verdict

## 1. Executive Summary
Phase 22 remediated critical and time-sensitive defects discovered during the 2026-11-18 full-codebase audit. All five parts (Parts 0 through 4 plus closeout) were executed in strict sequential order with 100% test-driven verification.

All primary goals have been met:
- **Test Pollution & CI Breakage Eliminated (Part 1):** Pytest fixtures no longer overwrite production markdown or dashboard artifacts; CI workflow step order prevents invalid state commits; hardcoded test dates are parameterized.
- **Pipeline Crashes & Validation Gates Resolved (Part 2):** Fixed `str()` kwarg crash in `run_daily.py`; activated pre-scoring validation gates rejecting pre-close, all-NaN, SME, and leaked GMP rows; fixed `UnboundLocalError` in `actuals.py` and activated Chittorgarh Quote arbitration.
- **Phase 21 Alert System Stabilized (Part 3):** `preview_log.csv` created and tracked; `notify.yml` hardened with clean retry logic; Zoho Catalyst configuration updated to valid schema and Python SDK standards; stage preview upgraded with real scraping and Regime C fallback; two Telegram announcement alerts delivered and confirmed idempotent in live GitHub Actions runs.
- **Dataset Zero-Erasure Bug Fixed (Part 4):** `promote_forward_rows.py` refactored with `_clean_val` to preserve numeric `0.0`; rows 731, 734, 735, 736 in `data/ipo_master.csv` repaired to `fresh_issue_pct = 0.0`; dataset passes full audit with zero violations.

---

## 2. Audit Remediation Matrix

| Finding ID | Severity | Description | Status | File(s) | Commit |
| :---: | :---: | :--- | :---: | :--- | :---: |
| **C-1** | Critical | Test pollution overwrites `pre_listing_predictions.md` and `dashboard/index.html` with fake fixtures. | **FIXED** | `tests/test_pre_listing.py`, `tests/test_dashboard.py`, `tests/test_forward_mae.py`, `tests/test_watchdog.py` | `6863d50`, `42bbe79` |
| **C-2** | Critical | `notify.yml` fails silently when `preview_log.csv` missing; Telegram alert order unverified. | **FIXED** | `predictions/preview_log.csv`, `.github/workflows/notify.yml` | `cab92a5` |
| **C-3** | Critical | `catalyst-config.json` uses invalid schema; `main.py` invokes Node.js callbacks. | **FIXED** | `catalyst/opi_trigger/catalyst-config.json`, `catalyst/opi_trigger/main.py` | `cab92a5` |
| **C-4** | Critical | `stage_preview.py` uses fake inputs and hardcoded `n_listed=13`. | **FIXED** | `opi/stage_preview.py`, `opi/alert_state.py` | `cab92a5` |
| **C-5** | Critical | `run_daily.py:163` passes kwarg to `str()`, crashing on scoring error. | **FIXED** | `opi/run_daily.py`, `tests/test_opi_pipeline.py` | `5cdf59b` |
| **C-6** | Critical | Validation gates imported but never invoked before logging `FORWARD` rows. | **FIXED** | `scripts/score_ipo.py`, `opi/run_daily.py`, `tests/test_opi_pipeline.py` | `5cdf59b` |
| **C-8** | Critical | `actuals.py:1460` UnboundLocalError hides live Chittorgarh Quote arbitration. | **FIXED** | `opi/actuals.py`, `tests/test_actuals.py` | `5cdf59b` |
| **C-10** | Critical | `promote_forward_rows.py` erases `fresh_issue_pct = 0.0` to `NaN`. | **FIXED** | `scripts/promote_forward_rows.py`, `data/ipo_master.csv`, `tests/test_governance.py` | `42bbe79` |
| **H-1** | High | `daily.yml` runs test suite after committing and pushing production state. | **FIXED** | `.github/workflows/daily.yml` | `6863d50` |
| **H-4** | High | `dry_run=True` permanently burns alert deduplication keys in `alerts_sent.csv`. | **FIXED** | `opi/notify.py`, `opi/stage_preview.py`, `opi/alert_state.py` | `cab92a5` |
| **H-28** | High | Hardcoded listing dates (`2026-11-20`, `2026-11-25`) in test suites break CI on future dates. | **FIXED** | `tests/test_daily_agent.py`, `tests/test_research_agent_schema.py`, `tests/test_market_evidence_job.py` | `6863d50` |

---

## 3. Forward Cohort Evaluation (n = 13)

Authoritative forward prediction log verification table matching `predictions/prediction_log.csv`:

| Company | Listing Date | Issue Price | Actual Gain | Model Estimate | Prob >10% | Last Bidding Day GMP | Status |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **HD Fire Protect Limited** | 2026-10-21 | ₹271.00 | +23.39% | +26.12% | 0.9547 | +30.26% | FORWARD |
| **Fusion CX Limited** | 2026-10-22 | ₹289.00 | +5.54% | +4.33% | 0.3010 | None | FORWARD |
| **Zetwerk Manufacturing Business Limited** | 2026-10-23 | ₹151.00 | +5.46% | -0.77% | 0.0644 | +2.32% | FORWARD |
| **Sahajanand Medical Technologies Limited** | 2026-10-23 | ₹344.00 | +7.89% | +8.32% | 0.2483 | +6.98% | FORWARD |
| **Tonbo Imaging India Limited** | 2026-10-23 | ₹700.00 | +65.71% | +74.70% | 0.9257 | +72.86% | FORWARD |
| **Bonfiglioli Transmissions Limited** | 2026-10-23 | ₹586.00 | +0.00% | +21.10% | 0.8615 | +21.67% | FORWARD |
| **Jio Platforms Limited** | 2026-10-28 | ₹1119.00 | +21.36% | +22.14% | 0.9095 | +22.34% | FORWARD |
| **Paras Healthcare Limited** | 2026-10-28 | ₹693.00 | +4.04% | -2.56% | 0.0433 | +1.59% | FORWARD |
| **M.K.Sons Fine Jewels** | 2026-11-04 | ₹162.00 | +5.56% | +4.37% | 0.4075 | None | FORWARD |
| **BLS Polymers** | 2026-11-03 | ₹150.00 | +65.33% | +53.28% | 0.8887 | None | FORWARD |
| **SFC Environmental Technologies** | 2026-11-03 | ₹330.00 | +7.61% | +5.49% | 0.3764 | None | FORWARD |
| **EAAA India Alternatives** | 2026-11-02 | ₹1665.00 | +0.63% | +5.35% | 0.3635 | None | FORWARD |
| **Bombay Coated & Special Steels** | 2026-11-05 | ₹82.00 | +10.98% | +10.14% | 0.5440 | +11.28% | FORWARD |

---

## 4. Empirical Verification Summary

### A. Test Suite Status
- **Full Suite:** 348 passed, 1 skipped, 188 warnings in 196.40s.
- **Working Tree Cleanliness:** `git status` reports working tree completely clean after running test suite (zero test-pollution leaks across all test files).

### B. Repository Integrity (`verify_all.py`)
- **Total Checks:** 91 pass, 0 warn, 0 fail.
- **Clean Clone Test:** Passed on fresh temporary clone of repository.

### C. Live Cloud Operations (GitHub Actions)
- **Run 1 (`44446863175` - Stage `announce`):**
  - Result: SUCCESS
  - Dispatched: 2 Telegram alerts (`Mahanadi Coalfields`, `Crystal Crop Protection`).
  - Committed: 2 rows recorded in `predictions/alerts_sent.csv` (`c77db43`).
- **Run 2 (`44450567233` - Stage `announce`):**
  - Result: SUCCESS
  - Dispatched: 0 Telegram alerts.
  - Idempotency: Verified zero duplicate rows added.

---

## 5. Verdict: GO
Phase 22 is complete, verified, and ready for production deployment ahead of the Crystal Crop Protection bidding close on 2026-11-20.
