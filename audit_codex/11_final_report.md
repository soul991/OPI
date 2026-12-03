# OPI audit remediation closeout

3 December 2026. All three PRs landed on `main` as two-parent merge commits. The final remote tree matches the fresh-clone test tree exactly. Of the 20 audit findings, 11 received their planned fix, eight require owner action or a decision, and one retains the existing master ordering. The daily tracker workflow also landed. This post-merge report is local to the workspace.

## Merge record and verification

| PR | Merge on main | Verification |
|---|---|---|
| [#48 · Phases 27–34](https://github.com/soul991/OPI/pull/48) | `98a40c19e361ebc226e855a0a3d97df0ca8253f5` | 826 tests passed in the trial, on the integrated branch, and on a fresh clone after merge. Independent verification gave 115 passes, one warning and zero failures on the trial tree. The original Phase 34 tip `bccde24` is an ancestor of main. |
| [#49 · Audit and accuracy tracker](https://github.com/soul991/OPI/pull/49) | `92663dcfd98090b70bbeacf5f76c02ef407988ad` | 835 tests passed on the trial merge. The diff added only audit documents, the tracker generator and its tests, and the two requested prediction outputs. |
| [#50 · Audit fixes and daily tracker](https://github.com/soul991/OPI/pull/50) | `a12f2bf8a4d4902eab363698cb061d8d865ce9f7` | 849 tests passed before incorporating the evidence update. On the integrated head `8d15aed4657758af92c08082f42df2376633223c`, a fresh Python 3.11 installation using `pip install --require-hashes -r requirements.lock` passed all 849 tests in 112.88 s. Independent verification gave 115 passes, one warning and zero failures. Its two pytest runs each passed all 849 tests. |

Each full pytest run reported 29 warnings. The independent verifier’s single warning was the empty historical `gmp_sourced.csv` after the historical backfill was reverted. All three PRs had an empty GitHub check rollup at merge. The test counts above come from local runs. The last scratch trial against `0c0b6b4` produced the tested tree. GitHub reported PR #50 clean and mergeable, and its 23 paths matched the reviewed diff.

The monthly scheduled audit has read access to repository contents and write access to issues. The commands using `--execute` and `git push` are confined to the manual job gated by `workflow_dispatch` and the `model-promotion` environment. The owner reported the workflow disabled. No workflow activation, dispatch or settings inspection was performed.

## Verified market evidence baseline

`572ebed` changed the alert ledger before the Phase 34 merge. After PR #49, `3b60434` changed only `predictions/alerts_sent.csv`. The next commit, `0c0b6b4e69e3dc4e106cc8f5dee52e4625c366cc`, paused integration until its new market evidence was verified. Its author and committer were `github-actions[bot]`. Its subject was `chore(auto): update alert state and preview logs [stage: preview] [skip ci]`.

That commit modified `predictions/alerts_sent.csv` and `predictions/preview_log.csv` and added exactly the following files under `data/evidence/market/`. Git history showed no earlier change to either path. Both have mode 100644 and effective attributes `binary: set` and `text: unset`.

- `2026-12-03_market_macro.c7a8ab273f494c35.raw`
- `2026-12-03_market_macro.manifest.20261203T061648767208Z.json`

The manifest parsed as JSON. Its `snapshot_file` matched the raw basename, and `snapshot_sha256` matched SHA-256 over the 275 committed bytes, `c7a8ab273f494c352dadccce21f9097853502f318dd0ae65f846553ad2bfbc94`. The first 16 hex digits match the raw filename. The complete raw file contains 11 lines of market-data JSON.

```json
{
  "as_of_date": "2026-12-03",
  "window_start": "2026-10-04",
  "window_end": "2026-12-04",
  "nifty_close": 25580.599609375,
  "nifty_30d_ago_close": 23810.849609375,
  "nifty_30d_return": 7.43,
  "india_vix": 15.5,
  "recent_ipo_avg_gain": 18.02,
  "source": "yfinance"
}
```

## Final disposition of the fix plan

| Finding | Final status | Result or remaining decision |
|---|---|---|
| OPI-01 | FIX delivered in #48 | Scheduled and manual promotion permissions are separated. The environment protection is an owner action. |
| OPI-02 | FIX delivered, approval pending | `b401630` documents the 74/149 calibration overlap and proposes a floor of 30 verified forward results. A new independent cohort still needs owner approval. |
| OPI-03 | FIX delivered | `fd07916` requires a matching verified manifest and snapshot hash before sending a listing alert. Missing or corrupt evidence suppresses the alert. |
| OPI-04 | FIX delivered | `80f654a` labels the 12-outcome verified cohort as the headline and the 13-outcome figure as the historical comparison. |
| OPI-05 | FIX delivered | `a30676f` retires the holdout-overwriting training entry point. Daily and notify jobs require the registered champion. |
| OPI-06 | OWNER | Verify the source units of the HDFC subscription row before deciding on correction or quarantine. |
| OPI-07 | FIX delivered | `2aa167b` reserves the issuer and stage atomically before delivery. An uncertain send retains its claim for reconciliation. |
| OPI-08 | FIX delivered | `64f73a4` stages notification outcomes, evidence, run logs and delivery state together. |
| OPI-09 | OWNER | Approve and test a separate dependency migration, including Pillow and soupsieve compatibility. |
| OPI-10 | FIX delivered | `4f83384` corrects the champion training cutoff and explains the replay overlap. |
| OPI-11 | OWNER | Decide how to handle sparse historical windows before changing evaluation coverage or model inputs. |
| OPI-12 | FIX delivered | `b6b14d5` propagates an exhausted delivery failure to the workflow failure handler. |
| OPI-13 | OWNER | Decide on production egress controls or a transport change that binds DNS resolution to the connection. |
| OPI-14 | FIX delivered | `2247c9d` checks the effective gain against the verified opening and issue price during eligibility and again before writing. |
| OPI-15 | OWNER | The accepted legacy rounding exception remains in place. Any correction requires an owner decision. |
| OPI-16 | WONTFIX | Master ordering preserves provenance and index references. Time-window consumers must sort their input. |
| OPI-17 | FIX delivered | `0f45fa6` checks README provider and workflow-secret documentation and corrects the offline mock example. |
| OPI-18 | OWNER | Inspect the deployed Catalyst function permissions and production run history. |
| OPI-19 | OWNER | Establish the intended Vidya Wires listing venue before deciding on a correction. |
| OPI-20 | OWNER | Privately identify the historical chat ID and decide whether it needs replacement. |
| Daily tracker | Delivered | `4fe22bd` rebuilds the tracker after daily capture, shares the writer group, and caps normal push attempts at three. A regression test checks ordering, staging, gating and retries. |

The new regressions were exercised before and after their respective fixes. Delivery tests used mocks. No live Telegram delivery, exchange or provider API check, model retraining, promotion or production deployment verification was performed. Separate runners rely on the shared writer group and persisted claims. A runner lost after a send and before it publishes its claim still requires chat reconciliation.

## Owner-only actions

1. In the GitHub repository, open **Settings → Environments → New environment**, enter `model-promotion`, and choose **Configure environment**. Under deployment protection rules, enable **Required reviewers**, select the designated reviewer or team, and save. If the environment already exists, open it and verify the saved rule.
2. Only after confirming that protection, open **Actions → Monthly Retraining & Autopilot Model Evaluation → Enable workflow**. Enabling the schedule is the owner’s decision.
3. Open the Telegram bot chat and `predictions/alerts_sent.csv` from the same period. Match each recent alert in both directions by issuer, stage and send time. Record duplicates, missing deliveries and chat messages without ledger rows. For an uncertain claim, also compare the claim file and run log before deciding whether to release it.
4. In Catalyst, select **Production**, open the function that dispatches `notify.yml`, and inspect its effective permissions and recent logs. In **Job Scheduling → execution history**, compare the invocation time, stage and dispatch HTTP status with the corresponding existing GitHub Actions run.
5. After **16:00 IST on 3 December 2026**, open `data/evidence/actuals/` on the latest `main`. Locate the Foodlink F&B `_chittorgarh_tier2b.manifest.<timestamp>.json` for the 3 December listing. Confirm the issuer, date and exact `verification_status` of `VERIFIED_TIER2B_DUAL_SOURCE`. Record the filename and commit, or record the missing or differing result.
6. Review `docs/evaluation_policy.md`. Approve or edit its treatment of calibration overlap, pre-listing eligibility, headline and comparison cohorts, and the minimum 30 verified outcomes before promotion. Record the decision and date.
