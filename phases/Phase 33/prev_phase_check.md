# Phase 33 Part 1: Verification of Phase 32 Before Starting

**Branch Check (`git fetch`):** `phase-32-remediation-5` (`9d38b63`) is **not merged** into `origin/main` (`9bb4e6d`, verified via `git merge-base --is-ancestor 9d38b63 origin/main`). Created branch `phase-33-remediation-6` from `9d38b63`.  
**Authoritative Interpreter:** `.venv311/bin/python` (`Python 3.11.18`)  
**Part 1 Remediation Commits Landed:** `bec2f2a` (`opi/actuals.py` `D-142` hardening) and `6113553` (`opi/retrain.py` `evaluate_shadow_promotions` hardening), leaving `data/`, `model/`, `phases/Phase 13/`, and `DEFECTS.md` untouched.

---

## 1. Git Tree, Worktrees, and Branches (Step 1)

Verified on `phase-33-remediation-6` at `9d38b63` before any edits:
- **`git status --short`:** Clean working tree (empty).
- **`git worktree list`:** Single active worktree at repository root (`9d38b63 [phase-33-remediation-6]`); `.git/worktrees` absent; zero leftover worker worktrees or `p32-*`/temp scratch branches.
- **`git branch -a`:** `11` local branches (`codex/audit`, `codex/ipo-accuracy-tracking`, `feat/phase17-workstreams`, `main`, `phase-27-remediation-1` through `phase-33-remediation-6`); all except `codex/ipo-accuracy-tracking` (`2d33750`, ahead 1) are already ancestors of `9d38b63`. `17` `origin/*` refs are merged in `9d38b63` (`origin/main` is not); `2` stashes (`stash@{0}`, `stash@{1}`) exist.

---

## 2. Baseline Suite & Independent Verification (Step 2)

Executed on `9d38b63` using `.venv311/bin/python`:
- **`.venv311/bin/python -m pytest -p no:cacheprovider -q`:** **`740 passed, 44 warnings in 56.27s`** (`0` failed, `0` skipped).
- **`.venv311/bin/python scripts/verify_all.py`:** **`SUMMARY: 111 pass, 1 warn, 0 fail`** (sole warn: empty `data/gmp_sourced.csv`; fresh-clone pytest inside `verify_all.py` reported `740 passed, 44 warnings in 64.27s (0:01:04)`).

---

## 3. Phase 32 Commits (`D-140`, `D-142`, `D-169`, `D-170`), Test Nodeids & Links (Step 3)

Verified exact `git show --stat` scopes against [DEFECTS.md](../../DEFECTS.md):
- `7b7a1b7` (`D-140`, `D-170`): [phases/Phase 32/retrain_eval_findings.md](../Phase%2032/retrain_eval_findings.md) (`1 file, +41`).
- `784de2f` (`D-140`, `D-170`): [docs/retraining_policy.md](../../docs/retraining_policy.md) (`12 +-`), [scripts/retrain_challenger.py](../../scripts/retrain_challenger.py) (`986 +-`), [tests/test_challenger_evaluation.py](../../tests/test_challenger_evaluation.py) (`230 +`), [tests/test_part5_quality.py](../../tests/test_part5_quality.py) (`52 +-`), [tests/test_retraining.py](../../tests/test_retraining.py) (`14 +-`) (`5 files, +945/-349`).
- `c954440` (`D-142`): [opi/actuals.py](../../opi/actuals.py) (`292 +-`), [phases/Phase 32/parser_impact.md](../Phase%2032/parser_impact.md) (`52 +`), [tests/test_actuals_comma_prices.py](../../tests/test_actuals_comma_prices.py) (`170 +`) (`3 files, +459/-55`).
- `ec3b3c6` (`D-169`): [opi/log.py](../../opi/log.py) (`5 +`), [opi/retrain.py](../../opi/retrain.py) (`5 +`), [opi/score.py](../../opi/score.py) (`5 +`), [scripts/log_prediction.py](../../scripts/log_prediction.py) (`5 +-`), [tests/test_model_integrity.py](../../tests/test_model_integrity.py) (`116 +`) (`5 files, +135/-1`).
- `9d38b63` (Phase 32 closeout): [DEFECTS.md](../../DEFECTS.md), [phases/Phase 32/2_building_and_execution.md](../Phase%2032/2_building_and_execution.md), [phases/Phase 32/3_outcome_and_verdict.md](../Phase%2032/3_outcome_and_verdict.md), [phases/Phase 32/report.md](../Phase%2032/report.md) (`4 files, +146/-2`).
- **Cited `DEFECTS.md` Test Nodeids:** All `6` verified present:
  - `tests/test_challenger_evaluation.py::test_challenger_eval_no_window_leakage_strictly_past_cutoffs`
  - `tests/test_part5_quality.py::test_challenger_retrain_no_window_leakage`
  - `tests/test_actuals_comma_prices.py::test_parse_source_value_metadata_prose_western_grouped_exchange`
  - `tests/test_ingest.py::test_parse_chittorgarh_overview_comma_prices`
  - `tests/test_model_integrity.py::test_retired_models_never_loaded_by_any_active_path`
  - `tests/test_challenger_evaluation.py::test_insufficient_post_cutoff_data_fails_closed`
