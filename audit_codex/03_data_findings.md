# Master, holdout and ledgers

Zero-based master indices. Schema, missingness and distribution by cohort follow. Numeric medians exclude missing values.

| column | dtype | missing | legacy median | later median |
|---|---|---|---|---|
| close_date | str | 0 |  |  |
| company | str | 0 |  |  |
| debt_equity | float64 | 364 | 0.61 | 0.15 |
| exchange | str | 0 |  |  |
| fresh_issue_pct | float64 | 369 | 60.0 | 50.0 |
| gmp_pct | float64 | 394 | 9.885 | 16.475 |
| gmp_status | str | 0 |  |  |
| india_vix | float64 | 1 | 14.46 | 15.12 |
| issue_price | float64 | 0 | 247.0 | 330.0 |
| issue_size_cr | float64 | 2 | 571.96 | 712.31 |
| label_good | int64 | 0 | 0.0 | 0.0 |
| listing_date | str | 0 |  |  |
| listing_gain_pct | float64 | 0 | 6.48 | 7.61 |
| listing_price | float64 | 0 | 275.3 | 355.1 |
| lot_size | float64 | 78 | 50.0 | 45.0 |
| nifty_30d_return | float64 | 1 | 0.76 | -1.96 |
| notes | str | 0 |  |  |
| ofs_pct | float64 | 397 | 37.58 | 50.0 |
| open_date | str | 0 |  |  |
| pat_margin_pct | float64 | 363 | 8.715 | 23.12 |
| pe_ratio | float64 | 449 | 33.68 | 40.69 |
| peer_median_pe | float64 | 444 | 38.5 | 51.39 |
| recent_ipo_avg_gain | float64 | 1 | 12.52 | 17.22 |
| revenue_growth_pct | float64 | 743 |  | 12.08 |
| roce | float64 | 743 |  | 40.33 |
| roe | float64 | 384 | 11.464 | 30.17 |
| sector | str | 0 |  |  |
| source_urls | str | 0 |  |  |
| sub_nii | float64 | 92 | 15.73 | 14.12 |
| sub_qib | float64 | 92 | 15.62 | 18.81 |
| sub_retail | float64 | 94 | 5.29 | 3.08 |
| sub_total | float64 | 3 | 11.205 | 14.21 |
| year | int64 | 0 | 2022.0 | 2026.0 |

Class balance        count  sum      mean
False    731  313  0.428181
True      13    5  0.384615

Exact duplicates 0 repeated normalized names [] future 0 backward listing-date steps [741]
Negative sizes 0 negative subscription cells 0 maximum subscription multiples {'sub_qib': 4435511.0, 'sub_nii': 3326634.0, 'sub_retail': 374.46, 'sub_total': 18804290.0} rows later than holdout end 13

Master keys shared with holdout 149 shared normalized names 149 shared trading dates 96 holdout range 2025-09-17 2026-10-08 . Of the 149 keys, 74 occur in ipo_val.csv and 75 in ipo_phase4_test_used.csv. The registry training end is 2025-05-28. Historical probability calibration in scripts/phase4_train_evaluate.py:276 used validation outcomes.

### Price and label discrepancies

| Index | IPO | Stored gain | Calculated gain | Stored label | Calculated label |
|---|---|---|---|---|---|
| 125 | Ortel Communications | -19.97 | -19.98 | 0 | 0 |

### Every post-legacy row

