# Phase 31 Report: Integration and Merge Readiness (`no new features`)

**Branch:** `phase-31-merge-prep` (branched from `phase-30-remediation-4` at `525f64b`, `1e19ca4` base)  
**Authoritative Interpreter:** `.venv311/bin/python` (`Python 3.11.18`, SHA-256 lockfile-installed)  
**Part 1 & Gate Commits:** `b64bfb9` (`D-165`), `7e9336a` (`D-166`), `5238a77` (`D-167`), `806093c` (`D-168`), `b9ce336` (`phase31-gate-a`), `d671cd9` (`phase31-preregistration`)  
**Part 4 & Closeout Commits:** `2fff9a2` (`PR_DESCRIPTION.md` & `merge_checklist.md`), plus final closeout commit (`2_building_and_execution.md`, `3_outcome_and_verdict.md`, `report.md`)

---

## 1. Part 1 Results (Phase 30 Verification & Documentation Faults)

Full evidence is recorded in `phases/Phase 31/prev_phase_check.md`.

1. **Git state & baseline checks:** Clean working tree on `525f64b`, single root worktree, zero leftover scratch branches. Baseline `.venv311/bin/python -m pytest -p no:cacheprovider -q` passed (**`701 passed, 14 warnings in 35.79s`**) and `.venv311/bin/python scripts/verify_all.py` passed (**`SUMMARY: 107 pass, 1 warn, 0 fail`**; fresh-clone pytest `701 passed, 14 warnings in 37.35s`; sole warn: empty `data/gmp_sourced.csv`).
2. **`D-141`, `D-161`–`D-164` & `phases/Phase 30/` check:** Verified `git show --stat` and AST test nodeids for `b7b6ddb`, `5423abb`, `2242933`, `d81fe0d`, `da6e276`, `b5bc88e`, `d871f46`, `f11ed96`, `723e94b`, and `151ec7a`; confirmed `phases/Phase 30/` contains strictly 7 `.md` files with zero stray directories.
3. **Documentation fixes committed (`git show --stat` verified; zero Python/data edits):**
   - **`b64bfb9` (`D-165`):** Fixed `D-161` parenthetical in `DEFECTS.md` removing `predictions/preview_log.csv` (not touched by `5423abb`) while preserving runtime `PREVIEW_COLUMNS` description.
   - **`7e9336a` (`D-166`):** Upgraded `D-142` severity in `DEFECTS.md` and `phases/Phase 30/open_defects.md` from `Low` to **`Medium/High`** (kept `OPEN`), documenting both unfixed `opi/actuals.py` comma-price bugs: `_extract_table_open` (`L209`, splitting text/CSV lines on `,` and truncating `"1,358.00"` to `1`) and `parse_source_value_metadata` (`L409-413`, `L449-453`, building `price_patterns` without grouped commas). `opi/actuals.py` left untouched.
   - **`5238a77` (`D-167`):** Corrected `D-152` count in both `DEFECTS.md` and `phases/Phase 30/open_defects.md` to **`10 of 12 promoted rows (731..742) drift vs manifest prices`** (`9` rows by `±0.01–0.03` INR plus row `738` `Paras Healthcare Limited` `720.03` vs `720.00`), and corrected inaccurate `D-013`, `D-026`, and `D-140` notes in `phases/Phase 30/open_defects.md` while keeping all statuses unchanged.
   - **`806093c` (`D-168`):** Synchronized `README.md` Section 1 with actual workflows and code (default `OPI_LLM_PROVIDER=openrouter`, marked `GEMINI_API_KEY` unused by workflows, removed stale `.env.example` text, documented `OPENROUTER_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `GITHUB_TOKEN`/`GH_TOKEN`, `GITHUB_RUN_ID`, `PYTHONPATH`, and `OPI_PROMOTION_APPROVED`).

---

## 2. Part 2 Results: Main Divergence, Trial Merge, Linearity & Cited Hashes

### 2.1 `origin/main` Divergence & Overlapping Files (`1e19ca4..origin/main`)
`git fetch` showed `origin/main` moved **3 commits** ahead of Phase 27 base `1e19ca4` to `1b810ff` (while local `main` remained at `1e19ca4`; zero real branches were modified):
1. `12c273b` (`2026-11-30`): `chore(auto): daily forward test predictions and dashboard update` (`dashboard/index.html`, `predictions/pre_listing_predictions.md`, `predictions/run_log.csv`).
2. `27df873` (`2026-12-01`): `chore(auto): update alert state and preview logs [stage: announce] [skip ci]` (`predictions/alerts_sent.csv`).
3. `1b810ff` (`2026-12-01`): `retrain(auto): monthly shadow model retraining and promotion evaluation` (`dashboard/index.html`, `data/ipo_master.csv`, `data/promotions.csv`, `docs/monthly_challenger_comparison.md`, `model/challengers/v4.3.0-202612.joblib`, `model/promotions_log.csv`, `model/registry.json`) — executed by the legacy un-gated `monthly_retrain.yml` schedule prior to `A08` landing on `main`.

- **Files modified by `1e19ca4..origin/main` (`10`):** `dashboard/index.html`, `data/ipo_master.csv`, `data/promotions.csv`, `docs/monthly_challenger_comparison.md`, `model/challengers/v4.3.0-202612.joblib`, `model/promotions_log.csv`, `model/registry.json`, `predictions/alerts_sent.csv`, `predictions/pre_listing_predictions.md`, `predictions/run_log.csv`.
- **Overlapping files also modified by `1e19ca4..phase-31-merge-prep` (`119` files changed at `d671cd9`):** **`0` files overlap (`[]`)**.

### 2.2 Scratch Trial-Merge Verification (Removed After Run)
Inside a disposable `/tmp/p31_trial_merge` worktree merging `origin/main` (`1b810ff`) onto detached `phase-31-merge-prep` (`d671cd9`):
- **Git merge result:** **`0` conflicts** (`Automatic merge went well`, `ort` strategy).
- **Full `.venv311` `pytest -p no:cacheprovider -q`:** **`701 passed, 14 warnings in 38.86s`** (`0` failed, `0` skipped).
- **Full `.venv311` `scripts/verify_all.py`:** **`SUMMARY: 107 pass, 2 warn, 0 fail`** (internal fresh-clone pytest `701 passed, 14 warnings in 38.02s`; warnings: pre-existing empty `data/gmp_sourced.csv` + `Phase 31` `phase in progress` pre-closeout).
- **`model/registry.json` SHA-256 & `verified_joblib_load` audit in merged state:**
  - `active_champion`: `v4.0.0-champion`
  - `v4.0.0-champion` (`role=champion`, `model/ipo_model_phase4.joblib`): `has_sha256=True`, `exists=True`, `verified_joblib_load` -> **`OK`**
  - `v4.1.0-202611` (`role=retired`, `model/challengers/v4.1.0-202611.joblib`): `has_sha256=True`, `exists=False` -> raises **`ModelIntegrityError: Model artifact missing or not a regular file for v4.1.0-202611: model/challengers/v4.1.0-202611.joblib`** *(expected: historical retired entry whose binary was never retained on disk prior to Phase 27)*
  - `v4.2.0-202611` (`role=shadow`, `model/challengers/v4.2.0-202611.joblib`): `has_sha256=True`, `exists=True`, `verified_joblib_load` -> **`OK`**
  - `v4.3.0-202612` (`role=shadow`, added by `origin/main` `1b810ff`, `model/challengers/v4.3.0-202612.joblib`): `has_sha256=True`, `exists=True`, `verified_joblib_load` -> **`OK`**
- **`Bombay Coated & Special Steels` (`validate_evidence` in merged state):** Both the newly promoted master row (`743`, `listing_price=91.0`, exact match) and prediction log row pass `validate_evidence` -> **`True Verified manifest 2026-11-05_bombay-coated-special-steels_f1e9f1b9fbb1.json (VERIFIED_TIER2_CROSS_CHECKED)`**. *(Note: `1b810ff` wrote source URLs in `data/promotions.csv` `evidence_paths` prior to PR #12/`A02` alignment, which is benign and historical once `A08` merges.)*

### 2.3 Stack Linearity & Cited Hash Existence
- **`git merge-base --is-ancestor` (all legs PASS, `0` merge commits in `1e19ca4..phase-31-merge-prep`):**
  `1e19ca4` (local `main`) -> `f09e7bb` (`phase-27-remediation-1`, +24) -> `994bcee` (`phase-28-remediation-2`, +9) -> `e2f347a` (`phase-29-remediation-3`, +14) -> `525f64b` (`phase-30-remediation-4`, +13) -> `phase-31-merge-prep`.
- **Cited hashes audit:** All **87** unique cited hash strings (`86` unique commits) across `DEFECTS.md` and `phases/Phase 27..30/*.md` resolve unambiguously (`0` nonexistent, `0` ambiguous), with **86/87** present as ancestors of `phase-31-merge-prep` (the sole non-ancestor `a2d288b` is cited in Phase 29 docs strictly as the superseded `phase28-gate-a` commit corrected to `f47c545`). All Phase 31 commits (`b64bfb9`, `7e9336a`, `5238a77`, `806093c`, `b9ce336`, `d671cd9`, `2fff9a2`) are ancestors of `phase-31-merge-prep`; `12c273b`, `27df873`, and `1b810ff` belong solely to remote `origin/main`.

---

## 3. Part 3 Results: Fresh-Clone CI Run & Workflow Security Audit

### 3.1 Fresh-Clone Python 3.11 CI-Equivalent Verification
- **Pre-closeout Part 4 verification (`phase-31-merge-prep` at `2fff9a2`):**
  Cloned `phase-31-merge-prep` cleanly into `/tmp/p31_fresh_clone_p4`, created a fresh `/opt/homebrew/bin/python3.11` (`Python 3.11.18`) virtualenv, and installed dependencies strictly via `pip install --require-hashes -r requirements.lock`:
  - `pytest -p no:cacheprovider -q`: **`701 passed, 14 warnings in 63.54s`** (`0` failed, `0` skipped)
  - `scripts/verify_all.py`: **`SUMMARY: 107 pass, 2 warn, 0 fail`** (internal fresh-clone pytest `701 passed, 14 warnings in 36.08s`; warnings: empty `data/gmp_sourced.csv` + `Phase 31` `phase in progress` pre-closeout)
- **Final post-closeout fresh-clone verification:** Executed immediately after this closeout commit lands (zero commits thereafter; final commit SHA reported verbatim in the closeout handoff summary).

### 3.2 `actionlint` / Workflow YAML Check
- `actionlint` is not installed in this environment (left uninstalled per rules).
- `.venv311/bin/python` `yaml.safe_load` fails with `ModuleNotFoundError: No module named 'yaml'` because `PyYAML` is intentionally omitted from `requirements.lock`; `.venv311` workflow parsing uses `tests/test_ci.py::_parse_simple_yaml` (passing cleanly).
- `/opt/anaconda3/bin/python` (`PyYAML 6.0.3` `yaml.safe_load` + duplicate-key check) parsed all 6 workflow files with **`0` syntax errors and `0` duplicate keys** (unquoted `on:` parsing as YAML 1.1 `True` is expected and handled in `tests/test_ci.py`).

### 3.3 Workflow Secrets, Env Vars & Permissions Table

| Workflow / Job | Secrets Required | `env:` Variables Used | `permissions:` Requested | Minimal Assessment & Audit Notes |
|---|---|---|---|---|
| `canary.yml` / `test-unpinned-dependencies` | `secrets.GITHUB_TOKEN` | `GH_TOKEN` (`Alert`/`Close` steps) | Top: `contents: read`, `issues: write` | **Minimal** (read-only dependency canary + issue alerting). |
| `daily.yml` / `run-forward-test` | `secrets.OPENROUTER_API_KEY`, `secrets.GITHUB_TOKEN` | `OPENROUTER_API_KEY`, `GH_TOKEN` | Top: `contents: write`, `issues: write`, `pages: write` | **Permission note 1:** `pages: write` (`L22`) is only for conditional `POST /repos/.../pages/builds` (`L104-106`), dormant while `has_pages: false`, and unused by `actions/deploy-pages`. `contents: write` & `issues: write` are minimal. |
| `monthly_retrain.yml` / `monthly-shadow-audit` | `secrets.GITHUB_TOKEN` | `GH_TOKEN` (`pytest`/alerts steps) | Top: `contents: read`; Job: `contents: read`, `issues: write` | **Minimal** (read-only audit + artifacts only + alert management). |
| `monthly_retrain.yml` / `model-promotion` (`workflow_dispatch`, env `model-promotion`) | `secrets.GITHUB_TOKEN` | `GH_TOKEN`, inline `OPI_PROMOTION_APPROVED=1` | Job: `contents: write`, `pull-requests: write`, `issues: write` | **Minimal** (branch push + `gh pr create` + alerts). |
| `notify.yml` / `run-notify` | `secrets.TELEGRAM_BOT_TOKEN`, `secrets.TELEGRAM_CHAT_ID`, `secrets.OPENROUTER_API_KEY`, `secrets.GITHUB_TOKEN` | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `OPENROUTER_API_KEY`, `GH_TOKEN`, `GITHUB_RUN_ID` | Top: `contents: write`, `issues: write` | **Env note 2:** `OPENROUTER_API_KEY` (`L40`) is passed into `run-notify` env cleanly though unused by `opi.notify_run`. Permissions are minimal. |
| `probe_sources.yml` / `probe` | Implicit checkout `GITHUB_TOKEN` | `$GITHUB_STEP_SUMMARY` | Top: `contents: write` | **Minimal** (commits `source_probe_runner.md` only). |
| `watchdog.yml` / `run-watchdog` | `secrets.GITHUB_TOKEN` | `GH_TOKEN`, `PYTHONPATH: .` | Top: `contents: write`, `issues: write`, `actions: read` | **Permission note 3:** `contents: write` (`L14`) is requested on every daily run solely for `execute_keepalive_if_needed()` (>30d inactivity `predictions/heartbeat.txt` commit); `issues: write` & `actions: read` are minimal. |

*(All undocumented workflow secrets/variables discovered during this audit were synchronized into `README.md` Section 1 in commit `806093c` / `D-168`.)*

---

## 4. Merge Blockers & Manual Prerequisites

- **Technical / Code / Data Blockers:** **None.** All 13 audit items (`A01`–`A13`) are remediated cleanly, `0` conflicts exist against `origin/main` as of `1b810ff`, and all 701 tests + `verify_all.py` pass on `.venv311` and fresh clones.
- **Required Maintainer Prerequisites (Documented in `phases/Phase 31/merge_checklist.md`):**
  1. Create the `model-promotion` GitHub Environment with Required reviewers before merging.
  2. Disable scheduled workflows temporarily during the merge window, re-run the scratch trial merge against latest `origin/main` immediately before merging (aborting if a new conflict appears), use **Merge commit** or **Rebase and merge** (never Squash), and re-enable workflows afterward.
  3. Confirm `OPENROUTER_API_KEY`, `TELEGRAM_BOT_TOKEN`, and `TELEGRAM_CHAT_ID` secrets are configured in GitHub Repository Settings.

---

## 5. Phase 32 Recommendation (Ordered Strictly by Risk)

1. **`D-142` (`Medium/High`, `OPEN`) — Fix `opi/actuals.py` comma-price bugs (`>= ₹1,000`) & tests:** Fix `_extract_table_open` (`L209`, splitting on `,` and truncating `"1,358.00"` to `1` — active data-corruption path) and `parse_source_value_metadata` (`L409-413`, `L449-453`, grouped comma `price_patterns` missing), and add dedicated unit tests covering both `opi/actuals.py` and `opi/outcomes.py`.
2. **`D-140` (`High`, `OPEN`) — Fix `scripts/retrain_challenger.py` window leakage & conformal evaluation:** Enforce strict out-of-sample evaluation excluding both `v4.0.0-champion`'s training window under `rolling=True` and `data/ipo_holdout_test.csv` under `--no-rolling`, compute Challenger's own calibration residual quantile instead of `champ_half_width` (`L263`), and re-couple `tests/test_part5_quality.py::test_challenger_retrain_no_window_leakage`.
3. **`D-152` (`High`, `OPEN`) — Governed `data/` reconciliation phase *(awaiting policy decision)*:** Align `10 of 12` drifted promoted rows (`731..742`) in `data/ipo_master.csv` against verified manifest `official_opening_price` / `outcome_corrections.csv` / `data/promotions.csv`, decide whether shadow models `v4.2.0-202611` / `v4.3.0-202612` retain or retrain after reconciliation, and codify historical `0..730` provenance policy.
4. **`D-026` (`High`, `NOT FIXED`) — Archive pre-`9786127` run logs & update defect assertions:** Formally disclose/archive the `14` ephemeral-runner runs lacking saved JSONs under `data/research_runs/`, verify clean `daily.yml:96` archival on recent runs, and update `tests/test_dashboard.py` (`L53,100-101`) when transitioning `D-026`.
5. **`D-013` (`Medium`, `PARTIAL`) — Accept historical Phase 7 audit limitation & sync `README.md`:** Transition `D-013` from `PARTIAL` to `ACCEPTED` with `0/20` mismatch record and synchronize `README.md:50`.
6. **`D-096` (`High`, `PARTIAL`) — Harden Tier 2b URL discovery & `PENDING_REVIEW` fallback:** Improve Groww slug normalization / search fallback and ensure partial Tier 2 outcomes fall through cleanly to Tier 2b without stalling pending.
7. **`D-143` (`Low`, `OPEN`) — Listing / preview-vs-forward `NaN` & date unit tests:** Add direct unit tests (and `math.isfinite` / empty-string guards as scoped) for `opi/stage_listing.py` and `scripts/preview_vs_forward.py`.
8. **`D-151` (`Medium`, `OPEN`) — Historical `HD Fire Protect Limited` (`2026-10-21`) CRLF/LF manifest erratum:** Resolve legacy `1235a59` SHA-256 mismatch (`f15bd45e...` LF vs `1995cac2...` CRLF) via a governed erratum or revisioned manifest in a dedicated data phase.
