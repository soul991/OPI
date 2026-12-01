# Phase 27 Pre-Registration Plan

**Phase Name:** Phase 27 (Audit Remediation 1): A02, A03, A06  
**Branch:** `phase-27-remediation-1`  

## Scope & Invariants

1. **Sequential Order:** Part 1 (Phase 26 Gate A) precedes Part 2 (A03 immutable evidence), which precedes Part 3 (A02 strict promotion) and Part 4 (A06 source-keyed cache), followed by Part 5 (tests) and Part 6 (full verification & closeout).
2. **Legacy Immutability:** Existing legacy evidence files on disk are never rewritten or renamed; readers tag legacy manifests `legacy: true` and validators accept them only when status, slug, date, and SHA-256 hash match.
3. **Master Dataset Immutability:** `data/ipo_master.csv` and existing `data/promotions.csv` rows are never edited or deleted during Phase 27; unverifiable historical promotions are only documented in `phases/Phase 27/promotion_audit.md`.
4. **No Model Promotion:** Neither `opi.retrain --execute` nor `scripts/promote_forward_rows.py --apply` against production `data/ipo_master.csv` is run.
5. **Verification Gate:** Phase exit requires `0` failures and `<= 1` pre-existing warning (`gmp_sourced.csv` empty) in `/opt/anaconda3/bin/python scripts/verify_all.py`, plus full green pytest suite and verified `git show --stat` commit references in `DEFECTS.md`.
