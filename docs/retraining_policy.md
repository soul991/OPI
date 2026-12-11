# Retraining Governance & Champion-Challenger Policy

> Governs model retraining, validation standards, and promotion workflows for the OPI system.  
> Automatic registration, champion replacement, or any training before the reserved forward cohort is complete is prohibited. The isolated one-time artifact fit below does not register or promote a model.

---

## 1. Retraining Triggers & Cadence

A model retraining cycle may only be triggered if at least one of the following conditions is satisfied:

1. **Sample Threshold Trigger**: At least **30 newly completed forward test IPOs** have accumulated in `predictions/prediction_log.csv` with verified post-listing actuals.
2. **Quarterly Calendar Trigger**: A scheduled quarterly review cycle has elapsed, provided at least 15 new verified IPO records have been added to the master dataset.

Ad-hoc, event-driven, or single-issue retraining is explicitly forbidden to prevent overfitting to idiosyncratic market events.

---

## 2. Data Ingestion Standards for Training Sets

Before any new forward test rows can be incorporated into training partitions:

1. **Evidence Standard Compliance**: Every new row must possess a verified primary source URL, page date, access date, and saved snapshot under `data/evidence/` (Protocol Section 4).
2. **Independent Audit**: 100% of newly ingested rows must pass `scripts/verify_all.py` data hygiene checks (no duplicates, no date violations, plausible price ratios, no data leakage).
3. **Registry Logging**: Newly ingested batches must be committed with explicit notes detailing the date range and verified counts.

---

## 3. Champion vs. Challenger Protocol

When retraining is triggered, the new model is designated as a **Challenger** and evaluated against the active **Champion** (`scripts/retrain_challenger.py`):

1. **Holdout Isolation & Strict Out-of-Sample Intersection (`D-140`)**:
   - All `data/ipo_holdout_test.csv` rows are strictly excluded prior to training, calibration, tuning, or evaluation.
   - Both the active Champion (using its registered `training_window` end date in `model/registry.json`) and the Challenger are evaluated strictly after each model's own last training date ($\text{listing\_date} > \max(\text{champ\_train\_end}, \text{chall\_train\_end})$).
   - Both models are compared strictly on the identical intersected set of eligible out-of-sample rows, and the evaluated sample count $n$ is always reported. Under walk-forward evaluation (`rolling=True`), only post-cutoff quarters are evaluated against pre-fold Challenger fits; `--no-rolling` executes a single static pre/post-cutoff split strictly past $\max(\text{champ\_train\_end}, \text{chall\_train\_end})$.
   - If fewer than $20$ paired out-of-sample rows remain ($n < 20$, matching Section 6), evaluation fails closed as `insufficient data (n=...)` (`DO NOT PROMOTE`) without lowering any promotion threshold.
2. **Paired Statistical Comparison**:
   - Resampling: 2,000 paired bootstrap iterations with a fixed random seed (`seed = 42`).
   - Difference metric: $\Delta\text{MAE} = \text{MAE}_{\text{Challenger}} - \text{MAE}_{\text{Champion}}$.
   - Confidence interval: 95% empirical bootstrap percentile interval $[CI_{2.5\%}, CI_{97.5\%}]$.
3. **Calibration & Coverage Benchmarks**:
   - Expected Calibration Error (ECE): Challenger Equal-Frequency ECE must not exceed Champion ECE by more than 0.01.
   - Brier Score Loss: Challenger must demonstrate equal or lower mean squared probability error (parity ceiling $\text{Brier}_{\text{Chall}} \le \text{Brier}_{\text{Champ}} + 0.005$ in automated checks).
   - Conformal Coverage: Empirical coverage at nominal 80% level must remain within $[75.0\%, 95.0\%]$ on pooled issues and not deteriorate on tail pops ($> 50\%$ gain). Challenger coverage must use Challenger's own 80% calibration residual quantile computed from its held-out calibration split (or report `"not computed"` when calibration is unavailable, failing closed); Champion's `conformal_half_width_80` must never be reused for Challenger.

