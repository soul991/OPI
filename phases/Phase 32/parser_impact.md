# Phase 32 Evidence Parser Impact Scan (`D-142`)

**Scan scope:** Read-only comparison of the pre-fix `opi/actuals.py` (`70f847c`) against the updated comma-aware `opi/actuals.py` (`_extract_table_open` and `parse_source_value_metadata`) across all existing artifacts in `data/evidence/` and manifests, cross-checked against `data/ipo_master.csv`.  
**Zero files modified:** No files in `data/`, `data/evidence/`, or `model/registry.json` were altered during this scan.

## 1. Directory Coverage Summary

| Subdirectory | Total Files | `.json` Manifests / Payloads | Non-JSON Snapshots | `_extract_table_open` Diffs | `parse_source_value_metadata` Diffs | Stored Outcome Value Diffs |
| --- | --- | --- | --- | --- | --- | --- |
| `data/evidence/actuals/` (incl. `pending/`) | 38 | 19 | 19 | 0 | 1 (`quantity` only) | 0 |
| `data/evidence/audit/` | 20 | 0 | 20 | 0 | 0 | 0 |
| `data/evidence/gmp/` | 11 | 0 | 11 | 0 | 0 | 0 |
| `data/evidence/market/` | 33 | 17 | 16 | 0 | 0 | 0 |
| `data/evidence/research/` | 56 | 0 | 56 | 0 | 0 | 0 |
| `data/evidence/subscription/` | 16 | 0 | 16 | 0 | 0 | 0 |
| **Total** | **174** | **36** | **138** | **0** | **1 (`quantity` only)** | **0** |

Note: Four `actuals/pending/` JSON manifests (`2026-11-03_bls-polymers.manifest.json`, `2026-11-03_bls-polymers_20261107_122107.manifest.json`, `2026-11-03_bls-polymers_yahoo-finance.json`, `2026-11-03_bls-polymers_yahoo-finance_20261107_122107.json`) and seventeen `data/evidence/market/*.json` files are structured JSON records/manifests without matching raw tabular snapshots; their matching HTML snapshots (`pending/2026-11-03_bls-polymers_chittorgarh*.html`) were scanned directly. Two Yahoo Finance bar `.txt` snapshots (`2026-10-28_jio-platforms-limited_679a4ce1c8e3.txt` and `2026-11-02_eaaa-india-alternatives_a8a32fe858d1.txt`) store raw JSON (`{"2026-10-27T18:30:00.000Z": {"Open": 1358.0, ...}}` and `Open: 1675.5`) rather than CSV/HTML prose, so `_extract_table_open` returns `None` and `parse_source_value_metadata` preserves the stored `value` cleanly.

## 2. Snapshot & Manifest Comparison (`data/evidence/actuals/`)

Every non-JSON snapshot under `data/evidence/actuals/` was tested under both `extracted_price=<manifest stored price>` and `extracted_price=None`:

