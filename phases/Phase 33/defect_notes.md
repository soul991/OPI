# Phase 33 Pre-Change Defect Notes (`D-026`, `D-013`, `D-096`, `D-143`, and Context on `D-151` / `D-152`)

**Inspection Baseline:** Captured strictly read-only BEFORE any Part 2 code, test, or documentation changes on `phase-33-remediation-6` (`6113553`; `origin/main` fetched at `9bb4e6d`).  
**Sources Audited:** [DEFECTS.md](../../DEFECTS.md), [phases/Phase 30/open_defects.md](../Phase%2030/open_defects.md), `.github/workflows/daily.yml`, `data/research_runs/`, `data/evidence/`, `config/research_models.json`, `opi/report.py`, `opi/actuals.py`, `opi/outcomes.py`, `opi/run_daily.py`, `opi/stage_listing.py`, `scripts/update_actuals.py`, `scripts/preview_vs_forward.py`, `README.md`, `docs/RUNBOOK.md`, and the corresponding test files.

---

## Disposition Boundary: Code/Doc-Fixable vs Policy / External-Data Blocked

| Defect | Severity | Current Status | Category | Actionability |
|---|---|---|---|---|
| `D-026` | `High` | `NOT FIXED` | **Code / Doc / Test-Fixable** | Live workflow & commit path already fixed in `9786127` + `1e19ca4`; pre-`9786127` runner JSONs are unrecoverable (disclose only); `DEFECTS.md`, stale dashboard label, and coupled tests need cleanup. |
| `D-096` | `High` | `PARTIAL` | **Code / Doc-Fixable** | Automated Tier 2b exists (`opi/actuals.py`) and passes mocked tests, but fails/stalls unassisted in production due to date/error triggers, brittle 2-slug Groww guessing, swallowed diagnostics, and stale docs. |
| `D-143` | `Low` | `OPEN` | **Code / Test-Fixable** | NaN/date guards mostly landed in `1ad2e0b`, but dedicated unit tests are missing plus 2 minor code/testability gaps (`_parse_date` nesting, `fmt_signal` NaN `actual_gain_pct`). |
| `D-013` | `Medium` | `PARTIAL` | **Blocked on External Data / Policy Decision** | Re-verifying `15 + 40` Phase 7 audit rows requires external historical re-scraping (blocked) and Phase 7/8/9 CSVs are immutable under `check_immutable_history`; moving `PARTIAL -> ACCEPTED` is a doc/policy change syncing `DEFECTS.md` and `README.md`. |
| `D-151` | `Medium` | `OPEN` | **Context Only (`data/`-Repair Phase)** | Out of scope for Phase 33 code/doc remediation; `HD Fire Protect Limited` LF-vs-CRLF `snapshot_sha256` discrepancy requires governed `data/` repair/addendum. |
| `D-152` | `High` | `OPEN` | **Context Only (`data/`-Repair Phase)** | Out of scope for Phase 33 code/doc remediation; `0..730` missing manifests and `10 of 12` promoted forward row price drifts (`731..742`) await maintainer data-reconciliation policy. |

---

## 1. `D-026` (`High`, `NOT FIXED`) — Research Run Staging & Documentation Cleanup

**`DEFECTS.md:32` Entry:**
> `` | D-026 | 9 | `OPENROUTER_API_KEY` is configured in GitHub secrets and live OpenRouter runs execute in `daily.yml` since 2026-11-21 (recorded in `predictions/run_log.csv`), while `data/research_runs/*.json` artifacts are not yet committed in git (`daily.yml` updated to stage `data/research_runs/`). | High | NOT FIXED | 11 | tests/test_openrouter_agent.py::test_openrouter_404_fallthrough | ``

