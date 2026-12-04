# Phase 35 verdict

## Targets missed and unfixed items

OPI-18 remains **UNVERIFIED**. GitHub records successful workflow dispatches, including runs 47259635301, 47277939965 and 47279852689 on 4 December. The repository and those run conclusions do not establish Catalyst’s effective grants or production job invocation history. The original Mahanadi and Crystal forecast opportunities have passed. The independent evaluation has 0 of 30 verified listings. [Deployment evidence limits](../../audit_codex/15_catalyst_notes.md)

## Results

| Cohort on 4 December 2026 | n | MAE (percentage points) |
|---|---:|---:|
| Verified lifetime pre-listing forecasts | 13 | 4.9546 |
| Historical comparison including Paras Healthcare | 14 | 5.0621 |
| Independent listings after 4 December | 0 / 30 | Not evaluated |

Foodlink’s ₹191 issue price and verified NSE opening trade of ₹192.00 yielded +0.52%. Its pre-listing forecast was +2.54%, giving an absolute error of 2.02 pp. Matangi Rubber remains pending. The strict cohort had 84.6% positive/non-positive directional agreement. Historical metrics are descriptive. No independent holdout comparison with the historical mean or raw GMP, ROC-AUC or gain-above-10% accuracy is due. [Full forecast ledger](../../predictions/accuracy_tracker.csv)

Historical post-champion-cutoff windows below exclude the 149 frozen holdout issuers/dates. Counts describe the available data. The production training gate is closed.

| Window | Training rows | Window n | Eligibility under 20-row rule |
|---|---:|---:|---|
| 2025 Q2 | 541 | 6 | not evaluated |
| 2025 Q3 | 547 | 35 | Meets window minimum |
| 2026 Q4 | 582 | 13 | not evaluated |

## Audit dispositions

| ID | Status | Evidence or disposition |
|---|---|---|
| OPI-01 | FIXED | Manual promotion workflow, protected environment and scheduled read-only audit from prior merges. |
| OPI-02 | FIXED | Independent cohort replaces the calibration-overlapping holdout for future decisions. |
| OPI-03 | FIXED | Listing delivery requires verified opening evidence. |
| OPI-04 | FIXED | README and dashboard distinguish verified lifetime results, the historical comparison and the reserved cohort. |
| OPI-05 | FIXED | Retired training entry point cannot overwrite the frozen holdout. |
| OPI-06 | FIXED | Three HDFC fields corrected against two independent publishers. Ingest rejects implausible multiples. |
| OPI-07 | FIXED | Durable pre-send claim and branch-tip checkout cover concurrent and queued sends. |
| OPI-08 | FIXED | Notification persistence stages matching outcomes, evidence and run logs. |
| OPI-09 | FIXED | Four advisory-bearing dependencies upgraded and hash-locked. |
| OPI-10 | FIXED | Replay uses the registered 28 May 2025 champion cutoff. |
| OPI-11 | FIXED | Each window reports n and withholds evaluation below 20. Model features are preserved. |
| OPI-12 | FIXED | Exhausted listing delivery failure propagates to the workflow. |
| OPI-13 | FIXED | The transport connects to an already-validated IP and authenticates the original hostname. |
| OPI-14 | FIXED | Promotion checks the effective gain against the verified opening and issue price. |
| OPI-15 | ACCEPTED | Ortel’s one-basis-point rounding exception is documented. |
| OPI-16 | WONTFIX | Preserve historical row indices. Chronological consumers sort by listing date. |
| OPI-17 | FIXED | Documentation tests cover configured providers and workflow credentials. |
| OPI-18 | UNVERIFIED | Effective Catalyst permissions and job history lack independent production evidence. |
| OPI-19 | FIXED | Master uses the NSE-first ₹52.00 opening and 0.00% gain. |
| OPI-20 | ACCEPTED | Existing historical exceptions retained, working tree scanned and privacy guard tested. |

## Branch review

Each tip had one commit outside main’s ancestry. `git cherry` identified patch-equivalent commits for both requested fixes, so replaying them would duplicate existing work.

| Remote branch | Tip SHA | Verdict | Basis |
|---|---|---|---|
| fix/phase20-step0-d112 | 22d2ad40c6a7d085f85f2664bcfe28d3a5238bbb | KEEP-IN-MAIN | Equivalent c50443c (#25). Saved BLS fixture and exchange-column regression remain. |
| fix/test-dashboard-pending-empty-case | b2abb9aba9022ba86789a506a10a71d420f59cdb | KEEP-IN-MAIN | Equivalent b3e9153 (#26). The dashboard test accepts both a table and its empty state. |
| codex/ipo-accuracy-tracking | 2d3375096b5bdfb23bdafb1e1b538822cb302fcc | SUPERSEDED | Historical prototype spans 12 paths, two byte-identical to main. Current tracker, outcome evidence and replay cover the functionality. |
| retrain/challenger-20261103-214459 | e08460347defa68c8454f95ff2cdc395054248fb | DELETE | Old automated master/promotion rows and monthly comparison. Main has the later reconciled rows and governed comparison. This verdict is analysis only. |
| local-work-2026-10-20 | 4e3fa7863414aad7e56d79d1000873e101d19a59 | SUPERSEDED | Mixed 79-path WIP, including generated research runs, old manual input, mock parsing and logging edits. No full patch match. The original artifacts remain on that branch. |

## Defect ledger and self-audit

D-174 through D-182 record the queued checkout, subscription units, listing venue, pinned transport, dependency upgrades, closing alerts, sparse windows, independent cohort gate and missed-counter repair. D-096 is closed by the live dual-source Foodlink capture. The ledger retains its accepted historical exceptions. No champion, registry or frozen holdout was replaced. The tracker, source digests, change scope and working-tree privacy were checked. No model promotion or production configuration change was performed.
