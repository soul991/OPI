# Phase 30 (Audit Remediation 4) Design Specification

**Date:** 2026-12-01  
**Branch:** `phase-30-remediation-4` (from `phase-29-remediation-3` @ `e2f347a`)  
**Scope:** `A07` (`D-161`), `A09` (`D-162`), `A11` + Python `3.11` pin (`D-141`, `D-163`), and Part 1 verification hardening (`D-164`).

---

## 1. Part 1 Hardening Summary (Pre-Gate)

1. `opi/actuals.py:33`: `MAX_REDIRECTS` lowered from `4` to `3` matching `opi/net_guard.py:329`; stale docstring updated in `opi/ingest.py:478`; redirect rejection unit test added in `tests/test_actuals_offline.py` (`da6e276`).
2. `scripts/watchdog.py:137-155`: `check_openrouter_free_models` routed through `opi.net_guard.guarded_get(..., allowed_hosts=ALLOWED_LLM_HOSTS, getter=requests.get)`, blocking unsafe config URLs/redirects (`b5bc88e`). Fixed-host `urllib` callers (`opi/notify.py` -> `api.telegram.org`, `scripts/verify_pages.py` -> `soul991.github.io`, `catalyst/*` -> `api.telegram.org` / `api.github.com`) and `yfinance` calls remain documented as out of guard scope.
3. `opi/net_guard.py`: trimmed unused/non-fetched collector and exchange hosts (`d871f46`), keeping strictly exact hosts fetched in active code:
   - `ALLOWED_COLLECTOR_HOSTS` (`6`): `www.chittorgarh.com`, `www.investorgain.com`, `www.nseindia.com`, `api.bseindia.com`, `groww.in`, `api.moneycontrol.com`.
   - `OFFICIAL_EXCHANGE_HOSTS` (`3`): `www.nseindia.com`, `www.bseindia.com`, `api.bseindia.com`.
   - `ALLOWED_LLM_HOSTS` (`2`): `openrouter.ai`, `generativelanguage.googleapis.com`.
   - `ALLOWED_RAW_DATA_HOSTS` (`1`): `raw.githubusercontent.com`.
4. `joblib.load` outside `opi/score.py`: inactive historical scripts `model/evaluate_holdout.py`, `model/predict.py`, and `scripts/phase4_split.py::score_phase2_model` raise `RuntimeError("deprecated, unverified joblib.load")`; `scripts/log_prediction.py::load_model` routes default loading through `opi.score.load_champion_model()` and explicit paths through `opi.score.verified_joblib_load()` against `model/registry.json` (`f11ed96`).
5. Workflow YAML validation (`tests/test_ci.py`, `723e94b`, `151ec7a`): validates all 6 `.github/workflows/*.yml` files via `yaml.safe_load` (with zero-skip pure-Python YAML block/list parser fallback when `PyYAML` is absent in minimal `.venv311`), enforces zero `--execute`/`--apply`/`OPI_PROMOTION_APPROVED` in scheduled workflows, read-only permissions + zero git mutation in `monthly-shadow-audit` and `canary.yml`, bounded operational pushes only in `daily.yml`/`watchdog.yml`, and `workflow_dispatch`-only + `environment: model-promotion` on `model-promotion`.

---

## 2. Part 2 (`A07`): No Silent Fabricated Inputs in Preview (`D-161`)

### Shared Validation Layer & Model-Derived Required Fields

Inspected `opi/score.py::prep_features_for_scoring` (`L215-248`) and both `reg._predictors` / `clf._predictors` in `model/ipo_model_phase4.joblib` (`v4.0.0-champion`) and `model/challengers/v4.2.0-202611.joblib`. Both tree artifacts consume `issue_price` (`113` reg / `127` clf splits in champion) and `lot_size` (`46` reg / `58` clf splits in champion) directly in `art["features"]`, along with issue structure, subscription demand, exchange, and macro features (`issue_size_cr` flows through `X["issue_size_cr"]`, `X["log_issue_size"]`, and `check_feature_ranges`). Metadata/display fields (`open_date`, `close_date`, `listing_date`, `company`, `notes`, `gmp_source`, `gmp_as_of`, `sub_as_of`) are never consumed by `prep_features_for_scoring` and are excluded from model input requirements (`close_date` is needed only when resolving live `get_market_data(as_of_date=close_date)`).

