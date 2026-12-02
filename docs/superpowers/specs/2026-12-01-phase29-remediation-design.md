# Phase 29 Design Spec: Security, Governance, Integrity, and A03 Completion

**Date:** 2026-12-01  
**Branch:** `phase-29-remediation-3` (from `phase-28-remediation-2` `994bcee`)  
**Audit Findings Covered:** `A03` (`D-150`, `D-151`), `A05`, `A08` (`D-156`), `A12`, `A13`, plus Phase 28 Part 1 verification findings.

## 1. Goals & Non-Goals

- **Goals:** Close remaining audit findings `A05`, `A08`, `A12`, `A13`, finish `A03` (`D-150`) and git binary/line-ending protection (`D-151`), and harden Part 1 A01/A10 date/logging guards before `phase29-gate-a`.
- **Non-Goals & Invariants:** Do not merge to `main`, do not promote models or execute `opi.retrain --execute`, do not edit `data/`, legacy committed evidence files, or `phases/Phase 13/preregistration_final_eval.md`. Do not break `yfinance` calls in `scripts/score_ipo.py` or `opi/market.py`. Keep `D-151` (HD Fire Protect row data repair) and `D-152` `OPEN` for dedicated data repair.

## 2. Approaches & Selected Architecture

1. **Part 1 Date & Logging Guards (A01/A10 follow-up):**
   - Reject `close_date > today_ist` in `scripts/score_ipo.py::score_and_log_ipo` (including `dry_run=True`) and `as_of_date > today_ist` in `opi/stage_preview.py::run_preview_stage` before `get_market_data`.
   - Catch `MarketDataUnavailable` separately in `opi/run_daily.py` to avoid duplicate `SKIPPED_SCORING_ERROR` log entries, and catch `ValueError` alongside `MarketDataUnavailable` in `scripts/score_ipo.py::main()`.
2. **Part 2 — Finish A03 (`D-150`) & Line-Ending Guard (`D-151`):**
   - Migrate `opi/market.py` (`fetch_market_history`, `ensure_market_evidence_for_listed_dates`, `get_nifty_market_move`) to `write_immutable` + `write_manifest_revision` while keeping legacy read compatibility (`latest_manifest`).
   - Migrate `opi/actuals.py` `record_actual_from_exchange` and `record_actual_from_tier2` manifests from `.open("xb")` un-revisioned `.json` to `write_immutable` + `write_manifest_revision`. Fix `execute_two_tier_outcome_chain` Tier 1 live `L2063` so raw JSON exchange responses verify parsed/formatted JSON fields against the exact hashed stored bytes rather than requiring literal `"Open <price>"` substring in raw JSON.
   - **Legacy script choice:** Refuse execution (`RuntimeError("deprecated, writes mutable evidence")`) in `scripts/apply_paras_correction.py` and `scripts/score_oct19_ipos.py` instead of converting them, because both are superseded historical scripts with zero runtime or test callers and converting `apply_paras_correction.py` would introduce unguarded historical fetches.
   - Add `.gitattributes` marking `data/evidence/**` (both raw HTML/TXT/RAW and JSON manifests) and any `research/**` snapshot paths `-text` / `binary` without altering committed files; verify CRLF bytes round-trip hash identically on read; add an AST/static check in `scripts/verify_all.py` + `tests/test_evidence_write_guard.py` failing on `write_bytes`/`write_text`/`open("w..")` targeting evidence directories outside immutable helpers.
