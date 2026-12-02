# Phase 33 Shadow Promotion Audit (`opi/retrain.py` & `origin/main` `1b810ff`)

**Branch:** `phase-33-remediation-6` (created from `phase-32-remediation-5` at `9d38b63`; `origin/main` fetched at `9bb4e6d`, inspected `1b810ff`)  
**Scope:** Part 1 Steps 5–6 audit of [opi/retrain.py](../../opi/retrain.py), live dry-run promotion behavior, `D-140` parity comparison, pre-fix gap remediation in commit `6113553`, and forensic decomposition of `origin/main` commit `1b810ff` (`v4.3.0-202612`).  
**Protected Boundaries Preserved:** Zero edits to [model/registry.json](../../model/registry.json), [data/ipo_master.csv](../../data/ipo_master.csv), [data/ipo_holdout_test.csv](../../data/ipo_holdout_test.csv), `data/evidence/`, or [scripts/retrain_challenger.py](../../scripts/retrain_challenger.py); zero lowered promotion thresholds.

---

## 1. `evaluate_shadow_promotions` Row Selection & Pairing (`opi/retrain.py`)

Pre-fix inspection was performed on `9d38b63` ([opi/retrain.py](../../opi/retrain.py) `390–729` at `9d38b63`); hardened post-fix behavior is at `6113553` ([opi/retrain.py](../../opi/retrain.py) `391–901`).

1. **Candidate Filtering & Integrity Gate:**
   - Iterates `models.items()` from [model/registry.json](../../model/registry.json), skipping `active_champion` (`v4.0.0-champion`), any entry with `role == "retired"` or `status == "retired"` (added in `ec3b3c6`, `D-169`, such as `v4.1.0-202611`), and any entry where `role != "shadow"`.
   - Verifies SHA-256 digests (`verify_model_artifact`) fail-closed for **both** the active champion and the shadow candidate before evaluation; any mismatch emits a `KEEP` decision (`n_pairs=0`) and suppresses writing to [model/promotions_log.csv](../../model/promotions_log.csv).
2. **Outcome Map (`actual_map`):**
   - Reads [predictions/prediction_log.csv](../../predictions/prediction_log.csv) (`20` rows total: `14` `FORWARD`, `2` `TEST_NOT_FORWARD`, `4` `INVALID*`), filtering strictly to rows with `status == "FORWARD"` and non-null, non-blank `actual_gain_pct`.
   - Applies [opi/outcomes.py](../../opi/outcomes.py) `effective_outcome(a_row)` so audited corrections in [predictions/outcome_corrections.csv](../../predictions/outcome_corrections.csv) take effect (e.g. `Paras Healthcare Limited` `4.04% -> 3.90%`). Note: `effective_outcome` defaults to `DEFAULT_CORRECTIONS_PATH` when called without an explicit `corrections_path`.
3. **Candidate–Champion Pairing ([predictions/model_versions.csv](../../predictions/model_versions.csv)):**
   - Filters `cand_df` (`model_version == mod_name`) and `champ_df` (`model_version == champ_at_eval_start`).
   - Requires every evaluated row to satisfy: (a) scored strictly prior to listing (`listing_date > scored_at` calendar date in IST), (b) resolved outcome in `actual_map`, (c) not present in [data/ipo_holdout_test.csv](../../data/ipo_holdout_test.csv), (d) matching valid pre-listing champion prediction in `champ_df`, and (e) listing date strictly past the model training cutoff(s).
   - Fails closed with `NOT_ENOUGH_PAIRS` when `n_pairs < 20`.
