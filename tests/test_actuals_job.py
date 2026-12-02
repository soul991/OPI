#!/usr/bin/env python3
"""tests/test_actuals_job.py - Unit and regression tests for automated outcome recording (D-066, D-068, D-069).

Validates:
1. Tier 1 success path (official exchange evidence).
2. Tier 2 success path (yfinance + agreeing independent second source <= 1.0%).
3. Tier 2 divergence (> 1.0% tolerance -> PENDING_REVIEW).
4. Tier 2 missing second source (-> PENDING_REVIEW).
5. Listing-day before 16:00 IST (D-069: SKIPPED_MARKET_IN_PROGRESS).
6. Row already recorded (no overwrite).
7. Redirect to non-exchange host during exchange fetch (security rejection).

Uses synthetic fixtures and temporary directories only (never in data/).
"""

from __future__ import annotations

import json
from datetime import date, datetime, time, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pandas as pd
import pytest

from opi.actuals import (
    ActualsEvidenceError,
    execute_two_tier_outcome_chain,
    fetch_yfinance_first_session_open,
    is_listing_ready_for_actuals,
    latest_manifest,
    record_actual_from_tier2,
    record_actual_from_tier2_arbitrated,
    record_actual_from_tier2b,
)
from opi.log import IST

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def synthetic_env(tmp_path: Path):
    """Set up an isolated synthetic prediction log and evidence directory."""
    log_dir = tmp_path / "predictions"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "prediction_log.csv"

    ev_dir = tmp_path / "data" / "evidence" / "actuals"
    ev_dir.mkdir(parents=True, exist_ok=True)

    # Synthetic past listed IPO (listing date 2026-10-28)
    features_json = json.dumps({
        "issue_price": 100.0,
        "nse_symbol": "SYNTH",
        "bse_code": "599999",
        "overview_url": "https://www.chittorgarh.com/ipo/synthetic-corp-ipo/9999/",
        "source_urls": ["https://www.chittorgarh.com/ipo/synthetic-corp-ipo/9999/"]
    })
    rows = [
        {
            "scored_at": "2026-10-25T18:30:00+05:30",
            "company": "Synthetic Corp",
            "listing_date": "2026-10-28",
            "close_date": "2026-10-25",
            "pred_gain_pct": "15.0",
            "pred_prob_gt10": "0.65",
            "gmp_pct_at_scoring": "12.0",
            "actual_gain_pct": "",
            "status": "FORWARD",
            "notes": "Synthetic test forward row",
            "model_version": "v4.0.0-champion",
            "features_snapshot_json": features_json
        }
    ]
    df = pd.DataFrame(rows)
    df.to_csv(log_file, index=False)

    return {
        "root": tmp_path,
        "log_path": log_file,
        "ev_dir": ev_dir,
        "company": "Synthetic Corp",
        "listing_date": date(2026, 10, 28),
    }


def test_is_listing_ready_for_actuals_market_hours_rule():
    """D-069: Test timing rule for listing day market hours."""
    l_date = date(2026, 10, 30)

    # 1. Past date: always ready
    ready, msg = is_listing_ready_for_actuals(date(2026, 10, 28), current_dt=datetime(2026, 10, 30, 10, 0, tzinfo=IST))
    assert ready is True
    assert "passed" in msg

    # 2. Today before 16:00 IST: not ready (market in progress)
    ready, msg = is_listing_ready_for_actuals(l_date, current_dt=datetime(2026, 10, 30, 11, 30, tzinfo=IST))
    assert ready is False
    assert "in progress" in msg

    ready, msg = is_listing_ready_for_actuals(l_date, current_dt=datetime(2026, 10, 30, 15, 59, tzinfo=IST))
    assert ready is False
    assert "in progress" in msg

    # 3. Today at or after 16:00 IST: ready
    ready, msg = is_listing_ready_for_actuals(l_date, current_dt=datetime(2026, 10, 30, 16, 0, tzinfo=IST))
    assert ready is True
    assert "post-market" in msg

    ready, msg = is_listing_ready_for_actuals(l_date, current_dt=datetime(2026, 10, 30, 18, 30, tzinfo=IST))
    assert ready is True

    # 4. Future date: not ready
    ready, msg = is_listing_ready_for_actuals(date(2026, 11, 2), current_dt=datetime(2026, 10, 30, 18, 0, tzinfo=IST))
    assert ready is False
    assert "future" in msg


def test_tier2_success_with_agreeing_second_source(synthetic_env, monkeypatch):
    """D-066, D-068: Tier 2 succeeds when yfinance and second source agree <= 1.0%."""
    mock_hist = pd.DataFrame(
        [{"Open": 125.00, "High": 130.0, "Low": 120.0, "Close": 128.0, "Volume": 1000}],
        index=[pd.Timestamp("2026-10-28 00:00:00+05:30")]
    )
    mock_sec_html = "<html><body><table><tr><td>Open</td><td>₹125.20</td></tr></table></body></html>"

    monkeypatch.setattr("opi.actuals.ROOT_DIR", synthetic_env["root"])
    monkeypatch.setattr("opi.log.ROOT_DIR", synthetic_env["root"])

    res = execute_two_tier_outcome_chain(
        company=synthetic_env["company"],
        log_path=synthetic_env["log_path"],
        current_dt=datetime(2026, 10, 30, 18, 0, tzinfo=IST),
        mock_yfinance_history=mock_hist,
        mock_second_source_text=mock_sec_html,
        mock_nse_symbol="SYNTH",
    )

    assert res["status"] == "RECORDED"
    assert res["tier"] == "tier2"
    assert res["official_opening_price"] == 125.00
    assert res["actual_gain_pct"] == 25.0

    df = pd.read_csv(synthetic_env["log_path"])
    row = df.iloc[0]
    assert float(row["actual_gain_pct"]) == 25.0
    assert "outcome_source=tier2" in str(row["notes"])


def test_tier2_disagreement_returns_pending_review(synthetic_env, monkeypatch):
    """D-068: If yfinance and second source diverge > 1.0%, write PENDING_REVIEW and do not record."""
    mock_hist = pd.DataFrame(
        [{"Open": 100.00, "High": 105.0, "Low": 98.0, "Close": 102.0, "Volume": 1000}],
        index=[pd.Timestamp("2026-10-28 00:00:00+05:30")]
    )
    mock_sec_html = "<html><body><table><tr><td>Open</td><td>₹115.00</td></tr></table></body></html>"

    monkeypatch.setattr("opi.actuals.ROOT_DIR", synthetic_env["root"])
    monkeypatch.setattr("opi.log.ROOT_DIR", synthetic_env["root"])

    res = execute_two_tier_outcome_chain(
        company=synthetic_env["company"],
        log_path=synthetic_env["log_path"],
        current_dt=datetime(2026, 10, 30, 18, 0, tzinfo=IST),
        mock_yfinance_history=mock_hist,
        mock_second_source_text=mock_sec_html,
        mock_nse_symbol="SYNTH",
    )

    assert res["status"] == "PENDING_REVIEW"
    assert "diverge beyond 1.0%" in res["reason"]

    df = pd.read_csv(synthetic_env["log_path"], keep_default_na=False)
    assert df.iloc[0]["actual_gain_pct"] == ""


