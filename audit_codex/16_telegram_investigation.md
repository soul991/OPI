# Telegram alert discrepancy investigation

**Snapshot:** `origin/main` at `1c2bf30fb309fa7e4e62d2a5f7bbed2e85055664`, 3 December 2026. Of 17 ledger entries, 15 are announcements, two are previews, and zero are listings. **Both previews have the correct same-run preview record.** At send time, none of the 15 announcements had a matching FORWARD record. The previously reported “15 of 17 without a forecast” was a snapshot-level join to the wrong file for both stages. The two matches in that earlier count were Foodlink alerts joined to a single forecast written later.

| Finding | Verdict | Evidence |
|---|---|---|
| Announcements without a forecast, including InCred | BY DESIGN | Discovery and a close date qualify an announcement. The final scoring gate runs separately after bidding closes. |
| Preview backing records | BY DESIGN | Foodlink and Matangi each have a preview row with the same issuer, close date, listing date, run ID and recorded second as the alert. |
| Missing final forecasts for Mahanadi and Crystal | DATA ISSUE | Both passed their listing dates without a FORWARD row. The daily runner explicitly recorded missed coverage following validation rejections. |
| Foodlink listing alert absent | BY DESIGN | The listing run logged an unverified outcome and retained pending evidence. |
| Integris announced twice in November | BUG | The old delivery key included close date. The second schedule had a different close date. Both sends predate PR #50. |
| Queued dispatch can reuse an old delivery-state snapshot | BUG | Two serialized, mocked runners produced two sends even after the first published its claim. An explicit branch-ref control produced one. No ledger evidence attributes the November pair to this queue condition. |

## What qualifies for each stage

Catalyst has a job trigger and a legacy cron trigger with identical Python dispatch logic. It selects an explicit stage or uses the IST clock and dispatches `notify.yml` on `main` with `stage` and `dry_run`. The default windows are 08:30–09:30 and 19:30–20:30 for announce, 11:40–12:15 for preview, and 10:00–11:39 and 16:00–17:00 for listing. The workflow runs the selected stage via `opi.notify_run`. Transport in `opi/notify.py` handles dry runs, chunking, retries and Telegram responses. Workflow-failure and Catalyst-fallback notifications are operational messages outside the three issuer stages. [Job trigger](../catalyst/opi_job_trigger/main.py) · [Cron trigger](../catalyst/opi_trigger/main.py) · [Workflow](../.github/workflows/notify.yml) · [Dispatcher](../opi/notify_run.py) · [Transport](../opi/notify.py)

| Stage | Source and durable record | Preconditions and timing |
|---|---|---|
| Announce | A candidate from `discover_ipos()` supplies the issue schedule. `alerts_sent.csv` records successful delivery. | Requires a nonempty company and close date, UPCOMING or BIDDING_OPEN status, and a non-SME type (missing type defaults to Mainboard). Listing date and structure details may be unknown. The master and existing prediction log can help discovery classify candidates or fill dates. Membership in the master, a preview and a FORWARD score are all optional. |
| Preview | A newly computed close-day preview is written to `preview_log.csv` after successful non-dry-run delivery, then to the alert ledger. | Requires a named non-SME candidate closing on the as-of date, with BIDDING_OPEN or UPCOMING status. The runner evaluates the inputs available then. It may send a disclosed incomplete preview with empty score fields. The FORWARD log can supply an aggregate cohort count for message context. An issuer-specific FORWARD row is unnecessary. |
| Listing | A FORWARD row in `prediction_log.csv` plus a verified actuals manifest and its matching snapshot. A prior preview is optional comparison context. | The listing date must fall from today minus two calendar days through today, inclusive. If the recorded gain is missing, the runner attempts outcome recording. A remaining missing outcome, invalid issue price or lot size, or failed evidence verification suppresses delivery. Verification checks issuer, listing date, allowed status, snapshot hash and positive opening price. The alert gain comes from that opening price and issue price. The stage filters on FORWARD status; the separate forward-logging gate checks forecast timing. |

Successful non-dry-run sends also append an alert ledger row for the corresponding stage. The master is a historical dataset and a discovery lookup. The README’s “Pre-close / Unlogged” refers to exclusion from the **final FORWARD log**; delivered noon previews have their own CSV. Final daily scoring requires an eligible closed, unlisted candidate and timing, source and feature checks. [Announcement](../opi/stage_announce.py) · [Discovery](../opi/discover.py) · [Preview](../opi/stage_preview.py) · [Listing](../opi/stage_listing.py) · [Manifest validation](../scripts/promote_forward_rows.py) · [Daily scoring](../opi/run_daily.py) · [README](../README.md) · [Runbook](../docs/RUNBOOK.md)