| Index | IPO | Listing date | Master open | Evidence open | Strict validation |
|---|---|---|---|---|---|
| 731 | HD Fire Protect Limited | 2026-10-21 | 334.4 | 334.4 | Verified manifest 2026-10-21_hd-fire-protect-limited.manifest.20261202T083618061192Z.json (VERIFIED_IN_SNAPSHOT) |
| 732 | Fusion CX Limited | 2026-10-22 | 305.0 | 305.0 | Verified manifest 2026-10-22_fusion-cx-limited_1ef0c35a650c.json (VERIFIED_IN_SNAPSHOT) |
| 733 | Zetwerk Manufacturing Business Limited | 2026-10-23 | 159.25 | 159.25 | Verified manifest 2026-10-23_zetwerk-manufacturing-business-limited_0783e1c0985b.json (VERIFIED_IN_SNAPSHOT) |
| 734 | Sahajanand Medical Technologies Limited | 2026-10-23 | 371.15 | 371.15 | Verified manifest 2026-10-23_sahajanand-medical-technologies-limited_d69406a6b7e8.json (VERIFIED_IN_SNAPSHOT) |
| 735 | Tonbo Imaging India Limited | 2026-10-23 | 1160.0 | 1160.0 | Verified manifest 2026-10-23_tonbo-imaging-india-limited_4c486eeb1b8d.json (VERIFIED_IN_SNAPSHOT) |
| 736 | Bonfiglioli Transmissions Limited | 2026-10-23 | 586.0 | 586.0 | Verified manifest 2026-10-23_bonfiglioli-transmissions-limited_6df55c3addef.json (VERIFIED_IN_SNAPSHOT) |
| 737 | Jio Platforms Limited | 2026-10-28 | 1358.0 | 1358.0 | Verified manifest 2026-10-28_jio-platforms-limited_679a4ce1c8e3.json (VERIFIED_TIER2_CROSS_CHECKED) |
| 738 | Paras Healthcare Limited | 2026-10-28 | 720.03 |  | Invalid or missing verification_status in manifest: None |
| 739 | EAAA India Alternatives | 2026-11-02 | 1675.5 | 1675.5 | Verified manifest 2026-11-02_eaaa-india-alternatives_a8a32fe858d1.json (VERIFIED_TIER2_CROSS_CHECKED) |
| 740 | M.K.Sons Fine Jewels | 2026-11-04 | 171.0 | 171.0 | Verified manifest 2026-11-04_m-k-sons-fine-jewels_120ad4c51741.json (VERIFIED_TIER2_CROSS_CHECKED) |
| 741 | BLS Polymers | 2026-11-03 | 248.0 | 248.0 | Verified manifest 2026-11-03_bls-polymers_683887010e3a.json (VERIFIED_TIER2_CROSS_CHECKED) |
| 742 | SFC Environmental Technologies | 2026-11-03 | 355.1 | 355.1 | Verified manifest 2026-11-03_sfc-environmental-technologies_c73079abd326.json (VERIFIED_TIER2_CROSS_CHECKED) |
| 743 | Bombay Coated & Special Steels | 2026-11-05 | 91.0 | 91.0 | Verified manifest 2026-11-05_bombay-coated-special-steels_f1e9f1b9fbb1.json (VERIFIED_TIER2_CROSS_CHECKED) |

### Ledger reconciliation

- predictions/prediction_log.csv, 20 rows, field counts [12], duplicate keys 4, rows without exact logged IPO/date 0. Columns: scored_at, company, open_date, close_date, listing_date, features_snapshot_json, pred_gain_pct, pred_prob_gt10, gmp_pct_at_scoring, actual_gain_pct, status, notes

- predictions/outcome_corrections.csv, 1 rows, field counts [9], duplicate keys 0, rows without exact logged IPO/date 0. Columns: company, listing_date, field, old_value, new_value, reason, evidence_path, tier, corrected_at

- data/master_corrections.csv, 9 rows, field counts [10], duplicate keys 0, rows without exact logged IPO/date 0. Columns: row_index, company, listing_date, column, old_value, new_value, manifest_filename, manifest_sha256, reason, applied_at

- data/promotions.csv, 13 rows, field counts [7], duplicate keys 0, rows without exact logged IPO/date 0. Columns: promoted_at, company, listing_date, actual_gain_pct, model_version, evidence_paths, promoted_by

- predictions/alerts_sent.csv, 13 rows, field counts [8], duplicate keys 0, rows without exact logged IPO/date 11. Columns: sent_at_ist, company, close_date, listing_date, alert_type, stage, message_digest, run_id

