# Phase 27: Building and Execution

**Branch:** `phase-27-remediation-1`  
**Python Interpreter:** `/opt/anaconda3/bin/python`

## Execution Log

1. **Pre-Step & Part 1 (`8603858` .. `ece02d1`):**
   - Branched `phase-27-remediation-1` from `1e19ca4`, moved `chatgpt_audit.md` to `docs/audits/chatgpt_audit_2026-11-30.md`, and committed (`8603858`).
   - Verified baseline suite (`/opt/anaconda3/bin/python -m pytest -q` -> `475 passed, 230 warnings in 49.24s`; `scripts/verify_all.py` -> `96 pass, 1 warn, 0 fail`).
   - Audited all 58 `FIXED` rows in `phases/Phase 26/report.md` against `git show` and `tests/`: reopened `M-10` (`D-139`), marked `H-21` `OPEN` (`D-140`), `M-6` `PARTIAL` (`D-141`), `M-18`/`M-29` `PARTIAL` (`D-142`/`D-143`), corrected 8 ledger citations, and reconciled Phase 26 summary counts (`53 FIXED, 24 PARTIAL, 1 OPEN, 1 REOPENED`).
   - Recorded `phases/Phase 27/prev_phase_check.md` (`772c547 phase27-gate-a`) and planning/preregistration (`ece02d1 phase27-preregistration`).
2. **Part 2 — A03 (`d81fe0d`):**
   - Added `write_immutable`, `write_manifest_revision`, and `latest_manifest` in `opi/actuals.py`, replaced all in-place writes in pending, Tier 2b, arbitration, and live Tier 1 paths, updated readers (`opi/log.py`, `scripts/forward_mae.py`, `opi/stage_listing.py`, `scripts/forward_report.py`), updated `tests/test_actuals_pending.py` and `tests/test_actuals_job.py`, and added `tests/test_immutable_evidence.py` (`12` tests).
3. **Test Isolation Fix (`7d70d56`):**
   - Fixed `tests/test_dashboard.py::isolated_dashboard` to patch `sys.modules[__name__]` `DASHBOARD_PATH` (`14 passed in 2.08s`).
4. **Part 3 — A02 (`1343928`):**
   - Added `ALLOWED_VERIFICATION_STATUSES` and strict `validate_evidence(row, root_dir=None)` in `scripts/promote_forward_rows.py`, removed note/column/back-calculation bypasses, generated `phases/Phase 27/promotion_audit.md` without altering `data/ipo_master.csv`, updated `tests/test_governance.py` and `tests/test_part3_retraining.py`, and added `tests/test_promotion_evidence.py` (`28` tests).
5. **Part 4 — A06 (`61e9cfe`):**
   - Added `normalize_url`, URL-hashed immutable cache + sidecar manifests, and `offline_cache=False` default refetch policy in `opi/ingest.py`; wired nested `evidence_manifests` and manifest-verified `agent_sources` in `scripts/score_ipo.py`; replaced slug-only globbing in `opi/discover.py::confirm_listing_date_from_overview`; updated `tests/test_discover.py` and added `tests/test_ingest_cache.py` (`7` tests).
6. **Part 6 — Ledger & Reports (`40513bb` + final closeout):**
   - Registered `D-144`..`D-147` in `DEFECTS.md` with verified `git show --stat` commit hashes (`d81fe0d`, `1343928`, `61e9cfe`, `7d70d56`).
   - Executed full `/opt/anaconda3/bin/python -m pytest -q` (`522 passed, 290 warnings in 54.94s`) and `/opt/anaconda3/bin/python scripts/verify_all.py`.
