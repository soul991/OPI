# Phase 30 Report: Audit Remediation 4 (`A07`, `A09`, `A11`, Python `3.11` Pin)

**Branch:** `phase-30-remediation-4` (branched from `phase-29-remediation-3` at `e2f347a`)  
**Authoritative Interpreter:** `.venv311/bin/python` (`Python 3.11.18`, hash-verified from `requirements.lock`)  
**Commits:**
- **Part 1 (`D-164`):** `da6e276` (`MAX_REDIRECTS=3` + `ingest.py:478`), `b5bc88e` (`watchdog.py` -> `net_guard`), `d871f46` (`net_guard` allowlist trim), `f11ed96` (`joblib.load` refusals/verification), `723e94b` & `151ec7a` (zero-skip workflow YAML structure/schedule tests).
- **Spec, Plan & Gates:** `95d5b66` (design spec & plan), `a4d37f2` (`phase30-gate-a`), `546abf6` (`phase30-preregistration`).
- **Implementation:** `2242933` (`A09` / `D-162`), `b7b6ddb` (`A11` / `D-141` & `D-163`), `5423abb` (`A07` / `D-161`), plus closeout `DEFECTS.md` and `phases/Phase 30/` commit.

---

## 1. Part 1 Results (Phase 29 Verification & Hardening)

Full evidence is documented in `phases/Phase 30/prev_phase_check.md`.

1. **Git state, baseline tests, & Phase 29 links:** Started cleanly on `e2f347a` (`660 passed`, `verify_all.py`: `103 pass, 1 warn, 0 fail`). All cited commits and regression tests for `D-144`, `D-150`, `D-156..D-160` matched via `git show --stat`; `phases/Phase 29/` had 6 `.md` files with zero stray directories and valid relative paths.
2. **Redirect consistency (`da6e276`):** Unified `opi/actuals.py:33` `MAX_REDIRECTS = 3` with `opi/net_guard.py:329`, fixed stale `requests.get` docstring at `opi/ingest.py:478`, and added `tests/test_actuals_offline.py::test_fetch_exchange_page_rejects_more_than_three_redirects`.
3. **Outbound HTTP audit (`b5bc88e`):** Routed `scripts/watchdog.py::check_openrouter_free_models` through `guarded_get(..., allowed_hosts=ALLOWED_LLM_HOSTS)` so `config/research_models.json` or custom paths cannot bypass `net_guard`. Fixed-host `urllib` callers (`opi/notify.py` -> `api.telegram.org`, `scripts/verify_pages.py` -> `soul991.github.io`, `catalyst/*` -> `api.telegram.org`/`api.github.com`) and `yfinance` calls (`finance.yahoo.com` / `query1.finance.yahoo.com` / `query2.finance.yahoo.com`) remain explicitly documented out of guard scope.
4. **`joblib.load` outside `opi/score.py` (`f11ed96`):** Inactive legacy scripts (`model/evaluate_holdout.py`, `model/predict.py`, `scripts/phase4_split.py::score_phase2_model`) now raise `RuntimeError("deprecated, unverified joblib.load")`; `scripts/log_prediction.py::load_model()` routes through `load_champion_model` / `verified_joblib_load`; zero raw `joblib.load` calls remain outside `opi/score.py` across `opi/`, `scripts/`, and `model/`.
5. **Workflow YAML checks (`723e94b`, `151ec7a`):** Added tests in `tests/test_ci.py` parsing all 6 `.github/workflows/*.yml` files (with a pure-Python fallback parser when `PyYAML` is absent so `.venv311` runs with `0` skipped tests), asserting zero `--execute`/`--apply` in scheduled workflows, read-only permissions + zero git push/commit in `monthly-shadow-audit` and `canary.yml`, bounded operational pushes in `daily.yml`/`watchdog.yml`, and `workflow_dispatch`-only + `environment: model-promotion` on `model-promotion`.
6. **Final trimmed `opi/net_guard.py` allowlists (`d871f46`, exact match only):**
   - `ALLOWED_COLLECTOR_HOSTS` (`6`): `www.chittorgarh.com`, `www.investorgain.com`, `www.nseindia.com`, `api.bseindia.com`, `groww.in`, `api.moneycontrol.com` (removed 8 non-fetched/header/substring/unused entries: `chittorgarh.com`, `investorgain.com`, `nseindia.com`, `www.bseindia.com`, `bseindia.com`, `www.groww.in`, `www.moneycontrol.com`, `moneycontrol.com`).
   - `OFFICIAL_EXCHANGE_HOSTS` (`3`): `www.nseindia.com`, `www.bseindia.com`, `api.bseindia.com` (removed `nseindia.com`, `bseindia.com`).
   - `ALLOWED_LLM_HOSTS` (`2`): `openrouter.ai`, `generativelanguage.googleapis.com`.
   - `ALLOWED_RAW_DATA_HOSTS` (`1`): `raw.githubusercontent.com`.
   - Post-Part-1 full suite: `677 passed, 337 warnings in 61.60s`.