- predictions/preview_log.csv, 1 rows, field counts [22], duplicate keys 0, rows without exact logged IPO/date 0. Columns: scored_at_ist, company, open_date, close_date, listing_date, issue_price, lot_size, sub_qib, sub_nii, sub_retail, sub_total, gmp_pct, gmp_source, gmp_as_of, pred_gain_pct, pred_prob_gt10, pi_lower, pi_upper, suggestion, suggestion_basis, features_snapshot_json, run_id

- predictions/run_log.csv, 1608 rows, field counts [6], duplicate keys 0, rows without exact logged IPO/date event stream. Columns: timestamp, run_id, action, company, status, details

Raw gain disagreement: Paras Healthcare, log +4.04%, correction and master +3.90%, legacy master open 720.03 versus corrected 720.00.
All other raw numerical mismatches: [{'company': 'Paras Healthcare Limited', 'actual_gain_pct': 4.04, 'listing_gain_pct': 3.9}]

| company | scored_at | listing_date | status | before |
|---|---|---|---|---|
| Kisshtipo | 2026-10-14T10:30:20.340848 | 2026-05-08 | TEST_NOT_FORWARD | False |
| Kisshtipo | 2026-10-14T11:13:11.792323 | 2026-05-08 | TEST_NOT_FORWARD | False |
| Hyundai Motor India | 2026-10-14T11:13:51.630400 | 2026-10-22 | INVALID | True |
| HD Fire Protect Limited | 2026-10-14T16:08:13.269259 | 2026-10-21 | INVALID_SCRIPT_BUG | True |
| HD Fire Protect Limited | 2026-10-15T02:52:30.502305 | 2026-10-21 | INVALID_NONFINAL_FEATURES | True |
| HD Fire Protect Limited | 2026-10-15T19:30:00.000000 | 2026-10-21 | INVALID_BACKDATED_TIMESTAMP | True |
| HD Fire Protect Limited | 2026-10-16T21:22:23.195683+05:30 | 2026-10-21 | FORWARD | True |
| Fusion CX Limited | 2026-10-17T10:19:43.346052+05:30 | 2026-10-22 | FORWARD | True |
| Zetwerk Manufacturing Business Limited | 2026-10-20T14:01:40.288712+05:30 | 2026-10-23 | FORWARD | True |
| Sahajanand Medical Technologies Limited | 2026-10-20T14:01:41.673105+05:30 | 2026-10-23 | FORWARD | True |
| Tonbo Imaging India Limited | 2026-10-20T14:01:43.147178+05:30 | 2026-10-23 | FORWARD | True |
| Bonfiglioli Transmissions Limited | 2026-10-20T14:01:44.574829+05:30 | 2026-10-23 | FORWARD | True |
| Jio Platforms Limited | 2026-10-24T02:41:48.417752+05:30 | 2026-10-28 | FORWARD | True |
| Paras Healthcare Limited | 2026-10-24T02:42:12.112584+05:30 | 2026-10-28 | FORWARD | True |
| M.K.Sons Fine Jewels | 2026-11-01T22:31:30.391126+05:30 | 2026-11-04 | FORWARD | True |
| BLS Polymers | 2026-11-01T22:31:31.606356+05:30 | 2026-11-03 | FORWARD | True |
| SFC Environmental Technologies | 2026-11-01T22:31:32.678180+05:30 | 2026-11-03 | FORWARD | True |
| EAAA India Alternatives | 2026-11-01T22:31:33.797722+05:30 | 2026-11-02 | FORWARD | True |
| Bombay Coated & Special Steels | 2026-11-02T20:23:48.605942+05:30 | 2026-11-05 | FORWARD | True |
| Foodlink F&B Holdings (India) | 2026-11-30T20:47:09.538292+05:30 | 2026-12-03 | FORWARD | True |

### Independently fetched listing data

