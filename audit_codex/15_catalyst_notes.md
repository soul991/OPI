# Catalyst notification dispatch and OPI-18

**Disposition on 4 December 2026 — fixed pending Antigravity confirmation.** The Phase 35B instructions record that the dispatch token was rotated and the unused function’s token cleared on 4 December. Antigravity’s published inspection predates the rotation. Mark OPI-18 **FIXED** once Antigravity confirms the replacement’s actual repository selection, permissions and expiry. A successful dispatch by itself cannot establish the breadth of its grant. [Antigravity inspection, sections 2.1–2.3](../phases/Phase%2035/antigravity_report.md) · [Rotation procedure](../catalyst/ENV_SETUP.md)

## Finding and corrective action

The previous credential was a GitHub CLI OAuth token with `repo`, `workflow`, `read:org` and `gist` scopes and administrative access across the owner’s repositories. Antigravity recorded the admin permission on OPI and visibility of all 11 owner repositories.

The replacement must be a one-year fine-grained PAT restricted to `soul991/OPI`, with Actions read/write and Metadata read-only. The next rotation is due by **4 November 2027**. Record Antigravity’s dated confirmation beside D-184 with the repository, grants and expiry. Omit credential values. [Dispatch endpoint](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event) · [Defect ledger](../DEFECTS.md)

## Live deployment and job history

Project-Rainfall runs in Catalyst **Development** on the free tier. Production is undeployed. All three OPI schedules submit to `opipool`, which invokes the Python 3.11 Job function `opi_job_trigger`. The legacy Cron function `opi_trigger` is unused. The separate Python 3.12 `ingestion_cron`, created 16 November 2026, has no role in OPI dispatch. [Job configuration](../catalyst/opi_job_trigger/catalyst-config.json) · [Observed deployment](../phases/Phase%2035/antigravity_report.md)

Antigravity matched **38 of 38** scheduled jobs from 27 November through the 11:45 IST slot on 4 December 2026 with successful GitHub workflow runs of the expected stage. It found zero missed or extra runs. The rolling application log retained 35 of those jobs, all with HTTP 204 on the first dispatch attempt. The handler sends the requested stage and dry-run flag to `notify.yml` on `main`; even a dry-run input creates an Actions run. [Handler](../catalyst/opi_job_trigger/main.py) · [Workflow](../.github/workflows/notify.yml) · [Reconciliation](../phases/Phase%2035/antigravity_report.md)

The handler reads `GITHUB_DISPATCH_TOKEN` and retains a legacy `GITHUB_PAT` fallback. It recognizes HTTP 204 as success. The current dispatch API also describes HTTP 200 with a run ID. If the handler retries after a different response, check the Actions runs for that stage and timestamp before repeating a dispatch. [Handler](../catalyst/opi_job_trigger/main.py) · [Dispatch response codes](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event)
