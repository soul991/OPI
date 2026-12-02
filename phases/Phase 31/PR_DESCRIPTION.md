# Pull Request: Security, Integrity, Governance, and Python 3.11 Audit Remediation (Phases 27–31)

Remediation stack integrating Phases 27–31 (`phase-31-merge-prep` branched from `main` base `1e19ca4`). Addresses every security, provenance, leakage, CI, UI, and reproducibility finding (`A01`–`A13`) identified in `docs/audits/chatgpt_audit_2026-11-30.md`, prepares merge documentation, and verifies zero-conflict integration with `origin/main`.

> **Merge Method Notice:** Use **Merge commit** or **Rebase and merge** — **never Squash and merge** — because `DEFECTS.md` and `phases/Phase 27..31/*.md` cite 90+ commit hashes on this stack.

---

## 1. Summary Per Phase

- **Phase 27 (`phase-27-remediation-1`, `1e19ca4..f09e7bb`):**
  - Implemented `A03` (`d81fe0d`, `D-144` partial): immutable content-addressed snapshots (`write_immutable`) and append-only timestamped manifest revisions (`write_manifest_revision`, `latest_manifest`) in `opi/actuals.py`, updating `opi/log.py`, `opi/stage_listing.py`, `scripts/forward_mae.py`, and `scripts/forward_report.py` without touching legacy disk files.
  - Implemented `A02` (`1343928`, `D-145`): strict `ALLOWED_VERIFICATION_STATUSES` and 1-arg `validate_evidence(row)` SHA-256 + opening-price manifest verification in `scripts/promote_forward_rows.py`, removing `"not verified"` note bypasses and gain-to-price back-calculation; audited all 743 master rows (`phases/Phase 27/promotion_audit.md`).
  - Implemented `A06` (`61e9cfe`, `D-146`): URL normalization (`normalize_url`), URL-hash + content-hash evidence caching (`offline_cache=False` refetch default), nested `features["evidence_manifests"]`, and URL-hashed discovery lookup across `opi/ingest.py`, `scripts/score_ipo.py`, and `opi/discover.py`.
  - Fixed `tests/test_dashboard.py::isolated_dashboard` (`7d70d56`, `D-147`) and reconciled Phase 26 citations/status counts.

- **Phase 28 (`phase-28-remediation-2`, `f09e7bb..994bcee`):**
  - Migrated `opi/ingest.py::save_raw_market_data` (`6a46e8e`, `D-148`) and `opi/collect.py` (`786b295`, `D-149`) to `write_immutable`, and isolated `tests/test_research_agent.py` to `tmp_path` (`c4e6b2c`).
  - Fixed `A01` / `M-10` / `D-139` lookahead leakage (`705725c`, `D-153`): added strict `listing_date < as_of_date` filtering in `scripts/score_ipo.py::compute_recent_ipo_avg_gain` and forwarded `as_of_date=close_date` from `score_and_log_ipo` and `opi/stage_preview.py`.
  - Fixed `A10` (`58d8645`, `D-154`): removed hardcoded `start="2026-08-01"` in `scripts/score_ipo.py::get_market_data`, added dynamic 60-day lookback (`as_of_date + 1d` exclusive), dropped post-cutoff bars, and raised `MarketDataUnavailable` instead of `IndexError`.
  - Fixed `A04` (`5908d5c`, `D-155` + addendum `e322d73`): labeled 80% conformal bounds strictly in `scripts/final_evaluation.py`, suppressed 90% coverage (`"90% interval: not computed"`) unless real `pred_gain_q05`/`pred_gain_q95` columns exist, and aligned `brier_gt10` strictly with `actual_gain_pct > 10.0`.
  - Investigated read-only historical `HD Fire Protect Limited` CRLF/LF digest mismatch (`D-151`) and master vs manifest price drift (`D-152`).

