# Phase 27 Part 1: Verification of Phase 26 Before Starting

**Branch:** `phase-27-remediation-1` (branched from `1e19ca4`)  
**Python interpreter:** `/opt/anaconda3/bin/python` (conda base)

## 1. Working Tree Cleanliness (Step 1)

- Initial `git status` on `codex/audit` (`1e19ca4`) showed one stray untracked file: `chatgpt_audit.md` (no Antigravity verification report file existed in the repo).
- Per user instruction, created branch `phase-27-remediation-1` from `1e19ca4`, moved `chatgpt_audit.md` to `docs/audits/chatgpt_audit_2026-11-30.md`, and committed it alone as `8603858` (`"docs: add ChatGPT audit"`).
- Subsequent `git status` reported `On branch phase-27-remediation-1 / nothing to commit, working tree clean`.

## 2. Phase 26 Baseline Suite & Verification (Step 2)

- `/opt/anaconda3/bin/python -m pytest -q`: **`475 passed, 230 warnings in 49.24s`** (exit code `0`).
- `/opt/anaconda3/bin/python scripts/verify_all.py`: **`SUMMARY: 96 pass, 1 warn, 0 fail`** (exit code `0`, including fresh-clone pytest run `475 passed, 230 warnings in 50.31s`).
- **Cause of the 1 WARN:**
  - Check: `[WARN] gmp_sourced.csv has rows  0 rows (vacuous pass rejected; historical backfill reverted)`
  - Cause: `data/gmp_sourced.csv` contains only the CSV header (`0` data rows) because the unverified Phase 7 77-row GMP backfill was reverted under `D-001`. `scripts/verify_all.py` (`check_gmp`) explicitly emits `WARN` when `len(g) == 0` to reject a vacuous `PASS`.

## 3. Verification of Every `FIXED` Item in `phases/Phase 26/report.md` (Step 3)

All 58 ledger rows originally marked `FIXED` in `phases/Phase 26/report.md` (10 Critical, 25 High, 20 Medium, 3 Low) were inspected against their cited git commits (`git show --stat` and `git show`) and named tests in `tests/`:

### Summary Accounting Mismatch
- `phases/Phase 26/report.md` (`L17`, `L19`, `L76`), `phases/Phase 26/2_building_and_execution.md` (`L62`), and `phases/Phase 26/3_outcome_and_verdict.md` (`L11`, `L26`) reported **57 FIXED, 22 PARTIAL, 0 OPEN** (Medium `19 FIXED, 12 PARTIAL`).
- Actual table rows prior to fixes summed to **58 FIXED, 21 PARTIAL, 0 OPEN** (Medium `20 FIXED, 11 PARTIAL`).

### Verified Passes (45 of 58)
- **Critical (10/10):** `C-1` (`6863d50`), `C-2` (`cab92a5`), `C-3` (`cab92a5`), `C-4` (`cab92a5`), `C-5` (`5cdf59b`), `C-6` (`5cdf59b`), `C-7` (`79a0f82`), `C-8` (`5cdf59b`), `C-9` (`47d56b0`), `C-10` (`42bbe79`).
- **High (18/25):** `H-1` (`6863d50`), `H-2` (`0bc2b4b`), `H-8` (`0bc2b4b`), `H-9` (`cab92a5`), `H-10` (`79a0f82`), `H-11` (`79a0f82`), `H-12` (`79a0f82`), `H-14` (`6b972c0`), `H-15` (`6b972c0`), `H-16` (`6b972c0`), `H-18` (`1ad2e0b`), `H-19` (`6b972c0`), `H-20` (`47d56b0`), `H-22` (`47d56b0`), `H-23` (`1ad2e0b`), `H-24` (`1ad2e0b`), `H-26` (`1ec4493`), `H-28` (`6863d50`).
- **Medium (14/20):** `M-2` (`18d77b1`), `M-4` (`18d77b1`), `M-8` (`9aa02e1`), `M-11` (`0330d68`), `M-12` (`6b972c0`), `M-14` (`6b972c0`), `M-17` (`59ea55d`), `M-19` (`1ad2e0b`), `M-21` (`1ad2e0b`), `M-23` (`9aa02e1`), `M-25` (`1ad2e0b`), `M-26` (`1ad2e0b`), `M-27` (`1ad2e0b`), `M-28` (`1ad2e0b`).
- **Low (3/3):** `L-1` (`83acf36`), `L-2` (`83acf36`), `L-3` (`83acf36`).

*(10 + 18 + 14 + 3 = 45 confirmed matching `FIXED` items; 13 items + summary accounting had mismatches.)*

