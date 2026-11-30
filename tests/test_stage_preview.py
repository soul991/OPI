"""
Unit tests for opi.stage_preview (WS-D: Stage 'preview').
"""

import subprocess
import sys
from pathlib import Path
from unittest.mock import patch
import pandas as pd
import pytest

from opi.alert_state import already_sent, ensure_alerts_file
from opi.stage_preview import (
    compute_suggestion,
    format_preview_message,
    run_preview_stage,
)


def test_compute_suggestion_regime_a_gmp():
    # T1 = 10.0%, Marginal = [5.0%, 10.0%)
    sug, basis = compute_suggestion(gmp_pct=15.0, pred_gain=8.0, prob_gt10=0.40)
    assert sug == "APPLY"
    assert ">= T1 (+10.0%)" in basis

    sug, basis = compute_suggestion(gmp_pct=7.5, pred_gain=20.0, prob_gt10=0.80)
    assert sug == "MARGINAL: small expected gain, your call"
    assert "marginal band" in basis

    sug, basis = compute_suggestion(gmp_pct=2.0, pred_gain=18.0, prob_gt10=0.75)
    assert sug == "SKIP"
    assert "below 5.0% minimum threshold" in basis

    sug, basis = compute_suggestion(gmp_pct=-3.5, pred_gain=18.0, prob_gt10=0.75)
    assert sug == "SKIP"
    assert "Negative GMP discount" in basis


def test_compute_suggestion_regime_b_model_fallback():
    # No marginal band on model fallback; T2 = 15.0% and P >= 0.60
    sug, basis = compute_suggestion(gmp_pct=None, pred_gain=16.5, prob_gt10=0.65)
    assert sug == "APPLY"
    assert ">= T2 (+15.0%) with calibrated P(>10%) >= 60%" in basis

    # Below P threshold -> SKIP
    sug, basis = compute_suggestion(gmp_pct=None, pred_gain=18.0, prob_gt10=0.55)
    assert sug == "SKIP"
    assert "below threshold" in basis

    # In 5-10% range without GMP -> SKIP (model has no marginal band)
    sug, basis = compute_suggestion(gmp_pct=None, pred_gain=8.5, prob_gt10=0.55)
    assert sug == "SKIP"


def test_compute_suggestion_regime_c_missing_data():
    sug, basis = compute_suggestion(gmp_pct=None, pred_gain=None, prob_gt10=None)
    assert sug == "NO SUGGESTION"
    assert "Insufficient data" in basis


def test_format_preview_message():
    msg = format_preview_message(
        company="Zetwerk Manufacturing Business Limited",
        close_date="2026-11-20",
        listing_date="2026-11-25",
        issue_price="120",
        lot_size="100",
        sub_qib=2.5,
        sub_nii=1.8,
        sub_retail=4.2,
        sub_total=3.1,
        sub_as_of="11:45 IST",
        gmp_pct=14.5,
        gmp_source="Investorgain",
        gmp_as_of="2026-11-20 11:30 IST",
        pred_gain=12.5,
        prob_gt10=0.72,
        pi_lower=-2.5,
        pi_upper=27.5,
        suggestion="APPLY",
        suggestion_basis="Observed GMP (+14.5%) >= T1 (+10.0%)",
        n_listed=13,
    )
    assert "🎯 OPI PREVIEW ALERT: Zetwerk Manufacturing Business Limited" in msg
    assert "• Grey Market Premium (GMP): +14.5% (Investorgain, as of 2026-11-20 11:30 IST)" in msg
    assert "• Model PREVIEW Estimate: +12.5% (live subscription; model trained on final figures)" in msg
    assert "💡 Decision Suggestion: APPLY" in msg
    assert "⚠️ Sample Size Notice: n listed = 13 of 30 (Provisional)" in msg
    assert "Decision aid only, not financial advice." in msg