def test_tier2_missing_second_source_returns_pending_review(synthetic_env, monkeypatch):
    """D-068: If second source is unavailable or unparseable, write PENDING_REVIEW."""
    mock_hist = pd.DataFrame(
        [{"Open": 100.00, "High": 105.0, "Low": 98.0, "Close": 102.0, "Volume": 1000}],
        index=[pd.Timestamp("2026-10-28 00:00:00+05:30")]
    )
    mock_sec_html = "<html><body><p>Page without price table</p></body></html>"

    monkeypatch.setattr("opi.actuals.ROOT_DIR", synthetic_env["root"])
    monkeypatch.setattr("opi.log.ROOT_DIR", synthetic_env["root"])

    res = execute_two_tier_outcome_chain(
        company=synthetic_env["company"],
        log_path=synthetic_env["log_path"],
        current_dt=datetime(2026, 10, 30, 18, 0, tzinfo=IST),
        mock_yfinance_history=mock_hist,
        mock_second_source_text=mock_sec_html,
        mock_nse_symbol="SYNTH",
    )

    assert res["status"] == "PENDING_REVIEW"
    assert "second source missing" in res["reason"]

    df = pd.read_csv(synthetic_env["log_path"], keep_default_na=False)
    assert df.iloc[0]["actual_gain_pct"] == ""


def test_listing_day_before_close_skipped(synthetic_env):
    """D-069: On listing date itself, do not record before 16:00 IST."""
    clock_before_close = datetime(2026, 10, 28, 12, 0, tzinfo=IST)
    res = execute_two_tier_outcome_chain(
        company=synthetic_env["company"],
        log_path=synthetic_env["log_path"],
        current_dt=clock_before_close,
        mock_nse_symbol="SYNTH",
    )
    assert res["status"] == "SKIPPED_MARKET_IN_PROGRESS"
    assert "market session is in progress" in res["reason"]


def test_row_already_recorded_is_skipped(synthetic_env):
    """Never overwrite an existing recorded outcome."""
    df = pd.read_csv(synthetic_env["log_path"])
    df["actual_gain_pct"] = df["actual_gain_pct"].astype(object)
    df.loc[0, "actual_gain_pct"] = 32.5
    df.to_csv(synthetic_env["log_path"], index=False)

    res = execute_two_tier_outcome_chain(
        company=synthetic_env["company"],
        log_path=synthetic_env["log_path"],
        current_dt=datetime(2026, 10, 30, 18, 0, tzinfo=IST),
        mock_nse_symbol="SYNTH",
    )
    assert res["status"] == "SKIPPED_ALREADY_RECORDED"

    df_check = pd.read_csv(synthetic_env["log_path"])
    assert float(df_check.iloc[0]["actual_gain_pct"]) == 32.5


def test_redirect_to_non_exchange_host_rejected(monkeypatch):
    """Exchange fetches must reject redirects to untrusted hosts."""
    from opi import actuals
    class R:
        is_redirect = True
        is_permanent_redirect = False
        status_code = 302
        headers = {"Location": "https://malicious-external-site.com/quote"}
        def __enter__(self): return self
        def __exit__(self, *a): return False

    monkeypatch.setattr(actuals.requests, "get", lambda *a, **k: R())
    with pytest.raises(ActualsEvidenceError, match="must use HTTPS on NSE or BSE"):
        actuals._fetch_exchange_page("https://www.nseindia.com/api/quote-equity?symbol=TEST")


def test_two_tier_probe_committed():
    """D-068: source_probe.md must exist and document exchange reachability and source chain."""
    probe_md = Path(__file__).resolve().parents[1] / "phases" / "Phase 14" / "source_probe.md"
    assert probe_md.exists(), "phases/Phase 14/source_probe.md must exist"
    content = probe_md.read_text(encoding="utf-8")
    assert "403" in content
    assert "yfinance" in content


# ==============================================================================
# D-072 REGRESSION TESTS: Never record another day's price
# ==============================================================================

def test_yfinance_rejects_missing_listing_day_bar_paras_data():
    """D-072: Paras Healthcare real two-bar history lacks 2026-10-28 bar.
    Must return LISTING_DAY_BAR_MISSING and NOT fall back to 2026-10-29 bar (721.0).
    """
    paras_ev = ROOT / "data" / "evidence" / "actuals" / "2026-10-28_paras-healthcare-limited_fe823e2ba992.txt"
    assert paras_ev.exists(), f"Paras evidence missing: {paras_ev}"
    df = pd.read_json(paras_ev, orient="index")

    val, err, raw = fetch_yfinance_first_session_open("PARAS.NS", date(2026, 10, 28), mock_history=df)
    assert val is None, f"Expected None for missing listing-day bar, got {val}"
    assert err == "LISTING_DAY_BAR_MISSING: first bar is 2026-10-29, listing date 2026-10-28"
    assert raw is not None


def test_yfinance_accepts_valid_listing_day_bar():
    """D-072: When listing-day bar exists in history, open price is returned."""
    mock_df = pd.DataFrame(
        [{"Open": 720.0, "High": 730.0, "Low": 710.0, "Close": 725.0, "Volume": 50000}],
        index=[pd.Timestamp("2026-10-28 00:00:00+05:30")]
    )
    val, err, raw = fetch_yfinance_first_session_open("PARAS.NS", date(2026, 10, 28), mock_history=mock_df)
    assert val == 720.0
    assert err is None
    assert raw is not None


def test_yfinance_timezone_edge_case_utc_rollover():
    """D-072: A bar stamped 18:30Z the day before is 00:00 IST the next day."""
    # 2026-10-27 18:30:00 UTC == 2026-10-28 00:00:00 IST
    mock_df = pd.DataFrame(
        [{"Open": 1358.0, "High": 1400.0, "Low": 1350.0, "Close": 1390.0, "Volume": 100000}],
        index=[pd.Timestamp("2026-10-27 18:30:00+00:00")]
    )
    # Check target_date 2026-10-28 (IST match) -> passes
    val_pass, err_pass, _ = fetch_yfinance_first_session_open("TEST.NS", date(2026, 10, 28), mock_history=mock_df)
    assert val_pass == 1358.0
    assert err_pass is None

    # Check target_date 2026-10-27 (IST mismatch) -> rejected
    val_fail, err_fail, _ = fetch_yfinance_first_session_open("TEST.NS", date(2026, 10, 27), mock_history=mock_df)
    assert val_fail is None
    assert err_fail == "LISTING_DAY_BAR_MISSING: first bar is 2026-10-28, listing date 2026-10-27"


def test_yfinance_accepts_jio_saved_data():
    """D-072: Jio Platforms real saved evidence has 2026-10-28 IST bar and passes."""
    jio_ev = ROOT / "data" / "evidence" / "actuals" / "2026-10-28_jio-platforms-limited_679a4ce1c8e3.txt"
    assert jio_ev.exists(), f"Jio evidence missing: {jio_ev}"
    df = pd.read_json(jio_ev, orient="index")

    val, err, raw = fetch_yfinance_first_session_open("JIO.NS", date(2026, 10, 28), mock_history=df)
    assert val == 1358.0
    assert err is None
    assert raw is not None


