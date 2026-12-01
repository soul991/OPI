# Phase 27 Promotion Evidence Audit (`A02`)

**Scope:** Read-only audit of `data/ipo_master.csv` (all 743 rows), `data/promotions.csv` (12 rows), and `predictions/prediction_log.csv` `FORWARD` rows (14 rows) evaluated using `scripts/promote_forward_rows.py::validate_evidence` and `check_forward_row_eligibility`.  
**Policy:** Per Phase 27 pre-registration and `D-092`, **zero rows** in `data/ipo_master.csv` or `data/promotions.csv` were modified or deleted during this remediation.

---

## Executive Summary

| Dataset / Subset | Total Rows | `validate_evidence` PASS | `validate_evidence` FAIL | Notes |
|---|---:|---:|---:|---|
| `data/ipo_master.csv` (historical `0..730`) | 731 | 0 | 731 | Pre-Phase-10 historical corpus (`2010-01-04`..`2026-10-08`); no disk manifests in `data/evidence/actuals/` |
| `data/ipo_master.csv` (promoted forward `731..742`) | 12 | 10 | 2 | `HD Fire Protect Limited` (SHA-256 mismatch) and `Paras Healthcare Limited` (incomplete Tier 2b correction JSON) fail strict validation; 9 of 12 with manifest `official_opening_price` (10 of 12 including Paras vs corrected `720.0`) show back-calculation `listing_price` drift |
| `data/promotions.csv` | 12 | 10 | 2 | Same 12 promoted forward IPOs; all 12 historical ledger entries logged feature `source_urls` in `evidence_paths` rather than actuals manifest paths |
| `predictions/prediction_log.csv` (`FORWARD` rows) | 14 | 11 | 3 | 12 already in master (10 pass, 2 fail), 1 eligible unpromoted (`Bombay Coated & Special Steels`), 1 pending listing (`Foodlink F&B Holdings (India)`) |

---

## 1. Audit of `data/ipo_master.csv` Historical Rows (`0..730`)

- **Row range:** `0..730` (`731` rows; listing dates `2010-01-04` through `2026-10-08`, `year` `2010`..`2026`).
- **Provenance:** All `731` rows carry `notes = "Historical post-2010 record"` and originate from historical baseline datasets (`github.com/samip9898`, `moneycontrol.com/ipo`, `github.com/shubhankar-rai`, `github.com/saqibsafdar11`, `ipogyani.com`).
- **`validate_evidence` result:** **`0` pass / `731` fail** — every row `0..730` fails with `Missing verified evidence snapshot and manifest on disk`, because per-IPO disk manifests under `data/evidence/actuals/` were introduced only for prospective `FORWARD` predictions starting `2026-10-21`.

---

## 2. Audit of `data/ipo_master.csv` Promoted Forward Rows (`731..742`)

All `12` promoted rows (`2026-10-21` through `2026-11-04`) were promoted on `2026-11-04` and `2026-11-07` before strict manifest validation and manifest `official_opening_price` enforcement. All existing manifests on disk are legacy (`legacy=True`).