---

## 2. Interpreter & Lockfile Decisions (`A11` — `b7b6ddb`, `D-141`, `D-163`)

- **Version mismatch resolved:** Conda base ran `Python 3.14.6` (`scikit-learn==1.9.0`, emitting unpickle `InconsistentVersionWarning` against `1.9.1` model artifacts), whereas CI workflows, Catalyst (`python_3_11`), and `requirements.lock` (`scikit-learn==1.9.1`) targeted **Python `3.11`**.
- **Single source of truth (`3.11`):** Created `.python-version` (`3.11`), updated `pyproject.toml` to `requires-python = ">=3.11,<3.12"`, kept `'3.11'` across all 6 workflows, added `.venv311/` to `.gitignore`, and documented exact `.venv311` creation commands in `README.md` (`Quickstart & Commands` Section 0a).
- **Cross-platform hashed lockfile (`59` packages):** Generated using `pip-tools` inside an isolated `/tmp/p30_tools_311` Python `3.11.18` venv (cleaned up; zero global installs; conda base untouched) keeping all originally pinned package versions intact without bumps (resolved all 56+ transitive deps including `watchdog==6.0.0` for Linux CI), and populated PyPI SHA-256 hashes verified across both `linux x86_64` and `macosx arm64`.
- **Workflow enforcement & `canary.yml` exemption:** Updated all 5 operational workflows (`daily.yml`, both jobs in `monthly_retrain.yml`, `notify.yml`, `probe_sources.yml`, `watchdog.yml`) to `pip install --require-hashes -r requirements.lock`. Left `canary.yml` explicitly exempt (`pip install --upgrade -r requirements.txt` on Python `3.11`, `contents: read`, zero push/commit/write), documented inside `canary.yml`, enforced as the sole exemption in `tests/test_ci.py::test_canary_sole_require_hashes_exemption_and_python_311`, and enforced by `scripts/verify_all.py::check_hashes()` (skipping only `canary.yml` by exact filename, tested in `tests/test_verify_all_hashes.py`).
- **Dual-Interpreter Verification Results (Authoritative `.venv311` vs Conda Base):**
  - **`.venv311` (`Python 3.11.18`, built with `--require-hashes -r requirements.lock`):**
    - `pytest -q`: **`701 passed, 14 warnings`** (`0` failed, `0` skipped; `scikit-learn==1.9.1` matches champion/shadow artifacts with zero version mismatch warnings).
    - `scripts/verify_all.py`: **`SUMMARY: 105 pass, 2 warn, 0 fail`** (`check_hashes` passed on `59` lock entries and `5` non-canary workflows; fresh-clone pytest `701 passed, 14 warnings`).
  - **Conda base (`/opt/anaconda3/bin/python`, `Python 3.14.6`):**
    - `pytest -q`: **`701 passed, 329 warnings`** (`0` failed, `0` skipped; pre-existing `InconsistentVersionWarning` from `scikit-learn 1.9.0` unpickling `1.9.1` artifacts).

---

## 3. `A07` Behavior & Model-Derived Required Feature List (`5423abb`, `D-161`)

Both `opi/stage_preview.py` and `app/main.py` Tab 1 share `PREVIEW_DEFAULTS`, `PREVIEW_REQUIRED_FIELDS`, and `prepare_preview_scoring_inputs(...)` (`opi/stage_preview.py`). Inspected `opi/score.py::prep_features_for_scoring` and actual split counts inside `model/ipo_model_phase4.joblib` (`v4.0.0-champion` `reg._predictors` / `clf.base_clf._predictors`): **`issue_price` (`113` reg / `127` clf splits) and `lot_size` (`46` reg / `58` clf splits) are actively consumed model features**, so they are included among required inputs (`PREVIEW_NON_DEFAULTABLE_FIELDS` alongside `sub_total`), while non-model metadata (`open_date`, `close_date`, `listing_date`, `company`, `notes`, `gmp_source`, `gmp_as_of`, `sub_as_of`) is excluded from required scoring features (`close_date` is used only for A01 macro date lookup).

