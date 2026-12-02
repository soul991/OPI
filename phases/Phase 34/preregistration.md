# Phase 34 Preregistration: Acceptance Criteria and Non-Edit Boundaries

## Protected Boundaries & Non-Edit Guarantees
1. **Git / Branch Discipline:** Work remains exclusively on local branch `phase-34-integration` (never push, tag, open a PR, or edit `main`); stop after Part 8 closeout for owner review.
2. **Directory Confinement:** All phase deliverables stay under `phases/Phase 34/` (never create a `Phase 33b`-style directory).
3. **Immutable Artifacts:** Zero edits to `model/registry.json` (except unchanged `origin/main` fast-forward/merge content received in Part 2), `model/challengers/`, [data/ipo_holdout_test.csv](../../data/ipo_holdout_test.csv), [predictions/prediction_log.csv](../../predictions/prediction_log.csv), [predictions/outcome_corrections.csv](../../predictions/outcome_corrections.csv), pre-existing evidence snapshots or legacy manifests (Part 4 adds only one manifest revision via `write_manifest_revision`), [phases/Phase 13/preregistration_final_eval.md](../Phase%2013/preregistration_final_eval.md), or any file under `phases/Phase 1`..`Phase 33` (including `phases/Phase 27`..`Phase 33`).
4. **No Model Retraining / Promotions / Threshold Relaxation:** Zero `opi.retrain --execute` calls, zero model promotions, zero model retraining, and zero edits to [scripts/retrain_challenger.py](../../scripts/retrain_challenger.py), [opi/retrain.py](../../opi/retrain.py), [scripts/forward_mae.py](../../scripts/forward_mae.py), or evaluation thresholds.
5. **Single Controlled `data/ipo_master.csv` Write:** [data/ipo_master.csv](../../data/ipo_master.csv) may be modified ONLY in Part 5, ONLY via `scripts/apply_master_price_corrections.py --apply`, and ONLY after Part 2 (`origin/main` merge yielding `744` rows).

---

## Acceptance Criteria

### 1. Part 1 (Completed at `ed9ea21`, `63e6a0e` `phase34-gate-a`)
- [prev_phase_check.md](./prev_phase_check.md) records clean `59e3015` baseline (`812 passed, 44 warnings in 58.91s`; `scripts/verify_all.py`: `113 pass, 1 warn, 0 fail` in `116.55s`; `--no-tests`: `111 pass, 1 warn, 0 fail` in `1.21s`), `ed9ea21` fixing `DEFECTS.md:32` (`D-026` `tests/test_dashboard.py` description), verified Phase 33 hygiene (`8` `.md` files, `0` stray dirs, `191/191` relative links valid, `0` banned paths), and complete `7` valid off-branch + `6` unreachable commit tables.

### 2. Part 2 (`origin/main` Merge & Clean-Merge Verification)
- `git fetch` + `git merge --no-ff origin/main` merges cleanly with `0` manual conflict resolution (abort and report immediately if any merge conflict arises).
- Merged `data/ipo_master.csv` has exactly **`744` rows** (stop and report if different) with `Bombay Coated & Special Steels` as the final row (`index 743`), and merged `model/registry.json` matches `origin/main` byte-for-byte.
- `.venv311/bin/python -m pytest -p no:cacheprovider -q` executes after merge and records exact failing test nodeids (`8` expected across `tests/test_challenger_evaluation.py` and `tests/test_retraining.py`).

### 3. Part 3 (Brittle Test Isolation & Daily-Append Immunity)
- All `8` failing tests (`6` in [tests/test_challenger_evaluation.py](../../tests/test_challenger_evaluation.py), `2` in [tests/test_retraining.py](../../tests/test_retraining.py)) are rewritten to use `tmp_path` synthetic fixtures while preserving full assertion intent (`0` relaxed checks).
- [tests/test_data_integrity.py](../../tests/test_data_integrity.py) `test_sector_catchall_share_reported` anchors to the fixed pre-forward cohort (`listing_date <= "2026-10-15"`, retaining the existing `18.0-19.5` share band).
- [tests/test_forward_mae.py](../../tests/test_forward_mae.py) (including `L102` and CLI parity checks, without modifying [scripts/forward_mae.py](../../scripts/forward_mae.py)) asserts `n == 13` and `MAE == 5.2962 pp` on the first `13` resolved forward rows chronologically plus `n >= 13` on the full log.
- Full `tests/` grep confirms no remaining test reading `data/ipo_master.csv`, `predictions/prediction_log.csv`, or `predictions/outcome_corrections.csv` breaks on future daily appends; any such test is fixed in the same single Part 3 commit.

