# Phase 28 Planning and Goals: Audit Remediation 2 (`A01`, `A10`, `A04`, `M-10` / `D-139`)

**Branch:** `phase-28-remediation-2` (branched from `phase-27-remediation-1` at `f09e7bb`)  
**Protocol:** Follows `PHASE_PROTOCOL.md` and the Phase 28 remediation specification.

## Goals & Scope

1. **Part 1 — Verify Phase 27 & Fix Part 1 Faults (`a2d288b`):**
   - Verified clean branch/worktree state, absence of stray directories or broken Phase 27 links, baseline pytest (`522 passed`), `scripts/verify_all.py` (`98 pass, 1 warn, 0 fail`), and `D-144`..`D-147` commit/test fidelity.
   - Remediated active mutable evidence writers in `opi/ingest.py::save_raw_market_data` (`6a46e8e`, `D-148`) and `opi/collect.py` (`786b295`, `D-149`); verified zero workflow breakage from `offline_cache=False`.
   - Documented read-only forensics for `HD Fire Protect Limited` CRLF/LF hash mismatch (`D-151` `OPEN`), remaining Tier 1 live inner / `opi/market.py` / legacy script gaps (`D-150` `OPEN`), and historical evidence + 9 forward drift rows (`D-152` `OPEN`) without modifying master rows or evidence files.
2. **Part 2 — `A01` & `M-10` / `D-139` (`D-153`):** Eliminate future-outcome target leakage in `recent_ipo_avg_gain` (`scripts/score_ipo.py`, `opi/stage_preview.py`) by filtering `data/ipo_master.csv` strictly to `listing_date < as_of_date`, sorting by `listing_date`, averaging up to 5 available prior listings (or averaging `< 5` if fewer exist), and raising an explicit error on `0` eligible rows without fixed defaults. Mark `D-139` `FIXED` only with the commit modifying `scripts/score_ipo.py`.
3. **Part 3 — `A10` (`D-154`):** Replace hardcoded `start="2026-08-01"` in `scripts/score_ipo.py::get_market_data` with `start = as_of_date - 60 days`, `end = as_of_date + 1 day`, drop any returned bars after `as_of_date`, raise `MarketDataUnavailable` naming the missing date range (never bare `IndexError`), and update callers to handle `MarketDataUnavailable` cleanly without adding silent defaults in `scripts/score_ipo.py`.
4. **Part 4 — `A04` (`D-155`):** In `scripts/final_evaluation.py`, label `conformal_half_width_80` strictly as 80%, report 90% conformal coverage only when real 90% quantile columns exist (else `"90% interval: not computed"`), score `pred_prob_gt10` solely against `actual_gain_pct > 10.0` under key `brier_gt10`, report `"not computed"` for `brier_gt0` when no `P(gain > 0%)` column exists, remove `brier_score` and any reader references, preserve the `n=13` `NOT_READY` gate and `phases/Phase 13/preregistration_final_eval.md`, and rewrite `tests/test_final_evaluation.py`.
5. **Part 5 — Verification & Closeout:** Re-run full pytest (`pytest -q`) and `scripts/verify_all.py` (`0 fail`), verify all commit hashes via `git show --stat`, update `DEFECTS.md` (`D-139`, `D-153`, `D-154`, `D-155`), and write Phase 28 closeout artifacts (`report.md`, `2_building_and_execution.md`, `3_outcome_and_verdict.md`).