| Input Field | Mapped Model Feature(s) | Split / Pipeline Role | Default (`PREVIEW_DEFAULTS`) |
|---|---|---|---|
| `issue_price` | `issue_price` | `113` reg / `127` clf splits | None (always required) |
| `lot_size` | `lot_size` | `46` reg / `58` clf splits | None (always required) |
| `sub_total` | `sub_total`, `log_sub_total`, `qib_demand_share`, `gmp_x_sub` | `90` reg / `169` clf direct splits | None (always required) |
| `issue_size_cr` | `issue_size_cr`, `log_issue_size`, range guard | `all_num` + `check_feature_ranges` | `500.0` (opt-in only) |
| `fresh_issue_pct` | `fresh_issue_pct` | `57` reg / `106` clf splits | `50.0` (opt-in only) |
| `ofs_pct` | `ofs_pct` | `123` reg / `139` clf splits | `50.0` (opt-in only) |
| `sub_qib` | `sub_qib`, `sub_retail_vs_qib`, `log_sub_qib`, `qib_demand_share` | `27` reg / `47` clf direct splits | `0.0` (opt-in only) |
| `sub_nii` | `sub_nii`, `sub_hni_vs_retail`, `log_sub_nii` | `106` reg / `150` clf direct splits | `0.0` (opt-in only) |
| `sub_retail` | `sub_retail`, `sub_retail_vs_qib`, `sub_hni_vs_retail`, `log_sub_retail` | `142` reg / `218` clf direct splits | `0.0` (opt-in only) |
| `nifty_30d_return` | `nifty_30d_return` | `40` reg / `27` clf splits | `2.0` (opt-in only) |
| `india_vix` | `india_vix`, `is_high_vix` | `108` reg / `336` clf direct splits | `14.0` (opt-in only) |
| `recent_ipo_avg_gain` | `recent_ipo_avg_gain`, `gmp_vs_recent_avg` | `128` reg / `412` clf direct splits | `10.0` (opt-in only) |
| `exchange` | `exchange` | `82` reg / `298` clf splits | `"BOTH"` (opt-in only) |

- Optional model features (`gmp_pct`, `pe_ratio`, `peer_median_pe`, `debt_equity`, `sector`) stay `None`/`NaN` when absent and are never fabricated.
- On `None`, `NaN`, empty/`TBD`, `MarketDataUnavailable`, or zero-eligible `ValueError`: `prepare_preview_scoring_inputs` returns `INCOMPLETE_INPUTS` (`pred_gain_pct=None`, `score_ipo` never invoked) listing every missing field and reason.
- **Opt-in UX & logging:** `app/main.py` Tab 1 enriches missing macro features via A01-guarded `get_market_data` (`MarketDataUnavailable` -> missing macro fields, never defaulted), offers an unchecked non-persistent `"Score with defaults anyway"` checkbox, labels opted-in predictions **`"NON-ACTIONABLE ESTIMATE"`** at the top with a table of field values and `live`/`snapshot`/`default` states (disabling forward audit logging when defaults were used), and `PREVIEW_COLUMNS` adds `used_defaults`, `fallback_fields`, `input_source_states` additively while keeping old rows empty `""`.

---

## 4. `A09` Provenance in `scripts/forward_mae.py` (`2242933`, `D-162`)

- Added `ROOT_DIR` `sys.path` insertion so `scripts/forward_mae.py` runs directly without `PYTHONPATH=.`.
- Resolved `*tier2b*` manifests (`_chittorgarh_tier2b` alongside exact stem via `latest_manifest`, building on Phase 27 `d81fe0d`) and resolved `outcome_corrections.csv` manifests via `latest_manifest` / `evidence_path`, reading `official_opening_price` / legacy `parsed_open_price` (`720.00` for `Paras Healthcare Limited`) directly before `reason`-regex fallback.
- Flagged legacy incomplete manifests missing `verification_status` or `snapshot_sha256` explicitly as `unverified` (`Paras Healthcare Limited`: `tier2b | unverified`; other 12 rows: `verified`). Preserved exact `n=13` and `Cumulative MAE: 5.2962 pp`.

---

## 5. Rewritten & Added Tests Summary

