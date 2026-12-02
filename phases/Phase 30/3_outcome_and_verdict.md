# Phase 30: Outcome and Verdict

## 1. Targets Missed and Unfixed Items (Defect Ledger)

Phase 30 completed Part 1 hardening (`D-164`) and remediated `A07` (`D-161`), `A09` (`D-162`), and `A11` + Python `3.11` pinning (`D-141`, `D-163`). Zero items in Phase 30's implementation scope remain unfixed; the following `8` historical/data-repair defects (`2` `PARTIAL`, `1` `NOT FIXED`, `5` `OPEN`) remain unresolved in `DEFECTS.md` and are triaged with concrete recommendations in `phases/Phase 30/open_defects.md`:

| ID | Severity | Status | Summary |
|---|---|---|---|
| `D-013` | Medium | `PARTIAL` | Historical Phase 7 audit URL snapshots |
| `D-026` | High | `NOT FIXED` | `data/research_runs/` artifact commit history gap |
| `D-096` | High | `PARTIAL` | Tier 2b non-Yahoo automated source reliability |
| `D-140` | High | `OPEN` | `H-21` (`scripts/retrain_challenger.py` training-window leakage across `2022Q1`+) |
| `D-142` | Low | `OPEN` | `M-18` missing direct comma-price unit test in `opi/actuals.py` & `opi/outcomes.py` |
| `D-143` | Low | `OPEN` | `M-29` missing direct unit test for `opi/stage_listing.py` NaN formatting & `preview_vs_forward._parse_date` |
| `D-151` | Medium | `OPEN` | `HD Fire Protect Limited` (`2026-10-21`) CRLF-to-LF manifest `snapshot_sha256` mismatch in `1235a59` (preventive `.gitattributes` guard added in Phase 29) |
| `D-152` | High | `OPEN` | Historical rows `0..730` lack disk manifests and 9 forward rows in `data/ipo_master.csv` show `listing_price` drift vs manifests |

---

## 2. Phase 30 Summary & Verdict

**Verdict: PASS (`A07`, `A09`, `A11` + Python `3.11` pin, and Part 1 hardening remediated and verified across `.venv311` and conda base)**

- **Part 1 (`D-164`, commits `da6e276`, `b5bc88e`, `d871f46`, `f11ed96`, `723e94b`, `151ec7a`):** Standardized `MAX_REDIRECTS = 3`, routed `scripts/watchdog.py` OpenRouter check through `guarded_get(..., ALLOWED_LLM_HOSTS)`, trimmed unused/non-fetched collector and exchange hosts from `opi/net_guard.py`, refused/verified remaining `joblib.load` callers outside `opi/score.py`, and added zero-skip workflow YAML structure/schedule/permission tests in `tests/test_ci.py`.
- **`A07` (`D-161`, commit `5423abb`):** Replaced silent preview defaults and silent `NaN` scoring with shared model-derived `prepare_preview_scoring_inputs` and `PREVIEW_DEFAULTS` in `opi/stage_preview.py` and `app/main.py` Tab 1, gated on `INCOMPLETE_INPUTS`, added A01-safe `get_market_data` macro enrichment and unchecked non-persistent `"Score with defaults anyway"` (`"NON-ACTIONABLE ESTIMATE"` + per-field `live`/`snapshot`/`default` disclosure), and extended `preview_log.csv` additively (`used_defaults`, `fallback_fields`, `input_source_states`).
- **`A09` (`D-162`, commit `2242933` + Phase 27 `d81fe0d`):** Fixed direct `python scripts/forward_mae.py` import path, resolved `*tier2b*` and `outcome_corrections.csv` manifests via `latest_manifest` cleanly without regex-first fragility, flagged incomplete legacy `tier2b` manifests explicitly as `unverified`, and preserved `n=13` / cumulative MAE `5.2962 pp`.
- **`A11` + Python `3.11` Pin (`D-141`, `D-163`, commit `b7b6ddb`):** Pinned Python `3.11` (`.python-version`, `pyproject.toml` `requires-python = ">=3.11,<3.12"`, workflows `'3.11'`), generated `59`-package cross-platform `sha256`-hashed `requirements.lock`, enforced `pip install --require-hashes -r requirements.lock` across all 5 operational workflows with documented sole exemption on `canary.yml`, added `check_hashes()` in `scripts/verify_all.py`, built `.venv311` cleanly, and documented exact setup in `README.md`.

Full implementation notes, open-defect triage, and the closed audit matrix (`A01`–`A13`) are in `phases/Phase 30/report.md` and `phases/Phase 30/open_defects.md`.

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
