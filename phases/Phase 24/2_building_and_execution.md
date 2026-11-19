# Phase 24: Building and Execution

## 1. Overview of Execution
Phase 24 resolved the remaining medium-term audit defects identified during the full codebase audit on 2026-11-18, ahead of the $n=30$ forward evaluation milestone and the monthly retraining cycle on 2026-12-01. All remediation work was executed strictly sequentially across Parts 0 through 5 under test-driven discipline, adhering to core repository invariants:
- Zero edits to `phases/Phase 1` through `phases/Phase 23` (immutable historical record).
- Zero modifications to `data/ipo_holdout_test.csv` or `model/*.joblib`.
- Current champion model retained with zero unauthorized role or weight changes.
- All secrets strictly protected (zero credentials printed or committed).
- Every fix accompanied by an isolated regression test writing exclusively to `tmp_path`.
- No live network requests during test runs.

---

## 2. Detailed Execution by Part

### Part 0: Gate A Baseline & Preregistration
- Synchronized local repository with `origin/main` at commit `ee5c707`.
- Executed baseline test suite (`pytest -q`, 372 passed, 1 skipped) and verification suite (`python scripts/verify_all.py`, 92 pass, 1 warn, 0 fail), saving full diagnostic logs to `phases/Phase 24/baseline.txt`.
- Authored initial governance documents:
  - `phases/Phase 24/1_planning_and_goals.md`: scoped objectives for evaluation math, operational monitoring, daily orchestration, and documentation.
  - `phases/Phase 24/preregistration.md`: pre-registered exact hypotheses, mathematical formulas, and acceptance criteria for all targeted defects.
  - `phases/Phase 24/verification.md`: established verification plan and baseline metric states.
  - `phases/Phase 24/questions.md`: logged open operator environment actions.
- **Commits:**
  - `e51d4ee` `phase24-gate-a`
  - `a3627aa` `phase24-preregistration`

---

### Part 1: Evaluation Pipeline & Metric Mathematics Integrity (D-122)
- **Files Modified:** `scripts/final_evaluation.py`, `scripts/log_prediction.py`, `scripts/forward_postmortem.py`, `tests/test_final_evaluation.py`.
- **Changes Applied:**
  1. **Brier Score Authoritative Target:** In `scripts/final_evaluation.py`, corrected the binary truth evaluation for Platt-calibrated probability $P(\text{gain} > 10\%)$ from `actual_gain_pct > 0.0` to `actual_gain_pct > 10.0`. Evaluating against $0.0$ evaluated direction of pop rather than pop exceeding 10%, causing false Brier scores of 0.41 vs true 0.81.
  2. **Elimination of Fabricated Probabilities:** Replaced the synthetic `0.1500` fallback for missing probabilities with explicit exclusion from Brier scoring, returning `"N/A"` if no valid probabilities exist.
  3. **Index & Row Alignment:** Corrected vector slicing in Brier computation (`act_dir[:len(probs)]`), replacing it with joint boolean masking `df[prob_col].notna() & df["actual_gain_pct"].notna()` so NaNs in intermediate rows never shift subsequent rows.
  4. **Division by Zero / Crash Prevention:** Added safe guards for cohorts with zero GMP quotes (`n_gmp == 0`), preventing `TypeError` on string formatting of `NoneType`.
  5. **Conformal Mislabeled Coverage:** Corrected report output labeling from 90% to 80% conformal coverage, matching active model registry metadata, and eliminated hardcoded `±14.2%` nominal interval assumption.
  6. **UnboundLocalError & Model Versioning:** In `scripts/log_prediction.py`, resolved `UnboundLocalError: now_iso` when logging custom paths, and populated `model_version` from active champion registry metadata.
  7. **Forward Postmortem Path & Handling:** In `scripts/forward_postmortem.py`, added `--output` argument defaulting to `docs/postmortem_report.md` (never writing to immutable `phases/Phase 12/`), incorporated `predictions/outcome_corrections.csv`, and handled No-GMP IPO cohorts cleanly.
- **Regression Tests Added:**
  - `tests/test_final_evaluation.py::test_brier_score_evaluates_against_gain_gt_10`
  - `tests/test_final_evaluation.py::test_evaluate_cohort_zero_gmp_does_not_crash`
  - `tests/test_final_evaluation.py::test_brier_score_row_alignment_with_nans`
- **Commit:** `527e890` `feat(phase24): evaluation pipeline math integrity and brier score correction (Part 1)`

---

