# Phase 28 Pre-Registration Plan

**Phase Name:** Phase 28 (Audit Remediation 2): `A01`, `A10`, `A04`, `M-10` / `D-139`  
**Branch:** `phase-28-remediation-2`  
**Date:** 2026-12-01

## Scope & Invariants

1. **Sequential Gate Discipline:** Part 1 (`phase28-gate-a`) and planning/preregistration (`phase28-preregistration`) precede all `(phase28)` implementation commits (`A01`, `A10`, `A04`).
2. **Data & Historical Protocol Immutability:** `data/ipo_master.csv`, historical/legacy files under `data/evidence/`, and `phases/Phase 13/preregistration_final_eval.md` are never modified or rewritten. Any changes to Phase 13 evaluation semantics are formally documented via addendum in `phases/Phase 28/preregistration_addendum.md`.
3. **No Silent Defaults or Promotion:** `scripts/score_ipo.py` fails closed on zero eligible prior IPO listings (`ValueError`) and missing yfinance history (`MarketDataUnavailable`); no model promotion or `opi.retrain --execute` or merge to `main` is executed.
4. **Verification Gate:** Exit requires full `/opt/anaconda3/bin/python -m pytest -q` pass (`0` failures), `/opt/anaconda3/bin/python scripts/verify_all.py` (`0` failures, at most `1` pre-existing `gmp_sourced.csv` warning), `git show --stat`-verified commit hashes in `DEFECTS.md`, and complete Phase 28 closeout reports.
