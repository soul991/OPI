# Stage 1: Telegram Alert & Forward Scoring Pipeline Fixes — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix four production bugs in ingestion, validation, alerts, and watchdog coverage on branch `fix/telegram-pipeline-bugs` without breaking existing forward scoring or `data/evidence/` caching.

**Architecture:** Extend the shared HTML parsers and add a `save_evidence: bool = True` toggle in `opi/ingest.py`, harden raw GMP date handling in `opi/validate.py`, fix `opi/stage_preview.py` kwargs/coercion/display, fetch overview HTML on demand in `opi/stage_announce.py` for unannounced IPOs only, and resolve missing `listing_date` for closed unlogged IPOs in `scripts/watchdog.py`. Work splits across disjoint file ownership so `/swarm` workers never collide.

**Tech Stack:** Python 3.11+ (`/opt/anaconda3/bin/python` locally), BeautifulSoup4, pandas, pytest, `scripts/verify_all.py`, `scripts/ci_local.py`.

**Spec:** `docs/superpowers/specs/2026-11-30-telegram-pipeline-fixes-design.md`

## Global Constraints

- Work only on branch `fix/telegram-pipeline-bugs`; do not commit or push directly to `main`.
- Follow `PHASE_PROTOCOL.md`: every `FIXED` defect in `DEFECTS.md` must cite an existing, passing `tests/<file>.py::<test_name>`.
- Stage 1 non-goals: do not modify `app/main.py`, `D-026` in `DEFECTS.md`, GitHub Pages docs, or merge to `main`.
- All unit tests must mock HTTP/network calls under `tests/conftest.py` network quarantine.
- Use relative repository paths only (never place local home paths, file-scheme URLs, or real secrets in repository files; `scripts/verify_all.py` enforces this).
- Preserve `score_ipo` categorical `exchange` codes (`"BOTH"`, `"BSE"`, `"NSE"`) and never write pre-close live HTML into `data/evidence/`.
- Run Python checks with `/opt/anaconda3/bin/python`.

## Review Focus

1. **Pre-close snapshot poisoning:** If `stage_preview` at 11:45 AM IST writes `data/evidence/{subscription,gmp}/<listing>_<slug>.html`, `daily.yml` at 19:47 IST would reuse stale 11:45 AM data via `fetch_and_save_evidence` cache — Task 1 & Task 4 test `save_evidence=False` creates zero evidence files.
2. **Dec/Jan year rollover & stripped GMP cells:** An IPO closing `2027-01-02` whose InvestorGain GMP row says `31-Dec 23:37Sub: 4.2x` would roll to `2027-12-31` (`> close_date`) unless Dec-in-Jan maps to `year - 1` — Task 1 & Task 2 test this boundary explicitly.
3. **100% OFS (`fresh_issue_pct = 0.0`) or 100% Fresh (`ofs_pct = 0.0`) IPOs:** Mahanadi Coalfields lists only `Offer for Sale` (`Sale Type: OFS only`) with no `Fresh Issue` row, and truthy `or 50.0` in `stage_preview` overwrote `0.0` to `50.0` — Task 1, Task 4 & Task 5 test exact `0.0`/`100.0` preservation.
4. **Chittorgarh `"₹259 to ₹272"` price bands and `"₹TBD"` strings:** `format_announce_message` `.split("-")[-1]` failed on `"to"`, and `format_preview_message` printed `"₹TBD"` or `"₹₹191"` — Task 1, Task 4 & Task 5 test both formats.
5. **Closed Strategy 2 IPOs with empty `listing_date` and no network:** When `confirm_listing_date_from_overview` returns `None`, `check_unlogged_closing_ipos` must warn (`< 2` days post-close) or fail urgently (`>= 2` days post-close) instead of passing silently — Task 3 tests both resolved and unresolved paths.

---

### Task 1: Fix InvestorGain GMP Date Parsing, `save_evidence`, and Shared Overview Parser

**Files:**
- Modify: `opi/ingest.py:104-253`
- Modify: `tests/test_ingest.py:102-117` (plus new tests at end of file)
- Modify: `tests/test_gmp_discovery.py:47-71`