### Part 2: Operational Monitoring & Watchdog Diagnostics Hardening (D-123, D-124)
- **Files Modified:** `scripts/record_schedule_lag.py`, `scripts/watchdog.py`, `tests/test_watchdog.py`.
- **Changes Applied:**
  1. **Schedule Lag Missing Import:** In `scripts/record_schedule_lag.py`, replaced undefined `pd.Timedelta(days=1)` with standard library `- timedelta(days=1)` from `datetime`, preventing runtime `NameError` on runs starting before 06:00 UTC.
  2. **Schedule Lag Empty Run Guard:** Added check `if not records` in `generate_markdown` to prevent `ZeroDivisionError: division by zero` when Actions returns zero completed runs.
  3. **Schedule Lag Output Argument:** Added `--output` CLI argument defaulting to `docs/actions_schedule_lag.md`, preventing writes to immutable `phases/Phase 12/actions_schedule_lag.md`.
  4. **Watchdog Permanent Failure Trap:** In `scripts/watchdog.py::check_unlogged_closing_ipos`, if an unlogged listed IPO has already been recorded in `predictions/missed_forward.csv` (i.e. `record_missed_forward` returns `False`), appended to `warnings` instead of `urgent_issues`, allowing subsequent watchdog runs to pass with a warning rather than permanently trapping the CI pipeline in failure.
  5. **Watchdog Parameter Forwarding:** Forwarded `current_date=current_date` from `run_overdue_and_coverage_check` into `check_unlogged_closing_ipos`, ensuring historical evaluation dates govern coverage audits.
- **Regression Tests Added:**
  - `tests/test_watchdog.py::test_already_recorded_missed_forward_does_not_fail_watchdog`
  - `tests/test_watchdog.py::test_run_overdue_and_coverage_check_passes_current_date`
  - `tests/test_watchdog.py::test_record_schedule_lag_before_6am`
  - `tests/test_watchdog.py::test_record_schedule_lag_empty_runs`
- **Commit:** `18d77b1` `fix(phase24): operational monitoring and watchdog diagnostics hardening (Part 2)`

---

### Part 3: Daily Pipeline Orchestration & Ingestion Robustness (D-125, D-126)
- **Files Modified:** `opi/log.py`, `scripts/score_ipo.py`, `opi/run_daily.py`, `opi/discover.py`, `tests/test_forward_log.py`, `tests/test_discover.py`.
- **Changes Applied:**
  1. **Feature Snapshot Sequence Serialization:** In `opi/log.py::serialize_features_snapshot`, checked `v is None` and sequence types (`list, tuple, dict, np.ndarray, pd.Series`) prior to `pd.isna(v)`, eliminating `ValueError: The truth value of an array with more than one element is ambiguous`.
  2. **Prediction Log Custom Path Parameter:** In `opi/log.py::append_prediction_log`, added `log_path: Optional[Path] = None` argument and isolated model version logging to `log_path.parent / "model_versions.csv"` when custom paths are specified.
  3. **Scoring Function Parameter Propagation:** In `scripts/score_ipo.py::score_and_log_ipo`, accepted `log_path`, `run_log_path`, and `run_id`, forwarding them to `append_prediction_log` and `append_run_log`, and suppressed dashboard rendering when custom test paths are provided.
  4. **Daily Runner Path Forwarding & Error Isolation:** In `opi/run_daily.py`, forwarded `log_path=target_log`, `run_log_path=target_run_log`, and `run_id=run_id` into `score_and_log_ipo`. Handled `cand_status == "MANUAL_INPUT"` gracefully. Wrapped Step 2 actuals recording in `try...except` to log warnings on fetch errors without crashing subsequent steps. Suppressed dashboard file regeneration when running against non-production log paths.
  5. **Discovery Name Word-Boundary Anchoring:** In `opi/discover.py::is_company_in_master`, required word-boundary anchoring (`n.startswith(norm_m + " ")` or `norm_m.startswith(n + " ")` or `n == norm_m`), preventing false positive prefix collisions on distinct entities (e.g. `Inox Green Energy` matching `Inox Wind`).
  6. **Overview Listing Date Extraction:** In `opi/discover.py::confirm_listing_date_from_overview`, prioritized parsing HTML tables via `parse_listing_date_from_overview_html` before falling back to snapshot filename date prefixes, preventing snapshot discovery dates from masking scheduled listing dates.
- **Regression Tests Added:**
  - `tests/test_forward_log.py::test_serialize_features_snapshot_handles_lists_and_sequences`
  - `tests/test_forward_log.py::test_append_prediction_log_with_custom_log_path`
  - `tests/test_discover.py::test_is_company_in_master_word_boundaries`
  - `tests/test_discover.py::test_confirm_listing_date_prefers_html_over_filename_prefix`
- **Commit:** `0330d68` `feat(phase24): daily pipeline orchestration and ingestion robustness (Part 3)`

---

### Part 4: Documentation Harmonization & Defect Register
- **Files Modified:** `DEFECTS.md`, `docs/RUNBOOK.md`, `docs/retraining_policy.md`, `docs/AUTOPILOT.md`.
- **Changes Applied:**
  1. **Conformal Coverage Standardization:** Updated `docs/RUNBOOK.md` to reference 80% nominal conformal coverage (acceptance band $[75.0\%, 95.0\%]$), harmonizing with model registry metadata and code implementation.
  2. **Retraining Execution Policy:** Clarified `--execute` CLI gating in `docs/retraining_policy.md` and `docs/AUTOPILOT.md`.
  3. **Defect Register Updates:** Added formal entries for D-122, D-123, D-124, D-125, and D-126 to `DEFECTS.md`, marking all as FIXED with exact regression test references.
- **Commit:** `03be395` `docs(phase24): documentation harmonization, defect register, and hygiene (Part 4)`
