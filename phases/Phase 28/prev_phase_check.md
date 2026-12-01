# Phase 28 Part 1: Verification of Phase 27 Before Starting

**Branch:** `phase-28-remediation-2` (branched from `phase-27-remediation-1` at `f09e7bb`)  
**Python interpreter:** `/opt/anaconda3/bin/python` (conda base)

## 1. Git Tree, Worktrees, and Branches (Step 1)

- `git status`: clean working tree on `phase-27-remediation-1` (`f09e7bb`) before branching `phase-28-remediation-2`.
- `git worktree list`: single active worktree (repository root); all Phase 27 swarm worktrees already removed.
- `git branch -a`: zero leftover `a02` or `a06` author/scratch branches remain.

## 2. Phase 27 Directory Layout & Closeout Links (Step 2)

- Checked `phases/` and searched across the repository for `Phase'` and `Phase%27`: zero stray `phases/Phase'/` directory or broken paths exist. All 7 Phase 27 files reside in `phases/Phase 27/` (`1_planning_and_goals.md`, `2_building_and_execution.md`, `3_outcome_and_verdict.md`, `preregistration.md`, `prev_phase_check.md`, `promotion_audit.md`, `report.md`).
- Audited all referenced paths in `phases/Phase 27/*.md`: all cited files and Phase 27 artifacts resolve cleanly. (`promotion_audit.md` L13 and `report.md` L82 accurately note 9 of 12 rows with manifest `official_opening_price` drift, plus Paras Healthcare `738` vs corrected `720.0` = 10 of 12 total.)

## 3. Baseline Test Suite & Verification Run (Step 3)

- `/opt/anaconda3/bin/python -m pytest -q`: **`522 passed, 290 warnings in 50.39s`** (`0` failed, `0` errors).
- `/opt/anaconda3/bin/python scripts/verify_all.py`: **`SUMMARY: 98 pass, 1 warn, 0 fail`** (including fresh-clone pytest `522 passed, 290 warnings in 50.41s`).
- **Cause of the 1 WARN:** pre-existing `[WARN] gmp_sourced.csv has rows  0 rows (vacuous pass rejected; historical backfill reverted)` — `data/gmp_sourced.csv` contains only the header row after `D-001` reverted the unverified Phase 7 77-row GMP backfill.

## 4. Verification of `D-144` .. `D-147` Against `git show --stat` (Step 4)

All 4 Phase 27 defect entries match both their cited commit diffs and existing regression test symbols:
- `D-144` (`d81fe0d`): touched `opi/actuals.py`, `opi/log.py`, `opi/stage_listing.py`, `scripts/forward_mae.py`, `scripts/forward_report.py`, `tests/test_actuals_job.py`, `tests/test_actuals_pending.py`, `tests/test_immutable_evidence.py`; regression test `tests/test_immutable_evidence.py::test_write_immutable_changed_bytes_creates_new_file_preserving_original` verified present. *(Tier 1 live inner-path nuance recorded below in Step 5.)*
- `D-145` (`1343928`): touched `phases/Phase 27/promotion_audit.md`, `scripts/promote_forward_rows.py`, `tests/test_governance.py`, `tests/test_part3_retraining.py`, `tests/test_promotion_evidence.py`; regression test `tests/test_promotion_evidence.py::test_validate_evidence_rejects_sha256_mismatch` verified present.
- `D-146` (`61e9cfe`): touched `opi/discover.py`, `opi/ingest.py`, `scripts/score_ipo.py`, `tests/test_discover.py`, `tests/test_ingest_cache.py`; regression test `tests/test_ingest_cache.py::test_different_normalized_urls_get_distinct_cache_entries_and_manifests` verified present.
- `D-147` (`7d70d56`): touched `tests/test_dashboard.py`; regression test `tests/test_dashboard.py::test_dashboard_defect_counter_matches_register` verified present.

## 5. Audit of `write_bytes` / `write_text` Evidence Writers & Tier 1 Live Path (Step 5)

