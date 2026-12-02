# Phase 34 Manual Merge Checklist

Maintainer runbook to merge `phase-34-integration` cleanly into `main`. Because scheduled workflows write to `main` twice daily and `phase-34-integration` already incorporates `origin/main` through `9bb4e6d` via merge commit `9f490c8`, follow every step below in exact order.

---

## 1. Pre-Merge & Merge Steps (`(a)`–`(f)`)

### (a) Disable Scheduled Workflows Before Merging
Pause all 4 scheduled/automated workflows immediately before creating or merging the PR so `daily.yml` does not push mid-merge:
```bash
gh workflow disable daily.yml
gh workflow disable watchdog.yml
gh workflow disable monthly_retrain.yml
gh workflow disable canary.yml
```
*(Or click **Disable workflow** on each workflow in the GitHub `Actions` UI.)*

### (b) Push `phase-34-integration` & Open One PR into `main`
```bash
git push -u origin phase-34-integration
```
Open **one** Pull Request (`base: main` <- `compare: phase-34-integration`) using [PR_DESCRIPTION.md](./PR_DESCRIPTION.md) as the PR description.

### (c) Merge Method Policy (**Create a Merge Commit ONLY**)
- Select **Create a merge commit** in GitHub's PR merge dropdown.
- **NEVER use "Squash and merge":** `DEFECTS.md` and `phases/Phase 27..34/*.md` cite individual commit SHAs across Phases 27–34, and `scripts/verify_all.py::check_git()` enforces `phase*-gate-a` and `phase*-preregistration` commit ordering on `main`.
- **NEVER use "Rebase and merge":** `phase-34-integration` already contains merge commit `9f490c8` (`Merge remote-tracking branch 'origin/main' into phase-34-integration`); rebasing flattens or conflicts the merge history.

### (d) Re-Run Trial Merge in a Scratch Worktree Immediately Before Merging
Because `origin/main` may have advanced after `9bb4e6d` before step `(a)` ran, verify a zero-conflict merge in a disposable scratch worktree immediately before clicking **Create a merge commit**:
```bash
git fetch origin main
git log --oneline 9bb4e6d..origin/main
git worktree add --detach /tmp/opi-p34-premerge phase-34-integration
(
  cd /tmp/opi-p34-premerge
  git merge --no-commit --no-ff origin/main
)
```
- **If `git merge` reports ANY conflict or exits non-zero:** Run `git -C /tmp/opi-p34-premerge merge --abort`, clean up (`git worktree remove --force /tmp/opi-p34-premerge && git worktree prune`), **STOP immediately, and report the conflicted files** rather than resolving conflicts by hand on `main` or `phase-34-integration`.
- **If `git merge` exits `0` cleanly:** Run quick verification inside `/tmp/opi-p34-premerge`, then remove the scratch worktree:
  ```bash
  (cd /tmp/opi-p34-premerge && .venv311/bin/python -m pytest -p no:cacheprovider -q && .venv311/bin/python scripts/verify_all.py)
  git worktree remove --force /tmp/opi-p34-premerge && git worktree prune
  ```

### (e) Create the `model-promotion` GitHub Environment (`Settings -> Environments`)
Before triggering `monthly_retrain.yml`:
1. Open **Settings -> Environments -> New environment** and name it exact string `model-promotion`.
2. Enable **Required reviewers**, add one or more repository maintainers, and save protection rules.
3. Under **Deployment branches and tags**, restrict deployments strictly to `main` (`Selected branches and tags` -> `main`).
4. Verify repository secrets (`OPENROUTER_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`) remain populated under **Settings -> Secrets and variables -> Actions**.

### (f) Re-Enable Scheduled Workflows Immediately After Merging
Once the PR merge commit lands on `main`, re-enable all 4 workflows immediately:
```bash
gh workflow enable daily.yml
gh workflow enable watchdog.yml
gh workflow enable monthly_retrain.yml
gh workflow enable canary.yml
```
*(Or click **Enable workflow** for all 4 workflows in the GitHub `Actions` UI.)*

---

## 2. Post-Merge Verification & Watch Procedures (`(g)`–`(i)`)

### (g) First Post-Merge Workflow Checks (Expected Healthy Log Lines)
Observe these 3 post-merge checks on `main`:

1. **First `daily.yml` Run (`Actions -> Daily Forward Test & Verification`, `17 6,14 * * *` UTC or manual `force_fail=false`):**
   - `Install dependencies from lockfile`: runs `pip install --require-hashes -r requirements.lock` cleanly on Python `3.11`.
   - `Run Test Suite`: `python -m pytest -q` passes **`826+` tests** (`0` failed, `0` skipped).
   - `Run Independent Repository Verification`: `python scripts/verify_all.py` exits `0` with `SUMMARY: ... 0 fail` (including `[PASS] requirements.lock entries all carry sha256 hashes` and `[PASS] workflows enforce --require-hashes on requirements install (canary.yml sole exemption)`).
   - `Execute Daily Forward Test Runner`: `python -m opi.run_daily` runs without unhandled tracebacks; `Commit and Push Updated Predictions & Dashboard` either commits updates or logs `No new forward predictions or actuals to commit.`; `Close Open Alerts on Success` exits `0`.