## All 17 alerts

Times are IST in 2026. CSV row numbers count the header as row 1. For each ledger entry I located its introducing commit by message digest, verified that the row was absent from its first parent, and read the logs at that commit and at the investigation tip. Matching used normalized issuer and listing date when available, plus close date and run ID for previews. The project’s master lookup returned no matching issuer for any of the 17 rows at either check. A dash in the pre-listing column means no numeric forecast in the checked files. “Before listing” uses the recorded listing date in India. Run IDs identify the workflow’s own delivery records; chat receipts and live run logs were outside this investigation. [Alert ledger](../predictions/alerts_sent.csv) · [Preview log](../predictions/preview_log.csv) · [FORWARD log](../predictions/prediction_log.csv)

| Ledger row | Company | Stage | Sent (IST) | Introducing commit | Preview / FORWARD row at send | Pre-listing forecast through snapshot |
|---:|---|---|---|---|---|---|
| 2 | Mahanadi Coalfields | announce | 2026-11-19 08:21:04 | `c77db43` | None; discovery-backed | — |
| 3 | Crystal Crop Protection | announce | 2026-11-19 08:21:04 | `c77db43` | None; discovery-backed | — |
| 4 | Integris Medtech | announce | 2026-11-20 20:30:56 | `97307f8` | None; discovery-backed | — |
| 5 | Foodlink F&B Holdings (India) | announce | 2026-11-20 20:30:56 | `97307f8` | None; discovery-backed | Yes, later FORWARD 21. Later preview 2 was unscored. |
| 6 | Monomark Engineering (India) | announce | 2026-11-22 20:01:25 | `f4844b4` | None; discovery-backed | — |
| 7 | Matangi Rubber | announce | 2026-11-23 09:01:24 | `ff195a6` | None; discovery-backed | Yes, later preview 3 only. |
| 8 | Swara Baby Products | announce | 2026-11-27 09:01:34 | `36781d9` | None; discovery-backed | — |
| 9 | Integris Medtech | announce | 2026-11-29 09:02:59 | `e83d489` | None; discovery-backed | — |
| 10 | Encube Ethicals | announce | 2026-11-30 09:01:43 | `6f0f648` | None; discovery-backed | — |
| 11 | Foodlink F&B Holdings (India) | preview | 2026-11-30 11:46:52 | `58fd4f9` | Preview 2, no numeric estimate; no FORWARD | Yes, later FORWARD 21. |
| 12 | Tmc Transformers (India) | announce | 2026-11-30 20:01:47 | `21e52b4` | None; discovery-backed | — |
| 13 | Travelstack Tech | announce | 2026-12-01 09:01:52 | `27df873` | None; discovery-backed | — |
| 14 | Gujarat Victory Forging | announce | 2026-12-02 09:02:32 | `9bb4e6d` | None; discovery-backed | — |
| 15 | Mehta Hitech Industries | announce | 2026-12-02 20:01:48 | `572ebed` | None; discovery-backed | — |
| 16 | Milestone Gears | announce | 2026-12-03 09:01:52 | `3b60434` | None; discovery-backed | — |
| 17 | Matangi Rubber | preview | 2026-12-03 11:46:49 | `0c0b6b4` | Preview 3, +17.5%; no FORWARD | Yes, preview 3 only. |
| 18 | InCred Holdings | announce | 2026-12-03 20:01:56 | `1c2bf30` | None; discovery-backed | — |

**Foodlink.** Preview row 2 was written at 11:46:52 on 30 November in run `46364998994`. Its recorded basis was insufficient data, with `NO SUGGESTION` and a blank gain. FORWARD row 21 was written that evening at 20:47:09 IST, with a predicted gain of 2.54%, before the 3 December listing. It could not have backed either earlier alert. On 3 December at 16:31:59, run-log row 1627 recorded `SKIPPED_UNVERIFIED_OUTCOME`. Commit `788632a` added pending evidence. None of the 17 messages was a listing alert. [Run log](../predictions/run_log.csv)

**Matangi.** Preview row 3 was written at 11:46:49 on 3 December in run `47048597780`, before the scheduled 8 December listing. It contains a numeric preview of 17.5%. The same-day daily run still classified bidding as open at 13:22 IST. Its missing final FORWARD row at the snapshot does not invalidate the preview.