Scanned all `write_bytes` / `write_text` calls in `opi/` and `scripts/` and inspected `opi/actuals.py::execute_two_tier_outcome_chain`:
1. **Fixed in Phase 28 Part 1 (`6a46e8e`, `D-148`):** `opi/ingest.py::save_raw_market_data` (called by `scripts/score_ipo.py::get_market_data`) previously overwrote `data/evidence/market/{date}_market_macro.{raw,meta.json}` in place using `write_bytes`/`write_text`. Switched to `write_immutable` + `write_manifest_revision` with regression test `tests/test_ingest.py::test_save_raw_market_data_immutable_does_not_overwrite`. Zero `write_bytes`/`write_text` calls remain in `opi/ingest.py`.
2. **Fixed in Phase 28 Part 1 (`786b295`, `D-149`):** `opi/collect.py` (`fetch_and_save_research_snapshot`, `save_evidence_snapshot`) previously overwrote HTML snapshots via `target_path.write_text`. Switched both to `write_immutable` with regression test `tests/test_ingest.py::test_collect_evidence_writers_use_immutable_storage`. Zero `write_bytes`/`write_text` calls remain in `opi/collect.py`.
3. **Non-evidence operational writers (verified non-evidence):** Markdown/HTML reports, dashboards, heartbeats, failure marker text, and probe summaries (`opi/report.py`, `scripts/verify_pages.py`, `scripts/retrain_challenger.py`, `scripts/watchdog.py`, `scripts/probe_sources.py`, `scripts/record_schedule_lag.py`, `scripts/generate_forward_status.py`, `scripts/final_evaluation.py`, `scripts/evaluate_tail_and_intervals.py`, `scripts/forward_postmortem.py`).
4. **Remaining gaps recorded `OPEN` in `DEFECTS.md` (`D-150`):**
   - `opi/actuals.py` Tier 1 live path: `execute_two_tier_outcome_chain` (L2050-2055) DOES cover raw payload storage with `write_immutable` (`{date}_{slug}_official_tier1.{sha16}.json`), leaving zero `write_bytes`/`write_text` in `opi/actuals.py`. However, downstream `record_actual_from_evidence_file` -> `record_actual_from_exchange` (L827-882, and similarly `record_actual_from_tier2` L1278-1340) uses raw `.open("xb")` to write un-revisioned `{sha12}.{txt,json}` files (`latest_manifest` tags them `legacy: True`), and Tier 1 live L2063 passes `price_quote=f"Open {open_p:.2f}"` on raw JSON `r_check.content` which fails `_verify_page` unless raw JSON contains literal `"open <price>"`. Left `OPEN` (`D-150`) because changing the 2-file `.open("xb")` layout affects `tests/test_actuals_offline.py` and Tier 1/2 actuals contracts outside Phase 28 scope.
   - `opi/market.py::fetch_market_history` (L160-162): guarded by `if not path.exists() or overwrite:` (`overwrite=False` default), but retains `write_bytes`/`write_text` and an `overwrite=True` parameter on fixed `{date}_nifty.{raw,json}` filenames tested by `tests/test_market_evidence_job.py` (`OPEN` under `D-150`).
   - Legacy one-off/deprecated scripts: `scripts/apply_paras_correction.py` (executed D-073 correction) and deprecated `scripts/score_oct19_ipos.py` (Phase 10) still contain `write_bytes`/`write_text` (`OPEN` under `D-150`).

## 6. Workflow & Caller Audit for `offline_cache=False` Default (Step 6)

Audited `.github/workflows/` (`daily.yml`, `monthly_retrain.yml`, `notify.yml`, `watchdog.yml`, `probe_sources.yml`, `canary.yml`) and every caller of `ingest_ipo_data` and `fetch_and_save_evidence`:
- **Workflows:** Zero GitHub Actions workflows pass or depend on `offline_cache`.
- **`fetch_and_save_evidence` callers:** Only `opi/ingest.py::fetch_and_save_evidence_with_manifest` (L539) -> `_retrieve_html_with_manifest` (L564) -> `_retrieve_html` (L585) -> `ingest_ipo_data` (L611, L619, L630).
- **`ingest_ipo_data` callers:**
  1. `scripts/score_ipo.py:144` (called by `opi/run_daily.py:166` during `daily.yml`): intentionally uses `offline_cache=False` default so live scoring always refetches current sources and records verified `evidence_manifests`.
  2. `opi/stage_preview.py:353` (called by `opi/notify_run.py` / `notify.yml --stage preview`): passes `save_evidence=False`, bypassing the cache entirely.
- **Conclusion:** Default `offline_cache=False` breaks **no** workflow or script. (`opi/discover.py::confirm_listing_date_from_overview`, called during `daily.yml` and `watchdog.yml`, ignores un-hashed legacy slug `.html` files and cleanly fetches live `overview_url` in online CI when needed.)

## 7. Forensic Investigation of HD Fire Protect Limited SHA-256 Mismatch (Step 7, Read-Only)

