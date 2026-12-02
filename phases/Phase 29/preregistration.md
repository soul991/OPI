# Phase 29 Pre-Registration Plan

**Phase Name:** Phase 29 (Audit Remediation 3): `A05`, `A08`, `A12`, `A13` (+ finish `A03` / `D-150`, `D-151` protection)  
**Branch:** `phase-29-remediation-3`  
**Date:** 2026-12-01

## Scope & Invariants

1. **Gate Discipline:** Part 1 fixes (`2035be7`, `b1a51a6`, `76442db`), `phase29-gate-a`, and `phase29-preregistration` precede all `(phase29)` implementation commits.
2. **Immutability Boundaries:** Never edit `data/`, legacy files in `data/evidence/`, or `phases/Phase 13/preregistration_final_eval.md`. Never merge to `main`, promote models, or run `opi.retrain --execute`.
3. **Out-of-Scope Network Rule (`A05`):** `yfinance` market calls in `scripts/score_ipo.py` and `opi/market.py` are out of scope for `opi/net_guard.py` and remain untouched (`finance.yahoo.com` / `query1.finance.yahoo.com` / `query2.finance.yahoo.com` documented explicitly in `phases/Phase 29/report.md`).
4. **Registry Integrity Boundary (`A12`):** Never auto-fill missing SHA-256 entries blindly; verify artifacts against explicit hashes and fail closed with `ModelIntegrityError`.
5. **Verification Gate:** Phase exit requires full green `/opt/anaconda3/bin/python -m pytest -q`, `0 fail` in `/opt/anaconda3/bin/python scripts/verify_all.py`, verified `git show --stat` commit references in `DEFECTS.md`, and complete `phases/Phase 29/` closeout documents.
