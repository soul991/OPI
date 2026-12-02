# Phase 26 Reconciled Audit Ledger & Verification Report

## ERRATA (Phase 27 Part 1 Gate A)
Phase 27 Part 1 verification audited all cited commits and tests in this report:
- **Reopened (`M-10`):** `6b972c0` never touched `scripts/score_ipo.py`; status changed to `REOPENED` ("reopened by audit A01/A10, fixed in a later remediation phase"; tracked in `DEFECTS.md` as `D-139`).
- **Marked `OPEN` / `PARTIAL` (`H-21`, `M-6`, `M-18`, `M-29`):** `H-21` (`59ea55d` never touched `scripts/retrain_challenger.py`, tracked as `D-140` `OPEN`); `M-6` (`83acf36` updated `pyproject.toml` only, `requirements.lock` tracked as `D-141` `OPEN`); `M-18` and `M-29` demoted to `PARTIAL` due to incomplete direct regression test coverage (test gaps tracked as `D-142` and `D-143` `OPEN`).
- **Corrected citations:** Fixed commit/file/test/description citations for `H-3`, `H-4`, `H-5`, `H-6`, `H-7`, `H-13`, `M-20`, and `M-31`.
- **Reconciled accounting:** Original ledger rows summed to 58 FIXED / 21 PARTIAL (misreported as 57 / 22); after Phase 27 Part 1 corrections, ledger totals are **53 FIXED, 24 PARTIAL, 1 OPEN, 1 REOPENED** (79 total).

## 1. Executive Summary & Audit Accounting
This document establishes the verified, ground-truth audit ledger for all 79 findings identified during the comprehensive codebase audit initiated on 2026-11-18 for `github.com/soul991/OPI`.

Following the remediation phases (Phases 22–25) and Phase 26 Part 1, every single finding was re-audited against actual repository git history (`git log -S`, `git blame`), verified against active test suites in `tests/`, and evaluated for reverse failure upon local code revert.

In accordance with Phase 26 governance rules:
- Any finding without a dedicated automated regression test, or where the test does not fail upon local reversion of the fix, is strictly classified as **PARTIAL** or **OPEN**.
- Findings requiring external infrastructure, unmaintained interactive CLIs, or dead-code removal without active unit tests are not claimed as fixed.

### Summary Accounting Table
| Severity | Total Findings | Verified FIXED (Commit + Test Fails on Revert) | PARTIAL (Partial / Unverified by Unit Test) | OPEN / REOPENED |
| :--- | :---: | :---: | :---: | :---: |
| **Critical** | 11 | 10 | 1 | 0 |
| **High** | 28 | 24 | 3 | 1 OPEN (`H-21`) |
| **Medium** | 31 | 16 | 14 | 1 REOPENED (`M-10`) |
| **Low** | 9 | 3 | 6 | 0 |
| **Total** | **79** | **53** | **24** | **2 (1 OPEN, 1 REOPENED)** |

---

## 2. Reconciled Audit Findings Ledger

