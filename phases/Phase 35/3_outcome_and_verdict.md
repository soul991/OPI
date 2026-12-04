# Phase 35 verdict

## ERRATA — OPI-18, 4 December 2026

**Current disposition: fixed pending Antigravity confirmation.** This update supersedes the OPI-18 row and the earlier unverified assessment below. Antigravity confirmed Development on the free tier, Production undeployed, and 38/38 scheduled jobs matched to successful workflow runs. Its inspection identified a GitHub CLI OAuth credential with `repo`, `workflow`, `read:org` and `gist` scopes and administrative access across the owner's repositories. The rotation was reported on 4 December. Mark OPI-18 **FIXED** when Antigravity confirms the replacement is a one-year fine-grained PAT for `soul991/OPI` alone, with Actions read/write and Metadata read-only. [Updated audit and closure record](../../audit_codex/15_catalyst_notes.md)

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

## Forward prediction log on 4 December 2026

| Company | Listing Date | Issue Price | Listing Price | Actual Gain | Model Estimate | Last Bidding Day GMP | Error Model (pp) | Error GMP (pp) | Tier | Status | Notes |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|---|
| **HD Fire Protect Limited** | 2026-10-21 | ₹271.00 | ₹334.40 | **+23.39%** | +26.12% | +30.26% | **2.73 pp** | **6.87 pp** | unspecified | LISTED | BSE official opening trade (544994) evidenced in snapshot `1995cac2f37d` |
| **Fusion CX Limited** | 2026-10-22 | ₹289.00 | ₹305.00 | **+5.54%** | +4.33% | None (NOT_RECORDED) | **1.21 pp** | N/A | unspecified | LISTED | NSE official opening trade evidenced in snapshot `1ef0c35a650c` |
| **Zetwerk Manufacturing Business Limited** | 2026-10-23 | ₹151.00 | ₹159.25 | **+5.46%** | -0.77% | +2.32% | **6.23 pp** | **3.14 pp** | unspecified | LISTED | NSE official opening trade evidenced in snapshot `0783e1c0985b` |
| **Sahajanand Medical Technologies Limited** | 2026-10-23 | ₹344.00 | ₹371.15 | **+7.89%** | +8.32% | +6.98% | **0.43 pp** | **0.91 pp** | unspecified | LISTED | NSE official opening trade evidenced in snapshot `d69406a6b7e8` |
| **Tonbo Imaging India Limited** | 2026-10-23 | ₹700.00 | ₹1160.00 | **+65.71%** | +74.70% | +72.86% | **8.99 pp** | **7.15 pp** | unspecified | LISTED | NSE official opening trade evidenced in snapshot `4c486eeb1b8d` |
| **Bonfiglioli Transmissions Limited** | 2026-10-23 | ₹586.00 | ₹586.00 | **+0.00%** | +21.10% | +21.67% | **21.10 pp** | **21.67 pp** | unspecified | LISTED | NSE official opening trade evidenced in snapshot `6df55c3addef` |
| **Jio Platforms Limited** | 2026-10-28 | ₹1119.00 | ₹1358.00 | **+21.36%** | +22.14% | +22.34% | **0.78 pp** | **0.98 pp** | Tier 2 | LISTED | NSE official opening trade evidenced in snapshot `679a4ce1c8e3` |
| **Paras Healthcare Limited** | 2026-10-28 | ₹693.00 | ₹720.00 | **+3.90%** | -2.56% | +1.59% | **6.46 pp** | **2.31 pp** | Tier 2b | LISTED | Corrected (D-073) via Tier 2b from raw 4.04% |
| **M.K.Sons Fine Jewels** | 2026-11-04 | ₹162.00 | ₹171.00 | **+5.56%** | +4.37% | None (NOT_RECORDED) | **1.19 pp** | N/A | Tier 2 | LISTED | NSE official opening trade evidenced in snapshot `120ad4c51741` |
| **BLS Polymers** | 2026-11-03 | ₹150.00 | ₹248.00 | **+65.33%** | +53.28% | None (NOT_RECORDED) | **12.05 pp** | N/A | Tier 2 | LISTED | NSE official opening trade evidenced in snapshot `683887010e3a` |
| **SFC Environmental Technologies** | 2026-11-03 | ₹330.00 | ₹355.10 | **+7.61%** | +5.49% | None (NOT_RECORDED) | **2.12 pp** | N/A | Tier 2 | LISTED | NSE official opening trade evidenced in snapshot `c73079abd326` |
| **EAAA India Alternatives** | 2026-11-02 | ₹1665.00 | ₹1675.50 | **+0.63%** | +5.35% | None (NOT_RECORDED) | **4.72 pp** | N/A | Tier 2 | LISTED | NSE official opening trade evidenced in snapshot `a8a32fe858d1` |
| **Bombay Coated & Special Steels** | 2026-11-05 | ₹82.00 | ₹91.00 | **+10.98%** | +10.14% | +11.28% | **0.84 pp** | **0.30 pp** | Tier 2 | LISTED | NSE official opening trade evidenced in snapshot `f1e9f1b9fbb1` |
| **Foodlink F&B Holdings (India)** | 2026-12-03 | ₹191.00 | ₹192.00 | **+0.52%** | +2.54% | +0.52% | **2.02 pp** | **0.00 pp** | Tier 2 | LISTED | NSE official opening trade evidenced in snapshot `37feca23b53b` |
| **Matangi Rubber** | 2026-12-08 | ₹172.00 | Pending | Pending | +29.44% | +17.44% | Pending | Pending | — | FORWARD | listing scheduled 2026-12-08 |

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

## Release checks

| Check | Result |
|---|---|
| Initial Python 3.11 clean main baseline | 857 passed, 0 failed, 28 warnings. Verifier 115 passed, 1 warning, 0 failed. |
| Refreshed clean main with Matangi evidence | 857 passed, 0 failed, 28 warnings. Verifier 116 passed, 1 warning, 0 failed. |
| Phase 35 full suite, updated hashed lock | **868 passed, 0 failed, 22 warnings** |
| Independent Phase 35 verifier | **118 passed, 1 warning, 0 failed**. Both working-tree and fresh-clone suites passed all 868 tests. |
| Isolated local CI | PASS for workflow entry points, full suite, independent verifier and daily runner. Extra verifier passed 7 checks with zero warnings and failures. |
| Dependency integrity | 59 hash-locked packages, no broken requirements, zero known advisories in the resolved set. |
| Regenerated accuracy artifacts | Both files byte-identical to the Phase 35 versions on a second build for 4 December. |
| Formal evaluation entry point | `NOT_READY (n=0 of 30)` |

The verifier warning is the historical empty GMP backfill. [Full final verifier output](verify_end.txt)
