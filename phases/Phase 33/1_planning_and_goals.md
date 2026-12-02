# Phase 33 Planning and Goals: Part 1 Hardening (`D-142` / `D-140`-Class) & Part 2 Defect Remediation (`D-013`, `D-026`, `D-096`, `D-143`)

**Branch:** `phase-33-remediation-6` (branched from `phase-32-remediation-5` at `9d38b63`; `origin/main` fetched at `9bb4e6d`, unmerged)  
**Part 1 Fix & Gate A:** `bec2f2a` (`opi/actuals.py` `D-142` hardening), `6113553` (`opi/retrain.py` shadow-promotion hardening), `28d9f52` (`phase33-gate-a`: [prev_phase_check.md](./prev_phase_check.md), [shadow_promotion_audit.md](./shadow_promotion_audit.md), [defect_notes.md](./defect_notes.md))  
**Authoritative Interpreter:** `.venv311/bin/python` (`Python 3.11.18`)

## Protected Boundaries (Hard Non-Edit Constraints)
- **Zero merges, pushes, tags, or PRs to `main`:** All Phase 33 work stays strictly on local branch `phase-33-remediation-6` and stops after Part 3 closeout for review.
- **Zero edits to protected datasets, evidence, models, and historical files:** Do NOT edit `data/`, pre-existing `data/evidence/` files (including the `14` pre-`9786127` `data/evidence/research/run_202611*` directories), [model/registry.json](../../model/registry.json), `model/challengers/`, [phases/Phase 13/preregistration_final_eval.md](../Phase%2013/preregistration_final_eval.md), [phases/Phase 30/open_defects.md](../Phase%2030/open_defects.md), or any Phase 7/8/9 CSVs (`phases/Phase 7/*.csv`, `phases/Phase 8/*.csv`, `phases/Phase 9/*.csv`).
- **Zero model promotions / retraining writes:** Never execute `opi.retrain --execute` or promote any model. `v4.3.0-202612` (`origin/main` commit `1b810ff`) stays untouched; `phases/Phase 33/report.md` must explicitly state that `v4.3.0-202612` was registered under pre-fix shadow logic and must not be used for promotion until re-evaluated under fixed logic.

---

## Goals

### 1. Part 1 (Completed at Gate A `28d9f52`)
- Verified `9d38b63` baseline (`740 passed`, `verify_all.py`: `111 pass, 1 warn, 0 fail`).
- Hardened `D-142` (`Rs.1,000`, space-KV, `Open:` colon, and same-sentence exchange attribution) in [opi/actuals.py](../../opi/actuals.py) (`bec2f2a`).
- Audited `opi/retrain.py` & `origin/main` `1b810ff` ([shadow_promotion_audit.md](./shadow_promotion_audit.md)) and hardened `evaluate_shadow_promotions` cutoffs, fail-closed holdout gate, and Challenger conformal half-width check (`6113553`, `786 passed` across full suite).
- Audited `D-013`, `D-026`, `D-096`, `D-143` (and `D-151`/`D-152` context) in [defect_notes.md](./defect_notes.md).

### 2. Part 2 (`D-013`, `D-026`, `D-096`, `D-143`)
1. **`D-013` (`Medium`: `PARTIAL` -> `ACCEPTED`):**
   - Retain all Phase 7/8/9 CSVs and `data/evidence/audit/` snapshots untouched (preserving `check_immutable_history`).
   - Update [DEFECTS.md](../../DEFECTS.md) status to `ACCEPTED` with zero-dependency rationale and corrected `12` `MISMATCH_WRONG_ENTITY` / `8` `MISMATCH_404_SOURCE` breakdown, and synchronize [README.md](../../README.md) (`L50`).
2. **`D-026` (`High`: `NOT FIXED` -> `FIXED`, forward path only):**
   - Replace the hardcoded `"Active (Mistral / Free Tier)"` status in [opi/report.py](../../opi/report.py) with dynamic provider/model status read from `OPI_LLM_PROVIDER` (default `openrouter`) and [config/research_models.json](../../config/research_models.json) (supporting `openrouter`, `gemini`, and `mock`).
   - Refactor [tests/test_dashboard.py](../../tests/test_dashboard.py) (`L53, L100–101`) to test `NOT FIXED` counting via isolated temporary fixtures so no test depends on live `DEFECTS.md` containing a `NOT FIXED` row.
   - Strengthen [tests/test_research_agent.py](../../tests/test_research_agent.py) (`test_live_run_log_has_provider_and_real_urls`) to assert real verified URLs (`source_url`) inside live `data/research_runs/*.json` artifacts.
   - Formally disclose the `14` pre-`9786127` `data/evidence/research/run_202611*` directories as an unrecoverable historical archive (untouched) and mark `D-026` `FIXED` (forward path only).