### What Is Actually Wrong vs Already Fixed
1. **Live Workflow & Commit Path Already Works (`9786127` + `1e19ca4`):**
   - [.github/workflows/daily.yml](../../.github/workflows/daily.yml) (`L96`, added in `9786127`) already runs `if [ -d "data/research_runs" ]; then git add data/research_runs/; fi`.
   - On `origin/main`, commit `1e19ca4` (`2026-11-30 15:17:16 UTC`, `run_20261130_151422` in [predictions/run_log.csv](../../predictions/run_log.csv)) executed OpenRouter (`nvidia/nemotron-3.5-super-vl:free`, `proposed=2;grounded=2`) AND committed [data/research_runs/run_20261130_151429_foodlink-f-b.json](../../data/research_runs/run_20261130_151429_foodlink-f-b.json) (`271` lines, real `chittorgarh.com` URLs + `VERIFIED_IN_SNAPSHOT`) alongside `data/evidence/research/run_20261130_151429_foodlink-f-b/`.
   - Subsequent `origin/main` daily commits (`12c273b`, `f566881`) did not add new `data/research_runs/*.json` files only because `Foodlink F&B Holdings (India)` was `ALREADY_LOGGED` and `Matangi Rubber` / `Swara Baby Products` / `Monomark Engineering (India)` were `SKIPPED_BIDDING_OPEN`, so `execute_research_run` was not invoked (`27df873` and `9bb4e6d` are `notify.yml` `[stage: announce]` commits).
2. **Unrecoverable Pre-`9786127` Historical Gap (Disclose Only — Do Not Fabricate):**
   - `14` directories exist under `data/evidence/research/run_202611*` without matching `data/research_runs/*.json` files:
     - `9` live `RESEARCH_AGENT,STATS` runs from `2026-11-21` to `2026-11-26` (`crystal-crop` x5, `mahanadi-coa` x4), whose JSON outputs were lost on ephemeral runners before `9786127`.
     - `1` schema-validation failure (`run_20261102_145250_bombay-coate`, `94c863f` crashed before the JSON write in `opi/research_agent.py`).
     - `4` `2026-11-19` `small-cap-sm` test-leak directories (`979`-byte mock HTML leaked from `test_validation.py` during `notify.yml` runs `c77db43`, `ab70f3c`, `e0e5d96`, `1d7c4e1`).
3. **Stale Register & Dashboard Label:**
   - [DEFECTS.md](../../DEFECTS.md) (`L32`) still claims `data/research_runs/*.json` artifacts are not yet committed and marks `D-026` as `NOT FIXED` (while linking `tests/test_openrouter_agent.py::test_openrouter_404_fallthrough` rather than a live-artifact persistence test).
   - [opi/report.py](../../opi/report.py) (`L731`, rendered at `L1079`) hardcodes `"openrouter_status": "Active (Mistral / Free Tier)"`, contradicting [config/research_models.json](../../config/research_models.json) (`nvidia/nemotron-3.5-super-vl:free`, `google/gemma-4-31b-it:free`, `nvidia/nemotron-3-super-120b-a12b:free`).
4. **Coupled Tests Blocking Status Transition:**
   - [tests/test_dashboard.py](../../tests/test_dashboard.py) (`L53` in `test_dashboard_counts_not_fixed_defects`, `L100–101` in `test_verify_all_and_dashboard_count_not_fixed`) explicitly asserts `defects.get("NOT FIXED", 0) > 0` on live [DEFECTS.md](../../DEFECTS.md). Closing `D-026` breaks both tests unless refactored to test `NOT FIXED` counting via an isolated fixture while still verifying `DEFECTS.md` parity.
   - [tests/test_research_agent.py](../../tests/test_research_agent.py) (`L181–194`, `test_live_run_log_has_provider_and_real_urls`) checks only `"mock" not in provider and "mock" not in notes` without verifying `source_url` / real web URLs inside `data/research_runs/*.json`.

---

## 2. `D-013` (`Medium`, `PARTIAL`) — Legacy Phase 7 Audit URLs & Provenance

**`DEFECTS.md:19` Entry:**
> `` | D-013 | 7 | `duplicate_verification.csv` (15 rows) and `random_audit.csv` (40 rows) have URLs but no saved snapshots; independence of verification unproven. All 20 audit snapshots sampled in Phase 8 revealed invalid/fabricated Phase 7 URLs (10 routing to wrong SME entities on Chittorgarh, 10 returning 404s/generic). Re-scraping blocked by web permissions. | Medium | PARTIAL | 9 | tests/test_data_integrity.py::test_audit_samples_have_snapshots | ``

