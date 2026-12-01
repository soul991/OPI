# OPI Autopilot: Autonomous Cloud Operations Guide

The India IPO Listing-Gain Predictor (OPI) automates daily discovery, pre-listing predictions, and post-listing outcome verification in GitHub Actions, while monthly scheduled checks run strictly read-only and model promotion requires explicit manual approval under the `model-promotion` GitHub Environment (opening a Pull Request onto `main`; see `docs/audits/governance_decision_D-156.md`).

The owner's primary interface is the live dashboard (`dashboard/index.html`; public GitHub Pages URL when public):
👉 **[https://soul991.github.io/OPI/dashboard/](https://soul991.github.io/OPI/dashboard/)** *(Note: while the repository is private with `has_pages: false`, GitHub Pages is disabled and returns HTTP 404; `dashboard/index.html` is committed directly and checked via `scripts/verify_pages.py`'s local fallback).*

---

## 1. What Runs Automatically & When

OPI runs three scheduled cloud workflows on GitHub Actions:

| Workflow | Schedule | Automated Actions |
|---|---|---|
| **Daily Pipeline** (`daily.yml`) | Daily at 06:00 UTC (11:30 IST) & 14:00 UTC (19:30 IST) | • Discovers active and upcoming Mainboard IPOs.<br>• Ingests issue details and final subscription figures post-bidding close.<br>• Sanitizes research inputs and predicts listing gains using `champion` and `shadow` models.<br>• Records predictions to `predictions/prediction_log.csv` and `predictions/model_versions.csv`.<br>• Verifies listing-day opening prices per primary exchange policy (NSE first; BSE only for BSE-only listings).<br>• Regenerates and commits `dashboard/index.html` (and triggers GitHub Pages deployment only when Pages is enabled on the repository; skipped cleanly while private with `has_pages: false`).<br>*(Note: GitHub Actions cron scheduling is subject to platform lag of ~4–5 hours; precise timing requires an external trigger).* |
| **Integrity Watchdog** (`watchdog.yml`) | Daily at 10:00 UTC (15:30 IST) | • Audits repository data integrity, feed coverage, and prediction timestamps.<br>• Tracks pending listing outcomes.<br>• Raises visible dashboard notices for outcomes pending 3–7 days.<br>• Fails the workflow and opens an issue only if an outcome is $\ge 8$ days overdue. |
| **Monthly Retraining & Audit** (`monthly_retrain.yml`) | 1st of every month at 00:17 UTC (read-only audit); manual `workflow_dispatch` for promotion | • **Scheduled (`monthly-shadow-audit`, strictly read-only)**: Runs `promote_forward_rows.py` (dry-run), `python -m opi.retrain` (dry-run), `retrain_challenger.py`, `pytest -q`, and `verify_all.py`, uploading outputs as workflow artifacts with zero writes to `data/`, `model/registry.json`, or `main`.<br>• **Manual Approval (`model-promotion`, `workflow_dispatch` + GitHub Environment `model-promotion`)**: Requires human reviewer approval and `OPI_PROMOTION_APPROVED=1` (refusing `schedule`). Applies eligible forward rows (`--apply`), runs `python -m opi.retrain --execute`, updates comparison report, verifies tests, and opens a Pull Request onto `main` via `gh pr create` (never direct `git push origin main`). |

---

## 2. What System Alerts Mean

Alerts are designed to be honest, transparent, and quiet:

* **Notice / Dashboard Banner (3 to 7 Days Overdue)**: An IPO has passed its expected listing date, but primary and second sources have not yet converged within 1.0% tolerance. This is normal when an exchange reschedules listing or holiday delays occur. The system preserves source snapshots under `data/evidence/actuals/pending/` and continues retrying daily without failing the build.
* **Critical Incident ($\ge 8$ Days Overdue or Step Failure)**: An outcome has remained unresolved for 8 or more days, or a core pipeline step failed (e.g. invalid git state, broken test). GitHub Actions fails the workflow, sending an email notification to the repository owner and opening a GitHub Issue.
* **Research Agent Alert**: If the LLM provider fails schema validation or returns an API error during pre-listing enrichment, the system logs `RESEARCH_AGENT_ALERT`, emits a prominent `[ALERT]` badge in the logs, and continues with deterministic baseline features so predictions are never dropped.

---

## 3. Human Interventions & Approval Gates

Under normal market conditions, the daily and watchdog pipelines run unattended. Human action is required for operational recovery and for approving monthly model promotions:

1. **Manual Model Promotion Approval (`model-promotion` Environment / `monthly_retrain.yml`)**:
   * *Behavior*: Scheduled runs on the 1st of each month (`00:17 UTC`) execute strictly read-only audits (`monthly-shadow-audit`) and upload reports as workflow artifacts.
   * *Approval Flow*: To apply eligible forward rows (`--apply`) and execute shadow retraining/promotion (`--execute`), manually trigger `workflow_dispatch` on `monthly_retrain.yml`, approve the deployment under GitHub **Environments → `model-promotion`**, and review/merge the Pull Request opened against `main`.
2. **API Key Expiry or Quota Exhaustion (`OPENROUTER_API_KEY`)**:
   * *Symptom*: Research agent logs show authentication or rate limit errors (`401`/`429`).
   * *Resolution*: Generate a new API key from OpenRouter and update repository secret `OPENROUTER_API_KEY` under GitHub **Settings → Secrets and variables → Actions**.
3. **Upstream Source Layout Changes**:
   * *Symptom*: Chittorgarh, BSE, or NSE alter their HTML/table layouts, causing scraper extractions to return unexpected formats.
   * *Resolution*: Update the HTML parsing functions in `opi/actuals.py` or `opi/ingest.py`, verify with fixture tests in `tests/`, and merge to `main`.
4. **GitHub Scheduled Workflow Pause (60-Day Inactivity Rule)**:
   * *Symptom*: GitHub Actions automatically disables scheduled cron workflows if a repository has received no git commits for 60 consecutive days.
   * *Resolution*: Visit the repository's **Actions** tab on GitHub and click **Enable workflow**, or push any commit to `main` to reset the 60-day timer.