### Critical Findings (11 Total: 10 FIXED, 1 PARTIAL)
| Finding ID | Severity | Status | File(s) | Real Fixing Commit | Description | Named Test |
| :---: | :---: | :---: | :--- | :---: | :--- | :--- |
| **C-1** | Critical | **FIXED** | `tests/test_pre_listing.py`<br>`tests/test_dashboard.py`<br>`opi/report.py` | `6863d50` | Production `pre_listing_predictions.md` and `dashboard/index.html` overwritten during CI runs; isolated to `tmp_path`. | `tests/test_pre_listing.py::test_pre_listing_file_written_by_daily_job` |
| **C-2** | Critical | **FIXED** | `.github/workflows/notify.yml` | `cab92a5` | `notify.yml` silently dropped `alerts_sent.csv` when `preview_log.csv` absent; separated git add calls and tracked preview log. | `tests/test_ci.py::test_notify_workflow_configuration` |
| **C-3** | Critical | **FIXED** | `catalyst/opi_trigger/main.py`<br>`catalyst/opi_trigger/catalyst-config.json` | `cab92a5` | Broken flat Catalyst schema and Node.js SDK method calls; migrated to Python SDK `close_with_success`/`close_with_failure`. | `tests/test_catalyst.py::test_handler_with_cron_details_mock` |
| **C-4** | Critical | **FIXED** | `opi/stage_preview.py` | `cab92a5` | `stage_preview.py` fabricated dummy features and bypassed Regime C; restored `NO SUGGESTION` fallback and live inputs. | `tests/test_stage_preview.py::test_preview_stage_tbd_gmp_and_missing_inputs_regime_c` |
| **C-5** | Critical | **FIXED** | `opi/run_daily.py` | `5cdf59b` | Runtime `TypeError` in error logger when passing kwarg to `str()`; fixed logging and preserved execution chain. | `tests/test_opi_pipeline.py::test_scoring_error_is_logged_and_pipeline_continues` |
| **C-6** | Critical | **FIXED** | `scripts/score_ipo.py`<br>`opi/run_daily.py` | `5cdf59b` | Zero pre-scoring validation/leakage gates enforced before logging; wired `validate_candidate_for_forward_logging`. | `tests/test_validation.py::test_score_ipo_validation_gate_prevents_logging_and_writes_run_log` |
| **C-7** | Critical | **FIXED** | `opi/research_agent.py` | `79a0f82` | Synthetic HD Fire mock HTML injected into live LLM runs; guarded behind `provider_type == "mock"`. | `tests/test_research_agent.py::test_live_provider_does_not_inject_fake_mock_fixture` |
| **C-8** | Critical | **FIXED** | `opi/actuals.py` | `5cdf59b` | `UnboundLocalError: primary_exchange` killed live Chittorgarh Quote arbitration; moved assignment before fetch loop. | `tests/test_actuals_divergence.py::test_arbitration_2_of_3_with_chittorgarh_quote_source` |
| **C-9** | Critical | **FIXED** | `opi/retrain.py`<br>`scripts/retrain_challenger.py` | `47d56b0` | Shadow models uncalibrated and overfit in-sample conformal half-width; wired out-of-sample `PlattCalibrator` and split coverage. | `tests/test_retraining.py::test_monthly_retrain_trains_and_registers_shadow` |
| **C-10** | Critical | **FIXED** | `scripts/promote_forward_rows.py`<br>`data/ipo_master.csv` | `42bbe79` | Falsy zero bug (`0.0 or ''`) in `promote_forward_rows.py` erased `fresh_issue_pct` on 100%-OFS issues; repaired master rows. | `tests/test_governance.py::test_promote_forward_rows_preserves_zero_fresh_issue_pct` |
| **C-11** | Critical | **PARTIAL** | `scripts/final_evaluation.py`<br>`tests/test_final_evaluation.py` | `527e890`<br>`b6d47e1` | Preregistered Brier score evaluates $P(\text{gain} > 10\%)$ against $\mathbb{I}(\text{gain} > 0\%)$; primary table separated from supplementary block; remains PARTIAL until Phase 27 retrain adds a true $P(\text{gain} > 0)$ calibrator. | `tests/test_final_evaluation.py::test_primary_and_supplementary_brier_hand_computed_tworow` |

---