Direct comparison with the public monthly Mainboard performance table, accessed 2 December 2026. Exchange selection can differ. Entries compare date, offer and opening price. The sample includes the latest 15 and historical matches spread over the available period. [Public listing table](https://www.ipoplatform.com/ipo-reports/monthly-mainboard-ipo-performance-report/)

| Index | IPO | Date | Offer | Open | External offer | External open | Result |
|---|---|---|---|---|---|---|---|
| 0 | Jsw Energy | 2010-01-04 | 115.0 | 106.0 | 95.0 | 100.75 | differs |
| 44 | Ramky Infrastructure | 2010-10-08 | 468.0 | 471.55 | 450.0 | 387.35 | differs |
| 97 | Pg Electroplast | 2011-09-26 | 210.0 | 215.0 | 210.0 | 411.65 | differs |
| 132 | Manpasand Beverages | 2015-07-09 | 320.0 | 300.0 | 320.0 | 326.85 | differs |
| 167 | Endurance Technologies | 2016-10-19 | 472.0 | 572.0 | 472.0 | 647.7 | differs |
| 197 | Prataap Snacks | 2017-10-05 | 938.0 | 1270.0 | 938.0 | 1178.3 | differs |
| 229 | Hdfc Asset Management Company | 2018-08-06 | 1100.0 | 1726.25 | 1100.0 | 1815.15 | differs |
| 268 | Burger King | 2020-12-14 | 60.0 | 112.5 | 60.0 | 138.4 | differs |
| 346 | Paradeep Phosphates | 2022-05-27 | 42.0 | 44.0 | 42.0 | 43.95 | differs |
| 376 | Udayshivakumar Infra | 2023-04-03 | 35.0 | 30.0 | 35.0 | 31.5 | differs |
| 409 | Plaza Wires | 2023-10-12 | 54.0 | 76.0 | 54.0 | 80.23 | differs |
| 440 | Rashi Peripherals | 2024-02-14 | 311.0 | 339.5 | 311.0 | 320.55 | differs |
| 472 | Bansal Wire Industries | 2024-07-10 | 256.0 | 356.0 | 256.0 | 350.3 | differs |
| 509 | Ntpc Green Energy | 2024-11-27 | 108.0 | 111.5 | 108.0 | 121.5 | differs |
| 547 | Globe Civil Projects | 2025-07-01 | 71.0 | 90.0 | 71.0 | 90.0 | match |
| 587 | Gk Energy | 2025-09-26 | 153.0 | 171.0 | 153.0 | 171.0 | match |
| 623 | Meesho | 2025-12-10 | 111.0 | 162.5 | 111.0 | 162.5 | match |
| 665 | Laser Power And Infra | 2026-07-16 | 214.0 | 250.0 | 214.0 | 250.0 | match |
| 696 | Priority Jewels | 2026-09-04 | 200.0 | 230.0 | 200.0 | 230.0 | match |
| 728 | Srit India | 2026-10-06 | 130.0 | 148.0 | 130.0 | 148.0 | match |
| 729 | Vishal Nirmiti | 2026-10-08 | 220.0 | 215.0 | 220.0 | 215.0 | match |
| 730 | Nityas Gems And Jewellery | 2026-10-08 | 75.0 | 80.0 | 75.0 | 80.0 | match |
| 731 | HD Fire Protect Limited | 2026-10-21 | 271.0 | 334.4 | 271.0 | 334.4 | match |
| 732 | Fusion CX Limited | 2026-10-22 | 289.0 | 305.0 | 289.0 | 305.0 | match |
| 733 | Zetwerk Manufacturing Business Limited | 2026-10-23 | 151.0 | 159.25 |  |  | no exact match |
| 734 | Sahajanand Medical Technologies Limited | 2026-10-23 | 344.0 | 371.15 | 344.0 | 371.15 | match |
| 735 | Tonbo Imaging India Limited | 2026-10-23 | 700.0 | 1160.0 | 700.0 | 1162.0 | differs |
| 736 | Bonfiglioli Transmissions Limited | 2026-10-23 | 586.0 | 586.0 | 586.0 | 586.0 | match |
| 737 | Jio Platforms Limited | 2026-10-28 | 1119.0 | 1358.0 | 1119.0 | 1358.0 | match |
| 738 | Paras Healthcare Limited | 2026-10-28 | 693.0 | 720.03 | 693.0 | 720.0 | differs |
| 739 | EAAA India Alternatives | 2026-11-02 | 1665.0 | 1675.5 | 1665.0 | 1675.0 | differs |
| 740 | M.K.Sons Fine Jewels | 2026-11-04 | 162.0 | 171.0 | 162.0 | 171.0 | match |
| 741 | BLS Polymers | 2026-11-03 | 150.0 | 248.0 | 150.0 | 248.0 | match |
| 742 | SFC Environmental Technologies | 2026-11-03 | 330.0 | 355.1 | 330.0 | 355.1 | match |
| 743 | Bombay Coated & Special Steels | 2026-11-05 | 82.0 | 91.0 | 82.0 | 91.0 | match |

### Snapshot inventory

For recognized JSON hash/path pairs, compared raw bytes and Git modification dates. Unpaired standalone captures are counted by directory.

| Metadata | Snapshot | Digest | Later snapshot commit |
|---|---|---|---|
| 2026-10-21_hd-fire-protect-limited.manifest.20261202T083618061192Z.json | 2026-10-21_hd-fire-protect-limited_1995cac2f37d.html | match | False |
| 2026-10-21_hd-fire-protect-limited_1995cac2f37d.json | 2026-10-21_hd-fire-protect-limited_1995cac2f37d.html | CRLF matches | False |
| 2026-10-22_fusion-cx-limited_1ef0c35a650c.json | 2026-10-22_fusion-cx-limited_1ef0c35a650c.html | match | False |
| 2026-10-23_bonfiglioli-transmissions-limited_6df55c3addef.json | 2026-10-23_bonfiglioli-transmissions-limited_6df55c3addef.html | match | False |
| 2026-10-23_sahajanand-medical-technologies-limited_d69406a6b7e8.json | 2026-10-23_sahajanand-medical-technologies-limited_d69406a6b7e8.html | match | False |
| 2026-10-23_tonbo-imaging-india-limited_4c486eeb1b8d.json | 2026-10-23_tonbo-imaging-india-limited_4c486eeb1b8d.html | match | False |
| 2026-10-23_zetwerk-manufacturing-business-limited_0783e1c0985b.json | 2026-10-23_zetwerk-manufacturing-business-limited_0783e1c0985b.html | match | False |
| 2026-10-28_jio-platforms-limited_679a4ce1c8e3.json | 2026-10-28_jio-platforms-limited_679a4ce1c8e3.txt | match | False |
| 2026-10-28_paras-healthcare-limited_fe823e2ba992.json | 2026-10-28_paras-healthcare-limited_fe823e2ba992.txt | match | False |
| 2026-11-02_eaaa-india-alternatives_a8a32fe858d1.json | 2026-11-02_eaaa-india-alternatives_a8a32fe858d1.txt | match | False |
| 2026-11-03_bls-polymers_683887010e3a.json | 2026-11-03_bls-polymers_683887010e3a.txt | match | False |
| 2026-11-03_sfc-environmental-technologies_c73079abd326.json | 2026-11-03_sfc-environmental-technologies_c73079abd326.txt | match | False |
| 2026-11-04_m-k-sons-fine-jewels_120ad4c51741.json | 2026-11-04_m-k-sons-fine-jewels_120ad4c51741.txt | match | False |
| 2026-11-05_bombay-coated-special-steels_f1e9f1b9fbb1.json | 2026-11-05_bombay-coated-special-steels_f1e9f1b9fbb1.txt | match | False |

- actuals : 12 outside this single-pair schema.

- audit : 20 outside this single-pair schema.

- gmp : 11 outside this single-pair schema.

- market : 33 outside this single-pair schema.

- research : 56 outside this single-pair schema.

- subscription : 16 outside this single-pair schema.

## Exchange opening prices

Public NSE EQ-series bhavcopies were fetched by date. Some historical secondary-table listing values coincide with closes rather than opens. Use the official OPEN/OpnPric column for exchange-specific conclusions. HD Fire used BSE evidence, which explains why checking NSE alone cannot invalidate 334.40. For Paras, the NSE open was 720.00.

| IPO | Master | Exchange open or retrieval result | Source |
|---|---:|---|---|
| Jsw Energy | 106.0 | HTTPError 403 | [NSE archive](https://archives.nseindia.com/content/historical/EQUITIES/2010/JAN/cm04JAN2010bhav.csv.zip) |
| Ramky Infrastructure | 471.55 | HTTPError 403 | [NSE archive](https://archives.nseindia.com/content/historical/EQUITIES/2010/OCT/cm08OCT2010bhav.csv.zip) |
| Pg Electroplast | 215.0 | HTTPError 403 | [NSE archive](https://archives.nseindia.com/content/historical/EQUITIES/2011/SEP/cm26SEP2011bhav.csv.zip) |
| Manpasand Beverages | 300.0 | HTTPError 403 | [NSE archive](https://archives.nseindia.com/content/historical/EQUITIES/2015/JUL/cm09JUL2015bhav.csv.zip) |
| Endurance Technologies | 572.0 | 572 | [NSE archive](https://archives.nseindia.com/content/historical/EQUITIES/2016/OCT/cm19OCT2016bhav.csv.zip) |
| Prataap Snacks | 1270.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/historical/EQUITIES/2017/OCT/cm05OCT2017bhav.csv.zip) |
| Hdfc Asset Management Company | 1726.25 | 1726.25 | [NSE archive](https://archives.nseindia.com/content/historical/EQUITIES/2018/AUG/cm06AUG2018bhav.csv.zip) |
| Burger King | 112.5 | 112.5 | [NSE archive](https://archives.nseindia.com/content/historical/EQUITIES/2020/DEC/cm14DEC2020bhav.csv.zip) |
| Paradeep Phosphates | 44.0 | 44 | [NSE archive](https://archives.nseindia.com/content/historical/EQUITIES/2022/MAY/cm27MAY2022bhav.csv.zip) |
| Udayshivakumar Infra | 30.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/historical/EQUITIES/2023/APR/cm03APR2023bhav.csv.zip) |
| Plaza Wires | 76.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/historical/EQUITIES/2023/OCT/cm12OCT2023bhav.csv.zip) |
| Rashi Peripherals | 339.5 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/historical/EQUITIES/2024/FEB/cm14FEB2024bhav.csv.zip) |
| Bansal Wire Industries | 356.0 | 356.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20240710_F_0000.csv.zip) |
| Ntpc Green Energy | 111.5 | 111.50 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20241127_F_0000.csv.zip) |
| Globe Civil Projects | 90.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20250701_F_0000.csv.zip) |
| Gk Energy | 171.0 | 171.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20250926_F_0000.csv.zip) |
| Meesho | 162.5 | 162.50 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20251210_F_0000.csv.zip) |
| Laser Power And Infra | 250.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20260716_F_0000.csv.zip) |
| Priority Jewels | 230.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20260904_F_0000.csv.zip) |
| Srit India | 148.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20261006_F_0000.csv.zip) |
| Vishal Nirmiti | 215.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20261008_F_0000.csv.zip) |
| Nityas Gems And Jewellery | 80.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20261008_F_0000.csv.zip) |
| HD Fire Protect Limited | 334.4 | 335.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20261021_F_0000.csv.zip) |
| Fusion CX Limited | 305.0 | 305.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20261022_F_0000.csv.zip) |
| Zetwerk Manufacturing Business Limited | 159.25 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20261023_F_0000.csv.zip) |
| Sahajanand Medical Technologies Limited | 371.15 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20261023_F_0000.csv.zip) |
| Tonbo Imaging India Limited | 1160.0 | 1160.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20261023_F_0000.csv.zip) |
| Bonfiglioli Transmissions Limited | 586.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20261023_F_0000.csv.zip) |
| Jio Platforms Limited | 1358.0 | 1358.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20261028_F_0000.csv.zip) |
| Paras Healthcare Limited | 720.03 | 720.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20261028_F_0000.csv.zip) |
| EAAA India Alternatives | 1675.5 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20261102_F_0000.csv.zip) |
| M.K.Sons Fine Jewels | 171.0 | 171.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20261104_F_0000.csv.zip) |
| BLS Polymers | 248.0 | 248.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20261103_F_0000.csv.zip) |
| SFC Environmental Technologies | 355.1 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20261103_F_0000.csv.zip) |
| Bombay Coated & Special Steels | 91.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20261105_F_0000.csv.zip) |