Both `opi/stage_preview.py` and `app/main.py` Tab 1 share ONE named constant `PREVIEW_DEFAULTS` and ONE validation helper `prepare_preview_scoring_inputs(...)` (defined in `opi/stage_preview.py`):

- **Required model inputs with NO safe default (`must always be live/snapshot; even allow_defaults=True refuses if missing`):** `issue_price`, `lot_size`, `sub_total`.
- **Required model inputs historically defaulted (`PREVIEW_DEFAULTS` only substitutes when explicit `allow_defaults=True`):**
  - `nifty_30d_return`: `2.0`
  - `india_vix`: `14.0`
  - `recent_ipo_avg_gain`: `10.0`
  - `issue_size_cr`: `500.0`
  - `fresh_issue_pct`: `50.0`
  - `ofs_pct`: `50.0`
  - `sub_qib`: `0.0`
  - `sub_nii`: `0.0`
  - `sub_retail`: `0.0`
  - `exchange`: `"BOTH"`
- **Optional signals (kept `None` / `np.nan` when absent, never fabricated):** `gmp_pct` (governed by Regime A vs Regime B/C rules), `pe_ratio`, `peer_median_pe`, `debt_equity`, `sector`.
- Any `None`, `NaN`, or empty/`TBD`/`N/A` text counts as missing (`0`/`0.0` is preserved as valid).
- When `get_market_data` raises `MarketDataUnavailable` or `compute_recent_ipo_avg_gain` raises `ValueError` (0 eligible rows), the 3 macro fields remain missing (`None`) with explicit failure reasons—never silently replaced with `(2.0, 14.0, 10.0)`.
- When any required field is missing and `allow_defaults=False` (default): validation returns status `INCOMPLETE_INPUTS`, `pred_gain_pct=None`, `pred_prob_gt10=None`, `pi_lower=None`, `pi_upper=None`, listing every missing field and reason.

### Explicit Opt-In, Output Labeling, and Additive Log Schema

- `app/main.py` Tab 1 enriches macro features via `get_market_data` using A01-guarded date (`close_date`), treating `MarketDataUnavailable` / `ValueError` as missing macro fields, runs the same `prepare_preview_scoring_inputs(...)`, displays `INCOMPLETE_INPUTS` with missing fields and reasons when incomplete, and renders an unchecked `"Score with defaults anyway"` checkbox (non-persistent across reruns unless explicitly re-checked during submission, or reset cleanly outside explicit opt-in runs).
- When `allow_defaults=True` (`"Score with defaults anyway"` checked) and no non-defaultable field (`issue_price`, `lot_size`, `sub_total`) is missing: output displays **`"NON-ACTIONABLE ESTIMATE"`** prominently at the top, plus a breakdown listing every substituted field with its value and source state (`live`, `snapshot`, `default`).
- `PREVIEW_COLUMNS` in `opi/stage_preview.py` adds 3 columns at the end (additive schema upgrade preserving all existing historical row values untouched so old rows read back as empty strings `""`): `used_defaults`, `fallback_fields`, `input_source_states`.

---

## 3. Part 3 (`A09`): Tier 2b Provenance in `scripts/forward_mae.py` (`D-162`)

