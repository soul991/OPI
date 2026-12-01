# Phase 29 Report: Audit Remediation 3 (`A05`, `A08`, `A12`, `A13`, `A03` Completion / `D-150`, `D-151` Guard)

**Branch:** `phase-29-remediation-3` (branched from `phase-28-remediation-2` at `994bcee`)  
**Interpreter:** `/opt/anaconda3/bin/python` (conda base)  
**Pre-Gate & Planning Commits:** `2035be7` (`Phase 28` doc citation fix), `f6f6073` (Phase 29 spec & plan), `b1a51a6` & `76442db` (Part 1 `A01`/`A10` hardening -> `D-160`), `b9cd4dc` (`phase29-gate-a`), `97e8725` (`phase29-preregistration`), `80aadf3` (hygiene fix).  
**Implementation Commits:** `e9041b7` (`A03` / `D-150` / `D-151`), `86935c7` (`A05` core & collectors), `f19e080` (`A12` / `D-158`), `b2440c4` (`A05` `opi/actuals.py`), `bd6d019` (`A13` / `D-159`), `ae4ae32` (`A08` / `D-156`), plus closeout `DEFECTS.md` and `phases/Phase 29/` commit.

---

## 1. Part 1 Results (Phase 28 Verification & Early Fixes)

Full details are documented in `phases/Phase 29/prev_phase_check.md`.

1. **Workspace & baseline checks:** Started on clean `994bcee`; baseline `pytest -q` passed (`533 passed, 336 warnings in 62.15s`) and `scripts/verify_all.py` passed (`SUMMARY: 100 pass, 1 warn, 0 fail`, pre-existing empty `data/gmp_sourced.csv`). Audited `D-139` and `D-148..D-155` commits and corrected one stale hash citation (`a2d288b` -> `f47c545`) in `phases/Phase 28/1_planning_and_goals.md` (`2035be7`).
2. **`A01` future-date hardening (`b1a51a6`, `D-160`):** Updated `scripts/score_ipo.py::score_and_log_ipo` to reject `close_date > today_ist` (raising `ValueError`) *before* `ingest_ipo_data` or `get_market_data`, including under `dry_run=True`, and updated `opi/stage_preview.py::run_preview_stage` to reject explicit future `as_of_date > today_ist` with `ValueError`. Added regression tests in `tests/test_score_ipo_leakage_and_market.py`.
3. **`A10` caller cleanup (`76442db`, `D-160`):** Caught `MarketDataUnavailable` explicitly before `Exception` in `opi/run_daily.py` so failed market fetches do not log duplicate `SKIPPED_SCORING_ERROR` entries alongside `SKIPPED_MARKET_DATA_UNAVAILABLE`, and handled `(MarketDataUnavailable, ValueError)` cleanly in `scripts/score_ipo.py::main()` with exit code `1` and no raw traceback.
4. **Gate state & defect disposition:** Reopened `D-144` to `PARTIAL` prior to `phase29-gate-a` (`b9cd4dc`) until Part 2 finished `D-150`, and registered `D-156..D-159` `OPEN` and `D-160` `FIXED`.

---

## 2. Changes Per Finding

### Part 2: `A03` Completion (`D-144`, `D-150`) & Line-Ending Guard (`D-151`) — Commit `e9041b7`

