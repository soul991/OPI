# Phase 28: Building and Execution

**Branch:** `phase-28-remediation-2`  
**Python Interpreter:** `/opt/anaconda3/bin/python`

## Execution Log

1. **Part 1 — Verify Phase 27 & Remediate Part 1 Faults (`6a46e8e`, `786b295`, `f47c545 phase28-gate-a`):**
   - Verified clean branch/worktree/branch-list state from `phase-27-remediation-1` (`f09e7bb`), confirmed zero stray `phases/Phase'/` directories or broken closeout links, confirmed baseline `/opt/anaconda3/bin/python -m pytest -q` (`522 passed, 290 warnings in 50.39s`) and `scripts/verify_all.py` (`98 pass, 1 warn, 0 fail`), and checked `D-144`..`D-147` commits/tests via `git show --stat`.
   - `6a46e8e` (`D-148`): Converted `opi/ingest.py::save_raw_market_data` from in-place `write_bytes`/`write_text` to `write_immutable` + `write_manifest_revision` with regression test `tests/test_ingest.py::test_save_raw_market_data_immutable_does_not_overwrite`.
   - `786b295` (`D-149`): Converted `opi/collect.py` (`fetch_and_save_research_snapshot`, `save_evidence_snapshot`) from `write_text` to lazy `write_immutable` with regression test `tests/test_ingest.py::test_collect_evidence_writers_use_immutable_storage`.
   - `f47c545` (`phase28-gate-a`): Committed `phases/Phase 28/prev_phase_check.md` (with Step 1–9 audits, workflow `offline_cache=False` review, read-only HD Fire Protect CRLF/LF forensic analysis, and 9-row forward price drift table) and added `D-148`..`D-155` to `DEFECTS.md`.
2. **Pre-registration & Addendum (`e322d73 phase28-preregistration`):**
   - Committed `phases/Phase 28/1_planning_and_goals.md`, `phases/Phase 28/preregistration.md`, and `phases/Phase 28/preregistration_addendum.md` (dated `2026-12-01`, citing `D-155` and quoting `phases/Phase 13/preregistration_final_eval.md` Section 3.4 & 3.6 clauses while leaving `phases/Phase 13/preregistration_final_eval.md` untouched).
3. **Part 4 — `A04` (`5908d5c`):**
   - Updated `scripts/final_evaluation.py` to label `conformal_half_width_80` strictly as 80%, compute 90% coverage only from real `pred_gain_q05` & `pred_gain_q95` columns (else `"90% interval: not computed"`), score `pred_prob_gt10` against `actual_gain_pct > 10.0` under `brier_gt10`, report `"not computed"` for `brier_gt0` absent dedicated `P(gain > 0%)` columns, remove `brier_score` / `brier_score_supp`, and preserve `NOT_READY (n=13 of 30)`. Rewrote `tests/test_final_evaluation.py` (`14` tests).
4. **Research Test Isolation Fix (`c4e6b2c`):**
   - Isolated `tests/test_research_agent.py` calls (`test_ground_field_proposal_withholding`, `test_prompt_injection_defense`) to `tmp_path` via `target_dir` so immutable snapshot writes never leave untracked files under `tests/fixtures/mock_evidence/`.
5. **Part 2 — `A01` & `M-10` / `D-139` (`705725c`):**
   - Added `compute_recent_ipo_avg_gain(as_of_date)` in `scripts/score_ipo.py` filtering `listing_date < as_of_date`, sorting by `listing_date`, averaging `1..4` rows if fewer than 5 exist, and raising `ValueError` on `0` eligible rows; forwarded `as_of_date=close_date` from `score_and_log_ipo` and `opi/stage_preview.py`; added regression tests in `tests/test_score_ipo_leakage_and_market.py`.
6. **Part 3 — `A10` (`58d8645`):**
   - Removed `start="2026-08-01"` from `scripts/score_ipo.py::get_market_data`, added `MarketDataUnavailable(RuntimeError)` and `_download_and_normalize_close` with dynamic `start = as_of_date - 60d`, `end = as_of_date + 1d`, explicit filtering of bars `> as_of_date`, and fail-closed range-aware error handling across `scripts/score_ipo.py` and `opi/stage_preview.py`; added mocked `yfinance` tests in `tests/test_score_ipo_leakage_and_market.py` (`8` tests total).
7. **Part 5 — Defect Ledger & Closeout Verification:**
   - Removed parallel worker worktrees/branches cleanly (`git worktree list` single root; `git branch -a` clean), verified all Phase 28 commit stats with `git show --stat`, updated `DEFECTS.md` (`D-139`, `D-153`, `D-154`, `D-155` marked `FIXED`), and authored Phase 28 closeout documents prior to full verification.
