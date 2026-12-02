# Pull Request: Security, Integrity, Governance, Provenance, and `origin/main` Integration (Phases 27–34)

Remediation and integration stack spanning Phases 27–34 (`phase-34-integration`, branched from `main` base `1e19ca4` and integrated with `origin/main` through `9bb4e6d` at `9f490c8`). Resolves every security, provenance, leakage, parser, CI, UI, reproducibility, and master-reconciliation finding (`A01`–`A13`, `D-139`–`D-173`, `D-013`, `D-026`, `D-151`, `D-152`) while preserving all historical data/holdout boundaries.

> **Merge Method Notice:** Merge using **Create a merge commit** ONLY — **never Squash and merge** (`DEFECTS.md` and `phases/Phase 27..34/*.md` cite individual commits on this stack and `scripts/verify_all.py::check_git()` verifies `phase*-gate-a` / `phase*-preregistration` history) and **never Rebase and merge** (`phase-34-integration` already integrates `origin/main` via merge commit `9f490c8`).

---

## 1. Summary Per Phase (`27`–`34`)

- **Phase 27 (`phase-27-remediation-1`, `1e19ca4..f09e7bb`):**
  - Implemented `A03` (`d81fe0d`, `D-144`): immutable content-addressed snapshots (`write_immutable`) and append-only timestamped manifest revisions (`write_manifest_revision`, `latest_manifest`) in `opi/actuals.py`, updating `opi/log.py`, `opi/stage_listing.py`, `scripts/forward_mae.py`, and `scripts/forward_report.py`.
  - Implemented `A02` (`1343928`, `D-145`): strict `ALLOWED_VERIFICATION_STATUSES` and 1-arg `validate_evidence(row)` SHA-256 + opening-price manifest verification in `scripts/promote_forward_rows.py`, removing `"not verified"` note bypasses and gain-to-price back-calculation.
  - Implemented `A06` (`61e9cfe`, `D-146`): URL normalization (`normalize_url`), URL-hash + content-hash evidence caching (`offline_cache=False` default), nested `features["evidence_manifests"]`, and URL-hashed discovery lookup.
  - Isolated `tests/test_dashboard.py::isolated_dashboard` (`7d70d56`, `D-147`) and reconciled Phase 26 citations.

- **Phase 28 (`phase-28-remediation-2`, `f09e7bb..994bcee`):**
  - Migrated `opi/ingest.py::save_raw_market_data` (`6a46e8e`, `D-148`) and `opi/collect.py` (`786b295`, `D-149`) to `write_immutable`, and isolated `tests/test_research_agent.py` to `tmp_path` (`c4e6b2c`).
  - Fixed `A01` / `M-10` / `D-139` lookahead leakage (`705725c`, `D-153`): strict `listing_date < as_of_date` filtering in `scripts/score_ipo.py::compute_recent_ipo_avg_gain`.
  - Fixed `A10` (`58d8645`, `D-154`): replaced hardcoded `start="2026-08-01"` in `scripts/score_ipo.py::get_market_data` with dynamic 60-day lookback (`as_of_date + 1d` exclusive), post-cutoff bar drops, and `MarketDataUnavailable` error handling.
  - Fixed `A04` (`5908d5c`, `D-155` + addendum `e322d73`): labeled 80% conformal bounds strictly in `scripts/final_evaluation.py`, suppressed uncomputed 90% coverage without `pred_gain_q05`/`pred_gain_q95`, and aligned `brier_gt10` with `actual_gain_pct > 10.0`.

- **Phase 29 (`phase-29-remediation-3`, `994bcee..e2f347a`):**
  - Hardened `A01`/`A10` boundary callers (`b1a51a6`, `76442db`, `D-160`): rejected future `close_date` / `as_of_date > today_ist` (including `dry_run=True`) and eliminated duplicate `SKIPPED_SCORING_ERROR` logs.
  - Completed `A03` (`e9041b7`, `D-150`): migrated `opi/market.py` and remaining `opi/actuals.py` Tier 1/2 writers to `write_immutable` + `write_manifest_revision`, refused execution on deprecated backfill scripts, added `.gitattributes` (`data/evidence/** -text binary`), and added `verify_all.py` AST write guards.
  - Implemented `A05` (`86935c7`, `b2440c4`, `D-157`): removed empty-map `html_fixtures` bypass in `opi/research_agent.py` and enforced `opi/net_guard.py` (`guarded_get` HTTPS/allowlist/public-IP/redirect/byte-cap/DNS-rebinding defense) across collectors.
  - Implemented `A08` (`ae4ae32`, `D-156`): split `.github/workflows/monthly_retrain.yml` into read-only `monthly-shadow-audit` (`schedule` + `workflow_dispatch`) and PR-creating `model-promotion` (`workflow_dispatch`, `environment: model-promotion`, `OPI_PROMOTION_APPROVED=1`).
  - Implemented `A12` (`f19e080`, `D-158`) fail-closed SHA-256 verification (`verified_joblib_load`) and `A13` (`bd6d019`, `D-159`) Streamlit button-gated execution and sanitized error UI.