3. **Part 3 — No Model-Controlled Network Access (`A05`):**
   - Remove `if html_fixtures:` in `opi/research_agent.py::ground_field_proposal`; normalize proposed URLs via `opi.ingest.normalize_url` and enforce exact membership in an explicit approved normalized URL set derived from local snapshots or discovery outputs (an empty approved set rejects every proposal).
   - Add `opi/net_guard.py` (`URLBlockedError`, `validate_fetch_url`, `guarded_get`, `DEFAULT_ALLOWED_HOSTS`, `OFFICIAL_EXCHANGE_HOSTS`):
     - Requires `https`, rejects userinfo (`username`/`password`) and non-default ports.
     - Enforces exact hostname allowlist derived from actual `requests` collectors: `www.chittorgarh.com`, `chittorgarh.com`, `www.investorgain.com`, `investorgain.com`, `www.nseindia.com`, `nseindia.com`, `www.bseindia.com`, `api.bseindia.com`, `bseindia.com`, `groww.in`, `www.groww.in` (and `OFFICIAL_EXCHANGE_HOSTS` for official exchange fetches).
     - Resolves IPv4 & IPv6 via `socket.getaddrinfo`, unwraps IPv6-mapped IPv4 (`ip.ipv4_mapped`), and rejects loopback, link-local, private, reserved, multicast, and unspecified addresses across every returned record.
     - Disables `allow_redirects`, follows at most 3 hops manually re-validating each `Location` target, enforces request timeout + bounded streaming max response size.
     - **DNS rebinding mitigation:** Uses **re-resolve-and-compare** (plus `peername` check when socket exposes it) around `requests.get(allow_redirects=False, stream=True)` before reading body bytes, raising `URLBlockedError` if resolved public IP sets differ or become non-public. Selected over raw-IP URL rewriting so TLS SNI and CDN certificates remain valid across Chittorgarh/NSE/BSE/Groww and `requests.get` mocks work cleanly.
   - Route `requests.get` calls on externally influenced URLs in `opi/` and `scripts/` through `guarded_get`; keep `yfinance` (`finance.yahoo.com` / `query1.finance.yahoo.com` / `query2.finance.yahoo.com`) untouched and explicitly documented out of `requests` guard scope. Surface generic `"source not permitted"` message in UI for rejected URLs.
4. **Part 4 — Manual Model Promotion Governance (`A08` / `D-156`):**
   - Split `.github/workflows/monthly_retrain.yml` into: (a) read-only `monthly-retrain` job on `schedule` running `promote_forward_rows.py` dry-run audit + challenger evaluation (`--train-only` dry-run / `retrain_challenger.py`), `pytest`, `verify_all.py`, uploading comparison & audit artifacts with zero `data/` or `registry.json` writes or `git push`; and (b) `workflow_dispatch`-only `promote-model` job targeting GitHub Environment `model-promotion` (`OPI_PROMOTION_APPROVED=1`), running `promote_forward_rows.py --apply` + `opi.retrain --execute`, and opening a PR (`gh pr create`) including the dry-run rejection summary rather than pushing to `main`.
   - Enforce `OPI_PROMOTION_APPROVED=1` AND reject `GITHUB_EVENT_NAME=schedule` inside `opi/retrain.py` whenever `execute=True`.
   - Record decision in `docs/audits/governance_decision_D-156.md` and synchronize `docs/retraining_policy.md`, `README.md`, `scripts/retrain_challenger.py`, and `app/main.py`; update `tests/test_promotion.py` and `tests/test_retraining.py`.
5. **Part 5 — Verify Model SHA-256 Before Load (`A12`):**
   - Add `ModelIntegrityError(RuntimeError)` in `opi/score.py` and central hash verification (`sha256` required non-empty in `registry.json`, recomputed bytes match before every `joblib.load`), removing silent `model/ipo_model.joblib` fallback in `load_champion_model`.
   - Enforce identical fail-closed SHA-256 verification (no skip when `sha256` absent) in `opi/log.py` and `opi/retrain.py`. Report status of all existing `model/registry.json` entries verbatim without fabricating hashes.
6. **Part 6 — No Analysis on Page Load (`A13`):**
   - Gate `execute_research_run` in `app/main.py` behind clicking `"Analyze IPO"`; wrap run in broad exception handler logging details server-side and showing only one safe generic message in UI without exposing tracebacks or raw upstream payloads.
   - Rewrite all 5 `AppTest` cases in `tests/test_app.py`, assign new defect ID (`D-159`), and explicitly supersede `D-137` in `DEFECTS.md`.
