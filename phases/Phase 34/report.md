# Phase 34: Integration, Test Isolation, and `D-151` / `D-152` Reconciliation Report

> Place at `phases/Phase 34/report.md`. Summarizes Phase 34 Parts 1–7 execution on `phase-34-integration`, `origin/main` integration (`9f490c8`), the complete live-CSV test audit, `D-151` and `D-152` evidence reconciliation, provenance ratchet (`docs/data_provenance.md`), `DEFECTS.md` hash verification, and remaining open state (`D-096` `PARTIAL`, `0` `OPEN`).

---

## 1. Part 1 — Phase 33 Baseline Verification & Ledger Fix (`ed9ea21`, `63e6a0e`)

- Full Part 1 audit recorded in [prev_phase_check.md](prev_phase_check.md) (`phase34-gate-a`, `63e6a0e`), locked with [1_planning_and_goals.md](1_planning_and_goals.md) and [preregistration.md](preregistration.md) (`phase34-preregistration`, `55c3581`):
  - **Baseline suite on `59e3015`:** `.venv311/bin/python -m pytest -p no:cacheprovider -q` -> **`812 passed, 44 warnings in 58.91s`** (`0` failed, `0` skipped); full `.venv311/bin/python scripts/verify_all.py` -> **`SUMMARY: 113 pass, 1 warn, 0 fail`** (`116.55s`, sole warn: empty `data/gmp_sourced.csv`; fresh-clone pytest `812 passed, 44 warnings in 57.76s`); `--no-tests` -> **`SUMMARY: 111 pass, 1 warn, 0 fail`** (`1.21s`).
  - **Part 1 fix (`ed9ea21`):** Corrected `DEFECTS.md:32` (`D-026`), which inaccurately stated `32a1516` `"removed tests/test_dashboard.py's synthetic NOT FIXED bypass"` whereas `32a1516` relaxed the live `DEFECTS.md` `NOT FIXED > 0` check to `>= 0` and *added* `_build_synthetic_defects_md()` in `tmp_path`. Phase 33 doc echoes stayed untouched under immutability.
  - **Off-Branch & Unreachable History (`prev_phase_check.md` Section 4):** Inventoried all `7` valid off-branch commits (`12c273b`, `27df873`, `1b810ff`, `f566881`, `9bb4e6d` on `origin/main`; `2d33750` on `codex/ipo-accuracy-tracking`; `e084603` on `remotes/origin/retrain/challenger-20261103-214459`) and `6` unreachable/rebased commits (`a2d288b` orphaned object; `46294eb`, `b535d97`, `496b865`, `0e38685`, `b844ca7` absent objects).

---

## 2. Part 2 — `origin/main` Clean Merge (`9f490c8`)

- Merged `origin/main` (`9bb4e6d`) into `phase-34-integration` via `git merge --no-ff origin/main` (`9f490c8`, parents `55c3581` & `9bb4e6d`):
  - **Delta beyond `1b810ff`:** `2` commits (`f566881` daily run + `9bb4e6d` `[stage: announce]`) touching `4` files (`dashboard/index.html`, `predictions/alerts_sent.csv`, `predictions/pre_listing_predictions.md`, `predictions/run_log.csv`, `+25/-5`).
  - **Conflict & Overlap Check:** **`0` merge conflicts** and **`0` overlapping files** between `1e19ca4..55c3581` and `1e19ca4..9bb4e6d`.
  - **Post-Merge Master & Registry State:** `data/ipo_master.csv` grew cleanly to **`744` rows** ending at row `743` (`Bombay Coated & Special Steels`, `2026-11-05`, issue `82.0`, listing `91.0`, gain `10.98`, `label_good=1`); `model/registry.json` matches `origin/main` (`9bb4e6d`) byte-for-byte.
  - **Mandatory `v4.3.0-202612` (`1b810ff`) Notice:** `v4.3.0-202612` remains untouched in `model/registry.json`, was registered under pre-fix shadow logic (`6113553` fixed later on this stack), and must **not** drive any promotion decision until re-evaluated under fixed logic.
  - **Expected Post-Merge Failures Observed Before Part 3 (`8` test IDs):**
    1. `tests/test_challenger_evaluation.py::test_challenger_eval_no_window_leakage_strictly_past_cutoffs[False]`
    2. `tests/test_challenger_evaluation.py::test_challenger_eval_no_window_leakage_strictly_past_cutoffs[True]`
    3. `tests/test_challenger_evaluation.py::test_same_rows_intersection_reported_when_cutoffs_differ`
    4. `tests/test_challenger_evaluation.py::test_same_rows_intersection_drops_nan_prediction_from_both`
    5. `tests/test_challenger_evaluation.py::test_insufficient_post_cutoff_data_fails_closed[2026-10-20-12]`
    6. `tests/test_challenger_evaluation.py::test_insufficient_post_cutoff_data_fails_closed[2026-11-04-0]`
    7. `tests/test_retraining.py::test_retrain_challenger_returns_governance_metrics`
    8. `tests/test_retraining.py::test_retrain_challenger_generates_markdown_report`

