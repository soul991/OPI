# Phase 34 Part 5 (`D-152`): Price Correction Dry-Run & Reconciliation Audit

**Script:** [scripts/apply_master_price_corrections.py](../../scripts/apply_master_price_corrections.py)  
**Target Dataset:** [data/ipo_master.csv](../../data/ipo_master.csv) (`744` rows total; scope `listing_date >= 2026-10-21`, rows `731..743`)  
**Legacy Boundary:** Rows `0..730` (`listing_date <= 2026-10-08`) are untouched (`ACCEPTED (legacy)`).

---

## 1. Dry-Run Summary (`--dry-run`)

Command:
```bash
.venv311/bin/python scripts/apply_master_price_corrections.py --dry-run
```

| Category | Count | Row Indices (0-based) |
|---|---:|---|
| Master rows total | `744` | `0..743` |
| In-scope (`listing_date >= 2026-10-21`) | `13` | `731..743` |
| **To correct (`CORRECT`)** | **`9`** | `731, 732, 733, 734, 735, 737, 739, 740, 742` |
| **Untouched (`UNCHANGED`, `diff == 0`)** | **`3`** | `736, 741, 743` |
| **Excluded (`validate_evidence` fail)** | **`1`** | `738` (`Paras Healthcare Limited`) |
| **Rejected (`|diff| > 0.50`, `label_good` flip, or `|gain_diff| > 0.05 pp`)** | **`0`** | — |

---

## 2. Per-Row Dry-Run Table (Rows `731..743`)

| Row Index | Company | Listing Date | Issue Price | Master `listing_price` | Manifest Raw `official_opening_price` | Normalized Target | `|Price Diff|` (INR) | `listing_gain_pct` (Old -> New) | `label_good` (Old -> New) | Action | Verified Manifest (`SHA-256` prefix) |
|---:|---|---|---:|---:|---:|---:|---:|---|---|---|--|
| `731` | HD Fire Protect Limited | `2026-10-21` | `271.0` | `334.39` | `334.4` | `334.4` | `0.01` | `23.39 -> 23.39` | `1 -> 1` | **CORRECT** | `2026-10-21_hd-fire-protect-limited.manifest.20261202T083618061192Z.json` (`a0f99ca74ac3`) |
| `732` | Fusion CX Limited | `2026-10-22` | `289` | `305.01` | `305.0` | `305.0` | `0.01` | `5.54 -> 5.54` | `0 -> 0` | **CORRECT** | `2026-10-22_fusion-cx-limited_1ef0c35a650c.json` (`27b83bea3e74`) |
| `733` | Zetwerk Manufacturing Business Limited | `2026-10-23` | `151.0` | `159.24` | `159.25` | `159.25` | `0.01` | `5.46 -> 5.46` | `0 -> 0` | **CORRECT** | `2026-10-23_zetwerk-manufacturing-business-limited_0783e1c0985b.json` (`fd5c363470c9`) |
| `734` | Sahajanand Medical Technologies Limited | `2026-10-23` | `344.0` | `371.14` | `371.15` | `371.15` | `0.01` | `7.89 -> 7.89` | `0 -> 0` | **CORRECT** | `2026-10-23_sahajanand-medical-technologies-limited_d69406a6b7e8.json` (`43a894a7c350`) |
| `735` | Tonbo Imaging India Limited | `2026-10-23` | `700.0` | `1159.97` | `1160.0` | `1160.0` | `0.03` | `65.71 -> 65.71` | `1 -> 1` | **CORRECT** | `2026-10-23_tonbo-imaging-india-limited_4c486eeb1b8d.json` (`90c5c0f2c128`) |
| `736` | Bonfiglioli Transmissions Limited | `2026-10-23` | `586.0` | `586.0` | `586.0` | `586.0` | `0.00` | `0.0 -> 0.0` | `0 -> 0` | `UNCHANGED` | `2026-10-23_bonfiglioli-transmissions-limited_6df55c3addef.json` (`e699356091a8`) |
| `737` | Jio Platforms Limited | `2026-10-28` | `1119.0` | `1358.02` | `1358.0` | `1358.0` | `0.02` | `21.36 -> 21.36` | `1 -> 1` | **CORRECT** | `2026-10-28_jio-platforms-limited_679a4ce1c8e3.json` (`b91f62ca8eb0`) |
| `738` | Paras Healthcare Limited | `2026-10-28` | `693.0` | `720.03` | `—` | `—` | `—` | `3.9 -> —` | `0 -> —` | `EXCLUDED` | `validate_evidence` fail: `Invalid or missing verification_status in manifest: None` |
| `739` | EAAA India Alternatives | `2026-11-02` | `1665.0` | `1675.49` | `1675.5` | `1675.5` | `0.01` | `0.63 -> 0.63` | `0 -> 0` | **CORRECT** | `2026-11-02_eaaa-india-alternatives_a8a32fe858d1.json` (`96ab4df80feb`) |
| `740` | M.K.Sons Fine Jewels | `2026-11-04` | `162.0` | `171.01` | `171.0` | `171.0` | `0.01` | `5.56 -> 5.56` | `0 -> 0` | **CORRECT** | `2026-11-04_m-k-sons-fine-jewels_120ad4c51741.json` (`b5b9ac4e5605`) |
| `741` | BLS Polymers | `2026-11-03` | `150.0` | `248.0` | `248.0` | `248.0` | `0.00` | `65.33 -> 65.33` | `1 -> 1` | `UNCHANGED` | `2026-11-03_bls-polymers_683887010e3a.json` (`2cfb0be9619d`) |
| `742` | SFC Environmental Technologies | `2026-11-03` | `330.0` | `355.11` | `355.1000061035156` | `355.1` | `0.01` | `7.61 -> 7.61` | `0 -> 0` | **CORRECT** | `2026-11-03_sfc-environmental-technologies_c73079abd326.json` (`e791afac7823`) |
| `743` | Bombay Coated & Special Steels | `2026-11-05` | `82.0` | `91.0` | `91.0` | `91.0` | `0.00` | `10.98 -> 10.98` | `1 -> 1` | `UNCHANGED` | `2026-11-05_bombay-coated-special-steels_f1e9f1b9fbb1.json` (`7f2b082bf3f9`) |