- **`opi/market.py`:** Migrated `fetch_market_history` from direct `write_bytes`/`write_text` + `overwrite=True` on fixed `{date}_nifty.{raw,json}` to `write_immutable`, `write_manifest_revision`, and `latest_manifest` (`{date}_nifty.{sha16}.raw` + `{date}_nifty.manifest.<ts>.json`; `overwrite=True` creates a new hashed raw blob and superseding manifest without overwriting prior snapshots). Updated `ensure_market_evidence_for_listed_dates` and `get_nifty_market_move` (`L269-303`) to resolve via `latest_manifest` while preserving read-only legacy fallback. Left `yfinance` calls untouched.
- **`opi/actuals.py` (`L924, 959, 1383, 1426, 2169, 2176-2190`):** Migrated `record_actual_from_exchange` and `record_actual_from_tier2` off `.open("xb")` un-revisioned `{sha12}.{html|txt,json}` writes to `write_immutable` + `write_manifest_revision` + `latest_manifest`. Fixed Tier 1 live raw-JSON quote verification in `_verify_page` / `execute_two_tier_outcome_chain` via `_extract_json_open` so official exchange JSON verifies directly against its stored hashed raw bytes without synthesizing fake HTML.
- **Deprecated script refusals (`scripts/apply_paras_correction.py`, `scripts/score_oct19_ipos.py`):** Per approved Phase 29 design, replaced mutable correction/scoring implementations with explicit refusal stubs (`RuntimeError("deprecated, writes mutable evidence")` across all entrypoints and `main()`), eliminating their unguarded `write_bytes`/`write_text` writers while keeping deprecation testability explicit rather than migrating dead historical scripts.
- **`.gitattributes` & CRLF protection (`D-151`):** Added `.gitattributes` at repository root containing `data/evidence/** -text binary` without rewriting any existing files in `data/evidence/`. Added regression tests verifying `git check-attr text` reports `unset` and `write_immutable` preserves exact CRLF `\r\n` bytes + SHA-256 on disk read-back (`tests/test_evidence_write_guard.py::test_gitattributes_marks_evidence_binary_and_no_text`, `test_write_immutable_preserves_crlf_bytes_and_sha256`).
- **Static AST write guard (`scripts/verify_all.py::check_evidence_write_guard`, `tests/test_evidence_write_guard.py`):** Scans `opi/` and `scripts/` for unguarded `write_bytes`, `write_text`, or write-mode `open(...)` targeting evidence paths outside `write_immutable` and `write_manifest_revision`. Verified `[PASS] no unguarded evidence writes in opi/ or scripts/` in `verify_all.py`.

### Part 3: `A05` SSRF Guard & Research Allowlist (`D-157`) — Commits `86935c7` & `b2440c4`

- **`opi/research_agent.py` (`L417-442, 456`):** Removed the `if html_fixtures:` bypass in `ground_field_proposal`. Normalized URL membership (`normalize_url(url) in normalized_fixtures`) is now enforced unconditionally—even when `html_fixtures` is `{}` or `None`—immediately failing arbitrary LLM-proposed URLs (`FETCH_FAILED`, `value=None`) with zero network calls. `NetworkGuardError` from live snapshot helper paths maps cleanly to `SAFE_UI_NET_ERROR` (`"source not permitted"`).
- **`opi/net_guard.py` Architecture & DNS Rebinding Strategy:**
  - Enforces HTTPS-only (`parts.scheme.lower() == "https"`), rejects whitespace/control chars, missing/invalid hosts, userinfo, non-443 ports, IP literals (IPv4, IPv6, `inet_aton` integer/hex/octal forms), and hosts outside exact allowlists.
  - Validates every `socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)` record via `_assert_public_ip` (rejecting non-global, private, loopback, link-local, `100.64.0.0/10` CGNAT, reserved, multicast, unspecified, IPv4-mapped IPv6, 6to4, and Teredo addresses).
  - **DNS rebinding mitigation (`re-resolve-and-compare`):** Because pinning raw IP URLs in `requests` disrupts TLS SNI and CDN certificates, `guarded_get` / `guarded_post` keep hostname URLs for TLS SNI/cert verification while resolving `initial_ips = resolve_and_validate_host(host, port)` pre-request and immediately re-resolving `after_ips = resolve_and_validate_host(host, port)` post-connect inside `_verify_post_connect_dns`, closing the response and raising `NetworkGuardError` if `not set(after_ips).issubset(set(initial_ips))` (plus validating `sock.getpeername()` when exposed). Covered by `tests/test_net_guard.py::test_guarded_get_dns_rebinding_loopback_after_fetch` and different-IP rebinding tests.
  - Disables automatic redirects (`allow_redirects=False`) and validates redirect hops manually up to `max_redirects=3` default (`opi/actuals.py::_fetch_exchange_page` uses its existing `MAX_REDIRECTS=4` and `MAX_RESPONSE_BYTES=12 MiB`; default cap is `10 MiB`), inspecting `Content-Length` and streaming `iter_content` chunks.
- **Derived Host Allowlists (`opi/net_guard.py`):**
  - `ALLOWED_COLLECTOR_HOSTS` (`14` hosts derived from `opi/` & `scripts/` collectors): `www.chittorgarh.com`, `chittorgarh.com`, `www.investorgain.com`, `investorgain.com`, `www.nseindia.com`, `nseindia.com`, `www.bseindia.com`, `api.bseindia.com`, `bseindia.com`, `groww.in`, `www.groww.in`, `www.moneycontrol.com`, `api.moneycontrol.com`, `moneycontrol.com`.
  - `OFFICIAL_EXCHANGE_HOSTS` (`5` hosts): `www.nseindia.com`, `nseindia.com`, `www.bseindia.com`, `api.bseindia.com`, `bseindia.com`.
  - `ALLOWED_LLM_HOSTS` (`2` hosts for LLM API calls in `opi/research_agent.py`): `openrouter.ai`, `generativelanguage.googleapis.com`.
  - `ALLOWED_RAW_DATA_HOSTS` (`1` host passed explicitly by `scripts/download_all_raw_data.py`): `raw.githubusercontent.com`.