---

## 3. Part 3 — Brittle Test Isolation & Complete Live-CSV Audit (`3d678ef`)

- **Fixes Implemented (`3d678ef`, `4 files, +383/-46`):**
  - Rewrote all `6` failing tests in [tests/test_challenger_evaluation.py](../../tests/test_challenger_evaluation.py) and `2` failing tests in [tests/test_retraining.py](../../tests/test_retraining.py) onto isolated `tmp_path` synthetic master (`70` pre-cutoff + `37` post-cutoff + `15` holdout rows), holdout, and registry fixtures while preserving every holdout-exclusion, zero-leakage, same-row-intersection, NaN-drop, own-conformal-width, and fail-closed `insufficient data (n=...)` assertion.
  - Anchored [tests/test_data_integrity.py](../../tests/test_data_integrity.py) `test_sector_catchall_share_reported` to `m[m["listing_date"].astype(str) <= "2026-10-15"]` (`731` rows, `137` Industrial & Manufacturing = `18.74%`), keeping the exact `18.0 <= share <= 19.5` bounds unchanged.
  - Updated [tests/test_forward_mae.py](../../tests/test_forward_mae.py) (`L81-135, 305-326`, without editing `scripts/forward_mae.py`) to assert `n >= 13` (`verified_others >= 12`) on the full log/CLI stdout AND sort resolved rows chronologically by `listing_date[:10]` to assert exact `len(first_13) == 13` and `MAE == 5.2962` (`first_13_others == 12`).
  - Post-`3d678ef` verification: **`.venv311/bin/python -m pytest -p no:cacheprovider -q`: `812 passed, 28 warnings in 53.71s`** (`0` failed, `0` skipped); `scripts/verify_all.py --no-tests`: `111 pass, 2 warn, 0 fail`.

### Complete Live-CSV Test Audit (`23` Files Reading `ipo_master.csv`, `prediction_log.csv`, `outcome_corrections.csv`)