- **Part 1:** `tests/test_actuals_offline.py` (`test_fetch_exchange_page_rejects_more_than_three_redirects`), `tests/test_watchdog.py` (updated OpenRouter mocks + SSRF URL/redirect block tests), `tests/test_net_guard.py` (trimmed allowlist exact-match checks), `tests/test_model_integrity.py` (repo-wide `joblib.load` check, legacy refusal & `log_prediction` verification tests), `tests/test_ci.py` (YAML parsing + zero-skip pure-Python fallback + schedule/promotion tests).
- **Part 2 (`A07`):** Rewrote legacy fallback expectations and added regression, parity, and `AppTest` checkbox suites across `tests/test_stage_preview.py`, `tests/test_app.py`, `tests/test_alert_lifecycle_simulation.py`, and `tests/test_score_ipo_leakage_and_market.py`.
- **Part 3 (`A09`):** Added CLI direct-run, `n=13`/`5.2962` parity, verified/unverified `tier2b`, and manifest-over-regex Paras correction tests in `tests/test_forward_mae.py`.
- **Part 4 (`A11`):** Updated `tests/test_part4_ci_ops.py` (`L197` + lockfile hash checks), updated `tests/test_ci.py` (`--require-hashes` + `canary.yml` sole exemption test), and added `tests/test_verify_all_hashes.py`.

---

## 6. Audit Findings `A01`–`A13` Closure Summary & Open Remainder

Remaining open defects (`8` total) are documented in `phases/Phase 30/open_defects.md`. Status of every finding from the 2026-11-30 audit (`docs/audits/chatgpt_audit_2026-11-30.md`):

| Audit ID | Summary | Remediation Phase(s) | Final Status |
|---|---|---|---|
| `A01` | Rolling gain lookahead (`compute_recent_ipo_avg_gain`, future `close_date`/`as_of_date`) | Phase 28 (`705725c`), Phase 29 (`b1a51a6`) | **CLOSED (`FIXED`: `D-139`, `D-153`, `D-160`)** |
| `A02` | Permissive row promotion bypasses (`promote_forward_rows.py`) | Phase 27 (`1343928`) | **CLOSED in code (`FIXED`: `D-145`; historical data cleanup in `D-152`)** |
| `A03` | In-place evidence overwrites & un-revisioned writers + CRLF guard | Phase 27 (`d81fe0d`), Phase 28 (`6a46e8e`, `786b295`), Phase 29 (`e9041b7`) | **CLOSED in code (`FIXED`: `D-144`, `D-148..D-150`; historical `D-151` OPEN)** |
| `A04` | Conformal 80%/90% labeling & Brier `> 10.0` target alignment (`final_evaluation.py`) | Phase 28 (`5908d5c`, `e322d73`) | **CLOSED (`FIXED`: `D-155`)** |
| `A05` | SSRF allowlist bypass (`research_agent.py`), `net_guard.py`, collector & watchdog guards | Phase 29 (`86935c7`, `b2440c4`), Phase 30 Part 1 (`da6e276`, `b5bc88e`, `d871f46`) | **CLOSED (`FIXED`: `D-157`, `D-164`)** |
| `A06` | Slug-only cache collisions & refetch policy | Phase 27 (`61e9cfe`) | **CLOSED (`FIXED`: `D-146`)** |
| `A07` | Silent fabricated preview defaults & silent `NaN` scoring (`stage_preview.py`, `app/main.py`) | Phase 30 (`5423abb`) | **CLOSED (`FIXED`: `D-161`)** |
| `A08` | Scheduled CI auto-promote contradiction (`monthly_retrain.yml`, `retrain.py`) | Phase 29 (`ae4ae32`) | **CLOSED (`FIXED`: `D-156`)** |
| `A09` | Tier 2b & correction manifest provenance in `forward_mae.py` | Phase 27 (`d81fe0d`), Phase 30 (`2242933`) | **CLOSED (`FIXED`: `D-162`)** |
| `A10` | Hardcoded `2026-08-01` market start & missing-bar `IndexError` (`score_ipo.py`, `run_daily.py`) | Phase 28 (`58d8645`), Phase 29 (`76442db`) | **CLOSED (`FIXED`: `D-139`, `D-154`, `D-160`)** |
| `A11` | Transitive dependency & `--require-hashes` pinning (`requirements.lock`, Python `3.11`) | Phase 30 (`b7b6ddb`) | **CLOSED (`FIXED`: `D-141`, `D-163`)** |
| `A12` | Fail-closed SHA-256 verification before `joblib.load` across `opi/` & scripts | Phase 29 (`f19e080`), Phase 30 Part 1 (`f11ed96`) | **CLOSED (`FIXED`: `D-158`, `D-164`)** |
| `A13` | Streamlit click gating & sanitized error boundaries (`app/main.py`, `tests/test_app.py`) | Phase 29 (`bd6d019`, supersedes `D-137`) | **CLOSED (`FIXED`: `D-159`)** |
| Remaining Open Ledger | Pre-existing / historical data items (`D-013`, `D-026`, `D-096`, `D-140`, `D-142`, `D-143`, `D-151`, `D-152`) | Triaged in `phases/Phase 30/open_defects.md` | **OPEN (`8` items outside `A01`–`A13` code remediation scope)** |
