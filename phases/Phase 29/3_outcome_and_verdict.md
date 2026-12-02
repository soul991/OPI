# Phase 29: Outcome and Verdict

## 1. Targets Missed and Unfixed Items (Defect Ledger)

Phase 29 completed `A03` (`D-144`, `D-150`, preventive `D-151` `.gitattributes` guard) and remediated `A05` (`D-157`), `A08` (`D-156`), `A12` (`D-158`), `A13` (`D-159`, superseding `D-137`), plus Part 1 `A01`/`A10` hardening (`D-160`). No targets in the Phase 29 scope were missed; historical data items outside Phase 29's read-only data boundary and earlier open backlog items remain unresolved (`9` total: `2` `PARTIAL`, `1` `NOT FIXED`, `6` `OPEN`):

| ID | Severity | Status | Summary |
|---|---|---|---|
| `D-013` | Medium | `PARTIAL` | Historical Phase 7 audit URL snapshots |
| `D-026` | High | `NOT FIXED` | `data/research_runs/` artifact commit history gap |
| `D-096` | High | `PARTIAL` | Tier 2b non-Yahoo automated source reliability |
| `D-140` | High | `OPEN` | `H-21` (`scripts/retrain_challenger.py` window leakage; `59ea55d` never touched it) |
| `D-141` | Medium | `OPEN` | `M-6` / `A11` (`requirements.lock` missing transitive dependencies and `--require-hashes`) |
| `D-142` | Low | `OPEN` | `M-18` missing direct unit test for comma prices in `opi/actuals.py` and `opi/outcomes.py` |
| `D-143` | Low | `OPEN` | `M-29` missing direct unit test for `opi/stage_listing.py` NaN formatting and `preview_vs_forward._parse_date` |
| `D-151` | Medium | `OPEN` | Part 1 Step 7 `HD Fire Protect Limited` (`2026-10-21`) CRLF-to-LF manifest `snapshot_sha256` mismatch in `1235a59` (preventive `.gitattributes` `data/evidence/** -text binary` guard added in Phase 29 `e9041b7`; existing historical artifact untouched per Phase 29 boundary) |
| `D-152` | High | `OPEN` | Part 1 Step 8 `"historical rows lack verified evidence and 9 forward rows have back-calculated prices"` |

Other audit findings marked deferred in `DEFECTS.md` / earlier phases (such as `D-140` / `H-21`, `D-141` / `M-6`, `D-151`, `D-152`) remain untouched outside Phase 29's scope. Note also that `D-137` was superseded by `D-159` (`bd6d019`).

---

## 2. Phase 29 Summary & Verdict

**Verdict: PASS (`A03` / `D-150`, `A05` / `D-157`, `A08` / `D-156`, `A12` / `D-158`, `A13` / `D-159`, and Part 1 `A01`/`A10` hardening `D-160` remediated and verified)**

- **`A03` / `D-144` / `D-150` / `D-151` (`e9041b7`):** Migrated `opi/market.py` and `opi/actuals.py` (`record_actual_from_exchange`, `record_actual_from_tier2`, Tier 1 live raw-JSON verification) to `write_immutable` + `write_manifest_revision` + `latest_manifest`; deprecated `scripts/apply_paras_correction.py` and `scripts/score_oct19_ipos.py` with `RuntimeError("deprecated, writes mutable evidence")`; added `.gitattributes` (`data/evidence/** -text binary`) and CRLF read-back hash test; added `find_unguarded_evidence_writes` / `check_evidence_write_guard` AST check in `scripts/verify_all.py`.
- **`A05` / `D-157` (`86935c7`, `b2440c4`):** Removed `if html_fixtures:` bypass in `opi/research_agent.py::ground_field_proposal`; implemented `opi/net_guard.py` (HTTPS-only, exact host allowlists, userinfo/port/IP-literal rejection, public-IP DNS verification across IPv4/IPv6/CGNAT/`ipv4_mapped`, manual redirect validation, body byte cap, and re-resolve-and-compare DNS rebinding defense); wired `opi/` and collector `scripts/` `requests` calls while leaving `yfinance` untouched; surfaces only `"source not permitted"` in UI.
- **`A08` / `D-156` (`ae4ae32`):** Split `.github/workflows/monthly_retrain.yml` into read-only `monthly-shadow-audit` (`schedule` + `workflow_dispatch`) and PR-creating `model-promotion` (`workflow_dispatch`, `environment: model-promotion`); gated `opi/retrain.py --execute` on `OPI_PROMOTION_APPROVED=1` and non-`schedule`; resolved `docs/retraining_policy.md` contradiction in `docs/audits/governance_decision_D-156.md` and synchronized docs, scripts, UI, and tests.
- **`A12` / `D-158` (`f19e080`):** Added `ModelIntegrityError`, `verify_model_artifact`, and `verified_joblib_load` in `opi/score.py` and enforced fail-closed SHA-256 verification before every `joblib.load` across `opi/score.py`, `opi/log.py`, and `opi/retrain.py`, removing the silent `model/ipo_model.joblib` fallback while leaving `model/registry.json` unedited.
- **`A13` / `D-159` (`bd6d019`, supersedes `D-137`):** Gated `app/main.py` research execution behind `"Analyze IPO"` click, added broad exception catching with server-side logging and safe UI errors, aligned `active_champion` display and governance caption with `model-promotion`, and rewrote `tests/test_app.py` (`7` `AppTest` cases).

Details of every file change, allowlist, registry check, and manual GitHub setup steps are documented in `phases/Phase 29/report.md`.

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
| **Paras Healthcare Limited** | 2026-10-28 | ₹693.00 | +4.04% | -2.56% | 0.0433 | +1.59% | FORWARD |
| **M.K.Sons Fine Jewels** | 2026-11-04 | ₹162.00 | +5.56% | +4.37% | 0.4075 | None | FORWARD |
| **BLS Polymers** | 2026-11-03 | ₹150.00 | +65.33% | +53.28% | 0.8887 | None | FORWARD |
| **SFC Environmental Technologies** | 2026-11-03 | ₹330.00 | +7.61% | +5.49% | 0.3764 | None | FORWARD |
| **EAAA India Alternatives** | 2026-11-02 | ₹1665.00 | +0.63% | +5.35% | 0.3635 | None | FORWARD |
| **Bombay Coated & Special Steels** | 2026-11-05 | ₹82.00 | +10.98% | +10.14% | 0.5440 | +11.28% | FORWARD |
| **Foodlink F&B Holdings (India)** | 2026-12-03 | ₹191.00 | Pending | +2.54% | 0.0753 | +0.52% | FORWARD |
