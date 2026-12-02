# Phase 32 Final Report: `D-142` (Comma-Price Parsing) and `D-140` (`retrain_challenger.py`)

**Branch:** `phase-32-remediation-5` (created from unmerged `phase-31-merge-prep` at `2e7beea`; `origin/main` at `1b810ff`)  
**Interpreter:** `.venv311/bin/python` (`Python 3.11.18`)  
**Strict Boundaries Observed:** Zero merges/pushes/tags/PRs; zero model promotions; zero `opi.retrain --execute` runs; zero modifications to `data/`, pre-existing `data/evidence/` files, `model/registry.json`, `model/challengers/`, `phases/Phase 13/preregistration_final_eval.md`, or `phases/Phase 30/open_defects.md`.

---

## 1. Part 1 Verification, Second `[WARN]` Investigation & Retired-Model Audit

- **Git & Baseline Health (`prev_phase_check.md`, `66be39a` `phase32-gate-a`):** Confirmed `phase-31-merge-prep` (`2e7beea`) unmerged into `origin/main` (`1b810ff`), single root worktree, zero stale scratch branches, baseline `.venv311` pytest **`701 passed, 14 warnings in 37.17s`**, `scripts/verify_all.py` **`SUMMARY: 109 pass, 1 warn, 0 fail`** (sole warn: empty `data/gmp_sourced.csv`), verified doc-only `git show --stat` diffs on `D-165`–`D-168` (`b64bfb9`, `7e9336a`, `5238a77`, `806093c`), and clean `phases/Phase 31/` file/link hygiene.
- **Root Cause of Trial Merge's Second `[WARN]`:** Re-running the isolated trial merge (`origin/main` `1b810ff` onto detached `2e7beea` in temporary `/tmp/p32_p1_trial`, cleaned afterward) produced **`SUMMARY: 109 pass, 1 warn, 0 fail`** (fresh clone `701 passed, 14 warnings in 37.47s`). Phase 31's transient 2nd warn at `d671cd9` (`[WARN] Phase 31: three required files  phase in progress`, `scripts/verify_all.py:223-224`) occurred solely because `2_building_and_execution.md` and `3_outcome_and_verdict.md` had not yet been committed at Step 2.2; no repository fix was required.
- **`verified_joblib_load` / `load_champion_model` Retired-Model Audit (`ec3b3c6`, `D-169`):** Audited every loader caller and closed gaps where `role == "retired"` or `status == "retired"` was only checked implicitly or partially:
  - `opi/score.py::load_champion_model`: now raises `ModelIntegrityError` when `active_champion` entry has `role == "retired"` or `status == "retired"`.
  - `opi/log.py::_score_and_record_shadow_models` & `opi/retrain.py::evaluate_shadow_promotions`: explicitly skip `role == "retired"` or `status == "retired"` entries.
  - `scripts/log_prediction.py::load_model`: now refuses both `role == "retired"` and `status == "retired"` entries.
  - Verified with `tests/test_model_integrity.py::test_retired_models_never_loaded_by_any_active_path` (`10 passed in 2.69s` on `test_model_integrity.py`).

---

## 2. Part 2 Summary: `D-142` Comma-Price Parsing & Impact Scan (`c954440`)

- **TDD Verification:** Red phase ran [tests/test_actuals_comma_prices.py](../../tests/test_actuals_comma_prices.py) before editing `opi/actuals.py`: **`24 failed, 2 passed in 0.35s`**, confirming `_extract_table_open` truncated `"1,358.00"` -> `Decimal("1")` and `"Rs. 1,25,000.50"` -> `Decimal("0.1")`, accepted ambiguous `"1,35"`/`"1,3580"`, and `parse_source_value_metadata` left `exchange="UNKNOWN"` on prose `listed at ₹1,358.00 on NSE`. After fixing [opi/actuals.py](../../opi/actuals.py), targeted actuals/hardening tests passed: **`152 passed in 1.61s`**.
- **Code Changes (`c954440`):**
  - Replaced naive comma-splitting in `_extract_table_open` with format-aware tokenization (`_is_csv_table_line` + `csv.reader` for delimited CSV rows like `Open,720.03,High` and quoted `"1,358.00"`, TSV/whitespace tokenization otherwise) and strict Western/Indian digit-group validation (`_STRICT_GROUPED_NUMBER_RE` in `_parse_strict_price` / `_parse_price_cell`), rejecting malformed groupings (`1,35`, `1,3580`, unquoted split CSV prices) as `None`.
  - Added `_group_indian_digits` and `_build_price_patterns` in `parse_source_value_metadata` matching ungrouped, Western grouped, Indian grouped, and integer price tokens (with boundary lookahead `(?!\d|\.\d|,\d)`) across HTML structure and `₹`/`&#8377;`/`Rs.`/`INR` prose contexts.
