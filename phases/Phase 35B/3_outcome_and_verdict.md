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

## UTC and IST boundary fix (D-186)

At PR head `558a87e`, the normal Python 3.11 environment passed **875 tests** and **120 verifier checks**, with one historical GMP warning and zero failures. With `TZ=UTC` and Python’s clock frozen at 19:00 UTC on 4 December 2026, pytest recorded **874 passed, 1 failed**. The app requested the correct IST date, 5 December. The test compared it with the UTC host date, 4 December, and failed on `assert '2026-12-05' <= '2026-12-04'`. The verifier recorded **118 passed, 1 warning, 2 failed** because it runs pytest in both the working tree and a fresh clone. Both failures were the same test.

**D-186 FIXED.** The macro enrichment test now supplies a fixed Indian business date to the Streamlit app and checks the exact as-of date for every market lookup. Integration tests needing dates relative to the runner read the existing IST helper once per fixture. Validation, freshness and heartbeat tests use explicit instants. A source-level guard checks test modules for unfrozen host-local date reads, including aliases. [Regression guard](../../tests/test_clock_usage.py)

The date audit covered 125 Python test and script files, including the collector skill scripts. The manual prediction logger now uses the ledger’s timestamp provider. The scoring run ID and fundamentals audit date use IST. The remaining script clock reads use explicit zones for business dates or UTC instants. Source probes use epoch differences to measure elapsed request time.

For the boundary runs, each test suite ran in a separate clone. A process-start hook loaded `time-machine 3.6.0` from an external test environment with `TZ=UTC` and `tick=False`. Python subprocesses inherited the same hook. A parent/child check confirmed the requested UTC instant and the following IST calendar day at 19:00 UTC.

| Frozen instant (UTC) | Indian time | Pytest passed | Failed |
|---|---|---:|---:|
| 4 Dec 2026, 10:00 | 4 Dec, 15:30 | 877 | 0 |
| 4 Dec 2026, 18:45 | 5 Dec, 00:15 | 877 | 0 |
| 4 Dec 2026, 23:59 | 5 Dec, 05:29 | 877 | 0 |
| 5 Dec 2026, 00:30 | 5 Dec, 06:00 | 877 | 0 |

Each frozen run reported 23 warnings, including pytest’s warning about the clock module having been imported before assertion rewriting.

After the fix, the verifier at the original 19:00 UTC failure instant passed **120 checks**, with one historical GMP warning and zero failures. Both of its pytest runs passed all 877 tests. Normal-environment local CI also passed 877 tests, 120 verifier checks, the isolated daily job and all seven extra checks.
