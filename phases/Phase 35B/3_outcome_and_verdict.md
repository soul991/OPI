# Phase 35B verdict

## Targets missed and unfixed items

**OPI-18 — fixed pending Antigravity confirmation (D-184).** The 4 December rotation is recorded. Antigravity’s existing evidence covers the previous over-privileged grant and 38/38 job-to-run matches. Mark OPI-18 **FIXED** when Antigravity confirms the one-repository replacement grant and expiry. Production is undeployed. [Audit and closure criterion](../../audit_codex/15_catalyst_notes.md)

## Deliverables and defect ledger

- CI runs on pushes to main, pull requests and manual dispatch.
- The operator guide names the active Development job, documents the unused functions and records the next token rotation deadline of **4 November 2027**. [Setup guide](../../catalyst/ENV_SETUP.md)
- The Telegram investigation matches source commit `3074877` byte-for-byte. Credential regressions exercise the repository scan and operator instructions.
- **D-183 FIXED.** The verifier supports lettered phase identifiers and applies the same report and history rules. **D-184 fixed pending Antigravity confirmation.** [Defect register](../../DEFECTS.md)

## Prior forward result checked against the log

| Company | Listing date | Issue price | NSE opening price | Actual gain | Model estimate | Last bidding day GMP |
|:---|:---|:---|:---|:---|:---|:---|
| Foodlink F&B Holdings (India) | 2026-12-03 | ₹191.00 | ₹192.00 | +0.52% | +2.54% | +0.52% |

The regenerated tracker recorded 13 verified forecasts and a historical MAE of 4.9546 percentage points. [Recomputed figures](prior_phase_recheck.csv)

## Verification

| Check | Fresh main at ab75ae2 | Phase 35B |
|---|---|---|
| Python 3.11.18 full suite | 868 passed, 0 failed, 22 warnings | **872 passed, 0 failed, 22 warnings** |
| Independent verifier | 118 passed, 1 warning, 0 failed | **120 passed, 1 warning, 0 failed** |
| Fresh-clone pytest inside the verifier | 868 passed | 872 passed |

The verifier warning on both revisions is the empty historical GMP backfill. Its final ledger check recognizes one item pending confirmation. [Full baseline output](verify_start.txt) · [Full final output](verify_end.txt)

Isolated local CI passed the workflow entry-point smoke test, full suite, independent verifier, daily runner and all seven extra checks. The final tracker and summary still matched main byte-for-byte.