- **Wired `requests` callers:** `opi/collect.py`, `opi/ingest.py`, `opi/discover.py`, `opi/gmp.py`, `opi/outcomes.py`, `opi/stage_announce.py`, `opi/actuals.py`, `scripts/probe_sources.py`, and `scripts/download_all_raw_data.py` (`tests/conftest.py` updated to resolve allowlisted collector/LLM hosts deterministically in offline DNS quarantine while continuing to fail unknown hosts).
- **Out-of-Scope Network Calls (`yfinance` & alert/status `urllib`):**
  - `scripts/score_ipo.py::_download_and_normalize_close` (`yf.download` for `^NSEI` and `^INDIAVIX`) and `opi/market.py::fetch_market_history` (`yf.download` for `^NSEI`) remain untouched per Phase 29 scope (`yfinance` talks to Yahoo Finance hosts: `finance.yahoo.com` / `query1.finance.yahoo.com` / `query2.finance.yahoo.com`). Likewise `opi/actuals.py`, `scripts/probe_sources.py`, and `scripts/fetch_market_data.py` `yfinance` calls remain untouched, as do operational `urllib.request.urlopen` calls in `opi/notify.py` (`api.telegram.org`), `scripts/watchdog.py` (`openrouter.ai`), and `scripts/verify_pages.py` (`soul991.github.io`).

### Part 4: `A08` / `D-156` Governance & Scheduled Read-Only Separation — Commit `ae4ae32`

- **Governance decision (`docs/audits/governance_decision_D-156.md`):** Documented the contradiction between `docs/retraining_policy.md` Sec 4.3 (prohibiting automatic promotion without human approval) and Sec 6 (`Owner Authorization & Autopilot Addendum (2026-11-07)` authorizing direct monthly `--execute` + `git push origin main`), and adopted **Option 2** across `docs/retraining_policy.md` (including Sec 6), `docs/AUTOPILOT.md`, `README.md`, `scripts/retrain_challenger.py`, and `app/main.py`.
- **`.github/workflows/monthly_retrain.yml`:**
  - `monthly-shadow-audit` (triggers on `schedule` and `workflow_dispatch`): strictly read-only (`contents: read`, `issues: write`), runs `python scripts/promote_forward_rows.py`, `python -m opi.retrain`, and `python scripts/retrain_challenger.py --no-rolling --report /tmp/monthly_challenger_comparison.md`, verifies clean git status, runs `pytest -q` and `verify_all.py`, and uploads `/tmp/forward_row_audit.txt`, `/tmp/retrain_dry_run.txt`, and `/tmp/monthly_challenger_comparison.md` as artifact `monthly-shadow-audit-artifacts`. Zero `--apply`, `--execute`, or `git push`.
  - `model-promotion` (`needs: monthly-shadow-audit`, `if: github.event_name == 'workflow_dispatch'`, `environment: model-promotion`): captures dry-run rejection summary, runs `promote_forward_rows.py --apply`, `OPI_PROMOTION_APPROVED=1 python -m opi.retrain --execute`, `retrain_challenger.py`, `pytest -q`, and `verify_all.py`, then pushes a feature branch and opens a PR against `main` via `gh pr create --base main` embedding `/tmp/promote_dry_run_summary.txt` (zero `git push origin main`).
- **`opi/retrain.py` (`L727-772`):** Default CLI (`python -m opi.retrain`) runs read-only shadow training (`dry_run=True` using an ephemeral `TemporaryDirectory`) and `evaluate_shadow_promotions(execute=False)` without writing `model/registry.json`, `model/challengers/`, or `model/promotions_log.csv`. Passing `--execute` runs `validate_execute_environment()`, refusing (`RuntimeError` / exit code `1`) on `GITHUB_EVENT_NAME=schedule` or unless `OPI_PROMOTION_APPROVED=1`. Updated `tests/test_retraining.py` (around `L98`), `tests/test_promotion.py`, and `tests/test_governance.py`.
- **Manual GitHub Environment Setup (Required One-Time Repository Configuration):**
  1. Open the GitHub repository -> **Settings** -> **Environments** -> click **New environment** -> name it exact string `model-promotion`.
  2. Under **Deployment protection rules**, check **Required reviewers**, add one or more repository maintainers, and click **Save protection rules**.
  3. Optionally configure **Deployment branches and tags** -> **Selected branches and tags** -> allow `main` (so manual `workflow_dispatch` promotions only run against `main`).