- **Phase 29 (`phase-29-remediation-3`, `994bcee..e2f347a`):**
  - Hardened `A01`/`A10` boundary callers (`b1a51a6`, `76442db`, `D-160`): rejected future `close_date` / `as_of_date > today_ist` (including `dry_run=True`), eliminated duplicate `SKIPPED_SCORING_ERROR` log entries in `opi/run_daily.py`, and handled `(MarketDataUnavailable, ValueError)` cleanly in `scripts/score_ipo.py::main()`.
  - Completed `A03` (`e9041b7`, `D-144`, `D-150`, `D-151`): migrated `opi/market.py` and remaining `opi/actuals.py` Tier 1/2 writers to `write_immutable` + `write_manifest_revision`, fixed raw JSON quote verification, made deprecated `scripts/apply_paras_correction.py` and `scripts/score_oct19_ipos.py` refuse execution, added `.gitattributes` (`data/evidence/** -text binary`), and enforced zero unguarded writes via `scripts/verify_all.py`.
  - Implemented `A05` (`86935c7`, `b2440c4`, `D-157`): removed empty-map `html_fixtures` bypass in `opi/research_agent.py` and enforced `opi/net_guard.py` (HTTPS-only, exact host allowlists, public IP validation, redirect cap, byte cap, re-resolve-and-compare DNS rebinding defense) across all `requests` collectors (leaving `yfinance` documented out of scope).
  - Implemented `A08` (`ae4ae32`, `D-156`): split `.github/workflows/monthly_retrain.yml` into read-only scheduled `monthly-shadow-audit` (artifacts only) and manual `model-promotion` (`workflow_dispatch`, `environment: model-promotion`, PR-creating, never pushing to `main`); enforced `GITHUB_EVENT_NAME != schedule` and `OPI_PROMOTION_APPROVED=1` in `opi/retrain.py --execute`.
  - Implemented `A12` (`f19e080`, `D-158`): added fail-closed `ModelIntegrityError`, `verify_model_artifact`, and `verified_joblib_load` before `joblib.load` across `opi/` and removed silent unregistered fallback.
  - Implemented `A13` (`bd6d019`, `D-159` superseding `D-137`): gated `execute_research_run` behind Streamlit `"Analyze IPO"` click and sanitized UI errors (`tests/test_app.py`).

- **Phase 30 (`phase-30-remediation-4`, `e2f347a..525f64b`):**
  - Part 1 hardening (`da6e276`, `b5bc88e`, `d871f46`, `f11ed96`, `723e94b`, `151ec7a`, `D-164`): unified `MAX_REDIRECTS=3` in `opi/actuals.py`, routed `scripts/watchdog.py` OpenRouter probe through `net_guard`, refused/verified legacy `joblib.load` scripts outside `opi/score.py`, trimmed unused hosts from `ALLOWED_COLLECTOR_HOSTS` (`6`) and `OFFICIAL_EXCHANGE_HOSTS` (`3`), and added zero-skip workflow YAML structure tests.
  - Implemented `A07` (`5423abb`, `D-161`): removed silent baseline defaults and silent `NaN` scoring via shared `prepare_preview_scoring_inputs` (`opi/stage_preview.py`, `app/main.py`), enforced `INCOMPLETE_INPUTS` refusal, added unchecked `"Score with defaults anyway"` + `"NON-ACTIONABLE ESTIMATE"` provenance disclosure, and extended `PREVIEW_COLUMNS` additively.
  - Implemented `A09` (`2242933`, `D-162`): added `ROOT_DIR` path setup and `latest_manifest` resolution for `*tier2b*` and `outcome_corrections.csv` in `scripts/forward_mae.py`, tagging legacy incomplete manifests `unverified` while preserving `n=13` / `5.2962 pp` MAE.
  - Implemented `A11` + Python `3.11` pin (`b7b6ddb`, `D-141`, `D-163`): created `.python-version` (`3.11`), set `requires-python = ">=3.11,<3.12"`, cross-platform SHA-256-hashed 59-package `requirements.lock`, enforced `pip install --require-hashes -r requirements.lock` across 5 operational workflows (`canary.yml` sole documented exemption), added `scripts/verify_all.py::check_hashes()`, and added `.venv311` documentation.

- **Phase 31 (`phase-31-merge-prep`, `525f64b..HEAD`, Integration & Merge Readiness):**
  - Audited Phase 30 ledger, fixed `D-161` parenthetical (`b64bfb9`, `D-165`), upgraded `D-142` severity to `Medium/High` documenting live `opi/actuals.py` comma bugs (`7e9336a`, `D-166`), aligned `D-152` (`10 of 12` rows) & `phases/Phase 30/open_defects.md` notes (`5238a77`, `D-167`), synchronized `README.md` Section 1 secrets/env defaults (`806093c`, `D-168`), verified linear history + `origin/main` trial merge (`0` conflicts), fresh-clone Python 3.11 CI verification, and prepared PR/checklist docs with zero code or `data/` mutations.

---

## 2. Final `A01`–`A13` Remediation Status

