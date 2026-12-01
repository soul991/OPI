"""Regression tests for Phase 28 Part 2 (A01/M-10/D-139) and Part 3 (A10).

Part 2 verifies zero future-outcome leakage in recent_ipo_avg_gain and explicit
as_of_date forwarding from score_and_log_ipo and opi.stage_preview.
"""

from __future__ import annotations

from datetime import date, timedelta
import json
import shutil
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


def test_future_master_append_leaves_market_data_and_score_and_log_ipo_unchanged(tmp_path, monkeypatch):
    monkeypatch.setenv("OPI_ENV", "test")

    close_date = (date.today() - timedelta(days=2)).isoformat()
    listing_date = (date.today() + timedelta(days=5)).isoformat()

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
        {**df.iloc[-1].to_dict(), "company": "Future Leak Co", "listing_date": (date.today() + timedelta(days=1)).isoformat(), "listing_gain_pct": 500.0},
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


def test_callers_forward_close_date_as_as_of_date_to_get_market_data(tmp_path, monkeypatch):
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
    mock_preview_gmd.assert_called_once_with(as_of_date="2026-11-30")

    # 2. score_and_log_ipo forwards as_of_date=close_date
    close_date = (date.today() - timedelta(days=2)).isoformat()
    listing_date = (date.today() + timedelta(days=5)).isoformat()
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
