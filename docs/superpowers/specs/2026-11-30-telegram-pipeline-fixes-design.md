# Stage 1 Design: Telegram Alert & Forward Scoring Pipeline Fixes

## Intent & Why
Fix four interacting production defects in the OPI discovery, ingestion, validation, alert, and watchdog pipeline that cause blank `TBD` Telegram announcements/previews (`Encube Ethicals`, `Foodlink F&B Holdings (India)`) and failed post-close `FORWARD` logging (`Crystal Crop Protection`, `Mahanadi Coalfields`, and at risk tonight for `Foodlink F&B Holdings (India)`).

## Goals, Non-Goals, and Anti-Goals
- **Goals (Stage 1 — branch-only `fix/telegram-pipeline-bugs`):**
  1. Strip InvestorGain `"Sub: ..."` suffixes and resolve ISO `YYYY-MM-DD HH:MM` timestamps in `opi/ingest.py::parse_investorgain_gmp`, with defensive fallback parsing in `opi/validate.py::validate_timing_and_leakage`.
  2. Fix `opi/stage_preview.py` kwargs to `ingest_ipo_data`, prevent pre-close live snapshots from poisoning `data/evidence/`, read `gmp_as_of_date`, fix `₹TBD` display formatting, and preserve legitimate `0.0` numeric values (`fresh_issue_pct`, `ofs_pct`, subscriptions).
  3. Extend `opi/ingest.py::parse_chittorgarh_overview` (`price_band`, `fresh_issue_pct`, `ofs_pct`, `exchange`) and have `opi/stage_announce.py` fetch & merge overview fields once per unannounced candidate.
  4. Fix `scripts/watchdog.py::check_unlogged_closing_ipos` so closed, unlogged IPOs with empty `listing_date` resolve via `confirm_listing_date_from_overview` and surface alerts instead of silently passing.
  5. Register defects `D-133`–`D-136` in `DEFECTS.md` with regression tests and verify with `pytest`, `scripts/verify_all.py`, and `scripts/ci_local.py`.
- **Non-Goals (deferred to Stage 2):** `app/main.py` crash handling without `OPENROUTER_API_KEY`, updating `D-026` status in `DEFECTS.md`, GitHub Pages doc cleanup, and merging/pushing to `origin/main`.
- **Anti-Goals:** Writing pre-close live HTML snapshots into `data/evidence/` (which would cause `daily.yml` to reuse stale 11:45 AM data as final post-close evidence), breaking model categorical `exchange` codes (`BOTH`/`NSE`/`BSE`), or slowing `discover_ipos()`.

## Constraints
- Follow `PHASE_PROTOCOL.md`: every `FIXED` defect requires a `DEFECTS.md` entry referencing an existing `tests/<file>.py::<test_name>`, changes live on `fix/telegram-pipeline-bugs`, no direct commits/pushes to `main`, and `scripts/ci_local.py` must pass (`CI_LOCAL: PASS`).
- Follow `tests/conftest.py` network quarantine (all new unit tests mock HTTP requests) and `scripts/verify_all.py` hygiene checks (use relative repo paths only, zero local home paths or file-scheme links).
- Run all Python commands via `/opt/anaconda3/bin/python`.

## Approaches Considered
1. **Approach 1 (Chosen): Shared overview parser + targeted enrichment.** Extend `parse_chittorgarh_overview` once in `opi/ingest.py`; fix `parse_investorgain_gmp` and add `save_evidence: bool = True` to `ingest_ipo_data`; apply surgical fixes in `opi/validate.py`, `opi/stage_preview.py`, `opi/stage_announce.py`, and `scripts/watchdog.py`.
   - *Tradeoffs:* Keeps `discover_ipos()` fast and existing tests intact, limits edits to the exact broken modules, and assigns non-overlapping files cleanly across `/swarm` workers.
2. **Approach 2 (Rejected): Eager enrichment inside `discover_ipos()`.** Fetch overview pages for every discovered row upfront.
   - *Tradeoffs:* Adds unnecessary HTTP fetches on every scan and creates merge/test churn in `opi/discover.py`.

## Decided Interfaces & Contracts
- **`parse_investorgain_gmp(html_text, close_date)` (`opi/ingest.py`):** Returns `(gmp_pct, as_of_str)` where `as_of_str` strips `"Sub: ..."` suffixes and resolves year from `close_date` (handling Dec/Jan rollover) as `YYYY-MM-DD HH:MM` (or `YYYY-MM-DD` if time absent). Existing tests `tests/test_ingest.py::test_parse_investorgain_gmp_anchors_date_tokens` and `tests/test_gmp_discovery.py::test_unpadded_date_gmp_parsing` will assert the normalized ISO dates (`"2026-11-02"`, `"2026-10-19"`).
- **`ingest_ipo_data(..., save_evidence: bool = True)` (`opi/ingest.py`):** When `save_evidence=False`, fetches URLs directly without reading or mutating `data/evidence/`. `opi/stage_preview.py` passes `save_evidence=False` and exact parameters `listing_date=listing_date or close_date`, `close_date=close_date`, `overview_url=overview_url`, `subscription_url=sub_url`, `gmp_url=gmp_url`.
- **`parse_chittorgarh_overview(html_text)` (`opi/ingest.py`):** Preserves `issue_price` (float), `lot_size` (int), `issue_size_cr` (float), and adds `price_band` (normalized e.g. `"259 - 272"` or `"191"`), `fresh_issue_pct` (float), `ofs_pct` (float), and canonical `exchange` (`"BOTH"`, `"NSE"`, or `"BSE"`). `opi/stage_announce.py` maps `"BOTH"` -> `"NSE / BSE"` for user display and parses `min_bid` from numbers in `price_band`.
- **`check_unlogged_closing_ipos(...)` (`scripts/watchdog.py`):** For closed, unlogged IPOs missing a valid `listing_date`, invokes `confirm_listing_date_from_overview(overview_url)` when available and flags unresolved closed IPOs rather than silently skipping them.

## Left to the Swarm
- Implement each module fix and its unit/regression tests across disjoint files (`opi/ingest.py`, `opi/validate.py`, `opi/stage_preview.py`, `opi/stage_announce.py`, `scripts/watchdog.py`, `DEFECTS.md`), review diffs via a dedicated verifier worker, and run full `pytest`, `scripts/verify_all.py`, and `scripts/ci_local.py`.
