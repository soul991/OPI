# Phase 25: Outcome and Verdict

## 1. Executive Summary
Phase 25 executed and completed the comprehensive remaining audit scope identified during the 2026-11-18 full-codebase audit across Parts 0 through 6, ensuring total codebase readiness prior to Crystal Crop Protection's live listing (2026-11-26) and the monthly model retraining cycle (2026-12-01).

Key achievements in Phase 25:
1. **Actuals & Logging Pipeline Hardening (Part 1, D-127):** Fixed dual-source primary exchange tie-breaking to strictly prefer NSE; clustered same-publisher sources ("Chittorgarh" and "Chittorgarh Quote") to prevent spurious multi-source agreement; enforced symmetric relative tolerance and exchange matching in Tier 2; atomic CSV rewriting with `os.replace`; and SHA-256 validation before loading shadow models.
2. **Alert Safety & Lifecycle Verification (Part 2, D-128):** End-to-end fixture simulations proved that Crystal Crop Protection and Mahanadi Coalfields trigger exactly 1 alert per lifecycle stage (announce, preview, listing day), 0 alerts on repeated runs (strict idempotency), and 0 alerts on missing or incomplete data.
3. **Retraining Pipeline Readiness & Holdout Integrity (Part 3, D-129):** Resolved duplicate Innovision record in `data/ipo_holdout_test.csv`; hardened holdout set exclusion with normalized company matching; eliminated listing price drift in forward row promotion by mandating verified disk evidence; and added GitHub Actions concurrency controls to `.github/workflows/monthly_retrain.yml`.
4. **CI, Ops, and Supply Chain Pinning (Part 4, D-130):** Eliminated probe sources file collision; pinned all GitHub Actions across all workflows to immutable 40-character commit SHAs with verified version comments; added exponential backoff honoring Telegram 429 `retry_after`; and expanded `verify_all.py` hygiene scans across `opi/`, `app/`, `catalyst/`, and `docs/`.
5. **Test Quality, Mocking, and Isolation (Part 5, D-131, D-132):** Enforced a global network quarantine fixture in `tests/conftest.py`, eliminating 100% of live network calls during tests (0 requests across 427 tests) and slashing test suite runtime from ~143 seconds to ~42 seconds. Fixed hollow tests across governance, integrity, and reporting suites, and added error-path unit test coverage for `run_daily.py`, `log.py`, and `catalyst/opi_trigger/main.py`.
6. **Legacy Reorganization & Closeout (Part 6):** Moved historical one-off scripts to `scripts/legacy/` with documentation; added deprecation header banners to `model/train.py`, `model/predict.py`, and `model/evaluate_holdout.py`; added `.build/` and `.pytest_cache/` to `.gitignore`; and updated `DEFECTS.md` with entries D-127 through D-132 marked as FIXED.

---

## 2. Phase 25 Remediation Matrix

| Defect ID | Severity | Description | Status | Target File(s) | Commit |
| :---: | :---: | :--- | :---: | :--- | :---: |
| **D-127** | High | Dual-source exchange mismatch, source family clustering, and tolerance asymmetries in actuals and logging pipelines. | **FIXED** | `opi/actuals.py`<br>`opi/log.py`<br>`opi/market.py`<br>`opi/outcomes.py`<br>`opi/stage_listing.py`<br>`opi/stage_preview.py`<br>`catalyst/opi_trigger/main.py` | `1ad2e0b` |
| **D-128** | Medium | Missing end-to-end alert lifecycle verification for Crystal Crop Protection and Mahanadi Coalfields. | **FIXED** | `tests/test_alert_lifecycle_simulation.py` | `277742b` |
| **D-129** | High | Duplicate Innovision entry in holdout test set and loose holdout string matching during retraining. | **FIXED** | `data/ipo_holdout_test.csv`<br>`opi/retrain.py`<br>`scripts/promote_forward_rows.py`<br>`.github/workflows/monthly_retrain.yml` | `9aa02e1` |
| **D-130** | High | GitHub Actions workflows floating tags, unpinned actions, and probe_sources overwriting Phase 15 artifacts. | **FIXED** | `.github/workflows/*.yml`<br>`scripts/probe_sources.py`<br>`opi/notify.py`<br>`catalyst/ENV_SETUP.md`<br>`scripts/verify_all.py` | `83acf36` |
| **D-131** | Medium | Unit tests making unmocked live network requests (~134 requests) causing test slowdown and external flakiness. | **FIXED** | `tests/conftest.py`<br>`opi/report.py` | `9834660` |
| **D-132** | Medium | Hollow test assertions and assertion swallowing in governance, integrity, and reporting suites. | **FIXED** | `tests/test_data_integrity.py`<br>`tests/test_dashboard.py`<br>`tests/test_reporting.py`<br>`tests/test_gmp_evidence.py`<br>`tests/test_actuals_pending.py`<br>`tests/test_part5_quality.py` | `9834660` |

---

## 3. Forward Cohort Status (n = 13 Verified)

The forward prediction log (`predictions/prediction_log.csv`) maintains 13 fully verified Mainboard IPO outcomes:

| Company | Listing Date | Issue Price | Actual Gain | Model Predicted Gain | Calibrated P(gain > 10%) | Last Bidding Day GMP | Status |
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

Upcoming active cohort:
- **Crystal Crop Protection Limited**: Bidding closes 2026-11-20; listing 2026-11-26. Fully tested under lifecycle simulation.
- **Mahanadi Coalfields Limited**: Bidding closes 2026-11-23; listing 2026-11-27. Fully tested under lifecycle simulation.

---

## 4. Empirical Verification Summary

### A. Test Suite Status
- **Full Suite Execution:** `pytest -q` executes all unit, integration, and lifecycle tests cleanly with 0 failures:
  `427 passed, 1 skipped in 41.68s`.
- **Working Tree Cleanliness:** `git status` verifies zero uncommitted files and zero test pollution artifacts across `predictions/`, `dashboard/`, `data/`, or `model/`.

### B. Repository Integrity (`verify_all.py`)
- Full verification executes with 0 failures:
  `SUMMARY: 89 pass, 2 warn, 0 fail`.
- Warnings represent intentional invariants:
  1. `gmp_sourced.csv has rows`: warns on 0 rows (reverted unverified historical backfill).
  2. `Phase 25: three required files`: active phase currently being finalized.

---

## 5. Final Verdict
Phase 25 is **COMPLETE and VERIFIED**. All remaining audit findings have been systematically remediated, validated with regression tests, and certified across the operational pipeline.
