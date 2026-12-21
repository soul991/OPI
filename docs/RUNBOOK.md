# OPI Production Operational Runbook

> **Audience**: Repository maintainer and operator.  
> **Purpose**: Concise, plain-language operating manual for maintaining, monitoring, and operating the automated OPI system.  
> **Golden Rule**: Decision aid and empirical benchmark only. Never use this system for investment or financial advice.

---

## 1. What the System Does

OPI (Online Predictor for IPOs) is a fully autonomous machine learning pipeline that monitors Indian Mainboard Initial Public Offerings (NSE and BSE).
Every day, running in GitHub Actions cloud infrastructure (independent of any personal workstation):
- **Discovers** newly closed Mainboard IPOs before they list.
- **Extracts & Grounded Scores** features (issue parameters, subscription levels, market macro indices, and pre-listing grey market quotes).
- **Prospectively Logs Predictions** in `predictions/prediction_log.csv` strictly before listing.
- **Records Actual Outcomes** from verified official exchange opening price notices.
- **Updates the Live Audit Dashboard** at `dashboard/index.html` (public GitHub Pages URL [https://soul991.github.io/OPI/dashboard/](https://soul991.github.io/OPI/dashboard/); a failing live check is not masked by the local copy).

---

## 2. The Three Places to Look

When checking system health, look at these three sources:
1. **GitHub Actions Tab** (`https://github.com/soul991/OPI/actions`):
   - Shows the status of the twice-daily automated runs (`Daily Forward Test & Verification`, 06:00 & 14:00 UTC), the daily watchdog health check (10:00 UTC), and weekly canary builds.
   - *Operational Note*: GitHub Actions `schedule` events experience inherent platform queue lag (mean 4.66 hours, measured in `phases/Phase 12/actions_schedule_lag.md`). Scheduled runs at 06:00 UTC (11:30 IST) will typically execute hours later; real-time operations requiring precise timing (e.g. 12 PM close-day previews) use external scheduler triggers via `workflow_dispatch`.
   - For notification timing, match the Development job in `opipool` (`opi_job_trigger`) to the stage and time of the `notify.yml` run. The free-tier Production environment is undeployed. The owner accepted no expiry for the fine-grained PAT on the single public repository `soul991/OPI`. The verified grant is Actions read/write and Metadata read-only, with no access granted to Secrets, Contents or other repos. Review every 6 months, next on **5 June 2027**. Rotate immediately on any suspected leak. [Dispatch schedules and rotation procedure](../catalyst/ENV_SETUP.md)
2. **The Audit Dashboard** (`dashboard/index.html`; GitHub Pages URL `https://soul991.github.io/OPI/dashboard/`):
   - Visualizes live running model MAE, GMP MAE, conformal prediction bounds, recent IPO outcomes, and cloud run timestamps. While the repository is private (`has_pages: false`), GitHub Pages is disabled and returns HTTP 404, so inspect the committed `dashboard/index.html` directly (verified by `scripts/verify_pages.py`'s local fallback on HTTP 404).
3. **The Defect Ledger** (`DEFECTS.md`):
   - Comprehensive audit register of all identified anomalies, open/closed issues, and regression test proofs.

---

## 3. What Each Alert Issue Means and First Steps

When an automated workflow fails, an issue titled `Daily run failed: <run_id>` or `Watchdog run failed: <run_id>` is opened in the GitHub repository.

| Alert Title / Reason | Meaning | Immediate Action |
|---|---|---|
| `Daily run failed: <id>` (Verification) | Pytest or `scripts/verify_all.py` detected a data integrity violation. | Click the Actions run URL in the issue. Inspect the step failure. If an IPO entry had an invalid date or formatting anomaly, fix the input. |
| `Daily run failed: <id>` (SKIPPED_BLOCKED_SOURCE) | Upstream exchange (NSE/BSE) or data aggregator blocked cloud scraping. | Run the manual outcome recording flow using a local browser snapshot (Section 5). |
| `Watchdog run failed: <id>` (Scheduled Run Staleness) | No scheduled run succeeded in the last 36 hours. | Check GitHub Actions tab for disabled workflows or runner outage. Manually trigger `daily.yml`. |
| `Watchdog run failed: <id>` (Notification dispatch freshness) | `watchdog.yml` detects a dead token through missing `notify.yml` dispatches on main. The check fails after 36 hours without a matching run or when history is unavailable. | Compare the most recent Catalyst job to the Actions run and inspect any authorization error. An owner-triggered manual run can mask an outage. Rotate immediately if exposure is suspected. |
| `Watchdog run failed: <id>` (Dashboard Staleness) | The dashboard rendered timestamp (from GitHub Pages or local `dashboard/index.html` private-repo fallback) is older than 36 hours. | Manually dispatch `daily.yml` to regenerate `dashboard/index.html` (and if the repository is public with Pages enabled, verify deployment under Settings > Pages). |
| `Watchdog run failed: <id>` (OpenRouter Model Unavailability) | None of the free models in `config/research_models.json` are listed on OpenRouter. | Follow Section 6 to update the free model list. |
| `Daily run failed: <id>` / `Watchdog run failed` (Missing Listing Outcomes) | One or more FORWARD rows have been listed for more than 2 calendar days without an actual listing outcome recorded. | Check whether the two-tier chain encountered `PENDING_REVIEW` (sources disagreed or second source missing). Inspect run logs or resolve manually using Section 5. |
| `Notify run failed: [<stage>] <id>` | A live announce, preview or listing run failed. | Inspect the stage and method in the preflight error. Check the delivery ledger before retrying. |
| `UNKNOWN_LISTING_DATE_UNSCORED` | An offer closed and the schedule is unresolved. | Check for a failed overview request or a page without a parseable date. Verify the issuer, venue and offer window before relying on a published schedule. |

Notification incidents close only on a successful live run of the same stage on main. Both legacy and stage-tagged issues require an unambiguous runner in the body and each automated failure comment. Ordinary discussion does not affect matching. The handler checks paginated comments against the issue's comment count. Missing or incomplete history stops issue changes. Review mixed or unclear histories manually. Split routing validates all settings and probes the active destination before claiming delivery. The explicit `--preflight` checks all three destinations without sending.

For #72, the two reviewed December schedules in `opi/discover.py` apply only if normal discovery and overview confirmation lack the date. A date permits another attempt at fresh ingestion. An explicit conflicting date in the overview stops scoring before the new snapshot is saved. Check the schedule before retrying. A tentative date cannot supply missing inputs or establish a listing price. The audit warns three calendar days before the scheduled listing and fails within two days if no forecast exists. At midnight IST on the tentative date, scoring stops. If only the reviewed fallback is available, the audit fails with `TENTATIVE_CUTOFF_UNCONFIRMED` and leaves the missed-forecast ledger unchanged. A subsequently confirmed postponement allows scoring only within the revised window. A confirmed elapsed cutoff without a forecast is recorded as `MISSED_FORWARD`. Never backdate a forecast. Missing first-day prices follow the separate outcome check.

### Offer evidence and missing closing forecasts

The daily runner captures offer terms before 18:00 IST on the bidding close date, including when the listing date is unknown. Check the immutable HTML and manifests in `data/evidence/offer_terms/`. Use the issuer and bidding close to identify an offer across listing revisions. A matching dated exchange or allowlisted issuer HTML document linked from the overview takes priority. The collector also accepts explicit totals and share lots from a matching Chittorgarh offer page. It does not parse PDF filings. Publication, retrieval and manifest write times are separate. Both retrieval and persistence must precede the cutoff. This conservative admission rule applies to automated forward scoring and the scoring CLI. A later publication claim, an agent quote, or a newly fetched copy of an older document cannot replace a timely capture.

When a field is missing or sources disagree, inspect the original labels, units, issuer, window and digests. A post-close observation can expose a conflict. Never add fresh capital to the sale component or multiply a share count by the price to fill a missing total. Keep the issuer incident open independently of the daily workflow result. One issue covers the same issuer and bidding close across revisions, including legacy issues with the closing date in their body. Check for a finite, timely FORWARD row before resolving coverage. Do not replay alerts.

### Daily operations and strict coverage after #76

The runner journals the workflow run and attempt in `predictions/run_log.csv` before the normal data commit. The subsequent daily audit reads that journal and rediscovers the schedule. It never writes the missed ledger after the commit. Standalone `python scripts/watchdog.py --check-overdue-and-coverage` retains the strict two-day alert. The daily workflow also checks unscored closed offers with later known listing dates.

A daily `TRACKED_UNSCORED` warning leaves strict coverage failed. The runner must have rejected the exact issuer solely for both missing pre-close terms, despite a readable matching late overview. This decision cannot supply model inputs. The audit requires the same closing date, future listing date and tentative status, plus a single open GitHub incident predating the run. Match the issuer in both title and body and the bidding close in the body. A revised listing date can reuse the incident after a fresh runner decision. A delivery receipt or closed issue prevents duplicate reports but cannot acknowledge the gap. Check the issuer incident separately from any daily workflow recovery.

A new or unverified gap, conflicting schedule, failed lookup or runner fault blocks daily success. A tentative cutoff still requires review. A confirmed elapsed cutoff triggers the missed-forecast procedure above. Keep unresolved forecasts out of the scoring ledger. Outcome escalation remains separate, with notices on days 3–7 and failure from day 8.

---

## 4. How to Rotate the OpenRouter API Key

The OpenRouter API key is stored exclusively as a repository secret and is never stored in repository code or logs.
To rotate the key:
1. Go to repository **Settings** > **Secrets and variables** > **Actions**.
2. Locate `OPENROUTER_API_KEY`.
3. Click the pencil icon (Edit) or update secret.
4. Paste your new OpenRouter API key and save.
5. **No code change, commit, or repository edit is required.**

---

## 5. How to Re-Run a Failed Day Manually

If a scheduled cloud run failed or missed an IPO because of temporary site downtime:
1. Go to the **Actions** tab on GitHub.
2. Select **Daily Forward Test & Verification** in the left sidebar.
3. Click the **Run workflow** dropdown button, select branch `main`, and click **Run workflow**.

### Automated Outcome Recording Pipeline (Tier 1 -> Tier 2 -> Tier 2b)
The daily job automatically records opening prices on listing day only at/after **16:00 IST** (`TIER2B_SAME_DAY_CUTOFF_IST`) or on subsequent dates:
- **Tier 1 (Official Exchanges)**: Direct fetch of NSE or BSE opening trade prints with immutable evidence capture.
- **Tier 2 (Cloud Fallback with 1.0% Cross-Check & Arbitration)**: `yfinance` first-session open price validated against an independent second source (Chittorgarh listing results) within a strict symmetric **1.0% agreement tolerance**:
  $$\frac{|\text{Price}_{A} - \text{Price}_{B}|}{\min(\text{Price}_{A}, \text{Price}_{B})} \le 0.01$$
  When Tier 2 sources diverge beyond 1.0%, divergence arbitration (`record_actual_from_tier2_arbitrated`) fetches additional verified independent sources before deciding.
- **Tier 2b (Dual Non-Yahoo Fallback, `D-096`)**: If Tier 2 cannot obtain a valid `yfinance` bar (`LISTING_DAY_BAR_MISSING`, empty history, `yfinance fetch error`) or symbols remain unresolved, `execute_two_tier_outcome_chain()` automatically invokes `record_actual_from_tier2b()`:
  - Pairs **Source A (Chittorgarh)** with **Source B (Groww listing news / allowlisted `ALLOWED_COLLECTOR_HOSTS` candidates)** via `guarded_get` without expanding the network allowlist.
  - Enforces strict company-name AND listing-date verification on Source A, Source B, and arbitration Groww pages (`_verify_tier2b_source_page`), forwards exchange metadata, rejects NSE-vs-BSE mismatches (`SKIPPED_TIER2B_EXCHANGE_MISMATCH`) or unresolved exchanges without silent `UNKNOWN` degradation, requires symmetric `1.0%` agreement, and runs A02 evidence parity validation (`_validate_written_evidence_a02`, `VERIFIED_TIER2B_DUAL_SOURCE`) before touching `predictions/prediction_log.csv`.
  - Any upstream probe/fetch/Tier 2 errors and partial snapshots are preserved (`persist_pending_actuals_evidence`) when Tier 2b skips. Foodlink verified this path with two independently captured ₹192.00 NSE opens on the 4 December retry.

### What `PENDING_REVIEW` and `SKIPPED_TIER2B_*` Mean
If Tier 1 official exchange access is blocked (e.g. 403 Akamai WAF) AND automated Tier 2 / arbitration / Tier 2b cannot retrieve two agreeing, verified, exchange-consistent sources within 1.0% (or hits `SKIPPED_TIER2B_UNAVAILABLE` / `SKIPPED_TIER2B_DISAGREE` / `SKIPPED_TIER2B_EXCHANGE_MISMATCH`), the runner preserves diagnostics/pending evidence and refuses to guess.
- **Zero-Corruption Principle**: Under `PENDING_REVIEW` or any `SKIPPED_TIER2B_*` status, **nothing is written to `predictions/prediction_log.csv`**. The row remains pending to protect historical audit integrity.

### The 2-Day Outcome Missing Alert (D-067)
If an outcome remains unrecorded for more than **2 calendar days** post-listing, the end of the daily job and the watchdog check (d) automatically raise an alert naming each affected company and its last logged operational error.

### Manual Outcome Recording Path
When an automated fetch is blocked or in `PENDING_REVIEW`:
1. Save the official BSE or NSE listing page or circular from your desktop browser as HTML.
2. Run:
   ```bash
   python scripts/update_actuals.py --company "<Exact Company Name>" --source-url "<Official URL>" --actual-listing-price <Price> --page-date <YYYY-MM-DD> --company-quote "<Excerpt>" --price-quote "<Excerpt>" --evidence-file "<Path to HTML>"
   ```
3. Commit the generated evidence manifest and snapshot under `data/evidence/actuals/` and push.
Alternatively, to trigger the automated Tier 1 -> Tier 2 -> Tier 2b chain manually for any specific company:
```bash
python scripts/update_actuals.py --auto --company "<Exact Company Name>"
```

### Why Zerodha Kite API is NOT Used
Zerodha's Kite Connect API was evaluated and deliberately rejected:
1. **Commercial Fee Requirement**: Kite requires a paid recurring subscription (₹2,000/month for API access), violating the project rule of zero paid dependencies.
2. **Interactive 2FA / Session Expiration**: Kite mandates daily interactive user login and TOTP generation every morning. Autonomous, unattended headless GitHub Actions cloud runners cannot complete daily interactive 2FA logins.
3. **Open Verifiability**: Kite market data is locked behind a private brokerage account. OPI's two-tier public exchange and cross-checked architecture uses exclusively open, freely reproducible public evidence.

---

## 6. How to Add or Change a Free Model

Model configurations are defined in `config/research_models.json`.
1. Check currently active free models at [https://openrouter.ai/models?q=free](https://openrouter.ai/models?q=free).
2. Edit `config/research_models.json`:
   ```json
   {
     "models": [
       "google/gemma-4-31b-it:free",
       "nvidia/nemotron-3.5-super-vl:free",
       "meta-llama/llama-3.3-70b-instruct:free"
     ]
   }
   ```
3. Commit and push. The daily research runner will automatically prioritize models in the order listed.

---

## 7. How to Read the Final Evaluation ($n = 30$)

When 30 genuine forward IPOs have listed with verified exchange actuals:
1. `scripts/final_evaluation.py` will automatically execute in the daily workflow.
2. Review the generated report at `phases/Final Evaluation/report.md`.
3. **Key Numbers**:
   - **Model MAE vs. GMP MAE**: Compare point accuracy across rows with grey market quotes.
   - **Mean Paired $\Delta$**: Difference in absolute error.
   - **95% Bootstrap Confidence Interval**:
     - If the interval is strictly positive ($> 0$), the model statistically outperformed GMP.
     - If the interval includes zero, the model is **statistically indistinguishable** from GMP.
   - **80% Conformal Coverage Rate**: Expected nominal coverage is 80% (evaluated with Wilson 95% CI; empirical acceptance band $[75.0\%, 95.0\%]$).

---

## 8. Monthly 10-Minute Maintainer Checklist

Perform this 10-minute audit on the 1st of every month:
- [ ] **Dashboard Freshness**: Open `dashboard/index.html` (or [https://soul991.github.io/OPI/dashboard/](https://soul991.github.io/OPI/dashboard/) when public; while private, `has_pages: false` returns HTTP 404 and `scripts/verify_pages.py` falls back to local `dashboard/index.html`); confirm the "Last Cloud Run" badge is within 24 hours.
- [ ] **Issues Tab Empty**: Check repository Issues; confirm zero open alert issues.
- [ ] **Defect Counter**: Confirm dashboard defect counter equals the count of open/partial rows in `DEFECTS.md`.
- [ ] **Scheduled Runs**: Verify the last 5 scheduled runs in Actions tab are green.
- [ ] **Secret Verified**: Confirm `OPENROUTER_API_KEY` exists in `gh secret list`.
- [ ] **Data Completeness**: Check `predictions/prediction_log.csv` to ensure no recently listed Mainboard IPOs were skipped without logged reasons.

---

## 9. Disclaimer and Prohibited Usage

**What this system must NEVER be used for**:
- This software is strictly an academic quantitative research aid and empirical forecasting benchmark.
- **It is NOT financial advice, investment advice, trading advice, or a recommendation to subscribe to any security.**
- IPO investments in Indian securities markets involve substantial capital risk, market volatility, and unpredictable institutional demand. Always consult a SEBI-registered investment advisor before making financial decisions.

### Reconcile an uncertain Telegram delivery

Before transport, the notifier exclusively creates one file per normalized issuer and stage in the alert ledger’s sibling claim directory. Successful sends also append the normal ledger row. An interrupted or unsuccessful send keeps its claim because part of the message may have reached Telegram. Compare the claim, ledger, runner log and chat before explicitly releasing an undelivered claim. A changed close date does not create a new delivery identity. The Actions writer group serializes separate runner checkouts. A runner lost before it pushes its local state requires manual reconciliation.
