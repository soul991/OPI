# Phase 31 Building and Execution

**Branch:** `phase-31-merge-prep` (from `phase-30-remediation-4` at `525f64b`)  
**Authoritative Interpreter:** `.venv311/bin/python` (`Python 3.11.18`)  
**Scope:** Integration, stack & divergence audit, fresh-clone CI verification, and merge-package preparation (`0` new features, `0` `.py` edits, `0` edits to `data/`, legacy `data/evidence/`, `model/registry.json`, `.github/workflows/`, or `phases/Phase 13/preregistration_final_eval.md`).

## Execution Sequence

1. **Part 1 — Verify Phase 30 & Fix Documentation Faults:**
   - Verified clean tree, single root worktree, zero leftover scratch branches, `.venv311` pytest (`701 passed, 14 warnings in 35.79s`), `scripts/verify_all.py` (`107 pass, 1 warn, 0 fail`), and zero stray directories in `phases/Phase 30/`.
   - Audited `D-141` and `D-161`–`D-164` via `git show --stat` and AST nodeid verification, and audited all 8 unresolved items in `phases/Phase 30/open_defects.md` directly against source code and manifests.
   - Committed each documentation correction cleanly prior to `phase31-gate-a`:
     - `b64bfb9` (`D-165`): fixed `D-161` parenthetical in `DEFECTS.md` (removed `predictions/preview_log.csv` not modified by `5423abb`).
     - `7e9336a` (`D-166`): upgraded `D-142` severity to `Medium/High` (status `OPEN`), documenting both live comma bugs in `opi/actuals.py` (`_extract_table_open` at line `209` and `parse_source_value_metadata` at lines `409-413`, `449-453`) in `DEFECTS.md` and `phases/Phase 30/open_defects.md`.
     - `5238a77` (`D-167`): aligned `D-152` count (`10 of 12 promoted rows (731..742) drift vs manifest prices`) in `DEFECTS.md` and `phases/Phase 30/open_defects.md`, and corrected inaccurate `D-013`, `D-026`, and `D-140` notes in `phases/Phase 30/open_defects.md` (statuses preserved).
     - `806093c` (`D-168`): synchronized `README.md` Section 1 with all workflow secrets, `OPI_LLM_PROVIDER` default `openrouter`, and workflow-unused `GEMINI_API_KEY` note without creating `.env.example`.
   - Committed `phases/Phase 31/prev_phase_check.md` + verified hashes on `D-165`–`D-168` in `DEFECTS.md` as `phase31-gate-a` (`b9ce336`), then committed `phases/Phase 31/1_planning_and_goals.md` and `phases/Phase 31/preregistration.md` as `phase31-preregistration` (`d671cd9`).

2. **Part 2 — Stack Linearity & `origin/main` Trial-Merge Audit (Report Only):**
   - Verified strict linearity across `1e19ca4 -> phase-27-remediation-1 -> phase-28-remediation-2 -> phase-29-remediation-3 -> phase-30-remediation-4 -> phase-31-merge-prep` (`60` pre-Phase-31 commits, `0` merge commits) and confirmed all `87` historical hash citations resolve (`86/87` on `phase-31-merge-prep`; superseded `a2d288b` noted).
   - Audited `origin/main` divergence (`12c273b`, `27df873`, `1b810ff` -> `1b810ff`, `10` files changed, `0` files overlapping `1e19ca4..phase-31-merge-prep`).
   - Inside an isolated disposable `/tmp/p31_trial_merge` worktree merging `origin/main` onto `d671cd9` (removed afterward, never touching real branches): `0` git conflicts, full `.venv311` pytest **`701 passed, 14 warnings in 38.86s`**, full `scripts/verify_all.py` **`SUMMARY: 107 pass, 2 warn, 0 fail`** (fresh-clone `701 passed, 14 warnings in 38.02s`), active/shadow `model/registry.json` entries (including `v4.3.0-202612`) passed `verified_joblib_load`, retired `v4.1.0-202611` raised expected absent-file `ModelIntegrityError`, and `Bombay Coated & Special Steels` passed `validate_evidence`.

3. **Part 3 & Part 4 — Workflow Audit, Merge Package & Pre-Closeout Fresh Clone:**
   - Audited all 6 workflows' secrets, env vars, permissions, and YAML syntax (`PyYAML 6.0.3`: `0` errors; `actionlint` unavailable; `.venv311` uses `_parse_simple_yaml`).
   - Committed `phases/Phase 31/PR_DESCRIPTION.md` and `phases/Phase 31/merge_checklist.md` (`2fff9a2`).
   - Executed Part 3 Step 1 `/tmp` fresh-clone CI verification at `2fff9a2` with Python `3.11.18` + `pip install --require-hashes -r requirements.lock`: pytest **`701 passed, 14 warnings in 63.54s`** and `scripts/verify_all.py` **`SUMMARY: 107 pass, 2 warn, 0 fail`** (`701 passed, 14 warnings in 36.08s`).

4. **Part 5 — Closeout & Post-Closeout Verification:**
   - Commits `2_building_and_execution.md`, `3_outcome_and_verdict.md`, and `report.md`, followed immediately by re-running the `/tmp` fresh-clone Python 3.11 `--require-hashes` CI verification on the final `HEAD` commit hash plus final `.venv311` `pytest -p no:cacheprovider -q` and `scripts/verify_all.py`.
