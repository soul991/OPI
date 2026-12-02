# Phase 32 Outcome and Verdict

**Branch:** `phase-32-remediation-5`  
**Authoritative Interpreter:** `.venv311/bin/python` (`Python 3.11.18`)  
**Verdict:** **PASS (`D-142` and `D-140` FIXED; ready for review)**

## Outcomes Against Preregistered Criteria

| Criterion | Outcome | Evidence |
|---|---|---|
| Part 1 Integration Verification & Retired-Model Guard | **PASS** | `prev_phase_check.md` (`66be39a`, `phase32-gate-a`); `ec3b3c6` (`D-169`) hardened all `load_champion_model` / `verified_joblib_load` / `verify_model_artifact` callers (`10 passed` in `test_model_integrity.py`); second `[WARN]` explained as transient mid-phase state |
| `D-142` Comma-Price Parsing & Exchange Attribution (`opi/actuals.py`) | **PASS** | Red `24 failed` -> Green `152 passed`; `c954440` fixes CSV/TSV/space/HTML & grouped Western/Indian prose matching while rejecting `1,35` / `1,3580`; [parser_impact.md](./parser_impact.md) confirms `0` stored outcome changes across `174` evidence files |
| `D-140` Leak-Free Challenger Evaluation (`scripts/retrain_challenger.py`) | **PASS** | [retrain_eval_findings.md](./retrain_eval_findings.md) (`7b7a1b7`, invalidating legacy `v4.2.0-202611` & `v4.3.0-202612` metrics); Red `11 failed` -> Green `47 passed`; `784de2f` isolates `149` holdout rows, evaluates `n=53` strictly post-cutoff rows, uses Challenger's own calibration quantile (`24.12%` static / `22.24%` rolling) or `"not computed"`, fails closed on `n < 20`, and leaves `opi/retrain.py` thresholds & `model/` untouched |
| Defect Register, Protected Boundaries & Clean Verification | **PASS** | `DEFECTS.md` updated with verified commits (`D-140`, `D-142`, `D-169`, `D-170` `FIXED`); `data/`, pre-existing `data/evidence/`, `model/registry.json`, `phases/Phase 13/preregistration_final_eval.md`, and `phases/Phase 30/open_defects.md` unmodified; `78 passed in 18.89s` across reporting/dashboard/Phase 32 suites (`pytest` + `verify_all.py` + fresh `/tmp` clone CI check target the final commit) |

## Defect Status Summary
- **Resolved in Phase 32 (`4` defects marked `FIXED`):** `D-140` (`High`, `784de2f`), `D-142` (`Medium/High`, `c954440`), `D-169` (`Medium`, `ec3b3c6`), `D-170` (`High`, `7b7a1b7`/`784de2f`).
- **Remaining unresolved items in `DEFECTS.md` (`6` open/partial/not-fixed):** `D-152` (`High`, `OPEN`), `D-026` (`High`, `NOT FIXED`), `D-096` (`High`, `PARTIAL`), `D-151` (`Medium`, `OPEN`), `D-013` (`Medium`, `PARTIAL`), and `D-143` (`Low`, `OPEN`), alongside `7` previously `ACCEPTED` items (`D-006`–`D-008`, `D-010`–`D-012`, `D-102`).
- Note: [phases/Phase 30/open_defects.md](../Phase%2030/open_defects.md) was left unmodified in respect of historical immutability (`check_immutable_history`); `DEFECTS.md` and [report.md](./report.md) carry the authoritative status updates.

## Forward Cohort Status (Generated from `predictions/prediction_log.csv`)