### What Is Actually Wrong & Disposition
1. **Root Cause (External Legacy Data, Not Parser/Code):**
   - [data/evidence/audit/](../../data/evidence/audit/) (`20` `.html` files) and [phases/Phase 8/prior_phase_recheck.csv](../Phase%208/prior_phase_recheck.csv) (`30` rows: `10` claims + `20` sampled Phase 7 URLs) establish that Phase 7's `phases/Phase 7/duplicate_verification.csv` (`15` rows) and `phases/Phase 7/random_audit.csv` (`40` rows) recorded invalid/incomplete upstream URLs:
     - **`12/20` `MISMATCH_WRONG_ENTITY`** (`7` dup + `5` rnd): Chittorgarh URLs (`chittorgarh.com/ipo/<slug>/<id>/`) carry wrong numeric IDs routing to unrelated IPOs or the generic index page (e.g., `mukka-proteins-ipo/1644/` -> Rudra Gas Enterprise).
     - **`8/20` `MISMATCH_404_SOURCE`** (`3` dup + `5` rnd): `5` `investorgain.com/ipo/<slug>/` URLs lacking numeric IDs (generic page) plus `3` dead `ipowatch.in` / `ipopremium.in` 404s.
   - *Ledger wording discrepancy:* Both [DEFECTS.md](../../DEFECTS.md) (`L19`) and [phases/Phase 30/open_defects.md](../Phase%2030/open_defects.md) (`L7`) state `10` wrong SME IDs + `10` 404s/generic, whereas `prior_phase_recheck.csv` records **`12` `MISMATCH_WRONG_ENTITY` + `8` `MISMATCH_404_SOURCE`**.
2. **Existing Regression Gate & Immutability:**
   - [tests/test_data_integrity.py](../../tests/test_data_integrity.py) (`L75–93`, `test_audit_samples_have_snapshots`) passes by enforcing `>= 20` saved audit snapshots and `MISMATCH` status on all sample rows in `prior_phase_recheck.csv`.
   - [phases/Phase 9/duplicate_verification.csv](../Phase%209/duplicate_verification.csv) records all `15` duplicate-audit rows as `UNVERIFIED`. Phase 7/8/9 files are protected by `check_immutable_history()` in [scripts/verify_all.py](../../scripts/verify_all.py).
3. **Strict Disposition Distinction:**
   - **External-Data Blocked (cannot move to `FIXED`):** Re-verifying the `15 + 40` Phase 7 rows requires external historical re-scraping (blocked by web permissions and historical immutability).
   - **Doc/Policy-Fixable (`PARTIAL -> ACCEPTED`):** As recommended in [phases/Phase 30/open_defects.md](../Phase%2030/open_defects.md) (`L7`), closing `D-013` as `ACCEPTED` requires only a maintainer policy decision documented in [DEFECTS.md](../../DEFECTS.md) (`L19`, updating status `PARTIAL -> ACCEPTED` and correcting the `12` / `8` split) synchronized with [README.md](../../README.md) (`L50`).

---

## 3. `D-096` (`High`, `PARTIAL`) — Automated Tier 2b Outcome Reliability

**`DEFECTS.md:102` Entry:**
> `` | D-096 | 18 | Tier 2b (two independent non-Yahoo sources) is manual only; a late Yahoo bar leaves outcomes pending indefinitely. | High | PARTIAL | 18 | Automated Tier 2b fallback logic implemented; tests/test_actuals_job.py::test_tier2b_dual_source_agreement_recorded | ``

### What Is Actually Wrong (`opi/actuals.py` End-to-End Trace)
Call path: [.github/workflows/daily.yml](../../.github/workflows/daily.yml) (`L84`) -> [opi/run_daily.py](../../opi/run_daily.py) (`L203`) -> [opi/actuals.py](../../opi/actuals.py) (`L2415`, `execute_two_tier_outcome_chain`; also invoked by [scripts/update_actuals.py](../../scripts/update_actuals.py) `L94` `--auto` and [opi/stage_listing.py](../../opi/stage_listing.py) `L156`).

`record_actual_from_tier2b` (`opi/actuals.py:1798–2072`) **is** wired inside `execute_two_tier_outcome_chain` (`L2639–2658`), and [tests/test_actuals_job.py](../../tests/test_actuals_job.py) (`L359–389`) passes **only** because `mock_second_source_text`, `mock_tier2b_source_b_text`, and `mock_tier2b_source_b_url` are injected. Note also that `fetch_tier2b_independent_sources` in [opi/outcomes.py](../../opi/outcomes.py) (`L258`) is unused by `execute_two_tier_outcome_chain`.