### Part 5: `A12` / `D-158` Model Artifact Integrity Verification — Commit `f19e080`

- **`opi/score.py`, `opi/log.py`, `opi/retrain.py`:** Added `ModelIntegrityError(RuntimeError)`, `verify_model_artifact()`, and `verified_joblib_load()` (requiring a non-empty 64-char hex SHA-256, regular file presence, and constant-time `hmac.compare_digest` verification prior to calling `joblib.load`).
- Removed the silent fallback to unregistered `model/ipo_model.joblib` in `opi/score.py::load_champion_model` and removed fail-open `if exp_sha:` / `if mod_meta.get("sha256"):` skips in `opi/log.py::_score_and_record_shadow_models` and `opi/retrain.py::evaluate_shadow_promotions` / `train_monthly_shadow_model`. Zero unverified `joblib.load` calls remain in `opi/` (legacy scripts outside `opi/` — `model/predict.py`, `model/evaluate_holdout.py`, `scripts/phase4_split.py`, and `scripts/log_prediction.py` — were noted during audit as inactive/historical).
- **Read-Only `model/registry.json` Status (untouched):**
  - `active_champion`: `"v4.0.0-champion"`
  - `v4.0.0-champion` (`role: champion`, `model/ipo_model_phase4.joblib`): present on disk, `sha256` `335dd32d3ab3127de378316d64690b1a9bd6c2e8377859671916b1347e9b9069` matches disk.
  - `v4.1.0-202611` (`role: retired`, `model/challengers/v4.1.0-202611.joblib`): absent on disk (retired entry; recorded `sha256` `e00b2c5fdaf25fe236470381e4d84d35c26ad168273760e40d8f8fab419d36ee` left untouched).
  - `v4.2.0-202611` (`role: shadow`, `model/challengers/v4.2.0-202611.joblib`): present on disk, `sha256` `5acf4ad0902a99774058cf3fc678abef9f46a66aae3efad41a0951495686da44` matches disk.

### Part 6: `A13` / `D-159` Streamlit UI Click Gating & Error Handling — Commit `bd6d019`

- **`app/main.py` (`L165-192, 419, 430-435`):** Gated `execute_research_run` strictly behind explicit `"Analyze IPO"` click (`if analyze_btn:`); replaced narrow handling with broad `except Exception:` logging full tracebacks server-side via `logger.exception(...)` and rendering only sanitized UI messages (`"Research request blocked: source not permitted."` on `NetworkGuardError`, or a single generic `st.error(...)` with no tracebacks, paths, or env var names). Dynamically loads active champion name from `model/registry.json` and updates Governance Policy caption for `model-promotion`.
- **`tests/test_app.py` (`7` `AppTest` cases):** Rewrote all Streamlit tests to assert initial render isolation (non-empty text input does not auto-run `execute_research_run`), button-click execution, `D-029` / `D-033` display formatting, missing `OPENROUTER_API_KEY` / unexpected runtime error sanitization without `at.exception`, and `NetworkGuardError` safe UI handling. Updated `DEFECTS.md`: recorded `D-159` `FIXED` and marked `D-137` `SUPERSEDED`.

---

## 3. Open Items & Protected Files Verification

- **Remaining Unresolved Defects (`9` total):** `D-013` (`PARTIAL`), `D-026` (`NOT FIXED`), `D-096` (`PARTIAL`), `D-140` (`OPEN`), `D-141` (`OPEN`), `D-142` (`OPEN`), `D-143` (`OPEN`), `D-151` (`OPEN` — existing historical `HD Fire Protect Limited` hash mismatch untouched; preventive `.gitattributes` guard landed), and `D-152` (`OPEN` — historical/forward master price backfill deferred).
- **Protected Path Check:** `git diff 994bcee..HEAD --stat -- data/ "phases/Phase 13/preregistration_final_eval.md" model/registry.json` returned empty.
- **Verification Status:** Full `/opt/anaconda3/bin/python -m pytest -q` and `/opt/anaconda3/bin/python scripts/verify_all.py` are executed after closeout commits (results recorded verbatim at phase exit).
