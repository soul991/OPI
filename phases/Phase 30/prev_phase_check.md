# Phase 30 Part 1: Verification of Phase 29 Before Starting

**Branch:** `phase-30-remediation-4` (branched from `phase-29-remediation-3` at `e2f347a`)  
**Python interpreter (baseline):** `/opt/anaconda3/bin/python` (`Python 3.14.6`)

## 1. Git Tree, Worktrees, and Branches (Step 1)
- `git status`: clean tree on `e2f347a`.
- `git worktree list`: single active worktree (repository root); zero leftover worker worktrees.
- `git branch -a`: zero leftover temporary/author branches.

## 2. Baseline Suite & Verification (Step 2)
- `/opt/anaconda3/bin/python -m pytest -p no:cacheprovider -q`: `660 passed, 329 warnings` (`0` failed, `0` skipped).
- `/opt/anaconda3/bin/python scripts/verify_all.py`: `SUMMARY: 103 pass, 1 warn, 0 fail` (fresh-clone pytest: `660 passed, 329 warnings in 59.40s`; sole warn: pre-existing empty `data/gmp_sourced.csv`).

## 3. Verification of `D-144`, `D-150`, `D-156..D-160`, and `phases/Phase 29/` (Step 3)
- Ran `git show --stat` and `pytest --collect-only -q` on `D-144` (`d81fe0d`, `e9041b7`), `D-150` (`e9041b7`), `D-156` (`ae4ae32`), `D-157` (`86935c7`, `b2440c4`), `D-158` (`f19e080`), `D-159` (`bd6d019`, superseding `D-137`), and `D-160` (`b1a51a6`, `76442db`): every commit touches its claimed files and all 7 regression tests collect cleanly.
- Verified `phases/Phase 29/` contains strictly the 6 `.md` files (`1_planning_and_goals.md`, `2_building_and_execution.md`, `3_outcome_and_verdict.md`, `preregistration.md`, `prev_phase_check.md`, `report.md`) with zero stray directories; every relative path resolves on disk except retired `model/challengers/v4.1.0-202611.joblib` which `report.md` accurately marks absent on disk. Minor historical pre-gate wording drift in `phases/Phase 29/1_planning_and_goals.md` (`validate_fetch_url`, `5 AppTest cases` vs shipped `validate_url`, `7` cases in `tests/test_app.py`) was left untouched per earlier-phase preregistration immutability and noted here.

## 4. Redirect Limit Consistency (`da6e276`, Step 4)
- **Fault found:** `opi/actuals.py:33` set `MAX_REDIRECTS = 4` while `opi/net_guard.py:329` defaulted to `max_redirects = 3`.
- **Fix (`da6e276`):** Lowered `opi/actuals.py` `MAX_REDIRECTS = 3`, updated stale `requests.get` docstring at `opi/ingest.py:478` to reference `opi.net_guard.guarded_get`, and added `tests/test_actuals_offline.py::test_fetch_exchange_page_rejects_more_than_three_redirects`.

## 5. Outbound HTTP Client Audit (`b5bc88e`, Step 5)
- **Fault found:** `scripts/watchdog.py:137-145` (`check_openrouter_free_models`) used raw `urllib.request.urlopen(models_url)` reading from `config/research_models.json` (or custom path arg) without passing through `opi/net_guard.py`.
- **Fix (`b5bc88e`):** Routed `check_openrouter_free_models` through `opi.net_guard.guarded_get(..., allowed_hosts=ALLOWED_LLM_HOSTS, getter=requests.get)`, updated `tests/test_watchdog.py`, and added SSRF URL/redirect block tests.
- **Intentionally out of guard scope (fixed hosts or market library):**
  - `opi/notify.py:103,113-114`: fixed Telegram Bot API URL (`api.telegram.org`) via `urllib.request.urlopen`.
  - `scripts/verify_pages.py:23,50,63`: fixed GitHub Pages dashboard constant (`soul991.github.io`).
  - `catalyst/opi_trigger/main.py` & `catalyst/opi_job_trigger/main.py`: fixed `api.telegram.org` & `api.github.com` in standalone stdlib-only cloud triggers.
  - `yfinance` calls (`opi/market.py`, `opi/actuals.py`, `scripts/score_ipo.py`, `scripts/fetch_market_data.py`, `scripts/probe_sources.py`): Yahoo Finance endpoints (`finance.yahoo.com` / `query1.finance.yahoo.com` / `query2.finance.yahoo.com`).