def test_tier2_returns_skipped_no_match_on_missing_bar(synthetic_env, monkeypatch):
    """D-072 + D-096: Missing listing-day bar yields SKIPPED_NO_MATCH in Tier 2 and falls back to Tier 2b."""
    # History only has bar for 2026-10-29, but listing_date is 2026-10-28
    mock_hist = pd.DataFrame(
        [{"Open": 721.0, "High": 785.0, "Low": 720.0, "Close": 775.0, "Volume": 1000}],
        index=[pd.Timestamp("2026-10-29 00:00:00+05:30")]
    )
    mock_sec_html = "<html><body><h1>Synthetic Corp</h1><p>2026-10-28</p><table><tr><td>Open</td><td>₹720.00</td></tr></table></body></html>"

    monkeypatch.setattr("opi.actuals.ROOT_DIR", synthetic_env["root"])
    monkeypatch.setattr("opi.log.ROOT_DIR", synthetic_env["root"])

    t2_res = record_actual_from_tier2(
        company=synthetic_env["company"],
        listing_date=synthetic_env["listing_date"],
        issue_price=Decimal("100.0"),
        nse_symbol="SYNTH",
        bse_code="599999",
        overview_url="https://www.chittorgarh.com/ipo/synthetic-corp-ipo/9999/",
        quote_url=None,
        log_path=synthetic_env["log_path"],
        mock_yfinance_history=mock_hist,
        mock_second_source_text=mock_sec_html,
    )
    assert t2_res["status"] == "SKIPPED_NO_MATCH"
    assert "LISTING_DAY_BAR_MISSING" in t2_res["reason"]

    res = execute_two_tier_outcome_chain(
        company=synthetic_env["company"],
        log_path=synthetic_env["log_path"],
        current_dt=datetime(2026, 10, 30, 18, 0, tzinfo=IST),
        mock_yfinance_history=mock_hist,
        mock_second_source_text=mock_sec_html,
        mock_nse_symbol="SYNTH",
    )

    assert res["status"] == "SKIPPED_TIER2B_UNAVAILABLE"
    assert "LISTING_DAY_BAR_MISSING" in res["reason"]

    # Prediction log must remain unpopulated
    df = pd.read_csv(synthetic_env["log_path"], keep_default_na=False)
    assert df.iloc[0]["actual_gain_pct"] == ""


def test_runner_probe_committed_and_verified():
    """D-074: phases/Phase 15/source_probe_runner.md produced by runner with Linux and run ID."""
    probe_md = Path(__file__).resolve().parents[1] / "phases" / "Phase 15" / "source_probe_runner.md"
    assert probe_md.exists(), "phases/Phase 15/source_probe_runner.md must exist"
    content = probe_md.read_text(encoding="utf-8")
    assert "linux" in content.lower()
    assert "GitHub Actions run ID:" in content
    assert "403" in content


def test_tier2b_dual_source_agreement_recorded(synthetic_env, monkeypatch):
    """D-096: When Tier 2 primary source lacks listing-day bar, Tier 2b dual independent non-Yahoo sources record outcome."""
    mock_hist = pd.DataFrame(
        [{"Open": 721.0, "High": 785.0, "Low": 720.0, "Close": 775.0, "Volume": 1000}],
        index=[pd.Timestamp("2026-10-29 00:00:00+05:30")]
    )
    mock_sec_a = "<html><body><h1>Synthetic Corp</h1><p>Listing Date: 2026-10-28</p><table><tr><td>Open</td><td>₹120.00</td></tr></table></body></html>"
    mock_sec_b = "<html><body><h1>Synthetic Corp</h1><p>On 2026-10-28, shares listed at ₹120.50 on NSE</p></body></html>"

    monkeypatch.setattr("opi.actuals.ROOT_DIR", synthetic_env["root"])
    monkeypatch.setattr("opi.log.ROOT_DIR", synthetic_env["root"])

    res = execute_two_tier_outcome_chain(
        company=synthetic_env["company"],
        log_path=synthetic_env["log_path"],
        current_dt=datetime(2026, 10, 30, 18, 0, tzinfo=IST),
        mock_yfinance_history=mock_hist,
        mock_second_source_text=mock_sec_a,
        mock_tier2b_source_b_text=mock_sec_b,
        mock_tier2b_source_b_url="https://groww.in/blog/synthetic-corp-lists",
        mock_nse_symbol="SYNTH",
    )

    assert res["status"] == "RECORDED"
    assert res["tier"] == "tier2b"
    assert res["official_opening_price"] == 120.25
    assert res["actual_gain_pct"] == 20.25

    df = pd.read_csv(synthetic_env["log_path"], keep_default_na=False)
    assert float(df.iloc[0]["actual_gain_pct"]) == 20.25
    assert "outcome_source=tier2b" in df.iloc[0]["notes"]

    from pathlib import Path as _Path
    from opi.actuals import latest_manifest as _latest_manifest

    ev_dir = synthetic_env["ev_dir"]
    manifest_a = _latest_manifest(ev_dir, "2026-10-28_synthetic-corp_chittorgarh_tier2b")
    manifest_b = _latest_manifest(ev_dir, "2026-10-28_synthetic-corp_groww_tier2b")
    assert manifest_a is not None
    assert manifest_b is not None
    json_a = _Path(manifest_a["_manifest_path"])
    json_b = _Path(manifest_b["_manifest_path"])
    txt_a = ev_dir / manifest_a["snapshot_file"]
    txt_b = ev_dir / manifest_b["snapshot_file"]

    assert txt_a.exists()
    assert json_a.exists()
    assert txt_b.exists()
    assert json_b.exists()


def test_tier2b_divergence_beyond_tolerance_rejected(synthetic_env, monkeypatch):
    """D-096: Tier 2b sources diverging > 1.0% return SKIPPED_TIER2B_DISAGREE and record nothing."""
    mock_hist = pd.DataFrame(
        [{"Open": 721.0, "High": 785.0, "Low": 720.0, "Close": 775.0, "Volume": 1000}],
        index=[pd.Timestamp("2026-10-29 00:00:00+05:30")]
    )
    mock_sec_a = "<html><body><h1>Synthetic Corp</h1><p>Listing Date: 2026-10-28</p><table><tr><td>Open</td><td>₹120.00</td></tr></table></body></html>"
    mock_sec_b = "<html><body><h1>Synthetic Corp</h1><p>On 2026-10-28, shares listed at ₹125.00 on NSE</p></body></html>"

    monkeypatch.setattr("opi.actuals.ROOT_DIR", synthetic_env["root"])
    monkeypatch.setattr("opi.log.ROOT_DIR", synthetic_env["root"])

    res = execute_two_tier_outcome_chain(
        company=synthetic_env["company"],
        log_path=synthetic_env["log_path"],
        current_dt=datetime(2026, 10, 30, 18, 0, tzinfo=IST),
        mock_yfinance_history=mock_hist,
        mock_second_source_text=mock_sec_a,
        mock_tier2b_source_b_text=mock_sec_b,
        mock_tier2b_source_b_url="https://groww.in/blog/synthetic-corp-lists",
        mock_nse_symbol="SYNTH",
    )

    assert res["status"] == "SKIPPED_TIER2B_DISAGREE"
    df = pd.read_csv(synthetic_env["log_path"], keep_default_na=False)
    assert df.iloc[0]["actual_gain_pct"] == ""


# ==============================================================================
# D-096 HARDENING TESTS (Conditions (a)-(f))
# ==============================================================================


class _FakeTier2bResp:
    """Minimal HTTP response double for offline Groww/Chittorgarh Tier 2b tests."""

    def __init__(self, status_code: int = 200, text: str = "", url: str = "https://groww.in/"):
        self.status_code = status_code
        self.content = text.encode("utf-8")
        self.text = text
        self.url = url
        self.headers = {"Content-Type": "text/html"}
        self.is_redirect = False
        self.is_permanent_redirect = False

    def close(self):
        return None


