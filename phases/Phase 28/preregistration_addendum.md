# Phase 28 Preregistration Addendum: Conformal Interval & Brier Score Semantics (`A04` / `D-155`)

> **Addendum Date:** 2026-12-01  
> **Defect ID:** `D-155` (ChatGPT Audit Finding `A04`, Phase 26 `C-11` / Phase 22 `D-122` follow-up)  
> **Parent Protocol:** `phases/Phase 13/preregistration_final_eval.md` (untouched and preserved verbatim)  
> **Implementing Script:** `scripts/final_evaluation.py`

---

## 1. Purpose

`phases/Phase 13/preregistration_final_eval.md` remains untouched per protocol immutability (`PHASE_PROTOCOL.md`). This addendum formally records two semantic corrections applied in `scripts/final_evaluation.py` so reported metrics match what the champion model and logged prediction probabilities actually produce, without retroactively invalidating historical audit provenance.

---

## 2. Verbatim Clauses From `phases/Phase 13/preregistration_final_eval.md`

### Clause A — Conformal Interval Empirical Coverage (Section 3, Item 4)

> 4. **Conformal Interval Empirical Coverage**:
>    Fraction of actual outcomes falling within the nominal 90% conformal prediction interval $[q_{0.05}, q_{0.95}]$:
>    $$\text{Coverage Rate} = \frac{1}{n} \sum_{i=1}^{n} \mathbb{I}(y_{i} \in [\hat{y}_{i}^{\text{low}}, \hat{y}_{i}^{\text{high}}])$$
>    Accompanied by a 95% Wilson Score Confidence Interval.

### Clause B — Probabilistic Calibration / Brier Score (Section 3, Item 6)

> 6. **Probabilistic Calibration (Brier Score)**:
>    Mean squared error between calibrated probability $P(\text{gain} > 0)$ and binary indicator $\mathbb{I}(y_i > 0)$.

---

## 3. Deviations Identified & Formal Corrections (`D-155` / `A04`)

1. **Conformal Interval Nominal Coverage Alignment:**
   - **Defect in prior code:** `model/registry.json` and `opi/score.py` store `conformal_half_width_80` (calibrated for nominal **80%** coverage, e.g., `23.13`), while `predictions/prediction_log.csv` does not persist 90% quantile columns (`pred_gain_q05`, `pred_gain_q95`). Prior `scripts/final_evaluation.py` fell back to `conformal_half_width_80` to compute and label **"90% Conformal Coverage"**.
   - **Corrected rule:**
     - `conformal_half_width_80` MUST be labeled strictly as **80%** (`80% Conformal Coverage`). It MUST NEVER be reused to compute or claim a nominal 90% interval.
     - **90% Conformal Coverage** MUST be computed and reported **if and only if** genuine 90% quantile columns (`pred_gain_q05` and `pred_gain_q95`) exist with valid values. Otherwise, `scripts/final_evaluation.py` MUST report `"90% interval: not computed"`.

2. **Brier Score Target Alignment:**
   - **Defect in prior code:** The production classifier outputs `pred_prob_gt10` = $P(\text{gain} > 10\%)$, NOT $P(\text{gain} > 0\%)$. Scoring `pred_prob_gt10` against the binary indicator $\mathbb{I}(y_i > 0)$ under the key `brier_score` evaluated probabilities against the wrong threshold event.
   - **Corrected rule:**
     - Score `pred_prob_gt10` strictly against the matching threshold event `actual_gain_pct > 10.0`, stored under explicit key **`brier_gt10`** (mean squared error between `pred_prob_gt10` and $\mathbb{I}(\text{actual\_gain\_pct} > 10.0)$).
     - Store `P(gain > 0%)` calibration strictly under explicit key **`brier_gt0`** if and only if a dedicated `P(gain > 0%)` column exists (e.g., `pred_prob_gt0`). Otherwise `brier_gt0` is `None` and the generated report outputs **`"not computed"`**.
     - Remove the ambiguous `brier_score` key and all `brier_score` references from evaluation outputs and downstream readers.

3. **Unchanged Statistical Protocol:**
   - Cohort definitions (`Full Cohort` and `Core Cohort`), $n = 30$ readiness gate (`NOT_READY (n=<k> of 30)` while $n < 30$, currently $n = 13$), paired MAE comparison, paired bootstrap (`B = 2,000`, `seed = 42`), Wilson score interval formula, and strict wording governance rules remain completely unchanged from `phases/Phase 13/preregistration_final_eval.md`.