**Interfaces:**
- Produces:
  - `opi.ingest.parse_investorgain_gmp(html_text: str, close_date: str) -> Tuple[Optional[float], Optional[str]]` — returns ISO `"YYYY-MM-DD HH:MM"` (or `"YYYY-MM-DD"` when time absent).
  - `opi.ingest.ingest_ipo_data(company, listing_date, close_date, overview_url, subscription_url, gmp_url=None, proposed_values=None, save_evidence: bool = True) -> Dict[str, Any]`.
  - `opi.ingest.parse_chittorgarh_overview(html_text: str) -> Dict[str, Any]` — includes existing keys (`issue_price`, `lot_size`, `issue_size_cr`) plus `price_band` (str), `fresh_issue_pct` (float), `ofs_pct` (float), and `exchange` (`"BOTH"`, `"NSE"`, or `"BSE"`).

- [ ] **Step 1: Write failing tests in `tests/test_ingest.py` and update `test_gmp_discovery.py` assertions**

```python
def test_parse_investorgain_gmp_strips_sub_suffix_and_formats_iso():
    from opi.ingest import parse_investorgain_gmp
    html = """
    <table>
      <tr><th>GMP Date</th><th>GMP</th><th>Est</th></tr>
      <tr><td>30-Nov 18:02Sub: 3.10xC</td><td>₹1(0.52%)─</td><td>₹192</td></tr>
    </table>
    """
    gmp, as_of = parse_investorgain_gmp(html, "2026-11-30")
    assert gmp == 0.52
    assert as_of == "2026-11-30 18:02"


def test_parse_investorgain_gmp_dec_jan_rollover():
    from opi.ingest import _normalize_gmp_as_of, parse_investorgain_gmp
    assert _normalize_gmp_as_of("31-Dec 22:15Sub: 2.50xC", "2027-01-02") == "2026-12-31 22:15"
    html2 = """
    <table>
      <tr><td>2-Jan 18:00Sub: 4.10xC</td><td>₹25(12.5%)▲</td><td>₹225</td></tr>
    </table>
    """
    gmp2, as_of2 = parse_investorgain_gmp(html2, "2027-01-02")
    assert gmp2 == 12.5
    assert as_of2 == "2027-01-02 18:00"
```

Add `test_parse_chittorgarh_overview_extended_fields` covering mixed Fresh+OFS (e.g. Crystal Crop Protection table rows), `OFS only` (e.g. Mahanadi Coalfields: `fresh_issue_pct == 0.0`, `ofs_pct == 100.0`), single fixed price, `Listing At: BSE, NSE` -> `"BOTH"`, `NSE` -> `"NSE"`, `BSE` -> `"BSE"`. Add `test_ingest_ipo_data_no_save_evidence` asserting `save_evidence=False` fetches via `requests.get` without creating files under `data/evidence/`. Update `tests/test_ingest.py:117` (`"2026-11-02" in as_of`) and `tests/test_gmp_discovery.py:58,70` (`"2026-11-02" in as_of`, `"2026-10-19" in as_of2`).

- [ ] **Step 2: Run targeted tests to verify failure**

Run: `/opt/anaconda3/bin/python -m pytest tests/test_ingest.py tests/test_gmp_discovery.py -v`
Expected: FAIL on `"2026-11-30 18:02"` vs raw `"30-Nov 18:02Sub: 3.10xC"`, missing `price_band`/`fresh_issue_pct`/`ofs_pct`/`exchange`, and `save_evidence` unexpected kwarg.

- [ ] **Step 3: Update `opi/ingest.py`**
  - Add helper `_normalize_gmp_as_of(raw_cell: str, close_date: str) -> str` splitting off `"Sub:..."` / trailing markers, parsing day, month abbr, and optional `HH:MM`, resolving year from `close_date` (decrementing year if `close_dt.month == 1` and parsed month == `12`), returning `"YYYY-MM-DD HH:MM"` or `"YYYY-MM-DD"`.
  - Extend `parse_chittorgarh_overview(html_text)`: extract `price_band` (`"<low> - <high>"` or `"<price>"`), track `fresh_cr`, `ofs_cr`, `sale_type`, and compute `fresh_issue_pct`/`ofs_pct` rounded to 1 decimal; normalize `"Listing At"` / `"Exchange"` text into `"BOTH"`, `"NSE"`, or `"BSE"`.
  - Add `save_evidence: bool = True` parameter to `ingest_ipo_data(...)`; when `False`, fetch HTML via `requests.get(..., headers=DEFAULT_HEADERS, timeout=15)` checking `status_code == 200` without calling `fetch_and_save_evidence`.

