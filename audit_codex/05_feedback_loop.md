# Prediction to retraining

1. opi/log.py:108 appends the timestamp, dates, serialized features, model version where available, gain and probability. Duplicate FORWARD rows are checked by company and listing date. Git preserves revisions. File permissions allow subsequent edits and an actual update rewrites the CSV via a temporary file. Bounds are absent from the legacy log.
2. opi/actuals.py:2896 attempts official opening notices, then Yahoo first-session open and an independent secondary source. The dual-source fallback checks issuer, date, venue and opening quantity. Arbitration resolves eligible exchange discrepancies. The same-day cutoff is 16:00 IST. Pending records retain evidence for later runs.
3. scripts/forward_mae.py selects FORWARD and applies the last matching gain correction. Its aggregate accepts unverified rows. Dashboard/report modules consume prediction and outcome data. Company-only reload and preview lookups in stage_listing.py:149,187 can pair a repeated issuer with another date.
4. scripts/promote_forward_rows.py:267 validates status, actual, duplicate identity, feature snapshot and evidence before append. Malformed or missing issue size passes the floor check. Master and promotion ledger writes are separate. Repeated serial promotion skipped the existing key. A crash between writes can leave a missing audit entry.
5. Phase 34 scheduled monthly job audits only. Manual dispatch requires model-promotion approval, creates a PR, and excludes holdout keys. The promoted master enters the next fitting pool. Challenger evaluation uses time boundaries and held-back calibration. Shadow promotion requires at least 20 eligible paired later predictions, bootstrap improvement, calibration and candidate interval coverage. Exclude pre-fix v4.3.0 evidence from promotion decisions.

## Throw-away simulation

One synthetic IPO with a mocked official notice scored -8.11%, opened at 125.50 on issue 100, and recorded +25.50%. The first promotion appended one row. The second appended zero. An initial 101-row early-history pool failed in sklearn binning. With 433 pre-holdout seed rows, the challenger fitted in memory with 434 rows including the promotion, latest 2026-11-25. No artifact was saved.

## Last durable evidence

Forward capture Foodlink on 30 November at 20:47 IST. Latest ACTUALS/RECORDED event 7 November at 23:57 IST. Latest master promotion Bombay Coated on 1 December at 16:14 UTC. Registry update 1 December (commit 1b810ff), and last recorded successful daily finish 2 December 08:32 IST. Active champion remains v4.0.0. Repository commits cannot establish service availability between updates.