## 6. `joblib.load` Audit Outside `opi/score.py` (`f11ed96`, Step 6)
- **Callers found:** inactive legacy scripts `model/evaluate_holdout.py:34`, `model/predict.py:44,46`, `scripts/phase4_split.py:164`, plus `scripts/log_prediction.py:80`.
- **Disposition & fix (`f11ed96`):**
  - Deprecated `model/evaluate_holdout.py`, `model/predict.py`, and `scripts/phase4_split.py::score_phase2_model` raise `RuntimeError("deprecated, unverified joblib.load")` immediately (removing raw `joblib.load` while keeping `scripts/phase4_split.py::create_splits`).
  - Routed `scripts/log_prediction.py::load_model()` through `opi.score.load_champion_model()` / `opi.score.verified_joblib_load()` against `model/registry.json` (preserving `--help` and `cal_clf` references).
  - Verified zero raw `joblib.load` calls remain outside `opi/score.py` in `opi/`, `scripts/`, and `model/` (`tests/test_model_integrity.py::test_no_raw_joblib_load_outside_opi_score_across_repo`).

## 7. Workflow YAML & Schedule Audit (`723e94b`, `151ec7a`, Step 7)
- Verified all 6 files in `.github/workflows/` parse validly via `yaml.safe_load`; `model-promotion` is strictly `workflow_dispatch`-only (`environment: model-promotion`); zero scheduled jobs contain `--execute`, `--apply`, or `OPI_PROMOTION_APPROVED`; `monthly-shadow-audit` and `canary.yml` are `contents: read` with zero git push/commit; `daily.yml` and `watchdog.yml` push only prediction/heartbeat commits on schedule.
- Added automated YAML structure, schedule, permission, and promotion-gate tests in `tests/test_ci.py` (`723e94b`), plus a zero-skip pure-Python YAML parser fallback when `PyYAML` is absent (`151ec7a`).

## 8. `opi/net_guard.py` Allowlist Trim (`d871f46`, Step 8)
- Confirmed zero wildcard/suffix matching inside `opi/net_guard.py`.
- Grepped every host in `ALLOWED_COLLECTOR_HOSTS` and `OFFICIAL_EXCHANGE_HOSTS` across non-test code and trimmed hosts not fetched directly:
  - **`ALLOWED_COLLECTOR_HOSTS` (`14` -> `6`):** kept `www.chittorgarh.com`, `www.investorgain.com`, `www.nseindia.com`, `api.bseindia.com`, `groww.in`, `api.moneycontrol.com`; removed `chittorgarh.com`, `investorgain.com`, `nseindia.com`, `bseindia.com`, `www.moneycontrol.com` (headers/substring/legacy strings only), `www.bseindia.com` (explicitly fetched under `OFFICIAL_EXCHANGE_HOSTS` in `opi/actuals.py:2149`), `www.groww.in` (unused), and `moneycontrol.com` (unused).
  - **`OFFICIAL_EXCHANGE_HOSTS` (`5` -> `3`):** kept `www.nseindia.com`, `www.bseindia.com`, `api.bseindia.com`; removed `nseindia.com`, `bseindia.com`.
  - **`ALLOWED_LLM_HOSTS` (`2`):** `openrouter.ai`, `generativelanguage.googleapis.com` (both active).
  - **`ALLOWED_RAW_DATA_HOSTS` (`1`):** `raw.githubusercontent.com` (active in `scripts/download_all_raw_data.py`).
- Re-ran `/opt/anaconda3/bin/python -m pytest -p no:cacheprovider -q` after all Part 1 commits: **`677 passed, 337 warnings in 61.60s`** (`0` failed, `0` skipped).