Note on row `742` (`SFC Environmental Technologies`): the manifest contains IEEE-754 float32 noise (`355.1000061035156`). `Decimal.quantize(Decimal("0.01"))` yields `355.10` with `|raw - norm| = 0.0000061035156 <= 0.005`, safely normalizing to `355.1`.

---

## 3. Impact on `scripts/forward_mae.py`

- `scripts/forward_mae.py` reads [predictions/prediction_log.csv](../../predictions/prediction_log.csv), [predictions/outcome_corrections.csv](../../predictions/outcome_corrections.csv), and `data/evidence/actuals/` manifests; it does **not** read `data/ipo_master.csv`.
- Current `forward_mae.py` output:
  - **Sample Size (`n`)**: `13`
  - **Cumulative MAE**: `5.2962 pp`
- **Impact of applying these `9` corrections**: **`0.0000 pp`** (`n = 13`, `MAE = 5.2962 pp` unchanged).
- **Cross-check of `recorded_listing_open`**: Prior to correction, `10` rows (`731..735, 737..740, 742`) in `data/ipo_master.csv` drifted from `forward_mae.py`'s `recorded_listing_open` by `±0.01..0.03` INR due to earlier gain-based back-calculation. After applying these `9` corrections, all `12` verified rows (`731..737, 739..743`) match `forward_mae.py`'s `recorded_listing_open` exactly; only excluded row `738` (`Paras Healthcare Limited`: `720.03` in `ipo_master.csv` vs `720.00` in `forward_mae.py`) retains its legacy `0.03` INR discrepancy.

---

## 4. Comparison Against `predictions/prediction_log.csv` (`actual_gain_pct`)

| Row Index | Company | Listing Date | `ipo_master.csv` `listing_gain_pct` (Old / New) | `prediction_log.csv` `actual_gain_pct` | `outcome_corrections.csv` Effective Gain | Diff (`master - raw pred_log`) | Notes |
|---:|---|---|---:|---:|---:|---:|---|
| `731` | HD Fire Protect Limited | `2026-10-21` | `23.39` / `23.39` | `23.39` | — | `0.00` | Exact match |
| `732` | Fusion CX Limited | `2026-10-22` | `5.54` / `5.54` | `5.54` | — | `0.00` | Exact match |
| `733` | Zetwerk Manufacturing Business Limited | `2026-10-23` | `5.46` / `5.46` | `5.46` | — | `0.00` | Exact match |
| `734` | Sahajanand Medical Technologies Limited | `2026-10-23` | `7.89` / `7.89` | `7.89` | — | `0.00` | Exact match |
| `735` | Tonbo Imaging India Limited | `2026-10-23` | `65.71` / `65.71` | `65.71` | — | `0.00` | Exact match |
| `736` | Bonfiglioli Transmissions Limited | `2026-10-23` | `0.0` / `0.0` | `0.0` | — | `0.00` | Exact match |
| `737` | Jio Platforms Limited | `2026-10-28` | `21.36` / `21.36` | `21.36` | — | `0.00` | Exact match |
| `738` | Paras Healthcare Limited | `2026-10-28` | `3.9` / `3.9` (excluded) | `4.04` | `3.90` (`tier2b`) | `-0.14 pp` | Raw append-only `prediction_log.csv` retains `4.04` (yfinance `2026-10-29` bar `721.00`); overridden to `3.90` in `outcome_corrections.csv` via `2026-10-28_paras-healthcare-limited_chittorgarh_tier2b.json`. Both files remain untouched. |
| `739` | EAAA India Alternatives | `2026-11-02` | `0.63` / `0.63` | `0.63` | — | `0.00` | Exact match |
| `740` | M.K.Sons Fine Jewels | `2026-11-04` | `5.56` / `5.56` | `5.56` | — | `0.00` | Exact match |
| `741` | BLS Polymers | `2026-11-03` | `65.33` / `65.33` | `65.33` | — | `0.00` | Exact match |
| `742` | SFC Environmental Technologies | `2026-11-03` | `7.61` / `7.61` | `7.61` | — | `0.00` | Exact match |
| `743` | Bombay Coated & Special Steels | `2026-11-05` | `10.98` / `10.98` | `10.98` | — | `0.00` | Exact match |

**Summary of inconsistencies:**
1. All `12` verified rows (`731..737, 739..743`) have zero `listing_gain_pct` change (`0.00 pp`) and match `predictions/prediction_log.csv` `actual_gain_pct` exactly.
2. Only `Paras Healthcare Limited` (`row 738`, excluded from `D-152` edits because its legacy Tier 2b manifest lacks `verification_status`/`snapshot_sha256`/`official_opening_price`) shows a `-0.14 pp` difference between `data/ipo_master.csv` (`3.9`) and raw `predictions/prediction_log.csv` (`4.04`), which is already documented and resolved to `3.90` in `predictions/outcome_corrections.csv`. Neither `predictions/prediction_log.csv` nor `predictions/outcome_corrections.csv` is modified.
