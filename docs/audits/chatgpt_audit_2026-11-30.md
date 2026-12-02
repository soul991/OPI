# OPI Codebase Audit

**Audit date:** 2026-11-30  
**Reviewed revision:** 1e19ca4  
**Scope:** Static review of the active Python application, scripts, Catalyst functions, GitHub Actions workflows, model registry, dependency files, and test configuration. No production behavior was changed.

## Executive summary

The audit found 13 issues: 4 high, 7 medium, and 2 low. The highest-risk problems affect the validity and provenance of prediction, evaluation, and retraining data:

- Historical scoring can use IPO outcomes that were not yet known on the score date.
- Rows can be promoted into the training master without trustworthy verified evidence.
- Evidence described as append-only can be overwritten in place.
- The final-evaluation report can make invalid conformal-coverage and calibration claims.

The security review also found a medium-severity server-side request forgery path: an LLM-provided source URL can be fetched from the application network when the live evidence map is empty.

| Severity | Count | Meaning |
|---|---:|---|
| High | 4 | Can materially corrupt model validity, governed data, or published evaluation claims |
| Medium | 7 | Meaningful security, reliability, provenance, or governance risk |
| Low | 2 | Important hardening or usability issue with bounded impact |

## Recommended first actions

1. Stop automated row promotion and model promotion until evidence validation, time-cutoff logic, and final-evaluation metrics are corrected.
2. Fix the LLM URL fetch path before exposing the research UI to untrusted users or sources.
3. Make evidence immutable and source-addressable before relying on it for audit or retraining decisions.
4. Re-run the evaluation after fixing interval semantics and the Brier-score target.
5. Install the locked environment in Python 3.11 and run the full test suite after remediation.

## Findings

### High — A01: Historical scores leak future IPO outcomes

**Evidence:** scripts/score_ipo.py:33-57 accepts an as-of date but calculates recent_ipo_avg_gain from the final five rows of the complete IPO master. It does not filter listing_date to dates on or before the as-of date. The value is placed in the score feature vector at scripts/score_ipo.py:148 and :171-175.

**Impact:** A backtest or historical score can use later listing gains as an input feature. This is target leakage, so historical accuracy, comparison, calibration, and model-selection results can be materially overstated.

**Recommendation:** Filter the master table to outcomes known at the score timestamp before computing the rolling statistic. Add a regression test that appends a future high-gain IPO and proves that an earlier score is unchanged.

### High — A02: Forward rows can be promoted without verified evidence

**Evidence:** scripts/promote_forward_rows.py:63-95 treats any nonempty snapshot plus any truthy verification_status and opening price as verified; it does not require an allowed status, a matching company/date, or a matching snapshot hash. The main eligibility check at :145-155 also accepts a free-form note containing verified or any official_opening_price value when no evidence exists. At :217-232, the promotion logic can reconstruct a listing price from the gain when direct verified evidence is absent.

**Impact:** Unverified, stale, hand-edited, or malformed outcomes can enter data/ipo_master.csv and become training data. This compromises model retraining, retrospective metrics, and auditability.

**Recommendation:** Require a single valid manifest with an allowed verification status, matching company and listing date, an existing snapshot, and a matching SHA-256. Remove the note, row-value, and back-calculation bypasses for promotion. Reject rather than infer a listing price.

### High — A03: Evidence described as immutable is overwritten in place

**Evidence:** opi/actuals.py:419-426 promises that changed bytes create a timestamped file and never overwrite an older file. The implementation instead writes the changed bytes to the same path at :467-477. Tier 2b evidence is unconditionally overwritten at :1356-1364 and its JSON manifests at :1399 and :1427. Arbitration snapshots and manifests are also overwritten at :1715 and :1753.

**Impact:** A historical evidence record can be silently replaced, invalidating its prior hash and making it impossible to reconstruct what was originally reviewed. This undermines the append-only provenance model used for outcome verification.

**Recommendation:** Use content-addressed or timestamp-versioned filenames for every raw response and manifest. Keep a new immutable manifest revision that references prior versions; never overwrite raw bodies or existing manifest records.

### High — A04: Final-evaluation metrics can publish false coverage and calibration claims

