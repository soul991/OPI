# OPI audit · 2 December 2026

Audited Phase 34 `bccde24`, 97 commits ahead of fetched default branch `9bb4e6d`. **1 Critical, 5 High, 8 Medium, 4 Low, 2 Info.** Status and evidence for each issue are in findings.csv.

**Accuracy.** Strict prospective MAE is 5.1992 pp across 12 IPOs. A chronological rebuild scored 18.16 pp on 146 later IPOs. It beat the mean and median with paired intervals excluding zero. Its 0.09 pp edge over a subscription rule is inconclusive. Use it as a benchmark. Twelve forward observations cannot justify sizing trades or guarantee future returns.

**Feedback loop. PARTIALLY.** A throw-away IPO completed capture, verification, idempotent promotion and in-memory challenger fitting. Phase 34 requires manual approval. The default branch still schedules writes.

**Telegram. PARTIALLY.** Mocked transport, retries and sequential deduplication work. Missing evidence and concurrent sends both produced misleading deliveries. Production delivery records require operator access.

## Priorities

1. Default branch still schedules data and registry writes (OPI-01).
2. Frozen holdout overlaps champion calibration (OPI-02).
3. Listing alert certifies an opening price without evidence (OPI-03).
4. Headline MAE includes an unverified corrected outcome (OPI-04).
5. Training command overwrites frozen holdout (OPI-05).
6. Subscription multiple exceeds eighteen million (OPI-06).
7. Two simultaneous callers can deliver the same alert (OPI-07).
8. Notify can discard a newly recorded outcome (OPI-08).
9. Public advisories match four locked packages (OPI-09).
10. Champion replay uses an incorrect training cutoff (OPI-10).

## Owner decisions

Review default-branch governance and production environment reviewers, designate a genuinely unseen evaluation cohort, agree on strict versus inclusive forward reporting, and verify the Catalyst schedule and job history. Review HDFC demand units and exchange-specific source disagreements before editing data.
