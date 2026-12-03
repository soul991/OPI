# Branch cleanup inventory

Pre-deletion snapshot of all branch refs after the cleanup PR, against `origin/main` at `23efd015327ac5789aef8a1649f2b612885a580c`. Dates are tip commit dates with UTC offsets. Ahead counts are commits reachable from the tip and absent from main. An ahead count of zero confirms ancestry. The symbolic remote HEAD is omitted.

| Ref | Tip | Commit date | Ancestor | Ahead | Disposition at inventory |
|---|---|---|---|---:|---|
| `refs/heads/codex/accuracy-tracker` | `ea910d9adce482b6cd89952217aa24ed683fa064` | 2026-12-02T16:33:26+05:30 | Yes | 0 | Eligible · recheck before deletion |
| `refs/heads/codex/audit` | `1e19ca4d8ffb50101aadcdbfc827984da9e60fa3` | 2026-11-30T15:17:16Z | Yes | 0 | Keep · outside deletion list |
| `refs/heads/codex/fixes-1` | `8d15aed4657758af92c08082f42df2376633223c` | 2026-12-03T12:40:19+05:30 | Yes | 0 | Eligible · recheck before deletion |
| `refs/heads/codex/full-audit-2026-12` | `7ed76238952174443ff7e35734ae4e6a8fa3bb77` | 2026-12-02T16:33:01+05:30 | Yes | 0 | Eligible · recheck before deletion |
| `refs/heads/codex/ipo-accuracy-tracking` | `2d3375096b5bdfb23bdafb1e1b538822cb302fcc` | 2026-10-17T15:10:20+05:30 | No | 1 | Keep · outside deletion list |
| `refs/heads/codex/post-merge-1` | `6bae906e5df7a4b5199433ecab3fac9f9b47c058` | 2026-12-03T15:26:31+05:30 | Yes | 0 | Eligible · recheck before deletion |
| `refs/heads/feat/phase17-workstreams` | `5154a7fd35a6947b1c7dc24e54377349b56b5524` | 2026-11-04T19:22:57+05:30 | Yes | 0 | Keep · outside deletion list |
| `refs/heads/main` | `23efd015327ac5789aef8a1649f2b612885a580c` | 2026-12-03T15:34:12+05:30 | Yes | 0 | Keep · outside deletion list |
| `refs/heads/phase-27-remediation-1` | `f09e7bb2d441b2a929e587a24dbef30f18e5c4a4` | 2026-12-01T13:55:27+05:30 | Yes | 0 | Eligible · recheck before deletion |
| `refs/heads/phase-28-remediation-2` | `994bceeb50892022abd16b25498e87230b82af4d` | 2026-12-01T14:29:48+05:30 | Yes | 0 | Eligible · recheck before deletion |
| `refs/heads/phase-29-remediation-3` | `e2f347aa1496fe1f651c2511414266a40287dd28` | 2026-12-01T23:27:42+05:30 | Yes | 0 | Eligible · recheck before deletion |
| `refs/heads/phase-30-remediation-4` | `525f64bf6212c961e96202d0ea685dc781d5990e` | 2026-12-02T00:48:08+05:30 | Yes | 0 | Eligible · recheck before deletion |
| `refs/heads/phase-31-merge-prep` | `2e7beea64ca03b6409f19309c953dbf12af95685` | 2026-12-02T01:32:18+05:30 | Yes | 0 | Eligible · recheck before deletion |
| `refs/heads/phase-32-remediation-5` | `9d38b63b567091aa00bb9ff3f8a286800e24b8a8` | 2026-12-02T02:42:47+05:30 | Yes | 0 | Eligible · recheck before deletion |
| `refs/heads/phase-33-remediation-6` | `59e3015838c0c8a4bcc37564d5e81bb7e97b6e8f` | 2026-12-02T12:51:18+05:30 | Yes | 0 | Eligible · recheck before deletion |
| `refs/heads/phase-34-integration` | `6d248e26b2ff6efe8df498168c34f5f7f3dff579` | 2026-12-02T21:25:29+05:30 | Yes | 0 | Eligible · recheck before deletion |
| `refs/remotes/origin/codex/accuracy-tracker` | `ea910d9adce482b6cd89952217aa24ed683fa064` | 2026-12-02T16:33:26+05:30 | Yes | 0 | Eligible · recheck before deletion |
| `refs/remotes/origin/codex/fixes-1` | `8d15aed4657758af92c08082f42df2376633223c` | 2026-12-03T12:40:19+05:30 | Yes | 0 | Eligible · recheck before deletion |
| `refs/remotes/origin/codex/ipo-accuracy-tracking` | `2d3375096b5bdfb23bdafb1e1b538822cb302fcc` | 2026-10-17T15:10:20+05:30 | No | 1 | Keep · outside deletion list |
| `refs/remotes/origin/codex/post-merge-1` | `6bae906e5df7a4b5199433ecab3fac9f9b47c058` | 2026-12-03T15:26:31+05:30 | Yes | 0 | Eligible · recheck before deletion |
| `refs/remotes/origin/feat/phase15-workstreams` | `79869f68ce971388c73cd58b9676441f296b956e` | 2026-10-31T02:44:19+05:30 | Yes | 0 | Keep · outside deletion list |
| `refs/remotes/origin/feat/phase16-workstreams` | `5a1e9f03f4021f82d3a7ed7282ee30f15a685e9f` | 2026-11-02T18:54:49+05:30 | Yes | 0 | Keep · outside deletion list |
| `refs/remotes/origin/feat/phase17-hotfix` | `3295f2d40d2b12c50bfb96cc4ab6fa90794be2e4` | 2026-11-05T03:48:36+05:30 | Yes | 0 | Keep · outside deletion list |
| `refs/remotes/origin/feat/phase17-workstreams` | `5154a7fd35a6947b1c7dc24e54377349b56b5524` | 2026-11-04T19:22:57+05:30 | Yes | 0 | Keep · outside deletion list |
| `refs/remotes/origin/feat/phase20-part1` | `c694b99bda14e4e30d72bf7e770b8ecd8f565e0a` | 2026-11-07T13:51:35+05:30 | Yes | 0 | Keep · outside deletion list |
| `refs/remotes/origin/feat/phase20-part1-defect-update` | `ae307238d0e618ceb7879001b7183aa0f10cc217` | 2026-11-07T14:07:25+05:30 | Yes | 0 | Keep · outside deletion list |
| `refs/remotes/origin/feat/phase20-part2-autopilot` | `18af7981ceb4a2c554fd51e321bf673dec752f8c` | 2026-11-07T20:14:01+05:30 | Yes | 0 | Keep · outside deletion list |
| `refs/remotes/origin/fix/ci-hardening` | `86739597349af05b4ba797b5609cb2cb58600cd2` | 2026-10-24T21:41:36Z | Yes | 0 | Keep · outside deletion list |
| `refs/remotes/origin/fix/dashboard-freshness-and-publish` | `5ca8fa85bba7f0cf8923121676140fdc8bd2232a` | 2026-11-08T03:12:33+05:30 | Yes | 0 | Keep · outside deletion list |
| `refs/remotes/origin/fix/gitignore-challengers-joblib` | `c7671b27d75be47d8d3838cc1a66b6a6798dfef5` | 2026-11-07T22:02:57+05:30 | Yes | 0 | Keep · outside deletion list |
| `refs/remotes/origin/fix/phase20-part2-corrections` | `3b5c2fdf4b0ec9dda03b8ee484942a54e9ae84c6` | 2026-11-07T21:47:59+05:30 | Yes | 0 | Keep · outside deletion list |
| `refs/remotes/origin/fix/phase20-part2-final-verifications` | `b9d31b193ba3dd325887781c0d2727785678403c` | 2026-11-07T22:52:23+05:30 | Yes | 0 | Keep · outside deletion list |
| `refs/remotes/origin/fix/phase20-step0-d112` | `22d2ad40c6a7d085f85f2664bcfe28d3a5238bbb` | 2026-11-07T18:11:26+05:30 | No | 1 | Keep · outside deletion list |
| `refs/remotes/origin/fix/retrain-workflow-and-tests` | `31102c3cd15f3e2dd80ceee89698008b670684da` | 2026-11-07T21:54:24+05:30 | Yes | 0 | Keep · outside deletion list |
| `refs/remotes/origin/fix/test-dashboard-pending-empty-case` | `b2abb9aba9022ba86789a506a10a71d420f59cdb` | 2026-11-07T18:18:18+05:30 | No | 1 | Keep · outside deletion list |
| `refs/remotes/origin/fix/watchdog-token-and-fallback` | `f923c2fe519aa4a5bf2836a3ab08064a624f02a8` | 2026-10-26T22:00:38Z | Yes | 0 | Keep · outside deletion list |
| `refs/remotes/origin/local-work-2026-10-20` | `4e3fa7863414aad7e56d79d1000873e101d19a59` | 2026-10-20T10:59:55+05:30 | No | 1 | Keep · outside deletion list |
| `refs/remotes/origin/main` | `23efd015327ac5789aef8a1649f2b612885a580c` | 2026-12-03T15:34:12+05:30 | Yes | 0 | Keep · outside deletion list |
| `refs/remotes/origin/phase-34-integration` | `6d248e26b2ff6efe8df498168c34f5f7f3dff579` | 2026-12-02T21:25:29+05:30 | Yes | 0 | Eligible · recheck before deletion |
| `refs/remotes/origin/phase19-workstreams` | `463ce32bd0017412f1071843d013c5d0bd755644` | 2026-11-07T02:54:23+05:30 | Yes | 0 | Keep · outside deletion list |
| `refs/remotes/origin/retrain/challenger-20261103-214459` | `e08460347defa68c8454f95ff2cdc395054248fb` | 2026-11-03T21:44:59Z | No | 1 | Keep · outside deletion list |
| `refs/remotes/origin/retrain/challenger-20261104-224119` | `6376a27b52fc941360d00aa6d154e688dbefef92` | 2026-11-04T22:41:19Z | Yes | 0 | Keep · outside deletion list |
| `refs/remotes/origin/workstream-a` | `5ad6b65597315d8e536f5f1ba236e7f7409ed545` | 2026-11-06T16:04:51+05:30 | Yes | 0 | Keep · outside deletion list |

