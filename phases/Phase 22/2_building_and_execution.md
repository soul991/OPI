# Phase 22: Building and Execution

## 1. Overview of Execution
Phase 22 addressed critical and time-sensitive defects discovered during the full codebase audit on 2026-11-18. Work was executed in strict sequential order across Parts 0 through 5, with each part verified before committing.

---

## 2. Detailed Execution by Part

### Part 0: Re-Verify Previous Phases
- Synchronized local repository with `origin/main` via `git pull --rebase`.
- Executed baseline test suite (`pytest -q`) and verification suite (`python scripts/verify_all.py`), recording full diagnostic output to `phases/Phase 22/baseline.txt`.
- Audited Phase 21 notification infrastructure:
  - Checked `gh run list --workflow notify.yml`: no runs had executed after 2026-11-14.
  - Inspected `predictions/alerts_sent.csv`: Crystal Crop Protection was missing.
  - Discovered `predictions/preview_log.csv` was missing on `origin/main`, breaking the `git add` step in `notify.yml`.
  - Discovered invalid schema in `catalyst/opi_trigger/catalyst-config.json` and Node.js callback references in `main.py`.
- Audited Phases 1 through 20 health:
  - Found fake corporations (`Distinct Dates Corp`, `Same Dates Corp`) polluting `predictions/pre_listing_predictions.md`.
  - Found live bidding-open IPO `Crystal Crop Protection` stripped from `dashboard/index.html`.
  - Found `fresh_issue_pct = NaN` for rows 731, 734, 735, 736 in `data/ipo_master.csv`.
- Documented all checks in `phases/Phase 22/verification.md`.
- Preregistered Phase 22 remediation scope in `phases/Phase 22/preregistration.md` (commits `3c5a70e` and `6221b97`).

---

### Part 1: Stop Test Pollution and CI Breakage
- **Files Modified:** `tests/test_pre_listing.py`, `tests/test_dashboard.py`, `tests/test_forward_mae.py`, `.github/workflows/daily.yml`, `tests/test_daily_agent.py`, `tests/test_research_agent_schema.py`, `tests/test_market_evidence_job.py`, `tests/test_watchdog.py`.
- **Changes Applied:**
  1. Redirected all dashboard and pre-listing markdown rendering in test fixtures to `tmp_path`.
  2. In `tests/test_watchdog.py`, corrected mock targets from `opi.report.render_dashboard_html` to `opi.run_daily.render_dashboard_html` to eliminate hidden live dashboard mutation during pipeline tests.
  3. Re-ordered `.github/workflows/daily.yml` to execute `pytest` and `verify_all.py` *before* the generate-and-commit step.
  4. Gated commit/push on `steps.verify_all.outcome == 'success'`.
  5. Preserved failure diagnostics so `step_output.txt` is not overwritten prior to `alert_on_failure`.
  6. Replaced hardcoded listing dates (`2026-11-20`, `2026-11-25`) in test fixtures with relative date calculations (`date.today() + timedelta(days=N)`).
  7. Regenerated clean production artifacts: `predictions/pre_listing_predictions.md` and `dashboard/index.html` with `Crystal Crop Protection` present and zero test fixtures.
- **Verification:** `pytest -q` passed and `git status` confirmed clean working tree without pollution under `predictions/` or `dashboard/`.
- **Commit:** `6863d50` `feat(phase22): stop test pollution and CI breakage (Part 1)`

---

### Part 2: Fix Pipeline Crashes and Add Validation Gate
- **Files Modified:** `opi/run_daily.py`, `scripts/score_ipo.py`, `opi/actuals.py`, `tests/test_opi_pipeline.py`, `tests/test_actuals.py`.
- **Changes Applied:**
  1. Fixed crash in `opi/run_daily.py:163`: replaced invalid `str(score_err, run_log_path=target_run_log)` with `str(score_err)`. Added error recovery test ensuring pipeline logs scoring failures to `run_log.csv` and proceeds to outcomes and dashboard generation.
  2. Connected forward row validation gates in `scripts/score_ipo.py` and `opi/run_daily.py`:
     - Invoked `validate_candidate_for_forward_logging`, `validate_timing_and_leakage`, and `validate_ipo_features` prior to logging any row as `FORWARD`.
     - Non-compliant rows (pre-close, all-NaN features, SME, or leaked GMP) are logged to `run_log.csv` with reason and excluded from `prediction_log.csv`.
     - Added comprehensive regression tests in `tests/test_opi_pipeline.py` covering all 4 rejection categories.
  3. Fixed `UnboundLocalError` in `opi/actuals.py:1460`: moved `primary_exchange` assignment prior to first use in `preferred_exchange` lookup, replaced bare `except Exception: pass` with structured logger warning, and added regression test for Chittorgarh Quote arbitration in `tests/test_actuals.py`.