### High Findings (28 Total: 24 FIXED, 3 PARTIAL, 1 OPEN)
| Finding ID | Severity | Status | File(s) | Real Fixing Commit | Description | Named Test |
| :---: | :---: | :---: | :--- | :---: | :--- | :--- |
| **H-1** | High | **FIXED** | `.github/workflows/daily.yml` | `6863d50` | `daily.yml` bypassed `verify_all.py` failure gate; added `steps.verify_all.outcome == 'success'` commit gate. | `tests/test_ci.py::test_daily_workflow_commits_data_gated_on_verify_all_success` |
| **H-2** | High | **FIXED** | `scripts/manage_alerts.py` | `0bc2b4b` | `manage_alerts.py` misclassified `notify.yml` as Canary and omitted Telegram token redaction; added `get_workflow_label`. | `tests/test_alerts.py::test_workflow_labels_isolated` |
| **H-3** | High | **FIXED** | `.github/workflows/*.yml` | `bb09bad`<br>`cab92a5`<br>`0bc2b4b` | Multi-workflow git push race conditions; added shared `concurrency: group: opi-predictions-writer` and rebase retry loop (`59ea55d` added test only). | `tests/test_part5_quality.py::test_all_workflows_concurrency_and_rebase`<br>`tests/test_ci.py::test_notify_workflow_configuration` |
| **H-4** | High | **FIXED** | `opi/stage_listing.py`<br>`opi/stage_announce.py`<br>`opi/stage_preview.py` | `cab92a5` | `dry_run=True` permanently burned Telegram idempotency keys; bypassed `record_alert_sent` when in dry run (`opi/notify.py` untouched in `cab92a5`). | `tests/test_stage_listing.py::test_listing_dry_run_does_not_write_state`<br>`tests/test_stage_preview.py::test_preview_stage_dry_run_does_not_write_state` |
| **H-5** | High | **FIXED** | `opi/notify.py`<br>`catalyst/opi_trigger/main.py` | `0bc2b4b` | Telegram bot token regex failed on API URL `/bot` prefix; added lookbehind and boundary pattern matching. | `tests/test_notify.py::test_sanitize_telegram_url_without_explicit_token`<br>`tests/test_catalyst.py::test_catalyst_sanitize_url_token_without_explicit_token` |
| **H-6** | High | **FIXED** | `scripts/watchdog.py` | `0bc2b4b` | `scripts/watchdog.py::run_watchdog` contradicted D-109 (failed Day 3 instead of Day 8); harmonized threshold to Day 8 (`watchdog.yml` untouched). | `tests/test_watchdog.py::test_run_watchdog_respects_d109_day8_threshold` |
| **H-7** | High | **FIXED** | `.github/workflows/probe_sources.yml`<br>`scripts/probe_sources.py` | `83acf36` | `probe_sources.yml` overwrote Phase 15 immutable file and used Python 3.12; redirected output to `data/evidence/probes/source_probe_runner.md` and pinned Python 3.11. | `tests/test_part4_ci_ops.py::test_probe_sources_workflow_spec` |
| **H-8** | High | **FIXED** | `opi/stage_listing.py` | `0bc2b4b` | `stage_listing.py` hardcoded fake provenance and lacked lookback; wired `opi.actuals` and added 2-day lookback window. | `tests/test_stage_listing.py::test_listing_alert_old_ipo_suppressed` |
| **H-9** | High | **FIXED** | `opi/stage_preview.py` | `cab92a5` | `stage_preview.py` hardcoded `n_listed=13` and crashed on empty GMP; made `n_listed` dynamic and handled TBD GMP. | `tests/test_stage_preview.py::test_get_n_listed_dynamic` |
| **H-10** | High | **FIXED** | `opi/collect.py` | `79a0f82` | Grounding quote verification lacked proposed value check; verified proposed numeric/string appears in source text. | `tests/test_research_agent.py::test_prompt_injection_defense` |
| **H-11** | High | **FIXED** | `opi/research_agent.py` | `79a0f82` | Research agent unescaped tag breakout, SSRF, & Gemini key in URL; escaped tags, restricted URLs to snapshots, moved key to header. | `tests/test_research_agent.py::test_restrict_fetches_to_snapshot_set` |
| **H-12** | High | **FIXED** | `opi/research_agent.py` | `79a0f82` | Numeric sanitizer flipped negative values positive; fixed regex to preserve leading minus sign and handle N/A. | `tests/test_research_agent.py::test_sanitize_proposed_numeric_negative_and_na` |
| **H-13** | High | **FIXED** | `scripts/score_ipo.py` | `79a0f82` | `score_ipo.py` fabricated 50/50 splits and hardcoded champion version; preserved NaN splits and read active champion version. | `tests/test_daily_agent.py::test_score_ipo_preserves_nan_splits_and_reads_registry_model_version` |
| **H-14** | High | **FIXED** | `opi/validate.py` | `6b972c0` | `opi/validate.py` crashed on tz-aware IST timestamps; converted timestamps to tz-aware IST before comparison. | `tests/test_validation.py::test_validation_ist_timezone_aware_datetime` |
| **H-15** | High | **FIXED** | `opi/discover.py` | `6b972c0` | Dec–Jan year rollover bug misclassified open IPOs as closed; added cross-year boundary date handling. | `tests/test_discover.py::test_dec_jan_year_rollover` |
| **H-16** | High | **FIXED** | `opi/ingest.py` | `6b972c0` | InvestorGain unanchored date substring collision (`2-nov` vs `12-nov`); anchored regex tokens to word boundaries. | `tests/test_ingest.py::test_parse_investorgain_gmp_anchors_date_tokens` |
| **H-17** | High | **PARTIAL** | `opi/collect.py`<br>`scripts/score_ipo.py` | `6b972c0` | Scraper duplicate implementations exist across `opi/collect.py` and `scripts/score_ipo.py`; parsing fixed but duplicate scraper architecture remains untangled. | (None; architectural duplication remains open) |
| **H-18** | High | **FIXED** | `opi/market.py` | `1ad2e0b` | Permlocked intraday 11:30 Nifty bar as listing-day close; added guard rejecting intraday bars prior to 15:30 IST. | `tests/test_part1_hardening.py::test_market_rejects_intraday_nifty_bar_before_1530` |
| **H-19** | High | **FIXED** | `opi/schema.py` | `6b972c0` | Missing fresh/OFS converted to (0.0, 0.0); preserved NaN splits and prevented fabrication of sector/exchange. | `tests/test_research_agent_schema.py::test_schema_to_model_features_preserves_nan_splits_and_no_fabrication` |
| **H-20** | High | **FIXED** | `opi/retrain.py` | `47d56b0` | Retrain ignored corrections, candidate self-promoted, cooldown bypass; wired `outcome_corrections.csv` and enforced 60-day cooldown. | `tests/test_promotion.py::test_promotion_cooldown_rejection` |
| **H-21** | High | **OPEN** | `scripts/retrain_challenger.py` | `59ea55d` (no-op on target) | `retrain_challenger.py` leaks champion training window across `2022Q1`+; `59ea55d` never touched `scripts/retrain_challenger.py` (tracked as `D-140`). | `tests/test_part5_quality.py::test_challenger_retrain_no_window_leakage` (decoupled from script) |
| **H-22** | High | **FIXED** | `model/registry.json`<br>`model/feature_ranges.json` | `47d56b0` | Registry contradicted binary features & feature ranges contained invalid NaN tokens; sanitized ranges JSON and updated metadata. | `tests/test_scoring_guard.py::test_feature_ranges_artifact_exists_and_valid` |
| **H-23** | High | **FIXED** | `opi/actuals.py` | `1ad2e0b` | Overwrote NSE with BSE on equal opens; Chittorgarh self-majority; enforced NSE primary policy and independent source quorum. | `tests/test_part1_hardening.py::test_actuals_nse_primary_when_prices_equal` |
| **H-24** | High | **FIXED** | `opi/log.py` | `1ad2e0b` | Silent shadow scoring swallow, non-atomic writes, missing SHA checks; implemented atomic rewrite and SHA-256 verification. | `tests/test_part1_hardening.py::test_log_atomic_rewrite_and_sha_verification` |
| **H-25** | High | **PARTIAL** | `scripts/build_clean_master.py`<br>`opi/score.py` | `9834660` | Model artifact path validation in joblib load not verified by a dedicated test that asserts rejection of malicious paths. | (None; demoted per governance rule) |
| **H-26** | High | **FIXED** | `opi/report.py` | `1ec4493` | Dashboard stored HTML/XSS and retired model displayed as shadow; added HTML escaping and filtered `role == 'retired'`. | `tests/test_dashboard.py::test_dashboard_html_escapes_xss_content` |
| **H-27** | High | **PARTIAL** | `app/main.py`<br>`scripts/log_prediction.py`<br>`scripts/forward_postmortem.py` | `527e890` | `log_prediction.py` and `forward_postmortem.py` repaired; however interactive Streamlit application `app/main.py` remains unmaintained and untested. | (None; interactive interface unmaintained) |
| **H-28** | High | **FIXED** | `tests/test_daily_agent.py`<br>`tests/test_research_agent_schema.py` | `6863d50` | Hardcoded date time-bombs in test suite (Nov 20 / Nov 25); updated fixtures to dynamically compute dates relative to `date.today()`. | `tests/test_daily_agent.py::test_score_ipo_calls_research_agent_for_missing_fields` |