## Remote branches retained

Paths are the net changes from the merge base to each tip, with rename detection disabled. A merged branch contributes no unique files.

### codex/ipo-accuracy-tracking

1 unique commit(s), 12 changed path(s).

```text
README.md
codex shit/MANIFEST.md
codex shit/REPORT.md
dashboard/index.html
new_ipo.csv
opi/actuals.py
opi/log.py
opi/report.py
opi/run_daily.py
predictions/champion_replay_v4.0.0-champion.csv
predictions/prediction_log.csv
scripts/update_actuals.py
```

### feat/phase15-workstreams

0 unique commit(s), 0 changed path(s).

### feat/phase16-workstreams

0 unique commit(s), 0 changed path(s).

### feat/phase17-hotfix

0 unique commit(s), 0 changed path(s).

### feat/phase17-workstreams

0 unique commit(s), 0 changed path(s).

### feat/phase20-part1

0 unique commit(s), 0 changed path(s).

### feat/phase20-part1-defect-update

0 unique commit(s), 0 changed path(s).

### feat/phase20-part2-autopilot

0 unique commit(s), 0 changed path(s).

### fix/ci-hardening

0 unique commit(s), 0 changed path(s).

### fix/dashboard-freshness-and-publish

0 unique commit(s), 0 changed path(s).