- **Verification:** All new regression tests pass; `verify_all.py` reports green status.
- **Commit:** `5cdf59b` `feat(phase22): fix pipeline crashes and add validation gate (Part 2)`

---

### Part 3: Fix Phase 21 Alert System
- **Files Modified:** `predictions/preview_log.csv`, `.github/workflows/notify.yml`, `catalyst/opi_trigger/catalyst-config.json`, `catalyst/opi_trigger/main.py`, `opi/notify.py`, `opi/stage_preview.py`, `opi/alert_state.py`, `tests/test_catalyst.py`, `tests/test_stage_preview.py`, `tests/test_ci.py`.
- **Changes Applied:**
  1. Created `predictions/preview_log.csv` with schema header row to prevent `git add` failures in CI.
  2. Updated `.github/workflows/notify.yml`:
     - Isolated git add commands for each tracking artifact.
     - Moved verification and pytest steps *before* Telegram notification dispatch.
     - Added non-zero exit on retry exhaustion and `git rebase --abort` cleanup between push attempts.
     - Added `git checkout -- .` and `git clean -fd` to ensure clean rebase state during git push retries.
  3. Fixed Zoho Catalyst configuration and function runtime:
     - Structured `catalyst/opi_trigger/catalyst-config.json` with standard Python 3.10 `deployment` and `execution` blocks.
     - Rewrote `catalyst/opi_trigger/main.py` entrypoint to invoke Python SDK `context.close_with_success()` and `context.close_with_failure()`.
  4. Fixed `dry_run` idempotency: prevented `alerts_sent.csv` and `preview_log.csv` from being created or updated during dry runs.
  5. Fixed `opi/stage_preview.py`: removed hardcoded `n_listed=13` and synthetic dummy data; integrated live web scraping and conformal prediction evaluation with strict Regime C (`NO SUGGESTION`) fallback when data is unavailable.
- **Verification:**
  - 10/10 tests in `tests/test_catalyst.py` pass.
  - Manual GitHub Actions Run 1 (`44446863175`): stage `announce` succeeded, dispatched 2 alerts (Mahanadi Coalfields and Crystal Crop Protection), committed rows to `predictions/alerts_sent.csv` (`c77db43`).
  - Manual GitHub Actions Run 2 (`44450567233`): stage `announce` succeeded, dispatched 0 alerts, confirmed zero duplicate entries.
- **Commit:** `cab92a5` `feat(phase22): fix Phase 21 alert system (Part 3)`

---

### Part 4: Fix Data Erasure Bug and Repair Master Rows
- **Files Modified:** `scripts/promote_forward_rows.py`, `tests/test_governance.py`, `data/ipo_master.csv`, `tests/test_watchdog.py`.
- **Changes Applied:**
  1. Refactored `scripts/promote_forward_rows.py`: replaced `value or ""` with `_clean_val(v)` helper that preserves `0.0` and `0` without erasing to empty string / `NaN`.
  2. Added regression test `test_promote_forward_rows_preserves_zero_fresh_issue_pct` to `tests/test_governance.py` verifying that numeric zero values survive promotion into master CSV.
  3. Confirmed ground truth evidence in `predictions/prediction_log.csv` for 4 target issues:
     - HD Fire Protect Limited (Row 731): `fresh_issue_pct = 0.0`, `ofs_pct = 100.0`
     - Sahajanand Medical Technologies Limited (Row 734): `fresh_issue_pct = 0.0`, `ofs_pct = 100.0`
     - Tonbo Imaging India Limited (Row 735): `fresh_issue_pct = 0.0`, `ofs_pct = 100.0`
     - Bonfiglioli Transmissions Limited (Row 736): `fresh_issue_pct = 0.0`, `ofs_pct = 100.0`
  4. Repaired rows 731, 734, 735, 736 in `data/ipo_master.csv` to `0.0` for `fresh_issue_pct`.
  5. Fixed hidden dashboard write leak in `tests/test_watchdog.py` by targeting `opi.run_daily.render_dashboard_html`.
- **Verification:**
  - `pytest tests/test_governance.py -q` passed (4 passed).
  - `python scripts/audit_dataset.py` passed with 0 unresolved violations.
- **Commit:** `42bbe79` `fix(phase22): fix data erasure bug, repair master rows, and eliminate test leak (Part 4)`

---

### Part 5: Closeout and Final Verification
- Executed full pytest suite (`pytest -q`): 348 passed, 1 skipped in 196.40s.
- Executed complete verification suite (`python scripts/verify_all.py`): 90 passed, 0 failed.
- Confirmed zero untracked/modified files after all test runs.
- Authored final Phase 22 documentation and summary report.