4. **Live Repo Evaluation Result (`evaluate_shadow_promotions(execute=False)`):**
   - [predictions/model_versions.csv](../../predictions/model_versions.csv) contains `15` data rows: `13` `backfilled=True` rows (`2026-10-21` to `2026-11-05`) for `v4.0.0-champion` only, plus `2` `backfilled=False` rows for `Foodlink F&B Holdings (India)` (`listing_date = 2026-12-03`, scored `2026-11-30` by `v4.0.0-champion` and `v4.2.0-202611`), whose `actual_gain_pct` is still blank in [predictions/prediction_log.csv](../../predictions/prediction_log.csv).
   - Accordingly, registered shadow model `v4.2.0-202611` (`training_window = "2010-01-04 to 2026-11-04"`) evaluates on **`0` pairs** (`NOT_ENOUGH_PAIRS`, `Only 0 prospective paired predictions available (threshold >= 20)`).

---

## 2. `train_monthly_shadow_model` Training & Calibration Rows (`opi/retrain.py:144–388`)

- **Data Partitioning & Holdout Exclusion (`169–195`):**
  - Reads [data/ipo_master.csv](../../data/ipo_master.csv), drops rows missing `listing_gain_pct`, requires [data/ipo_holdout_test.csv](../../data/ipo_holdout_test.csv) to exist (`FileNotFoundError` fail-closed at `166–167`), excludes all exact `(normalize_company_name(company), listing_date.strftime("%Y-%m-%d"))` holdout keys, sorts ascending by `listing_date`, and splits chronologically `80% / 20%` (`split_idx = int(len(train_df) * 0.8)`).
  - First `80%` (`train_fit`): fits `HistGradientBoostingRegressor` (`203–212`) and base `HistGradientBoostingClassifier` (`215–223`).
  - Last `20%` (`cal_df`): fits `PlattCalibrator` (`230–236`) and computes Challenger's own 80% conformal half-width `round(float(np.quantile(abs(reg.predict(Xcal) - ycal_r), 0.80)), 2)` (`239–240`), raising `ValueError` if `cal_coverage < 0.75` (`POLICY_CONFORMAL_COVERAGE_FLOOR`).
  - Note: `as_of_date` (`149, 257`) only sets the `YYYYMM` version suffix; it does not filter master training rows by date.
- **Live `HEAD` Row Counts:**
  - [data/ipo_master.csv](../../data/ipo_master.csv) holds `743` valid rows (`2010-01-04` to `2026-11-04`), matching all `149` rows in [data/ipo_holdout_test.csv](../../data/ipo_holdout_test.csv) (`2025-09-17` to `2026-10-08`).
  - Excluding holdout leaves `train_df = 594` rows: **`475` fit rows** (`2010-01-04` to `2024-08-06`) + **`119` held-out calibration rows** (`2024-08-08` to `2026-11-04`), producing dry-run candidate `v4.3.0-202612` with `conformal_half_width_80 = 17.0` and `conformal_cal_coverage = 0.798`.
- **Legacy Artifact Note (`v4.2.0-202611`):**
  - Existing [model/challengers/v4.2.0-202611.joblib](../../model/challengers/v4.2.0-202611.joblib) (`created_at = 2026-11-07T22:04:38.751457+05:30`) pre-dates the `C-9` `80/20` chronological calibration split: inspecting the `.joblib` dictionary confirms `cal_clf`, `train_fit_rows`, `cal_rows`, and `conformal_cal_coverage` are absent (`None`), and its registered `conformal_half_width_80 = 10.39` was computed in-sample.

---

## 3. Holdout Isolation Analysis (`data/ipo_holdout_test.csv`)

