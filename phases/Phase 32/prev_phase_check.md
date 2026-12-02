# Phase 32 Part 1: Verification of Phase 31 Before Starting

**Branch Check (`git fetch`, `git branch -r --merged origin/main`):** `phase-31-merge-prep` (`2e7beea`) is **not merged** into `origin/main` (`1b810ff`). Created `phase-32-remediation-5` from `2e7beea`.  
**Authoritative Interpreter:** `.venv311/bin/python` (`Python 3.11.18`)

## 1. Git Tree, Worktrees, and Branches (Step 1)
- `git status`: clean tree on `2e7beea` at branch creation.
- `git worktree list`: single active worktree (repository root); zero leftover worker worktrees.
- `git branch -a`: zero leftover temporary/scratch branches (`codex/audit`, `codex/ipo-accuracy-tracking`, `feat/phase17-workstreams`, `main`, and `phase-27`–`phase-31` preserved).

## 2. Baseline Suite & Verification (Step 2)
- `.venv311/bin/python -m pytest -p no:cacheprovider -q`: **`701 passed, 14 warnings in 37.17s`** (`0` failed, `0` skipped).
- `.venv311/bin/python scripts/verify_all.py`: **`SUMMARY: 109 pass, 1 warn, 0 fail`** (internal clone pytest `701 passed, 14 warnings in 36.46s`; sole warn: empty `data/gmp_sourced.csv`).

## 3. Verification of `D-165`–`D-168` and `phases/Phase 31/` (Step 3)
- Verified via `git show --stat` that all 4 Phase 31 documentation-fix commits touch strictly the documentation files claimed (zero `.py` or `data/` changes):
  - `b64bfb9` (`D-165`): `DEFECTS.md`
  - `7e9336a` (`D-166`): `DEFECTS.md`, `phases/Phase 30/open_defects.md`
  - `5238a77` (`D-167`): `DEFECTS.md`, `phases/Phase 30/open_defects.md`
  - `806093c` (`D-168`): `DEFECTS.md`, `README.md`
- Verified `phases/Phase 31/` contains strictly 8 `.md` files with zero stray directories and zero broken links/paths (CLI examples, explicitly-absent retired `v4.1.0-202611.joblib`, `origin/main`-only `v4.3.0-202612.joblib`, and on-demand `predictions/heartbeat.txt` noted accurately).

## 4. Scratch Trial Merge Second `[WARN]` Root Cause (Step 4)
- In Phase 31 Step 2.2 (when the trial merge ran at `d671cd9` before closeout commits), `scripts/verify_all.py` reported `2` warnings: (1) empty `data/gmp_sourced.csv` and (2) **`[WARN] Phase 31: three required files  phase in progress`** (`scripts/verify_all.py:223-224`) because `2_building_and_execution.md` and `3_outcome_and_verdict.md` did not exist yet at `d671cd9`.
- Re-running the scratch trial merge (`origin/main` `1b810ff` merged onto detached `2e7beea` inside `/tmp/p32_p1_trial`, removed cleanly afterward) yielded **`SUMMARY: 109 pass, 1 warn, 0 fail`** (`[PASS] Phase 31: three required files`; internal clone pytest `701 passed, 14 warnings in 37.47s`). **No fix needed**—the second warn was purely transient in-progress phase state resolved in `2673f36`/`2e7beea`.

## 5. `verified_joblib_load` & `load_champion_model` Retired-Model Audit & Fix (`ec3b3c6`, Steps 5–6)
Audited every caller across `opi/`, `scripts/`, `app/`, and `model/`:

| Caller | Reachable Registry Entries | Retired Handling |
|---|---|---|
| `opi/score.py::load_champion_model` (`score_ipo`, `log_prediction`, `retrain_challenger`) | `registry["models"][active_champion]` | **Gap fixed in `ec3b3c6`:** now raises `ModelIntegrityError` if `active_champion` entry has `role == "retired"` or `status == "retired"` |
| `opi/log.py::_score_and_record_shadow_models` (`verified_joblib_load`) | Entries with `role == "shadow"` (excluding `active_champion`) | Skips `role != "shadow"`; `ec3b3c6` adds explicit `role`/`status == "retired"` guard |
| `opi/retrain.py::train_monthly_shadow_model` (`verified_joblib_load`) | Newly written candidate `.joblib` in current training run only | Never reads retired registry entries |
| `opi/retrain.py::evaluate_shadow_promotions` (`verify_model_artifact`) | `active_champion` and `role == "shadow"` entries | Skips `role != "shadow"`; `ec3b3c6` adds explicit `role`/`status == "retired"` guard |
| `scripts/log_prediction.py::load_model` (`verified_joblib_load` / `load_champion_model`) | Registered non-retired `custom_path` or `active_champion` | Refuses `role == "retired"`; `ec3b3c6` adds `status == "retired"` check |

- Added regression test `tests/test_model_integrity.py::test_retired_models_never_loaded_by_any_active_path` (in `ec3b3c6`, `10 passed in 2.69s`) verifying fail-closed behavior even when a `retired` artifact file and matching SHA-256 exist on disk.
