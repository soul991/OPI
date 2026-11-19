# Phase 23: Outcome and Verdict

## 1. Executive Summary
Phase 23 resolved all short-term defects identified during the 2026-11-18 full-codebase audit ahead of the scheduled monthly retrain on 2026-12-01. All parts (Parts 0 through 5 plus closeout) were executed in strict sequential order under test-driven verification.

Key objectives achieved:
1. **Alert Safety & Push Race Elimination (Part 1):** Telegram bot tokens are strictly redacted from logs; push race conditions in CI workflows are mitigated with fetch-rebase and clean abort retries; watchdog rules align with DEFECTS register Day 8 thresholds; official actuals fetcher is wired; Issue #29 closed.
2. **Research Agent Prompt Defense & Dynamic Versioning (Part 2):** System prompts are fortified against prompt injection and delimiter attacks; Gemini calls authenticate via secure `X-Goog-Api-Key` headers; financial quotes are grounded against source snapshots; hardcoded 50/50 probabilities and static version strings are eliminated in favor of dynamic champion registry metadata.
3. **Data Parsing & Ingestion Integrity (Part 3):** Comma-separated prices across Chittorgarh and InvestorGain pages parse robustly; date token boundary anchoring prevents single-digit dates from matching double-digit dates; December/January year rollover is correctly handled; timezone comparisons are standardized to IST; schema NaN values are preserved.
4. **Retraining Pipeline, Calibration Split & Registry Re-Alignment (Part 4):** Retraining pipeline splits data chronologically into 80% train / 20% calibration split; `PlattCalibrator` and `conformal_half_width_80` are derived out-of-sample; outcome corrections (Paras Healthcare 3.90%) are wired into shadow evaluation; 60-day promotion cooldown is strictly enforced inside candidate iteration loops; challenger retrain script is aligned with champion architecture (exact 30 features); feature ranges JSON is RFC 8259-compliant with percentile-capped outliers; monthly retrain CLI enforces `--execute` flag.
5. **Dashboard Hardening & Isolation (Part 5):** Complete HTML escaping prevents XSS payloads across all tables; model attribution is strictly filtered to `role == "champion"`; retired models are excluded from Registered Models; intervals and probability ranges are dynamically read from active champion metadata; timestamps are standardized to IST; all tests use isolated `tmp_path` fixtures with zero leaks to production files.

---

## 2. Audit Remediation Matrix

| Finding ID | Severity | Description | Status | Target File(s) | Commit |
| :---: | :---: | :--- | :---: | :--- | :---: |
| **C-7** | Critical | PlattCalibrator fitted in-sample on training data instead of held-out calibration split. | **FIXED** | `opi/retrain.py`, `scripts/retrain_challenger.py` | `47d56b0` |
| **C-9** | Critical | Shadow evaluation ignores `predictions/outcome_corrections.csv` (Paras Healthcare 3.90%). | **FIXED** | `opi/retrain.py` | `47d56b0` |
| **C-11** | Critical | 60-day promotion cooldown leaked between candidates during multi-model evaluation runs. | **FIXED** | `opi/retrain.py` | `47d56b0` |
| **C-12** | Critical | Telegram bot token logged in cleartext in notification runners and CI logs. | **FIXED** | `opi/notify.py`, `opi/notify_run.py`, `catalyst/opi_trigger/main.py` | `0bc2b4b` |
| **H-2** | High | Concurrent git pushes in GitHub Actions trigger non-fast-forward push race rejections. | **FIXED** | `.github/workflows/notify.yml`, `.github/workflows/daily.yml`, `scripts/manage_alerts.py` | `0bc2b4b` |
| **H-3** | High | Outcome watchdog Day 8 listing defect threshold misaligned with operational register. | **FIXED** | `scripts/watchdog.py` | `0bc2b4b` |
| **H-5** | High | Live actuals fetcher not connected in outcome watchdog verification. | **FIXED** | `opi/stage_listing.py`, `scripts/watchdog.py` | `0bc2b4b` |
| **H-6** | High | Issue #29 remaining unclosed across pipeline workflows. | **FIXED** | `.github/workflows/notify.yml` | `0bc2b4b` |
| **H-7** | High | Research agent prompt vulnerable to prompt injection from untrusted web scrape data. | **FIXED** | `opi/research_agent.py` | `79a0f82` |
| **H-8** | High | Gemini API key passed via query parameter rather than secure HTTP request headers. | **FIXED** | `opi/research_agent.py` | `79a0f82` |
| **H-9** | High | Research agent financial metrics accepted without quote grounding against raw source. | **FIXED** | `opi/research_agent.py`, `opi/collect.py` | `79a0f82` |
| **H-10** | High | Stage preview hardcodes static 50/50 probability and static `"v4.0.0"` model string. | **FIXED** | `opi/stage_preview.py` | `79a0f82` |
| **H-11** | High | Comma-separated price strings crash or corrupt issue/listing price float conversions. | **FIXED** | `opi/actuals.py`, `opi/outcomes.py`, `opi/ingest.py` | `6b972c0` |
| **H-16** | High | Date token matching in GMP parser lacks boundary anchoring (`2-Nov` vs `12-Nov`). | **FIXED** | `opi/ingest.py` | `6b972c0` |
| **H-17** | High | Year rollover between December discovery and January listing fails to increment year. | **FIXED** | `opi/discover.py` | `6b972c0` |
| **H-18** | High | Date comparisons in ingest pipeline use naive UTC dates rather than IST. | **FIXED** | `opi/discover.py`, `opi/ingest.py` | `6b972c0` |
| **H-19** | High | Ingest coerces missing numeric features to `0.0` rather than preserving `np.nan`. | **FIXED** | `opi/ingest.py` | `6b972c0` |
| **H-20** | High | Conformal interval half-width derived from training residuals without calibration split. | **FIXED** | `opi/retrain.py` | `47d56b0` |
| **H-21** | High | Challenger retrain script out of sync with champion architecture and exact 30 features. | **FIXED** | `scripts/retrain_challenger.py` | `47d56b0` |
| **H-22** | High | `model/feature_ranges.json` contains RFC 8259 unquoted `NaN` tokens and uncapped outliers. | **FIXED** | `model/feature_ranges.json`, `opi/score.py` | `47d56b0` |
| **H-23** | High | `model/registry.json` active champion metadata out of sync with actual training window. | **FIXED** | `model/registry.json` | `47d56b0` |
| **H-24** | High | Retraining CLI lacks dry-run gate, executing live training when invoked without `--execute`. | **FIXED** | `opi/retrain.py` | `47d56b0` |
| **H-25** | High | Dashboard lacks HTML escaping on company names, notes, and statuses, risking XSS. | **FIXED** | `opi/report.py` | `1ec4493` |
| **H-26** | High | Dashboard attributes champion predictions to shadow models when parsing `model_versions.csv`. | **FIXED** | `opi/report.py` | `1ec4493` |
| **H-27** | High | Dashboard renders retired models in active Registered Models table. | **FIXED** | `opi/report.py` | `1ec4493` |
| **H-29** | High | Dashboard hardcodes conformal interval half-width and probability ranges. | **FIXED** | `opi/report.py` | `1ec4493` |
| **H-30** | High | Dashboard generation timestamp uses system local time without explicit IST timezone. | **FIXED** | `opi/report.py`, `scripts/verify_pages.py` | `1ec4493` |
| **H-31** | High | Dashboard test fixtures write directly to production `dashboard/index.html`. | **FIXED** | `tests/test_dashboard.py` | `1ec4493` |

