# Phase 22: Baseline Verification & Pre-Phase Recheck

**Execution Date:** 2026-11-19T00:58:00+05:30  
**Environment:** macOS (Darwin arm64), Python 3.14 / Conda base with `yfinance 1.8.0`, `pandas 3.0.3`, `scikit-learn 1.9.0`, `pytest 9.0.3`, `pydantic 2.13.4`.  
**Baseline Test Log:** `phases/Phase 22/baseline.txt` (333 passed, 1 skipped, 180 warnings).

---

## 1. Re-Verification Ledger (Part 0)

| ID | Check | Expected | Actual | Status | Remediating Part |
|:---:|---|---|---|:---:|:---:|
| **V-01** | Git sync state (`git fetch && git pull --rebase`) | Local synced with `origin/main` | Pulled 3 commits (`cd8f5a9..e3f0380`); clean fast-forward | **PASS** | Part 0 |
| **V-02** | Local unit test suite (`pytest -q`) | 333 passed, 1 skipped | 333 passed, 1 skipped (0:03:42) | **PASS** | Part 0 |
| **V-03** | Independent verification (`python scripts/verify_all.py`) | All past phases (1–21) and datasets pass | 88 passed; past phases 100% green; Phase 22 files expectedly pending | **PASS** | Part 0 |
| **V-04** | Phase 21 notification runs (`gh run list --workflow notify.yml`) | Active runs after 2026-11-14 | Zero runs after `2026-11-14T03:29:37Z` | **FAIL** | Part 3 |
| **V-05** | Telegram alerts log (`predictions/alerts_sent.csv`) | Announce row for Crystal Crop Protection | 0 rows recorded (only header present) | **FAIL** | Part 3 |
| **V-06** | Preview log existence (`predictions/preview_log.csv`) | File exists with header row | File does not exist on disk | **FAIL** | Part 3 |
| **V-07** | Zoho Catalyst configuration & entrypoint | Valid Python function schema & SDK exit calls | Invalid flat schema (`"stack": "python"`); calls Node.js `closeWithSuccess()`/`closeWithFailure()` | **FAIL** | Part 3 |
| **V-08** | Pre-listing markdown purity (`predictions/pre_listing_predictions.md`) | Only real active companies | Contaminated on `origin/main` with test fixtures (`Distinct Dates Corp`, `Same Dates Corp`, `n listed = 0 of 30`) | **FAIL** | Part 1 |
| **V-09** | Dashboard bidding-open display (`dashboard/index.html`) | Live display of Crystal Crop Protection | Overwritten by test executions during CI (`test_dashboard.py`, `test_pre_listing.py`) | **FAIL** | Part 1 |
| **V-10** | Master dataset fresh issue percentages (`data/ipo_master.csv`) | `fresh_issue_pct = 0.0` for 100% OFS issues | Rows 733, 736, 737, 738 (HD Fire, SMT, Tonbo, Bonfiglioli) have empty/NaN due to `0.0 or ""` bug | **FAIL** | Part 4 |
| **V-11** | Daily cloud pipeline status (`gh run list --workflow daily.yml`) | Recent scheduled runs succeed | All 5 recent daily runs succeeded (`44330365737` at 2026-11-18 14:59 UTC) | **PASS** | Part 0 |
| **V-12** | Scoring error handler syntax (`opi/run_daily.py:163`) | `str(score_err)` without kwargs | `str(score_err, run_log_path=target_run_log)` raises `TypeError` on exception | **FAIL** | Part 2 |
| **V-13** | Pre-scoring validation gates (`score_ipo.py` & `run_daily.py`) | Candidates validated before forward logging | Imported but never invoked | **FAIL** | Part 2 |
| **V-14** | Chittorgarh Quote primary exchange scope (`opi/actuals.py:1460`) | `primary_exchange` defined before use | `preferred_exchange=primary_exchange` used before assignment (line 1491), hidden by bare `pass` | **FAIL** | Part 2 |
| **V-15** | Hardcoded test dates (`test_daily_agent.py`, `test_research_agent_schema.py`, `test_market_evidence_job.py`) | Dates dynamic relative to today | Hardcoded `2026-11-20` (breaks Nov 20) and `2026-11-25` (breaks Nov 25) | **FAIL** | Part 1 |
| **V-16** | Notification workflow commit staging (`.github/workflows/notify.yml:106`) | Reliable git staging of alert state | `git add alerts_sent.csv preview_log.csv 2>/dev/null \|\| true` fails exit 128 when preview_log is missing, staging zero files | **FAIL** | Part 3 |
| **V-17** | Dry run idempotency burn (`opi/notify.py:83-86`) | Dry run never records persistent state | `send_telegram(..., dry_run=True)` returns `True`, burning alert keys in CSV | **FAIL** | Part 3 |
| **V-18** | Live preview features in `opi/stage_preview.py` | Real scraped inputs | Uses dummy constants (`100`, `50`, `1.0`), drops 10 features, breaking Regime C | **FAIL** | Part 3 |

---

## 2. Summary of Failures to Address

* **Part 1 (CI Breakage & Test Pollution):** Fixes **V-08**, **V-09**, **V-15** (must push before 2026-11-20).
* **Part 2 (Pipeline Crashes & Validation Gate):** Fixes **V-12**, **V-13**, **V-14**.
* **Part 3 (Alerts & Catalyst):** Fixes **V-04**, **V-05**, **V-06**, **V-07**, **V-16**, **V-17**, **V-18**.
* **Part 4 (Data Erasure):** Fixes **V-10**.
