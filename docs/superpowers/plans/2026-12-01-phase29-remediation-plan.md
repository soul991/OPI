# Phase 29 Remediation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or parallel `/swarm` isolated `workspace:"share"` worktrees with non-overlapping file ownership. Follow Red -> Green TDD. Use `/opt/anaconda3/bin/python` for every command.

**Goal:** Complete Phase 28 Part 1 verification hardening and remediate `A03` (`D-150`, `D-151` protection), `A05`, `A08` (`D-156`), `A12`, and `A13` cleanly on `phase-29-remediation-3`.

**Architecture:** Parallelize disjoint subsystems across two waves (`A03` immutability + `A05` core SSRF guard + `A12` model SHA verification in Wave B; `A08` workflow/CLI gating + `A05` `actuals.py` wiring + `A13` Streamlit UI hardening in Wave C) after landing all Part 1 fixes and exact `phase29-gate-a` / `phase29-preregistration` commits first.

**Tech Stack:** Python 3.11/3.14, pytest, Streamlit AppTest, requests, yfinance, GitHub Actions YAML.

**Spec:** `docs/superpowers/specs/2026-12-01-phase29-remediation-design.md`

## Global Constraints

- Interpreter: always `/opt/anaconda3/bin/python` (never `/opt/homebrew/bin/pytest`).
- Git order (`scripts/verify_all.py`): Part 1 fixes precede exact `"phase29-gate-a"` and `"phase29-preregistration"` commits; all `"(phase29)"` commits come strictly after both.
- Protected files: never edit `data/`, legacy files in `data/evidence/`, or `phases/Phase 13/preregistration_final_eval.md`. Never merge to `main`, run `opi.retrain --execute` on production data, or promote models.
- Hygiene: zero absolute file-URI or local user-home paths anywhere in tracked repo files.
- Scope carve-out (`A05`): `yfinance` calls in `scripts/score_ipo.py` and `opi/market.py` are out of scope for `opi/net_guard.py` and must remain untouched.

## Review Focus

- **Offline test compatibility:** `tests/conftest.py` quarantines `requests.get` & `socket.create_connection`; external allowlisted hosts must resolve cleanly in offline test mode unless `socket.getaddrinfo` is explicitly overridden, and `_FakeResp` / `MagicMock` test doubles lack `iter_content` or boolean `is_redirect` so `guarded_get` must check `status_code in (301, 302, 303, 307, 308)` and handle missing `iter_content` cleanly.
- **DNS rebinding + IPv4-mapped IPv6:** `net_guard` must inspect every resolved address (unwrapping `ip.ipv4_mapped`), re-resolve around connection before reading body bytes, and verify redirect `Location` targets per hop (`max 3`).
- **A01 `dry_run=True` bypass:** `score_and_log_ipo` and `run_preview_stage` must reject `close_date > today_ist` / `as_of_date > today_ist` BEFORE `ingest_ipo_data` or `get_market_data`, even under `dry_run=True`.
- **A08 workflow test assertions:** `tests/test_ci.py`, `tests/test_part4_ci_ops.py`, `tests/test_part5_quality.py`, `tests/test_retraining.py`, and `tests/test_workflow_entrypoints.py` enforce pinned action SHAs, `requirements.lock`, off-peak cron, shared `opi-predictions-writer` concurrency, `gh pr create` presence, `--help` executability, and `pytest` + `verify_all.py`.
- **A12 retired vs active registry entries:** `model/registry.json` already holds `sha256` on all 3 entries (`v4.1.0-202611` is `role: "retired"` with no file on disk); never fabricate missing hashes and fail closed whenever an active/shadow/candidate artifact lacks `sha256` or mismatches.

---

## Wave Plan & Tasks

### Task 1 (Wave A): Part 1 Date, Logging & Doc Fixes (Before Gate A)
- **Files:** `phases/Phase 28/1_planning_and_goals.md`, `scripts/score_ipo.py`, `opi/stage_preview.py`, `opi/run_daily.py`, `tests/test_score_ipo_leakage_and_market.py`, `phases/Phase 29/prev_phase_check.md`, `DEFECTS.md`.
- **Interfaces:** `_parse_normalized_date`, `get_today_ist`, `MarketDataUnavailable`.
- Steps: fix `a2d288b` -> `f47c545` in Phase 28 planning doc; enforce `close_date <= today_ist` in `score_and_log_ipo` (incl. `dry_run=True`) & `as_of_date <= today_ist` in `run_preview_stage`; dedupe `MarketDataUnavailable` logging in `run_daily.py` & catch `ValueError` in `score_ipo.py::main()`; reopen `D-144` as `PARTIAL`; record `D-156..D-160`; commit `phase29-gate-a` then `phase29-preregistration`.