### 4. Part 4 (`D-151` — `HD Fire Protect Limited` Manifest Revision)
- Disk LF SHA-256 (`f15bd45e63b8dfdb36c294b311a8111a7d62c2e96c32a89a3bf77416fc183188`) and CRLF-converted SHA-256 (`1995cac2f37d239f67aa80fb6bccf25a13d6aa6511ec2f9f7f50cbf6015b459e`) are verified for `data/evidence/actuals/2026-10-21_hd-fire-protect-limited_1995cac2f37d.html`.
- Exactly one manifest revision is written via [opi/actuals.py](../../opi/actuals.py) `write_manifest_revision` keeping `verification_status="VERIFIED_IN_SNAPSHOT"` (in `ALLOWED_VERIFICATION_STATUSES`), adding `supersedes`, `snapshot_file`, `snapshot_sha256` (LF), `original_recorded_sha256` (CRLF), `reason: "line-ending normalization at commit time; CRLF->LF round trip reproduces the original recorded hash"`, and `written_at`; the HTML snapshot and legacy `_1995cac2f37d.json` manifest remain untouched.
- [.gitattributes](../../.gitattributes) binary rule (`data/evidence/** -text binary`) and [scripts/promote_forward_rows.py](../../scripts/promote_forward_rows.py) `validate_evidence` pass on `HD Fire Protect Limited`; synthetic LF/CRLF round-trip and post-revision `validate_evidence` tests pass; `D-151` is marked `FIXED` in [DEFECTS.md](../../DEFECTS.md).

### 5. Part 5 (`D-152` — `data/ipo_master.csv` Rows `731+` Price Corrections)
- Historical rows `0..730` remain untouched (`ACCEPTED (legacy)`).
- `scripts/apply_master_price_corrections.py` defaults to dry-run (`--apply` writes), keys rows by `(company, listing_date)` (never row index), enforces `validate_evidence` excluding `("Paras Healthcare Limited", "2026-10-28")` (`738`), normalizes manifest opening price via `Decimal(str(val)).quantize(Decimal("0.01"))` ONLY when `abs(unrounded - rounded) <= 0.005` (otherwise reports & excludes), applies ONLY when `0 < abs(diff) <= 0.50`, recomputes `listing_gain_pct` and `label_good` via the project formula and rejects any row if `label_good` flips or `|gain_diff| > 0.05 pp`, and appends applied corrections to `data/master_corrections.csv`.
- Dry-run saved in `phases/Phase 34/price_correction_dry_run.md` confirms **`9` rows** (`731..735, 737, 739, 740, 742`) corrected, **`3` rows** (`736, 741, 743`) untouched, and **`1` row** (`738` `Paras Healthcare Limited`) excluded before running `--apply` (stop immediately if different).
- `--apply` runs once; `data/ipo_holdout_test.csv`, `predictions/prediction_log.csv`, and `predictions/outcome_corrections.csv` remain unchanged (`prediction_log.csv` vs master diffs documented); full synthetic `tmp_path` unit tests pass; only tests asserting old prices on corrected rows are updated; `D-152` is marked `FIXED` on verified rows + `ACCEPTED (legacy)` for `0..730` and `Paras` (`738`).

### 6. Part 6 (`docs/data_provenance.md` & Provenance Ratchet)
- `docs/data_provenance.md` exists, is linked from [README.md](../../README.md), and passes doc/hygiene checks.
- Provenance ratchet test fails if any `data/ipo_master.csv` row `731+` fails `validate_evidence` except the sole grandfathered exception `("Paras Healthcare Limited", "2026-10-28")`, remaining safe as new rows append beyond `744`.

### 7. Parts 7–8 (Closeout, Register Audit & Final Verification)
- `phases/Phase 34/PR_DESCRIPTION.md` and `phases/Phase 34/merge_checklist.md` created; every commit cited in [DEFECTS.md](../../DEFECTS.md) hash-checked against `phase-34-integration`; [DEFECTS.md](../../DEFECTS.md) updated with final Phase 34 commits and regression nodeids (`D-096` stays `PARTIAL` awaiting live verification).
- `phases/Phase 34/2_building_and_execution.md`, `phases/Phase 34/3_outcome_and_verdict.md` (with verbatim `generate_markdown_results_table()` and explicit unresolved defect status — never `"unfixed items: None"` while `D-096` is `PARTIAL`), and `phases/Phase 34/report.md` pass relative-link checks (`0` broken) and `check_hygiene()` (`0` file-URI or absolute local-user strings).
- Final `.venv311/bin/python -m pytest -p no:cacheprovider -q`, full `.venv311/bin/python scripts/verify_all.py` (`0` fail), and a fresh `/tmp` Python 3.11 clone CI check (`pip install --require-hashes -r requirements.lock`) all pass cleanly.