| Snapshot File | Date | Manifest Price | `ipo_master.csv` `listing_price` | Old `value` / `exchange` / `quantity` | New `value` / `exchange` / `quantity` | Table Open Diff | Outcome Change? |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `2026-10-21_hd-fire-protect-limited_1995cac2f37d.html` | 2026-10-21 | 334.4 | 334.39 | `334.4` / `UNKNOWN` / `open` | `334.4` / `UNKNOWN` / `open` | No (`None`) | No |
| `2026-10-22_fusion-cx-limited_1ef0c35a650c.html` | 2026-10-22 | 305.0 | 305.01 | `305.0` / `UNKNOWN` / `open` | `305.0` / `UNKNOWN` / `open` | No (`305.00`) | No |
| `2026-10-23_bonfiglioli-transmissions-limited_6df55c3addef.html` | 2026-10-23 | 586.0 | 586.0 | `586.0` / `UNKNOWN` / `open` | `586.0` / `UNKNOWN` / `open` | No (`586.00`) | No |
| `2026-10-23_sahajanand-medical-technologies-limited_d69406a6b7e8.html` | 2026-10-23 | 371.15 | 371.14 | `371.15` / `UNKNOWN` / `open` | `371.15` / `UNKNOWN` / `open` | No (`371.15`) | No |
| `2026-10-23_tonbo-imaging-india-limited_4c486eeb1b8d.html` | 2026-10-23 | 1160.0 | 1159.97 | `1160.0` / `UNKNOWN` / `open` | `1160.0` / `UNKNOWN` / `open` | No (`1160.00`) | No |
| `2026-10-23_zetwerk-manufacturing-business-limited_0783e1c0985b.html` | 2026-10-23 | 159.25 | 159.24 | `159.25` / `UNKNOWN` / `open` | `159.25` / `UNKNOWN` / `open` | No (`159.25`) | No |
| `2026-10-28_jio-platforms-limited_679a4ce1c8e3.txt` | 2026-10-28 | 1358.0 | 1358.02 | `1358.0` / `UNKNOWN` / `open` | `1358.0` / `UNKNOWN` / `open` | No (`None`) | No |
| `2026-10-28_paras-healthcare-limited_chittorgarh_tier2b.txt` | 2026-10-28 | 720.0 | 720.03 | `720.0` / `NSE` / `open` | `720.0` / `NSE` / `open` | No (`None`) | No |
| `2026-10-28_paras-healthcare-limited_fe823e2ba992.txt` | 2026-10-28 | 721.0 | 720.03 | `721.0` / `UNKNOWN` / `open` | `721.0` / `UNKNOWN` / `open` | No (`None`) | No |
| `2026-10-28_paras-healthcare-limited_groww_tier2b.txt` | 2026-10-28 | 720.0 | 720.03 | `720.0` / `UNKNOWN` / `open` | `720.0` / `UNKNOWN` / **`listing_price`** | No (`None`) | **No** (label fix only) |
| `2026-11-02_eaaa-india-alternatives_a8a32fe858d1.txt` | 2026-11-02 | 1675.5 | 1675.49 | `1675.5` / `UNKNOWN` / `open` | `1675.5` / `UNKNOWN` / `open` | No (`None`) | No |
| `2026-11-03_bls-polymers_683887010e3a.txt` | 2026-11-03 | 248.0 | 248.0 | `248.0` / `UNKNOWN` / `open` | `248.0` / `UNKNOWN` / `open` | No (`None`) | No |
| `2026-11-03_sfc-environmental-technologies_c73079abd326.txt` | 2026-11-03 | 355.1000061035156 | 355.11 | `355.1000061035156` / `UNKNOWN` / `open` | `355.1000061035156` / `UNKNOWN` / `open` | No (`None`) | No |
| `2026-11-04_m-k-sons-fine-jewels_120ad4c51741.txt` | 2026-11-04 | 171.0 | 171.01 | `171.0` / `UNKNOWN` / `open` | `171.0` / `UNKNOWN` / `open` | No (`None`) | No |
| `2026-11-05_bombay-coated-special-steels_f1e9f1b9fbb1.txt` | 2026-11-05 | 91.0 | not promoted | `91.0` / `UNKNOWN` / `open` | `91.0` / `UNKNOWN` / `open` | No (`None`) | No |
| `pending/2026-11-03_bls-polymers_chittorgarh-quote.html` | 2026-11-03 | — | 248.0 | `248.3` / `BSE` / `open` | `248.3` / `BSE` / `open` | No (`None`) | No |
| `pending/2026-11-03_bls-polymers_chittorgarh-quote_20261107_122107.html` | 2026-11-03 | — | 248.0 | `248.3` / `BSE` / `open` | `248.3` / `BSE` / `open` | No (`None`) | No |
| `pending/2026-11-03_bls-polymers_chittorgarh.html` | 2026-11-03 | — | 248.0 | `248.0` / `NSE` / `open` | `248.0` / `NSE` / `open` | No (`None`) | No |
| `pending/2026-11-03_bls-polymers_chittorgarh_20261107_122107.html` | 2026-11-03 | — | 248.0 | `248.0` / `NSE` / `open` | `248.0` / `NSE` / `open` | No (`None`) | No |

Unextracted (`extracted_price=None`) runs across all 19 snapshots likewise matched old vs new identically except for the same single `quantity` shift on `2026-10-28_paras-healthcare-limited_groww_tier2b.txt` (`value: 720.0`, `exchange: UNKNOWN` unchanged in both).

## 3. Analysis of the Sole Difference & Disposition

- **Affected artifact:** `data/evidence/actuals/2026-10-28_paras-healthcare-limited_groww_tier2b.txt` (`2026-10-28_paras-healthcare-limited_groww_tier2b.json` stores `parsed_listing_price: 720.0`, with no `quantity` or `exchange` field).
- **Cause:** Old `parse_source_value_metadata` built `price_patterns` from `f"{price:.2f}"`, `f"{price:.1f}"`, and `str(price)` (`720.00`, `720.0`), omitting the integer token `720` when `float(price).is_integer()`. Consequently, the Groww article prose (`"Paras Healthcare shares listed at ₹720 on the NSE and BSE"` / `"listed at ₹720 apiece on both the NSE and BSE"`) missed the `listing_price` pattern and fell back to the default `quantity="open"`. With `_build_price_patterns(720.0)` including `720` cleanly, `quantity` now resolves accurately to `"listing_price"`. Because the sentence cites both `NSE` and `BSE`, `exchange="UNKNOWN"` remains unchanged, and `value=720.0` is unchanged.
- **Outcome impact:** Zero stored opening/listing prices, exchanges, Tier 1/Tier 2 resolutions, or `data/ipo_master.csv` outcome values change under the updated parser (`pending/2026-11-03_bls-polymers*.manifest.json` remains `PENDING_REVIEW` solely due to the pre-existing `1.57%` BSE vs NSE Tier 2 divergence, unrelated to comma parsing). Therefore, no new `OPEN` data-repair defect is required; `D-152` remains the pre-existing `OPEN` record for row `738` (`Paras Healthcare Limited` `720.03` vs manifest `720.00`/`721.0`) and the remaining 9 drifted rows.
