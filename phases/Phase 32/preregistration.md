# Phase 32 Preregistration: Acceptance Criteria and Non-Edit Boundaries

## Acceptance Criteria
1. **`D-142` Comma-Price Parsing (`opi/actuals.py`):**
   - Red-phase tests written and observed failing before fix, covering Western (`1,358.00`, `12,345.60`, `₹1,000`), Indian (`Rs. 1,25,000.50`), plain (`720.03`), unquoted delimited CSV (`Open,720.03,High`), quoted CSV (`"1,358.00"`), prose `listed at ₹1,358.00` / `>= ₹1,000` attribution, and refusal/unparsed handling of malformed groupings (`1,35`, `1,3580`).
   - Read-only impact scan across all existing evidence files and manifests recorded in `phases/Phase 32/parser_impact.md` with zero modifications to existing `data/evidence/` or `data/` files; any detected outcome change logged as a new `OPEN` data-repair defect.
2. **`D-140` Retrain Challenger Evaluation (`scripts/retrain_challenger.py`):**
   - `phases/Phase 32/retrain_eval_findings.md` authored from existing code prior to edits, including a dated notice that `v4.2.0-202611` and `v4.3.0-202612` metrics must not be used for promotion decisions.
   - Champion & Challenger evaluated strictly out-of-sample past each model's own training cutoff, `data/ipo_holdout_test.csv` excluded from all sets (`df_train`, `cal`, `eval`), Challenger computes its own conformal half-width (or reports `"not computed"`), comparisons use identical intersected rows (`n` reported), and insufficient post-cutoff cohorts fail closed without changing `opi/retrain.py` promotion criteria/thresholds.
   - `python scripts/retrain_challenger.py --no-rolling --report /tmp/...` (matching `monthly_retrain.yml` `monthly-shadow-audit`) executes cleanly with zero repo writes.
3. **Final Verification & Discipline:**
   - Full `.venv311` pytest and `scripts/verify_all.py` pass (`0` failures, `0` skipped), plus a fresh `/tmp` clone CI-equivalent Python 3.11 (`pip install --require-hashes -r requirements.lock`) pass on the final commit.
   - `data/`, pre-existing `data/evidence/`, `model/registry.json`, `model/challengers/`, `phases/Phase 13/preregistration_final_eval.md`, and `phases/Phase 30/open_defects.md` remain unmodified.