| Master Index | Company | Listing Date | `validate_evidence` | Manifest Used | Status | Master `listing_price` | Manifest `official_opening_price` | Price Drift (`master - manifest`) | Rejection / Audit Detail |
|---:|---|---|---:|---|---|---:|---:|---:|---|
| 731 | HD Fire Protect Limited | 2026-10-21 | **FAIL** | `2026-10-21_hd-fire-protect-limited_1995cac2f37d.json` | `VERIFIED_IN_SNAPSHOT` | 334.39 | 334.4 | -0.01 | **Rejected:** `Snapshot SHA-256 mismatch: expected 1995cac2f37d239f67aa80fb6bccf25a13d6aa6511ec2f9f7f50cbf6015b459e, got f15bd45e63b8dfdb36c294b311a8111a7d62c2e96c32a89a3bf77416fc183188` |
| 732 | Fusion CX Limited | 2026-10-22 | **PASS** | `2026-10-22_fusion-cx-limited_1ef0c35a650c.json` | `VERIFIED_IN_SNAPSHOT` | 305.01 | 305.0 | +0.01 | Valid legacy manifest; back-calculation drift `+0.01` (`289 * 1.0554 = 305.0106`) |
| 733 | Zetwerk Manufacturing Business Limited | 2026-10-23 | **PASS** | `2026-10-23_zetwerk-manufacturing-business-limited_0783e1c0985b.json` | `VERIFIED_IN_SNAPSHOT` | 159.24 | 159.25 | -0.01 | Valid legacy manifest; back-calculation drift `-0.01` (`151 * 1.0546 = 159.2446`) |
| 734 | Sahajanand Medical Technologies Limited | 2026-10-23 | **PASS** | `2026-10-23_sahajanand-medical-technologies-limited_d69406a6b7e8.json` | `VERIFIED_IN_SNAPSHOT` | 371.14 | 371.15 | -0.01 | Valid legacy manifest; back-calculation drift `-0.01` (`344 * 1.0789 = 371.1416`) |
| 735 | Tonbo Imaging India Limited | 2026-10-23 | **PASS** | `2026-10-23_tonbo-imaging-india-limited_4c486eeb1b8d.json` | `VERIFIED_IN_SNAPSHOT` | 1159.97 | 1160.0 | -0.03 | Valid legacy manifest; back-calculation drift `-0.03` (`700 * 1.6571 = 1159.97`) |
| 736 | Bonfiglioli Transmissions Limited | 2026-10-23 | **PASS** | `2026-10-23_bonfiglioli-transmissions-limited_6df55c3addef.json` | `VERIFIED_IN_SNAPSHOT` | 586.0 | 586.0 | 0.00 | Valid legacy manifest; zero drift |
| 737 | Jio Platforms Limited | 2026-10-28 | **PASS** | `2026-10-28_jio-platforms-limited_679a4ce1c8e3.json` | `VERIFIED_TIER2_CROSS_CHECKED` | 1358.02 | 1358.0 | +0.02 | Valid legacy manifest; back-calculation drift `+0.02` (`1119 * 1.2136 = 1358.0184`) |
| 738 | Paras Healthcare Limited | 2026-10-28 | **FAIL** | `2026-10-28_paras-healthcare-limited_chittorgarh_tier2b.json` (via `outcome_corrections.csv`) | `None` (missing) | 720.03 | `None` (parsed `720.0` in correction; superseded Tier 2 had `721.0`) | +0.03 vs `720.0` (`-0.97` vs superseded `721.0`) | **Rejected:** `Invalid or missing verification_status in manifest: None`. Corrected Tier 2b JSON also lacks `snapshot_sha256`, `snapshot_file`/`snapshot_path`, and `official_opening_price` |
| 739 | EAAA India Alternatives | 2026-11-02 | **PASS** | `2026-11-02_eaaa-india-alternatives_a8a32fe858d1.json` | `VERIFIED_TIER2_CROSS_CHECKED` | 1675.49 | 1675.5 | -0.01 | Valid legacy manifest; back-calculation drift `-0.01` (`1665 * 1.0063 = 1675.4895`) |
| 740 | M.K.Sons Fine Jewels | 2026-11-04 | **PASS** | `2026-11-04_m-k-sons-fine-jewels_120ad4c51741.json` | `VERIFIED_TIER2_CROSS_CHECKED` | 171.01 | 171.0 | +0.01 | Valid legacy manifest; back-calculation drift `+0.01` (`162 * 1.0556 = 171.0072`) |
| 741 | BLS Polymers | 2026-11-03 | **PASS** | `2026-11-03_bls-polymers_683887010e3a.json` | `VERIFIED_TIER2_CROSS_CHECKED` | 248.0 | 248.0 | 0.00 | Valid legacy manifest; zero drift |
| 742 | SFC Environmental Technologies | 2026-11-03 | **PASS** | `2026-11-03_sfc-environmental-technologies_c73079abd326.json` | `VERIFIED_TIER2_CROSS_CHECKED` | 355.11 | 355.1000061035156 | +0.01 | Valid legacy manifest; back-calculation drift `+0.01` (`330 * 1.0761 = 355.113`) |