def _write_forward_row(
    tmp_path: Path,
    *,
    company: str = "Paras Healthcare Limited",
    listing_date: str = "2026-10-28",
    features: dict[str, Any] | None = None,
) -> Path:
    log_dir = tmp_path / "predictions"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "prediction_log.csv"
    feats = (
        features
        if features is not None
        else {
            "issue_price": 100.0,
            "nse_symbol": "PARAS",
            "bse_code": "544999",
            "overview_url": "https://www.chittorgarh.com/ipo/paras-healthcare-ipo/2256/",
        }
    )
    row = {
        "scored_at": "2026-10-25T18:30:00+05:30",
        "company": company,
        "listing_date": listing_date,
        "close_date": "2026-10-25",
        "pred_gain_pct": "15.0",
        "pred_prob_gt10": "0.65",
        "gmp_pct_at_scoring": "12.0",
        "actual_gain_pct": "",
        "status": "FORWARD",
        "notes": "D-096 test row",
        "model_version": "v4.0.0-champion",
        "features_snapshot_json": json.dumps(feats),
    }
    pd.DataFrame([row]).to_csv(log_file, index=False)
    return log_file


def test_tier2b_same_day_cutoff_blocked_before_1600_and_allowed_after(synthetic_env, monkeypatch):
    """D-096 (a): TIER2B_SAME_DAY_CUTOFF_IST == 16:00; same-day Tier 2b blocked <16:00 and allowed >=16:00 IST."""
    import opi.actuals as actuals

    assert getattr(actuals, "TIER2B_SAME_DAY_CUTOFF_IST", None) == time(16, 0)

    monkeypatch.setattr("opi.actuals.ROOT_DIR", synthetic_env["root"])
    monkeypatch.setattr("opi.log.ROOT_DIR", synthetic_env["root"])

    mock_hist = pd.DataFrame(
        [{"Open": 721.0, "High": 785.0, "Low": 720.0, "Close": 775.0, "Volume": 1000}],
        index=[pd.Timestamp("2026-10-29 00:00:00+05:30")],
    )
    mock_sec_a = (
        "<html><body><h1>Synthetic Corp</h1><p>2026-10-28</p>"
        "<table><tr><td>Open</td><td>₹120.00</td></tr></table></body></html>"
    )
    mock_sec_b = "<html><body><h1>Synthetic Corp</h1><p>On 2026-10-28, shares listed at ₹120.50 on NSE</p></body></html>"

    # 15:59 IST on listing day -> blocked
    res_before = execute_two_tier_outcome_chain(
        company=synthetic_env["company"],
        log_path=synthetic_env["log_path"],
        current_dt=datetime(2026, 10, 28, 15, 59, tzinfo=IST),
        mock_yfinance_history=mock_hist,
        mock_second_source_text=mock_sec_a,
        mock_tier2b_source_b_text=mock_sec_b,
        mock_nse_symbol="SYNTH",
    )
    assert res_before["status"] == "SKIPPED_MARKET_IN_PROGRESS"

    # Direct record_actual_from_tier2b call before 16:00 IST -> also blocked
    res_direct_before = record_actual_from_tier2b(
        company=synthetic_env["company"],
        listing_date=synthetic_env["listing_date"],
        issue_price=Decimal("100.0"),
        overview_url="https://www.chittorgarh.com/ipo/synthetic-corp-ipo/9999/",
        log_path=synthetic_env["log_path"],
        mock_source_a_text=mock_sec_a,
        mock_source_b_text=mock_sec_b,
        nse_symbol="SYNTH",
        current_dt=datetime(2026, 10, 28, 10, 25, tzinfo=timezone.utc),  # 15:55 IST
    )
    assert res_direct_before["status"] == "SKIPPED_MARKET_IN_PROGRESS"

    # 16:00 IST on the SAME listing day (even if system wall clock is different) -> Tier 2b permitted & records
    res_after = execute_two_tier_outcome_chain(
        company=synthetic_env["company"],
        log_path=synthetic_env["log_path"],
        current_dt=datetime(2026, 10, 28, 10, 30, tzinfo=timezone.utc),  # 16:00 IST
        mock_yfinance_history=mock_hist,
        mock_second_source_text=mock_sec_a,
        mock_tier2b_source_b_text=mock_sec_b,
        mock_nse_symbol="SYNTH",
    )
    assert res_after["status"] == "RECORDED"
    assert res_after["tier"] == "tier2b"
    assert res_after["official_opening_price"] == 120.25


def test_tier2b_slug_variants_resolve_normalized_groww_url_and_verify_company_date(tmp_path, monkeypatch):
    """D-096 (b)+(e): Expands normalized Groww slugs via guarded_get and requires company + listing date."""
    import opi.actuals as actuals

    monkeypatch.setattr("opi.actuals.ROOT_DIR", tmp_path)
    monkeypatch.setattr("opi.log.ROOT_DIR", tmp_path)

    log_file = _write_forward_row(tmp_path, company="Paras Healthcare Limited", listing_date="2026-10-28")
    mock_hist = pd.DataFrame(
        [{"Open": 721.0, "High": 785.0, "Low": 720.0, "Close": 775.0, "Volume": 1000}],
        index=[pd.Timestamp("2026-10-29 00:00:00+05:30")],
    )
    mock_sec_a = (
        "<html><body><h1>Paras Healthcare Limited</h1><p>28 Oct 2026</p>"
        "<table><thead><tr><th>Metric</th><th>BSE</th><th>NSE</th></tr></thead>"
        "<tbody><tr><td>Open</td><td>715.00</td><td>720.00</td></tr></tbody></table></body></html>"
    )
    groww_html = (
        "<html><body><h1>Paras Healthcare Shares List at NSE, BSE</h1>"
        "<p>Paras Healthcare Limited debuted on October 28, 2026. "
        "Shares listed at ₹720.00 on NSE.</p></body></html>"
    )

    fetched_urls: list[str] = []
    target_url = "https://groww.in/blog/paras-healthcare-shares-list-at-nse-bse"

    def fake_get(url, *args, **kwargs):
        fetched_urls.append(url)
        if url == target_url:
            return _FakeTier2bResp(200, groww_html, url=url)
        return _FakeTier2bResp(404, "Not found", url=url)

    monkeypatch.setattr(actuals.requests, "get", fake_get)

    res = execute_two_tier_outcome_chain(
        company="Paras Healthcare Limited",
        log_path=log_file,
        current_dt=datetime(2026, 10, 28, 16, 15, tzinfo=IST),
        mock_yfinance_history=mock_hist,
        mock_second_source_text=mock_sec_a,
        mock_nse_symbol="PARAS",
        mock_bse_code="544999",
    )

    assert target_url in fetched_urls
    from urllib.parse import urlsplit as _urlsplit
    from opi.net_guard import ALLOWED_COLLECTOR_HOSTS, OFFICIAL_EXCHANGE_HOSTS
    assert all(
        _urlsplit(u).hostname in (ALLOWED_COLLECTOR_HOSTS | OFFICIAL_EXCHANGE_HOSTS)
        for u in fetched_urls
    )
    assert res["status"] == "RECORDED"
    assert res["tier"] == "tier2b"
    assert res["official_opening_price"] == 720.0

    # Also verify Groww IPO category index link discovery (e.g. percentage in real URL slug) + shortened slug
    log_idx = _write_forward_row(
        tmp_path / "idx",
        company="Bharat Coking Coal Limited",
        listing_date="2026-10-28",
        features={
            "issue_price": 100.0,
            "nse_symbol": "BCCL",
            "bse_code": "544998",
            "overview_url": "https://www.chittorgarh.com/ipo/bharat-coking-coal-ipo/2257/",
        },
    )
    idx_html = (
        '<html><body><a href="/blog/bharat-coking-coal-shares-list-at-3-9-premium-on-nse-bse">'
        "Bharat Coking Coal Shares List at 3.9% Premium on NSE, BSE</a></body></html>"
    )
    bccl_a = (
        "<html><body><h1>Bharat Coking Coal Limited</h1><p>2026-10-28</p>"
        "<table><thead><tr><th>Metric</th><th>BSE</th><th>NSE</th></tr></thead>"
        "<tbody><tr><td>Open</td><td>110.00</td><td>115.00</td></tr></tbody></table></body></html>"
    )
    bccl_b = (
        "<html><body><h1>Bharat Coking Coal Shares List at 3.9% Premium on NSE, BSE</h1>"
        "<p>Bharat Coking Coal Limited debuted on October 28, 2026. Shares listed at ₹115.50 on NSE.</p></body></html>"
    )

    def fake_get_idx(url, *args, **kwargs):
        if url == "https://groww.in/blog/category/ipo":
            return _FakeTier2bResp(200, idx_html, url=url)
        if url == "https://groww.in/blog/bharat-coking-coal-shares-list-at-3-9-premium-on-nse-bse":
            return _FakeTier2bResp(200, bccl_b, url=url)
        return _FakeTier2bResp(404, "Not found", url=url)

    monkeypatch.setattr(actuals.requests, "get", fake_get_idx)
    res_idx = execute_two_tier_outcome_chain(
        company="Bharat Coking Coal Limited",
        log_path=log_idx,
        current_dt=datetime(2026, 10, 28, 16, 15, tzinfo=IST),
        mock_yfinance_history=mock_hist,
        mock_second_source_text=bccl_a,
        mock_nse_symbol="BCCL",
        mock_bse_code="544998",
    )
    assert res_idx["status"] == "RECORDED"
    assert res_idx["official_opening_price"] == 115.25