| Audit ID | Finding Summary | Commits | `DEFECTS.md` IDs | Final Status |
|---|---|---|---|---|
| `A01` | Rolling IPO gain lookahead (`compute_recent_ipo_avg_gain`, future dates) | `705725c`, `b1a51a6` | `D-139`, `D-153`, `D-160` | **CLOSED (`FIXED`)** |
| `A02` | Permissive row promotion bypasses & price back-calc | `1343928` | `D-145` | **CLOSED in code (`FIXED`; data repair `D-152` `OPEN`)** |
| `A03` | In-place evidence overwrites & `.gitattributes` CRLF guard | `d81fe0d`, `6a46e8e`, `786b295`, `e9041b7` | `D-144`, `D-148`, `D-149`, `D-150` | **CLOSED in code (`FIXED`; historical `D-151` `OPEN`)** |
| `A04` | Conformal 80%/90% labeling & Brier `> 10.0` target alignment | `5908d5c`, `e322d73` | `D-155` | **CLOSED (`FIXED`)** |
| `A05` | SSRF empty-fixture bypass, `net_guard.py`, collector & watchdog guards | `86935c7`, `b2440c4`, `da6e276`, `b5bc88e`, `d871f46` | `D-157`, `D-164` | **CLOSED (`FIXED`)** |
| `A06` | Slug-only cache collisions & refetch policy | `61e9cfe` | `D-146` | **CLOSED (`FIXED`)** |
| `A07` | Silent preview defaults & `NaN` scoring (`stage_preview.py`, `app/main.py`) | `5423abb`, `b64bfb9` | `D-161`, `D-165` | **CLOSED (`FIXED`)** |
| `A08` | Scheduled auto-promote contradiction (`monthly_retrain.yml`, `retrain.py`) | `ae4ae32` | `D-156` | **CLOSED (`FIXED`)** |
| `A09` | Tier 2b & correction manifest provenance in `forward_mae.py` | `d81fe0d`, `2242933` | `D-162` | **CLOSED (`FIXED`)** |
| `A10` | Hardcoded `2026-08-01` market lookback & `IndexError` crashes | `58d8645`, `76442db` | `D-139`, `D-154`, `D-160` | **CLOSED (`FIXED`)** |
| `A11` | Transitive dependency & `--require-hashes` pinning (`Python 3.11`) | `b7b6ddb`, `806093c` | `D-141`, `D-163`, `D-168` | **CLOSED (`FIXED`)** |
| `A12` | Fail-closed SHA-256 verification before `joblib.load` | `f19e080`, `f11ed96` | `D-158`, `D-164` | **CLOSED (`FIXED`)** |
| `A13` | Streamlit button gating & sanitized UI error boundaries | `bd6d019` | `D-159` *(supersedes `D-137`)* | **CLOSED (`FIXED`)** |

---

## 3. `D-` Numbers Resolved

- **Phase 27–30 Remediation Fixes (`20`):** `D-139`, `D-141`, `D-144`, `D-145`, `D-146`, `D-147`, `D-148`, `D-149`, `D-150`, `D-153`, `D-154`, `D-155`, `D-156`, `D-157`, `D-158`, `D-159` *(superseding `D-137`)*, `D-160`, `D-161`, `D-162`, `D-163`, `D-164` *(21 IDs if counting `D-141`/`D-161`–`D-164` + `D-137` superseded)*.
- **Phase 31 Documentation/Ledger Fixes (`4`):** `D-165`, `D-166`, `D-167`, `D-168`.

---

## 4. User-Visible Behavior Changes