**Mahanadi and Crystal.** These are genuine forward-coverage gaps in a different subsystem. The daily run log records invalid GMP timestamps at rows 1462 (Mahanadi) and 1439 (Crystal). Rows 1522 and 1502, respectively, explicitly record listing without a forward prediction. The alert-stage comparison alone could neither detect the cause nor establish a missed forecast. [Run log](../predictions/run_log.csv)

**InCred.** Ledger row 18 and its persisted issuer/stage claim entered Git together in `1c2bf30`. The claim is timestamped 20:01:55 IST and the ledger entry 20:01:56 IST on 3 December. It records a close date of 11 December and a blank listing date. Those fields permit a first-look announcement. Bidding had yet to close, and the daily forward runner also requires a known future listing date. No preview, FORWARD or master row was necessary for this send. The precise discovery status (UPCOMING versus BIDDING_OPEN) was not saved in the ledger.

## Integris Medtech delivery history

| Ledger row | Sent (IST) | Close | Listing | Type / stage | Message digest | Introducing commit | Notify workflow run |
|---:|---|---|---|---|---|---|---|
| 4 | 20 Nov 2026 20:30:56 | 1 Dec | 4 Dec | announce / announce | `eedfbbfbaa982e8b` | [97307f8](https://github.com/soul991/OPI/commit/97307f8cdfabf9c86989e37fe3ee66751a0089f7) | [44758794477](https://github.com/soul991/OPI/actions/runs/44758794477) |
| 9 | 29 Nov 2026 09:02:59 | 8 Dec | 11 Dec | announce / announce | `ff5fc216b0fa8bb0` | [e83d489](https://github.com/soul991/OPI/commit/e83d4891270335c704b5157ff875191e81c1de00) | [46220625880](https://github.com/soul991/OPI/actions/runs/46220625880) |

Both introducing commits carry the notify workflow’s announce-stage commit message. Their historical workflow maps `github.run_id` to `GITHUB_RUN_ID`, which the sender records in the ledger. Both commits are ancestors of the PR #50 merge at **3 December 2026 12:45:57 IST**. The second send preceded that fix. The November sender keyed delivery on normalized issuer, close date and alert type. Moving the close date from 1 to 8 December changed the key. [Historical sender](https://github.com/soul991/OPI/blob/e83d489/opi/stage_announce.py) · [Historical key](https://github.com/soul991/OPI/blob/e83d489/opi/alert_state.py) · [PR #50](https://github.com/soul991/OPI/pull/50)

## Mock replay and proposed fix

Python 3.11.18 used the hash-installed project lockfile. Transport was replaced with a mock. Temporary local ledgers and Git repositories kept the replay separate from repository data. The 57 existing announcement, preview, listing, delivery-state and dispatcher tests passed.

| Replay with the two actual close/listing date pairs | Mock transport result |
|---|---|
| November code from `e83d489`, same delivery ledger across both runs | Two sends |
| Current code, same delivery ledger across both runs | One send |
| Only the second run, seeded with the actual 20 November ledger and no claim files | November code sent once more. Current code sent zero times. |
| Current code, two queued events sharing a pre-send SHA, first runner has already published to main | Two sends. The new regression fails with expected 1, actual 2. |
| Same queue regression with an explicit branch ref substituted in memory | One send |

**Historical scenario:** PR #50 prevents a schedule revision from resending the alert whenever the runner has current delivery state. After the older date-specific fast check, `claim_alert` consults the ledger across close dates and exclusively creates a claim for the normalized issuer and stage. This also protects historical rows written before claim files existed. [Delivery state](../opi/alert_state.py)

**Remaining bug:** The shared workflow concurrency group serializes jobs. However, both dispatch events can capture the same SHA before the first runner publishes. Without an explicit checkout ref, the pinned checkout action uses the event SHA. The second runner can therefore start later with a ledger that predates the first send. Notify updates from main only in the push step, after transport. The queue regression models this interleaving with separate local checkouts. It establishes a reproducible risk; the November ledger shows a different, date-key cause. [Notify workflow](../.github/workflows/notify.yml) · [Pinned checkout ref selection](https://github.com/actions/checkout/blob/11bd71901bbe5b1630ceea73d27597364c9af683/src/input-helper.ts#L54-L72)

**Smallest proposed change:** Add `ref: ${{ github.ref }}` under the existing notify checkout step’s `with` block. For Catalyst’s main-branch dispatch, this resolves the current branch after the queued runner acquires the writer group, before any send. The queue regression passed with that input substituted in memory. No workflow change was applied. An interrupted runner that never publishes a claim still requires the runbook’s reconciliation procedure. The separate draft contains only the failing regression test, with the proposal in its description. [Draft PR #53](https://github.com/soul991/OPI/pull/53)
