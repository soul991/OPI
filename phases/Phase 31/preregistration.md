# Phase 31 Preregistration: Acceptance Criteria and Non-Edit Boundaries

## Acceptance Criteria
1. **Documentation & Defect Register Integrity:**
   - `DEFECTS.md` and `phases/Phase 30/open_defects.md` accurately reflect `D-161` (`5423abb`), `D-142` (`Medium/High`, `OPEN`, both live `opi/actuals.py` bugs stated), `D-152` (`10 of 12 promoted rows`), `D-013`, `D-026`, `D-140`, and `README.md` environment/secrets parity (`D-165`–`D-168`).
   - All Python test and source files outside existing tests/code remain untouched (`0` code edits in `opi/`, `app/`, `model/`, `scripts/`, `tests/`).
2. **Merge Readiness & Stack Integrity (Report Only on `origin/main`):**
   - Scratch trial merge (`phase-31-merge-prep` + `origin/main`) completes cleanly inside a temporary worktree (removed immediately after testing) with exact full `.venv311` `pytest -q` and `scripts/verify_all.py` results, `model/registry.json` SHA-256/`verified_joblib_load` results (`0` unexpected `ModelIntegrityError`), and `Bombay Coated & Special Steels` `validate_evidence` outcome recorded verbatim.
   - Branch stack `1e19ca4 -> phase-27-remediation-1 -> phase-28-remediation-2 -> phase-29-remediation-3 -> phase-30-remediation-4 -> phase-31-merge-prep` verified strictly linear; cited hashes checked across `DEFECTS.md` and Phases 27–31 docs.
3. **Final Fresh-Clone CI Verification & Local Gate:**
   - On the final `phase-31-merge-prep` commit with zero subsequent commits, a fresh `/tmp` git clone installed into a fresh Python 3.11 venv via `pip install --require-hashes -r requirements.lock` passes `pytest -q` (`0` failed, `0` skipped) and `scripts/verify_all.py` (`0` fail).
   - Final `.venv311/bin/python -m pytest -p no:cacheprovider -q` and `.venv311/bin/python scripts/verify_all.py` pass with `0` failures and `0` skipped tests after closeout.
4. **Deliverables Present & Boundaries Preserved:**
   - `phases/Phase 31/` contains `prev_phase_check.md`, `1_planning_and_goals.md`, `preregistration.md`, `PR_DESCRIPTION.md`, `merge_checklist.md`, `2_building_and_execution.md`, `3_outcome_and_verdict.md`, and `report.md` (with `Phase 32 recommendation` ordered strictly: `D-142`, `D-140`, `D-152`, `D-026`, `D-013`, `D-096`, `D-143`, `D-151`).
   - Protected paths (`data/`, legacy `data/evidence/`, `model/registry.json`, `phases/Phase 13/preregistration_final_eval.md`, `.github/workflows/`) remain unmodified; no merges, pushes, tags, PRs, or Phase 32 edits occur.
