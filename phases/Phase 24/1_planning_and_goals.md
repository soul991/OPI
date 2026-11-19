# Phase 24: Planning and Goals

**Phase Title:** Evaluation Pipeline Math Integrity, Ingestion Robustness, & Operational Diagnostics Hardening  
**Execution Window:** November 19, 2026 – December 1, 2026  
**Deadlines:** Push before 2026-12-01 (scheduled monthly model retraining cycle).

---

## 1. Objectives & Scope
Following the remediation of immediate time-bombs in Phase 22 and short-term pre-retrain hardening in Phase 23, Phase 24 resolves the remaining medium-term defects identified during the 2026-11-18 full-codebase audit.

1. **Part 1: Evaluation Pipeline & Metric Mathematics Integrity**
   - **Brier Score Correction:** Fix mathematical definition in `scripts/final_evaluation.py`. Evaluate calibrated probability `P(Gain > 10%)` against the true indicator `actual_gain_pct > 10.0` (rather than `> 0.0`), eliminate fabricated fallback `0.1500`, and handle missing probability fields cleanly.
   - **Dynamic Conformal Interval Evaluation:** Replace hardcoded `±14.2` interval in `scripts/final_evaluation.py` with dynamic conformal half-width derived from the active champion model's `conformal_half_width_80` metadata.
   - **Zero-GMP & Division Guards:** Prevent crashes in `scripts/final_evaluation.py` when `n_gmp == 0` or empty subsets occur.
   - **Corrections & Outcome Alignment:** Ensure `scripts/forward_mae.py` and `scripts/forward_postmortem.py` apply effective values from `predictions/outcome_corrections.csv` across all outcome manifest formats (including Tier 2b).
   - **Input Validation & Local Variable Fix:** Fix `UnboundLocalError: now_iso` in `scripts/log_prediction.py` and validate candidate schema before disk persistence.

2. **Part 2: Operational Monitoring, Watchdog & Diagnostics Hardening**
   - **Schedule Lag Reporter Fix:** Fix `NameError: pd not imported` at line 63 in `scripts/record_schedule_lag.py`, add zero-division guard for empty workflow histories, and isolate output from immutable phase folders.
   - **Watchdog Date Parameterization & Trap Prevention:** Ensure `scripts/watchdog.py` forwards `current_date` to `check_unlogged_closing_ipos`, prevent `missed_forward.csv` uncommitted state trap, and avoid silent passes when expected diagnostic columns are missing.

3. **Part 3: Daily Pipeline & Data Ingestion Robustness**
   - **Pipeline Orchestration Flow:** Forward `log_path`, `run_log_path`, and `run_id` into `score_and_log_ipo` in `opi/run_daily.py`, add support for manual inputs (`new_ipo.csv`), and enclose Step 2 actuals in robust exception boundaries so listing-outcome delays do not abort dashboard generation.
   - **Company Prefix & Parsing Disambiguation:** Anchor company name prefix matching in `opi/discover.py` (`is_company_in_master`) with regex word boundaries to prevent false positive matches on common prefixes (`bajaj`, `inox`, `ems`).
   - **Comma-Price Parsing:** Strip formatting commas in `parse_chittorgarh_overview` in `opi/ingest.py` (e.g. `₹1,119` -> `1119.0`).
   - **Snapshot Serialization:** Handle iterable/list values in `opi/log.py` to prevent `pd.isna(list)` boolean ambiguity crashes.

4. **Part 4: Documentation Harmonization & Defect Register Reconciliation**
   - **Documentation Synchronization:** Harmonize conformal interval coverage targets (`80%` standard) and auto-promotion policy descriptions across `README.md`, `docs/AUTOPILOT.md`, `docs/RUNBOOK.md`, and `docs/retraining_policy.md`.
   - **Defect Register Updates:** Update `DEFECTS.md` with new regression test mappings and resolve all remediated audit items.
   - **Repo Hygiene:** Clean up untracked temporary clutter and legacy artifacts.

5. **Part 5: Phase 24 Verification & Closeout**
   - Complete test suite passes with zero leaks.
   - `scripts/verify_all.py` reporting 100% PASS across all checks.
   - Closeout reporting in `phases/Phase 24/report.md` and outcome verdict in `3_outcome_and_verdict.md`.

---

## 2. Invariants & Guardrails
- **Historical Immutability:** `phases/Phase 1` through `phases/Phase 23` are strictly read-only.
- **Holdout Test Set:** `data/ipo_holdout_test.csv` is immutable.
- **Champion Model Artifact:** `model/ipo_model.joblib` and `model/ipo_model_phase4.joblib` are preserved.
- **Zero Secret Exposure:** Telegram bot tokens, API keys, and credentials are never printed or committed.
- **Test Sandbox Isolation:** All tests must write temporary outputs strictly to pytest `tmp_path`.