3. **`D-096` (`High`: `PARTIAL` -> `PARTIAL`, code fixed, awaiting live verification):**
   - Implement all `6` reliability/integrity fixes in [opi/actuals.py](../../opi/actuals.py):
     - **(a)** Define `TIER2B_SAME_DAY_CUTOFF_IST = time(16, 0)` and evaluate with injected `current_dt` (block same-day Tier 2b before `16:00` IST; allow at/after `16:00` IST — never relax `listing_date < today_ist` unconditionally).
     - **(b)** Expand automated Tier 2b URL discovery across normalized/shortened Groww slugs and allowlisted Chittorgarh/InvestorGain/BSE/NSE/Moneycontrol candidates strictly via [opi/net_guard.py](../../opi/net_guard.py) `guarded_get` against existing `ALLOWED_COLLECTOR_HOSTS` ONLY (`0` new hosts), accepting a candidate page ONLY when BOTH company name AND listing date match the expected row.
     - **(c)** Trigger Tier 2b on `yfinance` exceptions (`"yfinance fetch error: ..."`) in addition to `LISTING_DAY_BAR_MISSING` / `"returned empty"`; avoid aborting early on missing `overview_url` or `nse_symbol`/`bse_code` when Tier 2b can execute or record diagnostics; never discard `SKIPPED_TIER2B_UNAVAILABLE` or mismatch diagnostics; persist pending evidence snapshots.
     - **(d)** Write all Tier 2b snapshots/manifests strictly via `write_immutable` and `write_manifest_revision`, ensuring outputs pass [scripts/promote_forward_rows.py](../../scripts/promote_forward_rows.py) `validate_evidence` (A02 schema, `VERIFIED_TIER2B_DUAL_SOURCE` / `VERIFIED_TIER2_ARBITRATED`, zero bypasses) before marking verified/recorded.
     - **(e)** Route every HTTP request strictly through `opi/net_guard.py` using existing `ALLOWED_COLLECTOR_HOSTS` (`0` new hosts added).
     - **(f)** Forward `preferred_exchange`, `nse_symbol`, and `bse_code` into `parse_source_value_metadata` for Source B on all paths (success, disagreement, arbitration) and fail closed on explicit `NSE` vs `BSE` exchange mismatch (never auto-resolve, never degrade to `UNKNOWN`).
   - Update [README.md](../../README.md) (`Section 5`) and [docs/RUNBOOK.md](../../docs/RUNBOOK.md) (`Section 5`) to document `--auto` and Tier 2b; add targeted offline/mocked tests in [tests/test_actuals_job.py](../../tests/test_actuals_job.py); retain `D-096` as `PARTIAL` ("code fixed, awaiting live verification") and provide explicit live watch instructions in `phases/Phase 33/report.md`.
4. **`D-143` (`Low`: `OPEN` -> `FIXED`):**
   - Lift `_parse_date` to module level in [scripts/preview_vs_forward.py](../../scripts/preview_vs_forward.py), clean up `"none"`/`.strip()` date display handling, and include `pred_gain_pct_forward.notna()` in `resolved_mask`.
   - Guard `actual_gain_pct` for `NaN`/`None` inside `fmt_signal` in [opi/stage_listing.py](../../opi/stage_listing.py).
   - Add dedicated unit tests for `_parse_date`, `fmt_err`, `main()` date alignment/NaN handling, `format_listing_message`, and `run_listing_stage` in [tests/test_part1_hardening.py](../../tests/test_part1_hardening.py) and [tests/test_stage_listing.py](../../tests/test_stage_listing.py); mark `D-143` `FIXED`.

### 3. Part 3 (Closeout & Fresh-Clone Verification)
- Run full `.venv311/bin/python -m pytest -p no:cacheprovider -q` and `.venv311/bin/python scripts/verify_all.py`.
- Update [DEFECTS.md](../../DEFECTS.md) with verified final commit hashes and test nodeids.
- Verify a clean `/tmp` clone CI-equivalent Python 3.11 (`pip install --require-hashes -r requirements.lock`) check on the final commit.
- Author `phases/Phase 33/2_building_and_execution.md`, `phases/Phase 33/3_outcome_and_verdict.md` (with `generate_markdown_results_table()`), and `phases/Phase 33/report.md` (with final `.venv311/bin/python -m opi.retrain` dry-run output, defect table, remaining open-defect table `D-152`/`D-096`/`D-151`, Tier 2b live watch instructions, `v4.3.0-202612` pre-fix invalidation notice, and decisions owed `D-152`/`D-151`), then stop for review.
