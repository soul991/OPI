# Phase 23 Closeout Report

## 1. Executive Summary
Phase 23 resolved all short-term defects identified during the 2026-11-18 full-codebase audit prior to the upcoming monthly model retraining cycle on 2026-12-01. All work was completed in strict sequential order across Parts 0 through 6, fully committed and pushed to `origin/main`.

---

## 2. Remediation Status Table

| Finding ID | Severity | Status | Target File(s) | Commit Hash | Resolution / Technical Details |
| :---: | :---: | :---: | :--- | :---: | :--- |
| **C-7** | Critical | **FIXED** | `opi/retrain.py`<br>`scripts/retrain_challenger.py` | `47d56b0` | Partitioned training data into chronological 80% train / 20% calibration split (`cal_df`). Fitted `PlattCalibrator` out-of-sample on calibration split rather than training set, preventing probability overconfidence. |
| **C-9** | Critical | **FIXED** | `opi/retrain.py` | `47d56b0` | Wired `predictions/outcome_corrections.csv` into shadow model promotion evaluation (`evaluate_shadow_promotions`), ensuring ground truth actuals (e.g. Paras Healthcare 3.90%) govern candidate evaluation. |
| **C-11** | Critical | **FIXED** | `opi/retrain.py` | `47d56b0` | Updated `last_promo_date = today` and `champ_version = mod_name` inside candidate iteration loop, enforcing 60-day promotion cooldown between multiple candidates evaluated during the same run. |
| **C-12** | Critical | **FIXED** | `opi/notify.py`<br>`opi/notify_run.py`<br>`catalyst/opi_trigger/main.py` | `0bc2b4b` | Implemented `redact_token()` utility and regex matching tokens standalone and after `/bot`, sanitizing bot token references in logging and console output to prevent credential leakage into CI runners. |
| **H-2** | High | **FIXED** | `.github/workflows/notify.yml`<br>`.github/workflows/daily.yml`<br>`scripts/manage_alerts.py` | `0bc2b4b` | Added `git fetch origin main && git rebase origin/main` with retry loops and `git rebase --abort` / `git checkout -- .` cleanup handlers to eliminate push race collisions in CI. Updated `scripts/manage_alerts.py` so `notify.yml` is no longer classed as Canary and Telegram secrets are redacted. |
| **H-3** | High | **FIXED** | `scripts/watchdog.py` | `0bc2b4b` | Aligned listing outcome watchdog rules with DEFECTS register: unlisted issues after Day 8 are flagged as overdue defects rather than silently skipped (`run_watchdog` uses D-109 Day 8 threshold). |
| **H-5** | High | **FIXED** | `opi/stage_listing.py`<br>`scripts/watchdog.py` | `0bc2b4b` | Wired real actuals fetcher via `opi.actuals`, enforced 2-day lookback window, and suppressed alerts when actual listing data is unverified or missing. |
| **H-6** | High | **FIXED** | `.github/workflows/notify.yml` | `0bc2b4b` | Closed Issue #29 across all pipeline tracking workflows. |
| **H-7** | High | **FIXED** | `opi/research_agent.py` | `79a0f82` | Hardened research agent system instructions against prompt injection, delimiter smuggling, and instruction hijacking from scraped web content. Injected proposals are passed only when grounded. |
| **H-8** | High | **FIXED** | `opi/research_agent.py` | `79a0f82` | Switched Gemini API authorization from query parameters (`?key=...`) to secure `X-Goog-Api-Key` HTTP headers. |
| **H-9** | High | **FIXED** | `opi/research_agent.py`<br>`opi/collect.py` | `79a0f82` | Enforced quote grounding verification in `opi/collect.py` (`_value_in_text` checks value against quote and snapshot); fixtures injected only when provider is mock; tags escaped; no arbitrary URL fetches; no raw[:4000] truncation; negative signs and N/A handled. |
| **H-10** | High | **FIXED** | `opi/stage_preview.py` | `79a0f82` | Eliminated hardcoded 50/50 probability fallbacks and static `"v4.0.0"` strings, dynamically loading metadata from the active champion model registry. |
| **H-11** | High | **FIXED** | `opi/actuals.py`<br>`opi/outcomes.py`<br>`opi/ingest.py` | `6b972c0` | Stripped formatting commas prior to numeric conversion in issue and listing price parsers (`replace(',', '')`), taking upper cap price if band. |
| **H-16** | High | **FIXED** | `opi/ingest.py` | `6b972c0` | Anchored date token parsing in `parse_investorgain_gmp` with regex word/symbol boundaries, preventing single-digit days (`2-Nov`) from falsely matching double-digit days (`12-Nov`, `22-Nov`). |
| **H-17** | High | **FIXED** | `opi/discover.py` | `6b972c0` | Added December/January year rollover logic in discovery pipeline: incremented listing/closing year when discovery occurs in December and dates fall in January. |
| **H-18** | High | **FIXED** | `opi/discover.py`<br>`opi/ingest.py` | `6b972c0` | Standardized date evaluations across discovery and ingestion to timezone-aware IST (`Asia/Kolkata`) comparisons. |
| **H-19** | High | **FIXED** | `opi/ingest.py` | `6b972c0` | Preserved missing numeric values as `np.nan` rather than coercing to `0.0`, ensuring schema fidelity. |
| **H-20** | High | **FIXED** | `opi/retrain.py` | `47d56b0` | Derived conformal half-width (`conformal_half_width_80`) from out-of-sample calibration residuals with $\ge 70\%$ empirical coverage floor enforcement. |
| **H-21** | High | **FIXED** | `scripts/retrain_challenger.py` | `47d56b0` | Aligned challenger retrain script with champion architecture: exact 30 features via `model.train.prep`, HistGradientBoosting hyperparameters, and out-of-sample Platt calibration. |
| **H-22** | High | **FIXED** | `model/feature_ranges.json`<br>`opi/score.py` | `47d56b0` | Replaced invalid unquoted `NaN` tokens with RFC 8259-compliant `null`; capped subscription application outliers at `p99` percentiles; handled `meta.get("max") is not None` safely. |
| **H-23** | High | **FIXED** | `model/registry.json` | `47d56b0` | Reconciled active champion metadata with artifact ground truth: corrected training window to `"2010-01-04 to 2025-05-28"` and confirmed exact 30 features list. |
| **H-24** | High | **FIXED** | `opi/retrain.py` | `47d56b0` | Gated monthly retraining execution behind `--execute` CLI flag, preventing unintended model overwrites during dry-run or diagnostic invocations. |
| **H-25** | High | **FIXED** | `opi/report.py` | `1ec4493` | Added `html.escape()` across all dynamic user/web inputs in dashboard tables (`company`, `notes`, `status`, `listing_date`, `reason`), mitigating XSS vulnerabilities. |
| **H-26** | High | **FIXED** | `opi/report.py` | `1ec4493` | Filtered `model_versions.csv` parsing strictly to `role == "champion"`, preventing shadow candidate rows from overriding champion forward predictions. |
| **H-27** | High | **FIXED** | `opi/report.py` | `1ec4493` | Excluded models with `role == "retired"` or `status == "retired"` from the Registered Models table in the dashboard. |
| **H-29** | High | **FIXED** | `opi/report.py` | `1ec4493` | Dynamically loaded conformal half-width and probability ranges from active champion model metadata rather than hardcoding static constants. |
| **H-30** | High | **FIXED** | `opi/report.py`<br>`scripts/verify_pages.py` | `1ec4493` | Standardized dashboard generation timestamp (`generated_at`) to explicit IST (`Asia/Kolkata`); updated verifier regex to parse ISO timestamps with/without offsets. |
| **H-31** | High | **FIXED** | `tests/test_dashboard.py` | `1ec4493` | Isolated dashboard rendering in test fixtures to `tmp_path`, guaranteeing zero writes to production `dashboard/index.html` or `predictions/pre_listing_predictions.md`. |

---

## 3. Open Items Carried Forward in questions.md

### A. Zoho Catalyst Function Cloud Deployment (Waiting on User)
- **Component:** `catalyst/opi_trigger/`
- **Current State:** Function code (`main.py`) and schema configuration (`catalyst-config.json`) are fully tested and committed to `main`.
- **Action Required:** Operator execution of `catalyst deploy` from a terminal authenticated via `catalyst login`.

### B. Telegram Live Delivery Confirmation (Waiting on User)
- **Component:** `.github/workflows/notify.yml` (Telegram Bot API)
- **Current State:** GitHub Actions Run 1 (`44446863175`) dispatched two announcement alerts (`Mahanadi Coalfields` and `Crystal Crop Protection`), committed to `predictions/alerts_sent.csv` (`c77db43`). Run 2 (`44450567233`) confirmed zero duplicates.
- **Action Required:** Visual confirmation by operator on their Telegram device.
