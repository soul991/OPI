# Phase 28: Outcome and Verdict

## 1. Targets Missed and Unfixed Items (Defect Ledger)

Phase 28 remediated `A01` (`D-153`), `A10` (`D-154`), `A04` (`D-155`), and `M-10` / `D-139` (plus small Part 1 Step 5 evidence-write fixes `D-148`, `D-149`). The following items in `DEFECTS.md` remain unresolved (`OPEN`, `PARTIAL`, or `NOT FIXED`):

| ID | Severity | Status | Summary |
|---|---|---|---|
| `D-013` | Medium | `PARTIAL` | Historical Phase 7 audit URL snapshots |
| `D-026` | High | `NOT FIXED` | `data/research_runs/` artifact commit history gap |
| `D-096` | High | `PARTIAL` | Tier 2b non-Yahoo automated source reliability |
| `D-140` | High | `OPEN` | `H-21` (`scripts/retrain_challenger.py` window leakage; `59ea55d` never touched it) |
| `D-141` | Medium | `OPEN` | `M-6` / `A11` (`requirements.lock` missing transitive dependencies and `--require-hashes`) |
| `D-142` | Low | `OPEN` | `M-18` missing direct unit test for comma prices in `opi/actuals.py` and `opi/outcomes.py` |
| `D-143` | Low | `OPEN` | `M-29` missing direct unit test for `opi/stage_listing.py` NaN formatting and `preview_vs_forward._parse_date` |
| `D-150` | Medium | `OPEN` | Part 1 Step 5 remaining `opi/market.py` (`overwrite=True`/`write_bytes`), legacy scripts, and `opi/actuals.py` Tier 1/2 `.open("xb")` `{sha12}.{txt,json}` + raw-JSON quote mismatch |
| `D-151` | Medium | `OPEN` | Part 1 Step 7 `HD Fire Protect Limited` (`2026-10-21`) CRLF-to-LF manifest `snapshot_sha256` mismatch in `1235a59` |
| `D-152` | High | `OPEN` | Part 1 Step 8 `"historical rows lack verified evidence and 9 forward rows have back-calculated prices"` |

Other remaining ChatGPT audit findings (`A05`, `A07`, `A08`, `A11`/`D-141`, `A12`, `A13`) remain deferred to later remediation phases.

---

## 2. Phase 28 Summary & Verdict

**Verdict: PASS (`A01`, `A10`, `A04`, and `M-10` / `D-139` remediated and verified; Part 1 checks completed)**

- **Rolling Gain Leakage (`A01`, `M-10` / `D-139`, `D-153`, commit `705725c`):** `scripts/score_ipo.py::compute_recent_ipo_avg_gain(as_of_date)` filters `data/ipo_master.csv` strictly to `listing_date < as_of_date`, averages fewer than 5 when fewer exist, raises `ValueError` on `0` eligible rows, and receives `as_of_date=close_date` from `scripts/score_ipo.py` and `opi/stage_preview.py`.
- **Dynamic Market Window & Missing-Bar Safety (`A10`, `D-139`, `D-154`, commit `58d8645`):** Removed `start="2026-08-01"`, replaced it with `start = as_of_date - 60d` and `end = as_of_date + 1d`, drops returned bars strictly after `as_of_date`, and raises `MarketDataUnavailable` naming the ticker and date range cleanly across callers without adding silent defaults in `scripts/score_ipo.py`.
- **Final Evaluation Conformal & Brier Alignment (`A04`, `D-155`, addendum `e322d73`, commit `5908d5c`):** `scripts/final_evaluation.py` labels `conformal_half_width_80` strictly as 80%, reports 90% intervals only when real `pred_gain_q05` & `pred_gain_q95` columns exist (else `"90% interval: not computed"`), scores `pred_prob_gt10` strictly against `actual_gain_pct > 10.0` under `brier_gt10`, reports `"not computed"` for `brier_gt0` when no `P(gain > 0%)` column exists, removes `brier_score`, leaves `phases/Phase 13/preregistration_final_eval.md` untouched, and preserves `NOT_READY (n=13 of 30)`.
- **Part 1 Fixes & Governance Hygiene:** Converted `opi/ingest.py::save_raw_market_data` (`6a46e8e`, `D-148`) and `opi/collect.py` (`786b295`, `D-149`) to immutable writes, isolated `tests/test_research_agent.py` to `tmp_path` (`c4e6b2c`), and recorded `D-150`, `D-151`, `D-152` `OPEN` without modifying master data or legacy evidence. Details in `phases/Phase 28/report.md`.

---

## 3. Forward Cohort Status (Generated from `predictions/prediction_log.csv`)

| Company | Listing Date | Issue Price | Effective Actual Gain | Model Predicted Gain | Calibrated P(gain > 10%) | Last Bidding Day GMP | Status |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **HD Fire Protect Limited** | 2026-10-21 | ₹271.00 | +23.39% | +26.12% | 0.9547 | +30.26% | FORWARD |
| **Fusion CX Limited** | 2026-10-22 | ₹289.00 | +5.54% | +4.33% | 0.3010 | None | FORWARD |
| **Zetwerk Manufacturing Business Limited** | 2026-10-23 | ₹151.00 | +5.46% | -0.77% | 0.0644 | +2.32% | FORWARD |
| **Sahajanand Medical Technologies Limited** | 2026-10-23 | ₹344.00 | +7.89% | +8.32% | 0.2483 | +6.98% | FORWARD |
| **Tonbo Imaging India Limited** | 2026-10-23 | ₹700.00 | +65.71% | +74.70% | 0.9257 | +72.86% | FORWARD |
| **Bonfiglioli Transmissions Limited** | 2026-10-23 | ₹586.00 | +0.00% | +21.10% | 0.8615 | +21.67% | FORWARD |
| **Jio Platforms Limited** | 2026-10-28 | ₹1119.00 | +21.36% | +22.14% | 0.9095 | +22.34% | FORWARD |
| **Paras Healthcare Limited** | 2026-10-28 | ₹693.00 | +3.90% | -2.56% | 0.0433 | +1.59% | FORWARD |
| **M.K.Sons Fine Jewels** | 2026-11-04 | ₹162.00 | +5.56% | +4.37% | 0.4075 | None | FORWARD |
| **BLS Polymers** | 2026-11-03 | ₹150.00 | +65.33% | +53.28% | 0.8887 | None | FORWARD |
| **SFC Environmental Technologies** | 2026-11-03 | ₹330.00 | +7.61% | +5.49% | 0.3764 | None | FORWARD |
| **EAAA India Alternatives** | 2026-11-02 | ₹1665.00 | +0.63% | +5.35% | 0.3635 | None | FORWARD |
| **Bombay Coated & Special Steels** | 2026-11-05 | ₹82.00 | +10.98% | +10.14% | 0.5440 | +11.28% | FORWARD |
| **Foodlink F&B Holdings (India)** | 2026-12-03 | ₹191.00 | Pending | +2.54% | 0.0753 | +0.52% | FORWARD |
