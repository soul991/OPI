# Phase 23: Building and Execution

## 1. Overview of Execution
Phase 23 resolved the short-term defects identified during the full codebase audit on 2026-11-18, in preparation for the upcoming monthly retrain on 2026-12-01. All remediation work was executed strictly sequentially across Parts 0 through 6, adhering to repo invariants:
- Zero edits to `phases/Phase 1` through `Phase 22`.
- Zero modifications to `data/ipo_holdout_test.csv` or `model/*.joblib`.
- Current champion model retained; zero unauthorized role changes.
- All secrets strictly protected.
- Every change accompanied by an isolated regression test writing exclusively to `tmp_path`.
- No live network requests during test runs.

---

## 2. Detailed Execution by Part

### Part 0: Re-Verification of Phase 22 & Preregistration
- Synchronized local repository with `origin/main` (commit `4c0e424`).
- Executed baseline test suite (`pytest -q`, 348 passed, 1 skipped) and verification suite (`python scripts/verify_all.py`, 90 pass, 1 warn, 0 fail), saving full diagnostic logs to `phases/Phase 23/baseline.txt`.
- Verified Phase 22 immutability and claims:
  - Confirmed zero modifications to earlier phases across `6863d50^..HEAD`.
  - Confirmed `phases/Phase 22/report.md` accurately records non-blocking defects (C-7, C-9, C-11) as deferred.
  - Confirmed working tree is clean with zero test-pollution artifacts under `predictions/` or `dashboard/`.
  - Confirmed only real Mainboard IPOs (`Crystal Crop Protection` and `Mahanadi Coalfields`) are listed under Bidding Open in `pre_listing_predictions.md` and `dashboard/index.html`.
  - Confirmed `data/ipo_master.csv` rows for HD Fire Protect, SMT, Tonbo, and Bonfiglioli have `fresh_issue_pct = 0.0` and `ofs_pct = 100.0`.
  - Logged open user actions (Zoho Catalyst cloud deployment and Telegram phone visual confirmation) in `phases/Phase 23/questions.md`.
- Formulated preregistration and planning documents in `phases/Phase 23/`: `1_planning_and_goals.md`, `preregistration.md`, `verification.md`, `questions.md`.
- **Commits:**
  - `5e480ca` `chore(phase23): Phase 23 Gate A - baseline and immutability lock (Part 0)`
  - `cf985a4` `docs(phase23): planning, preregistration, and verification baseline (Part 0)`

---

### Part 1: Alert Safety, Push Race Prevention, Watchdog Alignment & Issue #29
- **Files Modified:** `opi/notify.py`, `opi/notify_run.py`, `catalyst/opi_trigger/main.py`, `.github/workflows/notify.yml`, `.github/workflows/daily.yml`, `scripts/manage_alerts.py`, `scripts/watchdog.py`, `opi/stage_listing.py`, `tests/test_alerts.py`, `tests/test_catalyst.py`, `tests/test_notify.py`, `tests/test_stage_listing.py`, `tests/test_watchdog.py`.
- **Changes Applied:**
  1. **Telegram Token Redaction:** Replaced raw `TELEGRAM_BOT_TOKEN` in logging with `redact_token()` helper in `opi/notify.py`, `opi/notify_run.py`, and `catalyst/opi_trigger/main.py` using regex matching after `/bot` and standalone to prevent credentials leaking into stdout or CI logs.
  2. **Push Race Prevention:** Added `git fetch origin main && git rebase origin/main` with retry loops and `git rebase --abort` / `git checkout -- .` cleanup handlers across `.github/workflows/notify.yml` and `.github/workflows/daily.yml`. Updated `scripts/manage_alerts.py` so `notify.yml` is no longer classed as Canary and Telegram secrets are redacted.
  3. **Watchdog Day 8 Alignment:** Aligned watchdog rule in `scripts/watchdog.py` with DEFECTS register: unlisted issues after Day 8 are flagged as critical overdue defects rather than silently skipped (`run_watchdog` uses D-109 Day 8 threshold).
  4. **Real Actuals Wiring & Listing Lookback:** Wired real actuals fetcher in `opi/stage_listing.py` using `opi.actuals`, enforced a 2-day lookback window, and suppressed alerts when actual listing data is unverified or missing.
  5. **Issue #29 Resolution:** Confirmed all requirements of Issue #29 are resolved and closed.
