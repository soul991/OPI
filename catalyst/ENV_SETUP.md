# Catalyst notification dispatcher

OPI runs in **Development** in the Project-Rainfall free-tier project. Production is undeployed. Job Scheduling submits each notification job to the **opipool** function pool, which invokes **opi_job_trigger**, a Python 3.11 Job function. The handler dispatches `notify.yml` on `main` in `soul991/OPI`. [Job handler](opi_job_trigger/main.py) · [Operational audit](../audit_codex/15_catalyst_notes.md)

| Schedule | Stage | Time in Asia/Kolkata | Cron expression |
|---|---|---|---|
| `opi_cron_announce` | `announce` | 09:00 and 20:00 daily | `0 9,20 * * *` |
| `opi_cron_preview` | `preview` | 11:45 daily | `45 11 * * *` |
| `opi_cron_listing` | `listing` | 11:30 and 16:30 daily | `30 11,16 * * *` |

Each schedule supplies its stage and `dry_run` set to `"false"`. The schedules have zero job retries. The handler itself makes up to three dispatch attempts before opening a GitHub incident issue.

The legacy Cron function `opi_trigger` is unused. Its dispatch token was cleared on 4 December 2026. The separate `ingestion_cron` is a Python 3.12 Cron function created on 16 November 2026. It is unrelated to OPI dispatch. All three OPI schedules target the Job function.

## Environment variables

Configure these values under **Development → Functions → opi_job_trigger → Configuration → Environment Variables**. Keep secret values out of source control, logs and rotation records.

| Variable | Purpose |
|---|---|
| `GITHUB_DISPATCH_TOKEN` | Fine-grained GitHub personal access token (PAT). Select only the repository `soul991/OPI`. Grant **Actions read/write** and **Metadata read-only**. Leave other permissions unset. Select **No expiry** by owner decision. |
| `OPI_INCIDENT_ISSUES_TOKEN` | Separate credential scoped to Issues read/write for soul991/OPI. Used when dispatch fails. |

## Review and incident rotation

The token was rotated on 4 December 2026. On 5 December the owner accepted the risk of no expiry for this single public repository. The verified grant permits Actions read/write and Metadata read-only. It grants no access to Secrets, Contents or other repositories.

Review every 6 months. The next review is **5 June 2027**. Check the repository selection, permissions, continued need and recent dispatch history. Record the review date and findings without recording the credential value.

**Rotate immediately on any suspected leak.** Revoke the suspect token at once. Create a replacement fine-grained PAT for the same repository with the permissions above and no expiry. Save it as `GITHUB_DISPATCH_TOKEN` on the Development Job function. Keep the legacy function’s token empty. Match the next scheduled job’s stage and time to its GitHub Actions run, then record both IDs. [GitHub token management](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens) · [Job and grant audit](../audit_codex/15_catalyst_notes.md)

**Dead-token detector.** `watchdog.yml` uses its own workflow credential to check for a recent `notify.yml` dispatch on `main` by `soul991`. On its daily run it raises an alert if no matching run has been created in 36 hours or it cannot read the run history. An owner-initiated manual dispatch also resets this clock. Check the Catalyst job log against the matching Actions run to diagnose an alert. [Watchdog workflow](../.github/workflows/watchdog.yml)


## Telegram cutover

Keep the routing variable unset during enrollment. In Telegram, the owner starts a private chat with each bot. Set the corresponding token and authorized private chat ID in repository Actions secrets.

| Stage | Bot username | Display | Secret pair |
|---|---|---|---|
| announce | @OPIDeclarationBot | OPI Announcement | OPI_DECLARATION_TOKEN, OPI_DECLARATION_CHAT_ID |
| preview | @OPIReviewBot | OPI Preview | OPI_REVIEW_TOKEN, OPI_REVIEW_CHAT_ID |
| listing | @OPIVerdictBot | OPI Result | OPI_VERDICT_TOKEN, OPI_VERDICT_CHAT_ID |

After review and deployment, select the notification workflow on main with preflight_only enabled. This checks all identities and private destinations without sending or updating the delivery ledger. Verify the issue subscription and email delivery address in the owner's GitHub notification settings. Enable repository Issues notifications and email for failed Actions runs. Confirm receipt of a controlled incident with separate approval. Catalyst issue creation also requires GitHub availability. Daily records unscored closing reminders as issues.

After successful preflight and cutover approval, set repository variable OPI_TELEGRAM_ROUTING to separate between scheduled runs. Keep the existing schedules and claim ledgers. Verify one naturally eligible announcement, preview and result in their respective chats against persisted claims. If a send or state push is uncertain, reconcile the chat and claims before any fresh dispatch. Live workflow reruns are blocked. To roll back before retirement, restore legacy routing between runs and retain the same claims. Once the owner confirms all three deliveries and operational email, remove the obsolete Master secrets from GitHub and Catalyst. Revoke the old bot only after separate owner approval. Subsequent rollback to Master would require valid legacy credentials.

## Watched-issue email

Catalyst opens dispatch incidents as the repository owner. The Catalyst incident email workflow adds one fixed comment as `github-actions[bot]` when an owner-authored issue matches the dispatcher's stage, dated IST slot and failure message. With watched issue comments delivered by email, the owner should receive a comment notification even when email for their own updates is disabled. Check the issue timeline for the bot comment when diagnosing delivery. GitHub controls email delivery. Reopening an issue does not trigger the bridge.
