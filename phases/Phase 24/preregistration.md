# Phase 24: Pre-Registration

**Pre-Registration Date:** 2026-11-19  
**Execution Scope:** Phase 24 Remediation (Parts 1 to 5)

## 1. Planned Changes and Commit Plan

1. **Commit 1 (`phase24-gate-a`):** Part 0 baseline verification and re-verification ledger.
   - Files: `phases/Phase 24/baseline.txt`, `phases/Phase 24/verification.md`, `phases/Phase 24/questions.md`.
2. **Commit 2 (`phase24-preregistration`):** Planning, goals, and preregistration documentation.
   - Files: `phases/Phase 24/1_planning_and_goals.md`, `phases/Phase 24/preregistration.md`.
3. **Commit 3 (Part 1):** `feat(phase24): evaluation pipeline math integrity and brier score correction (Part 1)`
   - Files: `scripts/final_evaluation.py`, `scripts/forward_mae.py`, `scripts/forward_postmortem.py`, `scripts/log_prediction.py`, `tests/test_final_evaluation.py`, `tests/test_forward_mae.py`.
4. **Commit 4 (Part 2):** `fix(phase24): operational monitoring and watchdog diagnostics hardening (Part 2)`
   - Files: `scripts/record_schedule_lag.py`, `scripts/watchdog.py`, `tests/test_watchdog.py`.
5. **Commit 5 (Part 3):** `feat(phase24): daily pipeline orchestration and ingestion robustness (Part 3)`
   - Files: `opi/run_daily.py`, `opi/discover.py`, `opi/ingest.py`, `opi/log.py`, `tests/test_discover.py`, `tests/test_ingest.py`, `tests/test_log.py`, `tests/test_pipeline_run.py`.
6. **Commit 6 (Part 4):** `docs(phase24): documentation harmonization, defect register, and hygiene (Part 4)`
   - Files: `README.md`, `docs/AUTOPILOT.md`, `docs/RUNBOOK.md`, `docs/retraining_policy.md`, `DEFECTS.md`, `tests/test_reporting.py`, `tests/test_docs.py`.
7. **Commit 7 (Part 5):** `docs(phase24): closeout report, verdict, and final verification (Part 5)`
   - Files: `phases/Phase 24/2_building_and_execution.md`, `phases/Phase 24/3_outcome_and_verdict.md`, `phases/Phase 24/final_run.txt`, `phases/Phase 24/report.md`.

## 2. Invariants & Guardrails
- `phases/Phase 1` through `Phase 23` are immutable.
- Champion model artifact `ipo_model.joblib` is preserved.
- `data/ipo_holdout_test.csv` is untouched.
- Every change is backed by an automated regression test.
- Tests write only to `tmp_path` and never pollute production directories.