---

## 4. Promotion Criteria

A Challenger model is approved for promotion to Champion **if and only if** all of the following conditions are met:

1. **Non-Inferior Point Accuracy**: The 95% bootstrap difference interval $[\Delta\text{MAE}_{2.5\%}, \Delta\text{MAE}_{97.5\%}]$ does **not exclude zero in the wrong direction** (i.e. the upper bound must not indicate statistically significant degradation: $\Delta\text{MAE}_{97.5\%} \le +0.50\%$).
2. **Calibration Safeguard**: Platt-calibrated probabilities do not exhibit over-confidence at boundaries ($P \in [0.10, 0.85]$ guidance holds).
3. **No Automatic Promotion**: Evaluation scripts (including `scripts/retrain_challenger.py` and scheduled runs of `.github/workflows/monthly_retrain.yml`) produce comparison reports and read-only audits only; promotion requires explicit human verification via manual `workflow_dispatch` approval in the `model-promotion` GitHub Environment and Pull Request review onto `main` (see `docs/audits/governance_decision_D-156.md`).

---

## 5. Promotion Procedure

When promotion criteria are satisfied:

1. **Version Assignment**: Assign a new semantic model version identifier (e.g. `v5.0.0-champion` or `v4.X.0-YYYYMM` for prospective shadow promotions).
2. **Registry Update**: Update `model/registry.json` recording:
   - `model_version`
   - SHA-256 hash of training data + code + hyperparameter configuration
   - Date of creation and training window
   - Set `"champion": true` on the new version and `"champion": false` on the retired model.
3. **Artifact Persistence**: Save the new artifact under `model/` (e.g. `model/ipo_model_v5.joblib` or `model/challengers/v4.X.0-YYYYMM.joblib`). Never overwrite historical joblib artifacts.
4. **Dashboard, Errata & PR Review**: Document the model version transition in `dashboard/` and submit all updates to `main` via a Pull Request (`gh pr create`) after passing `pytest -q` and `scripts/verify_all.py`.

---

The independent cohort defined in [the evaluation policy](evaluation_policy.md) gates every monthly training or promotion run, including temporary model fits. Historical paired-window diagnostics retain their 20-row minimum.

## 6. Governance Alignment & Controlled Cloud Retraining Addendum (Updated 2026-12-01, D-156)

Following Audit Finding `A08` and Governance Decision `D-156` (`docs/audits/governance_decision_D-156.md`), this section supersedes the 2026-11-07 direct-push autopilot addendum (`Phase 20`) and enforces **Option 2 (Scheduled Read-Only Audit + Manual Environment-Gated PR Promotion)**:

1. **Scheduled Monthly Shadow Audit (Strictly Read-Only)**: On the 1st of every month at `00:17 UTC`, `.github/workflows/monthly_retrain.yml` job `monthly-shadow-audit` runs with minimal read-only repository permissions (`contents: read`, plus `issues: write` only for failure alerts). It executes:
   - `python scripts/promote_forward_rows.py` (dry-run forward row audit, no `--apply`),
   - `python -m opi.retrain` (dry-run shadow training in an ephemeral temp directory + `evaluate_shadow_promotions(execute=False)`),
   - `python scripts/retrain_challenger.py --no-rolling --report /tmp/monthly_challenger_comparison.md`,
   - `python -m pytest -q` and `python scripts/verify_all.py`,
   uploading the dry-run audit and challenger comparison report as workflow artifacts. Scheduled runs NEVER invoke `--apply` or `--execute`, NEVER modify `data/` or `model/registry.json`, and NEVER push to `main`.
