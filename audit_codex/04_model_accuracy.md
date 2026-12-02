# Model accuracy

Independent chronological evaluation, 2 December 2026. Regression errors are percentage points. Direction means positive versus non-positive. The class event is gain above 10%. Intervals below are paired IPO-level percentile bootstrap estimates (1,000 draws, seed 3412). Correlated listing days may make these intervals optimistic.

- v4.0.0-champion (champion), exists and loads with recorded hash: True.
- v4.1.0-202611 (retired), exists and loads with recorded hash: False.
- v4.2.0-202611 (shadow), exists and loads with recorded hash: True.
- v4.3.0-202612 (shadow), exists and loads with recorded hash: True.

Champion artifact metadata: {'train_rows': '556', 'val_rows': '118', 'test_rows': '75', 'train_date_range': '2010-01-04 to 2025-05-28', 'val_date_range': '2025-06-02 to 2026-05-15', 'test_date_range': '2026-06-10 to 2026-10-08'} 

## Out-of-time rebuild

Training and calibration pool 433 through 2023. The final chronological 20% calibrates probabilities and interval width. Validation uses 146 later master rows ending before the first frozen holdout listing. Models use the unchanged challenger recipe. Metrics and baselines are computed independently.

| Metric | Estimate | 95% interval |
|---|---:|---:|
| MAE | 18.1634 | 15.0309–21.7823 |
| MedianAE | 11.5806 | 9.2616–15.0074 |
| RMSE | 28.0747 | 22.0248–34.5208 |
| Bias | -1.4834 | -6.2045–2.8766 |
| Direction | 0.7808 | 0.7123–0.8425 |
| Accuracy | 0.8562 | 0.7945–0.9041 |
| Precision | 0.8202 | 0.7294–0.8901 |
| Recall | 0.9359 | 0.8765–0.9768 |
| F1 | 0.8743 | 0.8143–0.9202 |
| ROC-AUC | 0.8869 | 0.8194–0.9425 |
| Brier | 0.1173 | 0.0842–0.1591 |

Baseline comparison. Negative differences favor the model. The subscription rule predicts the training median gain above or below the training median total subscription.

| Baseline | MAE | Model minus baseline | Paired 95% interval |
|---|---:|---:|---|
| Mean | 21.652 | -3.488 | -6.302 to -0.678 |
| Median | 22.197 | -4.033 | -7.034 to -1.266 |
| Subscription | 18.257 | -0.094 | -2.505 to 2.213 |

Fit-subset MAE 8.334

Validation permutation importance (increase in MAE): [('sub_total', np.float64(1.15)), ('gmp_vs_recent_avg', np.float64(0.18)), ('fresh_issue_pct', np.float64(0.15)), ('issue_size_cr', np.float64(0.14)), ('recent_ipo_avg_gain', np.float64(0.14)), ('sector', np.float64(0.09)), ('sub_hni_vs_retail', np.float64(0.07)), ('nifty_30d_return', np.float64(0.05))]

Recent-average sensitivity, MAE with this raw feature masked and dependent features rebuilt: 18.371

Reliability by probability quintile (n, mean probability, observed fraction above 10%)

                   p                   a
                size      mean      mean
(0.0073, 0.075]   30  0.027953  0.000000
(0.075, 0.518]    29  0.271188  0.206897
(0.518, 0.834]    29  0.721406  0.758621
(0.834, 0.919]    29  0.880802  0.896552
(0.919, 0.984]    29  0.945581  0.827586

## Prospective evidence

Strict n=12, MAE=5.1992, bias=1.2592, direction=83.33%. Reconstructed issue-time interval using GMP where observed and ±23.13: 100.00%. Bounds were not stored per prediction. Published forward n=13, MAE=5.2962 includes the grandfathered Paras outcome. Nine price corrections changed no recorded targets. Only 12 strict examples exist, below the challenger minimum. A verified-only challenger comparison cannot support a general performance estimate.

## Final frozen holdout

149 rows. Production interval coverage 91.95% versus nominal 80%. README line 24 quotes 91.2% for a Phase 7 static cohort and 87.94% for a rolling protocol. Those protocols have different populations.

| Metric | Estimate | 95% interval |
|---|---:|---:|
| MAE | 9.6423 | 7.9071–11.5347 |
| MedianAE | 6.8160 | 5.2465–7.9698 |
| RMSE | 14.7367 | 11.3763–18.0765 |
| Bias | -0.0218 | -2.4591–2.3614 |
| Direction | 0.7718 | 0.7047–0.8389 |
| Accuracy | 0.7584 | 0.6913–0.8322 |
| Precision | 0.7500 | 0.6170–0.8776 |
| Recall | 0.6000 | 0.4762–0.7188 |
| F1 | 0.6667 | 0.5577–0.7603 |
| ROC-AUC | 0.8620 | 0.8025–0.9226 |
| Brier | 0.1499 | 0.1159–0.1813 |

The champion calibration used 74 securities also present in this frozen file. Interpret probability and calibration results accordingly. The simple subscription comparison includes zero in the paired interval. Impurity importance is unavailable on the histogram estimator. Validation permutation results measure predictive reliance, including correlations between raw and engineered demand features. The validated-listings-only sample is below the 50-row fitting floor.
