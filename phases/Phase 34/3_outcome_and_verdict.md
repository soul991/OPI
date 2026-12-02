# Phase 34: Outcome & Verdict - `origin/main` Integration, Brittle Test Isolation, and `D-151` / `D-152` Reconciliation

> Place at `phases/Phase 34/3_outcome_and_verdict.md`. Reflects `phase-34-integration` at Phase 34 closeout.

## 1. Acceptance Criteria Assessment

| Acceptance Criterion | Status | Summary of Observed Evidence |
|---|---|---|
| Part 1 baseline, `DEFECTS.md:32` fix & off-branch inventory | **PASS** | `59e3015` verified (`812 passed`, `verify_all.py` `113 pass, 1 warn, 0 fail`), `DEFECTS.md:32` (`D-026`) corrected in `ed9ea21`, `63e6a0e` (`phase34-gate-a`), `55c3581` (`phase34-preregistration`). |
| Part 2 clean `origin/main` merge (`744` rows) | **PASS** | `9f490c8` merged `origin/main` (`9bb4e6d`) with `0` conflicts and `0` file overlaps; `data/ipo_master.csv` has `744` rows ending at `Bombay Coated & Special Steels`; `model/registry.json` matches `origin/main` unchanged. |
| Part 3 brittle test isolation & daily-append immunity | **PASS** | `3d678ef` isolated all `8` failing challenger/retraining tests onto `tmp_path`, anchored `test_sector_catchall_share_reported` (`<= 2026-10-15`), anchored `tests/test_forward_mae.py` first-13 chronological MAE (`5.2962 pp`) + full-log `n >= 13`, and audited all `23` live-CSV test files (`812 passed`). |
| Part 4 `D-151` (`HD Fire Protect Limited`) revision | **PASS** | `4ff1466` verified LF (`f15bd45e...`) & CRLF (`1995cac2...`) hashes, wrote append-only `.manifest.20261202T083618061192Z.json` (`VERIFIED_IN_SNAPSHOT`), passed `validate_evidence()`, added `2` tests, left `.html`/legacy `.json` untouched. |
| Part 5 `D-152` verified master price corrections | **PASS** | `d54ddc0` created `scripts/apply_master_price_corrections.py` + `10` tests, verified [price_correction_dry_run.md](price_correction_dry_run.md), updated `9` verified `listing_price` cells (`731..735, 737, 739, 740, 742`) into append-only `data/master_corrections.csv`, excluded `Paras` (`738`), left `0..730` untouched (`824 passed`). |
| Part 6 provenance doc & post-730 ratchet | **PASS** | `71982d4` created [docs/data_provenance.md](../../docs/data_provenance.md), linked it in [README.md](../../README.md), and enforced `validate_evidence` on rows `731+` except `("Paras Healthcare Limited", "2026-10-28")` (`32 passed` targeted). |
| Part 7–8 PR docs, `DEFECTS.md` hash audit & closeout | **PASS** | `e36a321` updated [DEFECTS.md](../../DEFECTS.md) (`D-151` `FIXED`, `D-152` `FIXED` verified / `ACCEPTED (legacy)`, `D-173` `FIXED`) with [PR_DESCRIPTION.md](PR_DESCRIPTION.md) & [merge_checklist.md](merge_checklist.md); `55/55` unique cited commits (`70` occurrences) ancestral on `HEAD`. |

**Remaining unfixed items in [DEFECTS.md](../../DEFECTS.md):** **1** `PARTIAL` defect remains (`D-096` `High` / `PARTIAL` — Tier 2b code/docs hardened in Phase 33, awaiting live post-`16:00 IST` verification on the next live listing IPO, `Foodlink F&B Holdings (India)` on `2026-12-03`; **`0` `OPEN` defects remain**).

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

## 3. Phase 34 Verdict

Phase 34 integration, test-isolation, manifest-revision, master price reconciliation, provenance-ratchet, and PR/merge-readiness goals passed verification on `phase-34-integration`: `D-151` (`FIXED`), `D-152` (`FIXED` for verified rows `731..737, 739..743`; `ACCEPTED (legacy)` for historical rows `0..730` and `Paras Healthcare Limited` `738`), and `D-173` (`FIXED`) are closed cleanly, reducing [DEFECTS.md](../../DEFECTS.md) to **`0` `OPEN` defects** and **`1` `PARTIAL` defect** (`D-096` awaiting live listing-day verification on `2026-12-03`), with [PR_DESCRIPTION.md](PR_DESCRIPTION.md) and [merge_checklist.md](merge_checklist.md) ready for manual owner review and merge-commit PR integration into `main`.
