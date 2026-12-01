# Phase 30: Building and Execution

**Branch:** `phase-30-remediation-4` (branched from `phase-29-remediation-3` at `e2f347a`)  
**Authoritative Python Environment:** `.venv311/bin/python` (`Python 3.11.18`, built from `requirements.lock` with `--require-hashes`)

---

## 1. Execution Timeline & Commits

1. **Part 1 Verification & Pre-Gate Fixes (`da6e276`, `b5bc88e`, `d871f46`, `f11ed96`, `723e94b`, `151ec7a` -> `D-164`):**
   - Verified Phase 29 baseline (`660 passed`, `verify_all.py`: `103 pass, 1 warn, 0 fail`), zero stray worktrees/branches, `DEFECTS.md` `git show --stat` commit alignment (`D-144`, `D-150`, `D-156..D-160`), and `phases/Phase 29/` link resolution.
   - `da6e276`: Lowered `opi/actuals.py:33` `MAX_REDIRECTS` from `4` to `3` matching `opi/net_guard.py`, fixed `opi/ingest.py:478` stale docstring, and added `_fetch_exchange_page` redirect test in `tests/test_actuals_offline.py`.
   - `b5bc88e`: Routed `scripts/watchdog.py::check_openrouter_free_models` through `opi.net_guard.guarded_get(..., allowed_hosts=ALLOWED_LLM_HOSTS)` and updated `tests/test_watchdog.py`.
   - `d871f46`: Audited active fetches across non-test code and trimmed unused/unfetched hosts from `ALLOWED_COLLECTOR_HOSTS` (`14 -> 6`) and `OFFICIAL_EXCHANGE_HOSTS` (`5 -> 3`) in `opi/net_guard.py` + `tests/test_net_guard.py`.
   - `f11ed96`: Refused execution (`RuntimeError`) and removed raw `joblib.load` in inactive `model/evaluate_holdout.py`, `model/predict.py`, and `scripts/phase4_split.py::score_phase2_model`, routed `scripts/log_prediction.py::load_model` through `load_champion_model` / `verified_joblib_load`, and added `tests/test_model_integrity.py` regression checks.
   - `723e94b`, `151ec7a`: Added YAML structure, schedule-flag, permission, and `model-promotion` gate tests in `tests/test_ci.py` with a zero-skip pure-Python YAML parser fallback when `PyYAML` is absent in `.venv311`.
2. **Design Spec, Plan, Gate A, & Pre-Registration (`95d5b66`, `a4d37f2`, `546abf6`):**
   - Committed `docs/superpowers/specs/2026-12-01-phase30-remediation-design.md` and `docs/superpowers/plans/2026-12-01-phase30-remediation-plan.md` (`95d5b66`).
   - Committed `DEFECTS.md` and `phases/Phase 30/prev_phase_check.md` as `phase30-gate-a` (`a4d37f2`).
   - Committed `phases/Phase 30/1_planning_and_goals.md` and `phases/Phase 30/preregistration.md` as `phase30-preregistration` (`546abf6`).
3. **Implementation (`2242933`, `b7b6ddb`, `5423abb`):**
   - `2242933` (`A09` / `D-162`): Added `ROOT_DIR` `sys.path` setup in `scripts/forward_mae.py` (runnable directly without `PYTHONPATH=.`), resolved `*tier2b*` and `outcome_corrections.csv` manifests via `latest_manifest` (`official_opening_price` / `parsed_open_price`) ahead of `reason` regex fallback, added `unverified` provenance tagging for legacy incomplete `tier2b` manifests, preserved identical `n=13` and MAE `5.2962 pp`, and expanded `tests/test_forward_mae.py`.
   - `b7b6ddb` (`A11` / `D-141`, `D-163`): Added `.python-version` (`3.11`), updated `pyproject.toml` (`requires-python = ">=3.11,<3.12"`), ignored `.venv311/` in `.gitignore`, documented `.venv311` setup in `README.md`, regenerated `requirements.lock` (`59` packages with zero upgrades and multi-platform `linux x86_64` + `macosx arm64` SHA-256 hashes), enforced `pip install --require-hashes -r requirements.lock` across all 5 operational workflows with documented sole exemption on `canary.yml`, added `check_hashes()` to `scripts/verify_all.py`, updated `tests/test_part4_ci_ops.py` & `tests/test_ci.py`, and added `tests/test_verify_all_hashes.py`.
   - `5423abb` (`A07` / `D-161`): Created `PREVIEW_DEFAULTS`, `PREVIEW_REQUIRED_FIELDS`, `PREVIEW_NON_DEFAULTABLE_FIELDS`, and `prepare_preview_scoring_inputs(...)` in `opi/stage_preview.py`; removed silent fallback fabrication in `opi/stage_preview.py` and silent `NaN` scoring in `app/main.py`; added A01-safe `get_market_data` macro enrichment, unchecked non-persistent `"Score with defaults anyway"` checkbox, `"NON-ACTIONABLE ESTIMATE"` disclosure + source-state breakdown (`live`, `snapshot`, `default`), additive `used_defaults`/`fallback_fields`/`input_source_states` columns in `PREVIEW_COLUMNS` (preserving legacy rows), and full `tests/test_stage_preview.py`, `tests/test_app.py`, `tests/test_alert_lifecycle_simulation.py`, and `tests/test_score_ipo_leakage_and_market.py` updates.

---

## 2. Boundary & Immutability Verification

- `git diff e2f347a..HEAD --stat -- data/ "phases/Phase 13/preregistration_final_eval.md" model/registry.json` is empty (`data/`, legacy evidence files, Phase 13 final-eval preregistration, `model/registry.json`, and existing rows in `predictions/preview_log.csv` remain untouched).
- Neither `opi.retrain --execute` nor `main` merges were performed.
- Full verification details and the `A01`–`A13` audit disposition matrix are recorded in `phases/Phase 30/report.md` and `phases/Phase 30/open_defects.md`.
