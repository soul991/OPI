# Phase 27 Planning and Goals: Audit Remediation 1 (A02, A03, A06)

**Protocol:** Follows `PHASE_PROTOCOL.md` and user-approved Phase 27 specification.  
**Branch:** `phase-27-remediation-1`  
**Interpreter:** `/opt/anaconda3/bin/python`

## Objectives

1. **Part 1 — Verify Phase 26:** Confirm clean git tree, baseline pytest (`475 passed`) and `verify_all.py` (`96 pass, 1 warn, 0 fail`), audit all Phase 26 `FIXED` commits against git history, reopen `M-10` (`D-139`), record larger unresolved faults (`D-140`–`D-143`) as `OPEN`, fix wrong ledger citations/counts, and record `phases/Phase 27/prev_phase_check.md`.
2. **Part 2 — A03 (Immutable Evidence):** Replace in-place evidence/manifest writes in `opi/actuals.py` with `write_immutable`, `write_manifest_revision`, and `latest_manifest`; update all manifest/evidence readers (`scripts/forward_mae.py`, `scripts/promote_forward_rows.py`, `opi/discover.py`, `opi/stage_listing.py`, etc.) while keeping legacy evidence read-only (`legacy: true`).
3. **Part 3 — A02 (Strict Row Promotion):** Enforce `ALLOWED_VERIFICATION_STATUSES` and strict `validate_evidence(row)` in `scripts/promote_forward_rows.py`; remove `"verified"` free-text note, `official_opening_price`-without-evidence, and gain back-calculation bypasses; audit existing `data/ipo_master.csv` and promoted forward rows in `phases/Phase 27/promotion_audit.md` without editing or deleting master rows.
4. **Part 4 — A06 (Source-Keyed Evidence Cache):** Add `normalize_url`, immutable URL-hashed cache files + sidecar manifests in `opi/ingest.py`, explicit `offline_cache=True` policy (refetch by default), nested `evidence_manifests` in `scripts/score_ipo.py`, and manifest/URL-hash-safe lookups in `opi/discover.py`.
5. **Part 5 & 6 — Tests & Closeout:** Rewrite `tests/test_governance.py` to remove `"notes": "Verified"` and back-calculation dependencies, add comprehensive immutability, promotion-rejection, and source-cache tests, update `DEFECTS.md` with verified fixing commits, and publish `phases/Phase 27/report.md` + required phase closeout files.

## Out of Scope
- Do not remediate A01/A10 (`score_ipo.py` date/lookahead), A04, A05, A07, A08, A09 (beyond manifest reader support), A11, A12, A13, `H-21`, or `M-6`.
- Do not promote models or run `opi.retrain --execute`.
- Do not modify or delete existing rows in `data/ipo_master.csv` or rename/rewrite legacy files in `data/evidence/`.
