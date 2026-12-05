# Phase 35B Antigravity Ops Report

- **Timestamp:** `2026-12-05 IST`
- **Repository:** `soul991/OPI` (`public`)
- **Target PR:** `#55` (`phase-35b` -> `main`, `MERGED` at `23a0f43cea5d8cec328dfce9f18ae660315f7357`)
- **Scope:** Pre-merge re-verification, live `opi_cron_preview` dispatch verification, fine-grained PAT (`GITHUB_DISPATCH_TOKEN`) and legacy credential/OAuth revocation checks (`OPI-18` / `D-184`), PR `#55` merge and automatic post-merge `ci.yml` verification, and branch/worktree cleanup to `main` only.

---

## Step 0 — Pre-Merge Re-Verification

### 0.1 `origin/main`, PR `#55` & Check Progression

- **`origin/main` (pre-merge):** `ab75ae21b928509caa34480155ad6cb0f46a3a81` (`chore(auto): update alert state and preview logs [stage: listing] [skip ci]`, `2026-12-04T11:02:15Z`), with `0` new commits prior to merging PR `#55`.
- **Open PRs (pre-merge):** Only **PR `#55`** (`phase-35b` -> `main`, `OPEN`, `MERGEABLE` / `CLEAN`, `https://github.com/soul991/OPI/pull/55`).
- **Pre-fix UTC-IST Midnight Boundary Failure (`D-186`):**
  - Earlier PR `#55` head `558a87e7ad888cb089a05442b63f6fbb3ed76d49` failed `Pull request verification` Run `47401314861` / Check Run `145280171814` (`status: completed`, `conclusion: failure`, `2026-12-04T18:46:45Z`–`18:48:42Z`): `Run tests` failed `1 failed, 874 passed, 22 warnings` on `tests/test_app.py:623` (`AssertionError: assert '2026-12-05' <= '2026-12-04'`, where `tests/test_app.py:565` read UTC runner `date.today()` while `app/main.py:94` resolved `get_today_ist()`).
  - Pre-fix `daily.yml` Run `47434493478` (`2026-12-04T22:03:18Z` on `ab75ae21b928509caa34480155ad6cb0f46a3a81`) also failed `Run Test Suite` during the `18:30Z–23:59Z` pre-fix window for the same boundary mismatch.
- **Codex Follow-Up Fix & Final Green Pre-Merge Check:**
  - `aea0a5efea458674f0937f37ff8475fd9c183198` (`Use deterministic clocks and IST business dates in test and scoring paths`, `2026-12-05T05:37:22Z`) fixed `D-186`, followed by `361a75517cd999b229e1848cf3bf18ab13b959fc` (`Record normal, frozen-clock and four-instant test results`, `2026-12-05T05:42:00Z`).
  - Final PR `#55` head `361a75517cd999b229e1848cf3bf18ab13b959fc` passed `Pull request verification` (`ci.yml`, Workflow `439445494`): **Run ID `47485167157`** / **Check Run ID `145565018209`** (`verify`, `check_suite.id: 128405065075`, `status: completed`, `conclusion: success`, `2026-12-05T05:42:08Z`–`05:46:59Z`, `0` annotations, `9/9` steps succeeded).

### 0.2 Workflow & Environment Guards

- **`monthly_retrain.yml` (`386894251`, `Monthly Retraining & Autopilot Model Evaluation`):** Confirmed `state: disabled_manually` (`updated_at: 2026-12-04T15:14:41.000+05:30`).
- **`model-promotion` Environment (`29399667967`, `can_admins_bypass: false`):** Confirmed unchanged:
  - Rule `75036617`: `required_reviewers` (`prevent_self_review: false`) -> `soul991` (`User`, ID `214130820`).
  - Rule `75044924`: `branch_policy` (`protected_branches: false`, `custom_branch_policies: true`) -> Branch Policy `69319715` (`name: main`, `type: branch`).

