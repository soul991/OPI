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

---

### Part 3 Verification: Retrain Readiness & Promotion Gating
- **Conformal Calibration Floor Aligned**: Defined `POLICY_CONFORMAL_CALIBRATION_FLOOR = 0.75` in `opi/retrain.py` and applied across training (`train_monthly_shadow_model`) and evaluation (`evaluate_shadow_promotions`).
- **Unit Tests Added**:
  - `tests/test_promotion.py::test_promotion_gate_coverage_thresholds`: 74% coverage rejected (`KEEP`), 75% coverage accepted (`PROMOTE`), 80% coverage accepted (`PROMOTE`).
  - `tests/test_retraining.py::test_train_monthly_shadow_model_coverage_floor_74_75_80`: 74% coverage raises `ValueError`, 75% and 80% pass cleanly.
  - `tests/test_retraining.py::test_conformal_calibration_floor_policy_constant`: Verifies policy constant is exactly 0.75.
- **Promotion Gates Validated**:
  - Outcome corrections applied (`test_promotion_gate_outcome_corrections_applied`).
  - Cooldown enforced (`test_promotion_cooldown_rejection`).
  - ECE delta <= 0.01 enforced (`test_promotion_gate_ece_delta_exceeded`).
  - Artifact SHA-256 integrity enforced (`test_promotion_gate_sha256_mismatch`).
  - `--execute` flag required for promotion (`test_promotion_gate_execute_required`).
  - Failed gates cannot change `registry.json` or `promotions_log.csv` (`test_failed_gate_cannot_change_registry_or_promotions_log`).
- **Retrain Workflow Dry Run Execution**:
  Full simulation of `.github/workflows/monthly_retrain.yml` commands run in isolated sandbox and logged to `phases/Phase 26/retrain_dry_run.txt` (27,842 bytes, all steps exit code 0).

---

### Part 4 Verification: Daily Schedule Off-Peak Crons & Watchdog
- **Crons Migrated to Off-Peak Minutes**:
  - `.github/workflows/daily.yml`: `17 6,14 * * *` (replaces `0 6,14 * * *`)
  - `.github/workflows/monthly_retrain.yml`: `17 0 1 * *` (replaces `0 0 1 * *`)
  - `.github/workflows/watchdog.yml`: `17 10 * * *` (replaces `0 10 * * *`)
  - `.github/workflows/canary.yml`: `17 3 * * 0` (replaces `0 3 * * 0`)
  - Shared concurrency groups (`opi-predictions-writer`, `cancel-in-progress: false`) preserved across daily and retrain workflows.
- **Watchdog Detection Mechanism for Skipped Daily Runs**:
  - `scripts/watchdog.py::check_scheduled_run_freshness(max_hours=36.0)` executes `gh run list --workflow daily.yml --event schedule --status success --limit 1 --json createdAt`.
  - It parses `createdAt` of the latest successful scheduled run into UTC timestamp `run_time`.
  - If a daily run is dropped or delayed beyond 36 hours (`delta_hours > 36.0`), it returns `False, f"Last successful scheduled daily run is STALE: {delta_hours:.1f}h ago (threshold is 36.0h)..."`.
  - In `run_watchdog()`, this failure sets the watchdog status to `FAIL` (exit code 1) and triggers `scripts/manage_alerts.py` to open an incident issue on GitHub.
- **Automated Verification Test**:
  - Added `tests/test_ci.py::test_no_workflow_cron_uses_minute_zero_or_thirty`.
  - Verified reverse failure: Reverting `daily.yml` to minute 0 immediately fails test with exit code 1.

---

### Part 5 Verification: Test Network Quarantine
- **Network Quarantine Hardened**:
  - `tests/conftest.py` upgraded: silent `MockOfflineResponse` replaced with explicit `RuntimeError` naming the requested URL for `requests.get`, `requests.post`, `requests.request`, and `urllib.request.urlopen`.
  - Added interception for raw sockets: `socket.create_connection` raises `RuntimeError` naming the destination address.
  - Added subprocess interceptor: commands invoking `curl` or `gh` raise `RuntimeError` naming the blocked binary.
- **`opi/report.py` Decoupled from `OPI_ENV`**:
  - Removed `if os.environ.get("OPI_ENV") != "test":` bypass from `get_last_cloud_run_time()`.
  - Injected optional `runner` parameter (defaulting to `subprocess.run`). When unmocked in tests, the subprocess interceptor safely blocks `gh`, allowing the fallback reader to operate without test environment pollution.
- **Dedicated Guard Suite**:
  - Added `tests/test_network_guard.py` verifying that unmocked calls to `requests.get`, `requests.post`, `urllib.request.urlopen`, `socket.create_connection`, `curl`, and `gh` all raise explicit `RuntimeError` with destination details.
  - Verified reverse failure: Reverting `conftest.py` causes `tests/test_network_guard.py` to immediately fail with exit code 1.

---

### Part 6 Verification: Small Checks & Dependency Lockfile
- **Pinned GitHub Action SHAs Validated via GitHub API**:
  - `actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683`: Commit message `Prepare 4.2.2 Release`, verified matching `refs/tags/v4.2.2`.
  - `actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065`: Commit message `Bump ts-jest from 29.1.2 to 29.3.2`, verified matching `refs/tags/v5.6.0`.
  - `actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02`: Commit message `Merge pull request #685...`, verified matching `refs/tags/v4.6.2`.
- **Registry Description Text Synchronized**:
  - Updated `model/registry.json` champion description to: `"Production HistGradientBoostingRegressor + calibrated HistGradientBoostingClassifier trained on 2010-01-04 to 2025-05-28 issues with Platt scaling"`.
  - Champion metadata invariant preserved: `sha256` (`335dd32d...`), `artifact_path` (`model/ipo_model_phase4.joblib`), and `champion: true` remain 100% byte-identical.
- **Clean Python 3.11 Venv Installation & Full Pytest Pass**:
  - Clean Python 3.11 venv initialized at `/tmp/py311_venv`.
  - Installed lockfile: `pip install -r requirements.lock` exited with code 0.
  - Full test suite execution: `/tmp/py311_venv/bin/pytest -q` resulted in `449 passed, 1 skipped, 13 warnings in 26.46s` (exit code 0).


