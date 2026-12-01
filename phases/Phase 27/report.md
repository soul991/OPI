# Phase 27 Report: Audit Remediation 1 (`A02`, `A03`, `A06`)

**Branch:** `phase-27-remediation-1` (branched from `1e19ca4`)  
**Interpreter:** `/opt/anaconda3/bin/python` (conda base)  
**Commits:** `8603858` (audit doc), `c31a6b9`..`31bf551` (Part 1 fixes), `772c547` (`phase27-gate-a`), `ece02d1` (`phase27-preregistration`), `d81fe0d` (`A03`), `7d70d56` (`test_dashboard` isolation fix), `1343928` (`A02`), `61e9cfe` (`A06`), `40513bb` (`DEFECTS.md` & `promotion_audit.md`).

---

## 1. Part 1 Results (Phase 26 Verification)

Full details are recorded in `phases/Phase 27/prev_phase_check.md`.

1. **Git cleanliness:** Initial `git status` on `codex/audit` (`1e19ca4`) flagged untracked `chatgpt_audit.md`. Created `phase-27-remediation-1`, moved the file to `docs/audits/chatgpt_audit_2026-11-30.md`, and committed it alone (`8603858`). No Antigravity report file existed in the repo. `git status` was clean thereafter.
2. **Baseline test & verification runs:**
   - `/opt/anaconda3/bin/python -m pytest -q`: **`475 passed, 230 warnings in 49.24s`** (`0` failed, `0` errors).
   - `/opt/anaconda3/bin/python scripts/verify_all.py`: **`SUMMARY: 96 pass, 1 warn, 0 fail`** (including fresh-clone pytest `475 passed, 230 warnings in 50.31s`).
   - **Cause of the 1 WARN:** `[WARN] gmp_sourced.csv has rows  0 rows (vacuous pass rejected; historical backfill reverted)` — `data/gmp_sourced.csv` has only the CSV header because the unverified Phase 7 77-row GMP backfill was reverted under `D-001`.
3. **Verification of all Phase 26 `FIXED` entries:** All 58 rows originally marked `FIXED` in `phases/Phase 26/report.md` were inspected via `git show` and `tests/`:
   - **45** matched both cited commit and regression test.
   - **13 items + summary accounting had mismatches**, addressed one commit per fault prior to `phase27-gate-a`:
     - `M-10` reopened (`c31a6b9`) in `phases/Phase 26/report.md` and `DEFECTS.md` (`D-139`, `REOPENED`: `"reopened by audit A01/A10, fixed in a later remediation phase"`).
     - `H-21` marked `OPEN` (`4d73cb7`, `D-140` `OPEN`); `M-6` marked `PARTIAL` (`0d064e7`, `D-141` `OPEN`); `M-18` and `M-29` demoted to `PARTIAL` (`f68f9a4` / `D-142` `OPEN`, `c18e74b` / `D-143` `OPEN`).
     - Citations fixed for `H-3` (`94cca53`), `H-4` (`aaf1e56`), `H-5` (`c863cd9`), `H-6` (`cd0fdb1`), `H-7` (`2bf7fea`), `H-13` (`0570efe`), `M-20` (`ba5301a`), and `M-31` (`7cc6321`).
     - Summary ledger counts reconciled (`31bf551`) across `phases/Phase 26/report.md`, `2_building_and_execution.md`, and `3_outcome_and_verdict.md` to **53 FIXED, 24 PARTIAL, 1 OPEN, 1 REOPENED** (79 total).
4. **Additional test-suite fault uncovered during Phase 27 (`D-147`):** After adding `D-140..D-143` (`OPEN`), `tests/test_dashboard.py` failed 3 tests (`3 vs 7`) because `isolated_dashboard` patched `"tests.test_dashboard.DASHBOARD_PATH"` rather than `sys.modules[__name__]` (namespace package under pytest without `tests/__init__.py`), causing tests to read stale committed `dashboard/index.html` instead of `tmp_path`. Fixed in `7d70d56`.

---

## 2. Changes Per Finding

### `A03` — Immutable Evidence & Manifest Revisions (`d81fe0d`, `D-144`)
- **`opi/actuals.py`:**
  - Added `write_immutable(dir, stem, ext, data: bytes) -> Path` (`L410-426`) writing exclusively (`"xb"`) to `{stem}.{sha256[:16]}{ext}`, returning the existing path as a no-op if hashes match and raising `ActualsEvidenceError` on mismatch.
  - Added `latest_manifest(dir, stem) -> Optional[dict]` (`L457-546`) resolving newest revisioned `{stem}.manifest.<ts>.json` (`legacy: False`) by directory listing (no mutable pointer file), falling back read-only to legacy `.manifest.json` / `.json` and suffixed legacy manifests (`legacy: True`), enforcing `_` stem boundary and excluding `tier2b_independent_second_source` when primary manifests exist.
  - Added `write_manifest_revision(dir, stem, manifest: dict) -> Path` (`L549-590`) creating `{stem}.manifest.{YYYYMMDDTHHMMSSffffffZ}.json` exclusively (`"xb"` with microsecond bump on collision) with `supersedes`, `snapshot_file`, `snapshot_sha256`, and `written_at`.
  - Replaced all in-place writes in `persist_pending_actuals_evidence` (`L593-703`, docstring updated), `record_actual_from_tier2b` (`L1543-1643`), `record_actual_from_tier2_arbitrated` (`L1880-1963`), and `execute_two_tier_outcome_chain` Tier 1 live `_official_tier1` (`L2050-2056`); also converted `record_actual_from_exchange` (`L832-882`) and `record_actual_from_tier2` (`L1281-1340`) to exclusive `"xb"` opens. Zero `write_bytes` / `write_text` calls remain in `opi/actuals.py`.
