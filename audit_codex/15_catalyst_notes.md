# Catalyst notification dispatch and OPI-18

**OPI-18 / D-184 — ACCEPTED, 5 December 2026.** The owner accepts no expiry for the scoped dispatch token rotated on 4 December. The legacy function’s token was cleared the same day. The owner reports verified permissions for the replacement. Antigravity’s earlier inspection covers the superseded credential and dispatch history. [Antigravity inspection](../phases/Phase%2035/antigravity_report.md) · [Defect ledger](../DEFECTS.md)

## Finding and corrective action

The previous credential was a GitHub CLI OAuth token with `repo`, `workflow`, `read:org` and `gist` scopes and administrative access across the owner’s repositories. Antigravity recorded the admin permission on OPI and visibility of all 11 owner repositories.

The replacement fine-grained PAT is limited to the single public repository `soul991/OPI`, with Actions read/write and Metadata read-only. The verified grant provides no access to Secrets, Contents or other repositories. Rotate immediately on any suspected leak. Review every 6 months, next on **5 June 2027**. The dead-token detector is `watchdog.yml`, which checks the age of the last matching notification dispatch using an independent workflow credential. [Dispatch endpoint](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event) · [Operator procedure](../catalyst/ENV_SETUP.md)

## Live deployment and job history

Project-Rainfall runs in Catalyst **Development** on the free tier. Production is undeployed. All three OPI schedules submit to `opipool`, which invokes the Python 3.11 Job function `opi_job_trigger`. The legacy Cron function `opi_trigger` is unused. The separate Python 3.12 `ingestion_cron`, created 16 November 2026, has no role in OPI dispatch. [Job configuration](../catalyst/opi_job_trigger/catalyst-config.json) · [Observed deployment](../phases/Phase%2035/antigravity_report.md)

Antigravity matched **38 of 38** scheduled jobs from 27 November through the 11:45 IST slot on 4 December 2026 with successful GitHub workflow runs of the expected stage. It found zero missed or extra runs. The rolling application log retained 35 of those jobs, all with HTTP 204 on the first dispatch attempt. The handler sends the requested stage and dry-run flag to `notify.yml` on `main`; even a dry-run input creates an Actions run. [Handler](../catalyst/opi_job_trigger/main.py) · [Workflow](../.github/workflows/notify.yml) · [Reconciliation](../phases/Phase%2035/antigravity_report.md)

The handler reads `GITHUB_DISPATCH_TOKEN` and retains a legacy `GITHUB_PAT` fallback. It recognizes HTTP 204 as success. The current dispatch API also describes HTTP 200 with a run ID. If the handler retries after a different response, check the Actions runs for that stage and timestamp before repeating a dispatch. [Handler](../catalyst/opi_job_trigger/main.py) · [Dispatch response codes](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event)
