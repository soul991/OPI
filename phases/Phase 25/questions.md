# Phase 25: Open Questions & Decisions

### 1. Brier Score & Conformal Level Preregistration Discrepancy
- **Preregistration Reference:** `phases/Phase 13/preregistration_final_eval.md` (Sections 3.4 & 3.6).
- **Exact Preregistered Quotes:**
  - Metric 4 (Conformal Interval):
    > "Fraction of actual outcomes falling within the nominal 90% conformal prediction interval $[q_{0.05}, q_{0.95}]$:
    > $$\text{Coverage Rate} = \frac{1}{n} \sum_{i=1}^{n} \mathbb{I}(y_{i} \in [\hat{y}_{i}^{\text{low}}, \hat{y}_{i}^{\text{high}}])$$
    > Accompanied by a 95% Wilson Score Confidence Interval."
  - Metric 6 (Brier Score):
    > "Mean squared error between calibrated probability $P(\text{gain} > 0)$ and binary indicator $\mathbb{I}(y_i > 0)$."
- **Discrepancy:**
  - The model outputs `pred_prob_gt10` ($P(\text{gain} > 10\%)$), not $P(\text{gain} > 0\%)$. In Phase 24, `scripts/final_evaluation.py` was altered to evaluate against `actual_gain_pct > 10.0` and table labeled `80% Conformal Coverage` to match the model target and active champion conformal half-width.
  - Per Part 0 instructions: Because Phase 24's change does not match the exact text of `phases/Phase 13/preregistration_final_eval.md`, the code in `scripts/final_evaluation.py` has been reverted to evaluate against $\mathbb{I}(y_i > 0)$ and label nominal 90% conformal coverage.
- **Decision Required from User/Owner:** Should an official ERRATA be added to `phases/Phase 13/preregistration_final_eval.md` prior to the $n=30$ evaluation to formally align the Brier score target to $P(\text{gain} > 10\%)$ and conformal coverage to nominal 80%?

### 2. Innovision Limited Holdout Duplicate Check (RESOLVED)
- **Investigation Finding:** In `data/ipo_holdout_test.csv`, two rows previously existed for Innovision Limited:
  1. `2026-03-20` listing date: Sparse preliminary record with missing fields (`fresh_issue_pct`, `ofs_pct`, etc.) added in Phase 1 where the bidding close date (2026-03-20) was mistakenly logged as the listing date.
  2. `2026-03-23` listing date: Full verified mainline listing row with complete issue structure and financials matching `data/ipo_master.csv` row 647 and sourced from `https://ipogyani.com/listed-ipo/2026/innovision`.
- **Action Taken in Part 3:** The spurious, preliminary row with listing date 2026-03-20 was removed from `data/ipo_holdout_test.csv`. The verified record with listing date 2026-03-23 is preserved. Status: **RESOLVED**.

### 3. Open Infrastructure Items Waiting on User
- **Zoho Catalyst Function Deployment:** Deployment of updated `catalyst/opi_trigger/main.py` via Zoho Catalyst CLI / console (`catalyst deploy`). Status: **Waiting on user**.
- **Telegram Live Alert Verification:** Confirming end-to-end receipt of live Telegram alerts via Catalyst trigger for Crystal Crop Protection and Mahanadi Coalfields in the private channel. Status: **Waiting on user**.

### 4. Model Artifact Clarification: champion_v4.joblib vs model/ipo_model_phase4.joblib
- **Finding:** The identifier `champion_v4.joblib` was used as a textual narrative shorthand in Phase 25 planning documents. No binary file named `champion_v4.joblib` was ever created, renamed, or committed to the repository.
- **Active Champion Identity:** In `model/registry.json`, the active champion is `v4.0.0-champion`. Its artifact path is `model/ipo_model_phase4.joblib` (and its root copy `model/ipo_model.joblib`), with SHA-256:
  `335dd32d3ab3127de378316d64690b1a9bd6c2e8377859671916b1347e9b9069`.
- **Integrity Status:** `git diff ee5c707 HEAD -- model/*.joblib` is strictly empty. No `.joblib` files have been modified or deleted. The champion remains immutable with its pre-registered SHA-256 digest. Status: **RESOLVED**.
