# Phase 26 Planning and Goals: Audit Ledger Reconciliation & Robustness Hardening

## 1. Executive Summary & Objective
Phase 26 addresses all feedback and remediation requirements following the initial audit closeout attempt in Phase 25. The scope focuses on:
1. Preregistered evaluation integrity: separating primary preregistered Brier/conformal metrics from model-aligned supplementary disclosures, eliminating fallback fabrication and NaN misalignment.
2. Complete audit ledger reconciliation: establishing ground-truth commit hashes and regression tests for all 79 findings, verifying failure on revert, and honest status accounting (FIXED, PARTIAL, OPEN).
3. Retrain pipeline readiness: enforcing the 75% calibration coverage policy floor from `docs/retraining_policy.md`, verifying SHA-256 checks and `--execute` enforcement, and capturing full workflow dry-run commands.
4. Off-peak schedule orchestration: shifting all workflow crons away from congested `:00` and `:30` minutes to avoid runner drops.
5. Strict network quarantine: upgrading `tests/conftest.py` from a silent 404 stub to strict exception raising on unmocked outbound traffic, blocking socket creation and curl/gh subprocess calls, and removing test bypasses in application code.
6. Supply chain verification and registry documentation hygiene: validating all 40-character commit SHAs in GitHub Actions workflows against the GitHub API and synchronizing the champion training window description in `model/registry.json`.

---

## 2. Governance & Invariance Rules
1. **Commit Cadence:** Strictly one git commit per logical phase part (`part1`, `part2`, `part3`, `part4`, `part5`, `part6`, `part7`).
2. **Prior Phase Immutability:** No modifications to any file under `phases/Phase 1` through `phases/Phase 25`.
3. **Model & Holdout Invariance:** Active champion model binary (`model/ipo_model_phase4.joblib` and `model/registry.json` champion metadata except description) and `data/ipo_holdout_test.csv` are strictly immutable.
4. **Zero Secret Leakage:** No tokens, API keys, or chat IDs committed or logged.
5. **Reverse Test Verification:** Every claimed fix must have a dedicated test that is demonstrated to fail when the fix is locally reverted.
6. **Test Isolation:** All unit tests must write strictly to `tmp_path`, make zero unmocked network calls, and leave `data/`, `model/`, `dashboard/`, and `predictions/` completely untouched.

---

## 3. Work Breakdown Structure

### Part 1: Brier Score & Conformal Coverage Architecture
- Files: `scripts/final_evaluation.py`, `tests/test_final_evaluation.py`
- Primary Table: Maintain strict adherence to Phase 13 preregistration ($\mathbb{I}(y_i > 0)$ and nominal 90% conformal coverage).
- Bug Fixes: Eliminate NaN row misalignment, replace 0.1500 fallback with explicit "not computable", handle $n_{\text{gmp}} = 0$ gracefully, and fix Core Cohort filter logic.
- Supplementary Block: Add clearly designated supplementary section for model-aligned metrics ($P(\text{gain} > 10\%)$ vs $\mathbb{I}(y_i > 10\%)$ and 80% empirical conformal coverage).
- Test Suite: Rename tests to reflect exact assertions; add hand-computed test cases.
- Questions: Log Option A vs Option B decision in `phases/Phase 26/questions.md`. Demote C-11 to PARTIAL.

### Part 2: Audit Findings Ledger Ground-Truth Reconciliation
- Files: `phases/Phase 26/report.md`
- Hash & Test Audit: Trace every ID (C-1..C-11, H-1..H-28, M-1..M-31, L-1..L-9) to its real fixing commit via `git log -S` and `git blame`.
- Reverse Verification: Revert fixes locally to prove test failure before restoring.
- Untouched Findings Audit: Account honestly for findings not fully resolved in prior phases (H-17 duplicate scrapers, M-9 manual input/dedup, M-13, M-15 rate limits, M-16 grounding metrics 4 fields, M-30 hardcoded timestamps, H-27, M-3).
- Demotions: Mark any unverified or test-less items as PARTIAL or OPEN.

### Part 3: Monthly Retraining Governance & Policy Floor Alignment
- Files: `opi/retrain.py`, `tests/test_retraining.py`, `phases/Phase 26/retrain_dry_run.txt`
- Policy Floor: Align calibration coverage floor to 75% ($0.75$) matching `docs/retraining_policy.md` Section 4 via a named constant.
- Tests: Add dedicated unit tests for 74% (rejected), 75% (passed), and 80% (passed) coverage.
- Promotion Gates: Add unit tests verifying artifact SHA-256 validation, `--execute` requirement, and guarantee that failed gates never modify `model/registry.json` or `model/promotions_log.csv`.
- Full Dry Run: Execute the exact multi-step command sequence from `.github/workflows/monthly_retrain.yml` into a temporary sandbox and capture complete console output in `retrain_dry_run.txt`.

### Part 4: Off-Peak Workflow Scheduling
- Files: `.github/workflows/daily.yml`, `.github/workflows/notify.yml`, `.github/workflows/watchdog.yml`, `.github/workflows/monthly_retrain.yml`, `tests/test_ci.py`
- Cron Adjustments: Move all workflows off `:00` and `:30` minutes to off-peak slots (e.g. `17 6,14 * * *` for daily, `21 6,14 * * *` for notify, `37 6,14 * * *` for watchdog).
- Watchdog Diagnostic: Confirm and document watchdog catching of schedule lag.
- Verification Test: Add a test asserting no workflow cron triggers on minute 0 or 30.

### Part 5: Hardened Test Network Quarantine
- Files: `tests/conftest.py`, `opi/report.py`, `tests/*`
- Strict Quarantine: Upgrade `safe_requests_get`, `safe_requests_post`, and `urllib.request.urlopen` to raise `RuntimeError("Unmocked outbound network call intercepted: <url>")`.
- Subprocess & Socket Guard: Block `socket.create_connection` and intercept `subprocess.run` / `Popen` calls targeting `curl` and `gh`.
- Application Decoupling: Remove `OPI_ENV == "test"` branch in `opi/report.py` for `gh run list` and inject it or mock it in test fixtures.
- Test Fixes: Ensure every test making requests provides an explicit mock. Add a test asserting that unmocked calls raise errors.

### Part 6: Supply Chain Integrity & Registry Documentation Synchronization
- Files: `.github/workflows/*.yml`, `model/registry.json`, `requirements.lock`
- Action SHA Validation: Verify all pinned GitHub Actions commit SHAs exist and match their tagged versions using the GitHub REST API (`gh api`).
- Registry Text Sync: Update champion description in `model/registry.json` from "pre-2022 issues" to "2010-01-04 to 2025-05-28" to match its actual `training_window`.
- Dependency Lockfile Verification: Confirm `requirements.lock` installs cleanly in a clean Python 3.11 virtual environment and tests pass.

### Part 7: Final Closeout & Verification
- Files: `phases/Phase 26/final_run.txt`, `phases/Phase 26/report.md`, `phases/Phase 26/questions.md`, `phases/Phase 26/3_outcome_and_verdict.md`
- Verification Suite: Run full `pytest -q` and `python scripts/verify_all.py` to completion, saving to `final_run.txt`.
- Remote Push: Push all commits to `origin/main` and await user review.