- Add `ROOT_DIR` `sys.path.insert(0, ...)` guard in `scripts/forward_mae.py` so `python scripts/forward_mae.py` runs directly without `PYTHONPATH=.`.
- Use normalized matching on `outcome_corrections.csv` (`company`, `listing_date[:10]`) while keeping `n` (`13`) and `mae` (`5.2962 pp`) math strictly driven by `prediction_log.csv` + `outcome_corrections.csv` overrides.
- Resolve provenance cleanly via `latest_manifest`:
  1. When `latest_manifest` yields a manifest (`*tier2b*`, Tier 2, or Tier 1), extract `evidence_file`, `outcome_source` (`tier2b` / `tier2` / `tier1`, falling back cleanly on `source_role == "tier2b_primary"` -> `"tier2b"`), verification status (distinguishing verified manifests from legacy/incomplete manifests missing `verification_status` or `snapshot_sha256`, which render explicitly as `unverified`), and `official_opening_price` (or read-only legacy `parsed_open_price` fallback when present).
  2. Support preferring/resolving `*tier2b*` manifests cleanly (checking `_chittorgarh_tier2b` alongside exact stems in `forward_mae.py` and/or resolving the `outcome_corrections.csv` `evidence_path` manifest via `latest_manifest` on its stem, reading `official_opening_price` / legacy `parsed_open_price` directly instead of scraping `reason` text with a fragile regex).
- Preserve `outcome_corrections.csv` override precedence for `Paras Healthcare Limited` (`720.00`, `4.04%`, `tier2b`, unverified legacy `_chittorgarh_tier2b.json` provenance) without editing `data/` or legacy evidence files.

---

## 4. Part 4 (`A11` + Python `3.11` Pin): Reproducible Environment (`D-141`, `D-163`)

- **Single Python Version (`3.11`):**
  - Create `.python-version` containing `3.11`.
  - Set `requires-python = ">=3.11,<3.12"` in `pyproject.toml`; update `tests/test_part4_ci_ops.py:197` to match.
  - Keep all 6 `.github/workflows/*.yml` on `python-version: '3.11'`.
- **Cross-Platform `--require-hashes` `requirements.lock`:**
  - Keep all 10 top-level packages at their existing pinned versions in `requirements.lock` (no silent upgrades; zero `pip-tools` or `uv` installed globally).
  - Use a temporary `/tmp/p30_tools` virtualenv on `/opt/homebrew/bin/python3.11` to compile all transitive dependencies (`56` packages including `pydantic`, `pytest`, `beautifulsoup4`, `streamlit`, `yfinance`) for Python `3.11` and populate SHA-256 hashes covering **both** `manylinux` (`ubuntu-24.04` CI) and `macosx arm64` (local `.venv311`) wheels/sdists. Report immediately if any pinned version lacks hashes for either platform.
- **Workflow Enforcement & Sole Exemption (`canary.yml`):**
  - Update all 5 operational workflows (`daily.yml`, both jobs in `monthly_retrain.yml`, `notify.yml`, `probe_sources.yml`, `watchdog.yml`) to `pip install --require-hashes -r requirements.lock` (and update `tests/test_ci.py:157,160`).
  - Keep `canary.yml` explicitly exempt (`pip install --upgrade -r requirements.txt` on Python `3.11`, `contents: read`, zero push/commit/write) with an inline exemption comment in `canary.yml` and a strict test in `tests/test_ci.py` asserting `canary.yml` is the sole workflow allowed to skip `--require-hashes -r requirements.lock`.
- **Checker & Project Venv (`.venv311`):**
  - Add `check_hashes()` to `scripts/verify_all.py`: fails if any requirement entry in `requirements.lock` lacks `--hash=sha256:` (handling multi-line `\` continuations) or if any workflow `pip install` outside `canary.yml` lacks `--require-hashes`. Add unit tests for `check_hashes()`.
  - Add `.venv311/` to `.gitignore`, document exact `.venv311` setup commands in `README.md`, create `.venv311` using `/opt/homebrew/bin/python3.11` + `pip install --require-hashes -r requirements.lock`, and run full `pytest -q` and `scripts/verify_all.py` in both `.venv311` (authoritative) and conda base `3.14` (without modifying conda base).