- **Git history check:** `git log --all --stat -- "data/evidence/actuals/*hd-fire-protect*"` shows a **single commit** `1235a5989d62640c22b2bc8c450fa21bbb999adb` (`record: HD Fire Protect official listing outcome`, Wed Oct 21 12:54:26 2026 +0530) introducing both `2026-10-21_hd-fire-protect-limited_1995cac2f37d.html` and `.json`. Zero later commits modified either file.
- **Blob vs Disk vs CRLF verification:**
  - Git blob in `1235a59` AND working-tree file (`444,807` bytes, LF line endings) share identical SHA-256: `f15bd45e63b8dfdb36c294b311a8111a7d62c2e96c32a89a3bf77416fc183188`.
  - Converting LF (`\n`) back to CRLF (`\r\n`) on those exact bytes produces SHA-256 `1995cac2f37d239f67aa80fb6bccf25a13d6aa6511ec2f9f7f50cbf6015b459e` — an exact match to manifest `snapshot_sha256` (`1995cac2f37d239f67aa80fb6bccf25a13d6aa6511ec2f9f7f50cbf6015b459e`) and filename prefix `1995cac2f37d`.
- **Conclusion:** The bytes did **not** change after the manifest commit (not a post-commit A03 in-place overwrite). Instead, **the manifest recorded the pre-normalization CRLF hash while text/Git LF normalization stored LF bytes in `1235a59`**, so the manifest hash has been wrong relative to the committed Git blob since initial creation. Neither master rows nor evidence files were modified; recorded as `OPEN` in `DEFECTS.md` (`D-151`).

## 8. Table of Forward Price Drift Rows & Historical Evidence Gap (Step 8, Read-Only)

Per `data/ipo_master.csv` (`731..742`) and `phases/Phase 27/promotion_audit.md`, **9 promoted forward rows** have `listing_price` back-calculated from `listing_gain_pct` that differs from manifest `official_opening_price` (unchanged here; recorded `OPEN` as `D-152` `"historical rows lack verified evidence and 9 forward rows have back-calculated prices"`):

| Master Row | Company | Listing Date | Master `listing_price` | Manifest `official_opening_price` | Difference (`master - manifest`) |
|---:|---|---|---:|---:|---:|
| 731 | HD Fire Protect Limited | 2026-10-21 | 334.39 | 334.4 | -0.01 |
| 732 | Fusion CX Limited | 2026-10-22 | 305.01 | 305.0 | +0.01 |
| 733 | Zetwerk Manufacturing Business Limited | 2026-10-23 | 159.24 | 159.25 | -0.01 |
| 734 | Sahajanand Medical Technologies Limited | 2026-10-23 | 371.14 | 371.15 | -0.01 |
| 735 | Tonbo Imaging India Limited | 2026-10-23 | 1159.97 | 1160.0 | -0.03 |
| 737 | Jio Platforms Limited | 2026-10-28 | 1358.02 | 1358.0 | +0.02 |
| 739 | EAAA India Alternatives | 2026-11-02 | 1675.49 | 1675.5 | -0.01 |
| 740 | M.K.Sons Fine Jewels | 2026-11-04 | 171.01 | 171.0 | +0.01 |
| 742 | SFC Environmental Technologies | 2026-11-03 | 355.11 | 355.1000061035156 | +0.01 |

*(Additional audit note: master row `738`, `Paras Healthcare Limited` (`2026-10-28`), also has back-calculated `listing_price = 720.03` vs corrected Chittorgarh `parsed_open_price = 720.0`, difference `+0.03`; its `_chittorgarh_tier2b.json` manifest lacks `official_opening_price`, `verification_status`, and `snapshot_sha256`. Historical rows `0..730` have no disk manifests under `data/evidence/actuals/`. None edited here.)*

## 9. Step 9 Disposition

- Small Step 5 faults fixed one commit each prior to Gate A: `6a46e8e` (`D-148` in `opi/ingest.py`), `786b295` (`D-149` in `opi/collect.py`).
- Remaining non-trivial / historical faults recorded as `OPEN` in `DEFECTS.md`: `D-150` (Step 5 remaining `opi/market.py`, legacy scripts, Tier 1/2 `.open("xb")` & raw-JSON quote), `D-151` (Step 7 HD Fire CRLF/LF hash mismatch), and `D-152` (Step 8 `"historical rows lack verified evidence and 9 forward rows have back-calculated prices"`), alongside Phase 28 target defects `D-153` (`A01`), `D-154` (`A10`), and `D-155` (`A04`).