**Evidence:** scripts/final_evaluation.py:72-83 loads conformal_half_width_80. When quantile columns are missing, :103-130 uses that same 80% half-width for both the report's 90% and 80% intervals. The markdown labels the first result as 90% conformal coverage at :291. Separately, :152-166 uses pred_prob_gt10, a probability for gain above 10%, against actual_gain_pct > 0.0 for the primary Brier score.

**Impact:** The report can label an 80% interval as 90% and report a Brier score against the wrong event. These are invalid performance claims and can affect promotion, governance, or stakeholder decisions.

**Recommendation:** Persist and use a separately calibrated 90% interval, or report only the supported 80% interval. Score pred_prob_gt10 only against actual gains above 10%; expose a distinct probability if the intended event is gain above 0%.

### Medium — A05: LLM-provided URLs can trigger server-side requests

**Evidence:** app/main.py:105-120 forwards a browser query into execute_research_run. opi/research_agent.py:217-227 parses provider JSON, and :345-416 takes a proposal's url or source_url. The source-membership check only runs when html_fixtures is truthy; a fresh live run builds an empty mapping at :513-524. The code then calls opi/collect.py:42-53, which passes the URL directly to requests.get without a scheme, host, IP-range, or redirect check.

**Impact:** A user who can influence the model response, or content sent to it, can cause the application or CI runner to send a GET request to an attacker-selected endpoint, including a private-network service. The completed security review rated this Medium because deployment network reachability and response exposure were not tested.

**Recommendation:** Do not grant model output network authority. Bind proposals to a previously approved discovery URL. If live fetching is necessary, require HTTPS and a hostname allowlist, block loopback/link-local/private/reserved IP ranges after DNS resolution, and disable or revalidate redirects.

### Medium — A06: Evidence cache is keyed only by company and listing date

**Evidence:** opi/ingest.py:345-367 stores all evidence for a category as listing-date plus company-slug. If an existing file contains a table, :358-362 returns it without comparing the requested URL, final URL, source identity, fetch time, or expected hash. scripts/score_ipo.py:249-257 then records the current URLs in the feature snapshot.

**Impact:** A changed page or different source URL can receive stale cached content while the prediction snapshot names the current URLs. This misattributes evidence and can use obsolete subscription or GMP data.

**Recommendation:** Key cache entries by a normalized source URL and content hash. Persist requested URL, final URL, accessed time, hash, and parser version in a manifest, and only use an offline cache under an explicit policy.

### Medium — A07: Preview predictions silently substitute fabricated market and IPO values

**Evidence:** opi/stage_preview.py:421-429 initializes Nifty return, VIX, and recent IPO average to fixed values and retains them on any market-data error. At :431-467, missing issue size, fresh issue percentage, OFS percentage, and subscription values are replaced with fixed defaults or zeroes before scoring.

**Impact:** The preview can present a model estimate based partly on invented inputs while giving users no visible indication of which values are fallback values. This is particularly misleading for a financial-decision support product.

**Recommendation:** Do not score when required live inputs are unavailable, or mark the output prominently as an incomplete, non-actionable estimate. Display every fallback value and its source state, and require an explicit user confirmation before scoring with defaults.

### Medium — A08: CI automatically promotes models despite the stated governance policy

**Evidence:** app/main.py:363-365 says automatic model promotion is strictly disabled in CI and requires manual authorization. In contrast, .github/workflows/monthly_retrain.yml:39-45 runs promotion and executes python -m opi.retrain --execute. opi/retrain.py:624-641 changes the active champion and writes the registry when the criteria pass.

**Impact:** Production champion selection can change in scheduled CI without the manual authorization represented in the UI. This is a governance and operational-control mismatch.

**Recommendation:** Remove --execute from scheduled workflows, or require an environment approval/manual dispatch before the registry change and push. Align the UI policy language with the actual enforcement mechanism.

### Medium — A09: Forward MAE reporting discards valid Tier 2b evidence

**Evidence:** scripts/forward_mae.py:45-59 skips every JSON file whose name contains tier2b. However, opi/actuals.py:1401-1427 writes a primary Tier 2b manifest with verification_status set to VERIFIED_TIER2B_DUAL_SOURCE. When no remaining manifest is found, forward_mae.py:82-91 reconstructs the opening price from the reported gain instead.

