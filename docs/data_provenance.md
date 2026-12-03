# OPI Data Provenance & Master Integrity Policy

This document defines the provenance classes, verification ratchets, correction audit trail, and holdout boundaries governing [data/ipo_master.csv](../data/ipo_master.csv) and [data/ipo_holdout_test.csv](../data/ipo_holdout_test.csv).

---

## 1. Master Dataset Provenance Tiers (`data/ipo_master.csv`)

### A. Unverified Legacy Cohort (Rows `0..730`, `listing_date <= 2026-10-08`)
- **Classification:** `"unverified legacy"` (`ACCEPTED (legacy)` under `D-152`).
- **Scope:** The `731` historical Mainboard IPO rows (`0..730`) imported during pre-forward dataset construction (`2010-01-04` through `2026-10-08`, ending at `Nityas Gems And Jewellery`).
- **Rationale:** Per-row immutable actuals snapshots and `A02` JSON manifests do not exist on disk for rows `0..730`, and legacy third-party historical source pages cannot be re-verified retroactively. These rows are retained strictly for model training by explicit project decision and must **never** be silently edited or backfilled.

### B. Post-Legacy Forward Cohort (Rows `731+`, `listing_date >= 2026-10-21`)
- **Classification:** Cryptographically evidenced forward promotions (`VERIFIED_IN_SNAPSHOT`, `VERIFIED_TIER2_CROSS_CHECKED`, `VERIFIED_TIER2B_DUAL_SOURCE`, or `VERIFIED_TIER2_ARBITRATED`).
- **Ratchet Requirement:** Every row from index `731` onward (`listing_date >= 2026-10-21`, including all future rows promoted by [scripts/promote_forward_rows.py](../scripts/promote_forward_rows.py)) **must** pass `scripts/promote_forward_rows.py::validate_evidence()` against an immutable snapshot and manifest under `data/evidence/actuals/`, with the sole named legacy exception documented in Section 2.
- **Line-Ending Manifest Revision (`D-151`):** `HD Fire Protect Limited` (`2026-10-21`, row `731`) had its legacy manifest (`2026-10-21_hd-fire-protect-limited_1995cac2f37d.json`) superseded by an append-only revision (`2026-10-21_hd-fire-protect-limited.manifest.20261202T083618061192Z.json`) via `opi/actuals.py::write_manifest_revision` recording both the raw LF `snapshot_sha256` (`f15bd45e63b8dfdb36c294b311a8111a7d62c2e96c32a89a3bf77416fc183188`) and `original_recorded_sha256` (`1995cac2f37d239f67aa80fb6bccf25a13d6aa6511ec2f9f7f50cbf6015b459e`) while preserving the original `.html` snapshot and legacy manifest untouched.

---

## 2. Sole Grandfathered Exception (`Paras Healthcare Limited`)

- **Entity Key:** `("Paras Healthcare Limited", "2026-10-28")` (row index `738` in the `744`-row master; always keyed by `(company, listing_date)`, never by row index).
- **Status:** `ACCEPTED (legacy)` — the **only** post-legacy row permitted to fail `validate_evidence()` under the provenance ratchet in [tests/test_data_provenance.py](../tests/test_data_provenance.py).
- **Reason:** Its corrected outcome (`₹720.00`, `+3.90%` vs issue `₹693.00`) was recorded via [predictions/outcome_corrections.csv](../predictions/outcome_corrections.csv) (`D-073`) and legacy Tier 2b artifact `data/evidence/actuals/2026-10-28_paras-healthcare-limited_chittorgarh_tier2b.json` before the `A02` manifest schema existed (`verification_status`, `snapshot_sha256`, and `official_opening_price` keys are absent from that legacy JSON; raw `predictions/prediction_log.csv` retains the superseded `4.04%` figure). Accordingly, `listing_price` in `data/ipo_master.csv` remains `720.03` as `ACCEPTED (legacy)`, and no new exception may be added for any future row.

---

## 3. Master Price Corrections Audit Trail (`D-152`)

- **Append-Only Ledger:** All post-hoc corrections to verified `listing_price` cells in `data/ipo_master.csv` are written exclusively by [scripts/apply_master_price_corrections.py](../scripts/apply_master_price_corrections.py) (`--apply`) and logged in append-only [data/master_corrections.csv](../data/master_corrections.csv) (`row_index, company, listing_date, column, old_value, new_value, manifest_filename, manifest_sha256, reason, applied_at`).
- **Safety Guards Enforced by `apply_master_price_corrections.py`:**
  1. Keyed strictly by `(company, listing_date)` within scope `listing_date >= 2026-10-21` (rows `0..730` never modified).
  2. Requires `validate_evidence()` pass (excluding unverified legacy rows such as `Paras Healthcare Limited`).
  3. Normalizes manifest `official_opening_price` via `Decimal(str(val)).quantize(Decimal("0.01"))` only when `|raw - rounded| <= 0.005` (clearing float32 representation noise such as `355.1000061035156 -> 355.1` on `SFC Environmental Technologies`).
  4. Applies only when `0 < |diff| <= 0.50` INR and verifies `label_good` does not flip and `|gain_diff| <= 0.05 pp`.
- **Phase 34 Application (`D-152`):** Corrected `9` verified promoted rows (`731..735, 737, 739, 740, 742`) by `0.01–0.03` INR (`0.00 pp` impact on `listing_gain_pct`, `label_good`, and `scripts/forward_mae.py` `n=13`, `5.2962 pp`), left `3` already-exact rows (`736, 741, 743`) untouched, and excluded `Paras Healthcare Limited` (`738`).

---

## 4. Holdout Governance Rule

- [data/ipo_holdout_test.csv](../data/ipo_holdout_test.csv) (`149` rows) is **strictly frozen out-of-sample evaluation data** and is **never** used for model training, conformal calibration, hyperparameter tuning, or threshold fitting.
- All shadow retraining (`opi/retrain.py`) and challenger comparison (`scripts/retrain_challenger.py`) pipelines enforce strict exclusion of every `(company, listing_date)` present in `data/ipo_holdout_test.csv` from training/calibration windows and require `holdout_path` to exist fail-closed.

## Phase 35 legacy decisions

The master correction ledger records explicitly reviewed exceptions to the historical freeze. HDFC AMC's three mislabelled fields held the number of shares offered. Final QIB, NII and total demand were 192.26×, 195.15× and 82.99×. Retail was already 6.57×. Ingest rejects nonfinite, negative or above-10,000× multiples. The largest other category value in the review was 958.07×. [HDFC evidence](../data/evidence/audit/phase35/2018-08-06_hdfc.json)

Vidya Wires listed on both exchanges. BSE was the designated exchange for allotment. The project uses the NSE opening trade for dual listings. The NSE EQ bhavcopy records ₹52.00 and the exchange comparison reports ₹52.13 on BSE. The master gain is 0.00%. The frozen holdout and historical split files preserve the inputs used in published runs. [Venue evidence](../data/evidence/audit/phase35/2025-12-10_vidya.json)

OPI-15 is accepted. Ortel's historical listing gain is −19.97%. The project's Decimal calculation yields −19.98%. The binary label is identical. OPI-16 remains WONTFIX. Consumers requiring chronological order must sort by listing date.