| Test File | Live CSVs Read | Audit Outcome & Disposition |
|---|---|---|
| `tests/test_challenger_evaluation.py` | `ipo_master.csv` | `6` tests (`4` functions) **FIXED** (`tmp_path` fixtures); `5` remaining tests (`missing_champion_training_window`, `holdout_isolation_invariant`, `requires_existing_holdout_file`, `own_conformal_half_width`, `not_computed_when_uncalibrated`) **Kept safe as-is**. |
| `tests/test_retraining.py` | `ipo_master.csv`, `prediction_log.csv` | `2` tests **FIXED** (`tmp_path` fixtures); `6` remaining tests (`preserves_champion`, `promote_forward_rows_byte_identical_existing`, `monthly_retrain_*`, `coverage_floor`) **Kept safe as-is**. |
| `tests/test_data_integrity.py` | `ipo_master.csv` | `test_sector_catchall_share_reported` **FIXED** (`listing_date <= "2026-10-15"`); `3` others (`gmp_outliers_verified`, `extreme_gmp_have_snapshots`, `sparse_years_documented`) **Kept safe as-is**. |
| `tests/test_forward_mae.py` | `prediction_log.csv`, `outcome_corrections.csv` | `3` tests **FIXED** (`test_forward_mae_script_runs_directly_without_pythonpath`, `test_forward_cohort_mae_parity_with_provenance_resolution`, `test_paras_correction_reads_manifest_price_without_reason_numbers_real_cohort`); `2` (`pinned_at_n_12`, `dashboard_html_contains_forward_mae_value`) **Kept safe as-is**. |
| `tests/test_alert_state.py` | `prediction_log.csv` | `test_no_preview_or_alert_in_real_prediction_log` **Kept safe as-is** (status invariant). |
| `tests/test_dashboard.py` | `prediction_log.csv`, `outcome_corrections.csv` | All `16` dashboard/defect/provider tests **Kept safe as-is** (dynamic counts, `\d+ of 30` regex, `tmp_path` fixtures). |
| `tests/test_discover_listed.py` | `ipo_master.csv`, `prediction_log.csv` | All `5` tests **Kept safe as-is** (fixed historical companies and dry-run). |
| `tests/test_final_evaluation.py` | `prediction_log.csv`, `outcome_corrections.csv` | `test_final_evaluation_not_ready_below_30` **Kept safe as-is** (`NOT_READY (n=\d+ of 30)`). |
| `tests/test_forward_log.py` | `prediction_log.csv` | All `5` tests **Kept safe as-is** (per-row invariants and fixed Jio/Paras checks). |
| `tests/test_gate_a.py` | `ipo_master.csv`, `prediction_log.csv`, `outcome_corrections.csv` | All `9` tests **Kept safe as-is** (schema/ratio/duplicate invariants and fixed historical rows). |
| `tests/test_gmp_evidence.py` | `ipo_master.csv` | `test_snapshot_for_every_sourced_gmp_row` **Kept safe as-is** (`>= 70` reverted rows). |
| `tests/test_governance.py` | `ipo_master.csv` | `test_promote_forward_rows_dry_run_preserves_data` **Kept safe as-is** (`tmp_path` copy dry-run). |
| `tests/test_model_versioning.py` | `prediction_log.csv` | `test_prediction_log_byte_identical_schema` **Kept safe as-is** (header check only). |
| `tests/test_opi_pipeline.py` | `prediction_log.csv` | `test_dry_run_does_not_mutate_log` **Kept safe as-is** (row-count invariance). |
| `tests/test_outcomes_corrections.py` | `prediction_log.csv`, `outcome_corrections.csv` | Both Paras reporting parity tests **Kept safe as-is**. |
| `tests/test_part5_quality.py` | `ipo_master.csv` | `test_challenger_retrain_no_window_leakage` **Kept safe as-is** (`n_eval >= 20`, holdout count parity). |
| `tests/test_postmortem.py` | `prediction_log.csv`, `outcome_corrections.csv` | Both postmortem generation/parity tests **Kept safe as-is**. |
| `tests/test_pre_listing.py` | `prediction_log.csv`, `outcome_corrections.csv` | Both pre-listing rendering tests **Kept safe as-is**. |
| `tests/test_reporting.py` | `prediction_log.csv`, `outcome_corrections.csv` | All `4` reporting tests **Kept safe as-is** (`first 9` chronological sort, `\d+ of 30`, Phase 10+ intersection). |
| `tests/test_score_ipo_leakage_and_market.py` | `ipo_master.csv` | All `5` leakage/market tests **Kept safe as-is** (`tmp_path` copies, lookback/cutoff invariants). |
| `tests/test_scoring_guard.py` | `prediction_log.csv` | `test_jio_row_in_prediction_log_evaluated_as_low_confidence` **Kept safe as-is** (fixed Jio row). |
| `tests/test_stage_announce.py` | `ipo_master.csv` | `test_announce_with_fixture` **Kept safe as-is** (type & `already_sent` checks). |
| `tests/test_stage_preview.py` | `prediction_log.csv` | Both preview smoke/guard tests **Kept safe as-is** (no `"PREVIEW"` row in log, exit 0). |