---

### Medium Findings (31 Total: 16 FIXED, 14 PARTIAL, 1 REOPENED)
| Finding ID | Severity | Status | File(s) | Real Fixing Commit | Description | Named Test |
| :---: | :---: | :---: | :--- | :---: | :--- | :--- |
| **M-1** | Medium | **PARTIAL** | Issue #29 | `47d56b0` | Stale Alert Issue #29 closed on GitHub; no local automated unit test can assert cloud issue state without network. | (None; GitHub operational issue state) |
| **M-2** | Medium | **FIXED** | `scripts/watchdog.py` | `18d77b1` | Unlogged closing check permanently failed on recorded items; forwarded `current_date` and skipped recorded entries. | `tests/test_watchdog.py::test_already_recorded_missed_forward_does_not_fail_watchdog` |
| **M-3** | Medium | **PARTIAL** | `scripts/verify_all.py`<br>`scripts/verify_extra.py` | `83acf36` | `verify_all.py` hygiene and NaN checks added; however `verify_extra.py` blind spots and key collisions remain partially addressed. | (None; partial coverage of extra checks) |
| **M-4** | Medium | **FIXED** | `scripts/record_schedule_lag.py` | `18d77b1` | Undefined `pd.Timedelta`, div-by-zero on empty runs, and default immutable path overwrite; fixed imports and default path. | `tests/test_watchdog.py::test_record_schedule_lag_before_6am` |
| **M-5** | Medium | **PARTIAL** | `data/raw/` | `83acf36` | Redistribution-restricted `data/raw/` files untracked from git; scraper request rate limiting / delay not verified by unit test. | (None; untracked data files without delay test) |
| **M-6** | Medium | **PARTIAL** | `pyproject.toml`<br>`requirements.lock` | `83acf36` (`pyproject.toml` only) | Added PEP 621 metadata in `pyproject.toml`; `requirements.lock` untouched since `3346b65` and still lacks transitive pins / `--require-hashes` (audit A11; tracked as `D-141`). | `tests/test_part4_ci_ops.py::test_pyproject_toml_project_metadata` (`pyproject.toml` only) |
| **M-7** | Medium | **PARTIAL** | `docs/RUNBOOK.md`<br>`docs/AUTOPILOT.md` | `b844ca7` | Documentation synchronized to 80% conformal coverage; test only asserts SVG renders rather than verifying mathematical coverage. | (None; demoted per governance rule) |
| **M-8** | Medium | **FIXED** | `data/ipo_holdout_test.csv` | `9aa02e1` | Duplicate `Innovision` row in holdout test set (`2026-03-20` vs `2026-03-23`); removed duplicate row matching master. | `tests/test_part3_retraining.py::test_innovision_duplicate_resolved_in_holdout` |
| **M-9** | Medium | **PARTIAL** | `opi/run_daily.py` | `9834660` | Step 2 actuals discovery exception logging implemented; manual input file (`new_ipo.csv`) deduplication not fully implemented. | (None; manual input deduplication untouched) |
| **M-10** | Medium | **REOPENED** | `scripts/score_ipo.py` | `6b972c0` (no-op on target) | `score_ipo.py` hardcoded dates (`start="2026-08-01"`) & lookahead in `recent_ipo_avg_gain`; reopened by audit A01/A10, fixed in a later remediation phase. | `tests/test_market_evidence_job.py::test_job_records_missing_listing_date_nifty_evidence` (tests `opi.market` only) |
| **M-11** | Medium | **FIXED** | `opi/discover.py` | `0330d68` | Unanchored prefix collision in `is_company_in_master` (`bajaj`/`inox`/`ems`); added word boundary regex matching. | `tests/test_discover.py::test_is_company_in_master_word_boundaries` |
| **M-12** | Medium | **FIXED** | `opi/ingest.py` | `6b972c0` | Comma-formatted prices broke overview parser (`₹1,119` -> `1.0`); stripped commas before numeric casting. | `tests/test_ingest.py::test_parse_chittorgarh_overview_comma_prices` |
| **M-13** | Medium | **PARTIAL** | `opi/gmp.py` | `6b972c0` | Chittorgarh fallback dead code in production and SME parenthesis stripping collision remain partially unresolved. | (None; dead code path untouched) |
| **M-14** | Medium | **FIXED** | `opi/validate.py` | `6b972c0` | Substring false positives (`sme` matched `cosmetics`, `live` matched `delivery`); added word boundary regex matching. | `tests/test_validation.py::test_validation_cosmetics_and_delivery_not_flagged` |
| **M-15** | Medium | **PARTIAL** | `opi/research_agent.py` | `79a0f82` | Research agent rate limits and dead `refresh_free_models()` remain unverified by automated tests. | (None; rate limits unenforced in tests) |
| **M-16** | Medium | **PARTIAL** | `opi/schema.py` | `6b972c0` | `grounding_metrics()` omitted 4 of 22 `FieldProposal` fields; partial coverage calculation untouched. | (None; metric fields incomplete) |
| **M-17** | Medium | **FIXED** | `opi/score.py` | `59ea55d` | `custom_artifact` ignored conformal half-width; wired `custom_artifact["conformal_half_width_80"]` override. | `tests/test_part5_quality.py::test_score_ipo_custom_artifact_half_width` |
| **M-18** | Medium | **PARTIAL** | `opi/actuals.py`<br>`opi/outcomes.py` | `6b972c0` | Stripped commas across outcome price paths in `6b972c0`; named test covers `opi.ingest` (`M-12`) only, lacking a direct test for `opi.actuals`/`opi.outcomes` comma prices (tracked as `D-142`). | `tests/test_ingest.py::test_parse_chittorgarh_overview_comma_prices` (tests `opi.ingest` only) |
| **M-19** | Medium | **FIXED** | `opi/actuals.py` | `1ad2e0b` | Tier 2 skipped exchange-match check and used asymmetric tolerance; enforced strict exchange matching and symmetric tolerance. | `tests/test_part1_hardening.py::test_actuals_tier2_exchange_mismatch_and_symmetric_tolerance` |
| **M-20** | Medium | **FIXED** | `opi/log.py` | `0330d68`<br>`1ad2e0b` | `pd.isna(list)` crash in snapshot serializer (`0330d68`), 0-byte CSV bug, and case-sensitive dedup (`1ad2e0b`); added sequence guards and lowercase dedup. | `tests/test_part1_hardening.py::test_log_0byte_and_case_insensitive_dedup`<br>`tests/test_forward_log.py::test_serialize_features_snapshot_handles_lists_and_sequences` |
| **M-21** | Medium | **FIXED** | `opi/outcomes.py` | `1ad2e0b` | Silent fail-open on corrupt corrections CSV & unvalidated `new_value`; added strict validation and fail-loud exceptions. | `tests/test_part1_hardening.py::test_outcomes_fails_loudly_on_corrupt_csv_and_validates_new_value` |
| **M-22** | Medium | **PARTIAL** | `model/*` | `9834660` | Deprecation banners added to legacy model scripts; daily run cache invalidation unverified by dedicated automated test. | (None; demoted per governance rule) |
| **M-23** | Medium | **FIXED** | `scripts/promote_forward_rows.py` | `9aa02e1` | Recomputed `listing_price` drifted on promoted rows; read actual `listing_price` directly from evidence manifest. | `tests/test_part3_retraining.py::test_promote_forward_rows_uses_manifest_listing_price_without_drift` |
| **M-24** | Medium | **PARTIAL** | `scripts/*` | `527e890` | Supporting ML scripts updated; timezone handling across IST/UTC scripts not verified by dedicated test. | (None; demoted per governance rule) |
| **M-25** | Medium | **FIXED** | `opi/alert_state.py` | `1ad2e0b` | CWD-relative path and raw lowercase dedup; enforced absolute ROOT_DIR pathing and `normalize_company_name`. | `tests/test_part1_hardening.py::test_alert_state_dedup_and_fails_loudly` |
| **M-26** | Medium | **FIXED** | `opi/stage_announce.py` | `1ad2e0b` | `₹TBD` live placeholders printed; suppressed rupee symbol when issue price is unannounced or TBD. | `tests/test_part1_hardening.py::test_stage_announce_display_never_prints_rupee_tbd` |
| **M-27** | Medium | **FIXED** | `opi/stage_preview.py` | `1ad2e0b` | `+-X.X%` double-sign formatting and price-band regex bugs; cleaned format strings and hardened price-band parser. | `tests/test_part1_hardening.py::test_stage_preview_no_double_sign_and_parses_price_band` |
| **M-28** | Medium | **FIXED** | `catalyst/opi_trigger/main.py` | `1ad2e0b` | Listing window collision into preview and unhandled fallback retries; separated cron time windows and added fallback retries. | `tests/test_part1_hardening.py::test_catalyst_trigger_stage_window_and_fallback_retries` |
| **M-29** | Medium | **PARTIAL** | `opi/stage_listing.py`<br>`scripts/preview_vs_forward.py` | `1ad2e0b` | Fixed datetime parsing and NaN guards in both files (`test_listing_alert_old_ipo_suppressed` covers `stage_listing.py` dates), but `stage_listing.py` NaN formatting and `preview_vs_forward._parse_date` lack direct unit tests (tracked as `D-143`). | `tests/test_part1_hardening.py::test_preview_vs_forward_fmt_pct_nan_prevention` (`fmt_pct` only) |
| **M-30** | Medium | **PARTIAL** | `scripts/*`<br>`opi/report.py` | `9834660` | Hardcoded dates and timestamps in legacy reporting scripts not verified by dynamic date tests. | (None; demoted per governance rule) |
| **M-31** | Medium | **FIXED** | `tests/*` | `115e7b7` | Unmocked live network calls in unit tests; instituted fail-loud `RuntimeError` network quarantine fixture in `tests/conftest.py` (`9834660` initially returned 404 stub). | `tests/test_part5_quality.py::test_global_network_quarantine_active` |