### Mismatches Identified (13 Items + Accounting)
1. **`M-10` (False FIXED — bugs active):** Cited commit `6b972c0` never touched `scripts/score_ipo.py`; named test `tests/test_market_evidence_job.py::test_job_records_missing_listing_date_nifty_evidence` exercises `opi.market`, not `scripts/score_ipo.py`. Hardcoded `start="2026-08-01"` (audit A10) and unfiltered `recent_ipo_avg_gain` lookahead (audit A01) remain present.
2. **`H-21` (False FIXED — genuinely unresolved):** Cited commit `59ea55d` never touched `scripts/retrain_challenger.py` (last edited in `47d56b0`); `tests/test_part5_quality.py::test_challenger_retrain_no_window_leakage` does not import or run `scripts/retrain_challenger.py`, and `scripts/retrain_challenger.py` still evaluates `v4.0.0-champion` (`training_window: 2010-01-04 to 2025-05-28`) across `2022Q1`+ quarters.
3. **`M-6` (False FIXED — lockfile unresolved):** Cited commit `83acf36` updated `pyproject.toml` only and never touched `requirements.lock` (untouched since Phase 13 `3346b65`). `tests/test_part4_ci_ops.py::test_pyproject_toml_project_metadata` inspects `pyproject.toml` only, leaving transitive deps and `--require-hashes` omitted in `requirements.lock` (audit A11).
4. **`M-18` (Wrong named test / coverage gap):** `6b972c0` did fix comma parsing in `opi/actuals.py` and `opi/outcomes.py`, but the named test `tests/test_ingest.py::test_parse_chittorgarh_overview_comma_prices` tests only `opi/ingest.py` (`M-12`). No unit test exercises `>= ₹1,000` comma prices in `opi/actuals.py` (`parse_source_value_metadata`/`record_actual_from_tier2b`) or `opi/outcomes.py`.
5. **`M-29` (Incomplete named test / coverage gap):** `1ad2e0b` did fix both `opi/stage_listing.py` and `scripts/preview_vs_forward.py`, but the named test `tests/test_part1_hardening.py::test_preview_vs_forward_fmt_pct_nan_prevention` tests only `fmt_pct` in `preview_vs_forward.py`, leaving `opi/stage_listing.py` NaN formatting and `preview_vs_forward._parse_date` without dedicated unit tests.
6. **`H-3` (Wrong commit hash & omitted companion test):** `59ea55d` never touched `.github/workflows/*.yml`; actual workflow concurrency/rebase commits are `bb09bad`, `cab92a5`, and `0bc2b4b` (tested by `test_all_workflows_concurrency_and_rebase` and `tests/test_ci.py::test_notify_workflow_configuration`).
7. **`H-4` (Wrong file list & omitted companion test):** `cab92a5` never touched `opi/notify.py`; dry-run guards were added in `opi/stage_listing.py`, `opi/stage_announce.py`, and `opi/stage_preview.py` (tested by `test_listing_dry_run_does_not_write_state` and `test_preview_stage_dry_run_does_not_write_state`).
8. **`H-5` (Omitted companion test):** Named test covers `opi/notify.py` only; `catalyst/opi_trigger/main.py` fix in `0bc2b4b` is verified by `tests/test_catalyst.py::test_catalyst_sanitize_url_token_without_explicit_token`.
9. **`H-6` (Wrong test & description):** `0bc2b4b` fixed `scripts/watchdog.py::run_watchdog` (not `watchdog.yml`); named test `test_overdue_outcomes_alert_thresholds` predates `0bc2b4b` and tests `run_overdue_and_coverage_check`, whereas `0bc2b4b` added `tests/test_watchdog.py::test_run_watchdog_respects_d109_day8_threshold`.
10. **`H-7` (Wrong description path):** Report claimed output was redirected to `docs/`; commit `83acf36` and `test_probe_sources_workflow_spec` redirect output to `data/evidence/probes/source_probe_runner.md`.
11. **`H-13` (Wrong commit hash):** `6b972c0` never touched `scripts/score_ipo.py` or `tests/test_daily_agent.py`; actual fixing commit is `79a0f82`.
12. **`M-20` (Incomplete commit & test attribution):** `1ad2e0b` fixed 0-byte CSV and case-insensitive dedup in `opi/log.py`, while `pd.isna(list)` sequence guards in `serialize_features_snapshot` were fixed in `0330d68` and tested by `tests/test_forward_log.py::test_serialize_features_snapshot_handles_lists_and_sequences`.
13. **`M-31` (Wrong commit hash):** `9834660` returned a `404` `MockOfflineResponse` stub; the fail-loud `RuntimeError` network quarantine was committed in `115e7b7`.

*(Note on `C-11` / `D-122`: Phase 26 report already accurately lists `C-11` as `PARTIAL`, whereas `DEFECTS.md` `D-122` still reads `FIXED` and maps to audit A04 — deferred out of Phase 27 remediation scope.)*

## 4. Actions Taken & Commits (Steps 4–5)

Each fault was addressed cleanly prior to `phase27-gate-a`, one commit per fault:
1. `c31a6b9` — Reopened `M-10` in `phases/Phase 26/report.md` and added `D-139` (`REOPENED`) in `DEFECTS.md` with note `"reopened by audit A01/A10, fixed in a later remediation phase"`.
2. `4d73cb7` — Marked `H-21` `OPEN` in `phases/Phase 26/report.md` and recorded `D-140` (`OPEN`) in `DEFECTS.md`.
3. `0d064e7` — Marked `M-6` `PARTIAL` in `phases/Phase 26/report.md` and recorded `D-141` (`OPEN`) in `DEFECTS.md`.
4. `f68f9a4` — Demoted `M-18` to `PARTIAL` in `phases/Phase 26/report.md` and recorded `D-142` (`OPEN`) in `DEFECTS.md`.
5. `c18e74b` — Demoted `M-29` to `PARTIAL` in `phases/Phase 26/report.md` and recorded `D-143` (`OPEN`) in `DEFECTS.md`.
6. `94cca53`, `aaf1e56`, `c863cd9`, `cd0fdb1`, `2bf7fea`, `0570efe`, `ba5301a`, `7cc6321` — Corrected commit hashes, file lists, descriptions, and companion tests for `H-3`, `H-4`, `H-5`, `H-6`, `H-7`, `H-13`, `M-20`, and `M-31` in `phases/Phase 26/report.md`.
7. `31bf551` — Added `ERRATA (Phase 27 Part 1 Gate A)` and reconciled summary ledger counts across `phases/Phase 26/report.md`, `phases/Phase 26/2_building_and_execution.md`, and `phases/Phase 26/3_outcome_and_verdict.md` (**53 FIXED, 24 PARTIAL, 1 OPEN, 1 REOPENED** across 79 findings).
