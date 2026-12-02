# Phase 33: Outcome & Verdict - Open & Partial Defect Remediation, Shadow Promotion Audit & Doc Reconciliation

> Place at `phases/Phase 33/3_outcome_and_verdict.md`. All code, documentation, and verification outcomes below match current branch `phase-33-remediation-6` at closeout.

## 1. Acceptance Criteria Assessment

| Acceptance Criterion | Status | Summary of Observed Evidence |
|---|---|---|
| `D-013` zero-dependency audit & acceptance | **PASS** | Verified `12` `MISMATCH_WRONG_ENTITY` and `8` `MISMATCH_404_SOURCE` in `phases/Phase 8/prior_phase_recheck.csv`; **0 of 20** sampled URLs, **0 of 55** Phase 7 audit URLs, and **0 of 12** wrong Chittorgarh IDs appear in datasets or active code. Reclassified to `ACCEPTED` in [DEFECTS.md](../../DEFECTS.md) and [README.md](../../README.md). |
| `D-026` OpenRouter persistence, dynamic UI status & test isolation | **PASS** | Live `daily.yml` persistence verified (`9786127`, `1e19ca4` committing `data/research_runs/run_20261130_151429_foodlink-f-b.json`); `opi/report.py::get_llm_provider_status()` removes stale Mistral status; `tests/test_dashboard.py` & `tests/test_research_agent.py` hardened (`32a1516`); `14` pre-`9786127` `data/evidence/research/run_202611*` archive dirs explicitly disclosed as unrecoverable. Closed as `FIXED`. |
| `D-096` automated Tier 2b fallback code & docs (pending live check) | **PARTIAL** | Code hardened in `ccf3552` + `7c09bef` (`16:00 IST` cutoff, Groww/allowlisted discovery, company+date+exchange guards, A02 parity, diagnostic/pending-snapshot preservation) and synced in [README.md](../../README.md) and [docs/RUNBOOK.md](../../docs/RUNBOOK.md). Kept `PARTIAL` pending live post-cutoff verification on the next live listing IPO. |
| `D-143` (`M-29`) NaN guards & unit tests | **PASS** | `opi/stage_listing.py` and `scripts/preview_vs_forward.py` hardened against `nan`/`"none"`/non-finite inputs with dedicated unit tests (`e54bb4b`). Closed as `FIXED`. |
| `D-171` (`D-142` `Rs.1,000` / table/prose parsing) & `D-172` (`evaluate_shadow_promotions`) | **PASS** | Part 1 hardening landed (`bec2f2a`, `6113553`), audited in [shadow_promotion_audit.md](shadow_promotion_audit.md), tracked in [DEFECTS.md](../../DEFECTS.md) as `FIXED`, and verified via read-only `opi.retrain` dry-run (`NOT_ENOUGH_PAIRS`, `0` pairs, registry untouched). |
| Immutable boundaries preserved (`D-151`, `D-152`, `data/`, `model/`) | **PASS** | `D-151` (`Medium`, `OPEN`) and `D-152` (`High`, `OPEN`) remain `OPEN` untouched for owner decision; `data/`, `model/registry.json`, `model/challengers/`, and prior phases unmodified. |

**Remaining unfixed items in [DEFECTS.md](../../DEFECTS.md):** **3** unresolved defects remain (`D-096` `High` / `PARTIAL` — code fixed, awaiting live verification; `D-152` `High` / `OPEN` — historical rows `0..730` & 10/12 promoted manifest drift / Paras Healthcare `720.03` vs `720.00` metadata gap; `D-151` `Medium` / `OPEN` — `HD Fire Protect Limited` CRLF-normalized `snapshot_sha256` mismatch in `1235a59`). Under the Defect Protocol, active `High` `OPEN`/`PARTIAL` items continue to block new feature work until verified or decided by the owner.

## 2. Live Prospective Forward Evaluation Table

Verbatim output from `.venv311/bin/python -c "from scripts.forward_report import generate_markdown_results_table; print(generate_markdown_results_table())"` (`n = 13` listed `FORWARD` rows resolved, `Cumulative MAE = 5.2962 pp` per `scripts/forward_mae.py`; `1` scheduled row `Foodlink F&B Holdings (India)` on `2026-12-03` remains `Pending`):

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

## 3. Phase 33 Verdict

Phase 33 code and documentation remediation targets passed verification on `phase-33-remediation-6`: `D-013` (`ACCEPTED`), `D-026` (`FIXED`), `D-143` (`FIXED`), `D-171` (`FIXED`), and `D-172` (`FIXED`) are closed with regression tests and zero historical data/evidence corruption; `D-096` (`High`, `PARTIAL`) has completed code and runbook hardening and is ready for live verification on the `2026-12-03` listing of `Foodlink F&B Holdings (India)`; and `D-152` (`High`, `OPEN`) plus `D-151` (`Medium`, `OPEN`) await owner decisions detailed in [report.md](report.md).
