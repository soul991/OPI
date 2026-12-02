# Phase 32 Planning and Goals: `D-142` (Comma-Price Parsing) & `D-140` (`retrain_challenger.py`)

**Branch:** `phase-32-remediation-5` (branched from `phase-31-merge-prep` at `2e7beea`, unmerged into `origin/main`)  
**Part 1 Fix & Gate:** `ec3b3c6` (retired-model loader guard + test), `66be39a` (`phase32-gate-a`, `phases/Phase 32/prev_phase_check.md`)  
**Authoritative Interpreter:** `.venv311/bin/python` (`Python 3.11.18`)  
**Protected Boundaries:** Zero merges/pushes/tags/PRs; zero model promotions; zero `opi.retrain --execute`; zero edits to `data/`, existing files in `data/evidence/`, `model/registry.json`, or `phases/Phase 13/preregistration_final_eval.md`. `D-152` remains deferred pending policy decision.

## Goals
1. **Part 2 (`D-142` — Comma-Price Parsing & Attribution in `opi/actuals.py`):**
   - Write failing tests first covering Western & Indian digit-grouped numbers (`1,358.00`, `12,345.60`, `₹1,000`, `Rs. 1,25,000.50`, `720.03`), genuine CSV delimiter rows (`Open,720.03,High`), quoted CSV fields (`"1,358.00"`), prose quotes (`listed at ₹1,358.00`, `>= ₹1,000`), and ambiguous numbers (`1,35`, `1,3580`) returning unparsed/`None`.
   - Fix `opi/actuals.py::_extract_table_open` using the `csv` module / tab splitting / strict Western & Indian grouped regex without truncating commas or accepting malformed digit groups.
   - Fix `opi/actuals.py::parse_source_value_metadata` so `price_patterns` matches both ungrouped and grouped (`Western`/`Indian`) comma forms with `₹`/`&#8377;`/`Rs.` prefixes so exchange attribution does not fall back to `UNKNOWN`.
   - Run a strictly read-only scan of every existing evidence file & manifest under `data/evidence/` comparing old vs new parser outputs, recording all results in `phases/Phase 32/parser_impact.md` (logging any outcome shift as a new `OPEN` data-repair defect without altering existing evidence/data files).
   - Mark `D-142` `FIXED` with the verified commit touching `opi/actuals.py`.

2. **Part 3 (`D-140` — Leak-Free Evaluation in `scripts/retrain_challenger.py`):**
   - Audit current code first and document real behavior (`df_train`, `df_test`, overlaps, holdout leakage, conformal half-width reuse, and dated notice invalidating `v4.2.0-202611` & `v4.3.0-202612` shadow metrics for promotion decisions) in `phases/Phase 32/retrain_eval_findings.md` prior to edits.
   - Rework `scripts/retrain_challenger.py` so every evaluated model is scored strictly after its own last training date, `data/ipo_holdout_test.csv` is strictly excluded from training/calibration/evaluation/tuning, Challenger computes its own calibration conformal quantile (or `"not computed"` when unavailable), Champion & Challenger are compared strictly on the intersection of eligible rows, and small cohorts (`insufficient data`) fail closed without lowering promotion thresholds.
   - Do not modify `opi/retrain.py` thresholds/criteria and never save models into `model/`.
   - Add tests (leakage, holdout isolation, challenger conformal half-width, same-rows intersection, insufficient-data), update `tests/test_retraining.py` and `docs/retraining_policy.md`, verify `monthly_retrain.yml` shadow-audit command in read-only dry-run mode, register a new D-number, and mark `D-140` `FIXED` citing `scripts/retrain_challenger.py` commits.

3. **Part 4 (Closeout & Fresh-Clone Verification):**
   - Run `.venv311` full pytest & `scripts/verify_all.py`, update `DEFECTS.md` with verified hashes, run a final `/tmp` fresh-clone Python 3.11 `--require-hashes` check on the final commit, author `2_building_and_execution.md`, `3_outcome_and_verdict.md`, and `report.md` (with risk-ordered `Phase 33 recommendation`, excluding any `D-152` repair plan), and stop for review.