### 0.3 Baseline Workflow Health (`daily.yml`, `notify.yml`, `watchdog.yml`)

- **Baseline 30/30 Green:** Last `10` runs each of `daily.yml`, `notify.yml`, and `watchdog.yml` were all `completed` / `success` (`30/30`):
  - `daily.yml` (`386343442`, `10/10`): `47299416844`, `47060681874`, `46799099563`, `46495525881`, `46447583679`, `46443777492`, `46279797107`, `46161054476`, `46036700065`, `45864375160`.
  - `notify.yml` (`417969648`, `10/10` at Part 0 baseline): `47354586544`, `47321113746`, `47279852689`, `47277939965`, `47259635301`, `47127363666`, `47091608052`, `47048597780`, `47046690803`, `47028115535`.
  - `watchdog.yml` (`395285239`, `10/10`): `47107676624`, `46837389388`, `46536551641`, `46296773411`, `46174880843`, `46057020834`, `45885072710`, `45690257935`, `45483265696`, `45275918357`.
- **Resume Baseline & Live Run (`notify.yml`):** Prior to Part 1.1 manual trigger, latest `notify.yml` run was **`47473583812`** (`workflow_dispatch`, `main` `ab75ae21...`, `2026-12-05T03:30:03Z`–`03:32:22Z`, Job `145527702725`, `completed`/`success`), and `origin/main:predictions/alerts_sent.csv` contained `0` rows for `2026-12-05`. Part 1.1 then verified live run **`47486253589`** green on `main`.

---

## Part 1 — Token Evidence

Audited on Catalyst `Project-Rainfall` (Project ID `101585000000013024`, Org `60093168915`, DC `in`, `Development`; temporary `iac:export` job `101585000000137152` inspected in memory and removed cleanly).

### 1.1 Live Catalyst Dispatch (`opi_cron_preview` -> `notify.yml`)

- **Catalyst Trigger:** Manual `Submit Job` on `opi_cron_preview` (`101585000000062015` in pool `opipool` `101585000000062001`) at `2026-12-05 11:25:17 IST` (`05:55:17Z`).
- **Catalyst Job Execution:** Job ID **`101585000000137160`** (`preview_job`), `status: success`, dispatch delay `22 ms`, execution time `2s 841ms`, `0` retries.
- **Catalyst DevOps Log (`opi_job_trigger`):** `[INFO] Dispatch SUCCESS (HTTP 204) on attempt 1` at `05-12-2026 11:25:19:552 IST`.
- **GitHub `notify.yml` Run:** **Run ID `47486253589`** (`https://github.com/soul991/OPI/actions/runs/47486253589`) / **Job ID `145568478598`** (`run-notify`, `event: workflow_dispatch`, `headBranch: main`, `headSha: ab75ae21b928509caa34480155ad6cb0f46a3a81`, `05:55:19Z`–`05:57:44Z`), `status: completed`, `conclusion: success` (`13/13` active steps `success`, `2` expected skips):
  - `#7 Run Pytest`: `868 passed, 22 warnings in 82.58s`
  - `#8 Run Verification Checks`: `python scripts/verify_all.py --no-tests` -> `SUMMARY: 116 pass, 1 warn, 0 fail`
  - `#9 Execute Stage Notification Runner`: `Starting OPI Notify Stage: preview (dry_run=False)` -> `Stage preview finished. Alerts dispatched: 0`
  - `#10 Commit and Push State Updates`: `No state updates to commit.` (`origin/main` stayed at `ab75ae21...`)
  - `#11 Auto-close open failure alerts on success`: `[OK] No open alert issues matching prefix 'Notify run failed:'.`

### 1.2 `opi_job_trigger` (`101585000000060001`) `GITHUB_DISPATCH_TOKEN` Scope & Policy

