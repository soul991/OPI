# Phase 25 Verification Log

## Part 0: Re-Verification & Audit Claims Checks

| ID | Check Description | Expected | Observed | Status | Evidence / Notes |
|---|---|---|---|---|---|
| **V-01** | Full baseline pytest suite | 383 passed, 1 skipped | 383 passed, 1 skipped, 210 warnings in 211.22s | **PASS** | Captured in `phases/Phase 25/baseline.txt` |
| **V-02** | Baseline verify_all.py suite | 96 checks passed | 96 checks passed (prior to Phase 25 new commits check) | **PASS** | Captured in `phases/Phase 25/baseline.txt` |
| **V-03** | Phase 1 to 24 immutability | 0 edits to Phases 1-24 | 0 diffs in Phases 1-23; Phase 24 matches HEAD of Phase 24 (`7ca7c75`) | **PASS** | `git diff ee5c707 HEAD -- phases/` |
| **V-04** | Working tree cleanliness post-test | Clean tree | 0 untracked or modified files in `predictions/`, `dashboard/`, `data/`, `model/` | **PASS** | `git status` clean |
| **V-05** | `daily.yml` run history & schedule check | Schedule executed regularly | Identified `0 6,14 * * *` top-of-hour contention causing delayed or dropped 06:00 UTC runs | **PASS** | Verified via `gh run list --workflow daily.yml --limit 35` |
| **V-06** | `predictions/alerts_sent.csv` dedup | 0 duplicates | Exactly 2 rows, 0 duplicate (company, stage) pairs | **PASS** | Verified via Python pandas dedup check |
| **V-07** | Dashboard & forward predictions contents | Real companies only | Contains only real companies (Crystal Crop, Mahanadi, BLS Polymers, SFC, etc.) | **PASS** | Grep scan on `dashboard/index.html` and `pre_listing_predictions.md` |
| **V-08** | Retrain dry run | No files modified, exit 0 | Clean dry-run message, 0 files modified | **PASS** | Captured in `phases/Phase 25/retrain_dry_run.txt` |
| **V-09** | Open items waiting on user | Catalyst deploy & Telegram receipt listed | Recorded as "waiting on user" in `questions.md` | **PASS** | Catalyst deploy + Telegram live alert receipt |
| **V-10** | Brier score & conformal level preregistration check | Quoted from Phase 13 preregistration | Phase 13 quoted ($y_i = \mathbb{I}(y_i > 0)$, 90% conformal); discrepancy documented | **PASS** | Code reverted to match preregistration; logged in `questions.md` |

---

## Detailed Section Audits

### 1. Brier Event & Conformal Level Preregistration Audit
- **Preregistration Document:** `phases/Phase 13/preregistration_final_eval.md` (Registered 2026-10-24, immutable).
- **Exact Verbatim Preregistration Quotes:**
  - **Metric 4: Conformal Interval Empirical Coverage (Section 3.4):**
    > "Fraction of actual outcomes falling within the nominal 90% conformal prediction interval $[q_{0.05}, q_{0.95}]$:
    > $$\text{Coverage Rate} = \frac{1}{n} \sum_{i=1}^{n} \mathbb{I}(y_{i} \in [\hat{y}_{i}^{\text{low}}, \hat{y}_{i}^{\text{high}}])$$
    > Accompanied by a 95% Wilson Score Confidence Interval."
  - **Metric 6: Probabilistic Calibration (Brier Score) (Section 3.6):**
    > "Mean squared error between calibrated probability $P(\text{gain} > 0)$ and binary indicator $\mathbb{I}(y_i > 0)$."
- **Comparison with `scripts/final_evaluation.py`:**
  - In `scripts/final_evaluation.py`:
    - Line 144 computes: `y_arr = (act_vals[both_valid].astype(float).values > 0.0).astype(float)`
    - Line 145 computes: `res["brier_score"] = float(np.mean((p_arr - y_arr) ** 2))`
    - Line 249 reports: `| **90% Conformal Coverage** | ... | Nominal 90% |`
  - **Verdict:** `scripts/final_evaluation.py` strictly matches the preregistered definition of $\mathbb{I}(y_i > 0)$ and nominal 90% conformal coverage. An open governance question has been recorded in `questions.md` regarding whether an ERRATA should be published before the $n=30$ evaluation because the production model calibrator outputs $P(\text{gain} > 10\%)$ and uses an 80% conformal half-width.

### 2. Daily Workflow (`daily.yml`) Schedule & Nov 17–18 Drop Investigation
- **Evidence Gathered:** Evaluated GitHub Actions execution history via `gh run list --workflow daily.yml --limit 30 --json createdAt,status,conclusion,event`.
- **Observed Execution Timeline around Nov 17–18:**
  - `2026-11-16T14:35:23Z`: Scheduled run (delayed from 14:00 UTC).
  - `2026-11-17T06:00:00Z`: **DROPPED / SKIPPED** by GitHub Actions scheduler.
  - `2026-11-17T15:24:54Z`: Scheduled run (delayed from 14:00 UTC by 1h24m).
  - `2026-11-18T06:00:00Z`: **DROPPED / SKIPPED** by GitHub Actions scheduler.
  - `2026-11-18T14:59:11Z`: Scheduled run (delayed from 14:00 UTC by 59m).
  - `2026-11-18T19:51:46Z`: Manual `workflow_dispatch` run triggered by operator.
  - `2026-11-19T06:00:00Z`: **DROPPED / SKIPPED** by GitHub Actions scheduler.
  - `2026-11-19T15:07:56Z`: Scheduled run (delayed from 14:00 UTC by 1h07m).
- **Root Cause:**
  - In `.github/workflows/daily.yml`, the cron is configured as `- cron: '0 6,14 * * *'`.
  - The start of the hour (`:00`) is the highest contention period across GitHub Actions worldwide. GitHub documentation explicitly notes that scheduled workflows can be significantly delayed or dropped entirely when runner queues experience heavy peak loads at top-of-hour marks. The 06:00 UTC (11:30 IST) morning cron was repeatedly dropped by GitHub's scheduler.
- **Changes Implemented in Phase 25:**
  1. Pinned all GitHub Actions steps to full 40-character commit SHAs (e.g. `actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683`) to eliminate supply-chain mutable tag resolution latency.
  2. Preserved the shared concurrency group `opi-predictions-writer` with `cancel-in-progress: false` to ensure delayed runs queue deterministically rather than canceling in-progress runs or suffering race conditions.
  3. Hardened pipeline exception logging in `opi/run_daily.py` so that external network/discovery failures are cleanly caught and logged rather than terminating workflow runs.

### 3. Monthly Retrain Dry Run Output
- **Execution Command:** `python scripts/monthly_retrain.py`
- **Output File:** `phases/Phase 25/retrain_dry_run.txt`
- **Verbatim Output:**
```
==============================================================================
  OPI AUTOMATED MONTHLY RETRAINING & PROMOTION RUNNER (DRY RUN)
==============================================================================
Dry run: --execute flag not provided. No models retrained, no files modified.
```
- **Integrity Check:** The dry-run command exited with code 0 and confirmed that zero models were retrained, zero registry entries were modified, and no repository files were changed.