1. **Direct `(normalize_company_name, listing_date)` Match:** Excluded across all `149/149` holdout rows in `train_monthly_shadow_model` (`172–186`) and excluded in `evaluate_shadow_promotions` (`564–573, 724–726`).
2. **Shifted-Date / Spelling Mismatch Path (Audit Finding):**
   - In `train_monthly_shadow_model` (`176–185`), if `normalize_company_name(company)` appears in `h_comps` under a different `listing_date`, the code prints `[WARN] Holdout company ... found in master under different date ...` to `stderr` **and still includes the row in `train_fit`/`cal_df`**.
   - In `evaluate_shadow_promotions` (`724–726`), holdout exclusion is likewise keyed on `(norm_co, ld_date)` (now date-normalized via `_parse_iso_date`). On the live repository, [predictions/prediction_log.csv](../../predictions/prediction_log.csv) has `Kisshtipo` (`2026-05-08`) marked `status = TEST_NOT_FORWARD` (filtered out at `539`), and all `14` `FORWARD` rows have `listing_date >= 2026-10-21`, after the holdout window (`2025-09-17` to `2026-10-08`).
3. **Upstream Writers (`opi/log.py` & `scripts/promote_forward_rows.py`):**
   - [opi/log.py](../../opi/log.py) `_score_and_record_shadow_models` (`251–317`) writes [predictions/model_versions.csv](../../predictions/model_versions.csv) without filtering by holdout membership or `training_window`; `evaluate_shadow_promotions` is therefore the authoritative isolation and cutoff gate (and `backfilled=True` rows are gated by `scored_at < listing_date` and `listing_date > cutoff_end` rather than by flag alone).
   - [scripts/promote_forward_rows.py](../../scripts/promote_forward_rows.py) contains zero references to `ipo_holdout_test.csv`, so any holdout-era row promoted into master with a shifted date would rely only on exact key exclusion or trigger the `[WARN]` path in `train_monthly_shadow_model`.

---

## 4. Promotion Metrics Source vs `docs/retraining_policy.md` Section 6

| Check | `evaluate_shadow_promotions` Implementation (`opi/retrain.py`) | Policy Reference ([docs/retraining_policy.md](../../docs/retraining_policy.md)) | Alignment Notes |
|---|---|---|---|
| Minimum paired sample | `n_pairs >= 20` (`760`), else `NOT_ENOUGH_PAIRS` | Sec 6.3 (`>= 20` listed IPOs scored pre-listing) | Exact match |
| Point MAE delta | `delta = mean_absolute_error(y_true, pred_cand) - mean_absolute_error(y_true, pred_champ) < 0.0` (`785–787, 818`) | Sec 6.3 (`Delta(MAE) < 0`) | Exact match |
| 95% paired bootstrap CI | `paired_bootstrap_diff(..., n_resamples=2000, seed=42)` (`71–87, 788`), `ci_high <= 0.5` (`819`) | Sec 6.3 (`2,000` resamples, `seed 42`, upper bound `<= +0.5 pp`) | Exact match |
| Brier score parity | `y_binary = (y_true > 10.0).astype(int)`, `brier_delta <= 0.005` (`783, 790–792, 820`) | Sec 6.3 (`<= 0.005` worse than champion) | Exact match |
| Equal-Freq ECE parity | **Yes — checked inside `evaluate_shadow_promotions`**: `ece_eqfreq(..., k=10)` (`90–105, 795–797`), `ece_delta <= 0.01` (`821`) | Sec 6.3 (`ECE delta <= 0.01`) | Exact match; omitted from [model/promotions_log.csv](../../model/promotions_log.csv) columns |
| Conformal 80% coverage | **Yes — checked inside `evaluate_shadow_promotions`**: `mean(abs(y_true - pred_cand) <= half_w) >= 0.75` (`67–68, 799–807, 822`) | Sec 6.3 (`>= 75%` floor); Sec 3.3 adds `[75%, 95%]` ceiling & `>50%` tail-pop check | Sec 6.3 `>= 75%` floor enforced (`6113553` removes Champion `23.13` fallback); `<= 95%` ceiling & tail-pop not added to Sec 6 |
| Cooldown period | `(today - last_promo_date).days >= 60` from latest `PROMOTE` in [model/promotions_log.csv](../../model/promotions_log.csv) (`575–589, 809–815, 846`) | Sec 6.3 (`>= 60` days since prior promotion) | Exact match |

---

