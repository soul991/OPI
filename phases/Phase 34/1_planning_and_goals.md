# Phase 34 Planning and Goals: `origin/main` Integration, Brittle Test Isolation, and `D-151` / `D-152` Evidence & Master Reconciliation

**Branch:** `phase-34-integration` (branched from `phase-33-remediation-6` at `59e3015`; `origin/main` at `9bb4e6d`, unmerged prior to Part 2)  
**Part 1 Fix & Gate A:** `ed9ea21` (`DEFECTS.md:32` `D-026` prose fix), `63e6a0e` (`phase34-gate-a`: [prev_phase_check.md](./prev_phase_check.md))  
**Authoritative Interpreter:** `.venv311/bin/python` (`Python 3.11.18`)

## Protected Boundaries (Hard Non-Edit Constraints)
- **Zero pushes, tags, PRs, or direct edits to `main`:** All Phase 34 work stays strictly on local branch `phase-34-integration` and stops after Part 8 closeout for review.
- **Directory confinement:** Phase artifacts stay strictly under `phases/Phase 34/` (never create a `Phase 33b`-style directory).
- **Zero edits to protected datasets, legacy evidence, models, and historical files:** Never promote models, execute `opi.retrain --execute`, retrain models, or edit [model/registry.json](../../model/registry.json) (except receiving `origin/main` unchanged in the Part 2 fast-forward/merge commit), `model/challengers/`, [data/ipo_holdout_test.csv](../../data/ipo_holdout_test.csv), [predictions/prediction_log.csv](../../predictions/prediction_log.csv), [predictions/outcome_corrections.csv](../../predictions/outcome_corrections.csv), existing evidence snapshots or legacy manifests (only one new manifest revision written via `write_manifest_revision` in Part 4), [phases/Phase 13/preregistration_final_eval.md](../Phase%2013/preregistration_final_eval.md), or any file under `phases/Phase 1`..`Phase 33` (including `phases/Phase 27`..`Phase 33`).
- **`data/ipo_master.csv` write gate:** [data/ipo_master.csv](../../data/ipo_master.csv) may be modified ONLY in Part 5, ONLY via `scripts/apply_master_price_corrections.py --apply`, and ONLY after the Part 2 `origin/main` merge (`744` rows; Part 2 merge brings in `origin/main`'s `744`-row state untouched with `0` manual edits).
- **Zero threshold or evaluation-script relaxation:** [scripts/retrain_challenger.py](../../scripts/retrain_challenger.py), [opi/retrain.py](../../opi/retrain.py), [scripts/forward_mae.py](../../scripts/forward_mae.py), and all evaluation thresholds remain untouched.

---

## Goals

### 1. Part 1 (Completed at Gate A `63e6a0e`)
- Verified `59e3015` baseline (`812 passed, 44 warnings in 58.91s`; `scripts/verify_all.py`: `113 pass, 1 warn, 0 fail` in `116.55s`; `--no-tests`: `111 pass, 1 warn, 0 fail` in `1.21s`), audited `D-013`/`D-026`/`D-096`/`D-143`/`D-171`/`D-172` and `phases/Phase 33/` links (`191/191`), and inventoried all `7` valid off-branch commits and `6` unreachable/rebased commits in [prev_phase_check.md](./prev_phase_check.md).
- Fixed `DEFECTS.md:32` (`D-026` `tests/test_dashboard.py` prose inversion) in commit `ed9ea21` before committing `phase34-gate-a` (`63e6a0e`).

### 2. Part 2 (`origin/main` Merge & Clean-Merge Verification)
- Run `git fetch` and `git merge --no-ff origin/main` with `0` manual conflict resolution (abort and report immediately if any conflict occurs).
- Confirm merged `data/ipo_master.csv` contains **`744` rows** (stop and report if different), confirm `Bombay Coated & Special Steels` is the final row (`index 743`), and confirm `model/registry.json` matches `origin/main` unchanged.
- Run `.venv311/bin/python -m pytest -p no:cacheprovider -q` and record the exact failing test nodeids (`8` expected).

### 3. Part 3 (Brittle Test Isolation & Daily-Append Immunity)
- Rewrite the `8` brittle tests (`6` in [tests/test_challenger_evaluation.py](../../tests/test_challenger_evaluation.py), `2` in [tests/test_retraining.py](../../tests/test_retraining.py)) using isolated `tmp_path` synthetic fixtures while preserving full assertion intent.
- Anchor `test_sector_catchall_share_reported` in [tests/test_data_integrity.py](../../tests/test_data_integrity.py) to the fixed pre-forward cohort (`listing_date <= "2026-10-15"`, retaining the `18.0-19.5` share band).
- Update [tests/test_forward_mae.py](../../tests/test_forward_mae.py) (including `L102` and CLI parity checks, without editing [scripts/forward_mae.py](../../scripts/forward_mae.py)) to assert `n == 13` and `MAE == 5.2962 pp` on the first `13` resolved forward rows chronologically plus `n >= 13` on the full log.
- Grep ALL of `tests/` for any other test reading `data/ipo_master.csv`, `predictions/prediction_log.csv`, or `predictions/outcome_corrections.csv` and asserting exact row counts, shares, or dates, fixing any that would break on daily appends in the same single commit (`scripts/retrain_challenger.py`, `opi/retrain.py`, `scripts/forward_mae.py`, and thresholds untouched).

### 4. Part 4 (`D-151` — `HD Fire Protect Limited` Manifest Revision)
- Verify raw disk LF SHA-256 (`f15bd45e63b8dfdb36c294b311a8111a7d62c2e96c32a89a3bf77416fc183188`) and CRLF-converted SHA-256 (`1995cac2f37d239f67aa80fb6bccf25a13d6aa6511ec2f9f7f50cbf6015b459e`) of `data/evidence/actuals/2026-10-21_hd-fire-protect-limited_1995cac2f37d.html`.
- Write one manifest revision via [opi/actuals.py](../../opi/actuals.py) `write_manifest_revision` keeping `verification_status="VERIFIED_IN_SNAPSHOT"` (in `ALLOWED_VERIFICATION_STATUSES`), adding `supersedes`, `snapshot_file`, `snapshot_sha256` (LF), `original_recorded_sha256` (CRLF), `reason: "line-ending normalization at commit time; CRLF->LF round trip reproduces the original recorded hash"`, and `written_at`, while leaving the `.html` snapshot and legacy `_1995cac2f37d.json` manifest untouched.
- Confirm [.gitattributes](../../.gitattributes) binary rule and [scripts/promote_forward_rows.py](../../scripts/promote_forward_rows.py) `validate_evidence` pass on `HD Fire Protect Limited`; add synthetic LF/CRLF round-trip and post-revision `validate_evidence` regression tests; mark `D-151` `FIXED`.

### 5. Part 5 (`D-152` — `data/ipo_master.csv` Rows `731+` Price Corrections)
- Leave rows `0..730` untouched (`ACCEPTED (legacy)`).
- Author `scripts/apply_master_price_corrections.py` (dry-run default; `--apply` writes): key rows strictly by `(company, listing_date)`, enforce `validate_evidence` excluding `("Paras Healthcare Limited", "2026-10-28")` (`738`), normalize manifest opening prices via `Decimal(str(val)).quantize(Decimal("0.01"))` only when `abs(unrounded - rounded) <= 0.005`, apply when `0 < abs(diff) <= 0.50`, recompute `listing_gain_pct` and `label_good` via the project formula and reject any row if `label_good` flips or `|gain_diff| > 0.05 pp`, and append applied records to `data/master_corrections.csv`.
- Record dry-run in `phases/Phase 34/price_correction_dry_run.md` (`9` rows `731..735, 737, 739, 740, 742` corrected, `736, 741, 743` untouched, `738` `Paras Healthcare Limited` excluded — stop before `--apply` if different).
- Execute `--apply` once, confirm `data/ipo_holdout_test.csv` unchanged, document `predictions/prediction_log.csv` vs `data/ipo_master.csv` differences without modifying `predictions/prediction_log.csv` or `predictions/outcome_corrections.csv`, write full synthetic `tmp_path` unit tests, update only tests asserting old prices on corrected rows, and mark `D-152` `FIXED` on verified rows + `ACCEPTED (legacy)` for `0..730` and `Paras` (`738`).

### 6. Part 6 (`docs/data_provenance.md` & Provenance Ratchet)
- Author `docs/data_provenance.md` and link it from [README.md](../../README.md).
- Add a provenance ratchet test failing on any `data/ipo_master.csv` row `731+` failing `validate_evidence` except `("Paras Healthcare Limited", "2026-10-28")` (safe as master grows).

### 7. Parts 7–8 (Closeout, Register Audit & Final Verification)
- Author `phases/Phase 34/PR_DESCRIPTION.md` and `phases/Phase 34/merge_checklist.md`.
- Hash-check every commit cited in [DEFECTS.md](../../DEFECTS.md) against `phase-34-integration` and update [DEFECTS.md](../../DEFECTS.md) with Phase 34 final commits and regression test nodeids (`D-096` remains `PARTIAL` awaiting live listing-day verification).
- Author `phases/Phase 34/2_building_and_execution.md`, `phases/Phase 34/3_outcome_and_verdict.md` (`generate_markdown_results_table()` verbatim; never claim `"unfixed items: None"` while `D-096` is `PARTIAL`), and `phases/Phase 34/report.md`, then verify full `.venv311/bin/python -m pytest -p no:cacheprovider -q`, full `.venv311/bin/python scripts/verify_all.py`, and a fresh `/tmp` Python 3.11 clone CI check (`pip install --require-hashes -r requirements.lock`).