- **Phase 30 (`phase-30-remediation-4`, `e2f347a..525f64b`):**
  - Part 1 hardening (`da6e276`, `b5bc88e`, `d871f46`, `f11ed96`, `723e94b`, `151ec7a`, `D-164`): `MAX_REDIRECTS=3` parity, `watchdog.py` `net_guard` routing, allowlist trimming (`6` collector hosts, `3` official exchange hosts), and workflow YAML structural tests.
  - Implemented `A07` (`5423abb`, `D-161`): refused silent baseline defaults / `NaN` scoring via `prepare_preview_scoring_inputs` (`INCOMPLETE_INPUTS`) with explicit `"Score with defaults anyway"` disclosure banner.
  - Implemented `A09` (`2242933`, `D-162`) `forward_mae.py` `latest_manifest` provenance resolution and `A11` + Python `3.11` pin (`b7b6ddb`, `D-141`, `D-163`) with cross-platform SHA-256 `requirements.lock` (`59` packages) and `check_hashes()`.

- **Phase 31 (`phase-31-merge-prep`, `525f64b..2e7beea`):**
  - Audited Phase 30 ledger (`b64bfb9` `D-165`, `7e9336a` `D-166`, `5238a77` `D-167`, `806093c` `D-168`), verified linear stack and trial merge readiness.

- **Phase 32 (`phase-32-remediation-5`, `2e7beea..9d38b63`):**
  - Refused retired models across active loaders (`ec3b3c6`, `D-169`), hardened comma-grouped price parsing & exchange attribution in `opi/actuals.py` (`c954440`, `D-142`), and fixed `scripts/retrain_challenger.py` window leakage, holdout isolation, and own Challenger conformal half-width coverage (`7b7a1b7`, `784de2f`, `D-140`, `D-170`, invalidating prior `v4.2.0-202611` comparison metrics).

- **Phase 33 (`phase-33-remediation-6`, `9d38b63..59e3015`):**
  - Hardened `Rs.1,000` / no-space currency & table/prose parsing (`bec2f2a`, `D-171`) and audited `opi/retrain.py::evaluate_shadow_promotions` (`6113553`, `D-172`: `max(champ_end, cand_end)`, fail-closed missing `holdout_path`, no `23.13` fallback; disclosing `origin/main` `1b810ff` / `v4.3.0-202612` pre-fix evaluation invalidity).
  - Closed `D-143` NaN/date guards (`e54bb4b`), `D-026` dynamic OpenRouter LLM status & isolated dashboard tests (`32a1516`, disclosing `14` unrecoverable pre-`9786127` runner dirs), and `D-013` (`ACCEPTED`, `12` wrong-entity / `8` 404 with `0` active data/code dependencies); hardened `D-096` automated Tier 2b fallback (`ccf3552`, `7c09bef`: `16:00 IST` cutoff, Groww discovery, company+date+exchange matching, A02 parity, diagnostic preservation) and reconciled docs (`86935ce`).