2. **Dual-Scoring**: Every newly discovered IPO continues to be scored prospectively prior to listing by the active champion and by verified registered shadow models (SHA-256 checked before loading). All prospective estimates are recorded in `predictions/model_versions.csv`.
3. **Prospective Promotion Safeguards**: During an approved promotion evaluation, a shadow model may be elevated to `active_champion` if and only if ALL of the following criteria are met on paired prospective forward predictions:
   - All 30 reserved IPOs verified and scored by both models prior to listing.
   - Models are never evaluated on rows they were trained on or on holdout rows (`data/ipo_holdout_test.csv`).
   - Paired point estimate $\Delta\text{MAE} = \text{MAE}_{\text{candidate}} - \text{MAE}_{\text{champion}} < 0$.
   - 95% paired bootstrap interval (2,000 resamples, seed 42) upper bound $\le +0.5$ percentage points.
   - Candidate Brier score not worse than champion by $> 0.005$, Equal-Frequency ECE delta $\le 0.01$, and conformal 80% coverage $\ge 75\%$ policy floor.
   - Cooldown period: At least 60 days have elapsed since the prior model promotion.
4. **Promotion Logging**: During approved `--execute` runs, evaluation outcomes (`NOT_ENOUGH_PAIRS`, `KEEP`, `PROMOTE`) are logged to `model/promotions_log.csv` (unless a fail-closed SHA-256 integrity failure occurred). Dry-run audits never write `model/promotions_log.csv`.
5. **Manual Environment Gate & Pull Request Promotion (Zero Direct CI Push to `main`)**: Execution of row promotion (`python scripts/promote_forward_rows.py --apply`), shadow registration, and prospective champion promotion (`OPI_PROMOTION_APPROVED=1 python -m opi.retrain --execute`) occurs ONLY in `.github/workflows/monthly_retrain.yml` job `model-promotion`, which is gated by `if: github.event_name == 'workflow_dispatch'` and GitHub Environment `model-promotion` (requiring human reviewer approval). Upon passing `pytest -q` and `scripts/verify_all.py`, the job commits to a dedicated automation branch and opens a Pull Request onto `main` via `gh pr create` (including the `promote_forward_rows.py` dry-run rejection summary in the PR body). Direct CI pushes to `main` from `monthly_retrain.yml` are strictly prohibited.
6. **Defense-in-Depth Execution Gate (`opi/retrain.py`)**: `python -m opi.retrain` defaults to strictly read-only dry-run mode (never modifying `model/registry.json`, `model/challengers/`, or `model/promotions_log.csv`). Passing `--execute` enforces `validate_execute_environment()`: it refuses execution (`RuntimeError` / exit code `1`) whenever `GITHUB_EVENT_NAME=schedule` (even if `OPI_PROMOTION_APPROVED=1` is set) or unless `OPI_PROMOTION_APPROVED=1` is explicitly set.


## 7. One-time reserved-cohort challenger artifact

The first 30 mainboard listing slots after 4 December 2026 still follow the
[independent cohort policy](evaluation_policy.md). Daily automation already
maintains [one model-performance CSV](../predictions/accuracy_tracker.csv)
and the [summary](../predictions/accuracy_summary.md). The reserved numerator is
separate from the descriptive lifetime count; an occupied slot without an eligible
pre-listing forecast or verified opening cannot be replaced by a later IPO.

On the default branch, the reserved-cohort workflow revalidates original
snapshots and correction-aware outcomes every evening, independently of the
monthly workflow. Once all 30 reserved results qualify, it records a durable
GitHub issue claim before fitting a challenger on training data that excludes
both the holdout and the reserved cohort. The model binary and its provenance
receipt are retained as a GitHub Actions artifact for 30 days. The job does not
change the live registry, training data, forecast ledger, or champion.

Closing the claim issue does not re-arm training. Leave the claim in place and
review the run if execution was interrupted or failed. A subsequent correction
does not silently retrain; review the candidate against the new evidence before
use. The protected manual model-promotion workflow and all paired-forward
evaluation thresholds are unchanged.