1. **`INCOMPLETE_INPUTS` Refusal & Opt-In Disclosure (`A07`):** Scheduled preview runs (`opi/stage_preview.py`) and Streamlit Tab 1 (`app/main.py`) no longer substitute silent hardcoded defaults (`2.0`, `14.0`, `10.0`, `500.0`, `50.0`, `0.0`) or pass silent `NaN`s into `score_ipo`. Missing required or ungrounded fields now return `INCOMPLETE_INPUTS` (`pred_gain_pct=None`). In Streamlit, operators must explicitly check an unchecked non-persistent `"Score with defaults anyway"` box to run an exploratory prediction—rendered with a prominent **`"NON-ACTIONABLE ESTIMATE"`** banner, a value/source provenance table (`live`/`snapshot`/`default`), and disabled forward audit logging. `PREVIEW_COLUMNS` adds `used_defaults`, `fallback_fields`, and `input_source_states` additively while keeping historical `preview_log.csv` rows intact.
2. **Button-Gated UI Analysis & Sanitized Errors (`A13`):** Loading Streamlit Tab 1 with a pre-filled or typed company name no longer triggers LLM research or scoring on page render; `execute_research_run` fires only on clicking `"Analyze IPO"`. Missing API keys or `NetworkGuardError` render clean generic banners without leaking stack traces or secret names.
3. **Manual Model-Promotion Flow (`A08`):** Scheduled monthly runs (`monthly_retrain.yml` `monthly-shadow-audit`) are strictly read-only (`contents: read`): they run `promote_forward_rows.py`, `opi.retrain`, and `retrain_challenger.py --no-rolling` and upload reports in artifact `monthly-shadow-audit-artifacts` without touching `data/`, `model/`, or `main`. Applying promotions (`--apply`) and executing training/promotion (`OPI_PROMOTION_APPROVED=1 python -m opi.retrain --execute`) now run **only** on manual `workflow_dispatch` gated by the `model-promotion` GitHub Environment (Required reviewers) and open a Pull Request rather than pushing directly to `main`.
4. **Strict Python `3.11` Pin (`A11`):** `.python-version` (`3.11`), `pyproject.toml` (`requires-python = ">=3.11,<3.12"`), and all 6 workflows align on Python `3.11` (eliminating local Python 3.14 `scikit-learn` unpickle version warnings via documented `.venv311` setup in `README.md`).
5. **Hash-Pinned Dependency Installs (`A11`):** `requirements.lock` pins 59 direct and transitive packages with `sha256` hashes for both Linux `x86_64` and macOS `arm64`. All 5 operational workflows enforce `pip install --require-hashes -r requirements.lock` (`canary.yml` remains the sole documented exemption), enforced by `scripts/verify_all.py::check_hashes()`.

---

## 5. Remaining Open Defects (`8` Unresolved in `DEFECTS.md`)

All 8 pre-existing open defects remain intentionally untouched in code during Phases 27–31:

| ID | Severity | Status | Summary |
|---|---|---|---|
| `D-142` | **Medium/High** *(upgraded from Low in Phase 31)* | `OPEN` | Two live `>= ₹1,000` comma-price bugs remain in `opi/actuals.py` (`_extract_table_open` `L209` splits CSV/text on commas truncating `"1,358.00"` to `1`; `parse_source_value_metadata` `L409-413, 449-453` omits grouped commas in `price_patterns`), plus missing comma tests in `opi/actuals.py`/`opi/outcomes.py`. |
| `D-140` | High | `OPEN` | `scripts/retrain_challenger.py` `rolling=True` overlaps `v4.0.0-champion` training window (`208/410` rows), `--no-rolling` overlaps `ipo_holdout_test.csv`, line `263` uses Champion half-width for Challenger coverage, and `tests/test_part5_quality.py` leakage test is decoupled. |
| `D-152` | High | `OPEN` | Historical master rows `0..730` lack disk evidence manifests and **10 of 12** promoted rows (`731..742`) show `listing_price` drift vs manifests (`9` by `±0.01–0.03` INR plus row `738` `Paras Healthcare` `720.03` vs `720.00`). Requires dedicated governed `data/` reconciliation phase. |
| `D-026` | High | `NOT FIXED` | `daily.yml:96` now stages `data/research_runs/` (`9786127`/`1e19ca4`), but `14` pre-fix runs (`data/evidence/research/run_202611*`) lost ephemeral runner JSONs and cannot be backfilled retroactively (`tests/test_dashboard.py:53,100-101` asserts `NOT FIXED > 0`). |
| `D-096` | High | `PARTIAL` | Tier 2b auto-fallback exists, but unassisted scheduled runs still stall pending if exchange & Groww URL slugs diverge or Tier 2 returns `PENDING_REVIEW`. |
| `D-013` | Medium | `PARTIAL` | Phase 7 audit sample URLs matched `0/20` (`10` wrong SME IDs, `10` `404`s; snapshots saved in `data/evidence/audit/`). Ready to accept (`README.md:50` sync needed). |
| `D-151` | Medium | `OPEN` | Historical `HD Fire Protect Limited` (`2026-10-21`) snapshot hash mismatches `1235a59` manifest digest (`f15bd45e...` LF vs `1995cac2...` CRLF); preventive `.gitattributes` binary guard landed (`e9041b7`). |
| `D-143` | Low | `OPEN` | Missing direct unit tests for `NaN` formatting in `opi/stage_listing.py` and `_parse_date` edge cases in `scripts/preview_vs_forward.py`. |
