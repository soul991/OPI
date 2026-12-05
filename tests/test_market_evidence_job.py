"""test_market_evidence_job.py - Unit tests for automated market evidence recording (D-085, D-086)."""

import datetime as dt
import json
from pathlib import Path
from unittest.mock import MagicMock, patch
import pandas as pd
import pytest

from opi.actuals import latest_manifest
from opi.market import (
    ensure_market_evidence_for_listed_dates,
    fetch_market_history,
    get_nifty_market_move,
)

ROOT_DIR = Path(__file__).resolve().parents[1]


def test_job_records_missing_listing_date_nifty_evidence(tmp_path):
    """Verify that ensure_market_evidence_for_listed_dates writes .raw and .json for missing dates (D-085)."""
    # Create synthetic prediction log with one listed row having actual outcome
    log_file = tmp_path / "prediction_log.csv"
    df = pd.DataFrame([{
        "company": "Synthetic Listed IPO",
        "listing_date": "2026-11-02",
        "status": "FORWARD",
        "actual_gain_pct": "5.50",
    }])
    df.to_csv(log_file, index=False)

    market_dir = tmp_path / "evidence" / "market"
    run_log_file = tmp_path / "run_log.csv"

    # Mock yfinance Ticker history
    mock_nifty_df = pd.DataFrame(
        {
            "Open": [24000.0, 24100.0, 24200.0],
            "High": [24150.0, 24250.0, 24300.0],
            "Low": [23950.0, 24050.0, 24150.0],
            "Close": [24050.0, 24150.0, 24250.0],
            "Volume": [1000, 2000, 3000],
        },
        index=[
            pd.Timestamp("2026-10-31"),
            pd.Timestamp("2026-11-01"),
            pd.Timestamp("2026-11-02"),
        ],
    )
    mock_vix_df = pd.DataFrame(
        {"Close": [14.5, 15.0, 15.2]},
        index=[
            pd.Timestamp("2026-10-31"),
            pd.Timestamp("2026-11-01"),
            pd.Timestamp("2026-11-02"),
        ],
    )

    mock_nifty_ticker = MagicMock()
    mock_nifty_ticker.history.return_value = mock_nifty_df
    mock_vix_ticker = MagicMock()
    mock_vix_ticker.history.return_value = mock_vix_df

    def mock_ticker(sym):
        if sym == "^NSEI":
            return mock_nifty_ticker
        return mock_vix_ticker

    with patch("yfinance.Ticker", side_effect=mock_ticker):
        with patch("opi.log.RUN_LOG_PATH", run_log_file):
            res = ensure_market_evidence_for_listed_dates(
                log_path=log_file,
                save=True,
                overwrite=False,
                market_dir=market_dir,
                run_id="run_test_001",
            )

    assert res["status"] == "OK"
    assert "2026-11-02" in res["recorded"]

    assert not (market_dir / "2026-11-02_nifty.raw").exists(), "Must not write fixed unhashed .raw path"
    assert not (market_dir / "2026-11-02_nifty.json").exists(), "Must not write fixed unrevisioned .json path"

    parsed = latest_manifest(market_dir, "2026-11-02_nifty")
    assert parsed is not None, "Revisioned market manifest must be resolved via latest_manifest"
    assert parsed["legacy"] is False
    assert Path(parsed["_manifest_path"]).name.startswith("2026-11-02_nifty.manifest.")

    raw_file = market_dir / parsed["raw_file"]
    assert raw_file.exists(), "Hashed raw evidence file must be created"
    assert raw_file.name.startswith("2026-11-02_nifty.") and raw_file.suffix == ".raw"
    assert parsed["as_of_date"] == "2026-11-02"
    assert parsed["nifty_close"] == 24250.0
    assert parsed["nifty_prev_close"] == 24150.0
    assert parsed["india_vix"] == 15.2
    assert parsed["snapshot_file"] == raw_file.name
    assert parsed["snapshot_sha256"] == parsed["sha256"]
    assert get_nifty_market_move("2026-11-02", market_dir=market_dir) == round((24250.0 - 24150.0) / 24150.0 * 100.0, 2)