## 5. Pre-Fix D-140-Class Gaps (`9d38b63`) vs Remediation (`6113553`)

### Comparison Against the 3 `D-140` Rules (Pre-Fix `9d38b63` State)

1. **Rule 1 — Strictly Post-Cutoff Past BOTH Champion & Shadow Windows (`n < 20` fail closed):**
   - *Clean pre-fix:* Checked candidate `t_end` when `" to "` was present; failed closed on `< 20` pairs (`NOT_ENOUGH_PAIRS`).
   - *Gaps found:*
     - **Gap 1 (Champion cutoff ignored & missing window fail-open):** Pre-fix `evaluate_shadow_promotions` never read `champ_meta.get("training_window")`, permitting active champion predictions inside Champion's own training window to be scored against a shadow candidate; additionally, `if " to " in t_window:` (`9d38b63` `L575`) failed open whenever candidate `training_window` was missing/malformed (and threw `ValueError` if `" to "` appeared more than once).
     - **Gap 4 (Raw string date comparisons):** Pre-fix `ld = str(c_row["listing_date"]).strip()` and `sa = str(c_row["scored_at"])[:10]` (`9d38b63` `L443, 552–578`) turned missing `listing_date` (`NaN`) into `"nan"`, causing raw string comparisons (`"nan" <= "2026-..."` since `'n' > '2'`) to evaluate `False` and bypass **both** pre-listing (`ld <= sa`, `ld <= champ_sa`) and cutoff (`ld <= t_end`) filters; empty `scored_at` (`""`) likewise bypassed `ld <= ""`; UTC vs IST date boundaries were ignored by `[:10]`; and duplicate candidate rows / `.iloc[0]` champion matching were unguarded.
2. **Rule 2 — Holdout Isolation:**
   - *Clean pre-fix:* `train_monthly_shadow_model` failed closed on missing `holdout_path` and excluded all `149` exact holdout keys; `evaluate_shadow_promotions` excluded exact `(norm_co, ld)` matches when `holdout_path` existed.
   - *Gaps found:*
     - **Gap 3 (Missing `holdout_path` fail-open & unnormalized holdout dates):** Pre-fix `evaluate_shadow_promotions` gated holdout loading with `if h_path.exists():` (`9d38b63` `L454`), failing open (`h_keys = set()`) if `holdout_path` was missing, and compared raw `h_df["listing_date"].astype(str).str.strip()` (`L456`) without date normalization. (Also note the shifted-date `[WARN]`-only path in `train_monthly_shadow_model:176–180` documented in Section 3.)
3. **Rule 3 — Challenger's Own Calibration / Policy Parity:**
   - *Clean pre-fix:* `train_monthly_shadow_model` calibrated `PlattCalibrator` and `conformal_half_width_80` on a `20%` held-out chronological split enforcing `>= 0.75`; `evaluate_shadow_promotions` enforced all Section 6.3 statistical thresholds and `validate_execute_environment()`.
   - *Gap found:*
     - **Gap 2 (Silent Champion `23.13` Conformal Fallback):** Pre-fix `evaluate_shadow_promotions` line `638` executed `half_w = float(mod_meta.get("conformal_half_width_80", 23.13))`, silently reusing Champion `v4.0.0-champion`'s `23.13` half-width whenever candidate metadata lacked `conformal_half_width_80` (and crashed with `TypeError`/`ValueError` on `None` or `"not computed"`).

### Remediation Landed in Commit `6113553`

