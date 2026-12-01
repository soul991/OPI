# Phase 31 Manual Merge Checklist

Maintainer runbook to merge `phase-31-merge-prep` cleanly into `main`. **Do not squash-merge**, and temporarily pause scheduled writers during the merge window so `daily.yml` does not advance `origin/main` mid-merge.

---

## 1. Exact Pre-Merge Order of Actions

### Step A — Pause Scheduled Workflows Around Merge Window
Because `daily.yml` commits and pushes predictions/dashboard updates to `main` on schedule (`06:17` and `14:17` UTC), `origin/main` keeps moving. Temporarily disable the scheduled workflows for the few minutes around the merge:

1. In GitHub (`Actions` tab -> left sidebar -> select workflow -> `...` -> **Disable workflow**), or via GitHub CLI:
   ```bash
   gh workflow disable daily.yml
   gh workflow disable watchdog.yml
   gh workflow disable monthly_retrain.yml
   gh workflow disable canary.yml
   ```

### Step B — Manual GitHub Settings & Environment Configuration (Required One-Time)
Before opening/merging the PR:
1. **Allowed Merge Methods (`Settings -> General -> Pull Requests`):**
   - Ensure **Allow merge commits** and/or **Allow rebase merging** is checked.
   - **Never use Squash and merge:** `DEFECTS.md` and `phases/Phase 27..31/*.md` cite 90+ commit hashes across `phase-27-remediation-1` through `phase-31-merge-prep` (plus `phase*-gate-a` / `phase*-preregistration` commits checked by `scripts/verify_all.py::check_git()`). Squashing destroys those historical commit SHAs and fails git-order verification.
2. **Create `model-promotion` GitHub Environment (`Settings -> Environments`):**
   - Click **New environment** and name it exact string `model-promotion`.
   - Check **Required reviewers**, add one or more maintainers, and save protection rules.
   - Under **Deployment branches and tags**, restrict to `main` (`Selected branches and tags` -> `main`).
3. **Verify Repository Secrets (`Settings -> Secrets and variables -> Actions`):**
   - Confirm `OPENROUTER_API_KEY` (used by `daily.yml`), `TELEGRAM_BOT_TOKEN`, and `TELEGRAM_CHAT_ID` (used by `notify.yml`) are configured cleanly (`GEMINI_API_KEY` is unused by workflows; `GITHUB_TOKEN` is auto-provisioned).
   - *(Note from Phase 31 workflow audit: `daily.yml` still carries `pages: write` while `has_pages: false`, `watchdog.yml` carries `contents: write` for >30d heartbeat pushes, and `notify.yml` passes `OPENROUTER_API_KEY` unused by `opi.notify_run` — leave workflow YAML untouched during this merge.)*

### Step C — Re-Run Trial Merge Right Before Merging
Because `main` may have received automated `daily.yml` / `notify.yml` commits since this checklist was prepared, **re-run the trial merge in an isolated scratch worktree immediately before pushing/merging**:

```bash
git fetch origin main
git log --oneline 1e19ca4..origin/main

git worktree add --detach /tmp/opi-premerge-check phase-31-merge-prep
(
  cd /tmp/opi-premerge-check
  git merge --no-commit --no-ff origin/main
)
```

- **If `git merge` exits non-zero or prints conflicts:** Run `git -C /tmp/opi-premerge-check merge --abort`, remove the scratch worktree (`git worktree remove --force /tmp/opi-premerge-check && git worktree prune`), **STOP immediately, and report the conflicted files** rather than resolving conflicts by hand on `phase-31-merge-prep` or `main`.
- **If `git merge` exits `0` cleanly:** Run quick verification inside `/tmp/opi-premerge-check`:
  ```bash
  (cd /tmp/opi-premerge-check && .venv311/bin/python -m pytest -q && .venv311/bin/python scripts/verify_all.py)
  git worktree remove --force /tmp/opi-premerge-check && git worktree prune
  ```

### Step D — Open One PR and Merge Cleanly
1. Push `phase-31-merge-prep` to `origin` (`git push -u origin phase-31-merge-prep`).
2. Open **one** Pull Request (`base: main` <- `compare: phase-31-merge-prep`) using `phases/Phase 31/PR_DESCRIPTION.md` as the PR body.
3. Merge using **Create a merge commit** (recommended; preserves exact branch topology) or **Rebase and merge** (**never Squash**).

### Step E — Re-Enable Scheduled Workflows
Immediately after the merge completes on `main`:
```bash
gh workflow enable daily.yml
gh workflow enable watchdog.yml
gh workflow enable monthly_retrain.yml
gh workflow enable canary.yml
```
(Or click **Enable workflow** for each of the four workflows in the GitHub Actions UI.)

---

## 2. Post-Merge Verification (Runs to Watch & Healthy Signals)

Trigger/observe these three checks on `main` right after merging and re-enabling workflows:

### Check 1 — First `daily.yml` Run (`Actions -> Daily Forward Test & Verification`)
Wait for the next scheduled run (`17 6,14 * * *` UTC) or trigger manually via **Run workflow** (`force_fail=false`):
- **Healthy Python / Lockfile Setup (`Install dependencies from lockfile`):**
  - Uses Python `3.11` and executes `pip install --require-hashes -r requirements.lock` (`Successfully installed ...`).
