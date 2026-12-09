# Phase 36 verdict

## Targets missed and unfixed items

Matangi Rubber's listing alert had no delivery by 11:47 IST on 9 December. The 8 December post-close and 9 December morning runs suppressed it pending a verified outcome. The dated manifest and capture fix are on this branch. Delivery on main remained pending at the cutoff. Foodlink's 3 December listing alert reached the ledger at 16:32 IST on 4 December. Swara and Monomark were still trading at the morning cutoff and become eligible for listing verification after 16:00 IST.

## Verified forecasts

| Company | Listing date | Issue price | NSE opening price | Actual gain | Model estimate | Last bidding day GMP |
|:---|:---|:---|:---|:---|:---|:---|
| Matangi Rubber | 2026-12-08 | ₹172.00 | ₹172.00 | 0.00% | +29.44% | +17.44% |

The strict lifetime ledger has 14 verified forecasts, MAE 6.7036 percentage points and 11/14 directional agreement (78.6%). Including the corrected Paras gain of 3.90% gives 15 outcomes, MAE 6.6873 percentage points and 11/15 directional agreement (73.3%). The independent cohort is 1/30. The sub-20 windows are not evaluated. No performance claim, retraining or promotion is authorized before the independent cohort reaches 30. [Generated results](../../predictions/accuracy_summary.md) · [Historical correction](../../predictions/outcome_corrections.csv)

Six FORWARD rows await actuals. Swara Baby Products and Monomark Engineering (India) list on 9 December, Encube Ethicals on 10 December, and TMC Transformers (India), Travelstack Tech and Integris Medtech on 11 December. Gujarat Victory Forging received its closing-day preview on 9 December and is expected to list on 14 December. [Pre-listing report](../../predictions/pre_listing_predictions.md)

## Pipeline health

All 28 scheduled slots from 4 December through the 9 December morning preview completed. An extra 5 December preview dispatch sent zero messages. The logs and ledger agree on 13 deliveries across 29 runs, comprising five announcements, seven previews and one listing. Each delivered issuer/close/stage had one ledger row. Across the 15 observed announcement candidates, all announcements and all seven due previews were accounted for. The listing exceptions are recorded above. [By stage and run](alert_runs.csv) · [By issuer](alert_coverage.csv)

## Defect ledger and self-audit

D-186 remains fixed at both frozen UTC/IST boundaries. D-187 (skipped acquisition absent from the failure notice) and D-188 (flat listing quoted on two exchanges) were opened and fixed. Carried accepted risks are D-006, D-007, D-008, D-010, D-011, D-012, D-013, D-102 and D-184. The baseline's historical GMP warning remains. Original forecasts, acquisition times and pending attempts are preserved. The issue investigation, closing-quote replay and independent market records are linked in the execution report. [Execution and evidence](2_building_and_execution.md) · [Defect register](../../DEFECTS.md)