- **Function & Env Metadata:** `opi_job_trigger` (`101585000000060001`, `job` / `python_3_11` / `256 MB`, `main.py` `sha256_12=c45e4ead7b9c`, env `last_updated_time=1796382188173`). `GITHUB_DISPATCH_TOKEN` has `len=93` and `sha256_8=7e449a78` (`GITHUB_PAT` absent).
- **Token Type & Expiration Decision (`D-184`):** Confirmed **fine-grained PAT** (`x-oauth-scopes`, `x-accepted-oauth-scopes`, and `x-oauth-client-id` are all **absent**). Response header `github-authentication-token-expiration` is **absent** (non-expiring), **accepted by owner decision** and recorded in `DEFECTS.md` **`D-184` (`ACCEPTED`, 5 December 2026)** with a mandatory 6-month review (next `5 June 2027`), immediate rotation on any suspected leak, and `watchdog.yml` (`D-185`) serving as the dead-token detector.
- **Verified Positive Grants (`soul991/OPI` only):**
  - `GET /user` -> **`HTTP 200`** (`login: soul991`, `id: 214130820`, `type: User`; `x-accepted-github-permissions: allows_permissionless_access=true`).
  - `GET /repos/soul991/OPI` -> **`HTTP 200`** (`x-accepted-github-permissions: metadata=read` — **`Metadata: read`** verified).
  - `GET /repos/soul991/OPI/actions/workflows` (`total_count=10`) & `GET /repos/soul991/OPI/actions/runs?per_page=1` (`total_count=462`) -> **`HTTP 200`** (`x-accepted-github-permissions: actions=read`).
  - `POST /repos/soul991/OPI/actions/workflows/notify.yml/dispatches` (`{"ref":"__nonexistent_dry_check_phase35b_never_exists__"}`) -> **`HTTP 422`** (`No ref found for: __nonexistent_dry_check_phase35b_never_exists__`, `x-accepted-github-permissions: actions=write` — **`Actions: write`** verified without triggering a run).
- **Verified Negative Grants on `soul991/OPI` (all `HTTP 403` `Resource not accessible by personal access token`):**
  - `GET .../actions/secrets` (`secrets=read`), `GET .../actions/variables` (`actions_variables=read`) -> **`403`**
  - `PUT .../contents/__nonexistent_35b__` (`contents=write; contents=write,workflows=write`) -> **`403`**
  - `GET .../keys`, `.../branches/main/protection`, `.../actions/permissions`, `.../actions/runners` (`administration=read`) & `PATCH /repos/soul991/OPI` (`administration=write`) -> **`403`**
  - `GET .../hooks` (`repository_hooks=read`) -> **`403`**
  - `GET .../codespaces` (`codespaces=read`) -> **`403`**
- **Repository & Cross-Repo Isolation:**
  - `GET /user/repos?per_page=100&visibility=private` -> **`HTTP 200`**, `0` repos (`[]`; unfiltered `/user/repos?per_page=100` returned `4` public repos, `&affiliation=owner` returned `3` public repos).
  - Cross-repo `Actions: write` (`POST .../actions/workflows/__nonexistent__.yml/dispatches`, `x-accepted-github-permissions: actions=write`) on `soul991/Messages`, `soul991/SEM3`, and `octocat/Hello-World` -> all **`HTTP 403`**.
- **Verdict Support:** Confirms least-privilege single-repo scoping (`soul991/OPI`, `Actions: Read and write`, `Metadata: Read-only`) and supports marking **`OPI-18` verified** alongside `D-184` `ACCEPTED`.

### 1.3 Legacy `opi_trigger` & Old GitHub CLI OAuth Revocation