- **Read-Only Impact Scan (`174` Evidence Files, [parser_impact.md](./parser_impact.md)):**
  - Compared `70f847c:opi/actuals.py` vs updated `opi/actuals.py` across all `174` files (`38` in `actuals/` including `pending/`, `20` in `audit/`, `11` in `gmp/`, `33` in `market/`, `56` in `research/`, `16` in `subscription/`) with both stored manifest price and `extracted_price=None`.
  - **`0` diffs** in `_extract_table_open`, `value`, `exchange`, or `data/ipo_master.csv` outcome values.
  - **`1` metadata label refinement only:** `data/evidence/actuals/2026-10-28_paras-healthcare-limited_groww_tier2b.txt` shifted `quantity` from `'open'` -> `'listing_price'` (at unchanged `value=720.0`, `exchange='UNKNOWN'`), matching the Groww article prose and manifest `parsed_listing_price: 720.0`. **`0` new `OPEN` data-repair defects warranted** (`D-152` remains the pre-existing record for row `738` drift).

---

## 3. Part 3 Summary: `D-140` Challenger Evaluation & Invalidation Notice (`7b7a1b7`, `784de2f`)

- **Pre-Fix Audit & Invalidation Notice ([retrain_eval_findings.md](./retrain_eval_findings.md), `7b7a1b7`):**
  - Measured `149` exact `(company, listing_date)` `data/ipo_holdout_test.csv` rows (`2025-09-17..2026-10-08`) inside `data/ipo_master.csv` (`743` valid rows):
    - `rolling=True` evaluated `208/410` Champion in-sample rows (`<= 2025-05-28`) + all `149` holdout rows and crashed on Python 3.11 / scikit-learn in `2022Q1` (`ValueError: window shape cannot be larger than input array shape`).
    - `--no-rolling` trained Challenger on `12` holdout rows (`594` `df_train`) and evaluated `137/149` (`91.9%`) holdout rows (`149` `df_test`), while borrowing Champion's `23.13%` `conformal_half_width_80`.
  - **Dated Notice (`2026-12-02`):** Prior `scripts/retrain_challenger.py` comparison reports associated with **`v4.2.0-202611`** (`docs/monthly_challenger_comparison.md` in `bbbbdda`) and **`v4.3.0-202612`** (`origin/main` `1b810ff`) are **INVALID and MUST NOT be used for promotion decisions**.
- **Fixes Applied (`784de2f`, [scripts/retrain_challenger.py](../../scripts/retrain_challenger.py) & [docs/retraining_policy.md](../../docs/retraining_policy.md)):**
  - Strict upfront holdout exclusion (`_exclude_holdout_rows`, fail-closed if holdout missing).
  - Fail-closed active Champion cutoff (`_resolve_champion_cutoff` parsing `training_window` end date `2025-05-28`); evaluates every model strictly past its own last training date (`listing_date > max(champ_train_end, chall_train_end)`).
  - Computes Challenger's own 80% calibration residual quantile (`24.12%` static / `22.24%` mean walk-forward across post-cutoff folds, or `"not computed"` failing closed when uncalibrated).
  - Intersects valid predictions identically across both models (`n` reported), fails closed cleanly with `"insufficient data (n=...)"` when `n < 20` without lowering `opi/retrain.py` promotion thresholds or writing `model/`.
  - Synchronized `docs/retraining_policy.md` Section 3 with holdout isolation, strict post-cutoff intersection, own conformal width, and small-cohort rules.