Commit `6113553` (`fix(p33-part1): harden evaluate_shadow_promotions cutoffs, holdout gate, and conformal check`) resolved all 4 `evaluate_shadow_promotions` gaps without lowering any promotion threshold:
- Added `_parse_iso_date` (`394–429`, normalizing `scored_at` and `decided_at` to `IST` and rejecting `NaN`/empty/bare numeric/year-month values) and `_clean_company_name` (`466–478`).
- Added `_parse_training_window_end` (`432–446`) and enforced `cutoff_end = max(champ_t_end, cand_t_end)` (`658–680`), failing closed with `0` pairs / `NOT_ENOUGH_PAIRS` when either Champion or Candidate lacks a valid `YYYY-MM-DD to YYYY-MM-DD` window.
- Enforced fail-closed `FileNotFoundError` when `holdout_path` does not exist (`518–519`) and normalized holdout keys via `_parse_iso_date` (`564–573`).
- Deduplicated candidate `(norm_co, ld_date)` pairs (`706, 728–730`), pre-indexed valid post-cutoff pre-listing champion rows (`686–702`), and verified finite `pred_gain_pct` / `pred_prob_gt10` values (`695–701, 738–744`).
- Added `_parse_positive_float` (`449–463`) and removed the `23.13` fallback (`800–807, 859–865`), failing closed (`coverage_ok = False` -> `KEEP`) when candidate `conformal_half_width_80` is missing, `"not computed"`, `<= 0`, or non-finite.
- **TDD Red -> Green Verification:** [tests/test_shadow_promotion_audit.py](../../tests/test_shadow_promotion_audit.py) (`31` tests total) ran Red before editing `opi/retrain.py` (**`29 failed, 1 passed`** control) -> Green after fix (**`31 passed`**); 5-file targeted suite ([tests/test_shadow_promotion_audit.py](../../tests/test_shadow_promotion_audit.py), [tests/test_promotion.py](../../tests/test_promotion.py), [tests/test_retraining.py](../../tests/test_retraining.py), [tests/test_model_integrity.py](../../tests/test_model_integrity.py), [tests/test_part3_retraining.py](../../tests/test_part3_retraining.py)) passed **`76 passed`** (with mock fixture updates only for missing `training_window` / `conformal_half_width_80` / `holdout_path` in unrelated gate tests, preserving all assertions).
- **Live Dry-Run Verification:** `.venv311/bin/python -m opi.retrain` on `6113553` produces `Candidate: v4.2.0-202611 vs Champion: v4.0.0-champion | Pairs: 0 | Decision: NOT_ENOUGH_PAIRS | Reason: Only 0 prospective paired predictions available (threshold >= 20)` while leaving [model/registry.json](../../model/registry.json) and `data/` untouched.

---

## 6. Forensic Audit of `origin/main` Commit `1b810ff` & `v4.3.0-202612`

- **Commit Metadata:** `1b810ffb5428f4f60d34367dc3763de24b79a098` (`2026-12-01 16:16:29 +0000`, `github-actions[bot]`), `"retrain(auto): monthly shadow model retraining and promotion evaluation"`. Executed on `origin/main` (`1b810ff^` = `27df873`) under the pre-`D-156` `.github/workflows/monthly_retrain.yml` (which still ran `promote_forward_rows.py --apply`, `python -m opi.retrain --execute`, `scripts/retrain_challenger.py --no-rolling --report docs/monthly_challenger_comparison.md`, and pushed directly to `main`).
- **Files Changed (`git show --stat 1b810ff`, 7 files):**
  - `dashboard/index.html` (`+5/-5`)
  - `data/ipo_master.csv` (`+1`)
  - `data/promotions.csv` (`+1`)
  - `docs/monthly_challenger_comparison.md` (`+6/-6`)
  - `model/challengers/v4.3.0-202612.joblib` (`0 -> 852,967` bytes)
  - `model/promotions_log.csv` (`+2`)
  - `model/registry.json` (`+12`)

### Artifact Comparison: `v4.3.0-202612` (`1b810ff`) vs `v4.2.0-202611` (`HEAD`)