---

## 4. Part 4 — `D-151` (`HD Fire Protect Limited`) Manifest Revision (`4ff1466`)

- **Raw Bytes & Round-Trip Verification:**
  - Raw disk `data/evidence/actuals/2026-10-21_hd-fire-protect-limited_1995cac2f37d.html`: `444807` bytes, SHA-256 = `f15bd45e63b8dfdb36c294b311a8111a7d62c2e96c32a89a3bf77416fc183188`.
  - LF -> CRLF normalized bytes: `444883` bytes, SHA-256 = `1995cac2f37d239f67aa80fb6bccf25a13d6aa6511ec2f9f7f50cbf6015b459e` (exact match to legacy `_1995cac2f37d.json`).
  - [.gitattributes](../../.gitattributes) confirmed: `data/evidence/** -text binary`.
- **Append-Only Manifest Revision Written via `opi/actuals.py::write_manifest_revision`:**
  - File: `data/evidence/actuals/2026-10-21_hd-fire-protect-limited.manifest.20261202T083618061192Z.json` (`1256` bytes; legacy `.html` and `_1995cac2f37d.json` untouched).
  - Key fields: `verification_status="VERIFIED_IN_SNAPSHOT"`, `supersedes="2026-10-21_hd-fire-protect-limited_1995cac2f37d.json"`, `snapshot_file="2026-10-21_hd-fire-protect-limited_1995cac2f37d.html"`, `snapshot_sha256="f15bd45e63b8dfdb36c294b311a8111a7d62c2e96c32a89a3bf77416fc183188"`, `original_recorded_sha256="1995cac2f37d239f67aa80fb6bccf25a13d6aa6511ec2f9f7f50cbf6015b459e"`, `reason="line-ending normalization at commit time; CRLF->LF round trip reproduces the original recorded hash"`, `written_at="2026-12-02T08:36:18.061192+00:00"`, `official_opening_price=334.4`.
- **`validate_evidence` & Regression Tests (`4ff1466`):**
  - `validate_evidence({"company": "HD Fire Protect Limited", "listing_date": "2026-10-21"})` -> `(True, 'Verified manifest 2026-10-21_hd-fire-protect-limited.manifest.20261202T083618061192Z.json (VERIFIED_IN_SNAPSHOT)')`.
  - Added `2` tests in [tests/test_immutable_evidence.py](../../tests/test_immutable_evidence.py): `test_crlf_lf_roundtrip_manifest_revision_restores_hash_and_passes_validate_evidence` and `test_hd_fire_protect_d151_manifest_revision_passes_validate_evidence` (`58 passed in 0.96s` across `test_immutable_evidence.py`, `test_promotion_evidence.py`, `test_forward_mae.py`).

---

## 5. Part 5 — `D-152` Verified Master Price Corrections (`d54ddc0`)

- **Tooling & Dry-Run Audit ([price_correction_dry_run.md](price_correction_dry_run.md)):**
  - Created [scripts/apply_master_price_corrections.py](../../scripts/apply_master_price_corrections.py) (`--dry-run` default, `--apply` writes; `(company, listing_date)` lookup; `validate_evidence` gate; `Decimal.quantize("0.01")` float32 guard `<= 0.005`; `0 < |diff| <= 0.50` bound; `label_good` flip & `|gain_diff| > 0.05 pp` guards) + `10` synthetic `tmp_path` tests in [tests/test_master_price_corrections.py](../../tests/test_master_price_corrections.py) (`10 passed`).
