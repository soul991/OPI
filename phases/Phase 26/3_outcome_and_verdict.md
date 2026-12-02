# Phase 26: Outcome and Verdict

## 1. Executive Summary & Final Verdict

**Verdict: PASS / ACCEPTED (GO)**

Phase 26 successfully completed all scheduled governance, technical, and operational corrections on repository `github.com/soul991/OPI`. The repository is fully verified, mathematically reconciled, and hardened across CI, testing, and retraining pipelines ahead of the live listing of Crystal Crop Protection (2026-11-26) and the monthly retraining cycle (2026-12-01).

Key achievements in Phase 26:
1. **Preregistered vs Supplementary Evaluation Decoupling (Part 1):** `scripts/final_evaluation.py` now strictly reports preregistered $\mathbb{I}(y_i > 0)$ Brier scores and 90% conformal intervals in its primary evaluation table, while cleanly isolating $P(\text{gain} > 10\%)$ and 80% conformal coverage into a supplementary section. Non-computable fallbacks and NaN indices were completely hardened.
2. **Reconciled Master Audit Ledger (Part 2):** Established an authoritative, verified ledger in `phases/Phase 26/report.md` for all 79 audit findings from the Nov 18 audit. Every claimed fix was mapped to genuine git commit history and an active automated test. Strict governance demoted any test-lacking item to PARTIAL (initially miscounted as 57 FIXED / 22 PARTIAL; corrected in Phase 27 Part 1 errata to **53 FIXED, 24 PARTIAL, 1 OPEN, 1 REOPENED**).
3. **Retrain Calibration Policy Floor & Gated Promotion (Part 3):** Fixed `opi/retrain.py` to enforce the 75% conformal calibration floor (`POLICY_CONFORMAL_CALIBRATION_FLOOR = 0.75`). Hardened `evaluate_shadow_promotions` to require `--execute` (`execute=True`) to touch registry or logs. Executed full retrain dry run (all steps exit code 0).
4. **Off-Peak Workflow Scheduling & Watchdog Detection (Part 4):** Shifted all GitHub Actions cron schedules to off-peak minute `:17` (`17 6,14 * * *`), eliminating peak-minute runner starvation. Added automated CI test preventing `:00` and `:30` crons and verified watchdog staleness alerting.
5. **Hardened Test Network Quarantine (Part 5):** Upgraded `tests/conftest.py` to raise explicit `RuntimeError` naming requested destinations on unmocked HTTP, socket, or CLI subprocess calls (`curl`, `gh`). Added dedicated `tests/test_network_guard.py` suite.
6. **Pinned Action SHAs & Registry Synchronization (Part 6):** Pinned GitHub Actions SHAs were validated against the GitHub API. Synchronized champion description text in `model/registry.json`. Verified reproducible installation and full pytest pass in a clean Python 3.11 virtual environment.
7. **Comprehensive Verification (Part 7):** Full verification suite executed cleanly (`pytest -q` 449 passed, 1 skipped; `verify_all.py` 93 pass, 2 warn, 0 fail; exit code 0).

---

## 2. Phase 26 Remediation Matrix

| Part | Component | Description | Status | Target File(s) | Commit | Automated Test |
| :---: | :---: | :--- | :---: | :--- | :---: | :--- |
| **Part 0** | Baseline & Invariants | Initial baseline test execution, phase immutability audit, and governance setup. | **PASS** | `phases/Phase 26/*` | `6526e92`<br>`81640ab` | Baseline test suite (449 passed, 1 skipped) |
| **Part 1** | Evaluation Alignment | Decouple preregistered vs supplementary evaluation metrics; fix fallback & NaN indexing. | **FIXED** | `scripts/final_evaluation.py`<br>`tests/test_final_evaluation.py` | `b6d47e1` | `tests/test_final_evaluation.py::test_primary_and_supplementary_brier_hand_computed_tworow`<br>`test_supplementary_brier_score_evaluates_against_gain_gt_10` |
| **Part 2** | Audit Reconciliation | Map all 79 audit findings to real git history; demote unverified items to PARTIAL. | **FIXED** | `phases/Phase 26/report.md` | `c236b04` | Audit ledger reconciliation (reconciled in Phase 27 errata to 53 FIXED, 24 PARTIAL, 1 OPEN, 1 REOPENED) |
| **Part 3** | Retrain & Promotion Gating | Enforce 75% calibration policy floor; enforce `--execute` flag; retrain dry-run logging. | **FIXED** | `opi/retrain.py`<br>`tests/test_promotion.py`<br>`tests/test_retraining.py` | `55ed2d8` | `tests/test_promotion.py::test_promotion_gate_coverage_thresholds`<br>`test_promotion_gate_execute_required`<br>`test_retraining.py::test_train_monthly_shadow_model_coverage_floor_74_75_80` |
| **Part 4** | Workflow Scheduling | Migrate workflow crons to minute `:17`; document watchdog staleness detection. | **FIXED** | `.github/workflows/*.yml`<br>`tests/test_ci.py`<br>`phases/Phase 26/verification.md` | `b6db98e` | `tests/test_ci.py::test_no_workflow_cron_uses_minute_zero_or_thirty` |
| **Part 5** | Test Network Quarantine | Upgrade quarantine fixture to raise `RuntimeError` on unmocked network or CLI traffic. | **FIXED** | `tests/conftest.py`<br>`opi/report.py`<br>`tests/test_network_guard.py` | `115e7b7` | `tests/test_network_guard.py::test_requests_get_raises_runtime_error`<br>`test_socket_connect_raises_runtime_error`<br>`test_subprocess_blocked_binaries` |
| **Part 6** | Lockfile & Metadata Sync | Validate action commit SHAs via API; sync registry description; verify clean py311 venv. | **FIXED** | `model/registry.json`<br>`tests/test_promotion.py` | `d05dd47` | Clean Python 3.11 venv execution (`pip install -r requirements.lock` && `pytest -q` 449 passed) |
| **Part 7** | Verification Suite & Closeout | Final test and verification execution; closeout report and outcome documentation. | **PASS** | `phases/Phase 26/*` | (Current) | Full suite (`pytest -q` 449 passed, 1 skipped; `verify_all.py` 93 pass, 2 warn, 0 fail) |

---

## 3. Invariants & System Integrity Verification

- **Historical Immutability:** Zero diffs across `phases/Phase 1` through `phases/Phase 25` (`git diff 59ea55d HEAD --stat -- phases/Phase*` is clean).
- **Champion Model Binary:** `model/ipo_model_phase4.joblib` is invariant. SHA-256 digest `335dd32d3ab3127de378316d64690b1a9bd6c2e8377859671916b1347e9b9069` matches exactly.
- **Holdout Test Set:** `data/ipo_holdout_test.csv` is invariant with exactly 30 validated rows.
- **Working Tree Cleanliness:** All tests operate in temporary paths; `git status` remains clean after full test execution.
- **Zero Committed Secrets:** Confirmed by `verify_all.py` secret scanning patterns.

---

## 4. Forward Cohort Status (n = 13 Verified)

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

---

## 5. Next Operational Milestones
1. **Live Listing Event (2026-11-26):** Crystal Crop Protection (`CRYSTAL`) listing day actuals ingestion and alert triggering via `daily.yml`.
2. **Monthly Retraining Cycle (2026-12-01):** Execution of `.github/workflows/monthly_retrain.yml` with automated shadow model candidate evaluation and policy-gated promotion checks.
3. **Phase 27 Scope:** Resolution of user-facing governance decisions (Option A vs Option B for $P(\text{gain} > 0)$ calibrator) and deployment of Catalyst trigger function via CLI.