- **Directory & Link Hygiene:** `phases/Phase 32/` contains `8` `.md` files only and `0` stray directories; `24/24` markdown links resolve (`0` broken; `DEFECTS.md` has `0` relative links).

---

## 4. Empirical `opi/actuals.py` 8-Case Audit & Remediation (`bec2f2a`, Step 4)

### Baseline 8-Case Audit on `9d38b63` (`date(2026, 10, 28)`)

Tested `_extract_table_open` and `parse_source_value_metadata` across `CSV`, `TSV`, `Space-aligned`, `Single-space`, `HTML` tables, and `HTML`/plain prose for all `8` cases:

1. **Cases 1–5 (`1,358.00`, `1358.00`, `1,35,800.50`, `720`, `720.0`):**
   - `_extract_table_open` parsed all `5` formats (`CSV` quoted if comma, `TSV`, `Space-aligned`, `Single-space`, `HTML`) cleanly to `Decimal('1358.00')`, `Decimal('1358.00')`, `Decimal('135800.50')`, `Decimal('720')`, `Decimal('720.0')`.
   - `parse_source_value_metadata` missed `"Shares opened at ..."` when `extracted_price=None` (omitted from prose open pattern), and returned `exchange='UNKNOWN'` on multi-column `CSV`/`TSV`/`Space` tables with `NSE` on a trailing line.
2. **Case 6 (`Rs.1,000`, no space after dot) — Pre-Fix Bug Found:**
   - `_extract_table_open` failed (`None`) on `Space-aligned` and `Single-space` rows (`"Date Open Close\n2026-10-28 Rs.1,000 1402.50"`) because `_is_csv_table_line` regex `r"\.\d+,|\d{4},"` falsely matched `.1,` inside `Rs.1,000`, splitting space-delimited rows via `csv.reader`. Worse: `"Date Open Close\n2026-10-28 Rs.1,35,800.50 140000"` **silently truncated to `Decimal('35')`**, and `_decimal_price_tokens("Rs.1,000")` (used by `_verify_page`) returned `{Decimal('0'), Decimal('1')}`.
3. **Case 7 (Two-Price `Open 1,358.00 Close 1,402.50`) — Pre-Fix Bugs Found:**
   - Header tables and delimited KV rows selected `Decimal('1358.00')` (`OPEN`), whereas dated space-delimited `"2026-10-28\nOpen 1,358.00 Close 1,402.50"` returned `None`.
   - In `parse_source_value_metadata`, plain prose `"Open 1,358.00 Close 1,402.50 on NSE"` picked `1358.0` / `'open'` but returned `exchange='UNKNOWN'` because digits in `1,402.50` blocked `[^0-9\n]{0,50}\bNSE\b`.
4. **Case 8 (`2026-10-28, 720.03`) — Pre-Fix Gaps Found:**
   - Headered `Date,Open\n2026-10-28, 720.03` passed; `"Date: 2026-10-28, Open: 720.03"` (colon after `Open`) failed `None` when `extracted_price=None` in `parse_source_value_metadata` and `None` in `_extract_table_open`.

### Red -> Green Fix (`bec2f2a`)

- **Commit:** `bec2f2a` (`fix(p33-part1): harden D-142 Rs.1,000 and table/prose parsing in opi/actuals.py`), touching `2` files (`+451/-67`): [opi/actuals.py](../../opi/actuals.py) and [tests/test_actuals_comma_prices.py](../../tests/test_actuals_comma_prices.py).
- **Fixes Implemented:**
  - Hardened `_is_csv_table_line` (`\d+\.\d+,(?!\s)|\d{4},(?!\s)` + `_CSV_QUOTED_FIELD_RE`), `_tokenize_table_line` (preventing `wide`/`space` tables from flipping to `csv` on comma-date rows, enabling `skipinitialspace=True`), and `_decimal_price_tokens` per-line comma guarding.
  - Added `_extract_space_kv_open` and inline `Open:` KV parsing in `_extract_table_open` (supporting dated `"2026-10-28\nOpen 1,358.00 Close 1,402.50"` and `"Date: 2026-10-28, Open: 720.03"` while safely rejecting undated bare `"Open 1,358.00 Close 1,402.50"` and headerless bare `"2026-10-28, 720.03"`).
  - Extracted `_extract_prose_open_price` (`opened at` and `Open:` colon support without matching JSON `"Open":` or crossing newlines) and added bounded same-sentence `_match_sentence_exchange_around_price` (`<= 80` chars, respecting sentence breaks and second-quote guards).
