# Phase 26: Open Questions & Governance Decisions

### 1. Brier Score & Conformal Coverage Metric Alignment Decision
- **Context:**
  - In `phases/Phase 13/preregistration_final_eval.md` (Sections 3.4 & 3.6), the preregistered evaluation protocol defines:
    - Brier score: Mean squared error between calibrated probability $P(\text{gain} > 0)$ and binary indicator $\mathbb{I}(y_i > 0)$.
    - Conformal interval coverage: Nominal 90% prediction interval $[q_{0.05}, q_{0.95}]$ with Wilson Score 95% CI.
  - The production champion model artifact (`v4.0.0-champion`), trained in Phase 4 and calibrated via Platt scaling, was optimized to predict $P(\text{gain} > 10\%)$ (`pred_prob_gt10`) and exports an 80% conformal prediction interval (`conformal_half_width_80 = 23.13`).
- **Options for Repository Owner / User:**
  - **Option A:** Retain preregistered Brier ($\text{gain} > 0$) as primary, keep model as-is (Brier evaluates a misaligned probability $P(\text{gain} > 10\%)$ against $\mathbb{I}(\text{gain} > 0)$).
  - **Option B:** Add a true $P(\text{gain} > 0)$ calibrator to the model in Phase 27 retrain (scheduled 2026-12-01) so the primary evaluation metric is mathematically aligned and validly calibrated.
- **Audit Ledger Note:** Audit finding **C-11** remains classified as **PARTIAL** until Option B is implemented in the retrain pipeline and validated.
- **Current Phase 26 Implementation:** `scripts/final_evaluation.py` enforces preregistered definitions ($> 0\%$ and $90\%$) in the primary table, and presents model-aligned definitions ($> 10\%$ and $80\%$) strictly within a clearly designated supplementary block. Status: **Awaiting User Decision**.

---

### 2. Infrastructure Items Waiting on User
- **Zoho Catalyst Function Deployment:** Deployment of updated `catalyst/opi_trigger/main.py` via Zoho Catalyst CLI / console (`catalyst deploy`). Status: **Waiting on user**.
- **Telegram Live Alert Verification:** Confirming end-to-end receipt of live Telegram alerts via Catalyst trigger for Crystal Crop Protection and Mahanadi Coalfields in the private channel. Status: **Waiting on user**.
