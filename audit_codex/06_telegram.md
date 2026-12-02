# Telegram · PARTIALLY

Catalyst cron/job functions dispatch notify.yml. Valid stages are announce, close-day preview and listing. IST windows are 08:30–09:30 and 19:30–20:30 for announcements, 11:40–12:15 for previews, and 10:00–11:39 and 16:00–17:00 for listings. Explicit stage overrides the clock. GitHub dispatch authentication uses the configured dispatch token. Both copies of main.py are byte-identical. Production trigger permissions reside in Catalyst. Dispatch failure can send an emergency Telegram fallback. GitHub Actions supplies bot and chat secrets. notify.yml has workflow_dispatch only, contents/write and issues/write. It stages alerts, previews and evidence, rebases and retries push. daily.yml shares its concurrency group. Multiple pending runs can still be displaced.

Announcements describe issue terms. Previews disclose absent inputs and non-actionable estimates, while listing messages show raw GMP, model and preview errors and lot returns. No Telegram parse_mode is set. Raw special characters are literal. Mock evidence checks found the following.

HTTPError 429 on Telegram send (attempt 1/3): {"parameters":{"retry_after":3}}
Mock listing sends with no evidence: 2 later sequential rerun: 0 ledger rows: 2 message claimed verified: True
Mock 429 then successful split: True wait [3.0] chunk lengths [4096, 4096, 1920] plain text True special chars preserved True timeouts [10, 10, 10]

The duplicate key is normalized company, close date and alert type. A failed send does not record success. A crash or partial multi-chunk send can be duplicated on retry. Wrong credentials are handled as a permanent HTTP error. Missing credentials raise a named exception. Tests cover sanitization, retry and hard splits.

The ledger records 12 announcements, one Foodlink preview and zero listings. All 13 completed forward IPOs listed before the earliest ledger entry (19 November), outside the two-day listing lookback at that point. Foodlink lists 3 December, after the audit. Thus no recorded eligible missed listing can be attributed solely to an absent alert. Announcements may precede prediction capture. Integris appears twice with changed close and listing dates. No duplicate composite alert key was observed.

## Ledger and dispatch history
- 2026-11-19 08:21:04 IST Mahanadi Coalfields 2026-11-27 announce prediction False master False
- 2026-11-19 08:21:04 IST Crystal Crop Protection 2026-11-26 announce prediction False master False
- 2026-11-20 20:30:56 IST Integris Medtech 2026-12-04 announce prediction False master False
- 2026-11-20 20:30:56 IST Foodlink F&B Holdings (India) 2026-12-03 announce prediction True master False
- 2026-11-22 20:01:25 IST Monomark Engineering (India) 2026-12-09 announce prediction False master False
- 2026-11-23 09:01:24 IST Matangi Rubber 2026-12-08 announce prediction False master False
- 2026-11-27 09:01:34 IST Swara Baby Products 2026-12-09 announce prediction False master False
- 2026-11-29 09:02:59 IST Integris Medtech 2026-12-11 announce prediction False master False
- 2026-11-30 09:01:43 IST Encube Ethicals 2026-12-10 announce prediction False master False
- 2026-11-30 11:46:52 IST Foodlink F&B Holdings (India) 2026-12-03 preview prediction True master False
- 2026-11-30 20:01:47 IST Tmc Transformers (India)  announce prediction False master False
- 2026-12-01 09:01:52 IST Travelstack Tech 2026-12-11 announce prediction False master False
- 2026-12-02 09:02:32 IST Gujarat Victory Forging 2026-12-14 announce prediction False master False

Commit evidence, 19 November through 2 December (UTC author dates). Each count is a changed-state commit. Idle dispatches can succeed without committing.

- 2026-11-19 announce 4, preview 0, listing 0
- 2026-11-20 announce 1, preview 0, listing 0
- 2026-11-21 announce 0, preview 0, listing 0
- 2026-11-22 announce 1, preview 0, listing 0
- 2026-11-23 announce 1, preview 0, listing 0
- 2026-11-24 announce 0, preview 0, listing 0
- 2026-11-25 announce 0, preview 0, listing 0
- 2026-11-26 announce 0, preview 0, listing 0
- 2026-11-27 announce 1, preview 0, listing 0
- 2026-11-28 announce 0, preview 0, listing 0
- 2026-11-29 announce 1, preview 0, listing 0
- 2026-11-30 announce 2, preview 1, listing 0
- 2026-12-01 announce 1, preview 0, listing 0
- 2026-12-02 announce 1, preview 0, listing 0

In Catalyst Production open Job Scheduling → execution history and the older Cron history. For each configured IST time, compare the last invocation timestamp, stage and dispatch HTTP status with GitHub Actions → notify.yml → existing run conclusion and commit. Check required reviewers in Settings → Environments → model-promotion. View secret names and last-updated times only. No invocation is required.