@patch("opi.stage_preview.send_telegram", return_value=True)
def test_preview_stage_logs_to_preview_log_only(mock_send, tmp_path):
    alerts_csv = tmp_path / "alerts.csv"
    preview_csv = tmp_path / "preview_log.csv"
    ensure_alerts_file(alerts_csv)

    candidates = [
        {
            "company": "Gamma Technologies Limited",
            "open_date": "2026-11-18",
            "close_date": "2026-11-20",
            "listing_date": "2026-11-27",
            "status": "BIDDING_OPEN",
            "type": "Mainboard",
            "issue_price": "250",
            "lot_size": "60",
            "sub_qib": 5.5,
            "sub_nii": 3.2,
            "sub_retail": 8.1,
            "sub_total": 6.0,
            "gmp_pct": 18.0,
            "gmp_source": "Chittorgarh",
            "gmp_as_of": "2026-11-20 11:15 IST",
        }
    ]

    # Run preview for today == 2026-11-20
    with patch("scripts.score_ipo.get_market_data", return_value=(2.0, 14.0, 10.0)):
        sent = run_preview_stage(
            candidates=candidates,
            alerts_csv=alerts_csv,
            preview_csv=preview_csv,
            as_of_date="2026-11-20",
        )
    assert len(sent) == 1
    assert sent[0]["company"] == "Gamma Technologies Limited"
    assert sent[0]["suggestion"] == "APPLY"
    assert mock_send.call_count == 1

    # Verify preview_log.csv received the row
    assert preview_csv.exists()
    p_df = pd.read_csv(preview_csv)
    assert len(p_df) == 1
    assert p_df.iloc[0]["company"] == "Gamma Technologies Limited"
    assert p_df.iloc[0]["suggestion"] == "APPLY"

    # Verify real prediction_log.csv was NOT touched
    pred_path = Path("predictions/prediction_log.csv")
    if pred_path.exists():
        real_df = pd.read_csv(pred_path)
        assert not (real_df["company"] == "Gamma Technologies Limited").any()
        assert not (real_df["status"] == "PREVIEW").any()

    # Second trigger on same candidate is idempotent
    mock_send.reset_mock()
    sent_second = run_preview_stage(
        candidates=candidates,
        alerts_csv=alerts_csv,
        preview_csv=preview_csv,
        as_of_date="2026-11-20",
    )
    assert len(sent_second) == 0
    assert mock_send.call_count == 0