def test_tier2b_rejects_company_name_and_listing_date_mismatches(synthetic_env, monkeypatch):
    """D-096 (b): Candidate pages with wrong company name or wrong/missing listing date must be rejected explicitly."""
    monkeypatch.setattr("opi.actuals.ROOT_DIR", synthetic_env["root"])
    monkeypatch.setattr("opi.log.ROOT_DIR", synthetic_env["root"])

    valid_a = (
        "<html><body><h1>Synthetic Corp</h1><p>2026-10-28</p>"
        "<table><tr><td>Open</td><td>₹120.00</td></tr></table></body></html>"
    )
    wrong_company_b = (
        "<html><body><h1>Other Biotech Limited</h1><p>On 2026-10-28, shares listed at ₹120.00 on NSE</p></body></html>"
    )
    res_bad_co = record_actual_from_tier2b(
        company="Synthetic Corp",
        listing_date=date(2026, 10, 28),
        issue_price=Decimal("100.0"),
        overview_url="https://www.chittorgarh.com/ipo/synthetic-corp-ipo/9999/",
        log_path=synthetic_env["log_path"],
        mock_source_a_text=valid_a,
        mock_source_b_text=wrong_company_b,
        mock_source_b_url="https://groww.in/blog/other-biotech-ipo-listing",
        nse_symbol="SYNTH",
    )
    assert res_bad_co["status"] == "SKIPPED_TIER2B_UNAVAILABLE"
    assert "company" in res_bad_co["reason"].lower()
    assert res_bad_co.get("sources")

    wrong_date_b = (
        "<html><body><h1>Synthetic Corp</h1><p>On 2026-10-29, shares listed at ₹120.00 on NSE</p></body></html>"
    )
    res_bad_dt = record_actual_from_tier2b(
        company="Synthetic Corp",
        listing_date=date(2026, 10, 28),
        issue_price=Decimal("100.0"),
        overview_url="https://www.chittorgarh.com/ipo/synthetic-corp-ipo/9999/",
        log_path=synthetic_env["log_path"],
        mock_source_a_text=valid_a,
        mock_source_b_text=wrong_date_b,
        mock_source_b_url="https://groww.in/blog/synthetic-corp-ipo-listing",
        nse_symbol="SYNTH",
    )
    assert res_bad_dt["status"] == "SKIPPED_TIER2B_UNAVAILABLE"
    assert "date" in res_bad_dt["reason"].lower()
    assert res_bad_dt.get("sources")

    wrong_date_a = (
        "<html><body><h1>Synthetic Corp</h1><p>2026-10-29</p>"
        "<table><tr><td>Open</td><td>₹120.00</td></tr></table></body></html>"
    )
    valid_b = (
        "<html><body><h1>Synthetic Corp</h1><p>On 2026-10-28, shares listed at ₹120.00 on NSE</p></body></html>"
    )
    res_bad_a_dt = record_actual_from_tier2b(
        company="Synthetic Corp",
        listing_date=date(2026, 10, 28),
        issue_price=Decimal("100.0"),
        overview_url="https://www.chittorgarh.com/ipo/synthetic-corp-ipo/9999/",
        log_path=synthetic_env["log_path"],
        mock_source_a_text=wrong_date_a,
        mock_source_b_text=valid_b,
        mock_source_b_url="https://groww.in/blog/synthetic-corp-ipo-listing",
        nse_symbol="SYNTH",
    )
    assert res_bad_a_dt["status"] == "SKIPPED_TIER2B_UNAVAILABLE"
    assert "date" in res_bad_a_dt["reason"].lower()
    assert pd.read_csv(synthetic_env["log_path"], keep_default_na=False).iloc[0]["actual_gain_pct"] == ""


def test_tier2b_skips_mismatched_first_candidate_and_uses_verified_next(tmp_path, monkeypatch):
    """D-096 (b): A candidate with wrong date/company must be rejected rather than accepted, letting a verified later candidate succeed."""
    import opi.actuals as actuals

    monkeypatch.setattr("opi.actuals.ROOT_DIR", tmp_path)
    monkeypatch.setattr("opi.log.ROOT_DIR", tmp_path)
    log_file = _write_forward_row(tmp_path, company="Alpha Bio Ltd", listing_date="2026-10-28")

    mock_sec_a = (
        "<html><body><h1>Alpha Bio Ltd</h1><p>2026-10-28</p>"
        "<table><tr><td>Open</td><td>₹120.00</td></tr></table></body></html>"
    )
    bad_first_html = "<html><body><h1>Alpha Bio Ltd</h1><p>On 2026-10-27, shares listed at ₹999.00 on NSE</p></body></html>"
    good_second_html = "<html><body><h1>Alpha Bio Ltd</h1><p>On 2026-10-28, shares listed at ₹120.50 on NSE</p></body></html>"

    def fake_get(url, *args, **kwargs):
        if url == "https://groww.in/blog/alpha-bio-shares-list-at-nse-bse":
            return _FakeTier2bResp(200, bad_first_html, url=url)
        if url == "https://groww.in/blog/alpha-bio-ipo-listing-news":
            return _FakeTier2bResp(200, good_second_html, url=url)
        return _FakeTier2bResp(404, "Not found", url=url)

    monkeypatch.setattr(actuals.requests, "get", fake_get)

    res = record_actual_from_tier2b(
        company="Alpha Bio Ltd",
        listing_date=date(2026, 10, 28),
        issue_price=Decimal("100.0"),
        overview_url="https://www.chittorgarh.com/ipo/alpha-bio-ipo/10/",
        log_path=log_file,
        mock_source_a_text=mock_sec_a,
        nse_symbol="ALPHA",
    )
    assert res["status"] == "RECORDED"
    assert res["official_opening_price"] == 120.25


