# Phase 26: Open Questions & Governance Decisions

### 1. Brier Score & Conformal Coverage Metric Alignment Decision
- **Context:**
  - In `phases/Phase 13/preregistration_final_eval.md` (Sections 3.4 & 3.6), the preregistered evaluation protocol defines:
    - Brier score: Mean squared error between calibrated probability $P(\text{gain} > 0)$ and binary indicator $\mathbb{I}(y_i > 0)$.
    - Conformal interval coverage: Nominal 90% prediction interval $[q_{0.05}, q_{0.95}]$ with Wilson Score 95% CI.
  - The production champion model artifact (`v4.0.0-champion`), trained in Phase 4 and calibrated via Platt scaling, was optimized to predict $P(\text{gain} > 10\%)$ (`pred_prob_gt10`) and exports an 80% conformal prediction interval (`conformal_half_width_80 = 23.13`).
- **Question for Repository Owner / User:**
  > Should we publish a formal ERRATA in `phases/Phase 13/preregistration_final_eval.md` prior to the prospective $n=30$ evaluation making the model-aligned metrics ($P(\text{gain} > 10\%)$ and 80% conformal coverage) primary (**Option A**), or keep the historical preregistered metrics ($P(\text{gain} > 0\%)$ and 90% conformal coverage) as primary and retain the model-aligned numbers strictly as a supplementary disclosure (**Option B**)?
- **Current Phase 26 Implementation:** Option B is strictly maintained in `scripts/final_evaluation.py` and documentation. The primary report table outputs only preregistered definitions ($> 0\%$ and $90\%$), and a clearly separated supplementary block reports model-aligned definitions ($> 10\%$ and $80\%$). Status: **Awaiting User Decision (Neither choice made primary)**.

---

### 2. Infrastructure Items Waiting on User
- **Zoho Catalyst Function Deployment:** Deployment of updated `catalyst/opi_trigger/main.py` via Zoho Catalyst CLI / console (`catalyst deploy`). Status: **Waiting on user**.
- **Telegram Live Alert Verification:** Confirming end-to-end receipt of live Telegram alerts via Catalyst trigger for Crystal Crop Protection and Mahanadi Coalfields in the private channel. Status: **Waiting on user**.