- [ ] **Step 4: Run tests to verify pass**

Run: `/opt/anaconda3/bin/python -m pytest tests/test_ingest.py tests/test_gmp_discovery.py -v`
Expected: PASS (0 failures).

- [ ] **Step 5: Commit Task 1**

```bash
git add opi/ingest.py tests/test_ingest.py tests/test_gmp_discovery.py
git commit -m "fix(ingest): format GMP timestamps as ISO, extend overview parser, add save_evidence flag"
```

---

### Task 2: Harden `validate_timing_and_leakage` for Unnormalized GMP Date Strings

**Files:**
- Modify: `opi/validate.py:60-71`
- Modify: `tests/test_validation.py` (append new regression tests)

**Interfaces:**
- Consumes: `close_dt` parsed on line 32 of `opi/validate.py`.
- Produces: `opi.validate.validate_timing_and_leakage(...)` accepts both ISO strings and raw `"30-Nov 18:02Sub: 3.10xC"` / `"2-Nov 17:30"` strings while enforcing `gmp_as_of <= close_dt` and `< listing_dt`.

- [ ] **Step 1: Write failing tests in `tests/test_validation.py`**

```python
def test_validation_handles_raw_investorgain_gmp_date_string():
    ok, issues = validate_timing_and_leakage(
        close_date_str="2026-11-30",
        listing_date_str="2026-12-03",
        scored_at_str="2026-11-30T19:45:00+05:30",
        gmp_as_of_date_str="30-Nov 18:02Sub: 3.10xC",
    )
    assert ok is True, f"Raw InvestorGain string should normalize cleanly: {issues}"


def test_validation_rejects_leaked_and_garbage_raw_gmp_dates():
    ok_leak, issues_leak = validate_timing_and_leakage(
        close_date_str="2026-11-30",
        listing_date_str="2026-12-03",
        scored_at_str="2026-11-30T19:45:00+05:30",
        gmp_as_of_date_str="01-Dec 10:00Sub: 3.10xC",
    )
    assert ok_leak is False
    assert any("cannot be after close date" in i.lower() for i in issues_leak)

    ok_bad, issues_bad = validate_timing_and_leakage(
        close_date_str="2026-11-30",
        listing_date_str="2026-12-03",
        scored_at_str="2026-11-30T19:45:00+05:30",
        gmp_as_of_date_str="not-a-date",
    )
    assert ok_bad is False
    assert any("invalid gmp as_of_date" in i.lower() for i in issues_bad)
```

- [ ] **Step 2: Run targeted tests to verify failure**

Run: `/opt/anaconda3/bin/python -m pytest tests/test_validation.py -v`
Expected: FAIL on `Invalid GMP as_of_date` for `"30-Nov 18:02Sub: 3.10xC"`.

- [ ] **Step 3: Implement helper `_parse_gmp_as_of_date(raw_str: str, close_dt: date) -> date` in `opi/validate.py`**

Strip `"Sub:..."` / trailing junk; try `pd.to_datetime(cleaned).date()` if a 4-digit year is present; otherwise match `DD-Mon` (or `D-Mon`) with `close_dt.year` (handling Dec/Jan rollover); keep failing with `Invalid GMP as_of_date` on unparseable strings.

- [ ] **Step 4: Run tests to verify pass**

Run: `/opt/anaconda3/bin/python -m pytest tests/test_validation.py -v`
Expected: PASS.

- [ ] **Step 5: Commit Task 2**

```bash
git add opi/validate.py tests/test_validation.py
git commit -m "fix(validate): defensively parse raw InvestorGain GMP date strings"
```

---

### Task 3: Close Watchdog Blank `listing_date` Blind Spot

**Files:**
- Modify: `scripts/watchdog.py:331-415`
- Modify: `tests/test_watchdog.py` (append new tests)

**Interfaces:**
- Consumes: `opi.discover.confirm_listing_date_from_overview`.
- Produces: `scripts.watchdog.check_unlogged_closing_ipos(...)` attempts `confirm_listing_date_from_overview(overview_url)` when a closed unlogged IPO lacks `listing_date`, and flags unresolved closed IPOs (`UNKNOWN_LISTING_DATE_UNSCORED` urgent FAIL when `>= 2` days past close or `close_date` missing; `[WARN]` when `< 2` days past close).