def test_preview_vs_forward_smoke():
    res = subprocess.run(
        [sys.executable, "scripts/preview_vs_forward.py"],
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0
    assert "OPI PREVIEW vs FORWARD ESTIMATE ACCURACY" in res.stdout


def test_preview_stage_dry_run_does_not_write_state(tmp_path):
    alerts_csv = tmp_path / "alerts.csv"
    preview_csv = tmp_path / "preview_log.csv"

    candidates = [
        {
            "company": "DryRun Preview Corp",
            "open_date": "2026-11-18",
            "close_date": "2026-11-20",
            "listing_date": "2026-11-27",
            "status": "BIDDING_OPEN",
            "type": "Mainboard",
            "issue_price": "250",
            "lot_size": "60",
            "sub_total": 5.0,
            "gmp_pct": 18.0,
        }
    ]

    with patch("scripts.score_ipo.get_market_data", return_value=(2.0, 14.0, 10.0)):
        sent = run_preview_stage(
            candidates=candidates,
            alerts_csv=alerts_csv,
            preview_csv=preview_csv,
            as_of_date="2026-11-20",
            dry_run=True,
        )
    assert len(sent) == 1
    assert sent[0]["status"] == "DRY_RUN"
    assert not preview_csv.exists(), "preview_log.csv must NOT be written when dry_run=True"
    assert not already_sent("DryRun Preview Corp", "2026-11-20", "preview", csv_path=alerts_csv)


def test_preview_stage_tbd_gmp_and_missing_inputs_regime_c(tmp_path):
    alerts_csv = tmp_path / "alerts.csv"
    preview_csv = tmp_path / "preview_log.csv"

    candidates = [
        {
            "company": "Missing Inputs Limited",
            "open_date": "2026-11-18",
            "close_date": "2026-11-20",
            "listing_date": "2026-11-27",
            "status": "BIDDING_OPEN",
            "type": "Mainboard",
            "issue_price": "TBD",
            "lot_size": "",
            "sub_total": None,
            "gmp_pct": "TBD",
        }
    ]

    with patch("opi.stage_preview.send_telegram", return_value=True) as mock_send:
        sent = run_preview_stage(
            candidates=candidates,
            alerts_csv=alerts_csv,
            preview_csv=preview_csv,
            as_of_date="2026-11-20",
            dry_run=False,
        )
        assert len(sent) == 1
        assert sent[0]["company"] == "Missing Inputs Limited"
        assert sent[0]["suggestion"] == "NO SUGGESTION"

        # Check preview log recorded NO SUGGESTION and no dummy values
        assert preview_csv.exists()
        df = pd.read_csv(preview_csv)
        assert len(df) == 1
        assert df.iloc[0]["suggestion"] == "NO SUGGESTION"
        # issue_price was TBD, not replaced with 100
        assert str(df.iloc[0]["issue_price"]) == "TBD"


def test_get_n_listed_dynamic(tmp_path):
    from opi.stage_preview import get_n_listed

    dummy_log = tmp_path / "prediction_log.csv"
    df = pd.DataFrame(
        [
            {"status": "FORWARD", "actual_gain_pct": "12.5"},
            {"status": "FORWARD", "actual_gain_pct": "0.0"},
            {"status": "FORWARD", "actual_gain_pct": "-5.2"},
            {"status": "FORWARD", "actual_gain_pct": ""},
            {"status": "FORWARD", "actual_gain_pct": "NaN"},
            {"status": "UPCOMING", "actual_gain_pct": "10.0"},
        ]
    )
    df.to_csv(dummy_log, index=False)
    n = get_n_listed(dummy_log)
    assert n == 3

    msg = format_preview_message(
        company="Dynamic Test",
        close_date="2026-11-20",
        listing_date="2026-11-25",
        issue_price="100",
        lot_size="50",
        sub_qib=1.0,
        sub_nii=1.0,
        sub_retail=1.0,
        sub_total=1.0,
        sub_as_of="11:45 IST",
        gmp_pct=10.0,
        gmp_source="Source",
        gmp_as_of="2026-11-20 11:30 IST",
        pred_gain=10.0,
        prob_gt10=0.6,
        pi_lower=0.0,
        pi_upper=20.0,
        suggestion="APPLY",
        suggestion_basis="Test",
        n_listed=n,
    )
    assert "n listed = 3 of 30" in msg


def test_format_preview_message_no_rupee_tbd():
    for raw_price in ("TBD", "tbd", "₹TBD", "", "  ", None):
        msg = format_preview_message(
            company="TBD Price Corp",
            close_date="2026-11-30",
            listing_date="2026-12-03",
            issue_price=raw_price,
            lot_size="TBD",
            sub_qib=0.0,
            sub_nii=None,
            sub_retail="",
            sub_total="TBD",
            sub_as_of="11:45 IST",
            gmp_pct=None,
            gmp_source="Market",
            gmp_as_of="2026-11-30 11:45 IST",
            pred_gain=None,
            prob_gt10=None,
            pi_lower=None,
            pi_upper=None,
            suggestion="NO SUGGESTION",
            suggestion_basis="Insufficient data to compute recommendation",
            n_listed=13,
        )
        assert "₹TBD" not in msg
        assert "₹₹" not in msg
        assert "₹None" not in msg
        assert "💰 Issue Price: TBD" in msg
        assert "• QIB: 0.00x" in msg
        assert "• NII: TBD" in msg
        assert "• Retail: TBD" in msg
        assert "• Total: TBD" in msg

    msg_rupee = format_preview_message(
        company="Rupee Prefixed Corp",
        close_date="2026-11-30",
        listing_date="2026-12-03",
        issue_price="₹191",
        lot_size=78,
        sub_qib=1.77,
        sub_nii=2.98,
        sub_retail=7.31,
        sub_total=3.10,
        sub_as_of="11:45 IST",
        gmp_pct=0.52,
        gmp_source="Investorgain",
        gmp_as_of="2026-11-30 11:40",
        pred_gain=3.5,
        prob_gt10=0.35,
        pi_lower=-19.6,
        pi_upper=26.6,
        suggestion="SKIP",
        suggestion_basis="Observed GMP (+0.5%) below 5.0% minimum threshold",
        n_listed=13,
    )
    assert "₹₹" not in msg_rupee
    assert "₹TBD" not in msg_rupee
    assert "💰 Issue Price: ₹191 (Lot Size: 78 shares = ₹14,898)" in msg_rupee


def test_preview_stage_calls_ingest_with_correct_kwargs_and_preserves_zero_fresh(tmp_path):
    alerts_csv = tmp_path / "alerts.csv"
    preview_csv = tmp_path / "preview_log.csv"
    ensure_alerts_file(alerts_csv)

    candidates = [
        {
            "company": "Foodlink F&B Holdings (India)",
            "open_date": "2026-11-26",
            "close_date": "2026-11-30",
            "listing_date": "2026-12-03",
            "status": "BIDDING_OPEN",
            "type": "Mainboard",
            "overview_url": "https://www.chittorgarh.com/ipo/foodlink-fb-ipo/2588/",
            "sub_url": "https://www.chittorgarh.com/ipo_subscription/foodlink-fb-ipo/2588/",
            "gmp_url": "https://www.investorgain.com/gmp/foodlink-fb-ipo/1234/",
            "issue_price": "",
            "issue_size_cr": "",
        }
    ]

    parsed_payload = {
        "issue_price": 191.0,
        "price_band": "182 - 191",
        "lot_size": 78,
        "issue_size_cr": 360.76,
        "fresh_issue_pct": 0.0,
        "ofs_pct": 100.0,
        "exchange": "BOTH",
        "sub_qib": 1.77,
        "sub_nii": 2.98,
        "sub_retail": 7.31,
        "sub_total": 3.1,
        "gmp_pct": 0.52,
        "gmp_as_of_date": "2026-11-30 11:40",
    }

    mock_score_res = {
        "predicted_gain_pct": 4.2,
        "prob_gt10": 0.35,
        "conformal_interval_80": [-18.93, 27.33],
    }

    with patch("opi.ingest.ingest_ipo_data", return_value=parsed_payload) as mock_ingest, \
         patch("scripts.score_ipo.get_market_data", return_value=(2.0, 14.0, 10.0)), \
         patch("opi.stage_preview.score_ipo", return_value=mock_score_res) as mock_score, \
         patch("opi.stage_preview.send_telegram", return_value=True) as mock_send:
        sent = run_preview_stage(
            candidates=candidates,
            alerts_csv=alerts_csv,
            preview_csv=preview_csv,
            as_of_date="2026-11-30",
        )

    assert len(sent) == 1
    assert sent[0]["suggestion"] == "SKIP"

    mock_ingest.assert_called_once_with(
        company="Foodlink F&B Holdings (India)",
        listing_date="2026-12-03",
        close_date="2026-11-30",
        overview_url="https://www.chittorgarh.com/ipo/foodlink-fb-ipo/2588/",
        subscription_url="https://www.chittorgarh.com/ipo_subscription/foodlink-fb-ipo/2588/",
        gmp_url="https://www.investorgain.com/gmp/foodlink-fb-ipo/1234/",
        save_evidence=False,
    )

    mock_score.assert_called_once()
    scored_features = mock_score.call_args[0][0]
    assert scored_features["fresh_issue_pct"] == 0.0
    assert scored_features["ofs_pct"] == 100.0
    assert scored_features["exchange"] == "BOTH"
    assert scored_features["issue_price"] == 191.0
    assert scored_features["lot_size"] == 78
    assert scored_features["issue_size_cr"] == 360.76

    mock_send.assert_called_once()
    msg = mock_send.call_args[0][0]
    assert "2026-11-30 11:40" in msg
    assert "₹191" in msg
    assert "₹TBD" not in msg
    assert "Decision Suggestion: SKIP" in msg


def test_preview_stage_derives_sub_url_and_preserves_zero_subs_and_ofs(tmp_path):
    alerts_csv = tmp_path / "alerts.csv"
    preview_csv = tmp_path / "preview_log.csv"
    ensure_alerts_file(alerts_csv)

    candidates = [
        {
            "company": "Pure Fresh Zero Sub Corp",
            "open_date": "2026-11-28",
            "close_date": "2026-11-30",
            "listing_date": "",
            "status": "BIDDING_OPEN",
            "type": "Mainboard",
            "overview_url": "https://www.chittorgarh.com/ipo/pure-fresh-corp/9999/",
            "sub_url": "",
            "gmp_url": "https://www.investorgain.com/gmp/pure-fresh-corp/9999/",
            "issue_price": "TBD",
            "lot_size": "TBD",
            "issue_size_cr": "TBD",
            "exchange": "TBD",
        }
    ]

    parsed_payload = {
        "issue_price": 250.0,
        "lot_size": 60,
        "issue_size_cr": 500.0,
        "fresh_issue_pct": 100.0,
        "ofs_pct": 0.0,
        "exchange": "NSE",
        "sub_qib": 0.0,
        "sub_nii": 0.0,
        "sub_retail": 0.0,
        "sub_total": 0.0,
        "gmp_pct": 0.0,
        "gmp_as_of_date": "2026-11-30 11:30",
    }

    mock_score_res = {
        "predicted_gain_pct": 2.0,
        "prob_gt10": 0.25,
        "conformal_interval_80": [-20.0, 20.0],
    }

    with patch("opi.ingest.ingest_ipo_data", return_value=parsed_payload) as mock_ingest, \
         patch("scripts.score_ipo.get_market_data", return_value=(1.5, 13.5, 8.0)), \
         patch("opi.stage_preview.score_ipo", return_value=mock_score_res) as mock_score, \
         patch("opi.stage_preview.send_telegram", return_value=True) as mock_send:
        sent = run_preview_stage(
            candidates=candidates,
            alerts_csv=alerts_csv,
            preview_csv=preview_csv,
            as_of_date="2026-11-30",
        )

    assert len(sent) == 1
    assert sent[0]["suggestion"] == "SKIP"

    mock_ingest.assert_called_once_with(
        company="Pure Fresh Zero Sub Corp",
        listing_date="2026-11-30",
        close_date="2026-11-30",
        overview_url="https://www.chittorgarh.com/ipo/pure-fresh-corp/9999/",
        subscription_url="https://www.chittorgarh.com/ipo_subscription/pure-fresh-corp/9999/",
        gmp_url="https://www.investorgain.com/gmp/pure-fresh-corp/9999/",
        save_evidence=False,
    )

    scored_features = mock_score.call_args[0][0]
    assert scored_features["fresh_issue_pct"] == 100.0
    assert scored_features["ofs_pct"] == 0.0
    assert scored_features["sub_qib"] == 0.0
    assert scored_features["sub_nii"] == 0.0
    assert scored_features["sub_retail"] == 0.0
    assert scored_features["sub_total"] == 0.0
    assert scored_features["gmp_pct"] == 0.0
    assert scored_features["exchange"] == "NSE"

    msg = mock_send.call_args[0][0]
    assert "Expected Listing: TBD" in msg
    assert "• QIB: 0.00x" in msg
    assert "• NII: 0.00x" in msg
    assert "• Retail: 0.00x" in msg
    assert "• Total: 0.00x" in msg
    assert "+0.0% (Market, as of 2026-11-30 11:30)" in msg


def test_preview_stage_end_to_end_no_evidence_files_created(tmp_path, monkeypatch):
    from unittest.mock import MagicMock

    alerts_csv = tmp_path / "alerts.csv"
    preview_csv = tmp_path / "preview_log.csv"
    ensure_alerts_file(alerts_csv)
    monkeypatch.setattr("opi.ingest.ROOT_DIR", tmp_path)

    overview_html = """
    <table>
      <tr><td>Price Band</td><td>₹182 to ₹191</td></tr>
      <tr><td>Lot Size</td><td>78 Shares</td></tr>
      <tr><td>Total Issue Size</td><td>1,88,88,000 shares (agg. up to ₹ 360.76 Cr)</td></tr>
      <tr><td>Sale Type</td><td>OFS only</td></tr>
      <tr><td>Offer for Sale</td><td>₹ 360.76 Cr</td></tr>
      <tr><td>Listing At</td><td>BSE, NSE</td></tr>
    </table>
    """
    sub_html = """
    <table>
      <tr><th>Category</th><th>Subscription (x)</th></tr>
      <tr><td>QIB</td><td>1.77</td></tr>
      <tr><td>NII</td><td>2.98</td></tr>
      <tr><td>Retail</td><td>7.31</td></tr>
      <tr><td>Total**</td><td>3.10</td></tr>
    </table>
    """
    gmp_html = """
    <table>
      <tr><th>GMP Date</th><th>GMP</th><th>Est</th></tr>
      <tr><td>30-Nov 11:40Sub: 3.10xC</td><td>₹1(0.52%)</td><td>₹192</td></tr>
    </table>
    """

    def fake_get(url, headers=None, timeout=15):
        resp = MagicMock()
        resp.status_code = 200
        if "ipo_subscription" in url:
            resp.text = sub_html
        elif "investorgain.com" in url:
            resp.text = gmp_html
        else:
            resp.text = overview_html
        return resp

    candidates = [
        {
            "company": "Foodlink F&B Holdings (India)",
            "open_date": "2026-11-26",
            "close_date": "2026-11-30",
            "listing_date": "2026-12-03",
            "status": "BIDDING_OPEN",
            "type": "Mainboard",
            "overview_url": "https://www.chittorgarh.com/ipo/foodlink-fb-ipo/2588/",
            "sub_url": "",
            "gmp_url": "https://www.investorgain.com/gmp/foodlink-fb-ipo/1234/",
            "issue_price": "",
            "issue_size_cr": "",
        }
    ]

    with patch("opi.ingest.requests.get", side_effect=fake_get), \
         patch("scripts.score_ipo.get_market_data", return_value=(2.0, 14.0, 10.0)), \
         patch("opi.stage_preview.score_ipo", return_value={"predicted_gain_pct": 4.2, "prob_gt10": 0.35, "conformal_interval_80": [-18.9, 27.3]}) as mock_score, \
         patch("opi.stage_preview.send_telegram", return_value=True) as mock_send:
        sent = run_preview_stage(
            candidates=candidates,
            alerts_csv=alerts_csv,
            preview_csv=preview_csv,
            as_of_date="2026-11-30",
        )

    assert len(sent) == 1
    assert not (tmp_path / "data" / "evidence").exists()
    scored_features = mock_score.call_args[0][0]
    assert scored_features["fresh_issue_pct"] == 0.0
    assert scored_features["ofs_pct"] == 100.0
    assert scored_features["exchange"] == "BOTH"
    msg = mock_send.call_args[0][0]
    assert "2026-11-30 11:40" in msg
    assert "₹191" in msg
    assert "₹TBD" not in msg


def test_preview_stage_fresh_pct_alias_and_missing_scoring_defaults(tmp_path):
    alerts_csv = tmp_path / "alerts.csv"
    preview_csv = tmp_path / "preview_log.csv"
    ensure_alerts_file(alerts_csv)

    candidates = [
        {
            "company": "Alias And Defaults Corp",
            "open_date": "2026-11-28",
            "close_date": "2026-11-30",
            "listing_date": "2026-12-03",
            "status": "BIDDING_OPEN",
            "type": "Mainboard",
            "issue_price": "200",
            "lot_size": "50",
            "sub_total": 2.5,
            "fresh_pct": 0.0,
            "ofs_pct": "TBD",
            "issue_size_cr": "",
            "exchange": "",
            "gmp_pct": 6.5,
        }
    ]

    mock_score_res = {
        "predicted_gain_pct": 7.0,
        "prob_gt10": 0.45,
        "conformal_interval_80": [-15.0, 29.0],
    }

    with patch("scripts.score_ipo.get_market_data", return_value=(2.0, 14.0, 10.0)), \
         patch("opi.stage_preview.score_ipo", return_value=mock_score_res) as mock_score, \
         patch("opi.stage_preview.send_telegram", return_value=True):
        sent = run_preview_stage(
            candidates=candidates,
            alerts_csv=alerts_csv,
            preview_csv=preview_csv,
            as_of_date="2026-11-30",
        )

    assert len(sent) == 1
    scored_features = mock_score.call_args[0][0]
    assert scored_features["fresh_issue_pct"] == 0.0
    assert scored_features["ofs_pct"] == 50.0
    assert scored_features["issue_size_cr"] == 500.0
    assert scored_features["exchange"] == "BOTH"
    assert scored_features["sub_qib"] == 0.0
    assert scored_features["sub_nii"] == 0.0
    assert scored_features["sub_retail"] == 0.0