- **Healthy Tests & Verification:**
  - `Run Test Suite`: `701 passed` (`0` failed, `0` skipped).
  - `Run Independent Repository Verification`: `SUMMARY: ... 0 fail`, including `[PASS] requirements.lock entries all carry sha256 hashes` and `[PASS] workflows enforce --require-hashes on requirements install (canary.yml sole exemption)`.
- **Healthy Execution & Commit Steps:**
  - `Execute Daily Forward Test Runner`: prints `OPI DAILY AUTOMATED FORWARD TEST [run_...]` and `[Step 3] Dashboard updated at:` without `IndexError` or unhandled tracebacks.
  - `Commit and Push Updated Predictions & Dashboard`: either pushes updated `predictions/` / `dashboard/` / `data/evidence/` / `data/research_runs/` or prints `No new forward predictions or actuals to commit.`
  - `Close Open Alerts on Success`: exits `0` with no failure issue opened.

### Check 2 — First Scheduled / Dispatched `monthly_retrain.yml` Read-Only Run (`monthly-shadow-audit`)
Verify on the first scheduled `1st of month 00:17 UTC` run (or during Check 3's `workflow_dispatch`):
- **Scope:** Only job `monthly-shadow-audit` runs on `schedule` (`model-promotion` is skipped); **zero commits or PRs pushed to `main`**.
- **Healthy Log Lines:**
  - `Run Governed Row Promotion Dry-Run Audit`: prints `OPI GOVERNED ROW PROMOTION RUN [DRY RUN]` and `Summary: ... eligible candidate(s) found.`
  - `Run Monthly Retraining & Promotion Dry-Run`: prints `OPI AUTOMATED MONTHLY RETRAINING & PROMOTION RUNNER (DRY RUN)` and `Dry run complete: model/registry.json, model/challengers/, and model/promotions_log.csv were NOT modified.`
  - `Verify Read-Only Workspace Guarantee`: exits `0` (`git status --porcelain` is empty; no `ERROR: Read-only audit step modified repository files!`).
  - `Run Test Suite and Independent Verification (D-093, D-107)`: `701 passed` and `verify_all.py` exits `0`.
- **Healthy Uploaded Artifact:**
  - Confirm artifact **`monthly-shadow-audit-artifacts`** is attached and contains `/tmp/forward_row_audit.txt`, `/tmp/retrain_dry_run.txt`, and `/tmp/monthly_challenger_comparison.md`.

### Check 3 — Manual `workflow_dispatch` Dry-Run & Gate Check (`model-promotion`)
> **Note:** `monthly_retrain.yml`'s `workflow_dispatch` trigger has no `dry_run` input flag; safety verification tests the read-only `monthly-shadow-audit` job plus the `model-promotion` GitHub Environment approval gate.

1. Trigger **Actions -> Monthly Retraining & Autopilot Model Evaluation -> Run workflow** on `main`.
2. Confirm `monthly-shadow-audit` finishes green with artifact `monthly-shadow-audit-artifacts` and `Dry run complete: model/registry.json, model/challengers/, and model/promotions_log.csv were NOT modified.`
3. Confirm `model-promotion` pauses at **`Waiting for review`** under environment **`model-promotion`**.
4. **Non-destructive gate test (recommended right after merge):** Click **Reject** in the workflow UI. Confirm `model-promotion` is skipped/canceled (`OPI_PROMOTION_APPROVED=1 python -m opi.retrain --execute` never executes, zero branches or PRs are created, and `main` is untouched).
5. *(Optional full PR-path smoke test only if needed later)*: If a reviewer clicks **Approve and deploy** while testing, confirm logs print `OPI_PROMOTION_APPROVED=1` -> `[Step 1] Retraining monthly shadow model on verified data...` -> either `No changes staged. Working tree is clean; no Pull Request needed.` or opens a reviewable PR from `chore/monthly-retrain-<run_id>` embedding `/tmp/promote_dry_run_summary.txt` (then close that PR without merging and delete the branch).

---

## 3. Clean Rollback Plan

If a post-merge regression requires reverting `main`:

1. Pause scheduled workflows immediately:
   ```bash
   gh workflow disable daily.yml watchdog.yml monthly_retrain.yml canary.yml
   ```
2. **If merged with a Merge Commit (`-m 1` preserves `main`'s first parent):**
   ```bash
   git fetch origin main
   git checkout main && git pull --ff-only origin main
   git revert -m 1 <MERGE_COMMIT_SHA>
   ```
3. **If merged via Rebase and Merge (range revert as one clean revert commit):**
   ```bash
   git fetch origin main
   git checkout main && git pull --ff-only origin main
   git revert --no-commit <PRE_MERGE_MAIN_SHA>..<POST_MERGE_MAIN_SHA>
   git commit -m "revert: roll back Phases 27-31 audit remediation stack"
   ```
4. Verify tests (`pytest -q`) before pushing the revert commit (`git push origin main`), then open an incident issue documenting why the revert occurred before re-enabling workflows.