### Detailed Notes on Rejected Promoted Rows

1. **Row 731 — `HD Fire Protect Limited` (`2026-10-21`):**
   - Manifest `data/evidence/actuals/2026-10-21_hd-fire-protect-limited_1995cac2f37d.json` has `verification_status: "VERIFIED_IN_SNAPSHOT"` and `official_opening_price: 334.4`, and references `data/evidence/actuals/2026-10-21_hd-fire-protect-limited_1995cac2f37d.html` with `snapshot_sha256: 1995cac2f37d239f67aa80fb6bccf25a13d6aa6511ec2f9f7f50cbf6015b459e`.
   - Recomputing SHA-256 of the on-disk `.html` file (`444,807` bytes) yields `f15bd45e63b8dfdb36c294b311a8111a7d62c2e96c32a89a3bf77416fc183188`, which does not match `snapshot_sha256`.
   - Master `listing_price` was also back-calculated as `334.39` instead of `334.4` (`-0.01` drift).
2. **Row 738 — `Paras Healthcare Limited` (`2026-10-28`):**
   - `predictions/outcome_corrections.csv` supersedes the erroneous Tier 2 Yahoo Finance manifest (`data/evidence/actuals/2026-10-28_paras-healthcare-limited_fe823e2ba992.json`, which captured the `2026-10-29` bar `721.0`) and points `evidence_path` to `data/evidence/actuals/2026-10-28_paras-healthcare-limited_chittorgarh_tier2b.json`.
   - `validate_evidence` resolves the corrected stem via `effective_outcome` and rejects `2026-10-28_paras-healthcare-limited_chittorgarh_tier2b.json` because it has no `verification_status` (`None`), no `snapshot_sha256`, no `snapshot_file`/`snapshot_path`, and no `official_opening_price` (it only carries `content_sha256` and `parsed_open_price: 720.0`).
   - Master `listing_price` was back-calculated as `720.03` (`693.0 * 1.0390 = 720.027`) rather than `720.0`.

---

## 3. Audit of `data/promotions.csv` (`12` rows)

`data/promotions.csv` contains 12 rows (`2026-11-04T22:41:16.879581+00:00` for rows 0..8 and `2026-11-07T16:25:39.190976+00:00` for rows 9..11), matching master rows `731..742` 1-to-1:

- **10 rows pass `validate_evidence`:** `Fusion CX Limited`, `Zetwerk Manufacturing Business Limited`, `Sahajanand Medical Technologies Limited`, `Tonbo Imaging India Limited`, `Bonfiglioli Transmissions Limited`, `Jio Platforms Limited`, `EAAA India Alternatives`, `M.K.Sons Fine Jewels`, `BLS Polymers`, `SFC Environmental Technologies`.
- **2 rows rejected by `validate_evidence`:**
  - Promo index `0` (`HD Fire Protect Limited`, `2026-10-21`): `Snapshot SHA-256 mismatch: expected 1995cac2f37d239f67aa80fb6bccf25a13d6aa6511ec2f9f7f50cbf6015b459e, got f15bd45e63b8dfdb36c294b311a8111a7d62c2e96c32a89a3bf77416fc183188`.
  - Promo index `7` (`Paras Healthcare Limited`, `2026-10-28`): `Invalid or missing verification_status in manifest: None`.
