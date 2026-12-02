# Phase 33: Verification & Closeout Report

> Place at `phases/Phase 33/report.md`. Summarizes Phase 33 remediation execution, verification evidence, `v4.3.0-202612` invalidation status, Tier 2b live verification watch procedure, open-defect state, and pending owner decisions on `phase-33-remediation-6`.

---

## 1. Part 1 & Part 2 Verification Summary

| Workstream | Commit | Scope (`git show --stat`) | Observed Verification |
|---|---|---|---|
| **Part 1 — `D-171` (`D-142` Comma Prices)** | `bec2f2a` | `opi/actuals.py`, `tests/test_actuals_comma_prices.py` (`2 files, +451/-67`) | Covered by post-`86935ce` 11-file run (`226 passed`); regression nodeid `tests/test_actuals_comma_prices.py::test_rs_no_space_not_misclassified_as_csv_and_decimal_tokens`. |
| **Part 1 — `D-172` (`evaluate_shadow_promotions`)** | `6113553` | `opi/retrain.py`, `tests/test_model_integrity.py`, `tests/test_promotion.py`, `tests/test_retraining.py`, `tests/test_shadow_promotion_audit.py` (`5 files, +726/-62`) | 5-file shadow/promotion suite verified post-`86935ce`: **`76 passed` in 16.23s** (31 new tests in `tests/test_shadow_promotion_audit.py`). |
| **Part 2 — `D-143` (`M-29` NaN Guards)** | `e54bb4b` | `opi/stage_listing.py`, `scripts/preview_vs_forward.py`, `tests/test_part1_hardening.py`, `tests/test_stage_listing.py` (`4 files, +396/-55`) | Covered by 11-file suite (`226 passed`); regression nodeid `tests/test_stage_listing.py::test_listing_stage_nan_and_none_inputs`. |
| **Part 2 — `D-026` (LLM Status & Tests)** | `32a1516` | `opi/report.py`, `tests/test_dashboard.py`, `tests/test_research_agent.py` (`3 files, +412/-35`) | Covered by `test_dashboard.py` + `test_docs.py` + `test_reporting.py` (`36 passed in 4.97s`) and 11-file run (`226 passed`). |
| **Part 2 — `D-096` (Tier 2b Hardening)** | `ccf3552`, `7c09bef` | `opi/actuals.py`, `tests/test_actuals_job.py`, `tests/test_actuals_offline.py`, `tests/test_immutable_evidence.py` (`+1432/-218` and `+92/-5`) | Covered by 11-file run (`226 passed`); regression nodeids `test_tier2b_same_day_cutoff_blocked_before_1600_and_allowed_after` and `test_tier2b_probe_preserves_http_exception_and_arbitration_rejects_mismatched_groww`. |
| **Part 3 — Docs Reconciliation** | `86935ce` | `DEFECTS.md`, `README.md`, `docs/RUNBOOK.md` (`3 files, +30/-16`) | `test_dashboard.py` + `test_docs.py` + `test_reporting.py`: **`36 passed in 4.97s`**; `scripts/forward_mae.py`: **`n = 13`**, **`Cumulative MAE = 5.2962 pp`**; 11-file Part 1/2/integrity/docs pytest run: **`226 passed in 5.98s`**. |

All historical evidence (`data/evidence/**`), datasets (`data/*.csv`), and model artifacts (`model/registry.json`, `model/challengers/`, `model/promotions_log.csv`) remain completely untouched on `phase-33-remediation-6`.

---

## 2. Invalidation Notice: `origin/main` Commit `1b810ff` (`v4.3.0-202612`)

> [!WARNING]
> **Historical Challenger Comparison Metrics Invalidated (`v4.3.0-202612` / `1b810ff`)**: Do **not** use the December monthly retraining evaluation committed on `origin/main` (`1b810ff`, 2026-12-01) for model comparison or promotion decisions.

