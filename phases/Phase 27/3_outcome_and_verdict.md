# Phase 27: Outcome and Verdict

## 1. Targets Missed and Unfixed Items (Defect Ledger)

Phase 27 addressed `A02`, `A03`, and `A06` only. The following items in `DEFECTS.md` remain unresolved (`OPEN`, `PARTIAL`, `NOT FIXED`, or `REOPENED`):

| ID | Severity | Status | Summary |
|---|---|---|---|
| `D-013` | Medium | `PARTIAL` | Historical Phase 7 audit URL snapshots |
| `D-026` | High | `NOT FIXED` | `data/research_runs/` artifact commit history gap |
| `D-096` | High | `PARTIAL` | Tier 2b non-Yahoo automated source reliability |
| `D-139` | Medium | `REOPENED` | `M-10` (`scripts/score_ipo.py` lookahead/start date — reopened by audit `A01`/`A10`, fixed in a later remediation phase) |
| `D-140` | High | `OPEN` | `H-21` (`scripts/retrain_challenger.py` window leakage; `59ea55d` never touched it) |
| `D-141` | Medium | `OPEN` | `M-6` / `A11` (`requirements.lock` missing transitive dependencies and `--require-hashes`) |
| `D-142` | Low | `OPEN` | `M-18` missing direct unit test for comma prices in `opi/actuals.py` and `opi/outcomes.py` |
| `D-143` | Low | `OPEN` | `M-29` missing direct unit test for `opi/stage_listing.py` NaN formatting and `preview_vs_forward._parse_date` |

Other ChatGPT audit findings (`A01`, `A04`, `A05`, `A07`, `A08`, `A10`, `A11`, `A12`, `A13`) were intentionally left out of Phase 27 remediation scope.

---

## 2. Phase 27 Summary & Verdict

**Verdict: PASS (`A02`, `A03`, `A06` remediated and verified)**

- **Immutable Evidence (`A03`, `d81fe0d`):** All evidence raw bodies use exclusive `write_immutable` (`{stem}.{sha256[:16]}{ext}`), manifests use append-only `write_manifest_revision` (`{stem}.manifest.{UTC microseconds}.json`), and readers resolve via `latest_manifest` with read-only legacy tagging (`legacy: true`).
- **Strict Promotion (`A02`, `1343928`):** `scripts/promote_forward_rows.py` enforces `ALLOWED_VERIFICATION_STATUSES` and `validate_evidence`, eliminates note/row-price/back-calculation bypasses, and documents existing master & promotion audit findings in `phases/Phase 27/promotion_audit.md` without modifying master data.
- **Source-Keyed Cache (`A06`, `61e9cfe`):** `opi/ingest.py` normalizes URLs, stores immutable URL-hashed HTML + sidecar manifests, refetches by default (`offline_cache=False`), passes nested `evidence_manifests` to `scripts/score_ipo.py`, and updates `opi/discover.py` to resolve snapshots via URL-hashed manifests.
- **Verification:** Full `/opt/anaconda3/bin/python -m pytest -q` (`522 passed`, `0 failed`) and `/opt/anaconda3/bin/python scripts/verify_all.py` (`0 fail`, pre-existing `gmp_sourced.csv` empty `warn` only). Detailed report in `phases/Phase 27/report.md`.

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
