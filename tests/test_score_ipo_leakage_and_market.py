"""Regression tests for Phase 28 Part 2 (A01/M-10/D-139) and Part 3 (A10).

Part 2 verifies zero future-outcome leakage in recent_ipo_avg_gain and explicit
as_of_date forwarding from score_and_log_ipo and opi.stage_preview.
Part 3 verifies dynamic 60-day yfinance lookback, strict > as_of_date bar
filtering, and MarketDataUnavailable error handling across callers.
"""

from __future__ import annotations

from datetime import date, timedelta
import json
import logging
import shutil
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

import opi.ingest as ingest_mod
import scripts.score_ipo as score_mod
from opi.alert_state import ensure_alerts_file
from opi.schema import IPOCandidateSchema
from opi.stage_preview import run_preview_stage


ROOT_DIR = Path(__file__).resolve().parents[1]


def _make_yfinance_frame(end_date_str: str, days_back: int = 60, close_start: float = 24000.0, step: float = 10.0) -> pd.DataFrame:
    end_dt = pd.to_datetime(end_date_str).normalize()
    start_dt = end_dt - pd.Timedelta(days=days_back)
    idx = pd.date_range(start=start_dt, end=end_dt, freq="B")
    closes = [close_start + i * step for i in range(len(idx))]
    return pd.DataFrame({"Close": closes}, index=idx)


def test_compute_recent_ipo_avg_gain_excludes_future_and_same_day_listings(tmp_path):
    from scripts.score_ipo import compute_recent_ipo_avg_gain

    master_csv = tmp_path / "ipo_master.csv"
    # Deliberately out-of-order rows, same-date ties, NaN gain, invalid date,
    # same-day listing (== as_of_date), and future listing (> as_of_date).
    rows = [
        {"company": "Oldest Co", "listing_date": "2026-09-01", "listing_gain_pct": 100.0},
        {"company": "Prior 2", "listing_date": "2026-10-02", "listing_gain_pct": 10.0},
        {"company": "Prior 1", "listing_date": "2026-10-01", "listing_gain_pct": 5.0},
        {"company": "Prior 4b", "listing_date": "2026-10-08", "listing_gain_pct": 25.0},
        {"company": "Prior 4a", "listing_date": "2026-10-08", "listing_gain_pct": 15.0},
        {"company": "Prior 3", "listing_date": "2026-10-05", "listing_gain_pct": 20.0},
        {"company": "Missing Gain", "listing_date": "2026-10-12", "listing_gain_pct": None},
        {"company": "Bad Date", "listing_date": "TBD", "listing_gain_pct": 999.0},
        {"company": "Same Day Listing", "listing_date": "2026-10-15", "listing_gain_pct": 400.0},
        {"company": "Future Listing", "listing_date": "2026-10-20", "listing_gain_pct": 500.0},
    ]
    pd.DataFrame(rows).to_csv(master_csv, index=False)

    # Sorted eligible rows before 2026-10-15:
    # Oldest(100), Prior1(5), Prior2(10), Prior3(20), Prior4b(25), Prior4a(15)
    # Last 5 eligible: 5, 10, 20, 25, 15 -> mean = 75 / 5 = 15.0
    avg = compute_recent_ipo_avg_gain("2026-10-15", master_path=master_csv, window=5)
    assert avg == pytest.approx(15.0)

    # On 2026-10-08, both 2026-10-08 rows (same day) are excluded;
    # eligible are Oldest(100), Prior1(5), Prior2(10), Prior3(20) -> mean = 33.75
    avg_oct08 = compute_recent_ipo_avg_gain("2026-10-08", master_path=master_csv, window=5)
    assert avg_oct08 == pytest.approx(33.75)


def test_compute_recent_ipo_avg_gain_partial_and_zero_eligible_rows(tmp_path):
    from scripts.score_ipo import compute_recent_ipo_avg_gain

    master_csv = tmp_path / "ipo_master.csv"
    rows = [
        {"company": "First", "listing_date": "2026-10-01", "listing_gain_pct": 12.0},
        {"company": "Second", "listing_date": "2026-10-03", "listing_gain_pct": 18.0},
        {"company": "Third", "listing_date": "2026-10-05", "listing_gain_pct": 21.0},
        {"company": "Future", "listing_date": "2026-10-10", "listing_gain_pct": 500.0},
    ]
    pd.DataFrame(rows).to_csv(master_csv, index=False)

    # 1 eligible row
    assert compute_recent_ipo_avg_gain("2026-10-02", master_path=master_csv) == pytest.approx(12.0)
    # 3 eligible rows (< 5)
    assert compute_recent_ipo_avg_gain("2026-10-06", master_path=master_csv) == pytest.approx(17.0)

    # 0 eligible rows (on or before first listing date) -> ValueError naming as_of_date
    with pytest.raises(ValueError, match="2026-10-01"):
        compute_recent_ipo_avg_gain("2026-10-01", master_path=master_csv)

    with pytest.raises(ValueError, match="2026-09-15"):
        compute_recent_ipo_avg_gain("2026-09-15", master_path=master_csv)

    # Empty CSV with headers -> ValueError naming as_of_date
    empty_csv = tmp_path / "empty_master.csv"
    pd.DataFrame(columns=["company", "listing_date", "listing_gain_pct"]).to_csv(empty_csv, index=False)
    with pytest.raises(ValueError, match="2026-10-15"):
        compute_recent_ipo_avg_gain("2026-10-15", master_path=empty_csv)