- [ ] **Step 1: Write failing tests in `tests/test_watchdog.py`**

Add tests:
1. `test_watchdog_resolves_blank_listing_date_via_overview(tmp_path)`: closed unlogged IPO with `listing_date: ""`, `close_date: "2026-11-28"`, `overview_url: "https://example.com/ipo/test/1/"`, mocking `confirm_listing_date_from_overview` -> returns `date(2026, 12, 2)` with `current_date=date(2026, 11, 30)` -> returns `ok=False`, `IMPENDING_LISTING_UNSCORED`.
2. `test_watchdog_flags_unresolved_blank_listing_date_closed_ipo(tmp_path)`: closed unlogged IPO 3 days past close with `listing_date: ""` and `confirm_listing_date_from_overview` returning `None` -> returns `ok=False` (`UNKNOWN_LISTING_DATE_UNSCORED`), never silent PASS. Also verify `< 2` days past close returns `ok=True` with `[WARN]`.

- [ ] **Step 2: Run targeted tests to verify failure**

Run: `/opt/anaconda3/bin/python -m pytest tests/test_watchdog.py -v`
Expected: FAIL (`check_unlogged_closing_ipos` currently skips `listing_date: ""` and returns `True`).

- [ ] **Step 3: Update `check_unlogged_closing_ipos` in `scripts/watchdog.py`**

Inside the candidate loop after skipping `logged`/`master`: parse `cd` and evaluate `is_closed` first; if `raw_ld` cannot be parsed into `ld` and `is_closed` is `True`, attempt `confirm_listing_date_from_overview(overview_url)` when `overview_url` is set. If still unresolved, append urgent issue (`UNKNOWN_LISTING_DATE_UNSCORED`) when `(today - cd).days >= 2` or `cd is None`, else append a `[WARN]`.

- [ ] **Step 4: Run tests to verify pass**

Run: `/opt/anaconda3/bin/python -m pytest tests/test_watchdog.py -v`
Expected: PASS.

- [ ] **Step 5: Commit Task 3**

```bash
git add scripts/watchdog.py tests/test_watchdog.py
git commit -m "fix(watchdog): confirm or alert on closed unlogged IPOs missing listing_date"
```

---

### Task 4: Fix `stage_preview.py` Live Ingestion Kwargs, Display, and Zero-Value Preservation

**Files:**
- Modify: `opi/stage_preview.py:173-195, 277-377`
- Modify: `tests/test_stage_preview.py` (append new tests)

**Interfaces:**
- Consumes (from Task 1): `opi.ingest.ingest_ipo_data(..., subscription_url=..., listing_date=..., close_date=..., gmp_url=..., save_evidence=False)`.
- Produces: Fixed `run_preview_stage` and `format_preview_message` handling missing/TBD fields cleanly, reading `gmp_as_of_date`, never rendering `₹TBD`, and preserving `0.0` for `fresh_issue_pct`/`ofs_pct`/subscriptions.

- [ ] **Step 1: Write failing tests in `tests/test_stage_preview.py`**

Add tests:
1. `test_preview_stage_calls_ingest_with_correct_kwargs_and_preserves_zero_fresh`: passes a Strategy 2 candidate closing today with `overview_url`, `sub_url`, `gmp_url`, `issue_price: ""`, `issue_size_cr: ""`; mocks `ingest_ipo_data` asserting it is called with `subscription_url=`, `listing_date=`, `close_date=`, `save_evidence=False` (and returns `fresh_issue_pct=0.0, ofs_pct=100.0, gmp_pct=0.52, gmp_as_of_date="2026-11-30 11:40", issue_price=191.0, lot_size=78, issue_size_cr=360.76, sub_qib=1.77, sub_nii=2.98, sub_retail=7.31, sub_total=3.1, exchange="BOTH"`). Asserts `score_ipo` receives `fresh_issue_pct == 0.0`, `ofs_pct == 100.0`, `exchange == "BOTH"`, and the preview message includes `"2026-11-30 11:40"`, `"₹191"`, and computed recommendation (`SKIP`).
2. `test_format_preview_message_no_rupee_tbd`: asserts `"₹TBD"` and `"₹₹"` never appear when `issue_price="TBD"` or `issue_price="₹191"`.

