# Phase 31 Part 1: Verification of Phase 30 Before Starting

**Branch:** `phase-31-merge-prep` (branched from `phase-30-remediation-4` at `525f64b`)  
**Authoritative Interpreter:** `.venv311/bin/python` (`Python 3.11.18`)

## 1. Git Tree, Worktrees, and Branches (Step 1)
- `git status`: clean tree at `525f64b` before Phase 31 commits.
- `git worktree list`: single active worktree (repository root); zero leftover worker worktrees.
- `git branch -a`: zero leftover temporary/author branches (`codex/audit` at `1e19ca4`, `codex/ipo-accuracy-tracking` at `2d33750`, `feat/phase17-workstreams` at `5154a7f`, and local `main` at `1e19ca4` preserved).

## 2. Baseline Suite & Independent Verification (Step 2)
- `.venv311/bin/python -m pytest -p no:cacheprovider -q`: **`701 passed, 14 warnings in 35.79s`** (`0` failed, `0` skipped).
- `.venv311/bin/python scripts/verify_all.py`: **`SUMMARY: 107 pass, 1 warn, 0 fail`** (internal fresh-clone pytest: `701 passed, 14 warnings in 37.35s`; sole warning: pre-existing empty `data/gmp_sourced.csv`).

## 3. Verification of `D-141`, `D-161`–`D-164`, and `phases/Phase 30/` (Step 3)
- Verified `phases/Phase 30/` contains strictly 7 `.md` files (`1_planning_and_goals.md`, `2_building_and_execution.md`, `3_outcome_and_verdict.md`, `open_defects.md`, `preregistration.md`, `prev_phase_check.md`, `report.md`) with zero stray directories. All repo paths resolve on disk except retired `model/challengers/v4.1.0-202611.joblib` which `phases/Phase 30/prev_phase_check.md` notes absent.
- Verified `git show --stat` and AST test nodeids on every cited commit for `D-141` (`b7b6ddb`, `83acf36`, `3346b65`), `D-161` (`5423abb`), `D-162` (`2242933`, `d81fe0d`), `D-163` (`b7b6ddb`), and `D-164` (`da6e276`, `b5bc88e`, `d871f46`, `f11ed96`, `723e94b`, `151ec7a`).
- **Fault fixed (`b64bfb9`, `D-165`):** `DEFECTS.md` `D-161` parenthetical previously included `predictions/preview_log.csv`, whereas `git show --stat 5423abb` touches `opi/stage_preview.py`, `app/main.py`, and 4 test files (`predictions/preview_log.csv` remains untouched on disk with runtime extension via `PREVIEW_COLUMNS`). Updated `DEFECTS.md` parenthetical accordingly.

## 4. Open Defects Code Audit (Step 4 — Documentation Only, Zero Code Edits)
Audited all 8 unresolved items (`D-013`, `D-026`, `D-096`, `D-140`, `D-142`, `D-143`, `D-151`, `D-152`) against current code and data without altering application logic:

- **`D-142` (`Low` -> upgraded in docs to `Medium/High`, status kept `OPEN`, commit `7e9336a`, `D-166`):** `DEFECTS.md` and `phases/Phase 30/open_defects.md` inaccurately claimed `>= ₹1,000` comma parsing was fixed in `opi/actuals.py`. Code inspection proved two live comma-price bugs remain:
  1. `opi/actuals.py:209` (`_extract_table_open`): `re.split(r"[\t,]+", line.strip())` splits text/CSV fallback lines on commas, truncating `"1,358.00"` to `"1"` (`Decimal("1")`).
  2. `opi/actuals.py:409-413, 449-453` (`parse_source_value_metadata`): `price_patterns` emits only ungrouped formats (`f"{price:.2f}"`, `f"{price:.1f}"`, `str(price)`), missing grouped-comma matches on prose articles and leaving `exchange="UNKNOWN"`. Neither `opi/actuals.py` nor `opi/outcomes.py` has dedicated comma-price unit tests yet.
- **`D-152`, `D-026`, `D-013`, `D-140` ledger corrections (commit `5238a77`, `D-167`, statuses unchanged):**
  - `D-152` (`High`, `OPEN`): Verified **`10 of 12` promoted rows (`731..742`) drift vs manifest prices** (`9` rows by `±0.01–0.03` INR plus row `738` `Paras Healthcare Limited` at `720.03` vs `720.00` `_chittorgarh_tier2b.json` `parsed_open_price`; rows `736` and `741` match; rows `0..730` have `0` disk manifests). Updated wording in both `DEFECTS.md` and `phases/Phase 30/open_defects.md`.
  - `D-026` (`High`, `NOT FIXED`): Updated `phases/Phase 30/open_defects.md` to record that `daily.yml:96` already stages `data/research_runs/` (verified via `9786127`/`1e19ca4`), while `14` pre-fix runs under `data/evidence/research/run_202611*` lost ephemeral runner JSONs and cannot be backfilled; transitioning `NOT FIXED` requires updating `tests/test_dashboard.py:53,100-101`.
  - `D-013` (`Medium`, `PARTIAL`): Updated `phases/Phase 30/open_defects.md` to reflect `0/20` matched URLs (`10` wrong SME IDs, `10` `404`s) with snapshots already saved in `data/evidence/audit/`, and `README.md:50` sync needed if moved to `ACCEPTED`.
  - `D-140` (`High`, `OPEN`): Documented all gaps in `scripts/retrain_challenger.py`: default `rolling=True` overlaps `208/410` rows inside `v4.0.0-champion` training (`2022Q1..2025-05-28`), `--no-rolling` overlaps `data/ipo_holdout_test.csv` (`12` rows in `df_train`, `137` in `df_test`), line `263` uses Champion `champ_half_width` for Challenger coverage, and `tests/test_part5_quality.py` is decoupled.
- **`D-096` (`High`, `PARTIAL`), `D-151` (`Medium`, `OPEN`), `D-143` (`Low`, `OPEN`):** Severities and core recommendations verified consistent with `opi/actuals.py`, `data/evidence/actuals/`, `opi/stage_listing.py`, and `scripts/preview_vs_forward.py`.

## 5. `README.md` Secret & Environment Sync (commit `806093c`, `D-168`)
- Synchronized `README.md` Section 1 with actual workflows and code: corrected `OPI_LLM_PROVIDER` default to `openrouter`, marked `GEMINI_API_KEY` unused by workflows, removed stale `.env.example` text without creating `.env.example`, and documented `OPENROUTER_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `GITHUB_TOKEN`/`GH_TOKEN`, `GITHUB_RUN_ID`, `PYTHONPATH`, and `OPI_PROMOTION_APPROVED` with their consuming workflows.
