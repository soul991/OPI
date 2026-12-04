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
| `GITHUB_DISPATCH_TOKEN` | Fine-grained GitHub personal access token (PAT). Select only the repository `soul991/OPI`. Grant **Actions read/write** and **Metadata read-only**. Leave other permissions unset. Set a **one-year expiry**. |
| `TELEGRAM_BOT_TOKEN` | Bot credential for the emergency dispatch-failure notification. |
| `TELEGRAM_CHAT_ID` | Destination for the emergency notification. |

## Rotate the dispatch token

The dispatch token was rotated on **4 December 2026**. The next rotation is due **by 4 November 2027**, 30 days before its one-year expiry.

1. In GitHub personal settings, create a fine-grained PAT with resource owner `soul991`. Choose **Only select repositories → OPI**, apply the two repository permissions above and set the expiry one year from issuance. [GitHub token creation guide](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens#creating-a-fine-grained-personal-access-token)
2. Replace `GITHUB_DISPATCH_TOKEN` on the Development Job function `opi_job_trigger` through the Catalyst Console and save. Keep the legacy function’s dispatch credential empty.
3. Check the next scheduled job in `opipool`. Match the handler’s HTTP 204, stage and timestamp to the corresponding successful `notify.yml` run on `main`.
4. Revoke the superseded credential on GitHub. Record the replacement’s repository selection, permissions, expiry, rotation date, matched job/run IDs and retirement of the prior credential. Omit credential values. Set the next rotation date 30 days before expiry.
5. Antigravity checks the replacement grant and records dated confirmation in the audit. That confirmation closes OPI-18. [Finding and closure record](../audit_codex/15_catalyst_notes.md)
