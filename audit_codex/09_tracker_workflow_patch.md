# Accuracy tracker and proposed daily workflow change

The generator rebuilt all 20 prediction records from the 2 December checkout. The primary summary requires a strict manifest and a pre-listing FORWARD score. The reference line reproduces the current forward report. The sole difference is Paras Healthcare. Its corrected +3.90% outcome has a grandfathered master exception and fails the current manifest validator.

## Results

Last updated (UTC reporting cutoff): 2026-12-01T18:30:00+00:00

Only the earliest eligible FORWARD prediction per IPO with verified evidence and a pre-listing timestamp counts. Direction compares positive versus non-positive gains. Interval coverage uses available recorded bounds.

| Cohort | n | MAE (pp) | Median absolute error (pp) | Bias (pp) | Direction | Within interval |
|---|---:|---:|---:|---:|---:|---:|
| All | 12 | 5.1992 | 2.4250 | +1.2592 | 83.3% | — (0) |
| Last 5 | 5 | 4.1840 | 2.1200 | -2.2960 | 100.0% | — (0) |
| Last 10 | 10 | 5.8450 | 3.4200 | +1.3590 | 80.0% | — (0) |

Published forward-report comparison: n=13, MAE=5.2962 pp. This comparison includes logged FORWARD outcomes regardless of strict evidence eligibility or timing.

Six historical entries have test or invalid status. Two Kisshtipo entries were scored after listing. A row can have a verified observed outcome even when its forecast was invalid. The status column describes the outcome. The notes and the forward-only rule preserve forecast eligibility. Legacy timestamps without an offset are interpreted as IST. Blank interval fields mean that no bounds were recorded. The reporting day begins at midnight IST, represented in UTC for deterministic rebuilds.

## Verification

The tracker fixture suite passed all nine tests. It exercises ten requested cases, including a shared resolution and forward-report agreement test. The complete suite in the fresh hash-installed Python 3.11 environment passed 835 tests with 29 warnings in 54.96 seconds.

## Proposed patch for owner review

```diff
--- a/.github/workflows/daily.yml
+++ b/.github/workflows/daily.yml
@@ -83,9 +83,15 @@
           set -o pipefail
           python -m opi.run_daily 2>&1 | tee step_output.txt
 
+      - name: Rebuild prediction accuracy tracker
+        id: accuracy_tracker
+        run: |
+          python scripts/build_accuracy_tracker.py
+          git add -- predictions/accuracy_tracker.csv predictions/accuracy_summary.md
+
       - name: Commit and Push Updated Predictions & Dashboard
         id: commit_and_push
-        if: steps.run_tests.outcome == 'success' && steps.verify_all.outcome == 'success' && steps.run_daily.outcome == 'success'
+        if: steps.run_tests.outcome == 'success' && steps.verify_all.outcome == 'success' && steps.run_daily.outcome == 'success' && steps.accuracy_tracker.outcome == 'success'
         env:
           GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
         run: |
```

Use the existing commit/push step. The tracker runs after outcome capture and shares the daily/notify writer group. Concurrent external writers can still cause a non-fast-forward push or rebase conflict. If upstream changed a tracker input, regenerate against the new input and review the staged diff. An interrupted standalone process can replace the CSV before the Markdown summary. Rerunning both restores consistency. A single Git commit publishes the pair. The reporting date changes once per IST day even when all outcomes stay the same.

## Complete generated table