### Additional manifest formats

- 2026-10-28_paras-healthcare-limited_chittorgarh_tier2b.json → 2026-10-28_paras-healthcare-limited_chittorgarh_tier2b.txt matches
- 2026-10-28_paras-healthcare-limited_groww_tier2b.json → 2026-10-28_paras-healthcare-limited_groww_tier2b.txt matches
- 2026-11-03_bls-polymers.manifest.json → 2026-11-03_bls-polymers_yahoo-finance.json matches
- 2026-11-03_bls-polymers.manifest.json → 2026-11-03_bls-polymers_chittorgarh.html matches
- 2026-11-03_bls-polymers.manifest.json → 2026-11-03_bls-polymers_chittorgarh-quote.html matches
- 2026-11-03_bls-polymers_20261107_122107.manifest.json → 2026-11-03_bls-polymers_yahoo-finance_20261107_122107.json matches
- 2026-11-03_bls-polymers_20261107_122107.manifest.json → 2026-11-03_bls-polymers_chittorgarh_20261107_122107.html matches
- 2026-11-03_bls-polymers_20261107_122107.manifest.json → 2026-11-03_bls-polymers_chittorgarh-quote_20261107_122107.html matches
- 2026-10-21_nifty.json → 2026-10-21_nifty.raw matches
- 2026-10-22_nifty.json → 2026-10-22_nifty.raw matches
- 2026-10-23_market_macro.meta.json → 2026-10-23_market_macro.raw matches
- 2026-10-23_nifty.json → 2026-10-23_nifty.raw matches
- 2026-10-28_market_macro.meta.json → 2026-10-28_market_macro.raw matches
- 2026-10-28_nifty.json → 2026-10-28_nifty.raw matches
- 2026-10-29_market_macro.meta.json → 2026-10-29_market_macro.raw matches
- 2026-10-30_market_macro.meta.json → 2026-10-30_market_macro.raw matches
- 2026-11-02_market_macro.meta.json → 2026-11-02_market_macro.raw matches
- 2026-11-02_nifty.json → 2026-11-02_nifty.raw matches
- 2026-11-03_nifty.json → 2026-11-03_nifty.raw matches
- 2026-11-04_nifty.json → 2026-11-04_nifty.raw matches
- 2026-11-05_nifty.json → 2026-11-05_nifty.raw matches
- 2026-11-20_market_macro.meta.json → 2026-11-20_market_macro.raw matches
- 2026-11-23_market_macro.meta.json → 2026-11-23_market_macro.raw matches
- 2026-11-30_market_macro.meta.json → 2026-11-30_market_macro.raw matches

