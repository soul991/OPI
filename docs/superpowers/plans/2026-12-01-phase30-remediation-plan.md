# Phase 30 Implementation Plan

**Branch:** `phase-30-remediation-4`  
**Execution Order:** Part 1 verification & commits -> Gate A & Preregistration -> Parallel implementation workers (`A07`, `A09`, `A11` + Python pin) -> `.venv311` + conda verification & independent swarm auditor -> `DEFECTS.md`, `phases/Phase 30/open_defects.md`, `phases/Phase 30/report.md`, and final verification.

---

## Task 1: Gate A & Pre-Registration Preparation (Pre-`(phase30)`)
- Complete Part 1 full pytest confirmation on committed Part 1 fixes (`da6e276`, `b5bc88e`, `d871f46`, `f11ed96`, `723e94b`, `151ec7a`).
- Write `phases/Phase 30/prev_phase_check.md` documenting Steps 1–9 completely.
- Update `DEFECTS.md` appending `D-161` (`A07`, `OPEN`), `D-162` (`A09`, `OPEN`), `D-163` (`Python 3.11 pin / CI --require-hashes`, `OPEN`), and `D-164` (`Part 1 hardening`, `FIXED`), keeping `D-141` (`A11`) `OPEN`.
- Commit design/plan docs, commit `phase30-gate-a` (`DEFECTS.md` + `prev_phase_check.md`), then commit `phase30-preregistration` (`phases/Phase 30/1_planning_and_goals.md` + `phases/Phase 30/preregistration.md`).

## Task 2: `A07` Shared Preview Validation, No Silent Defaults, and App Checkbox (`a07-author`)
- Owned files: `opi/stage_preview.py`, `app/main.py`, `tests/test_stage_preview.py`, `tests/test_app.py`, `tests/test_alert_lifecycle_simulation.py` (only if required by strict required inputs / mocked `get_market_data`), and `tests/test_preview_vs_forward.py` if present.
- Define `PREVIEW_DEFAULTS` and `prepare_preview_scoring_inputs(...)` cleanly in `opi/stage_preview.py`, return `INCOMPLETE_INPUTS` with no prediction numbers when missing unless `allow_defaults=True`, add `"NON-ACTIONABLE ESTIMATE"` + fallback breakdown + `used_defaults`/`fallback_fields`/`input_source_states` columns to `PREVIEW_COLUMNS` (additive migration on write), and integrate the identical validator + A01-guarded `get_market_data` macro lookup + unchecked `"Score with defaults anyway"` checkbox into `app/main.py` Tab 1.
- Rewrite stale fallback tests (`test_market_data_unavailable_handling`, `test_preview_stage_fresh_pct_alias_and_missing_scoring_defaults`, etc.) and add all required regression + AppTest + parity tests.

## Task 3: `A09` Tier 2b & Correction Provenance in `scripts/forward_mae.py` (`a09-author`)
- Owned files: `scripts/forward_mae.py`, `opi/actuals.py` (only if `latest_manifest` needs Tier 2b stem fallback support without altering legacy files or math), `tests/test_forward_mae.py`.
- Add `ROOT_DIR` `sys.path` setup, read `outcome_corrections.csv` manifests via `latest_manifest` rather than `reason` regex scraping, resolve `*tier2b*` provenance including unverified flagging for legacy incomplete manifests, preserve identical `n` and `mae` (`13` / `5.2962 pp`), and add full before/after MAE, Tier 2b, legacy-unverified, and Paras correction override tests.

## Task 4: `A11` Python `3.11` Pin, Multi-Platform Hashed `requirements.lock`, & CI (`a11-python-worker`)
- Owned files: `.python-version`, `pyproject.toml`, `requirements.lock`, `.gitignore`, `.github/workflows/*.yml`, `README.md`, `scripts/verify_all.py`, `tests/test_ci.py`, `tests/test_part4_ci_ops.py`.
- Pin `3.11` (`.python-version`, `requires-python = ">=3.11,<3.12"`), build cross-platform `requirements.lock` via `/tmp` Python 3.11 `pip-tools` + PyPI SHA-256 hashes (linux `x86_64` + macosx `arm64`) keeping existing pinned top-level versions, enforce `--require-hashes -r requirements.lock` in all 5 operational workflows with documented sole exemption on `canary.yml`, implement `check_hashes()` in `scripts/verify_all.py`, add unit tests for `check_hashes()` and `canary.yml` exemption, update `README.md` with `.venv311` commands, and prove clean venv `--require-hashes` install + test run.

## Task 5: Integration, Independent Audit, Open-Defect Triage, & Closeout
- Cherry-pick Tasks 2–4 cleanly onto `phase-30-remediation-4`, build project `.venv311` via `--require-hashes -r requirements.lock`, and run full `pytest -q` and `scripts/verify_all.py` in BOTH `.venv311` (authoritative) and `/opt/anaconda3/bin/python` (`3.14`).
- Run independent read-only verification auditor across `phase-30-remediation-4` diffs, protected paths, and regression tests.
- Update `DEFECTS.md` (`A07` -> `D-161`, `A09` -> `D-162`, `A11` -> `D-141` & `D-163`), write `phases/Phase 30/{2_building_and_execution.md,3_outcome_and_verdict.md,open_defects.md,report.md}` (including A01–A13 final disposition table), commit closeout docs, re-run full verification post-final edit, and stop for review.