| company | listing_date | exchange | predicted_at_utc | model_version | predicted_gain_pct | pred_prob_gt10 | interval_low_pct | interval_high_pct | status | actual_listing_price | actual_gain_pct | actual_label_good | actual_source | evidence_file | verification_status | error_pct | abs_error_pct | direction_correct | within_interval | prediction_made_before_listing | outcome_corrected | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Kisshtipo | 2026-05-08 | BOTH | 2026-10-14T05:00:20.340848+00:00 |  | 5.74 | 0.0232 |  |  | AWAITING_VERIFIED_ACTUAL |  |  |  |  |  | UNVERIFIED |  |  |  |  | FALSE | FALSE | Legacy timestamp interpreted as IST. TEST_NOT_FORWARD. Excluded from prospective summary. Missing verified evidence snapshot and manifest on disk |
| Kisshtipo | 2026-05-08 | BOTH | 2026-10-14T05:43:11.792323+00:00 |  | 4.95 | 0.0313 |  |  | AWAITING_VERIFIED_ACTUAL |  |  |  |  |  | UNVERIFIED |  |  |  |  | FALSE | FALSE | Legacy timestamp interpreted as IST. TEST_NOT_FORWARD. Excluded from prospective summary. Missing verified evidence snapshot and manifest on disk |
| HD Fire Protect Limited | 2026-10-21 | BOTH | 2026-10-14T10:38:13.269259+00:00 |  | 11.09 | 0.9889 |  |  | RESOLVED | 334.40 | 23.39 | 1 | tier1 | data/evidence/actuals/2026-10-21_hd-fire-protect-limited.manifest.20261202T083618061192Z.json | VERIFIED_IN_SNAPSHOT | -12.3 | 12.3 | TRUE |  | TRUE | FALSE | Legacy timestamp interpreted as IST. INVALID_SCRIPT_BUG. Master price correction recorded |
| HD Fire Protect Limited | 2026-10-21 | BOTH | 2026-10-14T21:22:30.502305+00:00 |  | 11.09 | 0.8654 |  |  | RESOLVED | 334.40 | 23.39 | 1 | tier1 | data/evidence/actuals/2026-10-21_hd-fire-protect-limited.manifest.20261202T083618061192Z.json | VERIFIED_IN_SNAPSHOT | -12.3 | 12.3 | TRUE |  | TRUE | FALSE | Legacy timestamp interpreted as IST. INVALID_NONFINAL_FEATURES. Master price correction recorded |
| HD Fire Protect Limited | 2026-10-21 | BOTH | 2026-10-15T14:00:00+00:00 | v4.0.0-champion | 30.97 | 0.8116 |  |  | RESOLVED | 334.40 | 23.39 | 1 | tier1 | data/evidence/actuals/2026-10-21_hd-fire-protect-limited.manifest.20261202T083618061192Z.json | VERIFIED_IN_SNAPSHOT | 7.58 | 7.58 | TRUE |  | TRUE | FALSE | Legacy timestamp interpreted as IST. INVALID_BACKDATED_TIMESTAMP. Master price correction recorded |
| HD Fire Protect Limited | 2026-10-21 | BOTH | 2026-10-16T15:52:23.195683+00:00 | v4.0.0-champion | 26.12 | 0.9547 |  |  | RESOLVED | 334.40 | 23.39 | 1 | tier1 | data/evidence/actuals/2026-10-21_hd-fire-protect-limited.manifest.20261202T083618061192Z.json | VERIFIED_IN_SNAPSHOT | 2.73 | 2.73 | TRUE |  | TRUE | FALSE | Master price correction recorded |
| Hyundai Motor India | 2026-10-22 | NSE | 2026-10-14T05:43:51.630400+00:00 |  | -7.23 | 0.0051 |  |  | AWAITING_VERIFIED_ACTUAL |  |  |  |  |  | UNVERIFIED |  |  |  |  | TRUE | FALSE | Legacy timestamp interpreted as IST. INVALID. Missing verified evidence snapshot and manifest on disk |
| Fusion CX Limited | 2026-10-22 | BOTH | 2026-10-17T04:49:43.346052+00:00 | v4.0.0-champion | 4.33 | 0.301 |  |  | RESOLVED | 305.00 | 5.54 | 0 | tier1 | data/evidence/actuals/2026-10-22_fusion-cx-limited_1ef0c35a650c.json | VERIFIED_IN_SNAPSHOT | -1.21 | 1.21 | TRUE |  | TRUE | FALSE | Master price correction recorded |
| Zetwerk Manufacturing Business Limited | 2026-10-23 | BOTH | 2026-10-20T08:31:40.288712+00:00 | v4.0.0-champion | -0.77 | 0.0644 |  |  | RESOLVED | 159.25 | 5.46 | 0 | tier1 | data/evidence/actuals/2026-10-23_zetwerk-manufacturing-business-limited_0783e1c0985b.json | VERIFIED_IN_SNAPSHOT | -6.23 | 6.23 | FALSE |  | TRUE | FALSE | Master price correction recorded |
| Sahajanand Medical Technologies Limited | 2026-10-23 | BOTH | 2026-10-20T08:31:41.673105+00:00 | v4.0.0-champion | 8.32 | 0.2483 |  |  | RESOLVED | 371.15 | 7.89 | 0 | tier1 | data/evidence/actuals/2026-10-23_sahajanand-medical-technologies-limited_d69406a6b7e8.json | VERIFIED_IN_SNAPSHOT | 0.43 | 0.43 | TRUE |  | TRUE | FALSE | Master price correction recorded |
| Tonbo Imaging India Limited | 2026-10-23 | BOTH | 2026-10-20T08:31:43.147178+00:00 | v4.0.0-champion | 74.7 | 0.9257 |  |  | RESOLVED | 1160.00 | 65.71 | 1 | tier1 | data/evidence/actuals/2026-10-23_tonbo-imaging-india-limited_4c486eeb1b8d.json | VERIFIED_IN_SNAPSHOT | 8.99 | 8.99 | TRUE |  | TRUE | FALSE | Master price correction recorded |
| Bonfiglioli Transmissions Limited | 2026-10-23 | BOTH | 2026-10-20T08:31:44.574829+00:00 | v4.0.0-champion | 21.1 | 0.8615 |  |  | RESOLVED | 586.00 | 0.0 | 0 | tier1 | data/evidence/actuals/2026-10-23_bonfiglioli-transmissions-limited_6df55c3addef.json | VERIFIED_IN_SNAPSHOT | 21.1 | 21.1 | FALSE |  | TRUE | FALSE |  |
| Jio Platforms Limited | 2026-10-28 | BOTH | 2026-10-23T21:11:48.417752+00:00 | v4.0.0-champion | 22.14 | 0.9095 |  |  | RESOLVED | 1358.00 | 21.36 | 1 | tier2 | data/evidence/actuals/2026-10-28_jio-platforms-limited_679a4ce1c8e3.json | VERIFIED_TIER2_CROSS_CHECKED | 0.78 | 0.78 | TRUE |  | TRUE | FALSE | Master price correction recorded |
| Paras Healthcare Limited | 2026-10-28 | BOTH | 2026-10-23T21:12:12.112584+00:00 | v4.0.0-champion | -2.56 | 0.0433 |  |  | AWAITING_VERIFIED_ACTUAL |  |  |  |  |  | UNVERIFIED |  |  |  |  | TRUE | TRUE | Invalid or missing verification_status in manifest: None. Correction lacks qualifying evidence |
| EAAA India Alternatives | 2026-11-02 | BOTH | 2026-11-01T17:01:33.797722+00:00 | v4.0.0-champion | 5.35 | 0.3635 |  |  | RESOLVED | 1675.50 | 0.63 | 0 | tier2 | data/evidence/actuals/2026-11-02_eaaa-india-alternatives_a8a32fe858d1.json | VERIFIED_TIER2_CROSS_CHECKED | 4.72 | 4.72 | TRUE |  | TRUE | FALSE | Master price correction recorded |
| BLS Polymers | 2026-11-03 | BOTH | 2026-11-01T17:01:31.606356+00:00 | v4.0.0-champion | 53.28 | 0.8887 |  |  | RESOLVED | 248.00 | 65.33 | 1 | tier2 | data/evidence/actuals/2026-11-03_bls-polymers_683887010e3a.json | VERIFIED_TIER2_CROSS_CHECKED | -12.05 | 12.05 | TRUE |  | TRUE | FALSE |  |
| SFC Environmental Technologies | 2026-11-03 | BOTH | 2026-11-01T17:01:32.678180+00:00 | v4.0.0-champion | 5.49 | 0.3764 |  |  | RESOLVED | 355.10 | 7.61 | 0 | tier2 | data/evidence/actuals/2026-11-03_sfc-environmental-technologies_c73079abd326.json | VERIFIED_TIER2_CROSS_CHECKED | -2.12 | 2.12 | TRUE |  | TRUE | FALSE | Master price correction recorded |
| M.K.Sons Fine Jewels | 2026-11-04 | BOTH | 2026-11-01T17:01:30.391126+00:00 | v4.0.0-champion | 4.37 | 0.4075 |  |  | RESOLVED | 171.00 | 5.56 | 0 | tier2 | data/evidence/actuals/2026-11-04_m-k-sons-fine-jewels_120ad4c51741.json | VERIFIED_TIER2_CROSS_CHECKED | -1.19 | 1.19 | TRUE |  | TRUE | FALSE | Master price correction recorded |
| Bombay Coated & Special Steels | 2026-11-05 | BOTH | 2026-11-02T14:53:48.605942+00:00 | v4.0.0-champion | 10.14 | 0.544 |  |  | RESOLVED | 91.00 | 10.98 | 1 | tier2 | data/evidence/actuals/2026-11-05_bombay-coated-special-steels_f1e9f1b9fbb1.json | VERIFIED_TIER2_CROSS_CHECKED | -0.84 | 0.84 | TRUE |  | TRUE | FALSE |  |
| Foodlink F&B Holdings (India) | 2026-12-03 | BOTH | 2026-11-30T15:17:09.538292+00:00 | v4.0.0-champion | 2.54 | 0.0753 |  |  | PENDING |  |  |  |  |  |  |  |  |  |  | TRUE | FALSE |  |