### fix/gitignore-challengers-joblib

0 unique commit(s), 0 changed path(s).

### fix/phase20-part2-corrections

0 unique commit(s), 0 changed path(s).

### fix/phase20-part2-final-verifications

0 unique commit(s), 0 changed path(s).

### fix/phase20-step0-d112

1 unique commit(s), 4 changed path(s).

```text
DEFECTS.md
opi/actuals.py
tests/fixtures/real_chittorgarh_bls_polymers.html
tests/test_actuals_manifest.py
```

### fix/retrain-workflow-and-tests

0 unique commit(s), 0 changed path(s).

### fix/test-dashboard-pending-empty-case

1 unique commit(s), 1 changed path(s).

```text
tests/test_dashboard.py
```

### fix/watchdog-token-and-fallback

0 unique commit(s), 0 changed path(s).

### local-work-2026-10-20

1 unique commit(s), 79 changed path(s).

```text
app/main.py
dashboard/index.html
data/evidence/research/run_20261016_220958_hd-fire-prot/close-date.html
data/evidence/research/run_20261016_220958_hd-fire-prot/debt-equity.html
data/evidence/research/run_20261016_220958_hd-fire-prot/exchange.html
data/evidence/research/run_20261016_220958_hd-fire-prot/fresh-issue-pct.html
data/evidence/research/run_20261016_220958_hd-fire-prot/gmp-as-of-date.html
data/evidence/research/run_20261016_220958_hd-fire-prot/gmp-pct.html
data/evidence/research/run_20261016_220958_hd-fire-prot/india-vix.html
data/evidence/research/run_20261016_220958_hd-fire-prot/issue-price.html
data/evidence/research/run_20261016_220958_hd-fire-prot/issue-size-cr.html
data/evidence/research/run_20261016_220958_hd-fire-prot/listing-date.html
data/evidence/research/run_20261016_220958_hd-fire-prot/lot-size.html
data/evidence/research/run_20261016_220958_hd-fire-prot/nifty-30d-return.html
data/evidence/research/run_20261016_220958_hd-fire-prot/ofs-pct.html
data/evidence/research/run_20261016_220958_hd-fire-prot/open-date.html
data/evidence/research/run_20261016_220958_hd-fire-prot/pe-ratio.html
data/evidence/research/run_20261016_220958_hd-fire-prot/peer-median-pe.html
data/evidence/research/run_20261016_220958_hd-fire-prot/recent-ipo-avg-gain.html
data/evidence/research/run_20261016_220958_hd-fire-prot/sector.html
data/evidence/research/run_20261016_220958_hd-fire-prot/sub-nii.html
data/evidence/research/run_20261016_220958_hd-fire-prot/sub-qib.html
data/evidence/research/run_20261016_220958_hd-fire-prot/sub-retail.html
data/evidence/research/run_20261016_220958_hd-fire-prot/sub-total.html
data/evidence/research/run_20261016_220959_hd-fire-prot/close-date.html
data/evidence/research/run_20261016_220959_hd-fire-prot/debt-equity.html
data/evidence/research/run_20261016_220959_hd-fire-prot/exchange.html
data/evidence/research/run_20261016_220959_hd-fire-prot/fresh-issue-pct.html
data/evidence/research/run_20261016_220959_hd-fire-prot/gmp-as-of-date.html
data/evidence/research/run_20261016_220959_hd-fire-prot/gmp-pct.html
data/evidence/research/run_20261016_220959_hd-fire-prot/india-vix.html
data/evidence/research/run_20261016_220959_hd-fire-prot/issue-price.html
data/evidence/research/run_20261016_220959_hd-fire-prot/issue-size-cr.html
data/evidence/research/run_20261016_220959_hd-fire-prot/listing-date.html
data/evidence/research/run_20261016_220959_hd-fire-prot/lot-size.html
data/evidence/research/run_20261016_220959_hd-fire-prot/nifty-30d-return.html
data/evidence/research/run_20261016_220959_hd-fire-prot/ofs-pct.html
data/evidence/research/run_20261016_220959_hd-fire-prot/open-date.html
data/evidence/research/run_20261016_220959_hd-fire-prot/pe-ratio.html
data/evidence/research/run_20261016_220959_hd-fire-prot/peer-median-pe.html
data/evidence/research/run_20261016_220959_hd-fire-prot/recent-ipo-avg-gain.html
data/evidence/research/run_20261016_220959_hd-fire-prot/sector.html
data/evidence/research/run_20261016_220959_hd-fire-prot/sub-nii.html
data/evidence/research/run_20261016_220959_hd-fire-prot/sub-qib.html
data/evidence/research/run_20261016_220959_hd-fire-prot/sub-retail.html
data/evidence/research/run_20261016_220959_hd-fire-prot/sub-total.html
data/evidence/research/run_20261016_221001_hd-fire-prot/close-date.html
data/evidence/research/run_20261016_221001_hd-fire-prot/debt-equity.html
data/evidence/research/run_20261016_221001_hd-fire-prot/exchange.html
data/evidence/research/run_20261016_221001_hd-fire-prot/fresh-issue-pct.html
data/evidence/research/run_20261016_221001_hd-fire-prot/gmp-as-of-date.html
data/evidence/research/run_20261016_221001_hd-fire-prot/gmp-pct.html
data/evidence/research/run_20261016_221001_hd-fire-prot/india-vix.html
data/evidence/research/run_20261016_221001_hd-fire-prot/issue-price.html
data/evidence/research/run_20261016_221001_hd-fire-prot/issue-size-cr.html
data/evidence/research/run_20261016_221001_hd-fire-prot/listing-date.html
data/evidence/research/run_20261016_221001_hd-fire-prot/lot-size.html
data/evidence/research/run_20261016_221001_hd-fire-prot/nifty-30d-return.html
data/evidence/research/run_20261016_221001_hd-fire-prot/ofs-pct.html
data/evidence/research/run_20261016_221001_hd-fire-prot/open-date.html
data/evidence/research/run_20261016_221001_hd-fire-prot/pe-ratio.html
data/evidence/research/run_20261016_221001_hd-fire-prot/peer-median-pe.html
data/evidence/research/run_20261016_221001_hd-fire-prot/recent-ipo-avg-gain.html
data/evidence/research/run_20261016_221001_hd-fire-prot/sector.html
data/evidence/research/run_20261016_221001_hd-fire-prot/sub-nii.html
data/evidence/research/run_20261016_221001_hd-fire-prot/sub-qib.html
data/evidence/research/run_20261016_221001_hd-fire-prot/sub-retail.html
data/evidence/research/run_20261016_221001_hd-fire-prot/sub-total.html
data/research_runs/run_20261016_220958_hd-fire-prot.json
data/research_runs/run_20261016_220959_hd-fire-prot.json
data/research_runs/run_20261016_221001_hd-fire-prot.json
new_ipo.csv
opi/collect.py
opi/research_agent.py
predictions/run_log.csv
pyproject.toml
requirements.txt
scripts/log_prediction.py
tests/test_actuals_offline.py
```

### main

0 unique commit(s), 0 changed path(s).

### phase19-workstreams

0 unique commit(s), 0 changed path(s).

### retrain/challenger-20261103-214459

1 unique commit(s), 3 changed path(s).

```text
data/ipo_master.csv
data/promotions.csv
docs/monthly_challenger_comparison.md
```

### retrain/challenger-20261104-224119

0 unique commit(s), 0 changed path(s).

### workstream-a

0 unique commit(s), 0 changed path(s).


## Publication and verification

The primary cleanup PR merged as `23efd015327ac5789aef8a1649f2b612885a580c`. Its automatic verification job passed in 3m47s after a fresh local run of 857 tests and an independent result of 115 passes, one historical GMP warning and zero failures. [PR #51 check](https://github.com/soul991/OPI/actions/runs/47081580249/job/144166633363)

The snapshot predates creation of the follow-up branch `codex/branch-cleanup-inventory`. That branch publishes this file and is outside the deletion list. At its merge commit, its tip becomes an ancestor of main with zero unique commits and files. Deletions are subject to a fresh open-PR check and local/remote tip comparison at execution time.
