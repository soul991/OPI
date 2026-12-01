# Monthly Challenger Model Evaluation Report

| Metric | Champion (v4.0.0-champion) | Challenger | Delta | Policy Threshold | Status |
|---|---|---|---|---|---|
| Point MAE | 9.68% | 10.51% | +0.83% | Delta <= 0.0% | FAIL |
| 95% Paired Bootstrap CI | - | - | [+0.15%, +1.57%] | Upper CI <= +0.50% | FAIL |
| Equal-Frequency ECE | 0.0695 | 0.0711 | +0.0016 | ECE_chall <= ECE_champ + 0.01 | PASS |
| Brier Score Loss | 0.1393 | 0.1422 | +0.0028 | Brier_chall <= Brier_champ + 0.005 | PASS |
| ROC-AUC | 0.8793 | 0.8823 | +0.0030 | Information only | - |
| 80% Conformal Coverage | 90.6% | 90.6% | +0.0 pp | Range [75%, 95%] | PASS |

### Governance Decision
- **Promotion Status**: **DO NOT PROMOTE (Challenger does not demonstrate non-inferiority)**
- **Champion Artifact**: Model file in `model/` was **NOT modified** (automatic model promotion strictly prohibited).