- **Rewritten / Added Tests & Dry-Run Verification:**
  - Added [tests/test_challenger_evaluation.py](../../tests/test_challenger_evaluation.py) (Red `11 failed` -> Green `12` tests covering leakage, missing `training_window` fail-closed, poisoned-holdout isolation, missing holdout fail-closed, own vs Champion conformal half-width, uncalibrated `"not computed"`, cross-cutoff & `NaN` same-rows intersection, and `n=12`/`n=0` `insufficient data` fail-closed).
  - Updated [tests/test_retraining.py](../../tests/test_retraining.py) assertions and re-coupled [tests/test_part5_quality.py](../../tests/test_part5_quality.py) (`test_challenger_retrain_no_window_leakage`) directly to `run_challenger_comparison` (`47 passed in 26.67s` across `test_challenger_evaluation.py`, `test_retraining.py`, `test_part5_quality.py`, `test_governance.py`, `test_docs.py`).
  - Read-only CLI checks (`git status` clean, zero `model/` or `data/` changes):
    - `.venv311/bin/python scripts/retrain_challenger.py --no-rolling --report /tmp/monthly_challenger_comparison.md`: `n=53` (`149` holdout excluded), `Champion MAE 7.17%` vs `Challenger MAE 8.77%` (`+1.60%`, 95% CI `[-0.20%, +3.63%]`), `ECE 0.1235 vs 0.1561`, `Brier 0.1160 vs 0.1427`, `ROC-AUC 0.9121 vs 0.9273`, `80% coverage 98.1% (hw=23.13%) vs 98.1% (hw=24.12%)`, `DO NOT PROMOTE`.
    - `.venv311/bin/python scripts/retrain_challenger.py` (`rolling=True` post-cutoff quarters `2025Q2`, `2025Q3`, `2026Q4`): `n=53`, `Champion MAE 7.17%` vs `Challenger MAE 8.32%` (`+1.15%`, 95% CI `[-0.19%, +2.62%]`), `80% coverage 98.1% (hw=23.13%) vs 100.0% (hw=22.24%)`, `DO NOT PROMOTE`.

---

## 4. Defect Register Update & Remaining Open Defects

In [DEFECTS.md](../../DEFECTS.md) (verified `78 passed in 18.89s` alongside `test_reporting.py` and `test_dashboard.py`; [phases/Phase 30/open_defects.md](../Phase%2030/open_defects.md) intentionally preserved unmodified for historical immutability under `check_immutable_history`):

| Defect ID | Old Status | New Status | Resolution / Commit |
|---|---|---|---|
| `D-140` | `OPEN` (`High`) | **`FIXED`** | `7b7a1b7`, `784de2f` (`scripts/retrain_challenger.py`, `docs/retraining_policy.md`) |
| `D-142` | `OPEN` (`Medium/High`) | **`FIXED`** | `c954440` (`opi/actuals.py`) + [parser_impact.md](./parser_impact.md) |
| `D-169` | *(new Part 1)* | **`FIXED`** | `ec3b3c6` (retired-model fail-closed guards across active/shadow loaders) |
| `D-170` | *(new Part 3)* | **`FIXED`** | `7b7a1b7`, `784de2f` (Python 3.11 `2022Q1` crash, `training_window` gate, legacy comparison invalidation notice, `insufficient data (n=...)`) |

Remaining `6` unresolved defects in `DEFECTS.md` (plus `7` `ACCEPTED`): `D-152` (`High`, `OPEN`), `D-026` (`High`, `NOT FIXED`), `D-096` (`High`, `PARTIAL`), `D-151` (`Medium`, `OPEN`), `D-013` (`Medium`, `PARTIAL`), `D-143` (`Low`, `OPEN`).

---

## 5. Phase 33 Recommendation (Risk-Ordered; Excludes `D-152` Repair Design)

1. **`High` — Live Research-Run Staging Verification (`D-026`, `NOT FIXED`):** Observe the next scheduled `daily.yml` production run to verify `data/research_runs/*.json` artifacts commit cleanly via `daily.yml:96` alongside `predictions/run_log.csv` (acknowledging pre-`9786127` historical artifacts are unrecoverable) and close/reclassify `D-026`.
2. **`High` — Tier 2b Outcome Automation Reliability (`D-096`, `PARTIAL`):** Automate Tier 2b two-source independent verification when Yahoo Finance listing-day OHLC bars are delayed or absent so new listings do not stall in manual review.
3. **`Medium` — Historical Evidence Provenance Closure (`D-151` `OPEN`, `D-013` `PARTIAL`):** Add signed historical reconciliation addenda for the `2026-10-21` `HD Fire Protect Limited` LF vs CRLF `snapshot_sha256` discrepancy (`D-151`) and the unrecoverable Phase 7 Chittorgarh audit snapshots (`D-013`).
4. **`Low` — Remaining Hardening Unit Tests (`D-143`, `OPEN`):** Add dedicated unit tests covering `opi/stage_listing.py` NaN formatting and `scripts/preview_vs_forward.py::_parse_date`.
5. *(Blocked / Excluded pending owner policy decision)* **`D-152` (`High`, `OPEN`):** Reconciliation of historical rows `0..730` and `10 of 12` promoted forward rows (`731..742`) plus post-reconciliation handling of `v4.2.0-202611` / `v4.3.0-202612` remains deferred awaiting explicit maintainer policy direction.