- **Readers updated:** `opi/log.py` (`update_actual_outcome`, `L354-388`), `scripts/forward_mae.py` (`L45-79`, removing the `"tier2b"` filename skip), `opi/stage_listing.py` (`L258-281`), and `scripts/forward_report.py` (`L237-257`). Legacy files on disk were never renamed or modified.

### `A02` — Strict Promotion Validation (`1343928`, `D-145`)
- **`scripts/promote_forward_rows.py`:**
  - Defined `ALLOWED_VERIFICATION_STATUSES = frozenset({"VERIFIED_IN_SNAPSHOT", "VERIFIED_TIER2_CROSS_CHECKED", "VERIFIED_TIER2B_DUAL_SOURCE", "VERIFIED_TIER2_ARBITRATED"})` (`L48-53`), derived from the exact statuses `opi/actuals.py` emits (`L869`, `L1327`, `L1617`, `L1940`).
  - Implemented `validate_evidence(row, root_dir=None) -> (bool, str)` (`L248-250`, backed by `_resolve_and_validate_manifest` at `L159-245`): checks `latest_manifest` presence (honoring corrected `evidence_path` stem via `effective_outcome`), allowed `verification_status`, company slug match, `listing_date[:10]` match, non-empty stored `snapshot_sha256`, snapshot existence/containment inside `actuals_dir`, recomputed SHA-256 equality, and positive finite `official_opening_price`. Legacy manifests (`legacy=True`) pass only if all checks hold.
  - Deleted `has_verified_note` free-text note bypass (`"not verified"` previously passed), `row.get("official_opening_price")`-without-evidence bypass, `f.get("listing_price")` fallback, and `issue_price * (1 + gain / 100)` back-calculation.
  - Dry-run prints every rejected row with its rejection reason; `--apply` promotes only validated rows using manifest `official_opening_price` directly.

### `A06` — Source-Keyed Evidence Cache (`61e9cfe`, `D-146`)
- **`opi/ingest.py`:**
  - Added `PARSER_VERSION = "1.0"` and `normalize_url(url)` (`L343-356`: lowercase scheme & netloc, drop fragment, sort query parameters, strip trailing path slash).
  - Updated `fetch_and_save_evidence` (`L481-527`), `fetch_and_save_evidence_with_manifest` (`L530-551`), `_retrieve_html_with_manifest`, and `ingest_ipo_data` (`offline_cache=False` default): writes `{listing_date}_{slug}_{url_hash12}.{contenthash16}.html` via `write_immutable` and sidecar manifests via `write_manifest_revision` recording `requested_url`, `normalized_url`, `final_url`, `accessed_at`, `content_sha256`, and `parser_version`. Default behavior always refetches; `offline_cache=True` reuses cached HTML only when `latest_manifest` exists, normalized `requested_url` matches, snapshot matches `{stem}.*.html`, and SHA-256 matches.
- **`scripts/score_ipo.py`:**
  - Records nested `features["evidence_manifests"]` (`overview`, `subscription`, and `gmp` omitted when no GMP page was fetched; `L274-275`) and resolves `agent_sources` (`L195-213`) through `resolve_verified_cached_snapshot` (legacy fallback only when no manifest exists).
- **`opi/discover.py`:**
  - Updated `confirm_listing_date_from_overview` (`L174-230`) to resolve via `*_{url_hash12}` manifests (`latest_manifest`) + normalized URL + SHA-256 verification and `{date}_{slug}_{url_hash12}.*.html` lookup, eliminating slug-only globbing.

---

## 3. Rewritten and Added Tests

### Rewritten / Updated Existing Tests
- `tests/test_actuals_pending.py` (`L109-114`, `L212-217`, `L253-258`): updated from hardcoded mutable `.manifest.json` path to `latest_manifest`.
- `tests/test_actuals_job.py` (`L391-405`): updated `test_tier2b_dual_source_agreement_recorded` from hardcoded unhashed `_tier2b.{txt,json}` paths to `latest_manifest` and `snapshot_file`.
- `tests/test_governance.py` (`L72-147`): rewrote `test_promote_forward_rows_preserves_zero_fresh_issue_pct` to build real `write_immutable` + `write_manifest_revision` evidence with `official_opening_price` (no `"notes": "Verified"` or gain back-calculation).
- `tests/test_part3_retraining.py` (`L197-268`): updated `test_promote_forward_rows_uses_manifest_listing_price_without_drift` legacy fixture to include valid `snapshot_sha256`.
- `tests/test_discover.py` (`L190-241`): updated `test_confirm_listing_date_prefers_html_over_filename_prefix` to create manifest + `{date}_{slug}_{url_hash12}.{sha16}.html` via `write_immutable` + `write_manifest_revision`.
- `tests/test_dashboard.py` (`L4-23`): fixed `isolated_dashboard` to patch `sys.modules[__name__]` `DASHBOARD_PATH`.

