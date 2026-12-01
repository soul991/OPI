# Phase 28 Report: Audit Remediation 2 (`A01`, `A10`, `A04`, `M-10` / `D-139`)

**Branch:** `phase-28-remediation-2` (branched from `phase-27-remediation-1` at `f09e7bb`)  
**Interpreter:** `/opt/anaconda3/bin/python` (conda base)  
**Commits:** `6a46e8e` & `786b295` (Part 1 immutable writes), `f47c545` (`phase28-gate-a`), `e322d73` (`phase28-preregistration`), `5908d5c` (`A04`), `c4e6b2c` (`test_research_agent` isolation), `705725c` (`A01` / `M-10` / `D-139`), `58d8645` (`A10`), plus closeout documentation and `DEFECTS.md` commit.

---

## 1. Part 1 Results (Phase 27 Verification)

Full evidence is documented in `phases/Phase 28/prev_phase_check.md`.

1. **Git tree & Phase 27 layout:** Clean starting tree on `f09e7bb`, single worktree, zero leftover author branches, and zero stray `phases/Phase'/` or broken closeout links.
2. **Baseline test & verification runs:** `/opt/anaconda3/bin/python -m pytest -q` passed (`522 passed, 290 warnings in 50.39s`) and `/opt/anaconda3/bin/python scripts/verify_all.py` passed (`SUMMARY: 98 pass, 1 warn, 0 fail`, pre-existing empty `data/gmp_sourced.csv` `WARN`).
3. **`D-144`..`D-147` commit check:** `git show --stat` and test symbol checks confirmed all four commits (`d81fe0d`, `1343928`, `61e9cfe`, `7d70d56`) touch their stated files and tests.
4. **Remaining `write_bytes`/`write_text` & Tier 1 live path:**
   - Fixed active `opi/ingest.py::save_raw_market_data` (`6a46e8e`, `D-148`) and `opi/collect.py` (`786b295`, `D-149`); isolated `tests/test_research_agent.py` to `tmp_path` (`c4e6b2c`).
   - Verified `opi/actuals.py::execute_two_tier_outcome_chain` uses `write_immutable` on Tier 1 live raw JSON (`L2050-2055`); recorded inner `record_actual_from_exchange`/`record_actual_from_tier2` un-revisioned `.open("xb")` `{sha12}.{txt,json}` manifests, Tier 1 live `L2063` raw-JSON `_verify_page` mismatch, `opi/market.py` (`write_bytes`/`write_text` + `overwrite=True`), and legacy `scripts/apply_paras_correction.py` / `scripts/score_oct19_ipos.py` as `OPEN` (`D-150`).
5. **`offline_cache=False` compatibility:** Verified zero GitHub Actions workflows or callers (`scripts/score_ipo.py`, `opi/stage_preview.py`, `opi/run_daily.py`) break under `offline_cache=False`.
6. **Read-only HD Fire Protect forensics (`D-151` `OPEN`):** Single commit `1235a59` introduced both `.html` and `.json`; the Git blob and disk `.html` hash to `f15bd45e63b8...` (LF), while converting those bytes to CRLF reproduces `1995cac2f37d...` (manifest `snapshot_sha256`). Cause: CRLF-to-LF normalization at capture/commit time inside `1235a59`, not a post-commit overwrite.
7. **Historical evidence gap & 9 drift rows (`D-152` `OPEN`):** Tabulated the 9 forward rows with manifest `official_opening_price` drift (`HD Fire Protect`, `Fusion CX`, `Zetwerk`, `Sahajanand Medical`, `Tonbo Imaging`, `Jio Platforms`, `EAAA India Alternatives`, `M.K.Sons Fine Jewels`, `SFC Environmental Technologies`, plus `Paras Healthcare` vs `720.0`) without editing `data/ipo_master.csv` or evidence files.

---

## 2. Changes Per Finding

### `A01` & `M-10` / `D-139` — Remove Future Leakage in `recent_ipo_avg_gain` (`705725c`, `D-139` / `D-153`)
- **`scripts/score_ipo.py` (`L45-93`, `L199`, `L293`):**
  - Added `_parse_normalized_date` and `compute_recent_ipo_avg_gain(as_of_date, master_path=None, window=5)` which parses `as_of_date`, filters `data/ipo_master.csv` strictly to `listing_date.dt.normalize() < as_of_dt` with valid finite `listing_gain_pct`, stable-sorts by `listing_date` (`kind="mergesort"`), averages up to 5 prior rows (averaging `1..4` rows when fewer than 5 exist), and raises `ValueError` on `0` eligible rows without returning a fixed default.
  - Wired `get_market_data(as_of_date)` (`L199`) and `score_and_log_ipo` (`L293`: `get_market_data(as_of_date=close_date)`) cleanly.
- **`opi/stage_preview.py` (`L427`):** Passed `as_of_date=close_date` explicitly into `get_market_data(as_of_date=close_date)`. Checked all `recent_ipo_avg_gain` callers across active modules (`opi/stage_preview.py` and `scripts/score_ipo.py` covered; legacy/deprecated `scripts/legacy/` and `scripts/score_oct19_ipos.py` untouched).
- **Tests (`tests/test_score_ipo_leakage_and_market.py`, 4 Part 2 tests):** Covers strict `< as_of_date` filtering (excluding same-day & future rows), `1..4` partial averaging and `0`-row `ValueError`, caller `as_of_date` forwarding, and end-to-end `score_and_log_ipo` invariance when appending a future `+500%` IPO to a copied master CSV.

