# Catalyst notification dispatcher

OPI runs in **Development** in the Project-Rainfall free-tier project. Production is undeployed. Job Scheduling submits each notification job to the **opipool** function pool, which invokes **opi_job_trigger**, a Python 3.11 Job function. The handler dispatches `notify.yml` on `main` in `soul991/OPI`. [Job handler](opi_job_trigger/main.py) · [Operational audit](../audit_codex/15_catalyst_notes.md)

| Schedule | Stage | Time in Asia/Kolkata | Cron expression |
|---|---|---|---|
| `opi_cron_announce` | `announce` | 09:00 and 20:00 daily | `0 9,20 * * *` |
| `opi_cron_preview` | `preview` | 11:45 daily | `45 11 * * *` |
| `opi_cron_listing` | `listing` | 11:30 and 16:30 daily | `30 11,16 * * *` |

Each schedule supplies its stage and `dry_run` set to `"false"`. The schedules have zero job retries. The handler itself makes up to three dispatch attempts before using its Telegram fallback.

The legacy Cron function `opi_trigger` is unused. Its dispatch token was cleared on 4 December 2026. The separate `ingestion_cron` is a Python 3.12 Cron function created on 16 November 2026. It is unrelated to OPI dispatch. All three OPI schedules target the Job function.

## Environment variables

Configure these values under **Development → Functions → opi_job_trigger → Configuration → Environment Variables**. Keep secret values out of source control, logs and rotation records.

| Variable | Purpose |
|---|---|
| `GITHUB_DISPATCH_TOKEN` | Fine-grained GitHub personal access token (PAT). Select only the repository `soul991/OPI`. Grant **Actions read/write** and **Metadata read-only**. Leave other permissions unset. Select **No expiry** by owner decision. |
| `TELEGRAM_BOT_TOKEN` | Bot credential for the emergency dispatch-failure notification. |
| `TELEGRAM_CHAT_ID` | Destination for the emergency notification. |

## Review and incident rotation

The token was rotated on 4 December 2026. On 5 December the owner accepted the risk of no expiry for this single public repository. The verified grant permits Actions read/write and Metadata read-only. It grants no access to Secrets, Contents or other repositories.

Review every 6 months. The next review is **5 June 2027**. Check the repository selection, permissions, continued need and recent dispatch history. Record the review date and findings without recording the credential value.

**Rotate immediately on any suspected leak.** Revoke the suspect token at once. Create a replacement fine-grained PAT for the same repository with the permissions above and no expiry. Save it as `GITHUB_DISPATCH_TOKEN` on the Development Job function. Keep the legacy function’s token empty. Match the next scheduled job’s stage and time to its GitHub Actions run, then record both IDs. [GitHub token management](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens) · [Job and grant audit](../audit_codex/15_catalyst_notes.md)

**Dead-token detector.** `watchdog.yml` uses its own workflow credential to check for a recent `notify.yml` dispatch on `main` by `soul991`. On its daily run it raises an alert if no matching run has been created in 36 hours or it cannot read the run history. An owner-initiated manual dispatch also resets this clock. Check the Catalyst job log against the matching Actions run to diagnose an alert. [Watchdog workflow](../.github/workflows/watchdog.yml)
