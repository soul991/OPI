"""
Unit tests for opi.stage_listing (WS-E: Stage 'listing').
"""

import json
from pathlib import Path
from unittest.mock import patch
import pandas as pd
import pytest

from opi.alert_state import already_sent, ensure_alerts_file
from opi.stage_listing import format_listing_message, run_listing_stage


def test_format_listing_message_hd_fire():
    # Issue price: 271.0, Listing open: 334.40, Lot size: 55 shares
    # P&L per lot = (334.40 - 271.00) * 55 = 63.40 * 55 = +₹3,487.00
    msg = format_listing_message(
        company="HD Fire Protect Limited",
        issue_price=271.0,
        listing_open=334.40,
        actual_gain_pct=23.39,
        lot_size=55,
        exchange="NSE",
        raw_gmp=25.0,
        model_final=20.5,
        preview_est=22.0,
        provenance_tier="1",
        provenance_digest="Verified",
    )
    assert "🔔 OPI Result: HD Fire Protect Limited" in msg
    assert "• Issue Price: ₹271.00" in msg
    assert "• Verified Listing Open: ₹334.40" in msg
    assert "• Actual Listing Gain: +23.39%" in msg
    assert "• Profit / Loss per Lot: +₹3,487.00 (55 shares)" in msg
    assert "• Raw GMP at Close: +25.00% (Error: 1.61 pp)" in msg
    assert "Decision aid only, not financial advice." in msg


@patch("opi.stage_listing.send_telegram", return_value=True)
def test_listing_alert_verified_outcome(mock_send, tmp_path, listing_evidence):
    listing_evidence("Epsilon Energy Limited", "2026-11-18", 236)
    alerts_csv = tmp_path / "alerts.csv"
    ensure_alerts_file(alerts_csv)

    pred_csv = tmp_path / "prediction_log.csv"
    prev_csv = tmp_path / "preview_log.csv"

    features_json = json.dumps({"issue_price": 200.0, "lot_size": 75, "gmp_pct": 15.0})

    df = pd.DataFrame(
        [
            {
                "scored_at": "2026-11-15 19:30:00",
                "company": "Epsilon Energy Limited",
                "open_date": "2026-11-10",
                "close_date": "2026-11-12",
                "listing_date": "2026-11-18",
                "features_snapshot_json": features_json,
                "pred_gain_pct": 12.0,
                "pred_prob_gt10": 0.65,
                "gmp_pct_at_scoring": 15.0,
                "actual_gain_pct": 18.0,
                "status": "FORWARD",
                "notes": "Verified",
                "model_version": "v4.0.0-champion",
            }
        ]
    )
    df.to_csv(pred_csv, index=False)

    # First run on listing date -> sends alert
    sent = run_listing_stage(
        today_ist="2026-11-18",
        alerts_csv=alerts_csv,
        prediction_log_path=pred_csv,
        preview_log_path=prev_csv,
    )
    assert len(sent) == 1
    assert sent[0]["company"] == "Epsilon Energy Limited"
    assert sent[0]["actual_gain_pct"] == 18.0
    assert mock_send.call_count == 1
    assert already_sent("Epsilon Energy Limited", "2026-11-12", "listing", csv_path=alerts_csv)

    # Second run -> suppressed by idempotency
    mock_send.reset_mock()
    sent_second = run_listing_stage(
        today_ist="2026-11-18",
        alerts_csv=alerts_csv,
        prediction_log_path=pred_csv,
        preview_log_path=prev_csv,
    )
    assert len(sent_second) == 0
    assert mock_send.call_count == 0


