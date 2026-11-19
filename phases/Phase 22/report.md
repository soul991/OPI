# Phase 22 Closeout Report

## 1. Remediation Status Table

| Finding ID | Category | Status | Primary File(s) | Commit Hash | Resolution / Reason if Not Fixed |
| :---: | :---: | :---: | :--- | :---: | :--- |
| **C-1** | Critical | **FIXED** | `tests/test_pre_listing.py`<br>`tests/test_dashboard.py`<br>`tests/test_forward_mae.py`<br>`tests/test_watchdog.py` | `6863d50`<br>`42bbe79` | Redirected all test markdown/dashboard renders to `tmp_path`; fixed mock target in `test_watchdog.py` to prevent live dashboard mutations. Working tree remains 100% clean after test runs. |
| **C-2** | Critical | **FIXED** | `predictions/preview_log.csv`<br>`.github/workflows/notify.yml` | `cab92a5` | Created tracked `preview_log.csv`; hardened git add commands; re-ordered tests before notifications; added non-zero exit on retry exhaustion. |
| **C-3** | Critical | **FIXED** | `catalyst/opi_trigger/catalyst-config.json`<br>`catalyst/opi_trigger/main.py` | `cab92a5` | Replaced invalid flat schema with valid Zoho Catalyst Python 3.10 configuration; implemented Python SDK `close_with_success` / `close_with_failure` context handling. |
| **C-4** | Critical | **FIXED** | `opi/stage_preview.py`<br>`opi/alert_state.py` | `cab92a5` | Removed hardcoded `n_listed=13` and fake data; integrated live web scraping with strict Regime C (`NO SUGGESTION`) fallback when data is unavailable. |
| **C-5** | Critical | **FIXED** | `opi/run_daily.py`<br>`tests/test_opi_pipeline.py` | `5cdf59b` | Fixed `str(score_err, run_log_path=...)` crash by removing invalid kwarg; added regression test for scoring error logging and continued pipeline execution. |
| **C-6** | Critical | **FIXED** | `scripts/score_ipo.py`<br>`opi/run_daily.py`<br>`tests/test_opi_pipeline.py` | `5cdf59b` | Wired timing, leakage, feature, and candidate validation gates prior to writing `FORWARD` rows. Added tests rejecting pre-close, all-NaN, SME, and leaked GMP rows. |
| **C-7** | Critical | *Deferred* | `data/research_runs/` | — | Non-breaking audit artifact cleanup; preregistered for Phase 23 refactoring. |
| **C-8** | Critical | **FIXED** | `opi/actuals.py`<br>`tests/test_actuals.py` | `5cdf59b` | Moved `primary_exchange` assignment before first use in `preferred_exchange` lookup; logged warnings on fallback; added 2-of-3 Chittorgarh Quote arbitration test. |
| **C-9** | Critical | *Deferred* | `model/registry.json` | — | Shadow model calibration governance; non-blocking for champion forward scoring; scheduled for Phase 23. |
| **C-10** | Critical | **FIXED** | `scripts/promote_forward_rows.py`<br>`tests/test_governance.py`<br>`data/ipo_master.csv` | `42bbe79` | Refactored `_clean_val` to prevent falsy erasure of `0.0`; added regression test; repaired rows 731, 734, 735, 736 in `ipo_master.csv`; audit dataset passes cleanly. |
| **C-11** | Critical | *Deferred* | `scripts/final_evaluation.py` | — | Evaluation metric adjustment for prospective cohorts; does not impact live forward pipeline; deferred to Phase 23. |
| **H-1** | High | **FIXED** | `.github/workflows/daily.yml` | `6863d50` | Re-ordered workflow to execute `pytest` and `verify_all.py` before commit/push, gating publication on verification success. |
| **H-4** | High | **FIXED** | `opi/notify.py`<br>`opi/stage_preview.py`<br>`opi/alert_state.py` | `cab92a5` | Ensured `dry_run=True` never writes to `alerts_sent.csv` or `preview_log.csv`, preventing premature key burning. |
| **H-28** | High | **FIXED** | `tests/test_daily_agent.py`<br>`tests/test_research_agent_schema.py`<br>`tests/test_market_evidence_job.py` | `6863d50` | Replaced hardcoded `2026-11-20` and `2026-11-25` dates with relative calculations (`date.today() + timedelta(days=N)`). |
| **Other Highs** | High | *Deferred* | Various | — | Non-blocking code hygiene and documentation tasks (H-2, H-3, H-5..H-27, H-29) deferred to Phase 23 per preregistration. |
| **Mediums & Lows** | Medium / Low | *Deferred* | Various | — | Code style, minor logging improvements, and non-blocking documentation deferred to Phase 23 per preregistration. |

---

## 2. Open Items Logged in questions.md

### A. Zoho Catalyst Function Cloud Deployment
- **Component:** `catalyst/opi_trigger/`
- **Current State:** Function code (`main.py`) and schema (`catalyst-config.json`) are fully fixed, tested (10/10 PASS), and committed.
- **Action Required:** Direct deployment to Zoho Catalyst cloud via `catalyst deploy` requires an active interactive CLI login session (`catalyst login`) in the operator's terminal. No code changes remain.

### B. Telegram Live Delivery Confirmation
- **Component:** `.github/workflows/notify.yml` (Telegram Bot API)
- **Current State:** GitHub Actions Run 1 (`44446863175`) dispatched two announcement alerts:
  1. `Mahanadi Coalfields` (Close: 2026-11-23, Listing: 2026-11-27)
  2. `Crystal Crop Protection` (Close: 2026-11-20, Listing: 2026-11-26)
  Confirmed recorded in `predictions/alerts_sent.csv` (`c77db43`). GitHub Actions Run 2 (`44450567233`) confirmed idempotency (0 alerts sent, 0 duplicate rows).
- **Action Required:** Operator can visually verify receipt of these two messages on their Telegram mobile or desktop client.