def test_future_master_append_leaves_market_data_and_score_and_log_ipo_unchanged(tmp_path, monkeypatch, ist_today):
    monkeypatch.setenv("OPI_ENV", "test")

    close_date = (ist_today - timedelta(days=2)).isoformat()
    listing_date = (ist_today + timedelta(days=5)).isoformat()

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    tmp_master = data_dir / "ipo_master.csv"
    shutil.copy2(ROOT_DIR / "data" / "ipo_master.csv", tmp_master)

    monkeypatch.setattr(score_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(ingest_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(score_mod, "render_dashboard_html", lambda: None)
    monkeypatch.setattr(score_mod, "is_company_in_master", lambda *a, **kw: (False, None))
    monkeypatch.setattr("opi.log.MODEL_VERSIONS_PATH", tmp_path / "model_versions.csv")

    nifty_df = _make_yfinance_frame(close_date, days_back=65, close_start=24000.0, step=15.0)
    vix_df = _make_yfinance_frame(close_date, days_back=65, close_start=14.0, step=0.02)

    def fake_download(ticker, start=None, end=None, progress=False, **kwargs):
        return nifty_df.copy() if ticker == "^NSEI" else vix_df.copy()

    monkeypatch.setattr(score_mod.yf, "download", fake_download)

    mock_parsed = {
        "issue_price": 250.0,
        "issue_size_cr": 600.0,
        "fresh_issue_pct": 60.0,
        "ofs_pct": 40.0,
        "lot_size": 50,
        "sub_qib": 12.0,
        "sub_nii": 8.0,
        "sub_retail": 5.0,
        "sub_total": 8.5,
        "gmp_pct": 18.0,
        "gmp_as_of_date": close_date,
        "sector": "Industrial & Manufacturing",
    }

    mock_schema = MagicMock(spec=IPOCandidateSchema)
    mock_schema.notes = "Research run via mock (model: mock)"
    mock_schema.grounding_metrics.return_value = {
        "total_fields": 10,
        "populated_fields": 0,
        "verified_fields": 0,
        "failed_grounding": 0,
        "fetch_failed": 0,
        "grounding_rate_pct": 0.0,
    }
    mock_schema.to_model_features.return_value = {}
    mock_schema.model_dump.return_value = {}

    log_before = tmp_path / "pred_before.csv"
    log_after = tmp_path / "pred_after.csv"
    run_log = tmp_path / "run_log.csv"

    with patch("scripts.score_ipo.ingest_ipo_data", return_value=mock_parsed), \
         patch("opi.research_agent.execute_research_run", return_value=mock_schema):
        avg_before = score_mod.compute_recent_ipo_avg_gain(close_date)
        market_before = score_mod.get_market_data(as_of_date=close_date)
        res_before = score_mod.score_and_log_ipo(
            company="Leakage Guard Corp",
            listing_date=listing_date,
            close_date=close_date,
            overview_url="https://example.com/overview",
            sub_url="https://example.com/sub",
            gmp_url="https://example.com/gmp",
            dry_run=False,
            log_path=log_before,
            run_log_path=run_log,
            run_id="run_before",
        )

    # Append a same-day listing and a future 500% listing to the copied ipo_master.csv
    df = pd.read_csv(tmp_master)
    future_rows = pd.DataFrame([
        {**df.iloc[-1].to_dict(), "company": "Same Day Leak Co", "listing_date": close_date, "listing_gain_pct": 400.0},
        {**df.iloc[-1].to_dict(), "company": "Future Leak Co", "listing_date": (ist_today + timedelta(days=1)).isoformat(), "listing_gain_pct": 500.0},
    ])
    pd.concat([df, future_rows], ignore_index=True).to_csv(tmp_master, index=False)

    with patch("scripts.score_ipo.ingest_ipo_data", return_value=mock_parsed), \
         patch("opi.research_agent.execute_research_run", return_value=mock_schema):
        avg_after = score_mod.compute_recent_ipo_avg_gain(close_date)
        market_after = score_mod.get_market_data(as_of_date=close_date)
        res_after = score_mod.score_and_log_ipo(
            company="Leakage Guard Corp",
            listing_date=listing_date,
            close_date=close_date,
            overview_url="https://example.com/overview",
            sub_url="https://example.com/sub",
            gmp_url="https://example.com/gmp",
            dry_run=False,
            log_path=log_after,
            run_log_path=run_log,
            run_id="run_after",
        )

    assert avg_after == avg_before
    assert market_after == market_before
    assert market_after[2] == avg_before
    assert res_after["predicted_gain_pct"] == res_before["predicted_gain_pct"]
    assert res_after["prob_gt10"] == res_before["prob_gt10"]

    snap_before = json.loads(pd.read_csv(log_before).iloc[0]["features_snapshot_json"])
    snap_after = json.loads(pd.read_csv(log_after).iloc[0]["features_snapshot_json"])
    assert snap_before["recent_ipo_avg_gain"] == avg_before
    assert snap_after["recent_ipo_avg_gain"] == avg_before


def test_callers_forward_close_date_as_as_of_date_to_get_market_data(tmp_path, monkeypatch, ist_today):
    # 1. opi.stage_preview forwards as_of_date=close_date
    alerts_csv = tmp_path / "alerts.csv"
    preview_csv = tmp_path / "preview_log.csv"
    ensure_alerts_file(alerts_csv)

    candidates = [
        {
            "company": "Preview Date Forward Corp",
            "open_date": "2026-11-28",
            "close_date": "2026-11-30",
            "listing_date": "2026-12-03",
            "status": "BIDDING_OPEN",
            "type": "Mainboard",
            "issue_price": "250",
            "lot_size": "60",
            "issue_size_cr": 450.0,
            "fresh_issue_pct": 100.0,
            "ofs_pct": 0.0,
            "exchange": "BOTH",
            "sub_qib": 4.0,
            "sub_nii": 3.0,
            "sub_retail": 6.0,
            "sub_total": 5.0,
            "gmp_pct": 18.0,
        }
    ]

    with patch("scripts.score_ipo.get_market_data", return_value=(2.0, 14.0, 10.0)) as mock_preview_gmd, \
         patch("opi.stage_preview.send_telegram", return_value=True):
        sent = run_preview_stage(
            candidates=candidates,
            alerts_csv=alerts_csv,
            preview_csv=preview_csv,
            as_of_date="2026-11-30",
        )
    assert len(sent) == 1
    assert sent[0]["status"] == "SENT"
    mock_preview_gmd.assert_called_once_with(as_of_date="2026-11-30", save_evidence=True)

    # 2. score_and_log_ipo forwards as_of_date=close_date
    close_date = (ist_today - timedelta(days=2)).isoformat()
    listing_date = (ist_today + timedelta(days=5)).isoformat()
    monkeypatch.setattr(score_mod, "is_company_in_master", lambda *a, **kw: (False, None))
    monkeypatch.setattr(score_mod, "render_dashboard_html", lambda: None)

    mock_parsed = {
        "issue_price": 200.0,
        "issue_size_cr": 400.0,
        "fresh_issue_pct": 100.0,
        "ofs_pct": 0.0,
        "lot_size": 50,
        "sub_qib": 2.0,
        "sub_nii": 2.0,
        "sub_retail": 2.0,
        "sub_total": 2.0,
        "gmp_pct": 12.0,
        "gmp_as_of_date": close_date,
    }
    mock_schema = MagicMock(spec=IPOCandidateSchema)
    mock_schema.notes = "mock"
    mock_schema.grounding_metrics.return_value = {
        "total_fields": 10,
        "populated_fields": 0,
        "verified_fields": 0,
        "failed_grounding": 0,
        "fetch_failed": 0,
        "grounding_rate_pct": 0.0,
    }
    mock_schema.to_model_features.return_value = {}
    mock_schema.model_dump.return_value = {}

    with patch("scripts.score_ipo.ingest_ipo_data", return_value=mock_parsed), \
         patch("scripts.score_ipo.get_market_data", return_value=(1.5, 14.0, 12.0)) as mock_score_gmd, \
         patch("opi.research_agent.execute_research_run", return_value=mock_schema):
        score_mod.score_and_log_ipo(
            company="Score Date Forward Corp",
            listing_date=listing_date,
            close_date=close_date,
            overview_url="https://example.com/overview",
            sub_url="https://example.com/sub",
            dry_run=True,
        )
    mock_score_gmd.assert_called_once_with(as_of_date=close_date)


def test_get_market_data_pre_2026_08_03_uses_dynamic_60d_window(tmp_path, monkeypatch):
    from scripts.score_ipo import get_market_data

    as_of_date = "2026-05-15"
    expected_start = "2026-03-16"
    expected_end = "2026-05-16"

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT_DIR / "data" / "ipo_master.csv", data_dir / "ipo_master.csv")
    monkeypatch.setattr(score_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(ingest_mod, "ROOT_DIR", tmp_path)

    # MultiIndex + tz-aware DataFrames to verify normalization
    nifty_idx = pd.to_datetime(["2026-04-15", "2026-05-15"]).tz_localize("Asia/Kolkata")
    nifty_df = pd.DataFrame(
        {("Close", "^NSEI"): [22000.0, 23100.0]},
        index=nifty_idx,
    )
    vix_idx = pd.to_datetime(["2026-05-14", "2026-05-15"]).tz_localize("Asia/Kolkata")
    vix_df = pd.DataFrame(
        {("Close", "^INDIAVIX"): [15.50, 16.25]},
        index=vix_idx,
    )

    calls = []

    def fake_download(ticker, start=None, end=None, progress=False, **kwargs):
        calls.append((ticker, start, end))
        return nifty_df.copy() if ticker == "^NSEI" else vix_df.copy()

    monkeypatch.setattr(score_mod.yf, "download", fake_download)

    nifty_30d, vix_val, recent_avg = get_market_data(as_of_date=as_of_date)

    assert calls == [
        ("^NSEI", expected_start, expected_end),
        ("^INDIAVIX", expected_start, expected_end),
    ]
    assert all(start != "2026-08-01" for _, start, _ in calls)
    assert nifty_30d == pytest.approx(5.0)
    assert vix_val == pytest.approx(16.25)
    assert recent_avg == score_mod.compute_recent_ipo_avg_gain(as_of_date)


def test_get_market_data_post_2026_08_03_drops_future_bars_and_nan_close(tmp_path, monkeypatch):
    from scripts.score_ipo import get_market_data

    as_of_date = "2026-10-15"
    expected_start = "2026-08-16"
    expected_end = "2026-10-16"

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT_DIR / "data" / "ipo_master.csv", data_dir / "ipo_master.csv")
    monkeypatch.setattr(score_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(ingest_mod, "ROOT_DIR", tmp_path)

    # Includes NaN Close on 2026-10-15 and spiked future bars (> 2026-10-15)
    nifty_idx = pd.to_datetime(["2026-09-14", "2026-10-14", "2026-10-15", "2026-10-16", "2026-10-20"])
    nifty_df = pd.DataFrame(
        {"Close": [25000.0, 26000.0, float("nan"), 99999.0, 88888.0]},
        index=nifty_idx,
    )
    vix_idx = pd.to_datetime(["2026-10-14", "2026-10-15", "2026-10-18"])
    vix_df = pd.DataFrame(
        {"Close": [13.5, 14.2, 99.0]},
        index=vix_idx,
    )

    calls = []

    def fake_download(ticker, start=None, end=None, progress=False, **kwargs):
        calls.append((ticker, start, end))
        return nifty_df.copy() if ticker == "^NSEI" else vix_df.copy()

    monkeypatch.setattr(score_mod.yf, "download", fake_download)

    nifty_30d, vix_val, recent_avg = get_market_data(as_of_date=as_of_date)

    assert calls == [
        ("^NSEI", expected_start, expected_end),
        ("^INDIAVIX", expected_start, expected_end),
    ]
    # 26000 vs 25000 -> +4.0% (NaN on Oct 15 and future bars Oct 16/20 dropped)
    assert nifty_30d == pytest.approx(4.0)
    assert vix_val == pytest.approx(14.2)
    assert recent_avg == score_mod.compute_recent_ipo_avg_gain(as_of_date)


def test_get_market_data_raises_market_data_unavailable_on_missing_bars(tmp_path, monkeypatch):
    from scripts.score_ipo import MarketDataUnavailable, get_market_data

    as_of_date = "2026-05-15"
    expected_range = r"2026-03-16.*2026-05-15"

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT_DIR / "data" / "ipo_master.csv", data_dir / "ipo_master.csv")
    monkeypatch.setattr(score_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(ingest_mod, "ROOT_DIR", tmp_path)

    valid_nifty = pd.DataFrame(
        {"Close": [22000.0, 23000.0]},
        index=pd.to_datetime(["2026-04-15", "2026-05-15"]),
    )
    valid_vix = pd.DataFrame(
        {"Close": [14.5]},
        index=pd.to_datetime(["2026-05-15"]),
    )

    # 1. Empty ^NSEI DataFrame
    monkeypatch.setattr(score_mod.yf, "download", lambda *a, **kw: pd.DataFrame())
    with pytest.raises(MarketDataUnavailable, match=expected_range):
        get_market_data(as_of_date=as_of_date)

    # 2. Missing 30-day lookback bar for ^NSEI (only bars after dt - 30d)
    recent_only_nifty = pd.DataFrame(
        {"Close": [22800.0, 23000.0]},
        index=pd.to_datetime(["2026-05-05", "2026-05-15"]),
    )
    monkeypatch.setattr(
        score_mod.yf,
        "download",
        lambda ticker, **kw: recent_only_nifty.copy() if ticker == "^NSEI" else valid_vix.copy(),
    )
    with pytest.raises(MarketDataUnavailable, match=expected_range):
        get_market_data(as_of_date=as_of_date)

    # 3. ^NSEI contains only future bars (> as_of_date)
    future_only_nifty = pd.DataFrame(
        {"Close": [23500.0]},
        index=pd.to_datetime(["2026-05-16"]),
    )
    monkeypatch.setattr(
        score_mod.yf,
        "download",
        lambda ticker, **kw: future_only_nifty.copy() if ticker == "^NSEI" else valid_vix.copy(),
    )
    with pytest.raises(MarketDataUnavailable, match=expected_range):
        get_market_data(as_of_date=as_of_date)

    # 4. Missing ^INDIAVIX bar (empty VIX DataFrame)
    monkeypatch.setattr(
        score_mod.yf,
        "download",
        lambda ticker, **kw: valid_nifty.copy() if ticker == "^NSEI" else pd.DataFrame(),
    )
    with pytest.raises(MarketDataUnavailable, match=expected_range):
        get_market_data(as_of_date=as_of_date)

    # 5. Non-positive lookback close (p0 <= 0)
    bad_p0_nifty = pd.DataFrame(
        {"Close": [0.0, 23000.0]},
        index=pd.to_datetime(["2026-04-15", "2026-05-15"]),
    )
    monkeypatch.setattr(
        score_mod.yf,
        "download",
        lambda ticker, **kw: bad_p0_nifty.copy() if ticker == "^NSEI" else valid_vix.copy(),
    )
    with pytest.raises(MarketDataUnavailable, match=expected_range):
        get_market_data(as_of_date=as_of_date)

    # 6. yfinance download raises exception
    def raising_download(*a, **kw):
        raise RuntimeError("yfinance timeout")

    monkeypatch.setattr(score_mod.yf, "download", raising_download)
    with pytest.raises(MarketDataUnavailable, match=expected_range):
        get_market_data(as_of_date=as_of_date)


def test_market_data_unavailable_caller_handling(tmp_path, monkeypatch, caplog, capsys, ist_today):
    from scripts.score_ipo import MarketDataUnavailable

    close_date = (ist_today - timedelta(days=2)).isoformat()
    listing_date = (ist_today + timedelta(days=5)).isoformat()
    mdu_exc = MarketDataUnavailable(f"No ^NSEI data for [2026-03-16 .. {close_date}]")

    # 1. score_and_log_ipo logs SKIPPED_MARKET_DATA_UNAVAILABLE when not dry_run and re-raises
    run_log = tmp_path / "run_log.csv"
    pred_log = tmp_path / "prediction_log.csv"
    monkeypatch.setattr(score_mod, "is_company_in_master", lambda *a, **kw: (False, None))
    mock_parsed = {"issue_price": 100.0, "lot_size": 50, "sub_total": 3.0}

    with patch("scripts.score_ipo.ingest_ipo_data", return_value=mock_parsed), \
         patch("scripts.score_ipo.get_market_data", side_effect=mdu_exc):
        with pytest.raises(MarketDataUnavailable):
            score_mod.score_and_log_ipo(
                company="MDU Log Test Corp",
                listing_date=listing_date,
                close_date=close_date,
                overview_url="https://example.com/overview",
                sub_url="https://example.com/sub",
                dry_run=False,
                log_path=pred_log,
                run_log_path=run_log,
                run_id="run_mdu",
            )

    assert run_log.exists()
    rl_df = pd.read_csv(run_log)
    assert len(rl_df) == 1
    assert rl_df.iloc[0]["status"] == "SKIPPED_MARKET_DATA_UNAVAILABLE"
    assert not pred_log.exists()

    # dry_run=True must not write run_log
    dry_run_log = tmp_path / "dry_run_log.csv"
    with patch("scripts.score_ipo.ingest_ipo_data", return_value=mock_parsed), \
         patch("scripts.score_ipo.get_market_data", side_effect=mdu_exc):
        with pytest.raises(MarketDataUnavailable):
            score_mod.score_and_log_ipo(
                company="MDU Dry Test Corp",
                listing_date=listing_date,
                close_date=close_date,
                overview_url="https://example.com/overview",
                sub_url="https://example.com/sub",
                dry_run=True,
                run_log_path=dry_run_log,
            )
    assert not dry_run_log.exists()

    # 2. main() catches MarketDataUnavailable, prints clear error, and exits 1
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "score_ipo.py",
            "--company", "MDU CLI Corp",
            "--listing-date", listing_date,
            "--close-date", close_date,
            "--overview-url", "https://example.com/overview",
            "--sub-url", "https://example.com/sub",
            "--dry-run",
        ],
    )
    with patch("scripts.score_ipo.score_and_log_ipo", side_effect=mdu_exc):
        with pytest.raises(SystemExit) as sys_exit:
            score_mod.main()
    assert sys_exit.value.code == 1
    captured = capsys.readouterr()
    assert "Market data unavailable" in (captured.out + captured.err)

    # 3. opi.stage_preview catches MarketDataUnavailable explicitly, logs warning, returns INCOMPLETE_INPUTS without calling score_ipo
    alerts_csv = tmp_path / "alerts.csv"
    preview_csv = tmp_path / "preview_log.csv"
    ensure_alerts_file(alerts_csv)
    candidates = [
        {
            "company": "MDU Preview Corp",
            "open_date": "2026-11-28",
            "close_date": "2026-11-30",
            "listing_date": "2026-12-03",
            "status": "BIDDING_OPEN",
            "type": "Mainboard",
            "issue_price": "250",
            "lot_size": "60",
            "issue_size_cr": 450.0,
            "fresh_issue_pct": 100.0,
            "ofs_pct": 0.0,
            "exchange": "BOTH",
            "sub_qib": 4.0,
            "sub_nii": 3.0,
            "sub_retail": 6.0,
            "sub_total": 5.0,
            "gmp_pct": 18.0,
        }
    ]
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="opi.stage_preview"), \
         patch("scripts.score_ipo.get_market_data", side_effect=mdu_exc), \
         patch("opi.stage_preview.score_ipo") as mock_preview_score, \
         patch("opi.stage_preview.send_telegram", return_value=True) as mock_preview_send:
        sent = run_preview_stage(
            candidates=candidates,
            alerts_csv=alerts_csv,
            preview_csv=preview_csv,
            as_of_date="2026-11-30",
        )
    assert len(sent) == 1
    assert any(rec.levelno == logging.WARNING and "Market data unavailable" in rec.message for rec in caplog.records)
    mock_preview_score.assert_not_called()
    assert sent[0]["status"] == "INCOMPLETE_INPUTS"
    assert sent[0]["suggestion"] == "APPLY"
    assert sent[0]["missing_fields"] == ["nifty_30d_return", "india_vix", "recent_ipo_avg_gain"]
    for mf in sent[0]["missing_fields"]:
        assert "MarketDataUnavailable" in sent[0]["missing_reasons"][mf]
    msg = mock_preview_send.call_args[0][0]
    assert "INCOMPLETE_INPUTS" in msg
    assert "Model PREVIEW Estimate: Not available" in msg

    # 4. opi.run_daily catches MarketDataUnavailable cleanly without crashing
    from opi.run_daily import run_daily_forward_test

    daily_pred_log = tmp_path / "daily_pred.csv"
    daily_run_log = tmp_path / "daily_run.csv"
    mock_cand = {
        "company": "MDU Daily Corp",
        "status": "CLOSED_UNLISTED",
        "close_date": close_date,
        "listing_date": listing_date,
        "overview_url": "https://example.com/overview",
        "sub_url": "https://example.com/sub",
        "gmp_url": "https://example.com/gmp",
    }
    monkeypatch.setattr("opi.run_daily.discover_ipos", lambda: [mock_cand])
    monkeypatch.setattr("opi.run_daily.is_company_in_master", lambda c: (False, None))
    monkeypatch.setattr("opi.run_daily.render_dashboard_html", lambda: tmp_path / "index.html")
    monkeypatch.setattr("opi.market.ensure_market_evidence_for_listed_dates", lambda **kw: {"needed_dates": [], "recorded": [], "skipped": []})
    monkeypatch.setattr("scripts.watchdog.check_missing_outcomes", lambda **kw: (True, "ok", []))
    monkeypatch.setattr("scripts.watchdog.check_unlogged_closing_ipos", lambda **kw: (True, "ok", []))

    with patch("scripts.score_ipo.ingest_ipo_data", return_value=mock_parsed), \
         patch("scripts.score_ipo.get_market_data", side_effect=mdu_exc):
        run_daily_forward_test(dry_run=False, log_path=daily_pred_log, run_log_path=daily_run_log)

    dr_df = pd.read_csv(daily_run_log)
    score_rows = dr_df[dr_df["action"] == "SCORE"]
    assert len(score_rows) == 1
    assert score_rows.iloc[0]["status"] == "SKIPPED_MARKET_DATA_UNAVAILABLE"
    assert close_date in score_rows.iloc[0]["details"]
    assert len(score_rows[score_rows["status"] == "SKIPPED_SCORING_ERROR"]) == 0
    captured_daily = capsys.readouterr()
    assert "Traceback" not in (captured_daily.out + captured_daily.err)