@patch("opi.stage_listing.send_telegram", return_value=True)
def test_listing_alert_pending_outcome_suppressed(mock_send, tmp_path):
    alerts_csv = tmp_path / "alerts.csv"
    ensure_alerts_file(alerts_csv)

    pred_csv = tmp_path / "prediction_log.csv"
    # Unverified / pending outcome (actual_gain_pct is NaN)
    df = pd.DataFrame(
        [
            {
                "scored_at": "2026-11-15 19:30:00",
                "company": "Pending Listing Limited",
                "open_date": "2026-11-10",
                "close_date": "2026-11-12",
                "listing_date": "2026-11-18",
                "features_snapshot_json": "{}",
                "pred_gain_pct": 10.0,
                "pred_prob_gt10": 0.55,
                "gmp_pct_at_scoring": 12.0,
                "actual_gain_pct": None,  # Pending
                "status": "FORWARD",
                "notes": "Awaiting outcome",
                "model_version": "v4.0.0-champion",
            }
        ]
    )
    df.to_csv(pred_csv, index=False)

    sent = run_listing_stage(
        today_ist="2026-11-18",
        alerts_csv=alerts_csv,
        prediction_log_path=pred_csv,
        run_log_path=tmp_path / "run_log.csv",
    )
    assert len(sent) == 0
    assert mock_send.call_count == 0
    assert not already_sent("Pending Listing Limited", "2026-11-12", "listing", csv_path=alerts_csv)


def test_listing_dry_run_does_not_write_state(tmp_path, listing_evidence):
    listing_evidence("DryRun Listing Limited", "2026-11-18", 236)
    alerts_csv = tmp_path / "alerts.csv"
    pred_csv = tmp_path / "prediction_log.csv"
    prev_csv = tmp_path / "preview_log.csv"

    features_json = json.dumps({"issue_price": 200.0, "lot_size": 75, "gmp_pct": 15.0})

    df = pd.DataFrame(
        [
            {
                "scored_at": "2026-11-15 19:30:00",
                "company": "DryRun Listing Limited",
                "open_date": "2026-11-10",
                "close_date": "2026-11-12",
                "listing_date": "2026-11-18",
                "features_snapshot_json": features_json,
                "pred_gain_pct": 12.0,
                "pred_prob_gt10": 0.65,
                "gmp_pct_at_scoring": 15.0,
                "actual_gain_pct": 18.0,
                "status": "FORWARD",
                "notes": "Verified",
                "model_version": "v4.0.0-champion",
            }
        ]
    )
    df.to_csv(pred_csv, index=False)

    sent = run_listing_stage(
        today_ist="2026-11-18",
        alerts_csv=alerts_csv,
        prediction_log_path=pred_csv,
        preview_log_path=prev_csv,
        dry_run=True,
    )
    assert len(sent) == 1
    assert sent[0]["status"] == "DRY_RUN"
    assert not already_sent("DryRun Listing Limited", "2026-11-12", "listing", csv_path=alerts_csv)


@patch("opi.stage_listing.send_telegram", return_value=True)
def test_listing_alert_old_ipo_suppressed(mock_send, tmp_path):
    """H-8: Old IPOs listed > 2 days ago must not trigger listing alerts."""
    alerts_csv = tmp_path / "alerts.csv"
    ensure_alerts_file(alerts_csv)
    pred_csv = tmp_path / "prediction_log.csv"

    features_json = json.dumps({"issue_price": 200.0, "lot_size": 75})

    # Listed 10 days ago (2026-11-08 vs today 2026-11-18)
    df = pd.DataFrame(
        [
            {
                "scored_at": "2026-11-05 19:30:00",
                "company": "Old Listing Corp",
                "open_date": "2026-11-01",
                "close_date": "2026-11-03",
                "listing_date": "2026-11-08",
                "features_snapshot_json": features_json,
                "pred_gain_pct": 10.0,
                "pred_prob_gt10": 0.55,
                "gmp_pct_at_scoring": 12.0,
                "actual_gain_pct": 15.0,
                "status": "FORWARD",
                "notes": "Verified",
                "model_version": "v4.0.0-champion",
            }
        ]
    )
    df.to_csv(pred_csv, index=False)

    sent = run_listing_stage(
        today_ist="2026-11-18",
        alerts_csv=alerts_csv,
        prediction_log_path=pred_csv,
        run_log_path=tmp_path / "run_log.csv",
    )
    assert len(sent) == 0, "Old IPOs beyond the 2-day lookback window must be suppressed"
    assert mock_send.call_count == 0