Secondary source observations are publisher-reported listing figures. Historical values can represent a different price convention. The exchange table above is the direct OPEN check. Thirty-five sample rows were selected, including fifteen recent listings.

## Extended exchange sample

To distinguish exchange opens from ambiguous third-party listing figures, a second fixed sample took every fifth master row from index 475 through 705. Across both samples, 39 distinct IPOs matched a unique EQ-series exchange row by date and name or symbol. Thirty-six NSE openings equal the master. Three differences were HD Fire 334.40 BSE versus 335.00 NSE, Paras 720.03 versus 720.00 NSE, and Vidya Wires 52.13 versus 52.00 NSE. Venue must be established before correcting a legacy price. Remaining attempts are listed with their retrieval or identification result.

| IPO | Master | Exchange open or retrieval result | Source |
|---|---:|---|---|
| Ceigall India | 419.0 | 419.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20240808_F_0000.csv.zip) |
| Interarch Building Solutions | 1299.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20240826_F_0000.csv.zip) |
| Gala Precision Engineering | 721.1 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20240909_F_0000.csv.zip) |
| P N Gadgil Jewellers | 830.0 | 830.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20240917_F_0000.csv.zip) |
| Krn Heat Exchanger Refrigeration | 470.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20241003_F_0000.csv.zip) |
| Deepak Builders & Engineers India | 198.5 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20241028_F_0000.csv.zip) |
| Swiggy | 420.0 | 420.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20241113_F_0000.csv.zip) |
| Enviro Infra Engineers | 220.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20241129_F_0000.csv.zip) |
| Inventurus Knowledge Solutions | 1900.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20241219_F_0000.csv.zip) |
| Transrail Lighting | 590.0 | 590.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20241227_F_0000.csv.zip) |
| Unimech Aerospace Manufacturing | 1491.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20241231_F_0000.csv.zip) |
| Laxmi Dental | 542.0 | 542.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20250120_F_0000.csv.zip) |
| Ajax Engineering | 576.0 | 576.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20250217_F_0000.csv.zip) |
| Belrise Industries | 100.0 | 100.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20250528_F_0000.csv.zip) |
| Oswal Pumps | 634.0 | 634.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20250620_F_0000.csv.zip) |
| Hdb Financial Services | 835.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20250702_F_0000.csv.zip) |
| Smartworks Coworking | 435.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20250717_F_0000.csv.zip) |
| Laxmi India Finance | 137.52 | 137.52 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20250805_F_0000.csv.zip) |
| Highway Infrastructure | 115.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20250812_F_0000.csv.zip) |
| Regaal Resources | 141.0 | 141.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20250820_F_0000.csv.zip) |
| Mangal Electrical Industries | 556.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20250828_F_0000.csv.zip) |
| Urban | 162.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20250917_F_0000.csv.zip) |
| Ivalue Infosolutions | 284.95 | 284.95 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20250925_F_0000.csv.zip) |
| Solarworld Energy Solutions | 388.5 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20250930_F_0000.csv.zip) |
| Bmw Ventures | 78.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20251001_F_0000.csv.zip) |
| Glottis | 84.0 | 84.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20251007_F_0000.csv.zip) |
| Tata Capital | 330.0 | 330.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20251013_F_0000.csv.zip) |
| Midwest | 1165.0 | 1165.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20251024_F_0000.csv.zip) |
| Pine Labs | 242.0 | 242.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20251114_F_0000.csv.zip) |
| Capillary Technologies India | 571.9 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20251121_F_0000.csv.zip) |
| Vidya Wires | 52.13 | 52.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20251210_F_0000.csv.zip) |
| Icici Prudential Asset Management | 2600.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20251219_F_0000.csv.zip) |
| Shadowfax Technologies | 112.6 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20260128_F_0000.csv.zip) |
| Clean Max Enviro Energy Solutions | 960.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20260302_F_0000.csv.zip) |
| Innovision | 467.7 | 467.70 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20260323_F_0000.csv.zip) |
| Powerica | 366.0 | 366.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20260402_F_0000.csv.zip) |
| Bagmane Prime Office Reit | 103.5 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20260515_F_0000.csv.zip) |
| Advit Jewels | 188.9 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20260701_F_0000.csv.zip) |
| Laser Power And Infra | 250.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20260716_F_0000.csv.zip) |
| Indomim | 700.0 | 700.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20260730_F_0000.csv.zip) |
| Anawil Wire & Engineering | 329.65 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20260810_F_0000.csv.zip) |
| Molbio Diagnostics | 980.0 | 980.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20260817_F_0000.csv.zip) |
| Lalithaa Jewellery Mart | 265.0 | identity unresolved | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20260824_F_0000.csv.zip) |
| Augmont Enterprises | 961.0 | 961.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20260831_F_0000.csv.zip) |
| Lumino Industries | 110.0 | 110.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20260903_F_0000.csv.zip) |
| Pranav Constructions | 165.0 | 165.00 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20260915_F_0000.csv.zip) |
| Rentomojo | 482.45 | 482.45 | [NSE archive](https://archives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20260917_F_0000.csv.zip) |