- **Phase 34 (`phase-34-integration`, `59e3015..HEAD`):**
  - Corrected `DEFECTS.md:32` (`D-026` `tests/test_dashboard.py` prose, `ed9ea21`), merged `origin/main` through `9bb4e6d` cleanly (`9f490c8`, bringing in `744`th row `Bombay Coated & Special Steels` and `origin/main`'s untouched `v4.3.0-202612` registry entry with `0` conflicts).
  - Isolated `8` brittle challenger/retraining tests onto `tmp_path` synthetic fixtures, anchored `test_sector_catchall_share_reported` (`listing_date <= "2026-10-15"`), and anchored `tests/test_forward_mae.py` first-13 chronological MAE parity while keeping full-log checks append-safe (`3d678ef`, tracked with `ed9ea21` + Part 6 under `D-173`).
  - Resolved `D-151` (`4ff1466`) via append-only `write_manifest_revision` (`2026-10-21_hd-fire-protect-limited.manifest.20261202T083618061192Z.json`) recording raw LF `snapshot_sha256` and `original_recorded_sha256` (CRLF) while leaving the `.html` snapshot and legacy `.json` untouched.
  - Resolved `D-152` verified rows (`d54ddc0`) via `scripts/apply_master_price_corrections.py --apply`, correcting `9` verified promoted rows (`731..735, 737, 739, 740, 742`) by `0.01–0.03` INR (`0.00 pp` gain/MAE impact) into append-only `data/master_corrections.csv`, keeping rows `0..730` and excluded `Paras Healthcare Limited` (`738`) as `ACCEPTED (legacy)`.
  - Added [docs/data_provenance.md](../../docs/data_provenance.md), linked it from [README.md](../../README.md), and added the post-legacy `validate_evidence` provenance ratchet in [tests/test_data_provenance.py](../../tests/test_data_provenance.py) (`71982d4`, closing `D-173`).

---

## 2. Final `A01`–`A13` Remediation Status

| Audit ID | Finding Summary | Key Commits | `DEFECTS.md` IDs | Final Status |
|---|---|---|---|---|
| `A01` | Rolling IPO gain lookahead (`compute_recent_ipo_avg_gain`, future dates) | `705725c`, `b1a51a6` | `D-139`, `D-153`, `D-160` | **CLOSED (`FIXED`)** |
| `A02` | Row promotion verification & `D-152` master price reconciliation | `1343928`, `d54ddc0`, `71982d4` | `D-145`, `D-152` | **CLOSED (`FIXED` verified rows; `0..730` & Paras `738` `ACCEPTED (legacy)`)** |
| `A03` | In-place evidence overwrites, `.gitattributes` binary rule & `D-151` manifest revision | `d81fe0d`, `6a46e8e`, `786b295`, `e9041b7`, `4ff1466` | `D-144`, `D-148`, `D-149`, `D-150`, `D-151` | **CLOSED (`FIXED`)** |
| `A04` | Conformal 80%/90% labeling & Brier `> 10.0` target alignment | `5908d5c`, `e322d73` | `D-155` | **CLOSED (`FIXED`)** |
| `A05` | SSRF empty-fixture bypass, `net_guard.py`, collector & watchdog guards | `86935c7`, `b2440c4`, `da6e276`, `b5bc88e`, `d871f46` | `D-157`, `D-164` | **CLOSED (`FIXED`)** |
| `A06` | Slug-only cache collisions & refetch policy | `61e9cfe` | `D-146` | **CLOSED (`FIXED`)** |
| `A07` | Silent preview defaults & `NaN` scoring (`stage_preview.py`, `app/main.py`) | `5423abb`, `b64bfb9` | `D-161`, `D-165` | **CLOSED (`FIXED`)** |
| `A08` | Scheduled auto-promote separation (`monthly_retrain.yml`, `opi/retrain.py`) | `ae4ae32`, `6113553` | `D-156`, `D-172` | **CLOSED (`FIXED`)** |
| `A09` | Tier 2b & correction manifest provenance in `forward_mae.py` | `d81fe0d`, `2242933` | `D-162` | **CLOSED (`FIXED`)** |
| `A10` | Hardcoded `2026-08-01` market lookback & `IndexError` crashes | `58d8645`, `76442db` | `D-139`, `D-154`, `D-160` | **CLOSED (`FIXED`)** |
| `A11` | Transitive dependency & `--require-hashes` pinning (`Python 3.11`) | `b7b6ddb`, `806093c` | `D-141`, `D-163`, `D-168` | **CLOSED (`FIXED`)** |
| `A12` | Fail-closed SHA-256 verification & retired model exclusion | `f19e080`, `f11ed96`, `ec3b3c6` | `D-158`, `D-164`, `D-169` | **CLOSED (`FIXED`)** |
| `A13` | Streamlit button gating & sanitized UI error boundaries | `bd6d019` | `D-159` *(supersedes `D-137`)* | **CLOSED (`FIXED`)** |

---

## 3. `D-` Numbers Resolved (`37` Active Resolutions + `1` Superseded)

- **Phases 27–30 (`21` IDs resolved + `D-137` superseded):** `D-139`, `D-141`, `D-144`, `D-145`, `D-146`, `D-147`, `D-148`, `D-149`, `D-150`, `D-153`, `D-154`, `D-155`, `D-156`, `D-157`, `D-158`, `D-159` *(supersedes `D-137`)*, `D-160`, `D-161`, `D-162`, `D-163`, `D-164`.
- **Phase 31 (`4` IDs):** `D-165`, `D-166`, `D-167`, `D-168`.
- **Phase 32 (`4` IDs):** `D-140`, `D-142`, `D-169`, `D-170`.
- **Phase 33 (`5` IDs closed):** `D-013` (`ACCEPTED`), `D-026` (`FIXED`), `D-143` (`FIXED`), `D-171` (`FIXED`), `D-172` (`FIXED`).
- **Phase 34 (`3` IDs closed):** `D-151` (`FIXED`), `D-152` (`FIXED` on verified rows `731..737, 739..743`; `ACCEPTED (legacy)` on `0..730` and `Paras Healthcare Limited` `738`), `D-173` (`FIXED`).
- **Total `D-139`–`D-173`:** **`35` of `35` (`100%`) `FIXED`**, alongside `D-013` (`ACCEPTED`) and `D-026` (`FIXED`).

---

## 4. User-Visible Behavior Changes

1. **`INCOMPLETE_INPUTS` Refusal & Opt-In Disclosure (`A07`):** Scheduled preview runs (`opi/stage_preview.py`) and Streamlit Tab 1 (`app/main.py`) no longer substitute silent defaults or `NaN`s into `score_ipo`; incomplete rows return `INCOMPLETE_INPUTS` (`pred_gain_pct=None`), and Streamlit requires checking `"Score with defaults anyway"` (emitting a `"NON-ACTIONABLE ESTIMATE"` banner with source provenance and disabled forward logging).
2. **Button-Gated UI Analysis & Sanitized Errors (`A13`):** Streamlit Tab 1 triggers `execute_research_run` solely when `"Analyze IPO"` is clicked and renders sanitized error banners without leaking secrets or stack traces.
3. **Manual `model-promotion` Workflow (`A08`):** Scheduled `monthly_retrain.yml` runs execute strictly read-only `monthly-shadow-audit` (`contents: read`, artifacts only); `promote_forward_rows.py --apply` and `OPI_PROMOTION_APPROVED=1 python -m opi.retrain --execute` execute ONLY on `workflow_dispatch` gated by the `model-promotion` GitHub Environment and open a PR onto `main`.
4. **Python `3.11` Pin & `--require-hashes` Installs (`A11`):** `.python-version` (`3.11`), `pyproject.toml` (`>=3.11,<3.12`), and all 6 workflows align on Python `3.11`; `requirements.lock` enforces `--hash=sha256:...` installs on all 5 operational workflows (`canary.yml` sole documented exemption).
5. **Leak-Free Challenger & Shadow Evaluation (`D-140`, `D-170`, `D-172`):** `scripts/retrain_challenger.py` and `opi/retrain.py::evaluate_shadow_promotions` enforce `max(champ_end, cand_end)` strict post-cutoff evaluation, fail-closed `holdout_path` exclusion, own-Challenger conformal half-widths (zero `23.13` fallback), and `v4.3.0-202612` (`1b810ff`) invalidation until re-evaluated under fixed logic.
6. **Tier 2b Same-Day `16:00 IST` Cutoff (`D-096`):** `opi/actuals.py` enforces `TIER2B_SAME_DAY_CUTOFF_IST = 16:00 IST`, triggers on missing/empty/error `yfinance` bars or unresolved symbols, discovers allowlisted Groww/blog candidates via `guarded_get` on unchanged `ALLOWED_COLLECTOR_HOSTS`, requires company+listing-date+exchange consistency, and preserves diagnostics/pending snapshots.
7. **Data Provenance Policy & Ratchet (`D-151`, `D-152`, Part 6):** [docs/data_provenance.md](../../docs/data_provenance.md) classifies `0..730` as `"unverified legacy"`, grandfathers `("Paras Healthcare Limited", "2026-10-28")` as `ACCEPTED (legacy)`, records `D-152` price corrections in append-only `data/master_corrections.csv`, and enforces post-730 `validate_evidence()` compliance via [tests/test_data_provenance.py](../../tests/test_data_provenance.py).

---

## 5. Remaining Open Items (`0` `OPEN`, `1` `PARTIAL`)

| ID | Severity | Status | Summary |
|---|---|---|---|
| **`D-096`** | **High** | **`PARTIAL`** | Automated Tier 2b dual non-Yahoo fallback code and docs are hardened (`ccf3552`, `7c09bef`, `86935ce`); awaiting **one live post-`16:00 IST` listing-day verification** (next scheduled listing: `Foodlink F&B Holdings (India)` on `2026-12-03`). **`0` `OPEN` defects remain.** |