### New Test Suites Added
- `tests/test_immutable_evidence.py` (`12` tests): `write_immutable`, `write_manifest_revision` + `latest_manifest` chains, microsecond collision bump, legacy fallback (`legacy=True`), stem boundaries, changed-byte non-overwrite across pending/Tier 2b/arbitration/Tier 1 live, and reader compatibility.
- `tests/test_promotion_evidence.py` (`28` tests): `ALLOWED_VERIFICATION_STATUSES`, 1-arg `validate_evidence`, rejections for bad status, slug mismatch, listing date mismatch, missing/empty/escaping snapshot, SHA-256 mismatch, `"not verified"` / `"Verified"` note bypasses, missing/invalid `official_opening_price`, Paras-style legacy missing status/hash, valid legacy acceptance, and dry-run/apply behavior.
- `tests/test_ingest_cache.py` (`7` tests): `normalize_url`, URL-distinct cache entries, `offline_cache=False` refetch, `offline_cache=True` verified reuse and tamper/URL rejection, nested `evidence_manifests` in `score_ipo.py` (with/without GMP), and `confirm_listing_date_from_overview` manifest resolution.

---

## 4. `promotion_audit.md` Summary

Full row-by-row audit in `phases/Phase 27/promotion_audit.md` (zero edits to `data/ipo_master.csv` or `data/promotions.csv`):

- **`data/ipo_master.csv` historical rows (`0..730`, 731 rows):** `0` pass / `731` fail (`Missing verified evidence snapshot and manifest on disk`; predate prospective actuals manifests).
- **`data/ipo_master.csv` promoted forward rows (`731..742`, 12 rows) & `data/promotions.csv` (12 rows):** **`10` pass / `2` fail**:
  - **Row `731` — `HD Fire Protect Limited` (`2026-10-21`):** **FAIL** (`Snapshot SHA-256 mismatch`: manifest expects `1995cac2f37d...`, disk `.html` is `f15bd45e63b8...`; master `listing_price` `334.39` vs manifest `334.4`).
  - **Row `738` — `Paras Healthcare Limited` (`2026-10-28`):** **FAIL** (`Invalid or missing verification_status in manifest: None` on corrected `_chittorgarh_tier2b.json`, also missing `snapshot_sha256`, `snapshot_file`/`snapshot_path`, and `official_opening_price`; master `720.03` vs corrected `720.0`).
  - **Back-calculation drift:** `9` of `12` rows with manifest `official_opening_price` (`10` of `12` including Paras vs `720.0`) show pre-`D-129` back-calculation `listing_price` drift (`-0.03` to `+0.02`); all 12 historical `data/promotions.csv` entries store feature `source_urls` rather than actuals manifest paths.
- **`predictions/prediction_log.csv` `FORWARD` rows (`14` rows):** `12` already in master, `1` newly eligible under strict validation (`Bombay Coated & Special Steels`, `2026-11-05`, `VERIFIED_TIER2_CROSS_CHECKED`, `official_opening_price=91.0`, SHA-256 verified), `1` pending (`Foodlink F&B Holdings (India)`, `2026-12-03`).

---

## 5. Open Items & Remaining Scope

- **Open / Partial / Reopened in `DEFECTS.md` (8):** `D-013` (`PARTIAL`), `D-026` (`NOT FIXED`), `D-096` (`PARTIAL`), `D-139` (`REOPENED` — `M-10` / `A01`+`A10`), `D-140` (`OPEN` — `H-21`), `D-141` (`OPEN` — `M-6` / `A11`), `D-142` (`OPEN` — `M-18` test gap), `D-143` (`OPEN` — `M-29` test gap).
- **Remaining ChatGPT audit findings (deferred from Phase 27 by scope):** `A01`, `A04` (`C-11 PARTIAL`), `A05`, `A07`, `A08`, `A09` (`forward_mae.py` reader fixed here; `stage_listing.py` / `forward_report.py` updated here too), `A10`, `A11` (`D-141`), `A12`, `A13`.
- **Note on `dashboard/index.html`:** Per Phase 27 scope boundaries ("Do not change anything outside the scope below"), committed `dashboard/index.html` was not regenerated (its Open/Partial card still reflects pre-Phase-27 count `3` until the next `daily.yml` dashboard update; `tests/test_dashboard.py` now validates freshly rendered HTML in `tmp_path`).