### `A10` — Dynamic 60-Day Market Lookback & Missing-Bar Handling (`58d8645`, `D-139` / `D-154`)
- **`scripts/score_ipo.py` (`L41-42`, `L96-215`, `L292-305`, `L496-498`):**
  - Removed hardcoded `start="2026-08-01"`.
  - Added `MarketDataUnavailable(RuntimeError)` and `_download_and_normalize_close` computing `start_date = (dt - pd.Timedelta(days=60)).strftime("%Y-%m-%d")` and `end_date = (dt + pd.Timedelta(days=1)).strftime("%Y-%m-%d")`, handling `MultiIndex` columns and tz-naive normalized indices, dropping NaN `Close` and bars strictly after `as_of_dt`, and validating non-empty `nifty`, `sub1` (`<= dt`), `sub0` (`<= dt - 30d`), `vix`, `sub_v` (`<= dt`), and finite `p0 > 0` before `.iloc` indexing.
  - Raises `MarketDataUnavailable` naming ticker and `[start_date .. as_of_date]` (never `IndexError`), with zero silent default values in `scripts/score_ipo.py`.
  - Callers: `score_and_log_ipo` logs `SKIPPED_MARKET_DATA_UNAVAILABLE` (when `not dry_run`) and re-raises; `main()` exits `1` cleanly; `opi/stage_preview.py` (`L426-431`) explicitly catches `MarketDataUnavailable` with warning logging while leaving A07 preview defaults untouched; `opi/run_daily.py` handles raised `MarketDataUnavailable` cleanly.
- **Tests (`tests/test_score_ipo_leakage_and_market.py`, 4 Part 3 mocked-`yfinance` tests):** Covers dates `< 2026-08-03`, dates `> 2026-08-03`, dropping returned bars `> as_of_date` and NaNs, empty DataFrames / missing 30d-back or VIX bars raising `MarketDataUnavailable`, and caller error handling.

### `A04` — Conformal Interval Labeling & Brier Target Alignment (`5908d5c`, `D-155`)
- **Preregistration Addendum (`phases/Phase 28/preregistration_addendum.md`, `e322d73`):** Preserved `phases/Phase 13/preregistration_final_eval.md` completely untouched and recorded addendum (`2026-12-01`, `D-155`) quoting original Brier and conformal interval clauses.
- **`scripts/final_evaluation.py` (`L74-236`, `L313-413`):**
  - Strictly labeled `conformal_half_width_80` / `get_champion_half_width` as nominal 80% (`80% Conformal Coverage`, `Nominal 80% (conformal_half_width_80)`).
  - Implemented `_compute_90_conformal_coverage` to compute 90% coverage (`conformal_coverage_90_pct`, `conformal_covered_count_90`, `conformal_wilson_ci_90`) ONLY when genuine `pred_gain_q05` and `pred_gain_q95` columns exist with finite `q05 <= q95` (never falling back to `conformal_half_width_80`); renders `"90% interval: not computed"` otherwise.
  - Replaced `brier_score` and `brier_score_supp` with target-aligned keys: `brier_gt10` (scoring `pred_prob_gt10` / `p_good` strictly against `actual_gain_pct > 10.0`) and `brier_gt0` (scoring dedicated `pred_prob_gt0` / `prob_gt0` / `p_gt0` against `actual_gain_pct > 0.0`, else `None` / `"not computed"`). Confirmed zero other readers of `brier_score` in `opi/`, `scripts/`, `app/`, or non-Phase-test code.
  - Preserved `TARGET_SAMPLE_SIZE = 30` and `NOT_READY (n=13 of 30)` behavior (`scripts/final_evaluation.py` exited `0` printing `NOT_READY (n=13 of 30)`).
- **Tests (`tests/test_final_evaluation.py`, `14` tests):** Kept `test_brier_score_evaluates_against_gain_gt_10` name for `D-122` continuity (recomputed against `> 10.0` = `0.81`, asserting `"brier_score" not in res`), replaced all `0.41` assertions, added `"90% interval: not computed"` missing/partial/invalid quantile tests, added real `pred_gain_q05`/`pred_gain_q95` 90% coverage tests, and added `brier_gt0` tests.

---

## 3. Verification Summary

- Targeted suites (`tests/test_score_ipo_leakage_and_market.py`, `tests/test_final_evaluation.py`, `tests/test_daily_agent.py`, `tests/test_stage_preview.py`, `tests/test_validation.py`, `tests/test_ingest_cache.py`, `tests/test_research_agent_schema.py`, `tests/test_discover_listed.py`, `tests/test_opi_pipeline.py`): **`78 passed, 214 warnings in 7.30s`**.
- Full `/opt/anaconda3/bin/python -m pytest -q` and `/opt/anaconda3/bin/python scripts/verify_all.py` executed post-closeout in Part 5.