Per [shadow_promotion_audit.md](shadow_promotion_audit.md) Section 6 and [retrain_eval_findings.md](../Phase%2032/retrain_eval_findings.md):
- `origin/main` commit `1b810ffb5428f4f60d34367dc3763de24b79a098` (`2026-12-01`) executed pre-`D-156` `.github/workflows/monthly_retrain.yml` and pre-`784de2f` `scripts/retrain_challenger.py --no-rolling` directly on `main` (`+1` promoted row `Bombay Coated & Special Steels` into `744`-row `data/ipo_master.csv`, registered shadow model `v4.3.0-202612`, and wrote `docs/monthly_challenger_comparison.md`).
- That unfixed `--no-rolling` evaluation split leaked **`13` `data/ipo_holdout_test.csv` rows** into Challenger training/calibration (`2010-01-04..2025-10-01`) and **`136` of `149` (`91.3%`) `data/ipo_holdout_test.csv` rows** into the test split (`2025-10-01..2026-11-05`), while reusing Champion's `23.13%` conformal half-width.
- `v4.3.0-202612` stays untouched (on `origin/main` `1b810ff`, it was registered under the pre-fix shadow logic; on `phase-33-remediation-6`, [model/registry.json](../../model/registry.json) remains cleanly untouched with `active_champion = v4.0.0-champion`, `v4.1.0-202611` retired, `v4.2.0-202611` shadow). Its shadow metrics must **not** be used for any promotion decision, and `v4.3.0-202612` needs **re-evaluation under the fixed logic before it counts**.
- `opi/retrain.py::evaluate_shadow_promotions` now enforces `max(champ_end, cand_end)`, fails closed on missing `training_window` / `holdout_path`, and rejects missing/champion-fallback conformal half-widths (`D-172`, `6113553`).

---

## 3. Verbatim `opi.retrain` Dry-Run Output

Executed read-only (no `--execute` flag): `.venv311/bin/python -m opi.retrain`

```text
==============================================================================
  OPI AUTOMATED MONTHLY RETRAINING & PROMOTION RUNNER (DRY RUN)
==============================================================================
Dry run: --execute flag not provided. Running read-only shadow training & promotion audit...
  Candidate Version (preview): v4.3.0-202612
  SHA-256 Digest (ephemeral) : 09633cd7a47ee187ee604ac81b64eed286d3d1c1b6663dd3600cbb2a0c34123a
  Training Window            : 2010-01-04 to 2026-11-04 (594 rows)
  Conformal 80% Half-Width   : 17.0 (cal coverage 79.8%)
  Active Champion            : v4.0.0-champion (UNMODIFIED)
  Candidate: v4.2.0-202611 vs Champion: v4.0.0-champion
    Pairs: 0 | Decision: NOT_ENOUGH_PAIRS | Reason: Only 0 prospective paired predictions available (threshold >= 20)
Dry run complete: model/registry.json, model/challengers/, and model/promotions_log.csv were NOT modified.
```

---

## 4. Phase 33 Defect Disposition Summary

