# Phase 27: Outcome and Verdict

## 1. Targets Missed and Unfixed Items (Defect Ledger)

Phase 27 addressed `A02`, `A03`, and `A06` only. The following items in `DEFECTS.md` remain unresolved (`OPEN`, `PARTIAL`, `NOT FIXED`, or `REOPENED`):

| ID | Severity | Status | Summary |
|---|---|---|---|
| `D-013` | Medium | `PARTIAL` | Historical Phase 7 audit URL snapshots |
| `D-026` | High | `NOT FIXED` | `data/research_runs/` artifact commit history gap |
| `D-096` | High | `PARTIAL` | Tier 2b non-Yahoo automated source reliability |
| `D-139` | Medium | `REOPENED` | `M-10` (`scripts/score_ipo.py` lookahead/start date — reopened by audit `A01`/`A10`, fixed in a later remediation phase) |
| `D-140` | High | `OPEN` | `H-21` (`scripts/retrain_challenger.py` window leakage; `59ea55d` never touched it) |
| `D-141` | Medium | `OPEN` | `M-6` / `A11` (`requirements.lock` missing transitive dependencies and `--require-hashes`) |
| `D-142` | Low | `OPEN` | `M-18` missing direct unit test for comma prices in `opi/actuals.py` and `opi/outcomes.py` |
| `D-143` | Low | `OPEN` | `M-29` missing direct unit test for `opi/stage_listing.py` NaN formatting and `preview_vs_forward._parse_date` |

Other ChatGPT audit findings (`A01`, `A04`, `A05`, `A07`, `A08`, `A10`, `A11`, `A12`, `A13`) were intentionally left out of Phase 27 remediation scope.

---

## 2. Phase 27 Summary & Verdict

**Verdict: PASS (`A02`, `A03`, `A06` remediated and verified)**

- **Immutable Evidence (`A03`, `d81fe0d`):** All evidence raw bodies use exclusive `write_immutable` (`{stem}.{sha256[:16]}{ext}`), manifests use append-only `write_manifest_revision` (`{stem}.manifest.{UTC microseconds}.json`), and readers resolve via `latest_manifest` with read-only legacy tagging (`legacy: true`).
- **Strict Promotion (`A02`, `1343928`):** `scripts/promote_forward_rows.py` enforces `ALLOWED_VERIFICATION_STATUSES` and `validate_evidence`, eliminates note/row-price/back-calculation bypasses, and documents existing master & promotion audit findings in `phases/Phase 27/promotion_audit.md` without modifying master data.
- **Source-Keyed Cache (`A06`, `61e9cfe`):** `opi/ingest.py` normalizes URLs, stores immutable URL-hashed HTML + sidecar manifests, refetches by default (`offline_cache=False`), passes nested `evidence_manifests` to `scripts/score_ipo.py`, and updates `opi/discover.py` to resolve snapshots via URL-hashed manifests.
- **Verification:** Full `/opt/anaconda3/bin/python -m pytest -q` (`522 passed`, `0 failed`) and `/opt/anaconda3/bin/python scripts/verify_all.py` (`0 fail`, pre-existing `gmp_sourced.csv` empty `warn` only). Detailed report in `phases/Phase 27/report.md`.
