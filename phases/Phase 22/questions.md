# Phase 22: Open Questions & Decisions

## 1. Catalyst Function Deployment Status
- **Finding:** C-3 / Part 3
- **Component:** `catalyst/opi_trigger/catalyst-config.json`, `catalyst/opi_trigger/main.py`
- **Status:** Fixed and verified via comprehensive unit tests (`tests/test_catalyst.py`, 10/10 PASS).
- **Deployment Details:** The Catalyst serverless trigger function schema was rewritten to the valid Zoho Catalyst Python 3.10 configuration (`deployment` with `stack: python3.10`, `execution` with `main: main.py`), and `main.py` was updated to invoke Python SDK context completion methods (`context.close_with_success()` and `context.close_with_failure()`). Deploying the function directly to Zoho Catalyst cloud via `catalyst deploy` requires an active interactive CLI session (`catalyst login`) in the local terminal. Code, configuration, and invocation tests are verified locally and committed.

## 2. Telegram Alert Live Delivery Confirmation
- **Finding:** C-2 / Part 3
- **Component:** `.github/workflows/notify.yml`, `predictions/alerts_sent.csv`
- **Status:** Dispatched in GitHub Actions Run `44446863175` (Stage `announce`).
- **Delivery Details:** During the first live workflow run (`44446863175`), two announcement alerts were dispatched via Telegram Bot API using the configured GitHub repository secrets (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`):
  1. `Mahanadi Coalfields` (Close: 2026-11-23, Listing: 2026-11-27)
  2. `Crystal Crop Protection` (Close: 2026-11-20, Listing: 2026-11-26)
  Both alerts were committed to `predictions/alerts_sent.csv` in commit `c77db43`. The second workflow run (`44450567233`) confirmed zero duplicates and dispatched 0 alerts. The user can verify receipt of these two messages on their Telegram client.