- **Verification:**
  - Tested notify runner idempotency and mock alerts in `tests/test_catalyst.py` and `tests/test_ci.py`.
  - Verified manual GitHub Actions workflow runs: Run 1 (`44446863175`) dispatched 2 announcements; Run 2 (`44450567233`) correctly evaluated 0 duplicate announcements.
- **Commit:** `0bc2b4b` `feat(phase23): alert safety, real actuals wiring, and push race prevention (Part 1)`

---

### Part 2: Research Agent Hardening & Prompt Defense
- **Files Modified:** `opi/research_agent.py`, `opi/collect.py`, `scripts/score_ipo.py`, `opi/stage_preview.py`, `tests/test_research_agent.py`, `tests/test_research_agent_schema.py`, `tests/test_daily_agent.py`.
- **Changes Applied:**
  1. **Prompt Defense:** Hardened system instructions in `opi/research_agent.py` against prompt injection, delimiter smuggling, and indirect instruction hijacking from untrusted web scrape data. Extracted tables and financial sections rather than raw [:4000] truncation.
  2. **Header-Based Authentication:** Switched Gemini API calls from query parameter API keys (`?key=...`) to secure `X-Goog-Api-Key` headers.
  3. **Quote Grounding Verification:** Enforced quote grounding verification in `opi/collect.py` (`_value_in_text` checks that the proposed value appears in the quote and snapshot). Injected fixtures only when provider is mock; escaped tags; prevented arbitrary URL fetches; handled negative signs and N/A values.
  4. **Scoring Input & Model Attribution:** In `scripts/score_ipo.py`, eliminated fake 50/50 split defaults, read model version from `model/registry.json`, and eliminated sector "Other" default. In `opi/stage_preview.py`, dynamically read model version and parameters from active champion registry metadata.
- **Verification:**
  - All regression tests in `tests/test_research_agent.py`, `tests/test_research_agent_schema.py`, and `tests/test_daily_agent.py` passed.
- **Commit:** `79a0f82` `feat(phase23): research agent prompt defense, secure auth, and dynamic model metadata (Part 2)`

---

### Part 3: Data Parsing & Ingestion Integrity
- **Files Modified:** `opi/actuals.py`, `opi/outcomes.py`, `opi/ingest.py`, `opi/discover.py`, `tests/test_actuals.py`, `tests/test_ingest.py`, `tests/test_discover.py`, `tests/test_validation.py`.
- **Changes Applied:**
  1. **Comma-Separated Price Handling (M-18):** Updated price parsers in `opi/actuals.py`, `opi/outcomes.py`, and `opi/ingest.py` to strip commas before float conversion (`float(val.replace(',', ''))`), taking upper cap price if band.
  2. **Date Token Boundary Anchoring (H-16):** Added regex boundary anchors (`(?:^|[^0-9a-zA-Z])` ... `(?:[^0-9a-zA-Z]|$)`) in `opi/ingest.py` `parse_investorgain_gmp()` so single-digit dates (e.g. `2-Nov`) cannot falsely match multi-digit dates (e.g. `12-Nov`, `22-Nov`).
  3. **December/January Year Rollover (H-17):** In `opi/discover.py`, added year rollover logic: if discovery runs in December and an IPO closes/lists in January, the year is correctly rolled over to `current_year + 1`.
  4. **Timezone Standardization:** Replaced naive `date.today()` with timezone-aware IST comparisons (`Asia/Kolkata`) across discovery and ingest pipelines.
  5. **Schema NaN Preservation:** In `opi/ingest.py` and `opi/actuals.py`, preserved missing numeric values as `np.nan` rather than coercing to `0.0`.
- **Verification:**
  - 25 regression tests in `tests/test_ingest.py`, `tests/test_discover.py`, `tests/test_validation.py`, and `tests/test_actuals.py` passed.
- **Commit:** `6b972c0` `fix(phase23): data parsing fixes for comma prices, date anchors, and validation (Part 3)`

---