| Company | Listing Date | Issue Price | Listing Price | Actual Gain | Model Estimate | Last Bidding Day GMP | Error Model (pp) | Error GMP (pp) | Tier | Status | Notes |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|---|
| **HD Fire Protect Limited** | 2026-10-21 | ₹271.00 | ₹334.40 | **+23.39%** | +26.12% | +30.26% | **2.73 pp** | **6.87 pp** | unspecified | LISTED | BSE official opening trade (544994) evidenced in snapshot `1995cac2f37d` |
| **Fusion CX Limited** | 2026-10-22 | ₹289.00 | ₹305.00 | **+5.54%** | +4.33% | None (NOT_RECORDED) | **1.21 pp** | N/A | unspecified | LISTED | NSE official opening trade evidenced in snapshot `1ef0c35a650c` |
| **Zetwerk Manufacturing Business Limited** | 2026-10-23 | ₹151.00 | ₹159.25 | **+5.46%** | -0.77% | +2.32% | **6.23 pp** | **3.14 pp** | unspecified | LISTED | NSE official opening trade evidenced in snapshot `0783e1c0985b` |
| **Sahajanand Medical Technologies Limited** | 2026-10-23 | ₹344.00 | ₹371.15 | **+7.89%** | +8.32% | +6.98% | **0.43 pp** | **0.91 pp** | unspecified | LISTED | NSE official opening trade evidenced in snapshot `d69406a6b7e8` |
| **Tonbo Imaging India Limited** | 2026-10-23 | ₹700.00 | ₹1160.00 | **+65.71%** | +74.70% | +72.86% | **8.99 pp** | **7.15 pp** | unspecified | LISTED | NSE official opening trade evidenced in snapshot `4c486eeb1b8d` |
| **Bonfiglioli Transmissions Limited** | 2026-10-23 | ₹586.00 | ₹586.00 | **+0.00%** | +21.10% | +21.67% | **21.10 pp** | **21.67 pp** | unspecified | LISTED | NSE official opening trade evidenced in snapshot `6df55c3addef` |
| **Jio Platforms Limited** | 2026-10-28 | ₹1119.00 | ₹1358.00 | **+21.36%** | +22.14% | +22.34% | **0.78 pp** | **0.98 pp** | Tier 2 | LISTED | NSE official opening trade evidenced in snapshot `679a4ce1c8e3` |
| **Paras Healthcare Limited** | 2026-10-28 | ₹693.00 | ₹720.00 | **+3.90%** | -2.56% | +1.59% | **6.46 pp** | **2.31 pp** | Tier 2b | LISTED | Corrected (D-073) via Tier 2b from raw 4.04% |
| **M.K.Sons Fine Jewels** | 2026-11-04 | ₹162.00 | ₹171.00 | **+5.56%** | +4.37% | None (NOT_RECORDED) | **1.19 pp** | N/A | Tier 2 | LISTED | NSE official opening trade evidenced in snapshot `120ad4c51741` |
| **BLS Polymers** | 2026-11-03 | ₹150.00 | ₹248.00 | **+65.33%** | +53.28% | None (NOT_RECORDED) | **12.05 pp** | N/A | Tier 2 | LISTED | NSE official opening trade evidenced in snapshot `683887010e3a` |
| **SFC Environmental Technologies** | 2026-11-03 | ₹330.00 | ₹355.10 | **+7.61%** | +5.49% | None (NOT_RECORDED) | **2.12 pp** | N/A | Tier 2 | LISTED | NSE official opening trade evidenced in snapshot `c73079abd326` |
| **EAAA India Alternatives** | 2026-11-02 | ₹1665.00 | ₹1675.50 | **+0.63%** | +5.35% | None (NOT_RECORDED) | **4.72 pp** | N/A | Tier 2 | LISTED | NSE official opening trade evidenced in snapshot `a8a32fe858d1` |
| **Bombay Coated & Special Steels** | 2026-11-05 | ₹82.00 | ₹91.00 | **+10.98%** | +10.14% | +11.28% | **0.84 pp** | **0.30 pp** | Tier 2 | LISTED | NSE official opening trade evidenced in snapshot `f1e9f1b9fbb1` |
| **Foodlink F&B Holdings (India)** | 2026-12-03 | ₹191.00 | Pending | Pending | +2.54% | +0.52% | Pending | Pending | — | FORWARD | listing scheduled 2026-12-03 |
