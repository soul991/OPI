# Phase 35 Antigravity Ops Report

- **Timestamp:** `2026-12-04 IST`
- **Repository:** `soul991/OPI` (`public`)
- **Base Branch Audited:** `phase-35` (`b945a6c8e9792671e57e0e407d2983c24c5a781a`, relative to `origin/main` `67e25218e480351267b6a7d4284f17d844b83ac2`)
- **Target PR:** `#54` (`phase-35` -> `main`, `OPEN`, `CLEAN` / `MERGEABLE`)
- **Scope:** Pre-merge operational verification, GitHub settings audit and `monthly_retrain.yml` disablement, Catalyst CLI/API and live Console verification (`Project-Rainfall` Job Scheduling history + DevOps logs + 7-day `notify.yml` alignment), and post-merge branch cleanup plan.

---

## Part 0 — Re-verify Previous Work

### 0.1 Last 10 Workflow Runs (`daily.yml`, `notify.yml`, `watchdog.yml`)

All `30` inspected runs (`10` per workflow) finished with `status: completed` and `conclusion: success`. Job/step inspection confirmed **0 failed, cancelled, timed_out, or action_required jobs or steps** (only expected conditional skips: `Check Forced Failure Flag` and `Alert on Failure` on `daily.yml` and `notify.yml`; `Alert on Failure` on `watchdog.yml`).

