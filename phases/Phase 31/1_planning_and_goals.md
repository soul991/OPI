# Phase 31: Integration and Merge Readiness — Planning and Goals

**Branch:** `phase-31-merge-prep` (from `phase-30-remediation-4` at `525f64b`)  
**Gate Commit:** `phase31-gate-a` (`b9ce336`, preceded by Part 1 documentation commits `b64bfb9`, `7e9336a`, `5238a77`, `806093c`)  
**Authoritative Interpreter:** `.venv311/bin/python` (`Python 3.11.18`)  
**Strict Scope:** Integration and merge readiness only — zero new features, zero code edits outside verified documentation faults, zero `data/` or `model/registry.json` modifications, zero pushes, merges to `main`, tags, or PR creation.

## Goals
1. **Part 1 Complete (`phases/Phase 31/prev_phase_check.md`):** Verified clean git/worktree state, `.venv311` pytest (`701 passed`) and `verify_all.py` (`107 pass, 1 warn, 0 fail`), Phase 30 doc links/files, `D-141`/`D-161`–`D-164` commit alignment, code audit of all 8 open defects (`D-142` upgraded in docs to `Medium/High`), and `README.md` Section 1 secrets/env sync (`D-165`–`D-168`).
2. **Part 2 Main Divergence & Linearity Checks (Report Only):**
   - Measure `origin/main` divergence past `1e19ca4` (`12c273b`, `27df873`, `1b810ff`).
   - Run an isolated scratch trial-merge worktree of `origin/main` onto `phase-31-merge-prep` (never touching real branches), executing full `.venv311` `pytest -q`, full `scripts/verify_all.py`, full `model/registry.json` SHA-256 + `verified_joblib_load` verification (including `v4.3.0-202612`), `validate_evidence` on the promoted `Bombay Coated & Special Steels` row, and exact overlapping modified files analysis.
   - Verify strict linearity across `1e19ca4 -> phase-27 -> phase-28 -> phase-29 -> phase-30 -> phase-31-merge-prep` and verify every cited commit hash in `DEFECTS.md` and Phase 27–31 docs resolves on `phase-31-merge-prep`.
3. **Part 3 Fresh-Clone CI Run & Workflow Security Audit:**
   - Audit all `.github/workflows/*.yml` secrets, env vars, minimal `permissions:`, and YAML syntax (`PyYAML` / parser fallback).
   - Execute full CI-equivalent verification in a clean `/tmp` clone at the final `phase-31-merge-prep` commit using a fresh Python 3.11 virtualenv (`pip install --require-hashes -r requirements.lock`, `pytest -q`, `scripts/verify_all.py`).
4. **Part 4 Merge Package:**
   - Author `phases/Phase 31/PR_DESCRIPTION.md` (Phase 27–30 summaries, `A01`–`A13` final status table, `D-` numbers fixed, user-visible behavioral changes, and open defects ledger).
   - Author `phases/Phase 31/merge_checklist.md` (pre-merge fresh trial-merge commands, disabling/re-enabling scheduled workflows, merge method rules, manual `model-promotion` GitHub Environment setup, post-merge verification logs/artifacts for `daily.yml`, `monthly_retrain.yml`, and dry-run `model-promotion`, plus rollback procedure).
5. **Part 5 Closeout:**
   - Commit `2_building_and_execution.md`, `3_outcome_and_verdict.md`, and `report.md` (including `Phase 32 recommendation` ordered strictly by risk), re-run the Part 3 Step 1 fresh-clone CI verification on the final commit hash, run `.venv311` full `pytest` and `verify_all.py`, and stop for review.