### Part 4: Retraining Pipeline, Calibration Split & Registry Re-Alignment
- **Files Modified:** `opi/retrain.py`, `scripts/retrain_challenger.py`, `model/registry.json`, `model/feature_ranges.json`, `opi/score.py`, `tests/test_retraining.py`, `tests/test_promotion.py`.
- **Changes Applied:**
  1. **Out-of-Sample Calibration Split:** Split training data chronologically 80% train / 20% calibration (`cal_df`). Fitted `PlattCalibrator` out-of-sample on `cal_df` rather than training split, eliminating optimistic probability miscalibration.
  2. **Calibration Residuals for Conformal Width:** Derived `conformal_half_width_80` from out-of-sample calibration residuals (`cal_residuals`). Enforced policy floor coverage check ($\ge 70\%$) before accepting intervals.
  3. **Outcome Corrections Wiring:** In `opi/retrain.py` `evaluate_shadow_promotions()`, loaded effective actual gains from `predictions/outcome_corrections.csv` (correcting Paras Healthcare to 3.90% actual).
  4. **Multi-Model Evaluation Cooldown:** Updated `last_promo_date = today` and `champ_version = mod_name` inside the candidate iteration loop so subsequent candidates in a single run are subject to the 60-day cooldown.
  5. **Challenger Model Alignment:** Aligned `scripts/retrain_challenger.py` with champion model architecture: exact 30 features via `model.train.prep`, HistGradientBoosting hyperparameters, categorical levels encoding, and out-of-sample calibration with `PlattCalibrator`.
  6. **RFC 8259 JSON Compliance:** In `model/feature_ranges.json`, replaced invalid unquoted `NaN` tokens with valid `null`. Handled `meta.get("max") is not None` safely in `opi/score.py`.
  7. **Feature Range Percentile Clamping:** Capped subscription maxima (`sub_qib`, `sub_nii`, `sub_total`) at `p99` percentiles to eliminate extreme legacy application count outliers.
  8. **Model Registry Metadata Reconciliation:** Updated `model/registry.json` active champion metadata to reflect exact training window (`"2010-01-04 to 2025-05-28"`) and exact 30 features matching artifact. Confirmed `v4.1.0-202611` marked `role: retired`.
  9. **Retraining CLI Dry-Run:** Enforced `--execute` flag in `opi/retrain.py` `run_monthly_retrain_cli()`, exiting early with a dry-run notice when omitted.
- **Verification:**
  - 18 tests in `tests/test_retraining.py` and `tests/test_promotion.py` passed.
- **Commit:** `47d56b0` `feat(phase23): retraining calibration, promotion gates, and registry metadata (Part 4)`

---

### Part 5: Dashboard and Reporting Hardening
- **Files Modified:** `opi/report.py`, `scripts/verify_pages.py`, `tests/test_dashboard.py`.
- **Changes Applied:**
  1. **HTML Escaping (XSS Prevention):** Applied `html.escape()` across all dynamically rendered user/web input in `opi/report.py` (`company`, `notes`, `status`, `listing_date`, `reason` in forward rows, pre-listing predictions, bidding open IPOs, and listed outcome pending tables).
  2. **Model Attribution Isolation:** Filtered `model_versions.csv` parsing strictly to `role == "champion"`, preventing shadow candidate rows from overriding champion forward predictions.
  3. **Retired Model Filtering:** Excluded models with `role == "retired"` or `status == "retired"` from the Registered Models table in the dashboard.
  4. **Dynamic Interval & Range Reading:** Dynamically read `conformal_half_width_80` and `calibrated_probability_range` from champion model metadata in `model/registry.json` rather than hardcoding.
  5. **IST Timestamping:** Standardized dashboard generation timestamp (`generated_at`) and reference date (`ref_date_str`) to explicit Indian Standard Time (`Asia/Kolkata`). Updated `scripts/verify_pages.py` timestamp regex parser to handle ISO strings with or without subseconds/timezone offsets.
  6. **Test Isolation:** Ensured all dashboard tests use isolated `tmp_path` fixtures, guaranteeing zero writes to production `dashboard/index.html` or `predictions/pre_listing_predictions.md`. Added XSS payload escape test and retired model exclusion test.
- **Verification:**
  - `pytest tests/test_dashboard.py tests/test_reporting.py -q` passed cleanly.
  - Zero modifications to production files in working tree after test execution.
- **Commit:** `1ec4493` `feat(phase23): dashboard html escaping, timezone correction, and dynamic intervals (Part 5)`

---

### Part 6: Closeout & Final Verification
- Executed full test suite (`pytest -q`): 372 passed, 1 skipped in 208.67s.
- Executed complete verification suite (`python scripts/verify_all.py`): 91 pass, 0 warn, 0 fail.
- Generated and saved full verification log to `phases/Phase 23/final_run.txt`.
- Documented findings, verdicts, and closeout status in `phases/Phase 23/3_outcome_and_verdict.md` and `phases/Phase 23/report.md`.
