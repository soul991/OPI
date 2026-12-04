# Phase 35B verdict

## Targets missed and unfixed items

**OPI-18 / D-184 — ACCEPTED on 5 December 2026.** The owner accepts no expiry for the fine-grained PAT on the single public repository `soul991/OPI`. The verified grant is Actions read/write and Metadata read-only, with no access granted to Secrets, Contents or other repositories. The prior credential was rotated on 4 December. Antigravity matched 38/38 scheduled jobs to workflow runs. Production is undeployed. [Audit](../../audit_codex/15_catalyst_notes.md)

## Deliverables and defect ledger

- CI runs on pushes to main, pull requests and manual dispatch.
- The operator guide names the active Development job, documents the unused functions and requires immediate rotation on any suspected leak and a review every 6 months, next on **5 June 2027**. `watchdog.yml` is the dead-token detector. [Setup guide](../../catalyst/ENV_SETUP.md)
- The Telegram investigation matches source commit `3074877` byte-for-byte. Credential regressions exercise the repository scan and operator instructions.
- **D-183 FIXED.** The verifier supports lettered phase identifiers and applies the same report and history rules. **D-184 ACCEPTED. D-185 FIXED.** The watchdog now checks notification dispatches independently of scheduled daily runs. [Defect register](../../DEFECTS.md)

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

The verifier warning on both revisions is the empty historical GMP backfill. At the original PR head the ledger listed one item pending confirmation. The 5 December decision above supersedes that disposition. [Full baseline output](verify_start.txt) · [Original PR-head output](https://github.com/soul991/OPI/blob/2e911ed9db84c70399bece023003cdbb994d54e2/phases/Phase%2035B/verify_end.txt)

Isolated local CI passed the workflow entry-point smoke test, full suite, independent verifier, daily runner and all seven extra checks. The final tracker and summary still matched main byte-for-byte.

## 5 December policy revision checks

The pre-change PR head passed 872 tests. The revised branch passed **875 tests**, including all three notification-dispatch scenarios. Both runs had 22 pytest warnings and zero failures. The independent verifier passed **120 checks** before and after the revision, with the same historical GMP warning and zero failures. Its fresh clone also passed all 875 tests. [Final verifier output](verify_end.txt)

The revised branch also passed isolated local CI, including the daily runner and all seven extra checks.
