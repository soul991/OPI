# Phase 26 Pre-Registration Plan

**Phase Name:** Phase 26: Audit Ledger Reconciliation & Robustness Hardening  
**Target Git Branch:** `main`  
**Base Commit:** `59ea55d` (synchronized with `origin/main`)  
**Registered Date:** 2026-11-19  

## 1. Primary Objectives
1. Formally delineate primary preregistered metrics from model-aligned supplementary disclosures in prospective evaluation.
2. Reconcile all 79 findings in the audit ledger against exact git commit history and reverse-verified regression tests.
3. Align retraining calibration coverage floor to the preregistered 75% policy requirement and verify SHA-256 and `--execute` promotion gates.
4. Eliminate top-of-hour GitHub Actions schedule drops by migrating workflows to off-peak minutes.
5. Harden network quarantine in tests to raise loud errors on unmocked network traffic, blocking socket creation and curl/gh subprocesses.
6. Verify GitHub Actions pinned commit SHAs via GitHub API and synchronize model registry metadata.

## 2. Invariance Constraints
1. No modifications to files under `phases/Phase 1` through `phases/Phase 25`.
2. No modifications to model binaries (`model/*.joblib`), champion registry designation, or `data/ipo_holdout_test.csv`.
3. Zero secret leakage across code, tests, and logs.
4. Strict test isolation to `tmp_path`.
5. Strictly one git commit per part.