- [ ] **Step 2: Run targeted tests to verify failure**

Run: `/opt/anaconda3/bin/python -m pytest tests/test_stage_preview.py -v`
Expected: FAIL (`TypeError` on `sub_url` / missing args, `"₹TBD"` present, `fresh_issue_pct == 50.0`).

- [ ] **Step 3: Update `opi/stage_preview.py`**
  - In `format_preview_message`: format `issue_price` as `"TBD"` when empty/`"TBD"`, else `f"₹{str(issue_price).lstrip('₹')}"`.
  - In `run_preview_stage`: derive `sub_url = sub_url or derive_subscription_url(overview_url)` when `overview_url` present; call `ingest_ipo_data(company=company, listing_date=listing_date or close_date, close_date=close_date, overview_url=overview_url, subscription_url=sub_url, gmp_url=gmp_url, save_evidence=False)`; replace truthiness `or` with explicit missing-value helper treating `None`, `""`, `"TBD"`, `"NONE"`, `"NAN"` as missing (while preserving `0.0`!); read `parsed.get("gmp_as_of_date") or parsed.get("gmp_as_of")`; pass parsed/candidate `fresh_issue_pct` (`fresh_pct` alias) and `ofs_pct` without `or 50.0` erasing `0.0`; pass resolved `exchange` (`"BOTH"` default).

- [ ] **Step 4: Run tests to verify pass**

Run: `/opt/anaconda3/bin/python -m pytest tests/test_stage_preview.py tests/test_alert_lifecycle_simulation.py tests/test_part1_hardening.py -v`
Expected: PASS.

- [ ] **Step 5: Commit Task 4**

```bash
git add opi/stage_preview.py tests/test_stage_preview.py
git commit -m "fix(preview): fix ingest_ipo_data kwargs, save_evidence=False, gmp_as_of_date, and zero coercion"
```

---

### Task 5: Enrich Unannounced IPOs from Chittorgarh Overview in `stage_announce.py`

**Files:**
- Modify: `opi/stage_announce.py:18-124`
- Modify: `tests/test_stage_announce.py` (append new tests)

**Interfaces:**
- Consumes (from Task 1): `opi.ingest.parse_chittorgarh_overview`.
- Produces: `opi.stage_announce.run_announce_stage` fetches `overview_url` for unannounced candidates lacking structure fields and merges parsed values into the candidate dict copy; `format_announce_message` accepts `fresh_issue_pct` / `fresh_pct`, displays `"BOTH"` as `"NSE / BSE"`, treats blank strings as `"TBD"`, and computes `min_bid` using regex for any band syntax.

- [ ] **Step 1: Write failing tests in `tests/test_stage_announce.py`**

Add tests:
1. `test_announce_enriches_strategy2_candidate_from_overview(tmp_path)`: passes Strategy 2 candidate (`issue_price: ""`, `issue_size_cr: ""`, `overview_url: "https://www.chittorgarh.com/ipo/encube-ethicals-ipo/9999/"`), mocks `requests.get` returning Chittorgarh overview HTML (`Price Band: ₹259 to ₹272`, `Lot Size: 55 Shares`, `Total Issue Size: 1,67,54,274 shares (agg. up to ₹ 455.49 Cr)`, `Fresh Issue: ₹ 354.77 Cr`, `Offer for Sale: ₹ 100.71 Cr`, `Listing At: BSE, NSE`). Asserts sent Telegram text contains `"₹259 - 272"`, `"55 shares"`, `"₹14,960"`, `"₹455.49 Cr"`, `"77.9%"`, `"22.1%"`, `"NSE / BSE"`, and no `"TBD"`; verifies rerun does NOT refetch HTTP when `already_sent` is `True`.
2. `test_announce_handles_overview_fetch_failure_gracefully(tmp_path)`: mocks `requests.get` raising timeout; asserts announce still completes gracefully without crashing.

- [ ] **Step 2: Run targeted tests to verify failure**

Run: `/opt/anaconda3/bin/python -m pytest tests/test_stage_announce.py -v`
Expected: FAIL (`run_announce_stage` does not fetch `overview_url`, prints `TBD`).