def test_job_skips_when_market_data_unavailable(tmp_path):
    """Verify that when yfinance returns empty history, it skips without error and logs skip."""
    log_file = tmp_path / "prediction_log.csv"
    df = pd.DataFrame([{
        "company": "Synthetic Listed IPO",
        "listing_date": "2026-11-02",
        "status": "FORWARD",
        "actual_gain_pct": "5.50",
    }])
    df.to_csv(log_file, index=False)

    market_dir = tmp_path / "evidence" / "market"
    run_log_file = tmp_path / "run_log.csv"

    mock_ticker = MagicMock()
    mock_ticker.history.return_value = pd.DataFrame()  # empty

    with patch("yfinance.Ticker", return_value=mock_ticker):
        with patch("opi.log.RUN_LOG_PATH", run_log_file):
            res = ensure_market_evidence_for_listed_dates(
                log_path=log_file,
                save=True,
                overwrite=False,
                market_dir=market_dir,
                run_id="run_test_002",
            )

    assert res["status"] == "OK"
    assert "2026-11-02" in res["skipped"]
    assert not (market_dir / "2026-11-02_nifty.json").exists()
    assert latest_manifest(market_dir, "2026-11-02_nifty") is None


def test_job_never_overwrites_existing_file(tmp_path):
    """Verify that existing market evidence files are never mutated or overwritten."""
    log_file = tmp_path / "prediction_log.csv"
    df = pd.DataFrame([{
        "company": "Synthetic Listed IPO",
        "listing_date": "2026-11-02",
        "status": "FORWARD",
        "actual_gain_pct": "5.50",
    }])
    df.to_csv(log_file, index=False)

    market_dir = tmp_path / "evidence" / "market"
    market_dir.mkdir(parents=True, exist_ok=True)
    raw_file = market_dir / "2026-11-02_nifty.raw"
    json_file = market_dir / "2026-11-02_nifty.json"

    original_raw = b"ORIGINAL_RAW_CONTENT_DO_NOT_TOUCH"
    original_json = '{"as_of_date": "2026-11-02", "nifty_close": 99999.0}'
    raw_file.write_bytes(original_raw)
    json_file.write_text(original_json, encoding="utf-8")

    # Mock yfinance to return new values
    mock_ticker = MagicMock()
    mock_ticker.history.return_value = pd.DataFrame(
        {"Open": [20000.0, 21000.0], "High": [21000.0, 22000.0], "Low": [19000.0, 20000.0], "Close": [20500.0, 21500.0]},
        index=[pd.Timestamp("2026-11-01"), pd.Timestamp("2026-11-02")],
    )

    with patch("yfinance.Ticker", return_value=mock_ticker):
        res = ensure_market_evidence_for_listed_dates(
            log_path=log_file,
            save=True,
            overwrite=False,
            market_dir=market_dir,
            run_id="run_test_003",
        )

    # File should not be rewritten
    assert raw_file.read_bytes() == original_raw
    assert json_file.read_text(encoding="utf-8") == original_json