- **Historical provenance gap:** All 12 existing rows in `data/promotions.csv` store feature `source_urls` in `evidence_paths` rather than actuals evidence manifest paths. Going forward, `scripts/promote_forward_rows.py --apply` records the validated manifest relative path in `evidence_paths`.

---

## 4. Audit of `predictions/prediction_log.csv` `FORWARD` Rows (`14` rows)

| Log Index | Company | Listing Date | `actual_gain_pct` | In `ipo_master.csv`? | `validate_evidence` | `check_forward_row_eligibility` |
|---:|---|---|---:|---|---|---|
| 6 | HD Fire Protect Limited | 2026-10-21 | 23.39 | Yes (731) | **FAIL** — Snapshot SHA-256 mismatch (`1995cac2...` vs `f15bd45e...`) | `INELIGIBLE` (Already present at index 731) |
| 7 | Fusion CX Limited | 2026-10-22 | 5.54 | Yes (732) | **PASS** — `VERIFIED_IN_SNAPSHOT` | `INELIGIBLE` (Already present at index 732) |
| 8 | Zetwerk Manufacturing Business Limited | 2026-10-23 | 5.46 | Yes (733) | **PASS** — `VERIFIED_IN_SNAPSHOT` | `INELIGIBLE` (Already present at index 733) |
| 9 | Sahajanand Medical Technologies Limited | 2026-10-23 | 7.89 | Yes (734) | **PASS** — `VERIFIED_IN_SNAPSHOT` | `INELIGIBLE` (Already present at index 734) |
| 10 | Tonbo Imaging India Limited | 2026-10-23 | 65.71 | Yes (735) | **PASS** — `VERIFIED_IN_SNAPSHOT` | `INELIGIBLE` (Already present at index 735) |
| 11 | Bonfiglioli Transmissions Limited | 2026-10-23 | 0.0 | Yes (736) | **PASS** — `VERIFIED_IN_SNAPSHOT` | `INELIGIBLE` (Already present at index 736) |
| 12 | Jio Platforms Limited | 2026-10-28 | 21.36 | Yes (737) | **PASS** — `VERIFIED_TIER2_CROSS_CHECKED` | `INELIGIBLE` (Already present at index 737) |
| 13 | Paras Healthcare Limited | 2026-10-28 | 4.04 (corrected 3.90) | Yes (738) | **FAIL** — Missing `verification_status` in `_chittorgarh_tier2b.json` | `INELIGIBLE` (Already present at index 738) |
| 14 | M.K.Sons Fine Jewels | 2026-11-04 | 5.56 | Yes (740) | **PASS** — `VERIFIED_TIER2_CROSS_CHECKED` | `INELIGIBLE` (Already present at index 740) |
| 15 | BLS Polymers | 2026-11-03 | 65.33 | Yes (741) | **PASS** — `VERIFIED_TIER2_CROSS_CHECKED` | `INELIGIBLE` (Already present at index 741) |
| 16 | SFC Environmental Technologies | 2026-11-03 | 7.61 | Yes (742) | **PASS** — `VERIFIED_TIER2_CROSS_CHECKED` | `INELIGIBLE` (Already present at index 742) |
| 17 | EAAA India Alternatives | 2026-11-02 | 0.63 | Yes (739) | **PASS** — `VERIFIED_TIER2_CROSS_CHECKED` | `INELIGIBLE` (Already present at index 739) |
| 18 | Bombay Coated & Special Steels | 2026-11-05 | 10.98 | No | **PASS** — `2026-11-05_bombay-coated-special-steels_f1e9f1b9fbb1.json` (`VERIFIED_TIER2_CROSS_CHECKED`, `official_opening_price=91.0`, SHA-256 verified) | **ELIGIBLE** (`Eligible for promotion`) |
| 19 | Foodlink F&B Holdings (India) | 2026-12-03 | None | No | **FAIL** — `Missing verified evidence snapshot and manifest on disk` | `INELIGIBLE` (`Actual listing gain is not yet recorded (pending listing)`) |