Exact code/doc defects preventing reliable unassisted execution:
1. **Same-Day Listing Lag Ignored (`opi/actuals.py:2639`):** Condition `listing_date < today_ist` prevents Tier 2b from running on `listing_date == today_ist` even after `16:00 IST` (when `is_listing_ready_for_actuals` already returned `True` and Yahoo's listing-day bar is missing).
2. **Yahoo Fetch Exceptions Ignored (`opi/actuals.py:2639` vs `L1465`):** Trigger checks only `"LISTING_DAY_BAR_MISSING" in r2 or "returned empty" in r2.lower()`, so `"yfinance fetch error: ..."` (`L1465`, e.g., rate limits/network errors) never falls back to Tier 2b.
3. **Brittle Source B URL Guessing (`opi/actuals.py:1861–1866`):** When `mock_source_b_url` is `None` (always true in production at `L2649`), Tier 2b tries only **2** hardcoded Groww URLs (`groww.in/blog/{slug}-ipo-listing-news` and `groww.in/ipo/{slug}-ipo`) — fewer patterns than `record_actual_from_tier2_arbitrated` (`L2129–2134`) — and retains corporate suffixes like `limited` / `india` in `slug` (e.g., Paras Healthcare's real URL `groww.in/blog/paras-healthcare-shares-list-at-3-9-premium-on-nse-bse` misses both), with no Groww search/index lookup or alternate non-Yahoo fallback.
4. **Tier 2b Diagnostics Swallowed (`opi/actuals.py:2654–2658`):** Only `status == "RECORDED"` or `status == "SKIPPED_TIER2B_DISAGREE"` propagates out of Tier 2b; `SKIPPED_TIER2B_UNAVAILABLE` is discarded and overwritten by `tier2_res` (`LISTING_DAY_BAR_MISSING`), hiding why Source A/Source B failed and persisting zero Tier 2b pending evidence.
5. **Source B Parser & Manifest Gaps (`opi/actuals.py:1858, 1883, 1988–1994, 2030`):**
   - Source B extraction relies solely on `_extract_prose_open_price(clean_b)` (`1858, 1883`), checking neither `listing_date` nor `preferred_exchange`.
   - Success-path `meta_b = parse_source_value_metadata(...)` (`1988–1994`) omits `preferred_exchange`, `nse_symbol`, and `bse_code` (unlike the disagreement path at `1938–1947`).
   - `manifest_a["exchange"]` (`2030`) degrades to `"UNKNOWN"` whenever `meta_a["exchange"] != meta_b["exchange"]` (e.g., when Source B prose yields `"UNKNOWN"` while Source A resolves `"NSE"`).
6. **Early Exits & Stale Docs:** Missing `nse_symbol`/`bse_code` (`L2463–2464`) or missing `overview_url` (`L2550–2557`) exits before Tier 2b; [README.md](../../README.md) (`L227–246`) omits `--auto` and Tier 2b, and [docs/RUNBOOK.md](../../docs/RUNBOOK.md) (`L70–82`) documents only Tier 1 and Tier 2 in the pipeline overview despite showing `--auto` at `L91–94`.

---

## 4. `D-143` (`Low`, `OPEN`, `M-29`) — `stage_listing.py` & `preview_vs_forward.py` Hardening & Tests

**`DEFECTS.md:149` Entry:**
> `` | D-143 | 26 | M-29 (`opi/stage_listing.py`, `scripts/preview_vs_forward.py`): `1ad2e0b` fixed NaN guards and datetime parsing in both files, but `tests/test_part1_hardening.py::test_preview_vs_forward_fmt_pct_nan_prevention` covers only `fmt_pct`; `opi/stage_listing.py` NaN formatting and `preview_vs_forward._parse_date` lack dedicated unit tests. | Low | OPEN | 28 | - | ``

### What Is Already Fixed vs Remaining Gaps
1. **Already Fixed in `1ad2e0b`:**
   - [opi/stage_listing.py](../../opi/stage_listing.py) (`L51–68, 125–145, 154, 183, 285`): `fmt_signal` NaN/`"nan"`/`None` guards, `act_gain_str` NaN guard, `preview_lookup` NaN filtering, `close_date` `"nan"`/`"none"` normalization, and `model_final` NaN check.
   - [scripts/preview_vs_forward.py](../../scripts/preview_vs_forward.py) (`L22–45, 74–80`): `fmt_pct`, `fmt_err`, and `_parse_date`.
2. **Remaining Test Gaps:**
   - [tests/test_part1_hardening.py](../../tests/test_part1_hardening.py) (`L420–426`) tests **only** `fmt_pct`.
   - Zero dedicated unit tests cover `opi/stage_listing.py::format_listing_message` (`raw_gmp`, `model_final`, `preview_est`, `actual_gain_pct` with `NaN`/`"nan"`/`None`) or `run_listing_stage` (NaN `preview_log` / `"nan"` `close_date`).
   - Zero direct unit tests cover `scripts/preview_vs_forward.py::fmt_err`, `_parse_date`, or `main()` date-alignment and NaN error formatting ([tests/test_stage_preview.py](../../tests/test_stage_preview.py) `L178–185` is a subprocess smoke test only).
3. **Minor Remaining Code / Testability Gaps:**
   - [scripts/preview_vs_forward.py](../../scripts/preview_vs_forward.py) defines `_parse_date` nested inside `main()` (`L74–80`), preventing direct unit import unless promoted to module scope; `L117` checks `str(c_date).lower() == "nan"` without `.strip()` or `"none"`/`""`; and `L135` `resolved_mask` omits `pred_gain_pct_forward` non-null validation (unlike `L128`).
   - [opi/stage_listing.py](../../opi/stage_listing.py) (`L59`) computes `abs(f_val - actual_gain_pct)` inside `fmt_signal` without checking `actual_gain_pct` for `NaN`/`None`, emitting `Error: nan pp` if `format_listing_message` is invoked directly with `actual_gain_pct=float("nan")` and a valid `raw_gmp`.

---

## 5. Out-of-Scope Context: `D-151` & `D-152` (`data/`-Repair Phase)

- **`D-151` (`Medium`, `OPEN`, [DEFECTS.md:157](../../DEFECTS.md#L157)):** `HD Fire Protect Limited` (`2026-10-21`) manifest `snapshot_sha256` (`1995cac2f37d...`) mismatches on-disk LF `.html` (`f15bd45e63b8...`) due to pre-`e9041b7` CRLF-to-LF normalization in commit `1235a59`. Preventive `.gitattributes` `data/evidence/** -text binary` guard is already in place; existing historical artifact remains untouched pending a governed `data/`-repair phase.
- **`D-152` (`High`, `OPEN`, [DEFECTS.md:158](../../DEFECTS.md#L158)):** Historical master rows `0..730` lack disk evidence manifests and `10 of 12` promoted forward rows (`731..742`) drift vs manifest prices (`9` rows by `±0.01..0.03` INR plus row `738` `Paras Healthcare Limited` `720.03` vs `720.00` in `_chittorgarh_tier2b.json`). Explicitly separated from Phase 33 code/doc/test remediation awaiting maintainer data-reconciliation policy.

---

## D-013 Zero-Dependency Verification & Approved Part 2 Dispositions

### Empirical `D-013` Zero-Dependency Proof
Compared all `20` audit sample URLs (`12` `MISMATCH_WRONG_ENTITY` + `8` `MISMATCH_404_SOURCE` in [phases/Phase 8/prior_phase_recheck.csv](../Phase%208/prior_phase_recheck.csv)) and all `55` distinct Phase 7 audit URLs across [phases/Phase 7/duplicate_verification.csv](../Phase%207/duplicate_verification.csv) (`15` rows) and [phases/Phase 7/random_audit.csv](../Phase%207/random_audit.csv) (`40` rows), plus all `12` sampled Chittorgarh numeric IDs, against active datasets and runtime code:
- **`data/ipo_master.csv` (`743` rows, including `source_urls`):** **`0`** sample URL hits, **`0`** of `55` audit URL hits, and **`0`** Chittorgarh numeric-ID hits (audited entities carry independent `ipogyani.com` / `moneycontrol.com` / historical GitHub `source_urls`).
- **`data/ipo_holdout_test.csv` (`149` rows):** **`0`** sample URL hits and **`0`** of `55` audit URL hits.
- **`data/gmp_sourced.csv` (`0` rows), `data/excluded_rows.csv`, `predictions/prediction_log.csv`:** **`0`** hits across all `55` URLs (and `0` Chittorgarh ID hits in `data/gmp_sourced.csv`).
- **Active code (`opi/`, `scripts/`, `model/`, `app/`):** **`0`** hits across all `55` URLs and **`0`** code reads of `duplicate_verification.csv`, `random_audit.csv`, or `data/evidence/audit/`.
- **Non-runtime / test / historical references only:**
  - [tests/test_data_integrity.py](../../tests/test_data_integrity.py) (`L75–93`, `test_audit_samples_have_snapshots`) checks `data/evidence/audit/*.html >= 20` and `MISMATCH` in `phases/Phase 8/prior_phase_recheck.csv`.
  - [tests/test_gate_a.py](../../tests/test_gate_a.py) (`L322–330`, `test_t2_duplicate_verification_csv`) checks `phases/Phase 7/duplicate_verification.csv` schema and row count (`15`).
  - [phases/Phase 7/data_corrections.csv](../Phase%207/data_corrections.csv) cites `4` non-sampled Phase 7 URLs (`utkarsh`, `irm-energy`, `wonderla` BSE notice `20140508-20`, `hyundai-motor-india` `1844`; `0` sample hits).
  - [phases/Phase 8/data_corrections.csv](../Phase%208/data_corrections.csv) (`L9, 18, 46, 60`) cites `4` Phase 7 URLs (`1` sample hit: `manika-plastech`) solely when **reverting** Phase 7's unverified GMP backfill to `NOT_RECORDED`.
- **Precondition Conclusion:** Active master data, training/calibration splits, holdout evaluation, and live prediction/actuals pipelines have **zero** runtime or data dependency on the `20` broken audit URLs. Phase 7/8/9 CSVs are immutable (`check_immutable_history`), and external re-verification of those legacy pages is blocked; therefore **`ACCEPTED`** is justified (fixing the `12` / `8` split in [DEFECTS.md](../../DEFECTS.md) and syncing [README.md](../../README.md) without touching Phase 7/8/9 CSVs).

### Approved Part 2 Dispositions
- **`D-013` (`Medium`) -> `ACCEPTED`:** Immutable Phase 7 static audit limitation; active forward and promotion pipelines rely exclusively on hash-addressed immutable snapshots. Leave Phase 7/8/9 CSVs untouched, correct the `12` `MISMATCH_WRONG_ENTITY` / `8` `MISMATCH_404_SOURCE` split in [DEFECTS.md](../../DEFECTS.md), and sync [README.md](../../README.md) (`L50`).
- **`D-026` (`High`) -> `FIXED` (forward path only):** Live workflow staging (`9786127`) and live JSON committing (`1e19ca4`) are already proven; Phase 33 replaces the hardcoded `"Active (Mistral / Free Tier)"` label in [opi/report.py](../../opi/report.py) with dynamic configured provider/model reporting, isolates [tests/test_dashboard.py](../../tests/test_dashboard.py) from requiring a live `NOT FIXED` row in `DEFECTS.md`, strengthens [tests/test_research_agent.py](../../tests/test_research_agent.py) to validate real URLs in `data/research_runs/*.json`, and formally discloses the `14` pre-`9786127` `data/evidence/research/run_202611*` directories as an unrecoverable historical archive (untouched).
- **`D-096` (`High`) -> `PARTIAL` (awaiting live listing-day verification):** Implement all `6` code/manifest/doc fixes across [opi/actuals.py](../../opi/actuals.py), [README.md](../../README.md), and [docs/RUNBOOK.md](../../docs/RUNBOOK.md), verify via offline/mocked tests, and keep status `PARTIAL` ("code fixed, awaiting live verification") with explicit watch instructions in `phases/Phase 33/report.md`.
- **`D-143` (`Low`) -> `FIXED`:** Promote `_parse_date` to module scope and clean up `resolved_mask` / `"none"` handling in [scripts/preview_vs_forward.py](../../scripts/preview_vs_forward.py), guard `actual_gain_pct` NaN/None inside `fmt_signal` in [opi/stage_listing.py](../../opi/stage_listing.py), add complete unit tests, and mark `D-143` `FIXED`.
- **Registry Preservation:** `v4.3.0-202612` (`origin/main` commit `1b810ff`) remains untouched in [model/registry.json](../../model/registry.json) (and `model/challengers/` unchanged on this branch).