def test_score_and_log_ipo_rejects_future_close_date_including_dry_run(tmp_path, monkeypatch):
    from opi.discover import get_today_ist

    today_ist = date.fromisoformat(get_today_ist())
    future_close = (today_ist + timedelta(days=2)).isoformat()
    future_listing = (today_ist + timedelta(days=5)).isoformat()

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    tmp_master = data_dir / "ipo_master.csv"
    shutil.copy2(ROOT_DIR / "data" / "ipo_master.csv", tmp_master)
    df = pd.read_csv(tmp_master)
    future_row = pd.DataFrame([
        {
            **df.iloc[-1].to_dict(),
            "company": "Future Master Leak Co",
            "listing_date": (today_ist + timedelta(days=1)).isoformat(),
            "listing_gain_pct": 500.0,
        }
    ])
    pd.concat([df, future_row], ignore_index=True).to_csv(tmp_master, index=False)

    monkeypatch.setattr(score_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(ingest_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(score_mod, "is_company_in_master", lambda *a, **kw: (False, None))

    dry_run_log = tmp_path / "dry_run_log.csv"
    pred_log = tmp_path / "prediction_log.csv"
    run_log = tmp_path / "run_log.csv"

    with patch("scripts.score_ipo.ingest_ipo_data") as mock_ingest, \
         patch("scripts.score_ipo.get_market_data") as mock_gmd, \
         patch("opi.gmp.discover_gmp_url") as mock_gmp:
        with pytest.raises(ValueError, match="REJECTED_FUTURE_CLOSE_DATE"):
            score_mod.score_and_log_ipo(
                company="Future Close DryRun Corp",
                listing_date=future_listing,
                close_date=future_close,
                overview_url="https://example.com/overview",
                sub_url="https://example.com/sub",
                dry_run=True,
                log_path=pred_log,
                run_log_path=dry_run_log,
            )
        mock_gmp.assert_not_called()
        mock_ingest.assert_not_called()
        mock_gmd.assert_not_called()
        assert not dry_run_log.exists()
        assert not pred_log.exists()

        with pytest.raises(ValueError, match="REJECTED_FUTURE_CLOSE_DATE"):
            score_mod.score_and_log_ipo(
                company="Future Close Live Corp",
                listing_date=future_listing,
                close_date=future_close,
                overview_url="https://example.com/overview",
                sub_url="https://example.com/sub",
                dry_run=False,
                log_path=pred_log,
                run_log_path=run_log,
                run_id="run_future_close",
            )
        mock_gmp.assert_not_called()
        mock_ingest.assert_not_called()
        mock_gmd.assert_not_called()
        assert not pred_log.exists()
        assert run_log.exists()
        rl_df = pd.read_csv(run_log)
        assert len(rl_df) == 1
        assert rl_df.iloc[0]["status"] == "REJECTED_FORWARD_VALIDATION"

        # Invalid close_date string also rejected before ingest / get_market_data
        with pytest.raises(ValueError):
            score_mod.score_and_log_ipo(
                company="Invalid Close Corp",
                listing_date=future_listing,
                close_date="TBD",
                overview_url="https://example.com/overview",
                sub_url="https://example.com/sub",
                dry_run=True,
            )
        mock_ingest.assert_not_called()
        mock_gmd.assert_not_called()


def test_run_preview_stage_rejects_future_as_of_date(tmp_path):
    from opi.discover import get_today_ist

    today_ist = date.fromisoformat(get_today_ist())
    future_as_of = (today_ist + timedelta(days=2)).isoformat()
    future_listing = (today_ist + timedelta(days=5)).isoformat()

    alerts_csv = tmp_path / "alerts.csv"
    preview_csv = tmp_path / "preview_log.csv"
    ensure_alerts_file(alerts_csv)

    candidates = [
        {
            "company": "Future Preview Date Corp",
            "open_date": today_ist.isoformat(),
            "close_date": future_as_of,
            "listing_date": future_listing,
            "status": "BIDDING_OPEN",
            "type": "Mainboard",
            "issue_price": "250",
            "lot_size": "60",
            "sub_total": 5.0,
            "gmp_pct": 18.0,
        }
    ]

    with patch("scripts.score_ipo.get_market_data") as mock_gmd, \
         patch("opi.stage_preview.discover_ipos") as mock_discover, \
         patch("opi.stage_preview.send_telegram") as mock_send:
        with pytest.raises(ValueError, match="future as_of_date"):
            run_preview_stage(
                candidates=candidates,
                alerts_csv=alerts_csv,
                preview_csv=preview_csv,
                as_of_date=future_as_of,
                dry_run=True,
            )
        mock_gmd.assert_not_called()
        mock_discover.assert_not_called()
        mock_send.assert_not_called()


def test_run_daily_deduplicates_market_data_unavailable_run_log(tmp_path, monkeypatch, capsys):
    from opi.discover import get_today_ist
    from opi.run_daily import run_daily_forward_test
    from scripts.score_ipo import MarketDataUnavailable

    today_ist = date.fromisoformat(get_today_ist())
    close_date = (today_ist - timedelta(days=2)).isoformat()
    listing_date = (today_ist + timedelta(days=5)).isoformat()
    mdu_exc = MarketDataUnavailable(f"No ^NSEI data for [2026-03-16 .. {close_date}]")

    pred_log = tmp_path / "daily_pred.csv"
    run_log = tmp_path / "daily_run.csv"
    cand = {
        "company": "MDU Dedup Daily Corp",
        "status": "CLOSED_UNLISTED",
        "close_date": close_date,
        "listing_date": listing_date,
        "overview_url": "https://example.com/overview",
        "sub_url": "https://example.com/sub",
        "gmp_url": "https://example.com/gmp",
    }
    monkeypatch.setattr("opi.run_daily.discover_ipos", lambda: [cand])
    monkeypatch.setattr("opi.run_daily.is_company_in_master", lambda c: (False, None))
    monkeypatch.setattr(score_mod, "is_company_in_master", lambda *a, **kw: (False, None))
    monkeypatch.setattr("opi.run_daily.render_dashboard_html", lambda: tmp_path / "index.html")
    monkeypatch.setattr("opi.market.ensure_market_evidence_for_listed_dates", lambda **kw: {"needed_dates": [], "recorded": [], "skipped": []})
    monkeypatch.setattr("scripts.watchdog.check_missing_outcomes", lambda **kw: (True, "ok", []))
    monkeypatch.setattr("scripts.watchdog.check_unlogged_closing_ipos", lambda **kw: (True, "ok", []))

    mock_parsed = {"issue_price": 100.0, "lot_size": 50, "sub_total": 3.0}
    with patch("scripts.score_ipo.ingest_ipo_data", return_value=mock_parsed), \
         patch("scripts.score_ipo.get_market_data", side_effect=mdu_exc):
        run_daily_forward_test(dry_run=False, log_path=pred_log, run_log_path=run_log)

    captured = capsys.readouterr()
    assert "Traceback" not in (captured.out + captured.err)
    assert run_log.exists()
    rl_df = pd.read_csv(run_log)
    score_rows = rl_df[rl_df["action"] == "SCORE"]
    assert len(score_rows) == 1
    assert score_rows.iloc[0]["status"] == "SKIPPED_MARKET_DATA_UNAVAILABLE"
    assert len(score_rows[score_rows["status"] == "SKIPPED_SCORING_ERROR"]) == 0


def test_score_ipo_cli_main_exits_1_cleanly_on_value_error(tmp_path, monkeypatch, capsys):
    import subprocess
    from opi.discover import get_today_ist

    today_ist = date.fromisoformat(get_today_ist())
    past_close = (today_ist - timedelta(days=2)).isoformat()
    future_close = (today_ist + timedelta(days=2)).isoformat()
    future_listing = (today_ist + timedelta(days=5)).isoformat()

    # 1. Zero eligible master rows -> compute_recent_ipo_avg_gain raises ValueError -> main() exits 1 cleanly
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(columns=["company", "listing_date", "listing_gain_pct"]).to_csv(
        data_dir / "ipo_master.csv", index=False
    )
    monkeypatch.setattr(score_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(ingest_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(score_mod, "is_company_in_master", lambda *a, **kw: (False, None))

    nifty_df = _make_yfinance_frame(past_close, days_back=65, close_start=24000.0, step=15.0)
    vix_df = _make_yfinance_frame(past_close, days_back=65, close_start=14.0, step=0.02)
    monkeypatch.setattr(
        score_mod.yf,
        "download",
        lambda ticker, **kw: nifty_df.copy() if ticker == "^NSEI" else vix_df.copy(),
    )
    mock_parsed = {"issue_price": 100.0, "lot_size": 50, "sub_total": 3.0}
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "score_ipo.py",
            "--company", "Zero Eligible Master Corp",
            "--listing-date", future_listing,
            "--close-date", past_close,
            "--overview-url", "https://example.com/overview",
            "--sub-url", "https://example.com/sub",
            "--gmp-url", "https://example.com/gmp",
            "--dry-run",
        ],
    )
    with patch("scripts.score_ipo.ingest_ipo_data", return_value=mock_parsed):
        with pytest.raises(SystemExit) as sys_exit:
            score_mod.main()
    assert sys_exit.value.code == 1
    captured = capsys.readouterr()
    assert "Traceback" not in (captured.out + captured.err)
    assert "No eligible prior IPO listings" in captured.err

    # 2. Subprocess CLI with future close_date -> exits 1 cleanly without traceback
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT_DIR / "scripts" / "score_ipo.py"),
            "--company", "CLI Future Close Corp",
            "--listing-date", future_listing,
            "--close-date", future_close,
            "--overview-url", "https://example.com/overview",
            "--sub-url", "https://example.com/sub",
            "--dry-run",
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 1
    assert "Traceback" not in (proc.stdout + proc.stderr)
    assert "REJECTED_FUTURE_CLOSE_DATE" in proc.stderr
