# Phase 35B hardening

Reproduce the merged Phase 35 suite, verifier and accuracy outputs. Run read-only CI on pushes to main, document the active notification dispatcher and credential rotation, preserve the Telegram investigation byte-for-byte, and add credential regression checks. Publish the branch through a pull request. The operational closure criterion for OPI-18 is Antigravity confirmation of the replacement credential.

## Baseline

The fresh clone started at ab75ae21b928509caa34480155ad6cb0f46a3a81, a descendant of the Phase 35 merge 9e7a78f. Python 3.11.18 installed the locked requirements with hash checking and passed pip check. Pytest passed all 868 tests with 22 warnings. The verifier recorded 118 passes, one historical empty GMP-backfill warning and zero failures. The [Antigravity report](../Phase%2035/antigravity_report.md) is tracked at this base. [Full verifier output](verify_start.txt)

Both regenerated files matched their committed bytes. SHA-256 for the tracker was `59c8f9b99c403a1a5e8c99a93b60984143ffa4ae209051e21add048728120d87` and for the summary `cc267b0152ac15918c1213fcd2cefe66e714ede20318474a3492bf266fc5e4d3`. The prior data diff contained two corrected master rows, five correction entries, supporting source files and the Foodlink evidence. The audit and Foodlink snapshot hashes matched their manifests. [Ten rechecked claims](prior_phase_recheck.csv)

The baseline verifier raised a ValueError on the requested Phase 35B directory in a temporary fixture. D-183 corrects phase ordering and retains reporting and history checks. Its regression passed before the workflow or operational documentation changed.

**5 December 2026 amendment.** The owner accepted the verified scope and non-expiring credential. The [Phase 35B verdict](3_outcome_and_verdict.md) records the current decision and review date.