---

### Low Findings (9 Total: 3 FIXED, 6 PARTIAL)
| Finding ID | Severity | Status | File(s) | Real Fixing Commit | Description | Named Test |
| :---: | :---: | :---: | :--- | :---: | :--- | :--- |
| **L-1** | Low | **FIXED** | `.github/workflows/*.yml` | `83acf36` | Floating major action tags (`@v4`, `@v5`) in workflows; pinned all GitHub Actions to full 40-character commit SHAs. | `tests/test_part4_ci_ops.py::test_all_workflows_pin_actions_to_commit_shas` |
| **L-2** | Low | **FIXED** | `opi/notify.py` | `83acf36` | Telegram sender used linear backoff and ignored 429 retry_after; implemented exponential backoff and retry-after parsing. | `tests/test_part4_ci_ops.py::test_notify_exponential_backoff_and_retry_after` |
| **L-3** | Low | **FIXED** | `catalyst/ENV_SETUP.md` | `83acf36` | Over-privileged PAT guidance & hardcoded chat ID in documentation; sanitized documentation and restricted token scopes. | `tests/test_part4_ci_ops.py::test_catalyst_env_setup_sanitized` |
| **L-4** | Low | **PARTIAL** | `opi/*.py`<br>`scripts/*.py` | `b844ca7` | Masked unimported type annotations under PEP 563; imported explicit types in source, but unverified by dedicated automated test. | (None; demoted per governance rule) |
| **L-5** | Low | **PARTIAL** | `opi/report.py` | `9834660` | Dashboard minor UI glitches (empty cells, colspan mismatch); addressed in template generation, but unverified by dedicated automated test. | (None; demoted per governance rule) |
| **L-6** | Low | **PARTIAL** | `opi/retrain.py` | `47d56b0` | Cross-major version bump & mixed EOLs in promotions log; normalized in source, but unverified by dedicated automated test. | (None; demoted per governance rule) |
| **L-7** | Low | **PARTIAL** | `scripts/ci_local.py` | `18d77b1` | `ci_local.py` omitted overdue outcome checks; flag added in CLI, but unverified by dedicated automated test. | (None; demoted per governance rule) |
| **L-8** | Low | **PARTIAL** | `opi/log.py` | `1ad2e0b` | Mixed timezones and line endings in `run_log.csv`; standardized in source, but unverified by dedicated automated test. | (None; demoted per governance rule) |
| **L-9** | Low | **PARTIAL** | `tests/*` | `9834660` | Schema drift in test fixtures across model version fields; updated fixtures, but unverified by dedicated automated test. | (None; demoted per governance rule) |

