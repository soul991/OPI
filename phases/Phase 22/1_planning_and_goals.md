# Phase 22: Planning and Goals

**Phase Title:** Critical Audit Defect Remediation & Production Stabilization  
**Execution Window:** November 19, 2026 – November 20, 2026  
**Target Event:** Crystal Crop Protection Bidding Close on 2026-11-20

---

## 1. Background & Audit Findings

On 2026-11-18, a comprehensive multi-agent read-only audit of the OPI repository was executed across all components (pipeline, ML models, Phase 21 notifications, UI/reporting, CI/ops, and test suites). The audit identified critical bugs that require immediate remediation:

1. **Test Pollution of Production State (C-1):** Pytest calls `render_pre_listing_markdown()` and `render_dashboard_html()` without output redirection, overwriting `predictions/pre_listing_predictions.md` with fake fixtures (`Distinct Dates Corp`, `Same Dates Corp`) and stripping live bidding-open IPOs (`Crystal Crop Protection`) from `dashboard/index.html`.
2. **Upcoming CI Breakage (H-28):** Hardcoded dates (`2026-11-20` and `2026-11-25`) in test suites break CI when executed on or after those calendar dates.
3. **Pipeline Crashes & Missing Validation Gates (C-5, C-6, C-8):**
   - `str(score_err, run_log_path=target_run_log)` crashes `run_daily.py` on any scoring error.
   - Forward logging validation gates are imported but never invoked.
   - `UnboundLocalError` in `opi/actuals.py:1460` silently disables live Chittorgarh Quote arbitration.
4. **Phase 21 Alert System Failures (C-2, C-3, C-4, H-4):**
   - Missing `predictions/preview_log.csv` causes `notify.yml:106` git add to exit 128, silently dropping `alerts_sent.csv`.
   - Zoho Catalyst configuration has an invalid flat schema, and `main.py` invokes Node.js callbacks.
   - `opi/stage_preview.py` fabricates dummy inputs and hardcodes `n_listed=13`.
   - `dry_run=True` permanently records rows into `alerts_sent.csv`.
5. **Master Dataset Zero-Erasure Bug (C-10):** `promote_forward_rows.py` pattern `value or ''` treated `0.0` as falsy, converting `fresh_issue_pct=0.0` to `NaN` for 4 issues in `data/ipo_master.csv`.

---

## 2. Goals & Success Criteria

### Part 0: Re-Verify Previous Phases
- [x] Fast-forward `main` to latest `origin/main` (`e3f0380`).
- [x] Run baseline `pytest -q` and `scripts/verify_all.py` (logged to `phases/Phase 22/baseline.txt`).
- [x] Document status of all prior phase components in `phases/Phase 22/verification.md`.

### Part 1: Stop Test Pollution & CI Breakage (Must push before 2026-11-20)
- Redirect all test renders in `test_pre_listing.py`, `test_dashboard.py`, and `test_forward_mae.py` to `tmp_path`.
- Verify `git status` remains completely clean after running `pytest`.
- Regenerate pure `predictions/pre_listing_predictions.md` and `dashboard/index.html` with live data (Crystal Crop Protection present, fake corporations removed).
- Harden `daily.yml` step order (test/verify before commit) and failure diagnostics.
- Replace hardcoded dates in `test_daily_agent.py`, `test_research_agent_schema.py`, and `test_market_evidence_job.py` with relative dates.

### Part 2: Fix Pipeline Crashes & Add Validation Gate
- Fix `opi/run_daily.py:163` `str()` kwarg bug with dedicated error-recovery test.
- Wire pre-scoring validation gates in `score_ipo.py` and `run_daily.py`. Reject pre-close, all-NaN, SME, or GMP-leaked rows.
- Fix `opi/actuals.py:1460` `UnboundLocalError` for `primary_exchange` with test for Chittorgarh Quote arbitration.

### Part 3: Fix Phase 21 Alert System
- Create `predictions/preview_log.csv` with header.
- Fix `.github/workflows/notify.yml` staging, step ordering, and non-zero exit on failed retries.
- Fix `catalyst/opi_trigger/catalyst-config.json` schema and `main.py` Python SDK completion calls.
- Fix `dry_run` idempotency burn in `notify.py` and stage runners.
- Remove dummy values in `stage_preview.py` and implement real scraping with Regime C (`NO SUGGESTION`) fallback.

### Part 4: Fix Data Erasure Bug
- Replace `value or ''` in `scripts/promote_forward_rows.py` with explicit `pd.isna` / `None` checks.
- Add regression test preserving `fresh_issue_pct = 0.0`.
- Repair rows 731, 734, 735, 736 in `data/ipo_master.csv` (HD Fire, SMT, Tonbo, Bonfiglioli) to `fresh_issue_pct = 0.0` and `ofs_pct = 100.0`.
- Verify `scripts/audit_dataset.py` passes cleanly.

### Part 5: Closeout & Reporting
- Full pytest and verify_all green.
- Document deliverables in `phases/Phase 22/report.md`.