def test_tier2b_triggers_on_yfinance_exception_and_preserves_failure_and_pending_snapshot(synthetic_env, monkeypatch):
    """D-096 (c): yfinance exceptions trigger Tier 2b; failure preserves SKIPPED_TIER2B_UNAVAILABLE, full reason, and pending snapshot."""
    import sys
    import types
    import opi.actuals as actuals

    monkeypatch.setattr("opi.actuals.ROOT_DIR", synthetic_env["root"])
    monkeypatch.setattr("opi.log.ROOT_DIR", synthetic_env["root"])

    class _BoomTicker:
        def __init__(self, sym):
            self.sym = sym

        def history(self, period="max"):
            raise RuntimeError("Yahoo 429 rate limit")

    fake_yf = types.SimpleNamespace(Ticker=_BoomTicker)
    monkeypatch.setitem(sys.modules, "yfinance", fake_yf)

    # Return 404 for Tier 1 and Groww so Source A raw bytes exist while Source B fails
    monkeypatch.setattr(actuals.requests, "get", lambda url, *a, **k: _FakeTier2bResp(404, "Not found", url=url))

    mock_sec_a = (
        "<html><body><h1>Synthetic Corp</h1><p>2026-10-28</p>"
        "<table><tr><td>Open</td><td>₹120.00</td></tr></table></body></html>"
    )
    res = execute_two_tier_outcome_chain(
        company=synthetic_env["company"],
        log_path=synthetic_env["log_path"],
        current_dt=datetime(2026, 10, 28, 16, 30, tzinfo=IST),
        mock_yfinance_history=None,
        mock_second_source_text=mock_sec_a,
        mock_nse_symbol="SYNTH",
    )

    assert res["status"] == "SKIPPED_TIER2B_UNAVAILABLE"
    assert "yfinance fetch error" in res["reason"].lower()
    assert "429 rate limit" in res["reason"]
    assert "pending_manifest" in res
    pending_dir = synthetic_env["root"] / "data" / "evidence" / "actuals" / "pending"
    assert pending_dir.is_dir() and any(pending_dir.glob("2026-10-28_synthetic-corp*.html"))

    # Now with valid Source B on the same yfinance exception -> RECORDED via tier2b
    mock_sec_b = "<html><body><h1>Synthetic Corp</h1><p>On 2026-10-28, shares listed at ₹120.50 on NSE</p></body></html>"
    res_ok = execute_two_tier_outcome_chain(
        company=synthetic_env["company"],
        log_path=synthetic_env["log_path"],
        current_dt=datetime(2026, 10, 28, 16, 30, tzinfo=IST),
        mock_yfinance_history=None,
        mock_second_source_text=mock_sec_a,
        mock_tier2b_source_b_text=mock_sec_b,
        mock_nse_symbol="SYNTH",
    )
    assert res_ok["status"] == "RECORDED"
    assert res_ok["tier"] == "tier2b"


def test_execute_chain_no_early_abort_when_symbols_or_overview_missing(tmp_path, monkeypatch):
    """D-096 (c): Missing symbols or overview_url must not abort before Tier 2b fallback/diagnostics."""
    import sys
    import types
    import opi.actuals as actuals

    monkeypatch.setattr("opi.actuals.ROOT_DIR", tmp_path)
    monkeypatch.setattr("opi.log.ROOT_DIR", tmp_path)

    # Case 1: Missing nse_symbol & bse_code, but overview_url + valid Source A/B -> Tier 2b records
    log_nosym = _write_forward_row(
        tmp_path / "case1",
        company="NoSym Corp",
        listing_date="2026-10-28",
        features={"issue_price": 100.0, "overview_url": "https://www.chittorgarh.com/ipo/nosym-corp/1/"},
    )
    monkeypatch.setattr(actuals.requests, "get", lambda url, *a, **k: _FakeTier2bResp(404, "", url=url))
    res1 = execute_two_tier_outcome_chain(
        company="NoSym Corp",
        log_path=log_nosym,
        current_dt=datetime(2026, 10, 29, 12, 0, tzinfo=IST),
        mock_second_source_text="<html><body><h1>NoSym Corp</h1><p>2026-10-28 NSE</p><table><tr><td>Open</td><td>₹120.00</td></tr></table></body></html>",
        mock_tier2b_source_b_text="<html><body><h1>NoSym Corp</h1><p>On 2026-10-28, shares listed at ₹120.50 on NSE</p></body></html>",
    )
    assert res1["status"] == "RECORDED"
    assert res1["tier"] == "tier2b"

    # Case 2: Missing overview_url, yfinance fails -> does not abort early as PENDING_REVIEW; runs Tier 2b diagnostics & saves Source B pending snapshot
    log_no_ov = _write_forward_row(
        tmp_path / "case2",
        company="NoOverview Corp",
        listing_date="2026-10-28",
        features={"issue_price": 100.0, "nse_symbol": "NOOV"},
    )
    class _ErrTicker:
        def __init__(self, sym): pass
        def history(self, period="max"):
            raise RuntimeError("Yahoo timeout")
    monkeypatch.setitem(sys.modules, "yfinance", types.SimpleNamespace(Ticker=_ErrTicker))

    res2 = execute_two_tier_outcome_chain(
        company="NoOverview Corp",
        log_path=log_no_ov,
        current_dt=datetime(2026, 10, 29, 12, 0, tzinfo=IST),
        mock_tier2b_source_b_text="<html><body><h1>NoOverview Corp</h1><p>On 2026-10-28, shares listed at ₹120.50 on NSE</p></body></html>",
        mock_nse_symbol="NOOV",
    )
    assert res2["status"] == "SKIPPED_TIER2B_UNAVAILABLE"
    assert "yfinance fetch error" in res2["reason"].lower()
    assert "pending_manifest" in res2


def test_tier2b_a02_validate_evidence_parity_and_fail_closed(synthetic_env, monkeypatch):
    """D-096 (d): Tier 2b manifest passes A02 validate_evidence, and rejection fails closed before mutating log."""
    import scripts.promote_forward_rows as promote_mod

    monkeypatch.setattr("opi.actuals.ROOT_DIR", synthetic_env["root"])
    monkeypatch.setattr("opi.log.ROOT_DIR", synthetic_env["root"])

    mock_sec_a = (
        "<html><body><h1>Synthetic Corp</h1><p>2026-10-28</p>"
        "<table><tr><td>Open</td><td>₹120.00</td></tr></table></body></html>"
    )
    mock_sec_b = "<html><body><h1>Synthetic Corp</h1><p>On 2026-10-28, shares listed at ₹120.50 on NSE</p></body></html>"

    # Rejection path first: A02 validate_evidence rejects -> fail closed, log untouched
    monkeypatch.setattr(
        promote_mod,
        "validate_evidence",
        lambda *a, **k: (False, "Simulated A02 manifest validation failure"),
    )
    res_reject = record_actual_from_tier2b(
        company=synthetic_env["company"],
        listing_date=synthetic_env["listing_date"],
        issue_price=Decimal("100.0"),
        overview_url="https://www.chittorgarh.com/ipo/synthetic-corp-ipo/9999/",
        log_path=synthetic_env["log_path"],
        mock_source_a_text=mock_sec_a,
        mock_source_b_text=mock_sec_b,
        nse_symbol="SYNTH",
    )
    assert res_reject["status"] != "RECORDED"
    assert res_reject["status"] == "SKIPPED_TIER2B_UNAVAILABLE"
    assert "Simulated A02 manifest validation failure" in res_reject["reason"]
    assert pd.read_csv(synthetic_env["log_path"], keep_default_na=False).iloc[0]["actual_gain_pct"] == ""

    # Restore real validate_evidence and verify happy path passes A02 directly
    monkeypatch.undo()
    monkeypatch.setattr("opi.actuals.ROOT_DIR", synthetic_env["root"])
    monkeypatch.setattr("opi.log.ROOT_DIR", synthetic_env["root"])

    res_ok = record_actual_from_tier2b(
        company=synthetic_env["company"],
        listing_date=synthetic_env["listing_date"],
        issue_price=Decimal("100.0"),
        overview_url="https://www.chittorgarh.com/ipo/synthetic-corp-ipo/9999/",
        log_path=synthetic_env["log_path"],
        mock_source_a_text=mock_sec_a,
        mock_source_b_text=mock_sec_b,
        nse_symbol="SYNTH",
    )
    assert res_ok["status"] == "RECORDED"
    assert res_ok["manifest"]["verification_status"] == "VERIFIED_TIER2B_DUAL_SOURCE"
    ok_a02, reason_a02 = promote_mod.validate_evidence(
        {"company": synthetic_env["company"], "listing_date": "2026-10-28"},
        root_dir=synthetic_env["root"],
    )
    assert ok_a02 is True, reason_a02