### Task 2 (Wave B, Parallel Author `a03-author`): Finish A03 (`D-150`) & Line-Ending Protection (`D-151`)
- **Files:** `opi/market.py`, `opi/actuals.py`, `scripts/apply_paras_correction.py`, `scripts/score_oct19_ipos.py`, `.gitattributes`, `scripts/verify_all.py`, `tests/test_market_evidence_job.py`, `tests/test_actuals_offline.py`, `tests/test_actuals_rendered.py`, `tests/test_actuals_manifest.py`, `tests/test_immutable_evidence.py`, `tests/test_postmortem.py`, `tests/test_evidence_write_guard.py`.
- **Produces:** Immutable revisioned writes in `opi/market.py` and `opi/actuals.py` Tier 1/2 paths (plus raw-JSON `_verify_page` fix matching hashed stored bytes in `execute_two_tier_outcome_chain`), refusal guards in legacy scripts, binary `-text` `.gitattributes`, CRLF round-trip test, and `verify_all.py` static write-guard check.

### Task 3 (Wave B, Parallel Author `a05-author`): Network Guard (`opi/net_guard.py`) & Core Collectors (`A05`)
- **Files:** `opi/net_guard.py` (create), `opi/research_agent.py`, `opi/collect.py`, `opi/ingest.py`, `opi/discover.py`, `opi/gmp.py`, `opi/outcomes.py`, `opi/stage_announce.py`, `scripts/probe_sources.py`, `tests/conftest.py`, `tests/test_net_guard.py` (create), `tests/test_ingest.py`, `tests/test_stage_announce.py`, `tests/test_research_agent.py`.
- **Produces:** `URLBlockedError`, `DEFAULT_ALLOWED_HOSTS`, `OFFICIAL_EXCHANGE_HOSTS`, `validate_fetch_url(url, allowed_hosts=None)`, `guarded_get(url, *, headers=None, timeout=15, allowed_hosts=None, max_redirects=3, max_bytes=..., http_get=None)` using DNS validation + re-resolve-and-compare; unconditional normalized URL membership enforcement in `opi/research_agent.py`; SSRF unit suite.

### Task 4 (Wave B, Parallel Author `a12-author`): Mandatory Registry SHA-256 Verification (`A12`)
- **Files:** `opi/score.py`, `opi/log.py`, `opi/retrain.py`, `tests/test_model_integrity.py` (create), `tests/test_part5_quality.py`, `tests/test_promotion.py`.
- **Produces:** `ModelIntegrityError(RuntimeError)`, `verify_registered_artifact_sha256(model_meta, artifact_path)`, removal of `model/ipo_model.joblib` silent fallback in `load_champion_model`, fail-closed `sha256` checks in `opi/log.py` (`_score_and_record_shadow_models`) & `opi/retrain.py` (`evaluate_shadow_promotions`), and integrity test suite.

### Task 5 (Wave C, Author `a05-actuals-wire` after Tasks 2 & 3): Wire `opi/actuals.py` HTTP Fetches Through `net_guard`
- **Files:** `opi/actuals.py`, `tests/test_actuals_offline.py` / `tests/test_net_guard.py`.
- **Consumes:** `guarded_get`, `URLBlockedError`, `OFFICIAL_EXCHANGE_HOSTS`, `DEFAULT_ALLOWED_HOSTS` from Task 3 and revisioned `opi/actuals.py` from Task 2.

### Task 6 (Wave C, Author `a08-author` after Task 4): Manual Model Promotion Governance (`A08` / `D-156`)
- **Files:** `.github/workflows/monthly_retrain.yml`, `opi/retrain.py`, `docs/audits/governance_decision_D-156.md`, `docs/retraining_policy.md`, `README.md`, `scripts/retrain_challenger.py`, `tests/test_promotion.py`, `tests/test_retraining.py`, `tests/test_governance.py`.
- **Produces:** Read-only scheduled `monthly-retrain` job (dry-run forward audit + challenger evaluation artifact only), `workflow_dispatch`-only `promote-model` PR job (`environment: model-promotion`, `OPI_PROMOTION_APPROVED=1`), `opi/retrain.py` `OPI_PROMOTION_APPROVED=1` + non-`schedule` execution gate + dry-run `--train-only` evaluation mode, `governance_decision_D-156.md`, aligned docs, and updated tests.

### Task 7 (Wave C, Author `a13-ui-author`): No Analysis on Page Load & Safe Error Boundaries (`A13` / `A05` / `A08` UI)
- **Files:** `app/main.py`, `tests/test_app.py`.
- **Produces:** Click-gated `execute_research_run` (`if analyze_btn:` only), safe exception catch + server-side logging + `"source not permitted"` wording on blocked URLs, aligned `model-promotion` governance caption, and rewritten 5 `AppTest` cases.

### Task 8: Final Verification, `DEFECTS.md`, and `phases/Phase 29/` Closeout
- **Files:** `DEFECTS.md`, `phases/Phase 29/2_building_and_execution.md`, `phases/Phase 29/3_outcome_and_verdict.md`, `phases/Phase 29/report.md`.
- **Checks:** Full `/opt/anaconda3/bin/python -m pytest -q` (all green) and `/opt/anaconda3/bin/python scripts/verify_all.py` (`0` fail), clean worktrees/branches/git status, verified `git show --stat` commit hashes.