@patch("opi.stage_listing.send_telegram", return_value=True)
def test_listing_alert_missing_data_suppressed(mock_send, tmp_path):
    """H-8: IPOs with missing issue_price or lot_size must not alert and should log reason."""
    alerts_csv = tmp_path / "alerts.csv"
    ensure_alerts_file(alerts_csv)
    pred_csv = tmp_path / "prediction_log.csv"
    run_log_csv = tmp_path / "run_log.csv"

    # Missing lot_size and issue_price
    df = pd.DataFrame(
        [
            {
                "scored_at": "2026-11-15 19:30:00",
                "company": "Missing Data Corp",
                "open_date": "2026-11-10",
                "close_date": "2026-11-12",
                "listing_date": "2026-11-18",
                "features_snapshot_json": "{}",
                "pred_gain_pct": 10.0,
                "pred_prob_gt10": 0.55,
                "gmp_pct_at_scoring": 12.0,
                "actual_gain_pct": 15.0,
                "status": "FORWARD",
                "notes": "Verified",
                "model_version": "v4.0.0-champion",
            }
        ]
    )
    df.to_csv(pred_csv, index=False)

    sent = run_listing_stage(
        today_ist="2026-11-18",
        alerts_csv=alerts_csv,
        prediction_log_path=pred_csv,
        run_log_path=run_log_csv,
    )
    assert len(sent) == 0, "IPOs with missing price or lot size data must not alert"
    assert mock_send.call_count == 0
    assert run_log_csv.exists()
    log_content = run_log_csv.read_text(encoding="utf-8")
    assert "SKIPPED_MISSING_DATA" in log_content


@pytest.mark.parametrize("bad_actual", [float("nan"), None, "nan", "none", " None ", float("inf")])
def test_format_listing_message_missing_actual_never_prints_nan_pp(bad_actual):
    """Verify format_listing_message outputs N/A and never 'nan pp' or 'Error: nan pp' when actual_gain_pct is missing."""
    msg = format_listing_message(
        company="NaN Actual Guard Corp",
        issue_price=200.0,
        listing_open=220.0,
        actual_gain_pct=bad_actual,
        lot_size=50,
        exchange="NSE",
        raw_gmp=25.0,
        model_final=20.5,
        preview_est=float("nan"),
        provenance_tier="1",
        provenance_digest="Verified",
    )
    assert "• Actual Listing Gain: N/A" in msg
    assert "• Raw GMP at Close: +25.00% (Error: N/A)" in msg
    assert "• Model Final Prediction: +20.50% (Error: N/A)" in msg
    assert "• Closing-day Preview Estimate: N/A" in msg
    assert "nan pp" not in msg.lower()
    assert "error: nan" not in msg.lower()
    assert "+nan%" not in msg.lower()


def test_format_listing_message_nan_signals_with_valid_actual():
    """Verify NaN/'nan'/'none'/None pre-listing signals render cleanly as N/A when actual_gain_pct is finite."""
    msg = format_listing_message(
        company="Valid Actual Guard Corp",
        issue_price=100.0,
        listing_open=115.0,
        actual_gain_pct=15.0,
        lot_size=100,
        exchange="BSE",
        raw_gmp=float("nan"),
        model_final="nan",
        preview_est="none",
        provenance_tier="2",
        provenance_digest="Verified",
    )
    assert "• Actual Listing Gain: +15.00%" in msg
    assert "• Raw GMP at Close: N/A" in msg
    assert "• Model Final Prediction: N/A" in msg
    assert "• Closing-day Preview Estimate: N/A" in msg
    assert "nan pp" not in msg.lower()
    assert "+nan%" not in msg.lower()


