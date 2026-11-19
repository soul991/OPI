# Phase 26 Initial Verification Log

Baseline assessment of repository state at `origin/main` (`59ea55d`) prior to Phase 26 remediations.

| Part | Component | Assessment | Status | Evidence / Initial Observations |
|---|---|---|---|---|
| **Part 1** | Brier Score & Conformal Coverage | Preregistered vs Supplementary evaluation & test naming | **FAIL** | `scripts/final_evaluation.py` only outputs preregistered $\mathbb{I}(y_i > 0)$ and 90% conformal coverage. Supplementary $P(\text{gain} > 10\%)$ and 80% conformal coverage block is absent. In `tests/test_final_evaluation.py`, `test_brier_score_evaluates_against_gain_gt_10` asserts `> 0.0` comparison. NaN misalignment and 0.1500 fallback need hardening. |
| **Part 2** | Master Audit Findings Ledger | Accuracy of commit hashes, tests, and honest status accounting | **FAIL** | Phase 25 report ledger contained rebased commit hashes (e.g. `b535d97`, `496b865`), tests needing reverse verification (revert -> fail), and audit findings from the Nov 18 audit that were unaddressed or partial (H-17 duplicate scrapers, M-9 manual input/dedup, M-13 gmp fallback, M-15 token limits, M-16 grounding metrics 4 fields, M-30 hardcoded timestamps). |
| **Part 3** | Retrain Pipeline Readiness | Policy conformance and promotion gating | **FAIL** | `opi/retrain.py` checks `cal_coverage < 0.70`, violating `docs/retraining_policy.md` Section 4 policy floor of 75% ($0.75$). Missing tests for 74%, 75%, 80% coverage, SHA-256 verification, and `--execute` enforcement. Full dry-run output matching `.github/workflows/monthly_retrain.yml` not recorded. |
| **Part 4** | Workflow Scheduling & Concurrency | Cron minute collision & dropped schedules | **FAIL** | `.github/workflows/daily.yml` (`0 6,14 * * *`), `notify.yml` (`0 6,14 * * *`), and `watchdog.yml` (`30 6,14 * * *`) use high-contention `:00` and `:30` minutes, causing GitHub Actions scheduler drops. Test preventing `:00` and `:30` crons is missing. |
| **Part 5** | Test Network Quarantine | Strict exception raising vs silent stubbing | **FAIL** | `tests/conftest.py` returns `MockOfflineResponse(status_code=404)` which acts as a silent stub. It does not raise an exception naming the URL, and does not intercept `socket.create_connection` or subprocess calls to `curl` and `gh`. `opi/report.py` has a hardcoded `OPI_ENV == "test"` branch for `gh`. |

---

### Phase Immutability & Model Integrity Baseline
- `git diff 59ea55d HEAD --stat -- phases/`: **CLEAN (0 diffs across Phases 1 to 25)**
- `git diff ee5c707 HEAD --stat -- model/*.joblib model/challengers/`: **CLEAN (0 diffs across all joblib files)**
- Active Champion Model: `v4.0.0-champion` (`model/ipo_model_phase4.joblib`), SHA-256 `335dd32d3ab3127de378316d64690b1a9bd6c2e8377859671916b1347e9b9069` (Unchanged).