| Defect | Prior Status | Phase 33 Status | Disposition & Audit Disclosure |
|---|---|---|---|
| **D-013** | `PARTIAL` (`Medium`) | **`ACCEPTED`** | Reclassified `ACCEPTED` (`README.md` Section 5 synced): Phase 8 recheck ([prior_phase_recheck.csv](../Phase%208/prior_phase_recheck.csv), snapshots in `data/evidence/audit/`) actually showed **12** `MISMATCH_WRONG_ENTITY` and **8** `MISMATCH_404_SOURCE` (correcting earlier `10`/`10` prose). Zero-dependency check confirmed **0/20** sampled URLs, **0/55** Phase 7 audit URLs, and **0/12** wrong Chittorgarh IDs appear anywhere in datasets or active code (`opi/`, `scripts/`, `model/`, `app/`). Historical files stay immutable. |
| **D-026** | `NOT FIXED` (`High`) | **`FIXED`** | `daily.yml` runs live OpenRouter since `2026-11-21` and persists `data/research_runs/*.json` (`9786127`, `1e19ca4`). **Archive disclosure:** **14** pre-`9786127` `data/evidence/research/run_202611*` run directories (`run_20261102_*` through `run_20261126_*`) never had their ephemeral `.json` payloads committed before staging was enabled; that historical gap is unrecoverable and preserved untouched. `32a1516` replaced `opi/report.py`'s hardcoded Mistral banner with dynamic `get_llm_provider_status()` and removed synthetic `NOT FIXED` overrides in `tests/test_dashboard.py`. |
| **D-096** | `PARTIAL` (`High`) | **`PARTIAL`** | **Code fixed, awaiting live verification** (`ccf3552`, `7c09bef`, docs synced). Enforces `16:00 IST` cutoff, automated Groww/allowlisted discovery, strict company+date verification (including arbitration Groww pages), NSE/BSE exchange consistency, A02 parity, and failure/pending snapshot preservation. See Section 5 Watch Guide. |
| **D-143** | `OPEN` (`Low`) | **`FIXED`** | Closed `e54bb4b`: added NaN/`"none"`/non-finite guards in `opi/stage_listing.py` and `scripts/preview_vs_forward.py` plus dedicated unit coverage in `tests/test_stage_listing.py` and `tests/test_part1_hardening.py`. |
| **D-171** | — (New) | **`FIXED`** (`Medium`) | Closed `bec2f2a`: hardened `Rs.1,000` / `INR1,358.00` no-space currency CSV/table/prose parsing in `opi/actuals.py` + `tests/test_actuals_comma_prices.py`. |
| **D-172** | — (New) | **`FIXED`** (`High`) | Closed `6113553`: hardened `opi/retrain.py::evaluate_shadow_promotions` (`max` training-window cutoff, no `23.13` fallback, fail-closed missing `holdout_path`, date normalization) + 31 tests in `tests/test_shadow_promotion_audit.py`. |

---

## 5. Tier 2b (`D-096`) Live Verification Watch Guide

Before moving `D-096` from `PARTIAL` to `FIXED`, verify one genuine live listing outcome under Tier 2b (first candidate: **`Foodlink F&B Holdings (India)`**, scheduled **`2026-12-03`**, currently `FORWARD` / `Pending`):

1. **Schedule / Trigger Window:**
   - Automated `daily.yml` runs execute at **`06:17 UTC` (`11:47 IST`)** and **`14:17 UTC` (`19:47 IST`)**. Because `TIER2B_SAME_DAY_CUTOFF_IST = 16:00 IST`, on listing day (`2026-12-03`) the `11:47 IST` run must **not** trigger Tier 2b (`SKIPPED_MARKET_IN_PROGRESS`), while the `19:47 IST` run (or subsequent days) enables `execute_two_tier_outcome_chain()`.
   - To run manually after `16:00 IST`:
     ```bash
     .venv311/bin/python scripts/update_actuals.py --auto --company "Foodlink F&B Holdings (India)"
     ```
2. **Logs & Failure Diagnostics to Check:**
   - Confirm whether Tier 1 (`NSE`/`BSE`) succeeded or logged WAF/HTTP error (`tier1_error`), and whether Tier 2 triggered Tier 2b (`LISTING_DAY_BAR_MISSING`, `"returned empty"`, `"yfinance fetch error"`, or `"could not resolve nse/bse symbols"`).
   - If Tier 2b skips (`SKIPPED_TIER2B_UNAVAILABLE`, `SKIPPED_TIER2B_DISAGREE`, `SKIPPED_TIER2B_EXCHANGE_MISMATCH`) or ends in `PENDING_REVIEW`, inspect `tier2_reason`, `tier2b_reason`, logger warnings (`Tier 2b ... verification failed` / `blocked` / `probe failed`), and any saved pending manifest under `data/evidence/actuals/`.
