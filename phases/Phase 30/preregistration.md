# Phase 30 Pre-Registration Plan

**Phase Name:** Phase 30 (Audit Remediation 4): `A07`, `A09`, `A11` (+ Python `3.11` version pin)  
**Branch:** `phase-30-remediation-4`  
**Date:** 2026-12-01

## Scope & Invariants

1. **Gate Discipline:** Part 1 hardening commits (`da6e276`, `b5bc88e`, `d871f46`, `f11ed96`, `723e94b`, `151ec7a`), design/plan docs, `"phase30-gate-a"`, and `"phase30-preregistration"` precede all `(phase30)` implementation commits.
2. **Immutability & Data Boundaries:** Never merge to `main`, promote models, run `opi.retrain --execute`, or edit `data/`, legacy files in `data/evidence/`, `model/registry.json`, or `phases/Phase 13/preregistration_final_eval.md`. Preserve old rows in `predictions/preview_log.csv` untouched on schema extension.
3. **Python & Lockfile Invariants (`A11`):** Keep Python strictly pinned to `3.11` (`requires-python = ">=3.11,<3.12"`, `.python-version = 3.11`), keep all existing top-level package pins without silent upgrades, use an isolated `/tmp` tool venv (never global installs or touching conda base), keep `canary.yml` as the sole workflow exempt from `--require-hashes -r requirements.lock`, and treat `.venv311` results as authoritative alongside reporting conda base `3.14` results.
4. **`A07` Shared Validation & Disclosure:** Use one `PREVIEW_DEFAULTS` constant and one validation function across `opi/stage_preview.py` and `app/main.py` Tab 1, deriving required inputs strictly from actual model features and refusing silent default/NaN substitution unless `"Score with defaults anyway"` is explicitly opted in (`"NON-ACTIONABLE ESTIMATE"`).
5. **`A09` MAE Preservation:** Forward MAE sample count (`n=13`) and cumulative MAE (`5.2962 pp`) stay identical before and after provenance fixes (`scripts/forward_mae.py` runnable directly without `PYTHONPATH=.`).
6. **Exit Gate:** Full `pytest -q` (`0` fail, `0` skip) and `scripts/verify_all.py` (`0` fail, including `check_hashes()`) pass cleanly on `.venv311` (`3.11`) after final edits, with audited `DEFECTS.md` commit hashes and `A01`–`A13` summary in `phases/Phase 30/report.md`.