*(Context outside the last 10 runs: `watchdog.yml`'s most recent prior failure was run `44930864426` on `2026-11-21T17:35:16Z`.)*

#### `daily.yml` — Workflow ID `386343442` (`Daily Forward Test & Verification`)

| # | Run ID | Event | Status / Conclusion | Head SHA | Created UTC | Updated UTC |
|---:|---|---|---|---|---|---|
| 1 | `47299416844` | `schedule` | `completed` / `success` | `e12a25c2bd24f89de5c97e57186b5073462590fb` | `2026-12-04T08:39:15Z` | `2026-12-04T08:49:30Z` |
| 2 | `47060681874` | `schedule` | `completed` / `success` | `a12f2bf8a4d4902eab363698cb061d8d865ce9f7` | `2026-12-03T07:46:18Z` | `2026-12-03T07:52:17Z` |
| 3 | `46799099563` | `schedule` | `completed` / `success` | `1b810ffb5428f4f60d34367dc3763de24b79a098` | `2026-12-02T02:58:38Z` | `2026-12-02T03:02:26Z` |
| 4 | `46495525881` | `schedule` | `completed` / `success` | `1e19ca4d8ffb50101aadcdbfc827984da9e60fa3` | `2026-11-30T19:28:05Z` | `2026-11-30T19:30:40Z` |
| 5 | `46447583679` | `workflow_dispatch` | `completed` / `success` | `466b1dacb8d47b37a0d498f7355c5412967a5f8b` | `2026-11-30T15:12:19Z` | `2026-11-30T15:17:24Z` |
| 6 | `46443777492` | `workflow_dispatch` | `completed` / `success` | `8be90e35a43d19b9920d9e698d5aa9331f3a7150` | `2026-11-30T14:52:19Z` | `2026-11-30T14:56:06Z` |
| 7 | `46279797107` | `schedule` | `completed` / `success` | `e83d4891270335c704b5157ff875191e81c1de00` | `2026-11-29T15:41:11Z` | `2026-11-29T15:43:50Z` |
| 8 | `46161054476` | `schedule` | `completed` / `success` | `9a988425332dff8eb83685b56a35878ee02aab57` | `2026-11-28T15:40:00Z` | `2026-11-28T15:43:48Z` |
| 9 | `46036700065` | `schedule` | `completed` / `success` | `36781d9339d1bc533db6bc93049ecf61facf6f8c` | `2026-11-27T16:48:31Z` | `2026-11-27T16:51:27Z` |
| 10 | `45864375160` | `schedule` | `completed` / `success` | `3d0d2a6df140058034f7688ab5e6cf901d6fcfc5` | `2026-11-26T17:03:28Z` | `2026-11-26T17:07:30Z` |

#### `notify.yml` — Workflow ID `417969648` (`OPI Telegram Alert Notification Runner`)

| # | Run ID | Event | Status / Conclusion | Head SHA | Created UTC | Updated UTC |
|---:|---|---|---|---|---|---|
| 1 | `47279852689` | `workflow_dispatch` | `completed` / `success` | `cf4486a70ceb5b600582ff2f0acfab9279b89e9b` | `2026-12-04T06:15:02Z` | `2026-12-04T06:17:18Z` |
| 2 | `47277939965` | `workflow_dispatch` | `completed` / `success` | `1ee20ea05df7b5f5fc3ded51bd519f961221621a` | `2026-12-04T06:00:03Z` | `2026-12-04T06:02:09Z` |
| 3 | `47259635301` | `workflow_dispatch` | `completed` / `success` | `1c2bf30fb309fa7e4e62d2a5f7bbed2e85055664` | `2026-12-04T03:30:03Z` | `2026-12-04T03:32:48Z` |
| 4 | `47127363666` | `workflow_dispatch` | `completed` / `success` | `788632aec7c8e1a29cb2786f46f2c16fffa80bf9` | `2026-12-03T14:30:03Z` | `2026-12-03T14:32:02Z` |
| 5 | `47091608052` | `workflow_dispatch` | `completed` / `success` | `88415c8f06625dc8c42a7150f6a1caff8257e35b` | `2026-12-03T11:00:03Z` | `2026-12-03T11:02:05Z` |
| 6 | `47048597780` | `workflow_dispatch` | `completed` / `success` | `3b604345bd3e27fa76af8f8af5ecc738de1eb7b6` | `2026-12-03T06:15:03Z` | `2026-12-03T06:16:55Z` |
| 7 | `47046690803` | `workflow_dispatch` | `completed` / `success` | `3b604345bd3e27fa76af8f8af5ecc738de1eb7b6` | `2026-12-03T06:00:03Z` | `2026-12-03T06:01:52Z` |
| 8 | `47028115535` | `workflow_dispatch` | `completed` / `success` | `92663dcfd98090b70bbeacf5f76c02ef407988ad` | `2026-12-03T03:30:03Z` | `2026-12-03T03:31:59Z` |
| 9 | `46903295043` | `workflow_dispatch` | `completed` / `success` | `9bb4e6d9d8b32e3dc7e0a4870b3cc562076c0dfc` | `2026-12-02T14:30:03Z` | `2026-12-02T14:31:55Z` |
| 10 | `46866804802` | `workflow_dispatch` | `completed` / `success` | `9bb4e6d9d8b32e3dc7e0a4870b3cc562076c0dfc` | `2026-12-02T11:00:03Z` | `2026-12-02T11:01:25Z` |

#### `watchdog.yml` — Workflow ID `395285239` (`Watchdog Freshness & Provider Health`)

| # | Run ID | Event | Status / Conclusion | Head SHA | Created UTC | Updated UTC |
|---:|---|---|---|---|---|---|
| 1 | `47107676624` | `schedule` | `completed` / `success` | `788632aec7c8e1a29cb2786f46f2c16fffa80bf9` | `2026-12-03T12:38:53Z` | `2026-12-03T12:39:35Z` |
| 2 | `46837389388` | `schedule` | `completed` / `success` | `9bb4e6d9d8b32e3dc7e0a4870b3cc562076c0dfc` | `2026-12-02T08:00:25Z` | `2026-12-02T08:01:11Z` |
| 3 | `46536551641` | `schedule` | `completed` / `success` | `12c273b568703ec07b169dcb1026454e32404d74` | `2026-11-30T23:25:55Z` | `2026-11-30T23:26:51Z` |
| 4 | `46296773411` | `schedule` | `completed` / `success` | `f28c167b2018b1fda4dbf8b12b02ed18cbadd699` | `2026-11-29T18:42:41Z` | `2026-11-29T18:43:28Z` |
| 5 | `46174880843` | `schedule` | `completed` / `success` | `656b88cd4f86ec7ead6ccd71776b69c203617c04` | `2026-11-28T18:15:38Z` | `2026-11-28T18:16:27Z` |
| 6 | `46057020834` | `schedule` | `completed` / `success` | `9a988425332dff8eb83685b56a35878ee02aab57` | `2026-11-27T19:29:13Z` | `2026-11-27T19:29:54Z` |
| 7 | `45885072710` | `schedule` | `completed` / `success` | `4ff63d7d2adca4876bd2c025a6a6fe476c1a05fb` | `2026-11-26T19:37:52Z` | `2026-11-26T19:38:35Z` |
| 8 | `45690257935` | `schedule` | `completed` / `success` | `3d0d2a6df140058034f7688ab5e6cf901d6fcfc5` | `2026-11-25T19:57:33Z` | `2026-11-25T19:58:22Z` |
| 9 | `45483265696` | `schedule` | `completed` / `success` | `a1274e4afbab1ccf1530eb2cf5fba0e70a09aa07` | `2026-11-24T20:40:35Z` | `2026-11-24T20:41:24Z` |
| 10 | `45275918357` | `schedule` | `completed` / `success` | `900f654bda182080f6a93b4b875db8bf2effddcb` | `2026-11-23T22:03:41Z` | `2026-11-23T22:04:35Z` |

### 0.2 PR `#54` Check Status & Workflow Comparison

- **PR `#54` (`phase-35` -> `main`)**: Title `Phase 35: verify forward outcomes and enforce the independent cohort policy`, `state: OPEN`, `draft: false`, `mergeable: true`, `mergeStateStatus: CLEAN` (`createdAt: 2026-12-04T09:20:21Z`, `updatedAt: 2026-12-04T09:20:21Z`).
- **Pre-report Head SHA (`b945a6c8e9792671e57e0e407d2983c24c5a781a`) Verification — PASSED**:
  - **Workflow:** `Pull request verification` (`.github/workflows/ci.yml`), Workflow Run ID `47305602281` (`event: pull_request`, `status: completed`, `conclusion: success`, `created_at: 2026-12-04T09:20:27Z`, `updated_at: 2026-12-04T09:25:18Z`).
  - **Check Run:** `verify` (Check Run ID `144947680945`, `check_suite.id: 127927217791`, `status: completed`, `conclusion: success`, `started_at: 2026-12-04T09:20:31Z`, `completed_at: 2026-12-04T09:25:18Z`; all 9 steps succeeded, running `pytest -q` and `python scripts/verify_all.py`).
  - *(A separate `claude` check suite `127927106522` was `queued` with `latest_check_runs_count: 0`; legacy commit `/status` returned 0 entries.)*
- **Branch Protection Note & Re-Run Requirement:** `main` has **0** branch-protection or ruleset required checks configured in GitHub settings. Committing `phases/Phase 35/antigravity_report.md` to `phase-35` advances PR `#54`'s head SHA beyond `b945a6c8e9792671e57e0e407d2983c24c5a781a`, triggering a fresh `Pull request verification` (`ci.yml`) check that must pass before merging PR `#54`.
- **`.github/workflows/` Diff (`origin/main..origin/phase-35`)**: Both refs contain the exact same 7 workflow files (`canary.yml`, `ci.yml`, `daily.yml`, `monthly_retrain.yml`, `notify.yml`, `probe_sources.yml`, `watchdog.yml`). Five are byte-identical; `.github/workflows/daily.yml` adds `ref: ${{ github.ref }}` on checkout plus `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` env vars on `Execute Daily Forward Test Runner`, and `.github/workflows/notify.yml` adds `ref: ${{ github.ref }}` on checkout.

---

## Part 1 — GitHub Settings

### 1.1 Repository Visibility, `model-promotion` Environment & `main` Protections

- **Repository (`GET repos/soul991/OPI`)**: `id: 1416828959`, `visibility: public`, `private: false`, `default_branch: main`, `owner: {login: "soul991", id: 214130820, type: "User"}`, `allow_merge_commit: true`, `allow_squash_merge: true`, `allow_rebase_merge: true`, `has_pages: false`. Actions settings: `enabled: true`, `allowed_actions: all`, `default_workflow_permissions: read`, `can_approve_pull_request_reviews: true`, `sha_pinning_required: false`.
- **Environment `model-promotion` (`GET repos/soul991/OPI/environments/model-promotion`)**:
  - `id: 29399667967`, `can_admins_bypass: false`, `created_at: 2026-12-03T07:19:20Z`, `updated_at: 2026-12-03T08:16:21Z`.
  - **Required Reviewer:** PRESENT. Saved rule `id: 75036617` (`type: required_reviewers`, `prevent_self_review: false`, reviewer User `soul991` `id: 214130820`). Confirmed active during run `47065242603` on `2026-12-03` (`soul991` rejected with `"gate test, reject by design"`).
  - **Deployment Branch Policy:** PRESENT (`main`-only via custom branch policy). Saved rule `id: 75044924` (`type: branch_policy`), `deployment_branch_policy: {protected_branches: false, custom_branch_policies: true}`, and custom branch policy `id: 69319715` (`name: main`, `type: branch`).
- **`main` Branch Protection & Rulesets:** Unprotected (`protected: false`, `protection.enabled: false`, `branches/main/protection` HTTP `404`, `rulesets: []`, `rules/branches/main: []`). Left unchanged because `daily.yml` and `watchdog.yml` push directly to `main` via `GITHUB_TOKEN`; `model-promotion` enforces its `main`-only restriction independently via its custom branch policy (`69319715`).

### 1.2 `monthly_retrain.yml` Disablement & Promotion Guards

- **Workflow `386894251` (`Monthly Retraining & Autopilot Model Evaluation`, `.github/workflows/monthly_retrain.yml`)**:
  - **Initial state:** `active` (`updated_at: 2026-12-03T13:47:27.000+05:30`).
  - **Action taken:** Disabled via `gh api -X PUT repos/soul991/OPI/actions/workflows/386894251/disable` (`HTTP 204 No Content`).
  - **Confirmed final state:** `disabled_manually` (`updated_at: 2026-12-04T15:14:41.000+05:30`).
- **Remaining 9 Workflows (`active`):** `canary.yml` (`395285238`), `ci.yml` (`439445494`), `daily.yml` (`386343442`), `notify.yml` (`417969648`), `probe_sources.yml` (`401606155`), `watchdog.yml` (`395285239`), plus dynamic GitHub workflows (`401604415`, `399014381`, `395002852`).
- **Code & Workflow Guards (`origin/phase-35`, byte-identical to `origin/main`):**
  - `monthly-shadow-audit` job runs read-only dry-runs (`scripts/promote_forward_rows.py`, `python -m opi.retrain`, `scripts/retrain_challenger.py --no-rolling --report /tmp/monthly_challenger_comparison.md`), verifies clean `git status --porcelain`, and runs `pytest -q` + `scripts/verify_all.py`.
  - `model-promotion` job requires `needs: monthly-shadow-audit`, `if: github.event_name == 'workflow_dispatch'`, `environment: model-promotion`, `OPI_PROMOTION_APPROVED=1` for `python -m opi.retrain --execute`, `scripts/promote_forward_rows.py --apply`, and opens a PR via `gh pr create` without pushing directly to `main`.
  - `opi/retrain.py::validate_execute_environment()` rejects `GITHUB_EVENT_NAME=schedule` and missing `OPI_PROMOTION_APPROVED=1`.
  - `opi/evaluation_policy.py` (`require_verified_cohort()`) enforces **`NOT_READY (n=0 of 30)`**, blocking `--apply` and `--execute` until 30 verified forward listings exist after `2026-12-04`.

---

## Part 2 — Catalyst Audit & 7-Day Schedule Verification

### 2.1 Environment Status, Configuration & Code Parity

Inspected via `zcatalyst-cli` v1.29.1 (`Development` export job `101585000000131002` + `catalyst pull functions` + `catalyst event:generate:job`) and live Zoho Catalyst Console (`Project-Rainfall`, Project ID `101585000000013024`, Org `60093168915`, DC `in`):

- **Environment Placement (`Production` vs `Development`):**
  - **`Production` environment:** **Not yet deployed / not provisioned** (`Settings -> Project Settings -> Environments` shows `Development environment` as default and `Production environment: Not yet deployed`; Console top bar shows `Deploy to Production`). This explains why `catalyst iac:export --production -ni` failed with `HTTP 400 Invalid input value for Env Name` (`INVALID_INPUT`).
  - **Billing (`Settings -> Billing`):** `Current Plan: Free Tier (01 Dec 2026 - 31 Dec 2026)`, `Forecast: $0.124200`.
  - **Active Environment:** All live functions (`ingestion_cron` `101585000000047001`, `opi_trigger` `101585000000054001`, `opi_job_trigger` `101585000000060001`), Job Pool (`opipool` `101585000000062001`), and `SchedulingCron` schedules run in **`Development`**.
- **Effective Permissions & Function Settings (`opi_job_trigger`):**
  - Function ID `101585000000060001` (`type: Job`, `stack: Python 3.11`, `memory: 256 MB`, created `Nov 21, 2026 12:35 PM`, env vars updated `2026-11-21T07:05:18.313Z`).
  - `Functions Triggers`: `No Triggers Available - There are no triggers available for Job functions` (invoked solely via Job Scheduling `opipool`).
  - `API Gateway`: Not enabled (`DISABLED`); `Security Rules`: none (`[]`, no HTTP-triggered functions); `Profiles & Permissions`: default (`Project Owner`, `Contributor`, `Viewer`).
  - Deployed `opi_job_trigger/main.py` (`sha256` prefix `c45e4ead7b9c`, `15721` bytes) and `requirements.txt` (`8db1b22741f8`) are **byte-identical** to `catalyst/opi_job_trigger/` across `HEAD`, `origin/main`, and `origin/phase-35`. (`git diff --stat origin/main..origin/phase-35 -- catalyst/` is empty.)
- **Job Pool & Pre-defined `SchedulingCron` Rules (`Development`):**
  - **`opipool`** (ID `101585000000062001`, `type: Function`, `256 MB` max): `65` all-time successful jobs, `0` failed, `0` pending, `0` in-progress; no Application Alerts configured; no Dynamic Crons.
  - **Active Crons** (all Enabled, `cron_execution_type: pre-defined`, `cron_type: CronExpression`, `timezone: Asia/Kolkata`, `end_time: -1`, `No. of Re-tries: 0`, targeting `opi_job_trigger` in `opipool`):
    - `opi_cron_announce` (`101585000000062004`): `0 9,20 * * *` -> `announce_job` (`{"stage":"announce","dry_run":"false"}`)
    - `opi_cron_listing` (`101585000000062024`): `30 11,16 * * *` -> `listing_job` (`{"stage":"listing","dry_run":"false"}`)
    - `opi_cron_preview` (`101585000000062015`): `45 11 * * *` -> `preview_job` (`{"stage":"preview","dry_run":"false"}`)
- **Unused Legacy Function & Doc Drift:**
  - `opi_trigger` (ID `101585000000054001`, `type: cron`, `python_3_11`, `256 MB`, `Cron: []`, env vars updated `2026-11-20T14:51:07.655Z`) is unused; its deployed `main.py` (`20c340303d13`) is stale vs repo `catalyst/opi_trigger/main.py` (`c45e4ead7b9c`).
  - `catalyst/ENV_SETUP.md` still references `opi_trigger` (`Serverless -> Cron`) and `Max retries: 2 / 60s` instead of `opi_job_trigger` (`Job Scheduling`, `opipool`, `number_of_retries: 0`; internal Python dispatch logic retries twice).

### 2.2 Token Compliance Verdict (`GITHUB_DISPATCH_TOKEN`) — FAIL / Remediation Required

Both `opi_job_trigger` and `opi_trigger` configure `GITHUB_DISPATCH_TOKEN` (len=40, identical), `TELEGRAM_BOT_TOKEN` (len=46), and `TELEGRAM_CHAT_ID` (len=10).

- **Token Scope Finding:** Safe read-only GitHub API inspection of the live `GITHUB_DISPATCH_TOKEN` established that it is **NOT** a fine-grained PAT scoped solely to `soul991/OPI` (`Actions: Read and write`):
  - `GET /user` -> `HTTP 200`, `login: soul991`, `x-oauth-client-id: 178c6fc778ccc68e1d6a` (GitHub CLI OAuth App), `x-oauth-scopes: gist, read:org, repo, workflow`.
  - `GET /repos/soul991/OPI` -> `HTTP 200`, `permissions: {"admin": true, "maintain": true, "push": true, "triage": true, "pull": true}`.
  - `GET /user/repos?per_page=20&affiliation=owner` -> `HTTP 200`, listing all `11` repositories owned by `soul991` (plus `GET /repos/octocat/Hello-World` -> `HTTP 200`).
- **Required Owner Action:** Generate a **fine-grained PAT** in GitHub UI scoped exclusively to `soul991/OPI` (`Actions: Read and write`) and rotate `GITHUB_DISPATCH_TOKEN` in Catalyst (not rotated during this audit under non-interactive rules).

### 2.3 7-Day Catalyst Job History, DevOps Logs & `notify.yml` Alignment (`2026-11-27` to `2026-12-04` IST)

- **End-to-End Parity:** **38 / 38 expected slots** (`35` across Nov 27–Dec 3 + `3` on Dec 4 up to `11:45 IST`) executed cleanly in Catalyst (`status: success`, `0` failures, `No. of Failed Retries: 0`) and triggered `notify.yml` (`event=workflow_dispatch`, `triggering_actor=soul991`, `dry_run=False`, `conclusion=success`) with matching logged stages: **0 missed**, **0 extra/unscheduled runs** (across GitHub API `total_count=80, fetched=80`), and **0 schedule/window mismatches** (`announce` `09:00` & `20:00 IST`, `listing` `11:30` & `16:30 IST` post-`16:00 IST` `TIER2B_SAME_DAY_CUTOFF_IST`, `preview` `11:45 IST`).
- **DevOps Application Logs (`opi_job_trigger`, rolling 168h `Last 7 days`):** Covered `35` runs from `27-11-2026 16:30:03 IST` to `04-12-2026 11:45:03 IST` (the 3 earlier Nov 27 morning runs predated the 168h log retention window): `64` `HTTP` keyword log entries (`stdout`/`INFO` pairs), **100% `[INFO] Dispatch SUCCESS (HTTP 204) on attempt 1`**, `0` `ERROR` logs, `0` `attempt 2` logs, and `0` `fail` logs. On Nov 28 `09:00 AM` (`101585000000080013`, `18,071 ms` exec time, `30 ms` dispatch delay), a ~17s cold start (`09:00:17.271 IST`) still succeeded with HTTP `204` on attempt 1 at `09:00:19.153 IST` (matching `notify.yml` `46103161995` created at `11-28 09:00:18` IST).
- **Note on `OPI-18`:** `phases/Phase 35/3_outcome_and_verdict.md` recorded `OPI-18` as `UNVERIFIED` prior to live Catalyst Console access. This post-verdict operational inspection confirms Catalyst environment placement (`Development`, with `Production` unprovisioned), 7-day Job Scheduling execution history (`38/38`), and DevOps HTTP `204` attempt-1 logs (`35/35` within 168h retention), leaving only the `GITHUB_DISPATCH_TOKEN` rotation and `Production` deployment choice for owner action.

| Slot (IST) | Catalyst Job ID | Job Name | Delay | Exec (ms) | Job Status | DevOps Log Evidence | `notify.yml` Run ID | GitHub Created (UTC) | GitHub Created (IST) | Expected -> Logged Stage | Alerts | GH Conclusion |
|---|---|---|---|---:|---|---|---:|---|---|---|---|---|
| `2026-11-27 09:00 IST` | `101585000000080008` | `announce_job` | `27 ms` | `2917` | `success` | Outside 168h log window | `45934518646` | `2026-11-27 03:30:03Z` | `11-27 09:00:03` | `announce` -> `announce` | `1` | `success` |
| `2026-11-27 11:30 IST` | `101585000000078008` | `listing_job` | `469 ms` | `3074` | `success` | Outside 168h log window | `45949082319` | `2026-11-27 06:00:03Z` | `11-27 11:30:03` | `listing` -> `listing` | `0` | `success` |
| `2026-11-27 11:45 IST` | `101585000000080009` | `preview_job` | `98 ms` | `2762` | `success` | Outside 168h log window | `45950645439` | `2026-11-27 06:15:02Z` | `11-27 11:45:02` | `preview` -> `preview` | `0` | `success` |
| `2026-11-27 16:30 IST` | `101585000000078012` | `listing_job` | `27 ms` | `3223` | `success` | `HTTP 204` (attempt 1) | `45986768541` | `2026-11-27 11:00:03Z` | `11-27 16:30:03` | `listing` -> `listing` | `0` | `success` |
| `2026-11-27 20:00 IST` | `101585000000083005` | `announce_job` | `95 ms` | `2904` | `success` | `HTTP 204` (attempt 1) | `46016473460` | `2026-11-27 14:30:03Z` | `11-27 20:00:03` | `announce` -> `announce` | `0` | `success` |
| `2026-11-28 09:00 IST` | `101585000000080013` | `announce_job` | `30 ms` | `18071` | `success` | `HTTP 204` (attempt 1) | `46103161995` | `2026-11-28 03:30:18Z` | `11-28 09:00:18` | `announce` -> `announce` | `0` | `success` |
| `2026-11-28 11:30 IST` | `101585000000083010` | `listing_job` | `69 ms` | `2670` | `success` | `HTTP 204` (attempt 1) | `46114569839` | `2026-11-28 06:00:03Z` | `11-28 11:30:03` | `listing` -> `listing` | `0` | `success` |
| `2026-11-28 11:45 IST` | `101585000000078013` | `preview_job` | `107 ms` | `3546` | `success` | `HTTP 204` (attempt 1) | `46115721399` | `2026-11-28 06:15:03Z` | `11-28 11:45:03` | `preview` -> `preview` | `0` | `success` |
| `2026-11-28 16:30 IST` | `101585000000080017` | `listing_job` | `23 ms` | `3011` | `success` | `HTTP 204` (attempt 1) | `46137757791` | `2026-11-28 11:00:03Z` | `11-28 16:30:03` | `listing` -> `listing` | `0` | `success` |
| `2026-11-28 20:00 IST` | `101585000000083014` | `announce_job` | `189 ms` | `3090` | `success` | `HTTP 204` (attempt 1) | `46154961553` | `2026-11-28 14:30:03Z` | `11-28 20:00:03` | `announce` -> `announce` | `0` | `success` |
| `2026-11-29 09:00 IST` | `101585000000083019` | `announce_job` | `92 ms` | `2911` | `success` | `HTTP 204` (attempt 1) | `46220625880` | `2026-11-29 03:30:03Z` | `11-29 09:00:03` | `announce` -> `announce` | `1` | `success` |
| `2026-11-29 11:30 IST` | `101585000000078017` | `listing_job` | `206 ms` | `3034` | `success` | `HTTP 204` (attempt 1) | `46231503088` | `2026-11-29 06:00:03Z` | `11-29 11:30:03` | `listing` -> `listing` | `0` | `success` |
| `2026-11-29 11:45 IST` | `101585000000083020` | `preview_job` | `21 ms` | `2469` | `success` | `HTTP 204` (attempt 1) | `46232624545` | `2026-11-29 06:15:02Z` | `11-29 11:45:02` | `preview` -> `preview` | `0` | `success` |
| `2026-11-29 16:30 IST` | `101585000000080021` | `listing_job` | `104 ms` | `2988` | `success` | `HTTP 204` (attempt 1) | `46255023503` | `2026-11-29 11:00:03Z` | `11-29 16:30:03` | `listing` -> `listing` | `0` | `success` |
| `2026-11-29 20:00 IST` | `101585000000078021` | `announce_job` | `160 ms` | `2811` | `success` | `HTTP 204` (attempt 1) | `46273146477` | `2026-11-29 14:30:03Z` | `11-29 20:00:03` | `announce` -> `announce` | `0` | `success` |
| `2026-11-30 09:00 IST` | `101585000000078025` | `announce_job` | `195 ms` | `3388` | `success` | `HTTP 204` (attempt 1) | `46347450408` | `2026-11-30 03:30:04Z` | `11-30 09:00:04` | `announce` -> `announce` | `1` | `success` |
| `2026-11-30 11:30 IST` | `101585000000078029` | `listing_job` | `186 ms` | `3180` | `success` | `HTTP 204` (attempt 1) | `46363285780` | `2026-11-30 06:00:03Z` | `11-30 11:30:03` | `listing` -> `listing` | `0` | `success` |
| `2026-11-30 11:45 IST` | `101585000000080023` | `preview_job` | `142 ms` | `2781` | `success` | `HTTP 204` (attempt 1) | `46364998994` | `2026-11-30 06:15:03Z` | `11-30 11:45:03` | `preview` -> `preview` | `1` | `success` |
| `2026-11-30 16:30 IST` | `101585000000097004` | `listing_job` | `25 ms` | `3688` | `success` | `HTTP 204` (attempt 1) | `46405168105` | `2026-11-30 11:00:04Z` | `11-30 16:30:04` | `listing` -> `listing` | `0` | `success` |
| `2026-11-30 20:00 IST` | `101585000000100004` | `announce_job` | `162 ms` | `3203` | `success` | `HTTP 204` (attempt 1) | `46439632809` | `2026-11-30 14:30:03Z` | `11-30 20:00:03` | `announce` -> `announce` | `1` | `success` |
| `2026-12-01 09:00 IST` | `101585000000103005` | `announce_job` | `71 ms` | `3303` | `success` | `HTTP 204` (attempt 1) | `46568965085` | `2026-12-01 03:30:04Z` | `12-01 09:00:04` | `announce` -> `announce` | `1` | `success` |
| `2026-12-01 11:30 IST` | `101585000000100008` | `listing_job` | `84 ms` | `3042` | `success` | `HTTP 204` (attempt 1) | `46587074418` | `2026-12-01 06:00:03Z` | `12-01 11:30:03` | `listing` -> `listing` | `0` | `success` |
| `2026-12-01 11:45 IST` | `101585000000103006` | `preview_job` | `104 ms` | `2678` | `success` | `HTTP 204` (attempt 1) | `46588975597` | `2026-12-01 06:15:02Z` | `12-01 11:45:02` | `preview` -> `preview` | `0` | `success` |
| `2026-12-01 16:30 IST` | `101585000000108004` | `listing_job` | `47 ms` | `3287` | `success` | `HTTP 204` (attempt 1) | `46632133071` | `2026-12-01 11:00:03Z` | `12-01 16:30:03` | `listing` -> `listing` | `0` | `success` |
| `2026-12-01 20:00 IST` | `101585000000108008` | `announce_job` | `57 ms` | `3246` | `success` | `HTTP 204` (attempt 1) | `46668086366` | `2026-12-01 14:30:03Z` | `12-01 20:00:03` | `announce` -> `announce` | `0` | `success` |
| `2026-12-02 09:00 IST` | `101585000000100013` | `announce_job` | `72 ms` | `3421` | `success` | `HTTP 204` (attempt 1) | `46802992382` | `2026-12-02 03:30:04Z` | `12-02 09:00:04` | `announce` -> `announce` | `1` | `success` |
| `2026-12-02 11:30 IST` | `101585000000100017` | `listing_job` | `56 ms` | `3804` | `success` | `HTTP 204` (attempt 1) | `46821233277` | `2026-12-02 06:00:04Z` | `12-02 11:30:04` | `listing` -> `listing` | `0` | `success` |
| `2026-12-02 11:45 IST` | `101585000000103007` | `preview_job` | `67 ms` | `2672` | `success` | `HTTP 204` (attempt 1) | `46823172310` | `2026-12-02 06:15:02Z` | `12-02 11:45:02` | `preview` -> `preview` | `0` | `success` |
| `2026-12-02 16:30 IST` | `101585000000103011` | `listing_job` | `19 ms` | `3606` | `success` | `HTTP 204` (attempt 1) | `46866804802` | `2026-12-02 11:00:03Z` | `12-02 16:30:03` | `listing` -> `listing` | `0` | `success` |
| `2026-12-02 20:00 IST` | `101585000000100021` | `announce_job` | `281 ms` | `3318` | `success` | `HTTP 204` (attempt 1) | `46903295043` | `2026-12-02 14:30:03Z` | `12-02 20:00:03` | `announce` -> `announce` | `1` | `success` |
| `2026-12-03 09:00 IST` | `101585000000115005` | `announce_job` | `23 ms` | `2802` | `success` | `HTTP 204` (attempt 1) | `47028115535` | `2026-12-03 03:30:03Z` | `12-03 09:00:03` | `announce` -> `announce` | `1` | `success` |
| `2026-12-03 11:30 IST` | `101585000000118004` | `listing_job` | `204 ms` | `3012` | `success` | `HTTP 204` (attempt 1) | `47046690803` | `2026-12-03 06:00:03Z` | `12-03 11:30:03` | `listing` -> `listing` | `0` | `success` |
| `2026-12-03 11:45 IST` | `101585000000121001` | `preview_job` | `36 ms` | `2879` | `success` | `HTTP 204` (attempt 1) | `47048597780` | `2026-12-03 06:15:03Z` | `12-03 11:45:03` | `preview` -> `preview` | `1` | `success` |
| `2026-12-03 16:30 IST` | `101585000000115009` | `listing_job` | `19 ms` | `3226` | `success` | `HTTP 204` (attempt 1) | `47091608052` | `2026-12-03 11:00:03Z` | `12-03 16:30:03` | `listing` -> `listing` | `0` | `success` |
| `2026-12-03 20:00 IST` | `101585000000115013` | `announce_job` | `133 ms` | `3072` | `success` | `HTTP 204` (attempt 1) | `47127363666` | `2026-12-03 14:30:03Z` | `12-03 20:00:03` | `announce` -> `announce` | `1` | `success` |
| `2026-12-04 09:00 IST` | `101585000000128004` | `announce_job` | `63 ms` | `2905` | `success` | `HTTP 204` (attempt 1) | `47259635301` | `2026-12-04 03:30:03Z` | `12-04 09:00:03` | `announce` -> `announce` | `1` | `success` |
| `2026-12-04 11:30 IST` | `101585000000128008` | `listing_job` | `72 ms` | `3481` | `success` | `HTTP 204` (attempt 1) | `47277939965` | `2026-12-04 06:00:03Z` | `12-04 11:30:03` | `listing` -> `listing` | `0` | `success` |
| `2026-12-04 11:45 IST` | `101585000000133001` | `preview_job` | `124 ms` | `2734` | `success` | `HTTP 204` (attempt 1) | `47279852689` | `2026-12-04 06:15:02Z` | `12-04 11:45:02` | `preview` -> `preview` | `2` | `success` |

---

## Part 3 & Part 4 — Pre-Merge Gate & Planned Cleanup Summary

### 3.1 Pre-Merge Gate & Open Pull Requests (`2` Open)

Phase 35 code/artifact gates (`868 passed` pytest, `118 passed, 1 warning, 0 failed` in `verify_end.txt`, and `7` checks passed in `verify_extra.py` per `phases/Phase 35/3_outcome_and_verdict.md`) are green on `phase-35`. Pre-merge disposition of open PRs:

| PR | State | Head -> Base | Audited Tip SHA | Planned Action (Post-CI Gate) |
|---:|---|---|---|---|
| `#54` | `OPEN` (`CLEAN` / `MERGEABLE`) | `phase-35` -> `main` | `b945a6c8e9792671e57e0e407d2983c24c5a781a` (+ this report commit) | Wait for fresh `Pull request verification` check on this commit to pass, then **merge PR `#54`**, verify post-merge CI on `main`, and delete `origin/phase-35`. |
| `#53` | `OPEN` (`DRAFT`) | `codex/telegram-queued-claim-test` -> `main` | `f3683a2d47600e943f2917970f44b0c5bb53a503` | Superseded by `phase-35` (`aace27a` shares the `tests/test_ci.py` diff with `git cherry == '-'`; `12ba5a2` applies `ref: ${{ github.ref }}`). **Close PR `#53` as `merged-by-phase-35`** after PR `#54` merges. |

### 3.2 Branch Inventory, Codex Verdicts & Planned Cleanup (`26` Remote, `8` Local, `12` Already Deleted)

**Execution timing:** Merge of PR `#54`, post-merge `main` CI verification, closure of draft PR `#53`, and branch deletions execute **immediately after** PR `#54`'s `Pull request verification` check passes on this commit.

- **Already Deleted (`12` branches — confirmed absent locally/remotely and ancestors of `origin/main` `67e2521`):**
  `codex/accuracy-tracker`, `codex/fixes-1`, `codex/full-audit-2026-12`, `codex/post-merge-1`, and `phase-27-remediation-1` through `phase-34-integration` (`8` branches).
- **Safe-to-Delete Ancestor Branches (`18` existing remote + `3` local + `phase-35` post-merge):**
  - *Remote ancestors (`18`, all `is-ancestor` of `origin/main` `67e2521` & `origin/phase-35` `b945a6c`):* `feat/phase15-workstreams` (`79869f6`), `feat/phase16-workstreams` (`5a1e9f0`), `feat/phase17-hotfix` (`3295f2d`), `feat/phase17-workstreams` (`5154a7f`), `feat/phase20-part1` (`c694b99`), `feat/phase20-part1-defect-update` (`ae30723`), `feat/phase20-part2-autopilot` (`18af798`), `fix/ci-hardening` (`8673959`), `fix/dashboard-freshness-and-publish` (`5ca8fa8`), `fix/gitignore-challengers-joblib` (`c7671b2`), `fix/phase20-part2-corrections` (`3b5c2fd`), `fix/phase20-part2-final-verifications` (`b9d31b1`), `fix/retrain-workflow-and-tests` (`31102c3`), `fix/watchdog-token-and-fallback` (`f923c2f`), `codex/branch-cleanup-inventory` (`740cc6a`), `phase19-workstreams` (`463ce32`), `workstream-a` (`5ad6b65`), `retrain/challenger-20261104-224119` (`6376a27`).
  - *Local merged branches (`3`):* `codex/audit` (`1e19ca4`), `codex/branch-cleanup-inventory` (`740cc6a`), `feat/phase17-workstreams` (`5154a7f`).
  - *Target PR branch:* `phase-35` (`b945a6c` + report commit) — delete only after PR `#54` merges.
- **Non-Ancestor `SUPERSEDED` / `DELETE` Candidates (Codex Phase 35 Verdicts — explicit `-D` / remote delete handling):**
  - `retrain/challenger-20261103-214459` (`e084603`, remote): Codex verdict **`DELETE`** (`+1/-342` vs `origin/main`; PR `#12` closed unmerged; superseded automated retrain).
  - `codex/ipo-accuracy-tracking` (`2d33750`, local & remote): Codex verdict **`SUPERSEDED`** (`+1/-461` vs `origin/main`; 12-path prototype).
  - `local-work-2026-10-20` (`4e3fa78`, remote): Codex verdict **`SUPERSEDED`** (`+1/-461` vs `origin/main`; 79-path historical WIP).
- **Kept / Protected-Until-Cleared Branches:**
  - `main` (`1c2bf30` local, `67e2521` remote): **KEEP** (default branch; fast-forward local checkout after PR `#54` merges).
  - `fix/phase20-step0-d112` (`22d2ad4`, remote): **KEEP-IN-MAIN** (Codex Phase 35 verdict; PR `#25` squash-merged as `c50443c`, `git cherry == '-'`, 0 unique diff).
  - `fix/test-dashboard-pending-empty-case` (`b2abb9a`, remote): **KEEP-IN-MAIN** (Codex Phase 35 verdict; PR `#26` squash-merged as `b3e9153`, `git cherry == '-'`, 0 unique diff).
  - `codex/telegram-queued-claim-test` (`f3683a2`, local & remote): **KEPT PRE-MERGE (BLOCKED)** by open draft PR `#53` and a local draft worktree; superseded by `phase-35` (`git cherry == '-'`), scheduled for PR `#53` closure (`merged-by-phase-35`), worktree removal, and cleanup after PR `#54` merges.
  - `codex/telegram-investigation` (`3074877`, local only): **KEEP** (`+1/-4` vs `origin/main`; adds unmerged 83-line `audit_codex/16_telegram_investigation.md` absent from `main` and `phase-35`).