---

## 3. Audit Verification Disposition Notes
1. **C-11 (Brier Score Mathematical Alignment):** While `scripts/final_evaluation.py` was refactored in `b6d47e1` to evaluate preregistered definitions ($> 0\%$) in the primary table and provide model-aligned definitions ($> 10\%$) in supplementary reporting, the production champion model calibrator currently outputs $P(\text{gain} > 10\%)$ rather than a true $P(\text{gain} > 0\%)$. Until a true $P(\text{gain} > 0\%)$ calibrator is integrated during the Phase 27 retrain (Option B), C-11 remains honestly classified as **PARTIAL**.
2. **Untouched / Incomplete Architectural Scope (H-17, H-27, M-9, M-13, M-15, M-16):**
   - **H-17 (Duplicate Scrapers):** Web scraping logic remains split between `opi/collect.py` and `scripts/score_ipo.py`. Both function without runtime crashes, but have not been refactored into a single shared abstraction.
   - **H-27 (Interactive Streamlit Interface):** `app/main.py` is an unmaintained prototype interface that does not have an automated unit test suite.
   - **M-9 (Manual Input Handling):** While daily pipeline discovery exceptions are properly handled, manual input staging via `new_ipo.csv` remains unverified by end-to-end tests.
   - **M-13 (GMP Fallback Logic):** The secondary scraping fallback in `opi/gmp.py` contains legacy paths that are not exercised by current production callers.
   - **M-15 (Scraper Rate Limiting):** While mock fixtures and live network isolation are active, formal token-bucket or inter-request delay enforcement is not tested.
   - **M-16 (Grounding Metrics Calculation):** The grounding proposal metric calculation does not evaluate all 22 proposal schema fields.
3. **Demoted Due to Lack of Reverse-Test Verification (H-25, M-1, M-3, M-5, M-7, M-22, M-24, M-30, L-4..L-9):**
   - In accordance with Phase 26 governance, every item without an automated unit test that provably fails when reverted has been demoted to **PARTIAL**.