@patch("opi.stage_listing.execute_two_tier_outcome_chain", return_value={"status": "SKIPPED_TIER2_UNAVAILABLE", "reason": "Pending"})
@patch("opi.stage_listing.send_telegram", return_value=True)
def test_listing_stage_nan_and_none_inputs(mock_send, mock_chain, tmp_path, listing_evidence):
    """Verify run_listing_stage handles 'none'/'nan' close_date, NaN/'nan'/'none' actual_gain_pct, and NaN preview/forward gains."""
    listing_evidence("None Close Verified", "2026-11-18", 236)
    listing_evidence("Nan Close Verified", "2026-11-18", 244)
    alerts_csv = tmp_path / "alerts.csv"
    ensure_alerts_file(alerts_csv)
    pred_csv = tmp_path / "prediction_log.csv"
    prev_csv = tmp_path / "preview_log.csv"
    run_log_csv = tmp_path / "run_log.csv"

    features_json = json.dumps({"issue_price": 200.0, "lot_size": 75})

    pd.DataFrame(
        [
            {"company": "Broken Preview First", "pred_gain_pct": "none"},
            {"company": "None Close Verified", "pred_gain_pct": float("nan")},
            {"company": "Nan Close Verified", "pred_gain_pct": "nan"},
        ]
    ).to_csv(prev_csv, index=False)

    pd.DataFrame(
        [
            {
                "scored_at": "2026-11-15 19:30:00",
                "company": "None Close Verified",
                "open_date": "2026-11-10",
                "close_date": "none",
                "listing_date": "2026-11-18",
                "features_snapshot_json": features_json,
                "pred_gain_pct": float("nan"),
                "pred_prob_gt10": 0.55,
                "gmp_pct_at_scoring": float("nan"),
                "actual_gain_pct": 18.0,
                "status": "FORWARD",
                "notes": "Verified",
                "model_version": "v4.0.0-champion",
            },
            {
                "scored_at": "2026-11-15 19:30:00",
                "company": "Nan Close Verified",
                "open_date": "2026-11-10",
                "close_date": "nan",
                "listing_date": "2026-11-18",
                "features_snapshot_json": features_json,
                "pred_gain_pct": "none",
                "pred_prob_gt10": 0.55,
                "gmp_pct_at_scoring": "nan",
                "actual_gain_pct": 22.0,
                "status": "FORWARD",
                "notes": "Verified",
                "model_version": "v4.0.0-champion",
            },
            {
                "scored_at": "2026-11-15 19:30:00",
                "company": "NaN Actual Suppressed",
                "open_date": "2026-11-10",
                "close_date": "2026-11-12",
                "listing_date": "2026-11-18",
                "features_snapshot_json": features_json,
                "pred_gain_pct": 12.0,
                "pred_prob_gt10": 0.60,
                "gmp_pct_at_scoring": 15.0,
                "actual_gain_pct": float("nan"),
                "status": "FORWARD",
                "notes": "Pending",
                "model_version": "v4.0.0-champion",
            },
            {
                "scored_at": "2026-11-15 19:30:00",
                "company": "String Nan Actual Suppressed",
                "open_date": "2026-11-10",
                "close_date": "2026-11-12",
                "listing_date": "2026-11-18",
                "features_snapshot_json": features_json,
                "pred_gain_pct": 12.0,
                "pred_prob_gt10": 0.60,
                "gmp_pct_at_scoring": 15.0,
                "actual_gain_pct": "nan",
                "status": "FORWARD",
                "notes": "Pending",
                "model_version": "v4.0.0-champion",
            },
            {
                "scored_at": "2026-11-15 19:30:00",
                "company": "String None Actual Suppressed",
                "open_date": "2026-11-10",
                "close_date": "2026-11-12",
                "listing_date": "2026-11-18",
                "features_snapshot_json": features_json,
                "pred_gain_pct": 12.0,
                "pred_prob_gt10": 0.60,
                "gmp_pct_at_scoring": 15.0,
                "actual_gain_pct": "none",
                "status": "FORWARD",
                "notes": "Pending",
                "model_version": "v4.0.0-champion",
            },
        ]
    ).to_csv(pred_csv, index=False)

    sent = run_listing_stage(
        today_ist="2026-11-18",
        alerts_csv=alerts_csv,
        prediction_log_path=pred_csv,
        preview_log_path=prev_csv,
        run_log_path=run_log_csv,
    )

    assert len(sent) == 2
    assert {s["company"] for s in sent} == {"None Close Verified", "Nan Close Verified"}
    assert mock_send.call_count == 2
    assert mock_chain.call_count == 3

    for call in mock_send.call_args_list:
        msg = call.args[0]
        assert "• Raw GMP at Close: N/A" in msg
        assert "• Model Final Prediction: N/A" in msg
        assert "• Closing-day Preview Estimate: N/A" in msg
        assert "nan pp" not in msg.lower()
        assert "+nan%" not in msg.lower()

    assert already_sent("None Close Verified", "", "listing", csv_path=alerts_csv)
    assert already_sent("Nan Close Verified", "", "listing", csv_path=alerts_csv)

    # Idempotent rerun sends nothing
    mock_send.reset_mock()
    sent_second = run_listing_stage(
        today_ist="2026-11-18",
        alerts_csv=alerts_csv,
        prediction_log_path=pred_csv,
        preview_log_path=prev_csv,
        run_log_path=run_log_csv,
    )
    assert len(sent_second) == 0
    assert mock_send.call_count == 0



