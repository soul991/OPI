# Phase 29 Part 1: Verification of Phase 28 Before Starting

**Branch:** `phase-29-remediation-3` (branched from `phase-28-remediation-2` at `994bcee`)  
**Python interpreter:** `/opt/anaconda3/bin/python` (conda base)

## 1. Git Tree, Worktrees, and Scratch Branches (Step 1)

- `git status`: clean working tree on `phase-28-remediation-2` (`994bcee`) prior to creating `phase-29-remediation-3`.
- `git worktree list`: single active worktree (repository root); zero leftover worker worktrees.
- `git branch -a`: zero leftover temporary/author branches remain.

## 2. Baseline Test Suite & Verification (Step 2)

- `/opt/anaconda3/bin/python -m pytest -q`: **`533 passed, 336 warnings in 62.15s`** (`0` failed, `0` errors).
- `/opt/anaconda3/bin/python scripts/verify_all.py`: **`SUMMARY: 100 pass, 1 warn, 0 fail`** (including fresh-clone pytest `533 passed, 336 warnings in 51.58s`).
- **Cause of the 1 WARN:** pre-existing `[WARN] gmp_sourced.csv has rows  0 rows (vacuous pass rejected; historical backfill reverted)`.

## 3. Verification of `D-139`, `D-148..D-155`, and `phases/Phase 28/` (Step 3)

- Audited via `git show --stat` and `pytest --collect-only -q` for `D-139` (`6b972c0`, `705725c`, `58d8645`), `D-148` (`6a46e8e`), `D-149` (`786b295`, `c4e6b2c`), `D-150`, `D-151` (`1235a59`), `D-152`, `D-153` (`705725c`), `D-154` (`58d8645`), and `D-155` (`5908d5c`, `e322d73`): all cited files exist on disk and all 5 referenced `DEFECTS.md` regression tests collect cleanly.
- Verified `phases/Phase 28/` contains only the 7 expected `.md` files (no stray directories) and all 85 referenced paths resolve cleanly on disk with zero absolute file-URI or local home-directory path leaks.
- **Minor citation fault fixed (`2035be7`):** `phases/Phase 28/1_planning_and_goals.md:8` referenced superseded `a2d288b` instead of ancestral `f47c545`; updated to `f47c545`.

## 4. A01 Call-Site Audit & Future-Date Guard (Step 4)

Every call site of `compute_recent_ipo_avg_gain` and `get_market_data` (and active `recent_ipo_avg_gain` producers) was inspected:

| Caller / Symbol | Passed `as_of_date` Semantics | Real Scoring Time Enforcement & Finding |
|---|---|---|
| `scripts/score_ipo.py::get_market_data(as_of_date)` -> `compute_recent_ipo_avg_gain(as_of_date)` | Caller's `as_of_date`; filters strictly `listing_date < as_of_date` | Enforces `listing_date < as_of_date` on `ipo_master.csv` (fails on 0 eligible rows). |
| `scripts/score_ipo.py::score_and_log_ipo` | IPO `close_date` (`get_market_data(as_of_date=close_date)`) | **Gap found:** `listing_date <= today_dt` checked up front, but `close_date <= today_dt` was only checked inside `validate_candidate_for_forward_logging` (`L430`, skipped under `dry_run=True`) *after* `get_market_data`. **Fixed in `b1a51a6`** (now rejects `close_date > today_ist` before `ingest_ipo_data`/`get_market_data`, including under `dry_run=True`). |
| `opi/stage_preview.py::run_preview_stage` | Today's IST scoring date / closing date (`as_of_date or get_today_ist()`) | **Gap found:** Explicit future `as_of_date > today_ist` passed directly to `run_preview_stage` was accepted. **Fixed in `b1a51a6`** (rejects `as_of_date > today_ist` with `ValueError` up front). |
| `opi/research_agent.py` / `opi/schema.py` / `app/main.py` | Does not query `ipo_master.csv` or `get_market_data`; grounded solely from snapshot HTML / mock fixtures | Safe from master future leakage. |
| `scripts/score_oct19_ipos.py` / `scripts/legacy/` | Deprecated historical Phase 10 script | Offline/unused; scheduled for deprecation refusal under Part 2 (`D-150`). |

## 5. A10 `MarketDataUnavailable` Caller Audit (Step 5)

- `scripts/score_ipo.py::score_and_log_ipo`: catches `MarketDataUnavailable`, prints `[SKIPPED_MARKET_DATA_UNAVAILABLE]`, logs `SKIPPED_MARKET_DATA_UNAVAILABLE` to `run_log.csv` when `not dry_run`, and re-raises. **Updated in `76442db`:** `main()` now catches `(MarketDataUnavailable, ValueError)` and exits `1` cleanly without a raw traceback.
- `opi/stage_preview.py::run_preview_stage`: explicitly catches `MarketDataUnavailable` (logs warning cleanly, retains A07 fallback defaults without traceback); `opi/notify_run.py` wraps runner cleanly.
- `opi/run_daily.py`: **Updated in `76442db`:** catches `MarketDataUnavailable` explicitly before general `Exception` so a failed market lookup does not emit a duplicate `SKIPPED_SCORING_ERROR` row after `score_and_log_ipo` logged `SKIPPED_MARKET_DATA_UNAVAILABLE` (verified zero raw tracebacks).
- `app/main.py`: never calls `get_market_data` / `compute_recent_ipo_avg_gain`; UI exception handling is broadened in Part 6 (`A13`).

## 6. A04 Legacy Reader & Label Check (Step 6)

- Grepped `scripts/`, `opi/`, `app/`, `dashboard/`, `docs/`, `README.md`, and `phases/Phase 28/`: zero references to `brier_score`, `brier_score_supp`, `conformal_coverage_pct`, `"Coverage 95% Wilson CI"`, or `"Supplementary Brier"` exist outside historical retrospective Phase 28 summaries/addendum and audit text. `scripts/final_evaluation.py` prints `NOT_READY (n=13 of 30)` cleanly.

## 7. Part 1 Disposition (Step 7)

- Committed Part 1 fixes prior to `phase29-gate-a`: `2035be7` (Phase 28 planning doc hash citation), `b1a51a6` (future `close_date`/`as_of_date` rejection in `score_and_log_ipo` & `run_preview_stage`), and `76442db` (deduped `MarketDataUnavailable` `run_log.csv` + CLI `ValueError` handling), recorded as `D-160` (`FIXED`).
- Prepared `DEFECTS.md`: reopened `D-144` (`A03`) as `PARTIAL` pending Part 2 completion, and registered `D-156` (`A08`), `D-157` (`A05`), `D-158` (`A12`), and `D-159` (`A13`).