| Field | `v4.2.0-202611` (Current Branch) | `v4.3.0-202612` (`1b810ff` Only) |
|---|---|---|
| `created_at` | `2026-11-07T22:04:38.751457+05:30` | `2026-12-01T21:44:20.940915+05:30` |
| `role` / `champion` | `shadow` / `false` (`active_champion` = `v4.0.0-champion`) | `shadow` / `false` (`active_champion` = `v4.0.0-champion`) |
| `training_window` | `2010-01-04 to 2026-11-04` | `2010-01-04 to 2026-11-05` |
| `train_rows` | `594` (of `743` master minus `149` holdout) | `595` (of `744` master minus `149` holdout) |
| `cal_clf` (`PlattCalibrator`) | Absent (pre-`C-9` artifact) | Present (`PlattCalibrator`) |
| `train_fit_rows` / `cal_rows` | `None` / `None` | `476` (`2010-01-04..2024-08-08`) / `119` (`2024-08-09..2026-11-05`) |
| `conformal_half_width_80` | `10.39` (in-sample) | `17.62` (held-out `cal_df`, `conformal_cal_coverage = 0.7983`) |
| `sha256` | `5acf4ad0902a99774058cf3fc678abef9f46a66aae3efad41a0951495686da44` | `025a1c15f269d8e1bf508ae0711ae350b44890831d5e0f784242f29b32157571` |

### Dependency Decomposition of `1b810ff`

1. **Outputs Produced by `scripts/promote_forward_rows.py --apply` + `python -m opi.retrain --execute` (NOT `retrain_challenger.py`):**
   - `data/ipo_master.csv` (`+1` row: `Bombay Coated & Special Steels`, `2026-11-05`, total `744`) and `data/promotions.csv` (`+1` row).
   - `model/challengers/v4.3.0-202612.joblib` and `model/registry.json` (`+12` lines registering `v4.3.0-202612` as `role="shadow"`, leaving `active_champion` unchanged at `v4.0.0-champion`).
   - `model/promotions_log.csv` (`+2` rows at `2026-12-01T21:44:21.070539+05:30` for `v4.2.0-202611` and `v4.3.0-202612`, both `n_pairs=0`, `NOT_ENOUGH_PAIRS`).
   - `dashboard/index.html` (`Shadow Models: 1 -> 2`, `v4.3.0-202612` table entry, and the 2 `NOT_ENOUGH_PAIRS` rows).
2. **Outputs Produced by Flawed Pre-Fix `scripts/retrain_challenger.py --no-rolling` (`D-140`):**
   - **Entirety of `docs/monthly_challenger_comparison.md` in `1b810ff`:** Point MAE `9.68%` vs `10.51%` (`+0.83%`, `FAIL`), 95% CI `[+0.15%, +1.57%]` (`FAIL`), ECE `0.0695` vs `0.0711` (`+0.0016`, `PASS`), Brier `0.1393` vs `0.1422` (`+0.0028`, `PASS`), ROC-AUC `0.8793` vs `0.8823`, 80% Conformal Coverage `90.6%` vs `90.6%` (`+0.0 pp`, `PASS`), and `DO NOT PROMOTE`.
   - Verifying the unfixed `--no-rolling` 80/20 split on `1b810ff`'s `744`-row `data/ipo_master.csv`: `df_train` (`595` rows, `2010-01-04..2025-10-01`) leaked **`13` `data/ipo_holdout_test.csv` rows** into Challenger training/calibration, `df_test` (`149` rows, `2025-10-01..2026-11-05`) leaked **`136` of `149` (`91.3%`) `data/ipo_holdout_test.csv` rows** into evaluation, and Challenger coverage reused Champion's `23.13%` half-width. As documented in [retrain_eval_findings.md](../Phase%2032/retrain_eval_findings.md), those `v4.3.0-202612` comparison metrics are invalid for promotion decisions.

Note: On `phase-33-remediation-6` (`6113553`), [model/registry.json](../../model/registry.json) remains untouched (`v4.0.0-champion` active, `v4.1.0-202611` retired, `v4.2.0-202611` shadow).