@pytest.mark.parametrize("tampered", [False, True])
def test_listing_requires_verified_snapshot(tampered, tmp_path, listing_evidence):
    company, day = "Evidence Required", "2026-11-18"
    if tampered:
        listing_evidence(company, day, 118).write_bytes(b"changed fixture")
    pred_path = tmp_path / "predictions.csv"
    pd.DataFrame([dict(company=company, close_date="2026-11-12", listing_date=day,
                       status="FORWARD", actual_gain_pct=18, pred_gain_pct=10,
                       features_snapshot_json=json.dumps({"issue_price": 100, "lot_size": 5}))]).to_csv(pred_path, index=False)
    with patch("opi.stage_listing.send_telegram", return_value=True) as send:
        sent = run_listing_stage(day, prediction_log_path=pred_path, alerts_csv=tmp_path / "alerts.csv",
                                 preview_log_path=tmp_path / "preview.csv", run_log_path=tmp_path / "run.csv")
    assert not sent
    send.assert_not_called()


def test_concurrent_listing_sends_only_once(tmp_path, listing_evidence):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    company, day = "Concurrent IPO", "2026-11-18"
    listing_evidence(company, day, 118)
    pred = tmp_path / "pred.csv"
    pd.DataFrame([dict(company=company, close_date="2026-11-12", listing_date=day,
                       status="FORWARD", actual_gain_pct=18, pred_gain_pct=10,
                       features_snapshot_json=json.dumps({"issue_price": 100, "lot_size": 5}))]).to_csv(pred, index=False)
    entered, release = Event(), Event()

    def deliver(*args, **kwargs):
        if not entered.is_set():
            entered.set()
            assert release.wait(5)
        return True

    def run():
        return run_listing_stage(day, prediction_log_path=pred, alerts_csv=tmp_path / "alerts.csv",
                                 preview_log_path=tmp_path / "preview.csv", run_log_path=tmp_path / "run.csv")
    with patch("opi.stage_listing.send_telegram", side_effect=deliver) as send, ThreadPoolExecutor(2) as pool:
        first = pool.submit(run)
        assert entered.wait(5)
        try:
            second = pool.submit(run).result(timeout=4)
        finally:
            release.set()
        assert len(first.result()) == 1
        assert second == []
        assert send.call_count == 1


def test_listing_status_does_not_misrepresent_secondary_publishers_as_exchange():
    message = format_listing_message(
        company="Sample Ltd", issue_price=100.0, listing_open=110.0,
        actual_gain_pct=10.0, lot_size=10, exchange="NSE", raw_gmp=None,
        model_final=8.0, preview_est=None, provenance_tier="2b",
        provenance_digest="VERIFIED",
    )
    assert "Verified Listing Open: ₹110.00 (Exchange: NSE)" in message
    assert "Status: Listing outcome verified against recorded evidence" in message
    assert "Tier 2b" in message
    assert "Official Exchange Listing Verified" not in message