- **Verification:**
  - TDD Red before editing `opi/actuals.py`: [tests/test_actuals_comma_prices.py](../../tests/test_actuals_comma_prices.py) **`8 failed, 33 passed`** -> Green after fix **`41 passed`** (`0.40s` re-verified on `6113553`); targeted actuals suite (`test_actuals*.py`, `test_outcomes_corrections.py`, `test_part1_hardening.py`, `test_immutable_evidence.py`) **`167 passed`** (`1.95s` on `6113553`).
  - All `8` empirical cases verified passing on `6113553`; read-only sanity check across all `19` non-JSON snapshots in `data/evidence/actuals/` (including `pending/`) showed **`0` diffs** vs `9d38b63`.

---

## 5. Shadow Promotion Audit & `origin/main` `1b810ff` Summary (`6113553`, Steps 5–6)

Full technical details and comparison tables are recorded in [shadow_promotion_audit.md](./shadow_promotion_audit.md).

- **Audit Findings (`9d38b63`):** `opi/retrain.py::evaluate_shadow_promotions` had `4` `D-140`-class gaps: (1) active champion `training_window` end date was never checked and missing/malformed `training_window` failed open; (2) candidate conformal coverage check silently fell back to Champion's `23.13` half-width (`mod_meta.get("conformal_half_width_80", 23.13)`); (3) missing `holdout_path` failed open (`h_keys = set()`) and holdout dates lacked normalization; (4) raw string comparisons allowed `"nan"` `listing_date` (`'n' > '2'`) and `""` `scored_at` to bypass both pre-listing and training-window cutoff guards (alongside `[WARN]`-only shifted-date handling in `train_monthly_shadow_model`).
- **`origin/main` `1b810ff` / `v4.3.0-202612`:** Registered `v4.3.0-202612` (`role="shadow"`, `595` non-holdout rows, `cal_clf` present, `conformal_half_width_80=17.62`) via `promote_forward_rows.py --apply` + `opi/retrain.py --execute` (`promotions_log.csv` `0` pairs, `NOT_ENOUGH_PAIRS`; `active_champion` unchanged), while `docs/monthly_challenger_comparison.md` in `1b810ff` depended wholly on pre-fix `scripts/retrain_challenger.py --no-rolling` (`13` holdout rows in `df_train`, `136/149` in `df_test`, borrowed `23.13%` width) and remains invalid.
- **Fix & Verification (`6113553`):** Hardened [opi/retrain.py](../../opi/retrain.py) (`_parse_iso_date`, `_parse_training_window_end` enforcing `max(champ_t_end, cand_t_end)`, fail-closed `FileNotFoundError` on missing holdout, `_parse_positive_float` removing `23.13` fallback and failing closed `KEEP`, candidate pair deduplication & finite value checks) with **`0` lowered thresholds**.
  - TDD Red -> Green: [tests/test_shadow_promotion_audit.py](../../tests/test_shadow_promotion_audit.py) **`29 failed, 1 passed`** -> **`31 passed`** (`3.07s`); 5-file targeted suite **`76 passed, 11 warnings`** (`41.28s`).
  - Live dry-run (`.venv311/bin/python -m opi.retrain`): `v4.2.0-202611` vs `v4.0.0-champion` -> `Pairs: 0 | Decision: NOT_ENOUGH_PAIRS`.

---

## 6. Post-Part-1 Full Suite State (`HEAD` `6113553`)

- **Diff Scope (`git diff --stat 9d38b63..6113553`):** `7 files, +1177/-129` (`opi/actuals.py`, `opi/retrain.py`, `tests/test_actuals_comma_prices.py`, `tests/test_model_integrity.py`, `tests/test_promotion.py`, `tests/test_retraining.py`, `tests/test_shadow_promotion_audit.py`). Zero edits to `data/`, `model/`, `phases/Phase 13/`, or `DEFECTS.md`.
- **Full Pytest Suite (`.venv311/bin/python -m pytest -p no:cacheprovider -q` on `6113553`, containing `bec2f2a` + `6113553`):** **`786 passed, 44 warnings`** (`0` failed, `0` skipped; `79.88s` standalone verification).