def test_job_records_nifty_evidence_for_unrecorded_past_listing(tmp_path, ist_today):
    """D-097: Past listing dates without recorded outcomes still receive market evidence, while future dates are excluded."""
    log_file = tmp_path / "prediction_log.csv"
    future_date = (ist_today + dt.timedelta(days=10)).isoformat()
    df = pd.DataFrame([
        {
            "company": "Past Pending IPO",
            "listing_date": "2026-11-03",
            "status": "FORWARD",
            "actual_gain_pct": "",  # Unrecorded outcome!
        },
        {
            "company": "Future Pending IPO",
            "listing_date": future_date,
            "status": "FORWARD",
            "actual_gain_pct": "",
        }
    ])
    df.to_csv(log_file, index=False)

    market_dir = tmp_path / "evidence" / "market"
    run_log_file = tmp_path / "run_log.csv"

    mock_nifty_df = pd.DataFrame(
        {
            "Open": [24000.0, 24100.0],
            "High": [24150.0, 24250.0],
            "Low": [23950.0, 24050.0],
            "Close": [24050.0, 24150.0],
            "Volume": [1000, 2000],
        },
        index=[
            pd.Timestamp("2026-11-02"),
            pd.Timestamp("2026-11-03"),
        ],
    )
    mock_vix_df = pd.DataFrame(
        {"Close": [14.5, 15.0]},
        index=[
            pd.Timestamp("2026-11-02"),
            pd.Timestamp("2026-11-03"),
        ],
    )

    mock_nifty_ticker = MagicMock()
    mock_nifty_ticker.history.return_value = mock_nifty_df
    mock_vix_ticker = MagicMock()
    mock_vix_ticker.history.return_value = mock_vix_df

    def mock_ticker(sym):
        if sym == "^NSEI":
            return mock_nifty_ticker
        return mock_vix_ticker

    with patch("yfinance.Ticker", side_effect=mock_ticker):
        with patch("opi.log.RUN_LOG_PATH", run_log_file):
            res = ensure_market_evidence_for_listed_dates(
                log_path=log_file,
                save=True,
                overwrite=False,
                market_dir=market_dir,
                run_id="run_test_d097",
            )

    assert res["status"] == "OK"
    assert "2026-11-03" in res["recorded"]
    assert future_date not in res["needed_dates"]

    manifest = latest_manifest(market_dir, "2026-11-03_nifty")
    assert manifest is not None
    assert manifest["legacy"] is False
    raw_file = market_dir / manifest["raw_file"]
    assert raw_file.exists()
    assert Path(manifest["_manifest_path"]).exists()
    assert latest_manifest(market_dir, f"{future_date}_nifty") is None


def test_fetch_market_history_overwrite_writes_superseding_revision_preserving_prior(tmp_path):
    """overwrite=True must never mutate prior .raw or manifest; it creates a new hashed .raw + superseding revision."""
    market_dir = tmp_path / "evidence" / "market"
    market_dir.mkdir(parents=True, exist_ok=True)
    legacy_raw = market_dir / "2026-11-02_nifty.raw"
    legacy_json = market_dir / "2026-11-02_nifty.json"
    orig_raw_bytes = b'{"close": 24000.0}'
    orig_json_bytes = b'{"as_of_date": "2026-11-02", "nifty_day_return_pct": 0.50}'
    legacy_raw.write_bytes(orig_raw_bytes)
    legacy_json.write_bytes(orig_json_bytes)

    # Read-only legacy compatibility
    assert get_nifty_market_move("2026-11-02", market_dir=market_dir) == 0.50

    mock_nifty_df = pd.DataFrame(
        {"Open": [24000.0, 24100.0], "High": [24150.0, 24300.0], "Low": [23950.0, 24050.0], "Close": [24000.0, 24240.0]},
        index=[pd.Timestamp("2026-11-01"), pd.Timestamp("2026-11-02")],
    )
    mock_ticker = MagicMock()
    mock_ticker.history.return_value = mock_nifty_df

    with patch("yfinance.Ticker", return_value=mock_ticker):
        fetch_market_history("2026-11-02", "2026-11-02", save=True, overwrite=True, market_dir=market_dir)

    assert legacy_raw.read_bytes() == orig_raw_bytes
    assert legacy_json.read_bytes() == orig_json_bytes
    latest = latest_manifest(market_dir, "2026-11-02_nifty")
    assert latest is not None
    assert latest["legacy"] is False
    assert latest["supersedes"] == "2026-11-02_nifty.json"
    assert get_nifty_market_move("2026-11-02", market_dir=market_dir) == 1.00