def test_tier2b_enforces_guarded_get_and_allowlist_unchanged(synthetic_env, monkeypatch):
    """D-096 (e): All HTTP calls use guarded_get and net_guard allowlists remain untouched."""
    import opi.actuals as actuals
    from opi.net_guard import ALLOWED_COLLECTOR_HOSTS, OFFICIAL_EXCHANGE_HOSTS

    assert ALLOWED_COLLECTOR_HOSTS == frozenset({
        "www.chittorgarh.com",
        "www.investorgain.com",
        "www.nseindia.com",
        "api.bseindia.com",
        "groww.in",
        "api.moneycontrol.com",
    })
    assert OFFICIAL_EXCHANGE_HOSTS == frozenset({
        "www.nseindia.com",
        "www.bseindia.com",
        "api.bseindia.com",
    })

    monkeypatch.setattr("opi.actuals.ROOT_DIR", synthetic_env["root"])
    monkeypatch.setattr("opi.log.ROOT_DIR", synthetic_env["root"])

    guarded_calls: list[str] = []
    orig_guarded_get = actuals.guarded_get

    def spy_guarded_get(url, *args, **kwargs):
        guarded_calls.append(url)
        return orig_guarded_get(url, *args, **kwargs)

    monkeypatch.setattr(actuals, "guarded_get", spy_guarded_get)
    monkeypatch.setattr(
        actuals.requests,
        "get",
        lambda url, *a, **k: _FakeTier2bResp(
            200,
            "<html><body><h1>Synthetic Corp</h1><p>On 2026-10-28, shares listed at ₹120.50 on NSE</p></body></html>",
            url=url,
        ),
    )

    valid_a = (
        "<html><body><h1>Synthetic Corp</h1><p>2026-10-28</p>"
        "<table><tr><td>Open</td><td>₹120.00</td></tr></table></body></html>"
    )
    res_ok = record_actual_from_tier2b(
        company=synthetic_env["company"],
        listing_date=synthetic_env["listing_date"],
        issue_price=Decimal("100.0"),
        overview_url="https://www.chittorgarh.com/ipo/synthetic-corp-ipo/9999/",
        log_path=synthetic_env["log_path"],
        mock_source_a_text=valid_a,
        nse_symbol="SYNTH",
    )
    assert res_ok["status"] == "RECORDED"
    assert len(guarded_calls) >= 1
    assert all(u.startswith("https://groww.in/") for u in guarded_calls)

    # Disallowed host rejected without hitting requests.get
    raw_calls: list[str] = []
    monkeypatch.setattr(actuals.requests, "get", lambda url, *a, **k: raw_calls.append(url))
    res_blocked = record_actual_from_tier2b(
        company=synthetic_env["company"],
        listing_date=synthetic_env["listing_date"],
        issue_price=Decimal("100.0"),
        overview_url="https://www.chittorgarh.com/ipo/synthetic-corp-ipo/9999/",
        log_path=synthetic_env["log_path"],
        mock_source_a_text=valid_a,
        mock_source_b_url="https://unlisted-evil-host.example.com/ipo",
        nse_symbol="SYNTH",
    )
    assert res_blocked["status"] == "SKIPPED_TIER2B_UNAVAILABLE"
    assert "source not permitted" in res_blocked["reason"]
    assert raw_calls == []