3. **Manifest & Evidence Criteria Required to Close `D-096` as `FIXED`:**
   - When a live listing records via Tier 2b (`status == "RECORDED"`, `tier == "tier2b"`), confirm all **4** immutable files exist under `data/evidence/actuals/`:
     - `{listing_date}_{slug}_chittorgarh_tier2b.<sha16>.txt` and `{listing_date}_{slug}_chittorgarh_tier2b.manifest.<ts>.json`
     - `{listing_date}_{slug}_groww_tier2b.<sha16>.txt` and `{listing_date}_{slug}_groww_tier2b.manifest.<ts>.json`
   - Verify the primary `_chittorgarh_tier2b.manifest.<ts>.json` manifest contains `"verification_status": "VERIFIED_TIER2B_DUAL_SOURCE"`, `"outcome_source": "tier2b"`, `"exchange"` in `("NSE", "BSE")` (not `"UNKNOWN"` or mismatched), `"relative_difference_pct" <= 1.0`, non-empty `"snapshot_sha256"`, and passes `scripts/promote_forward_rows.py::validate_evidence()` plus `scripts/verify_all.py`.
   - Only after observing a verified live Tier 2b resolution (or live run proving the automated fallback path works cleanly without false positives), update `D-096` in [DEFECTS.md](../../DEFECTS.md) to `FIXED` citing the live manifest path.

---

## 6. Final Open-Defect Register State

Only **3** unresolved defects remain in [DEFECTS.md](../../DEFECTS.md) (`172` total entries):

| ID | Severity | Status | Summary |
|---|---|---|---|
| **D-096** | **High** | `PARTIAL` | Tier 2b automated dual non-Yahoo fallback code and docs complete (`ccf3552`, `7c09bef`, `86935ce`); awaiting live post-cutoff verification. |
| **D-152** | **High** | `OPEN` | Historical rows `0..730` in `data/ipo_master.csv` lack disk evidence manifests; 10 of 12 promoted rows (`731..742`) show `±0.01..0.03` INR drift vs `official_opening_price` (9 rows) or `Paras Healthcare Limited` (`738`) `720.03` vs `720.00` in `_chittorgarh_tier2b.json` whose manifest lacks `verification_status`/`snapshot_sha256`/`official_opening_price`. |
| **D-151** | **Medium** | `OPEN` | `HD Fire Protect Limited` (`2026-10-21`) manifest `snapshot_sha256` (`1995cac2f37d...`) differs from on-disk `.html` (`f15bd45e63b8...`) due to pre-commit CRLF-to-LF normalization in `1235a59` (preventive `.gitattributes` `-text binary` guard already landed in `e9041b7`). |

---

## 7. Decisions Owed by the Owner (`D-152` and `D-151`)

Both `D-152` and `D-151` were explicitly scoped outside automated Phase 33 code mutation because modifying historical rows or existing `data/evidence/` artifacts requires an explicit owner policy decision:

1. **Decision Needed for `D-152` (`High`, `OPEN`) — Choose One:**
   - **Option A (Accept Historical Rounding Drift + Errata Addendum for Row `738`):** Document `±0.01..0.03` INR rounding drift on historical promoted rows (`731..735, 737, 739, 740, 742`) and pre-manifest legacy rows (`0..730`) as an `ACCEPTED` legacy-pipeline limitation in `README.md`, and authorize either an append-only manifest erratum or `D-073` `outcome_corrections.csv` / schema note for `Paras Healthcare Limited` (`738`), unblocking future Phases without rewriting historical CSV rows.
   - **Option B (Authorized Data/Manifest Backfill Remediation):** Approve a dedicated, explicitly audited Phase to reconcile `data/ipo_master.csv` promoted rows against canonical manifest prices and backfill/amend `_chittorgarh_tier2b.json` with `snapshot_sha256`, `verification_status`, and `official_opening_price`.
2. **Decision Needed for `D-151` (`Medium`, `OPEN`) — Choose One:**
   - **Option A (Accept Historical CRLF Hash Artifact, Preferred):** Since `.gitattributes` `data/evidence/** -text binary` (`e9041b7`) already prevents recurrence and single-commit `1235a59` proves no post-commit tampering occurred, reclassify `D-151` as `ACCEPTED` with a one-line note in `README.md` Section 5 referencing `1235a59` and `e9041b7`.
   - **Option B (Authorized Historical Manifest Addendum):** Approve committing a signed addendum JSON / updating the historical `HD Fire Protect Limited` manifest to record both raw-CRLF (`1995cac2f37d...`) and stored-LF (`f15bd45e63b8...`) SHA-256 digests.
