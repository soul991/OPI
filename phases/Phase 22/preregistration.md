# Phase 22: Preregistration

**Preregistration Protocol:** OPI Phase Protocol Version 2  
**Target Milestone:** Fix critical audit defects in Parts 1 to 4 and verify repository health.

---

## 1. Commit Policy & Sequencing

1. **Part 0**: Establish baseline verification, document rechecks, and register Phase 22 gates (`phase22-gate-a` and `phase22-preregistration`).
2. **Part 1**: Eliminate disk pollution from unit tests, fix daily workflow ordering, and replace CI calendar time-bombs before 2026-11-20. Commit: `feat(phase22): stop test pollution and CI breakage (Part 1)`.
3. **Part 2**: Fix `run_daily.py` error logging crash, wire validation gates, and fix `actuals.py` arbitration scope. Commit: `feat(phase22): fix pipeline crashes and add validation gate (Part 2)`.
4. **Part 3**: Fix Phase 21 alert system (staging in `notify.yml`, Catalyst config/SDK, dry-run state, preview features). Commit: `feat(phase22): fix phase 21 alert system (Part 3)`.
5. **Part 4**: Fix falsy-zero erasure in promotion script and repair 4 master dataset rows. Commit: `fix(phase22): fix data erasure bug and repair master rows (Part 4)`.
6. **Part 5**: Closeout verification, Phase 22 final report, and verification summary. Commit: `docs(phase22): closeout report and final verification (Part 5)`.

---

## 2. Immutable Boundaries

- Files under `phases/Phase 1/` through `phases/Phase 21/` remain untouched.
- `data/ipo_holdout_test.csv` and `model/*.joblib` remain untouched.
- No secrets or credentials committed or printed.

---

## 3. Verifiable Acceptance Criteria

| Workstream | Verifiable Check |
|---|---|
| **Part 1** | `pytest -q` leaves `git status` clean with 0 modified files in `predictions/` or `dashboard/`. `predictions/pre_listing_predictions.md` contains Crystal Crop Protection and 0 fake corporations. |
| **Part 2** | `tests/test_run_daily.py` (or new test) verifies `append_run_log` executes cleanly on scoring error. Validation gate tests reject invalid candidates. `opi/actuals.py` test verifies 2-of-3 arbitration with Chittorgarh Quote. |
| **Part 3** | `predictions/preview_log.csv` exists. `notify.yml` stages files independently. Catalyst config validates against schema. `test_notify.py` verifies dry-run does not write to CSV. `stage_preview.py` outputs `NO SUGGESTION` when required inputs are missing. |
| **Part 4** | Promotion test verifies `0.0` is preserved. `data/ipo_master.csv` rows for HD Fire, SMT, Tonbo, and Bonfiglioli have `fresh_issue_pct = 0.0`. `python scripts/audit_dataset.py` exits 0. |