def test_tier2b_forwards_exchange_metadata_to_source_b_and_rejects_nse_bse_mismatch(synthetic_env, monkeypatch):
    """D-096 (f): Forwards preferred_exchange/nse_symbol/bse_code to Source B across all paths and rejects NSE vs BSE mismatch explicitly."""
    import opi.actuals as actuals

    monkeypatch.setattr("opi.actuals.ROOT_DIR", synthetic_env["root"])
    monkeypatch.setattr("opi.log.ROOT_DIR", synthetic_env["root"])

    # 1. Success path: Source B has BSE|NSE column table -> picks NSE via forwarded metadata and never degrades to UNKNOWN
    table_a = (
        "<html><body><h1>Synthetic Corp</h1><p>2026-10-28</p>"
        "<table><thead><tr><th>Metric</th><th>BSE</th><th>NSE</th></tr></thead>"
        "<tbody><tr><td>Open</td><td>115.00</td><td>120.00</td></tr></tbody></table></body></html>"
    )
    table_b = (
        "<html><body><h1>Synthetic Corp</h1><p>2026-10-28</p>"
        "<table><thead><tr><th>Metric</th><th>BSE</th><th>NSE</th></tr></thead>"
        "<tbody><tr><td>Open</td><td>114.00</td><td>120.50</td></tr></tbody></table></body></html>"
    )
    res_ok = record_actual_from_tier2b(
        company=synthetic_env["company"],
        listing_date=synthetic_env["listing_date"],
        issue_price=Decimal("100.0"),
        overview_url="https://www.chittorgarh.com/ipo/synthetic-corp-ipo/9999/",
        log_path=synthetic_env["log_path"],
        mock_source_a_text=table_a,
        mock_source_b_text=table_b,
        nse_symbol="SYNTH",
        bse_code="599999",
        preferred_exchange="NSE",
    )
    assert res_ok["status"] == "RECORDED"
    assert res_ok["official_opening_price"] == 120.25
    assert res_ok["manifest"]["exchange"] == "NSE"
    assert res_ok["manifest"]["source_values"][1]["exchange"] == "NSE"

    # 1b. Disagreement path also forwards metadata to Source B and keeps non-UNKNOWN exchange when one source is UNKNOWN
    log_dis = _write_forward_row(synthetic_env["root"] / "disagree", company="Synthetic Corp", listing_date="2026-10-28")
    table_b_dis = (
        "<html><body><h1>Synthetic Corp</h1><p>2026-10-28</p>"
        "<table><thead><tr><th>Metric</th><th>BSE</th><th>NSE</th></tr></thead>"
        "<tbody><tr><td>Open</td><td>114.00</td><td>125.00</td></tr></tbody></table></body></html>"
    )
    res_dis = record_actual_from_tier2b(
        company="Synthetic Corp",
        listing_date=date(2026, 10, 28),
        issue_price=Decimal("100.0"),
        overview_url="https://www.chittorgarh.com/ipo/synthetic-corp-ipo/9999/",
        log_path=log_dis,
        mock_source_a_text=table_a,
        mock_source_b_text=table_b_dis,
        nse_symbol="SYNTH",
        bse_code="599999",
        preferred_exchange="NSE",
    )
    assert res_dis["status"] == "SKIPPED_TIER2B_DISAGREE"
    assert res_dis["sources"][1]["exchange"] == "NSE"
    assert res_dis["sources"][1]["value"] == 125.0

    # 1c. When Source A is NSE and Source B is UNKNOWN (multi-exchange prose), manifest must NOT degrade to UNKNOWN
    log_nodrop = _write_forward_row(synthetic_env["root"] / "nodrop", company="Synthetic Corp", listing_date="2026-10-28")
    prose_b_both = "<html><body><h1>Synthetic Corp</h1><p>On 2026-10-28, shares listed at ₹120.50 on both NSE and BSE.</p></body></html>"
    res_nodrop = record_actual_from_tier2b(
        company="Synthetic Corp",
        listing_date=date(2026, 10, 28),
        issue_price=Decimal("100.0"),
        overview_url="https://www.chittorgarh.com/ipo/synthetic-corp-ipo/9999/",
        log_path=log_nodrop,
        mock_source_a_text=table_a,
        mock_source_b_text=prose_b_both,
        nse_symbol="SYNTH",
        bse_code="599999",
        preferred_exchange="NSE",
    )
    assert res_nodrop["status"] == "RECORDED"
    assert res_nodrop["manifest"]["exchange"] == "NSE"

    # 2. Arbitration path: Groww source also receives preferred_exchange/nse_symbol/bse_code
    log_arb = _write_forward_row(synthetic_env["root"] / "arb", company="Synthetic Corp", listing_date="2026-10-28")
    monkeypatch.setattr(
        actuals.requests,
        "get",
        lambda url, *a, **k: _FakeTier2bResp(200, table_b, url=url) if "groww.in" in url else _FakeTier2bResp(404, "", url=url),
    )
    res_arb = record_actual_from_tier2_arbitrated(
        company="Synthetic Corp",
        listing_date=date(2026, 10, 28),
        issue_price=Decimal("100.0"),
        nse_symbol="SYNTH",
        bse_code="599999",
        overview_url="https://www.chittorgarh.com/ipo/synthetic-corp-ipo/9999/",
        log_path=log_arb,
        initial_sources=[
            {"publisher": "Yahoo Finance", "exchange": "NSE", "quantity": "open", "bar_date": "2026-10-28", "value": 120.50}
        ],
    )
    assert res_arb["status"] == "RECORDED"
    assert res_arb["manifest"]["exchange"] == "NSE"

    # 3. Explicit NSE vs BSE exchange mismatch between Source A and Source B -> rejected explicitly, never collapsed to UNKNOWN
    log_mismatch = _write_forward_row(synthetic_env["root"] / "mismatch", company="Synthetic Corp", listing_date="2026-10-28")
    nse_a = "<html><body><h1>Synthetic Corp</h1><p>2026-10-28 NSE</p><table><tr><td>Open</td><td>₹120.00</td></tr></table></body></html>"
    bse_b = "<html><body><h1>Synthetic Corp</h1><p>On 2026-10-28, shares listed at ₹120.10 on BSE</p></body></html>"
    res_mis = record_actual_from_tier2b(
        company="Synthetic Corp",
        listing_date=date(2026, 10, 28),
        issue_price=Decimal("100.0"),
        overview_url="https://www.chittorgarh.com/ipo/synthetic-corp-ipo/9999/",
        log_path=log_mismatch,
        mock_source_a_text=nse_a,
        mock_source_b_text=bse_b,
        nse_symbol="SYNTH",
        bse_code="599999",
    )
    assert res_mis["status"] != "RECORDED"
    assert "exchange mismatch" in res_mis["reason"].lower()
    assert "NSE" in res_mis["reason"] and "BSE" in res_mis["reason"]
    assert pd.read_csv(log_mismatch, keep_default_na=False).iloc[0]["actual_gain_pct"] == ""


def test_tier2b_probe_preserves_http_exception_and_arbitration_rejects_mismatched_groww(
    synthetic_env, monkeypatch
):
    """Preserve HTTP probe exception diagnostics in Tier 2b and verify Groww company/date in arbitration."""
    import opi.actuals as actuals

    monkeypatch.setattr("opi.actuals.ROOT_DIR", synthetic_env["root"])
    monkeypatch.setattr("opi.log.ROOT_DIR", synthetic_env["root"])

    # 1. Non-NetworkGuardError exceptions in _probe must be preserved in diagnostics (never silently swallowed)
    def _boom_get(url, *a, **k):
        if "groww.in" in url:
            raise RuntimeError("simulated-timeout-boom")
        return _FakeTier2bResp(404, "", url=url)

    monkeypatch.setattr(actuals.requests, "get", _boom_get)
    log_probe = _write_forward_row(
        synthetic_env["root"] / "probe_err",
        company=synthetic_env["company"],
        listing_date="2026-10-28",
    )
    source_a_ok = (
        "<html><body><h1>Synthetic Corp</h1><p>2026-10-28 NSE</p>"
        "<table><tr><td>Open</td><td>₹120.00</td></tr></table></body></html>"
    )
    res_probe = record_actual_from_tier2b(
        company=synthetic_env["company"],
        listing_date=synthetic_env["listing_date"],
        issue_price=Decimal("100.0"),
        overview_url="https://www.chittorgarh.com/ipo/synthetic-corp-ipo/9999/",
        log_path=log_probe,
        mock_source_a_text=source_a_ok,
        nse_symbol="SYNTH",
    )
    assert res_probe["status"] == "SKIPPED_TIER2B_UNAVAILABLE"
    assert "simulated-timeout-boom" in res_probe["reason"]

    # 2. Arbitration Groww live probe must reject pages whose company or listing date does not match
    log_arb = _write_forward_row(
        synthetic_env["root"] / "arb_mismatch",
        company=synthetic_env["company"],
        listing_date="2026-10-28",
    )
    wrong_groww = (
        "<html><body><h1>Unrelated Foo Industries</h1><p>2020-01-01 NSE</p>"
        "<table><tr><td>Open</td><td>₹120.50</td></tr></table></body></html>"
    )
    monkeypatch.setattr(
        actuals.requests,
        "get",
        lambda url, *a, **k: _FakeTier2bResp(200, wrong_groww, url=url)
        if "groww.in" in url
        else _FakeTier2bResp(404, "", url=url),
    )
    res_arb = record_actual_from_tier2_arbitrated(
        company=synthetic_env["company"],
        listing_date=synthetic_env["listing_date"],
        issue_price=Decimal("100.0"),
        nse_symbol="SYNTH",
        bse_code="599999",
        overview_url="https://www.chittorgarh.com/ipo/synthetic-corp-ipo/9999/",
        log_path=log_arb,
        initial_sources=[
            {
                "publisher": "Yahoo Finance",
                "exchange": "NSE",
                "quantity": "open",
                "bar_date": "2026-10-28",
                "value": 120.0,
            }
        ],
    )
    assert res_arb["status"] != "RECORDED"
    assert pd.read_csv(log_arb, keep_default_na=False).iloc[0]["actual_gain_pct"] == ""
