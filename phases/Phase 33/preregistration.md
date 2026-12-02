# Phase 33 Preregistration: Acceptance Criteria and Non-Edit Boundaries

## Protected Boundaries & Non-Edit Guarantees
1. **Git / Branch Discipline:** Work remains exclusively on `phase-33-remediation-6` (never merged, pushed, tagged, or PR'd to `main`); stop after Part 3 closeout for review.
2. **Immutable Artifacts:** Zero edits to `data/`, pre-existing files in `data/evidence/` (including the `14` pre-`9786127` `data/evidence/research/run_202611*` directories), [model/registry.json](../../model/registry.json), `model/challengers/`, [phases/Phase 13/preregistration_final_eval.md](../Phase%2013/preregistration_final_eval.md), [phases/Phase 30/open_defects.md](../Phase%2030/open_defects.md), or any Phase 7/8/9 CSVs (`phases/Phase 7/*.csv`, `phases/Phase 8/*.csv`, `phases/Phase 9/*.csv`).
3. **No Promotion / Retraining Writes:** Zero `opi.retrain --execute` invocations and zero model promotions. `v4.3.0-202612` (`origin/main` `1b810ff`) stays untouched; `phases/Phase 33/report.md` must document that `v4.3.0-202612` was registered under pre-fix shadow logic and must not be used for promotion until re-evaluated under fixed logic.
4. **Network & Host Allowlist:** Zero new hosts may be added to `ALLOWED_COLLECTOR_HOSTS` or `OFFICIAL_EXCHANGE_HOSTS` in [opi/net_guard.py](../../opi/net_guard.py); all HTTP fetches in [opi/actuals.py](../../opi/actuals.py) must route strictly through `opi.net_guard.guarded_get`.

---

## Acceptance Criteria

### 1. Part 1 (`D-142` & Shadow-Promotion Hardening — Landed in `bec2f2a`, `6113553`, `28d9f52`)
- `bec2f2a`: [opi/actuals.py](../../opi/actuals.py) parses `Rs.1,000`, `Rs. 1,35,800.50`, dated space-KV, `Open:` colon KV, and same-sentence exchange attribution with `0` diffs across existing `data/evidence/actuals/` snapshots (`41` passing tests in `tests/test_actuals_comma_prices.py`).
- `6113553`: [opi/retrain.py](../../opi/retrain.py) enforces `max(champ_train_end, cand_train_end)`, fail-closed missing holdout `FileNotFoundError`, fail-closed Challenger conformal coverage without `23.13` fallback, and normalized IST date parsing with `0` lowered thresholds (`31` passing tests in `tests/test_shadow_promotion_audit.py`).

### 2. `D-013` (`PARTIAL` -> `ACCEPTED`)
- [defect_notes.md](./defect_notes.md) records the empirical `0`-hit proof across `data/ipo_master.csv`, `data/ipo_holdout_test.csv`, `data/gmp_sourced.csv`, `data/excluded_rows.csv`, `predictions/prediction_log.csv`, and active code (`opi/`, `scripts/`, `model/`, `app/`).
- [DEFECTS.md](../../DEFECTS.md) updates `D-013` status from `PARTIAL` to `ACCEPTED` with accurate `12` `MISMATCH_WRONG_ENTITY` / `8` `MISMATCH_404_SOURCE` counts; [README.md](../../README.md) (`L50`) is synchronized; all Phase 7/8/9 CSVs remain byte-identical.

### 3. `D-026` (`NOT FIXED` -> `FIXED`, Forward Path Only)
- [opi/report.py](../../opi/report.py) dynamically derives `autopilot["openrouter_status"]` and the `"LLM Provider (Research)"` card subtitle from `OPI_LLM_PROVIDER` (default `openrouter`) and [config/research_models.json](../../config/research_models.json) (handling `openrouter`, `gemini`, and `mock`), with zero hardcoded `"Mistral"` strings.
- [tests/test_dashboard.py](../../tests/test_dashboard.py) uses isolated temporary `DEFECTS.md` fixtures to verify `NOT FIXED` counting, removing any requirement that live [DEFECTS.md](../../DEFECTS.md) retain a `NOT FIXED` entry.
- [tests/test_research_agent.py](../../tests/test_research_agent.py) (`test_live_run_log_has_provider_and_real_urls`) validates non-mock provider and real `source_url` entries inside live `data/research_runs/*.json` records (`14` pre-`9786127` `data/evidence/research/run_202611*` directories disclosed as unrecoverable archive without modifying them).
- [DEFECTS.md](../../DEFECTS.md) marks `D-026` `FIXED` (forward path only) citing verified test(s).

### 4. `D-096` (Tier 2b Hardening — Remains `PARTIAL` Awaiting Live Verification)
- **Red-before-Green TDD:** Failing unit tests added first in [tests/test_actuals_job.py](../../tests/test_actuals_job.py) (with `0` live network calls) for each fix `(a)`–`(f)` before editing [opi/actuals.py](../../opi/actuals.py), then observed passing:
  - **(a) Same-Day Cutoff:** `TIER2B_SAME_DAY_CUTOFF_IST = time(16, 0)` evaluated against injected `current_dt`; same-day Tier 2b is blocked before `16:00` IST and permitted at/after `16:00` IST (never unconditionally relaxing `listing_date < today_ist`).
  - **(b) Slug Guessing & Dual Match:** Tier 2b searches normalized/shortened Groww slugs and allowlisted candidates via `opi.net_guard.guarded_get` strictly on existing `ALLOWED_COLLECTOR_HOSTS` (`0` new hosts), accepting a candidate page ONLY when BOTH company name AND listing date match the expected prediction row.
  - **(c) Exception Fallback & Diagnostics:** `yfinance` exceptions (`"yfinance fetch error: ..."`) as well as `LISTING_DAY_BAR_MISSING` and `"returned empty"` trigger Tier 2b; missing `overview_url` or `nse_symbol`/`bse_code` does not abort early before Tier 2b fallback/diagnostic recording; `SKIPPED_TIER2B_UNAVAILABLE` and mismatch diagnostics are preserved (never overwritten by Tier 2 error) and pending evidence snapshots are persisted.
  - **(d) Immutable Evidence & A02 Parity:** All Tier 2b snapshots and manifests write exclusively via `write_immutable` / `write_manifest_revision` and satisfy [scripts/promote_forward_rows.py](../../scripts/promote_forward_rows.py) `validate_evidence` (A02 schema, `VERIFIED_TIER2B_DUAL_SOURCE` / `VERIFIED_TIER2_ARBITRATED`, zero bypasses) before marking verified/recorded.
  - **(e) Allowlist Confinement:** Zero unguarded HTTP calls and zero additions to `ALLOWED_COLLECTOR_HOSTS` or `OFFICIAL_EXCHANGE_HOSTS`.
  - **(f) Source B Exchange Consistency:** `preferred_exchange`, `nse_symbol`, and `bse_code` are passed to `parse_source_value_metadata` for Source B across success, disagreement, and arbitration paths; explicit `NSE` vs `BSE` mismatch fails closed (rejected cleanly; never auto-resolved or silently collapsed to `UNKNOWN`).
- [README.md](../../README.md) (`Section 5`) and [docs/RUNBOOK.md](../../docs/RUNBOOK.md) (`Section 5`) document `--auto` and Tier 2b behavior accurately; `D-096` remains `PARTIAL` ("code fixed, awaiting live verification") in [DEFECTS.md](../../DEFECTS.md) with live verification watch instructions in `phases/Phase 33/report.md`.

### 5. `D-143` (`M-29`, `OPEN` -> `FIXED`)
- [scripts/preview_vs_forward.py](../../scripts/preview_vs_forward.py) exposes `_parse_date` at module level, normalizes `"none"`/whitespace on display dates, and checks `pred_gain_pct_forward.notna()` in `resolved_mask`.
- [opi/stage_listing.py](../../opi/stage_listing.py) guards `actual_gain_pct` for `NaN`/`None` inside `fmt_signal` so direct formatting never prints `Error: nan pp`.
- Unit tests in [tests/test_part1_hardening.py](../../tests/test_part1_hardening.py) and [tests/test_stage_listing.py](../../tests/test_stage_listing.py) cover `_parse_date`, `fmt_err`, `main()` date-alignment/NaN behavior, `format_listing_message` NaN/`"nan"`/`None` handling, and `run_listing_stage` NaN/`"nan"` inputs; `D-143` marked `FIXED` in [DEFECTS.md](../../DEFECTS.md).

### 6. Final Verification & Closeout Deliverables
- Full `.venv311/bin/python -m pytest -p no:cacheprovider -q` and `.venv311/bin/python scripts/verify_all.py` pass (`0` failures, `0` skipped), plus a clean `/tmp` clone Python 3.11 CI check (`pip install --require-hashes -r requirements.lock`) on the final commit.
- `phases/Phase 33/2_building_and_execution.md`, `phases/Phase 33/3_outcome_and_verdict.md` (using `generate_markdown_results_table()`), and `phases/Phase 33/report.md` (with final `.venv311/bin/python -m opi.retrain` dry-run output, full defect status table, open-defect table `D-152`/`D-096`/`D-151`, Tier 2b live watch instructions, `v4.3.0-202612` pre-fix invalidation notice, and decisions owed `D-152`/`D-151`) pass relative-link and repository hygiene checks (`scripts/verify_all.py::check_hygiene` clean).