- **`opi_trigger` (`101585000000054001`):** `cron` / `python_3_11` / `256 MB` (`main.py` `sha256_12=20c340303d13`, env `last_updated_time=1796382378084`). `GITHUB_DISPATCH_TOKEN` is `""` (`len=0`, `empty=true`) and `GITHUB_PAT` is absent.
- **Old GitHub CLI OAuth Token Revocation:** Previously active GitHub CLI OAuth token (`oauth_client_id: 178c6fc778ccc68e1d6a`, `old_sha256_12: 88dc97f94dd4`) was revoked by the owner and verified via `GET /user` returning **`HTTP 401` (`Bad credentials`)**.
- **Replacement CLI Session:** New `gh auth login` token (`new_sha256_12: 32cac2518fd5`) verified via `GET /user` returning **`HTTP 200` (`soul991`, `id: 214130820`)**.

---

## Part 2 — Merge SHA, Post-Merge CI & Final Branches

### 2.1 PR `#55` Merge & Post-Merge `ci.yml` on `main`

- **PR `#55` Merge:** Merged via `--merge` (`--match-head-commit 361a75517cd999b229e1848cf3bf18ab13b959fc`, without `--delete-branch`):
  - **Merge Commit SHA:** `23a0f43cea5d8cec328dfce9f18ae660315f7357`
  - **Timestamp / Actor:** `2026-12-05T06:56:03Z` | `mergedBy: soul991`
  - **Resulting Open PRs:** `0` (`[]`).
- **Automatic Post-Merge `ci.yml` (`event: push`, `headBranch: main`, `headSha: 23a0f43cea5d8cec328dfce9f18ae660315f7357`):**
  - **Workflow Run ID:** `47491464435` (`Pull request verification`, workflow `439445494`, `2026-12-05T06:56:06Z`–`07:01:15Z`, `status: completed`, `conclusion: success`).
  - **Check Run ID (`verify`):** `145584936003` (`check_suite.id: 128421721486`, `2026-12-05T06:56:10Z`–`07:01:14Z`, `annotations_count: 0`, `9/9` steps succeeded):
    - `#5 Run tests`: `python -m pytest -q` -> `877 passed, 22 warnings in 92.16s`
    - `#6 Verify the repository`: `python scripts/verify_all.py` -> `SUMMARY: 120 pass, 1 warn, 0 fail` (includes fresh-clone `877 passed`; 1 warn is `gmp_sourced.csv has rows: 0 rows`).

### 2.2 Deleted Branches & Final State

All `5` pre-cleanup branches were re-checked against `origin/main` (`23a0f43cea5d8cec328dfce9f18ae660315f7357`, `0` open PRs) via `git cherry -v origin/main` / ancestry before deletion:

| Deleted Branch | Tip SHA | Scope Deleted | Pre-Deletion Check (`origin/main` `23a0f43...`) |
|---|---|---|---|
| `fix/phase20-step0-d112` | `22d2ad40c6a7d085f85f2664bcfe28d3a5238bbb` | Remote | `git cherry -v`: `- 22d2ad40...` (`0` open PRs) |
| `fix/test-dashboard-pending-empty-case` | `b2abb9aba9022ba86789a506a10a71d420f59cdb` | Remote | `git cherry -v`: `- b2abb9ab...` (`0` open PRs) |
| `codex/telegram-queued-claim-test` | `f3683a2d47600e943f2917970f44b0c5bb53a503` | Local + Remote + Draft Worktree | `git cherry -v`: `- f3683a2d...`; clean draft worktree removed |
| `codex/telegram-investigation` | `3074877b9b8da617d70954207a05c8fe856d3a95` | Local | `git cherry -v`: `- 3074877b...` (landed via PR `#55` `2964f30b`) |
| `phase-35b` | `361a75517cd999b229e1848cf3bf18ab13b959fc` | Remote | `is-ancestor`: `YES`; `git cherry -v`: empty (`PR #55` merged) |

- **Final Branches:** **`main` only** (both local and remote at `23a0f43cea5d8cec328dfce9f18ae660315f7357`, single main worktree, `0` open PRs; the temporary PR branch `phase-35b-ops` used to land this report is deleted on merge so `main` remains the sole branch).