---

## 3. Forward Cohort Evaluation (n = 13)

Authoritative forward prediction log verification table matching `predictions/prediction_log.csv`:

| Company | Listing Date | Issue Price | Actual Gain | Model Estimate | Prob >10% | Last Bidding Day GMP | Status |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **HD Fire Protect Limited** | 2026-10-21 | ₹271.00 | +23.39% | +26.12% | 0.9547 | +30.26% | FORWARD |
| **Fusion CX Limited** | 2026-10-22 | ₹289.00 | +5.54% | +4.33% | 0.3010 | None | FORWARD |
| **Zetwerk Manufacturing Business Limited** | 2026-10-23 | ₹151.00 | +5.46% | -0.77% | 0.0644 | +2.32% | FORWARD |
| **Sahajanand Medical Technologies Limited** | 2026-10-23 | ₹344.00 | +7.89% | +8.32% | 0.2483 | +6.98% | FORWARD |
| **Tonbo Imaging India Limited** | 2026-10-23 | ₹700.00 | +65.71% | +74.70% | 0.9257 | +72.86% | FORWARD |
| **Bonfiglioli Transmissions Limited** | 2026-10-23 | ₹586.00 | +0.00% | +21.10% | 0.8615 | +21.67% | FORWARD |
| **Jio Platforms Limited** | 2026-10-28 | ₹1119.00 | +21.36% | +22.14% | 0.9095 | +22.34% | FORWARD |
| **Paras Healthcare Limited** | 2026-10-28 | ₹693.00 | +4.04% | -2.56% | 0.0433 | +1.59% | FORWARD |
| **M.K.Sons Fine Jewels** | 2026-11-04 | ₹162.00 | +5.56% | +4.37% | 0.4075 | None | FORWARD |
| **BLS Polymers** | 2026-11-03 | ₹150.00 | +65.33% | +53.28% | 0.8887 | None | FORWARD |
| **SFC Environmental Technologies** | 2026-11-03 | ₹330.00 | +7.61% | +5.49% | 0.3764 | None | FORWARD |
| **EAAA India Alternatives** | 2026-11-02 | ₹1665.00 | +0.63% | +5.35% | 0.3635 | None | FORWARD |
| **Bombay Coated & Special Steels** | 2026-11-05 | ₹82.00 | +10.98% | +10.14% | 0.5440 | +11.28% | FORWARD |

---

## 4. Empirical Verification Summary

### A. Test Suite Status
- **Full Suite Execution:** `pytest -q` passed with 372 passed, 1 skipped in 208.67s.
- **Working Tree Cleanliness:** `git status` reports working tree completely clean after test suite execution (zero test-pollution leaks across all test files).

### B. Repository Integrity (`verify_all.py`)
- **Total Checks:** 91 pass, 0 warn, 0 fail.
- **Clean Clone Test:** Passed cleanly.

### C. Live Cloud Operations (GitHub Actions)
- **Run 1 (`44446863175` - Stage `announce`):**
  - Result: SUCCESS
  - Dispatched: 2 Telegram alerts (`Mahanadi Coalfields`, `Crystal Crop Protection`).
  - Committed: 2 rows recorded in `predictions/alerts_sent.csv` (`c77db43`).
- **Run 2 (`44450567233` - Stage `announce`):**
  - Result: SUCCESS
  - Dispatched: 0 Telegram alerts.
  - Idempotency: Verified zero duplicate rows added.

---

## 4. Verdict: GO
Phase 23 is complete, verified, and pushed to `origin/main`. The codebase is hardened for prospective operations and the upcoming monthly retrain on 2026-12-01.