- **Applied Corrections (`--apply`):**
  - Updated **`9` `listing_price` cells** in [data/ipo_master.csv](../../data/ipo_master.csv) (`731` `334.39->334.4`, `732` `305.01->305.0`, `733` `159.24->159.25`, `734` `371.14->371.15`, `735` `1159.97->1160.0`, `737` `1358.02->1358.0`, `739` `1675.49->1675.5`, `740` `171.01->171.0`, `742` `355.11->355.1`) and logged all `9` rows in append-only [data/master_corrections.csv](../../data/master_corrections.csv).
  - Left **`0` changes** on legacy rows `0..730` (`ACCEPTED (legacy)`), exact-match rows `736`, `741`, `743`, excluded row `738` (`Paras Healthcare Limited`, `720.03`, failing `validate_evidence` due to legacy pre-`A02` `chittorgarh_tier2b.json` lacking `verification_status`/`snapshot_sha256`/`official_opening_price`), and [data/ipo_holdout_test.csv](../../data/ipo_holdout_test.csv).
  - **`scripts/forward_mae.py` & `prediction_log.csv` Reconciliation:** `0.0000 pp` effect on `forward_mae.py` (`n = 13`, `Cumulative MAE = 5.2962 pp` unchanged); `12/13` forward rows match `predictions/prediction_log.csv` `actual_gain_pct` (`0.00 pp` delta), while only excluded `Paras Healthcare Limited` (`738`) retains raw `4.04` in `prediction_log.csv` (already overridden to `3.90` in `predictions/outcome_corrections.csv`; neither file modified).
  - Post-`d54ddc0` verification: **`.venv311/bin/python -m pytest -p no:cacheprovider -q`: `824 passed, 28 warnings in 55.54s`** (`0` existing tests failed or required edits); `scripts/verify_all.py --no-tests`: `111 pass, 2 warn, 0 fail`.

---

## 6. Parts 6–7 — Provenance Ratchet (`71982d4`), PR Docs & Register Audit (`e36a321`)

- **Part 6 (`71982d4`):** Created [docs/data_provenance.md](../../docs/data_provenance.md) classifying `0..730` as `"unverified legacy"`, requiring `validate_evidence()` from row `731` onward, grandfathering `("Paras Healthcare Limited", "2026-10-28")` as `ACCEPTED (legacy)`, documenting `data/master_corrections.csv` and frozen `149`-row `data/ipo_holdout_test.csv`, linking from [README.md](../../README.md), and adding `verify_post_legacy_provenance` (`2` ratchet tests in [tests/test_data_provenance.py](../../tests/test_data_provenance.py); `32 passed in 0.49s` across `test_data_provenance.py`, `test_docs.py`, `test_master_price_corrections.py`, `test_immutable_evidence.py`).
- **Part 7 (`e36a321`):** Authored [PR_DESCRIPTION.md](PR_DESCRIPTION.md) and `(a)`–`(j)` [merge_checklist.md](merge_checklist.md); updated [DEFECTS.md](../../DEFECTS.md) (`D-151` `FIXED`, `D-152` `FIXED` on verified rows / `ACCEPTED (legacy)` on `0..730` & `Paras`, and `D-173` `FIXED`); verified every commit hash cited in `DEFECTS.md` (**`70` occurrences, `55` unique commits: `0` missing, `0` non-ancestors of `HEAD`**). Final `DEFECTS.md` summary: `163 FIXED`, `8 ACCEPTED`, `0 OPEN`, `1 PARTIAL`, `0 NOT FIXED`, `1 SUPERSEDED` (`173` total).

---

## 7. Remaining Open Item (`D-096` `PARTIAL`; `0` `OPEN`)

| ID | Severity | Status | Summary |
|---|---|---|---|
| **`D-096`** | **High** | **`PARTIAL`** | Automated Tier 2b dual non-Yahoo fallback code and docs are hardened (`ccf3552`, `7c09bef`, `86935ce`); awaiting **one live post-`16:00 IST` listing verification** (next scheduled listing: **`Foodlink F&B Holdings (India)`** on **`2026-12-03`**, watch guide in [merge_checklist.md](merge_checklist.md) and [Phase 33 report](../Phase%2033/report.md#L69)). **`0` `OPEN` defects remain.** |

*(Final full `.venv311` pytest, `scripts/verify_all.py`, and clean `/tmp` Python 3.11 `--require-hashes` fresh-clone verification execute on this closeout commit.)*