- [ ] **Step 3: Update `opi/stage_announce.py`**
  - In `format_announce_message`: normalize empty strings to `"TBD"`; check `fresh_pct` then `fresh_issue_pct` with `is not None`; map `exchange` `"BOTH"` (case-insensitive) to `"NSE / BSE"`; extract numbers via `re.findall(r"\d+(?:\.\d+)?", ...)` for `min_bid` computation.
  - In `run_announce_stage`: after `already_sent` check, if `cand.get("overview_url")` and any core field (`price_band`/`issue_price`, `lot_size`, `issue_size_cr`, `fresh_pct`/`fresh_issue_pct`, `ofs_pct`) is empty/missing/`"TBD"`, fetch `overview_url` via `requests.get(..., headers=DEFAULT_HEADERS, timeout=15)` (inside `try/except`), parse with `parse_chittorgarh_overview(resp.text)`, and merge missing fields into a shallow copy of `cand`.

- [ ] **Step 4: Run tests to verify pass**

Run: `/opt/anaconda3/bin/python -m pytest tests/test_stage_announce.py tests/test_part1_hardening.py tests/test_alert_lifecycle_simulation.py -v`
Expected: PASS.

- [ ] **Step 5: Commit Task 5**

```bash
git add opi/stage_announce.py tests/test_stage_announce.py
git commit -m "fix(announce): enrich unannounced IPO structure from Chittorgarh overview HTML"
```

---

### Task 6: Register Defects `D-133`–`D-136` and Run Full Integration Verification

**Files:**
- Modify: `DEFECTS.md` (append `D-133`..`D-136` after `D-132`)

**Interfaces:**
- Consumes: Exact passing test paths and function names from Tasks 1–5.
- Produces: Compliant `DEFECTS.md` rows verified by `scripts/verify_all.py`.

- [ ] **Step 1: Append `D-133`–`D-136` to `DEFECTS.md`**
  - `D-133` (`High`, `FIXED`): InvestorGain GMP cell `'DD-Mon HH:MMSub: ...'` passed unnormalized to `validate_timing_and_leakage`, blocking `FORWARD` scoring (`Crystal Crop Protection`, `Mahanadi Coalfields`, `Foodlink`). Test: `tests/test_ingest.py::test_parse_investorgain_gmp_strips_sub_suffix_and_formats_iso` (plus `test_validation.py`).
  - `D-134` (`High`, `FIXED`): `opi/stage_preview.py` passed invalid kwargs (`sub_url`, missing dates) to `ingest_ipo_data`, risked writing live 11:45 AM snapshots over final evidence cache, checked wrong `gmp_as_of` key, printed `₹TBD`, and overwrote `0.0` ratios with `50.0`. Test: `tests/test_stage_preview.py::test_preview_stage_calls_ingest_with_correct_kwargs_and_preserves_zero_fresh`.
  - `D-135` (`High`, `FIXED`): `opi/stage_announce.py` formatted bare Strategy 2 discovery dicts with `TBD` fields instead of fetching `overview_url` via `parse_chittorgarh_overview`. Test: `tests/test_stage_announce.py::test_announce_enriches_strategy2_candidate_from_overview`.
  - `D-136` (`Medium`, `FIXED`): `scripts/watchdog.py::check_unlogged_closing_ipos` skipped closed unlogged IPOs with empty `listing_date` (`confirm_overview=False`) instead of confirming overview or alerting. Test: `tests/test_watchdog.py::test_watchdog_resolves_blank_listing_date_via_overview`.

- [ ] **Step 2: Commit `DEFECTS.md`**

```bash
git add DEFECTS.md
git commit -m "docs(defects): register Stage 1 fixes D-133 through D-136"
```

- [ ] **Step 3: Full Verification Suite (`verifier` worker)**
  - Run `/opt/anaconda3/bin/python -m pytest -rs -q` (expect 0 failed; all new regression tests passing alongside 455+ existing).
  - Run `/opt/anaconda3/bin/python scripts/verify_all.py` (expect 0 FAIL).
  - Run `/opt/anaconda3/bin/python scripts/verify_extra.py` (expect 0 FAIL).
  - Run `/opt/anaconda3/bin/python scripts/ci_local.py` (expect `CI_LOCAL: PASS`).
  - Inspect full `git diff origin/main..HEAD -- opi/ scripts/ DEFECTS.md tests/` to ensure surgical changes only and zero Stage 2 leakage.
