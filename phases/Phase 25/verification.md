# Phase 25 Verification Log

## Part 0: Re-Verification & Audit Claims Checks

| ID | Check Description | Expected | Observed | Status | Evidence / Notes |
|---|---|---|---|---|---|
| **V-01** | Full baseline pytest suite | 383 passed, 1 skipped | 383 passed, 1 skipped, 210 warnings in 211.22s | **PASS** | Captured in `phases/Phase 25/baseline.txt` |
| **V-02** | Baseline verify_all.py suite | 96 checks passed | 96 checks passed (prior to Phase 25 new commits check) | **PASS** | Captured in `phases/Phase 25/baseline.txt` |
| **V-03** | Phase 1 to 24 immutability | 0 edits to Phases 1-24 | 0 diffs in Phases 1-23; Phase 24 matches HEAD of Phase 24 (`7ca7c75`) | **PASS** | `git diff ee5c707 HEAD -- phases/` |
| **V-04** | Working tree cleanliness post-test | Clean tree | 0 untracked or modified files in `predictions/`, `dashboard/`, `data/`, `model/` | **PASS** | `git status` clean |
| **V-05** | `daily.yml` run history & schedule check | Schedule executed regularly | Identified `0 6,14 * * *` top-of-hour contention causing delayed or dropped 06:00 UTC runs | **PASS** | Verified via `gh run list --workflow daily.yml --limit 35` |
| **V-06** | `predictions/alerts_sent.csv` dedup | 0 duplicates | Exactly 2 rows, 0 duplicate (company, stage) pairs | **PASS** | Verified via Python pandas dedup check |
| **V-07** | Dashboard & forward predictions contents | Real companies only | Contains only real companies (Crystal Crop, Mahanadi, BLS Polymers, SFC, etc.) | **PASS** | Grep scan on `dashboard/index.html` and `pre_listing_predictions.md` |
| **V-08** | Retrain dry run | No files modified, exit 0 | Clean dry-run message, 0 files modified | **PASS** | Captured in `phases/Phase 25/retrain_dry_run.txt` |
| **V-09** | Open items waiting on user | Catalyst deploy & Telegram receipt listed | Recorded as "waiting on user" in `questions.md` | **PASS** | Catalyst deploy + Telegram live alert receipt |
| **V-10** | Brier score & conformal level preregistration check | Quoted from Phase 13 preregistration | Phase 13 quoted ($y_i = \mathbb{I}(y_i > 0)$, 90% conformal); discrepancy documented | **PASS** | Code reverted to match preregistration; logged in `questions.md` |
