# Governance Decision Record: D-156 (Audit Finding A08)

**Date:** 2026-12-01  
**Defect ID:** `D-156`  
**Audit Reference:** `A08` (`docs/audits/chatgpt_audit_2026-11-30.md`)  
**Status:** Resolved — Option 2 Implemented  

---

## 1. Policy Contradiction Identified

The 2026-11-30 codebase audit (`A08`) identified an explicit governance and operational-control contradiction between stated policy and active GitHub Actions automation:

1. **Stated Policy (`docs/retraining_policy.md` Header & Section 4.3, `app/main.py`)**:
   - `docs/retraining_policy.md` declared at the top: *"Non-negotiable: Automatic retraining or silent in-place promotion in continuous integration (CI) is strictly prohibited."*
   - Section 4.3 (*No Automatic Promotion*) required that evaluation scripts produce comparison reports only and that *"promotion requires explicit human verification and manual version tagging."*
   - `app/main.py` similarly displayed to console users that automatic model promotion is disabled in CI and requires manual authorization.

2. **Conflicting Automation (`docs/retraining_policy.md` Section 6, `.github/workflows/monthly_retrain.yml`, `opi/retrain.py`)**:
   - `docs/retraining_policy.md` Section 6 (*Owner Authorization & Autopilot Addendum (2026-11-07)*) authorized `.github/workflows/monthly_retrain.yml` to run `scripts/promote_forward_rows.py --apply`, `python -m opi.retrain --execute`, and direct `git push origin main` on a monthly `schedule` without pull requests or human approval gates.
   - `opi/retrain.py` gated `--execute` solely on the CLI flag, without verifying `OPI_PROMOTION_APPROVED=1` or refusing scheduled workflow triggers (`GITHUB_EVENT_NAME=schedule`).

As a result, a scheduled monthly workflow could mutate `data/ipo_master.csv`, register or promote a champion model in `model/registry.json`, and push directly to `main` without human review.

---

## 2. Options Evaluated

- **Option 1 (Disable Cloud Retraining Entirely):** Remove scheduled monthly retraining and rely solely on local manual runs. Rejected because regular automated monthly read-only auditing of prospective forward row eligibility and challenger benchmarks preserves visibility without risk.
- **Option 2 (Selected — Scheduled Read-Only Audit + Environment-Gated Manual PR Promotion):** Separate read-only monthly evaluation from state-mutating promotion and enforce defense-in-depth at both the workflow and CLI layers.

---

## 3. Resolution (Option 2)

1. **Scheduled Monthly Audit (`monthly-shadow-audit` job in `.github/workflows/monthly_retrain.yml`)**:
   - Runs on `schedule` (`cron: '17 0 1 * *'`) and `workflow_dispatch` with minimal read-only repository permissions (`contents: read`, plus `issues: write` exclusively for failure alerting).
   - Executes only read-only checks: `python scripts/promote_forward_rows.py` (dry-run audit), `python -m opi.retrain` (dry-run shadow training in an ephemeral temp directory + `evaluate_shadow_promotions(execute=False)`), `python scripts/retrain_challenger.py --no-rolling --report /tmp/monthly_challenger_comparison.md`, `python -m pytest -q`, and `python scripts/verify_all.py`.
   - Uploads audit and challenger comparison outputs as workflow artifacts (`actions/upload-artifact`).
   - Strictly forbids `--apply`, `--execute`, `OPI_PROMOTION_APPROVED`, `data/` or `model/registry.json` writes, and `git push` or PR creation.

2. **Manual Approval & Pull Request Promotion (`model-promotion` job in `.github/workflows/monthly_retrain.yml`)**:
   - Runs **only** on manual `workflow_dispatch` (`if: github.event_name == 'workflow_dispatch'`) and targets GitHub Environment `model-promotion` (which enforces required human reviewer approval in GitHub Settings).
   - Captures the dry-run forward row audit rejection summary, then runs `python scripts/promote_forward_rows.py --apply`, `OPI_PROMOTION_APPROVED=1 python -m opi.retrain --execute`, `python scripts/retrain_challenger.py --no-rolling --report docs/monthly_challenger_comparison.md`, `python -m pytest -q`, and `python scripts/verify_all.py`.
   - Commits proposed updates to an automation branch and opens a Pull Request onto `main` via `gh pr create` (including the `promote_forward_rows.py` dry-run rejection summary in the PR body). Direct CI pushes to `main` (`git push origin main`) are permanently removed.

3. **CLI & Environment Execution Guard (`opi/retrain.py`)**:
   - Default `python -m opi.retrain` runs strictly read-only dry-run shadow training (using a temporary directory that is discarded) and `evaluate_shadow_promotions(execute=False)` without modifying `model/registry.json`, `model/challengers/`, or `model/promotions_log.csv`.
   - Passing `--execute` invokes `validate_execute_environment()`, which refuses (`RuntimeError` / exit code `1`) if `GITHUB_EVENT_NAME=schedule` (even when `OPI_PROMOTION_APPROVED=1` is set) or unless `OPI_PROMOTION_APPROVED=1`.

4. **Synchronized Governance Artifacts**:
   - `docs/retraining_policy.md` (Section 4.3 and Section 6 updated to match Option 2; 2026-11-07 direct-push addendum superseded).
   - `docs/AUTOPILOT.md` and `README.md` updated to reflect read-only scheduled audits, manual `model-promotion` environment approval, PR-based promotion, and the corrected `python scripts/promote_forward_rows.py` dry-run invocation.
   - `scripts/retrain_challenger.py` and `app/main.py` aligned with the `model-promotion` environment PR gate.
