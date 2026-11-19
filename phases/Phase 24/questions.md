# Phase 24: Open Questions & Decisions

## 1. Carried Forward from Phase 22 & Phase 23 (Waiting on User)
- **Catalyst Cloud Deployment:** Direct deployment of `catalyst/opi_trigger` to Zoho Catalyst cloud via `catalyst deploy` requires an active interactive CLI login session (`catalyst login`) in the operator's terminal.
- **Telegram Live Message Receipt:** User visual confirmation of receipt for the two live Telegram announcement alerts (`Mahanadi Coalfields` and `Crystal Crop Protection`) dispatched in GitHub Actions.

## 2. Phase 24 Active Questions
- **Holdout Test Immutability:** Audit finding M-8 noted duplicate `Innovision` rows (`2026-03-20` and `2026-03-23`, both `-9.88%`) in `data/ipo_holdout_test.csv`. Per project rules, `data/ipo_holdout_test.csv` is treated as strictly immutable unless explicitly authorized by the project owner. Therefore, Phase 24 maintains holdout immutability and hardens exclusion logic in training pipelines rather than mutating the holdout file.