**Impact:** Valid dual-source outcomes are omitted or reported with reconstructed values and incomplete provenance, biasing the forward-performance report.

**Recommendation:** Select evidence by explicit verification status and manifest schema rather than filename. Include the Tier 2b primary manifest and use its official opening price and source path.

### Medium — A10: Historical market-data scoring fails before 2026-08-01

**Evidence:** scripts/score_ipo.py:37-53 always downloads market history beginning on 2026-08-01, even when as_of_date is earlier. For earlier dates, the slices at :46-53 can be empty and their final-row access raises an index error.

**Impact:** Historical backtests and scoring before the hard-coded date are unavailable or fail unpredictably, while the IPO master covers much older listings.

**Recommendation:** Derive the download start date from as_of_date, with enough prior trading days for the 30-day return. Validate nonempty market frames and return a controlled missing-data result rather than indexing an empty frame.

### Medium — A11: requirements.lock is not a reproducible, hash-verified lockfile

**Evidence:** requirements.lock pins selected direct dependencies but omits required transitive packages, including packages needed by Streamlit, Pydantic, and yfinance. The workflows install it with pip install -r requirements.lock, for example .github/workflows/monthly_retrain.yml:34-37, without --require-hashes.

**Impact:** CI can resolve different transitive versions over time. A run called locked can therefore be nonreproducible, and dependency supply-chain controls are weaker than the file name suggests.

**Recommendation:** Generate a complete transitive lock for Python 3.11 with hashes and install it using pip --require-hashes. Keep an intentionally unpinned canary workflow separate from governed CI.

### Low — A12: Champion artifact hash is recorded but never verified before deserialization

**Evidence:** model/registry.json:8-15 records the active champion SHA-256. opi/score.py:118-138 selects that artifact and immediately calls joblib.load without comparing its bytes to the registry hash. In contrast, opi/log.py:286-293 verifies the SHA-256 for shadow artifacts before loading them.

**Impact:** Artifact corruption or supply-chain tampering can go undetected before a pickle-compatible joblib object is loaded. The security review did not classify this as independently exploitable because no lower-trust artifact-write path was established in the source, but it is a correctness and integrity-control gap.

**Recommendation:** Verify the active artifact hash before every load, fail closed on mismatch, and remove the implicit fallback to a different artifact unless it is separately integrity-checked and explicitly authorized.

### Low — A13: Opening the dashboard triggers a live research run without an Analyze click

**Evidence:** app/main.py:115 runs execute_research_run when candidate_schema is absent, which is true for a new session, even if analyze_btn is false. The text at :105-112 suggests that a user should enter a company and use the Analyze IPO button.

**Impact:** A page visit can consume LLM/API quota, perform external requests, and write research files unexpectedly. Unhandled exception types outside the three listed at :127 can also break initial page rendering.

**Recommendation:** Initialize the page without research activity and call the agent only when Analyze IPO is clicked. Catch and render unexpected operational errors without retaining partial state.

## Validation performed

- Python syntax compilation completed successfully for the active application, script, Catalyst, and skill Python sources.
- Static source tracing was used for the findings above; no external websites or live production endpoints were contacted.
- A standard security source scan completed and confirmed A05 as a medium-severity SSRF finding.
- The local pytest run did not reach test execution: 52 collection errors occurred because the current Python environment lacks project dependencies such as pandas, numpy, joblib, requests, and streamlit. This is a local verification limitation, not itself proof of an application defect.
- Git diff whitespace checks passed before this report was added.

## Suggested remediation order

1. A01, A02, A03, and A04: protect model validity, outcome provenance, and published metrics.
2. A05: close the untrusted URL fetch path.
3. A06 through A11: correct data provenance, preview behavior, governance, evaluation coverage, and reproducibility.
4. A12 and A13: complete integrity and UX hardening.

## Audit limitations

This was a source-level audit of the checked-out revision. It did not include a deployed-environment configuration review, live exploit attempts, private source websites, credentials, or a fully installed test environment. Findings should be fixed and then verified with a Python 3.11 environment built from a complete dependency lock.
