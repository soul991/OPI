# Phase 23: Planning and Goals

**Phase Title:** Short-Term Defect Remediation & Pre-Retrain Hardening  
**Execution Window:** November 19, 2026 – November 30, 2026  
**Deadlines:**  
- Part 1 (Alert Safety): Push before 2026-11-23 (Mahanadi Coalfields bidding close) and before Crystal Crop Protection listing on 2026-11-26.  
- Parts 2 to 5: Push before 2026-12-01 (scheduled monthly retrain).

---

## 1. Scope & Objectives

Following the 2026-11-18 full audit and Phase 22 stabilization, Phase 23 addresses the short-term defects across 5 core areas:

1. **Part 1: Alert Safety & Reliability (Urgent)**
   - Wire `opi/stage_listing.py` to real verified actuals via `opi.actuals` and enforce a 2-day listing lookback cutoff.
   - Harden token sanitization in `opi/notify.py`, `catalyst/opi_trigger/main.py`, and `opi/notify_run.py` to capture `/bot<token>` URL formats.
   - Scope `scripts/manage_alerts.py` issue tracking per workflow and redact Telegram secrets.
   - Add shared concurrency groups and rebase logic to GitHub workflows and `scripts/watchdog.py`.
   - Align watchdog hard-fail threshold to Day 8 per D-109 across code and docs.
   - Upgrade `monthly_retrain.yml` failure alerts to `manage_alerts.py` and resolve Issue #29.

2. **Part 2: Research Agent & Scoring Inputs**
   - Eliminate hardcoded fixture injection in `opi/research_agent.py` for live providers (`openrouter`, `gemini`).
   - Harden prompt defense (`</untrusted_web_data>`), restrict URL fetches to snapshot set, smart-extract relevant sections before truncation, and send Gemini API keys in request headers.
   - Fix numeric sanitizer negative signs (`-3.03%`), handle `"N/A"` strings and scalar proposals safely.
   - Require proposed values to appear in both quoted text and page HTML in `opi/collect.py`.
   - Stop hardcoding `fresh_issue_pct=50`, `ofs_pct=50`, `model_version="v4.0.0-champion"`, and `sector="Other"` in `scripts/score_ipo.py`. Read genuine values and registry metadata.

3. **Part 3: Data Parsing & Ingestion Integrity**
   - Strip commas from prices (e.g., `"₹1,358"`) in `opi/actuals.py`, `opi/outcomes.py`, and `opi/ingest.py`.
   - Anchor date matching in `opi/ingest.py` to whole tokens (`"2-nov"` vs `"12-nov"`) and ensure parseable `gmp_as_of_date`.
   - Support year rollover (Dec/Jan) in `opi/discover.py` and remove test fixture fallback from production paths.
   - Ensure IST timezone awareness and word-boundary matching in `opi/validate.py`.
   - Preserve `NaN`/`None` for missing splits in `opi/schema.py` without fabricating sector or exchange.

4. **Part 4: Retraining Pipeline & Model Registry (Pre-Dec 1)**
   - Fit `PlattCalibrator` on held-out calibration split in `opi/retrain.py`, derive conformal half-width from out-of-sample residuals, and enforce policy coverage floors.
   - Apply `data/outcome_corrections.csv`, protect `champ_version` from overwrite, update cooldown dates, add ECE/conformal/SHA checks, wire `--execute` flag, and test KEEP/cooldown paths.
   - Align `scripts/retrain_challenger.py` with champion architecture and leak-free out-of-sample calibration.
   - Reconcile `model/registry.json` and `model/feature_ranges.json` metadata (30 features, valid JSON ranges with percentile caps, retired `v4.1.0-202611`).
   - Preserve current champion model artifact (`ipo_model.joblib`).

5. **Part 5: Dashboard & Reporting Hardening**
   - Apply HTML escaping to company names, notes, and run log details in `opi/report.py`.
   - Exclude retired models from shadow counts and display blocks.
   - Filter `model_versions.csv` mappings to `role == "champion"`.
   - Format publication timestamps in real IST (`Asia/Kolkata`) and sync `scripts/verify_pages.py`.
   - Read conformal half-width and measured range dynamically from model artifact.
   - Isolate dashboard tests to `tmp_path` fixtures.

6. **Part 6: Verification & Closeout**
   - Full test suite green with zero working tree leaks.
   - `verify_all.py` reporting 100% PASS.
   - Deliver closeout `report.md` accounting for all fixed and deferred findings.

---

## 2. Governance & Constraints
- Immutable history: Phase 1 through Phase 22 remain untouched.
- `data/ipo_holdout_test.csv` is immutable.
- Champion model artifact is preserved.
- Zero secrets committed or printed.
- One git commit per part with regression tests.