2. **First `monthly_retrain.yml` Read-Only Run (`monthly-shadow-audit` on `1st of month 00:17 UTC` or `workflow_dispatch`):**
   - `Run Governed Row Promotion Dry-Run Audit`: executes `python scripts/promote_forward_rows.py | tee /tmp/forward_row_audit.txt`.
   - `Run Monthly Retraining & Promotion Dry-Run`: prints `Dry run complete: model/registry.json, model/challengers/, and model/promotions_log.csv were NOT modified.`
   - `Execute Walk-Forward Comparison Report (Read-Only Artifact)`: writes `/tmp/monthly_challenger_comparison.md`.
   - `Verify Read-Only Workspace Guarantee`: `git status --porcelain` is empty (no `ERROR: Read-only audit step modified repository files!`).
   - `Run Test Suite and Independent Verification (D-093, D-107)`: **`826+` tests pass** and `scripts/verify_all.py` exits `0` (`0 fail`).
   - `Archive Audit and Challenger Evaluation Artifacts`: uploads artifact `monthly-shadow-audit-artifacts`.

3. **Manual `workflow_dispatch` Dry Run & Review Gate Check (`model-promotion`):**
   - Trigger **Actions -> Monthly Retraining & Autopilot Model Evaluation -> Run workflow** on `main`.
   - Confirm `monthly-shadow-audit` succeeds and uploads `monthly-shadow-audit-artifacts`.
   - Confirm job `model-promotion` pauses at **`Waiting for review`** under environment **`model-promotion`**.
   - Click **Reject** for a non-destructive gate check (verifying `OPI_PROMOTION_APPROVED=1 python -m opi.retrain --execute` does not run and `main` stays untouched), or upon intentional maintainer approval verify PR creation onto `main` from `chore/monthly-retrain-<run_id>`.

### (h) `D-096` Live Verification Watch (`Foodlink F&B Holdings (India)`, `2026-12-03`)
Before closing `D-096` from `PARTIAL` to `FIXED` in [DEFECTS.md](../../DEFECTS.md):
- **Trigger Window:** On listing day **`2026-12-03`**, the morning `06:17 UTC` (`11:47 IST`) run must **not** trigger Tier 2b (`SKIPPED_MARKET_IN_PROGRESS` before `16:00 IST`). Watch the **`14:17 UTC` (`19:47 IST`)** run on `2026-12-03` (or run `.venv311/bin/python scripts/update_actuals.py --auto --company "Foodlink F&B Holdings (India)"` after `16:00 IST`).
- **Required Evidence Criteria (if resolved via Tier 2b):**
  - Confirm immutable files under `data/evidence/actuals/`: `_chittorgarh_tier2b.<sha16>.txt`, `_chittorgarh_tier2b.manifest.<timestamp>.json`, `_groww_tier2b.<sha16>.txt`, and `_groww_tier2b.manifest.<timestamp>.json`.
  - Confirm the primary `_chittorgarh_tier2b.manifest.<timestamp>.json` manifest contains:
    - `"verification_status": "VERIFIED_TIER2B_DUAL_SOURCE"`
    - `"outcome_source": "tier2b"`
    - `"snapshot_sha256"` (non-empty SHA-256 matching on-disk `.txt`)
    - `"exchange"` in `("NSE", "BSE")` and `"relative_difference_pct" <= 1.0`.
  - Confirm `scripts/promote_forward_rows.py::validate_evidence` and `scripts/verify_all.py` pass (`0 fail`).

### (i) Mandatory Warning on `v4.3.0-202612` (`1b810ff`)
> [!WARNING]
> **`v4.3.0-202612` (`origin/main` `1b810ff`, preserved in `model/registry.json`) was trained and registered under pre-fix shadow logic and evaluated under pre-`D-140` / `--no-rolling` holdout-leaking logic (`docs/monthly_challenger_comparison.md` in `1b810ff`).** Do **NOT** use `v4.3.0-202612`'s existing metrics or registration metadata for any promotion decision until it has been **re-evaluated under the fixed logic (`opi/retrain.py` `6113553` + `scripts/retrain_challenger.py` `784de2f`)**.

---

## 3. Clean Rollback Plan (`(j)`)

If a post-merge regression requires reverting `main`:
1. Pause all 4 scheduled workflows immediately:
   ```bash
   gh workflow disable daily.yml watchdog.yml monthly_retrain.yml canary.yml
   ```
2. Revert the PR merge commit on `main` using `-m 1` (preserving `main`'s first-parent line prior to the merge):
   ```bash
   git fetch origin main
   git checkout main && git pull --ff-only origin main
   git revert -m 1 <merge_commit_sha>
   ```
3. Verify the reverted tree cleanly before pushing:
   ```bash
   .venv311/bin/python -m pytest -p no:cacheprovider -q
   .venv311/bin/python scripts/verify_all.py
   ```
4. Push the revert commit (`git push origin main`), diagnose and fix the failure in a new remediation branch, and only then re-enable scheduled workflows.
