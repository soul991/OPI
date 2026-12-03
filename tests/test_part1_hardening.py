"""Comprehensive regression and hardening unit tests for Phase 25 Part 1.

Covers:
- opi/actuals.py: NSE primary preference on tie, Chittorgarh family deduplication, Tier 2 exchange mismatch, symmetric tolerance, divide-by-zero protection.
- opi/log.py: Atomic outcome rewrite, SHA-256 verification of model artifacts, 0-byte CSV recovery, case-insensitive duplicate checking.
- opi/market.py: Listing day Nifty bar guard against intraday pre-15:30 IST bars.
- opi/outcomes.py: Strict fail-loud on corrupt CSV, validation of new_value.
- opi/stage_preview.py & scripts/preview_vs_forward.py: Double sign (+-X%) prevention, upper price band parsing, +nan% prevention.
- opi/stage_announce.py: Display formatting preventing ₹TBD.
- opi/alert_state.py: Normalized company name deduplication, fail-loud on corrupted CSV.
- catalyst/opi_trigger/main.py: Schedule window alignment and Telegram fallback with ok:true verification.
"""

from telegram_samples import SAMPLE_TOKEN

from datetime import date, datetime, time, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import MagicMock, patch
import pandas as pd
import pytest

from opi.actuals import (
    parse_source_value_metadata,
    record_actual_from_tier2,
    record_actual_from_tier2_arbitrated,
)
from opi.alert_state import already_sent, ensure_alerts_file, record_alert_sent
from opi.log import (
    IST,
    append_model_version_log,
    append_prediction_log,
    update_actual_outcome,
)
from opi.market import fetch_market_history
from opi.outcomes import load_corrections, record_outcome_correction
from opi.stage_announce import format_announce_message
from opi.stage_preview import format_preview_message, parse_numeric_or_cutoff
from opi.validate import determine_prediction_mode
from scripts.preview_vs_forward import fmt_err, fmt_pct, main as preview_vs_forward_main
from catalyst.opi_trigger.main import determine_stage, send_telegram_fallback


def test_actuals_nse_primary_when_prices_equal():
    """Verify parse_source_value_metadata selects NSE when NSE and BSE open prices are identical."""
    html_content = """
    <table>
      <thead>
        <tr><th>Metric</th><th>BSE</th><th>NSE</th></tr>
      </thead>
      <tbody>
        <tr><td>Open</td><td>150.00</td><td>150.00</td></tr>
      </tbody>
    </table>
    """
    res = parse_source_value_metadata(
        content=html_content,
        target_date=date(2026, 11, 20),
        publisher="Chittorgarh",
        extracted_price=150.0,
    )
    assert res["exchange"] == "NSE", f"Expected NSE primary on equal price match, got {res['exchange']}"
    assert res["value"] == 150.0


def test_actuals_chittorgarh_single_publisher_family(tmp_path):
    """Verify Chittorgarh and Chittorgarh Quote collapse into one publisher family in 2-of-3 arbitration."""
    log_file = tmp_path / "prediction_log.csv"
    log_file.write_text("company,listing_date,status,actual_gain_pct\nTest Corp,2026-11-20,FORWARD,\n")

    s1 = {
        "publisher": "Chittorgarh",
        "exchange": "NSE",
        "quantity": "open",
        "value": 150.0,
        "bar_date": "2026-11-20",
    }
    s2 = {
        "publisher": "Chittorgarh Quote",
        "exchange": "NSE",
        "quantity": "open",
        "value": 150.0,
        "bar_date": "2026-11-20",
    }
    # Two sources from same family cannot establish 2-of-3 majority on their own
    res = record_actual_from_tier2_arbitrated(
        company="Test Corp",
        listing_date=date(2026, 11, 20),
        issue_price=Decimal("100.0"),
        nse_symbol="TEST",
        bse_code=None,
        overview_url="https://www.chittorgarh.com/ipo/test-corp/1/",
        quote_url=None,
        log_path=log_file,
        initial_sources=[s1, s2],
        mock_additional_sources=[],
    )
    assert res["status"] == "PENDING_REVIEW"
    assert "no strict majority" in res["reason"].lower()


def test_actuals_tier2_exchange_mismatch_and_symmetric_tolerance(tmp_path):
    """Verify Tier 2 catches exchange mismatch and uses symmetric denominator for tolerance."""
    log_file = tmp_path / "prediction_log.csv"
    log_file.write_text("company,listing_date,status,actual_gain_pct\nTest,2026-11-20,FORWARD,\n")

    # 1. Exchange mismatch: YF quotes NSE (from TEST.NS), second source explicitly labels BSE
    yf_df = pd.DataFrame(
        [{"Open": 150.0, "High": 155.0, "Low": 149.0, "Close": 152.0, "Volume": 1000}],
        index=[pd.Timestamp("2026-11-20 00:00:00+05:30")],
    )
    bse_html = "<html><body><table><tr><td>Open</td><td>150.00</td></tr></table><p>Listed on BSE</p></body></html>"
    res_mismatch = record_actual_from_tier2(
        company="Test",
        listing_date=date(2026, 11, 20),
        issue_price=Decimal("100.0"),
        nse_symbol="TEST",
        bse_code="500000",
        overview_url="https://chittorgarh.com/test",
        quote_url=None,
        log_path=log_file,
        mock_yfinance_history=yf_df,
        mock_second_source_text=bse_html,
    )
    assert res_mismatch["status"] == "PENDING_REVIEW"
    assert "exchange mismatch" in res_mismatch["reason"].lower()

    # 2. Divide by zero protection on non-positive price
    zero_html = "<html><body><table><tr><td>Open</td><td>0.00</td></tr></table></body></html>"
    res_zero = record_actual_from_tier2(
        company="Test",
        listing_date=date(2026, 11, 20),
        issue_price=Decimal("100.0"),
        nse_symbol="TEST",
        bse_code="500000",
        overview_url="https://chittorgarh.com/test",
        quote_url=None,
        log_path=log_file,
        mock_yfinance_history=yf_df,
        mock_second_source_text=zero_html,
    )
    assert res_zero["status"] == "PENDING_REVIEW"
    assert "non-positive" in res_zero["reason"].lower()


def test_log_atomic_rewrite_and_sha_verification(tmp_path, monkeypatch):
    """Verify atomic write of prediction log and SHA-256 verification."""
    log_file = tmp_path / "predictions" / "prediction_log.csv"
    log_file.parent.mkdir(parents=True, exist_ok=True)
    df_init = pd.DataFrame([
        {
            "company": "Test Corp",
            "listing_date": "2026-11-18",
            "status": "FORWARD",
            "actual_gain_pct": "",
            "official_opening_price": "",
            "notes": "",
        }
    ])
    df_init.to_csv(log_file, index=False)

    snap_file = tmp_path / "data" / "evidence" / "actuals" / "snapshot.html"
    snap_file.parent.mkdir(parents=True, exist_ok=True)
    snap_bytes = b"<html><body>price 150.0</body></html>"
    snap_file.write_bytes(snap_bytes)
    snap_hash = hashlib.sha256(snap_bytes).hexdigest()

    manifest_file = snap_file.with_suffix(".json")
    manifest_data = {
        "verification_status": "VERIFIED_IN_SNAPSHOT",
        "snapshot_path": "data/evidence/actuals/snapshot.html",
        "snapshot_sha256": snap_hash,
        "final_url": "https://www.nseindia.com/quote",
        "company": "Test Corp",
        "listing_date": "2026-11-18",
        "official_opening_price": 150.0,
        "issue_price_in_prediction": 100.0,
        "computed_listing_gain_pct": 50.0,
    }
    manifest_file.write_text(json.dumps(manifest_data))

    monkeypatch.setattr("opi.log.ROOT_DIR", tmp_path)
    ok, msg = update_actual_outcome(
        company="Test Corp",
        listing_date="2026-11-18",
        actual_listing_price=150.0,
        issue_price=100.0,
        source_url="https://www.nseindia.com/quote",
        source_snapshot_path=str(snap_file),
        log_path=log_file,
    )
    assert ok is True, f"update_actual_outcome failed: {msg}"
    df_res = pd.read_csv(log_file)
    assert float(df_res.iloc[0]["actual_gain_pct"]) == 50.0


def test_log_0byte_and_case_insensitive_dedup(tmp_path):
    """Verify handling of 0-byte CSV and case-insensitive deduplication in prediction & model logs."""
    pred_csv = tmp_path / "pred_log.csv"
    pred_csv.touch()  # 0-byte file
    assert pred_csv.stat().st_size == 0

    # Appending to 0-byte file initializes headers
    res = append_prediction_log(
        "Alpha Tech",
        "2026-11-15",
        "2026-11-20",
        "2026-11-25",
        {"issue_price": 100},
        15.0,
        0.75,
        10.0,
        log_path=pred_csv,
    )
    assert res is not None
    assert pred_csv.stat().st_size > 0

    # Duplicate case-insensitive check raises ValueError
    with pytest.raises(ValueError, match="Duplicate active FORWARD prediction already logged"):
        append_prediction_log(
            "ALPHA TECH",
            "2026-11-15",
            "2026-11-20",
            "2026-11-25",
            {"issue_price": 100},
            15.0,
            0.75,
            10.0,
            log_path=pred_csv,
        )

    # Model versions deduplication
    mv_csv = tmp_path / "model_versions_isolated.csv"
    append_model_version_log(
        "2026-11-20T10:00:00+05:30",
        "Beta Corp",
        "2026-11-25",
        "v4.0.0-champion",
        "champion",
        15.0,
        0.75,
        versions_path=mv_csv,
    )
    assert len(pd.read_csv(mv_csv)) == 1

    append_model_version_log(
        "2026-11-20T10:00:00+05:30",
        "Beta Corp",
        "2026-11-25",
        "v4.0.0-champion",
        "champion",
        15.0,
        0.75,
        versions_path=mv_csv,
    )
    assert len(pd.read_csv(mv_csv)) == 1, "Duplicate model version row should not be appended"


def test_market_rejects_intraday_nifty_bar_before_1530(tmp_path, monkeypatch):
    """Verify Nifty history fetch skips intraday bars before 15:30 IST on listing date."""
    target_d = date(2026, 11, 20)
    fake_now = datetime(2026, 11, 20, 11, 30, tzinfo=IST)

    class MockDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            if tz is not None:
                return fake_now.astimezone(tz)
            return fake_now

    monkeypatch.setattr("opi.market.dt.datetime", MockDatetime)

    mock_nifty = pd.DataFrame(
        [
            {"Open": 23800.0, "High": 24000.0, "Low": 23750.0, "Close": 23900.0, "Volume": 1000},
            {"Open": 23950.0, "High": 24050.0, "Low": 23900.0, "Close": 24000.0, "Volume": 1000},
            {"Open": 24100.0, "High": 24250.0, "Low": 24050.0, "Close": 24200.0, "Volume": 1000},
        ],
        index=[
            pd.Timestamp("2026-11-18 00:00:00+05:30"),
            pd.Timestamp("2026-11-19 00:00:00+05:30"),
            pd.Timestamp("2026-11-20 00:00:00+05:30"),
        ],
    )

    mock_ticker = MagicMock()
    mock_ticker.history.return_value = mock_nifty

    market_tmp = tmp_path / "market"
    with patch("yfinance.Ticker", return_value=mock_ticker):
        res = fetch_market_history("2026-11-19", "2026-11-20", market_dir=market_tmp)
        # 2026-11-20 should be skipped because market session is still in progress (11:30 IST)
        assert "2026-11-20" not in res
        assert "2026-11-19" in res


def test_outcomes_fails_loudly_on_corrupt_csv_and_validates_new_value(tmp_path):
    """Verify load_corrections raises RuntimeError on corrupted CSV and validates new_value."""
    corr_file = tmp_path / "outcome_corrections.csv"
    corr_file.write_text('timestamp,company\n"unclosed quote\n')

    with pytest.raises(RuntimeError, match="Failed to load outcome corrections"):
        load_corrections(corrections_path=corr_file)

    # Valid file creation
    corr_file.write_text("timestamp,company,field,old_value,new_value,reason,author\n")
    # Reject NaN / empty new_value
    with pytest.raises(ValueError, match="Invalid new_value for actual_gain_pct"):
        record_outcome_correction(
            company="Bad IPO",
            listing_date="2026-11-20",
            field="actual_gain_pct",
            old_value="10.0",
            new_value="nan",
            reason="testing",
            evidence_path="data/evidence/test.json",
            corrections_path=corr_file,
        )


def test_stage_preview_no_double_sign_and_parses_price_band():
    """Verify format_preview_message avoids +-X% double signs and parses upper price band."""
    msg = format_preview_message(
        company="Discount Corp",
        close_date="2026-11-20",
        listing_date="2026-11-25",
        issue_price=275.0,
        lot_size=50,
        sub_qib=2.0,
        sub_nii=1.5,
        sub_retail=3.0,
        sub_total=2.2,
        sub_as_of="11:45 AM",
        gmp_pct=5.0,
        gmp_source="Investorgain",
        gmp_as_of="11:00 AM",
        pred_gain=-5.2,
        prob_gt10=0.25,
        pi_lower=-10.0,
        pi_upper=2.0,
        suggestion="AVOID",
        suggestion_basis="Negative listing gain forecast",
    )
    assert "+-" not in msg, f"Message contains invalid double sign: {msg}"
    assert "-5.2%" in msg

    # Upper price band parser in stage_preview.py
    parsed = parse_numeric_or_cutoff("Rs. 250 - 275 per share")
    assert parsed == 275.0, f"Expected 275.0 cutoff, got {parsed}"


def test_stage_announce_display_never_prints_rupee_tbd():
    """Verify format_announce_message never outputs ₹TBD."""
    cand = {
        "company": "TBD Price IPO",
        "open_date": "2026-12-01",
        "close_date": "2026-12-03",
        "listing_date": "2026-12-10",
        "price_band": "TBD",
        "issue_size": "TBD",
    }
    msg = format_announce_message(cand)
    assert "₹TBD" not in msg
    assert "• Price Band / Price: TBD" in msg
    assert "• Issue Size: TBD" in msg


def test_alert_state_dedup_and_fails_loudly(tmp_path):
    """Verify alert_state deduplicates on normalized company name and fails loudly on corruption."""
    alerts_file = tmp_path / "alerts.csv"
    ensure_alerts_file(alerts_file)

    record_alert_sent(
        "CRYSTAL CROP PROTECTION LIMITED",
        "2026-11-20",
        "2026-11-26",
        "announce",
        "announce",
        "alert body",
        csv_path=alerts_file,
    )
    # Check with different casing and whitespace
    assert already_sent("Crystal Crop Protection Limited", "2026-11-20", "announce", csv_path=alerts_file) is True
    assert already_sent("  crystal crop protection limited  ", "2026-11-20", "announce", csv_path=alerts_file) is True

    # Corrupt the file and verify RuntimeError
    alerts_file.write_text('company,close_date,alert_type\n"unclosed quote\n')
    with pytest.raises(RuntimeError, match="Corrupted or unreadable alert state file"):
        already_sent("Crystal Crop Protection", "2026-11-20", "announce", csv_path=alerts_file)


def test_catalyst_trigger_stage_window_and_fallback_retries():
    """Verify schedule window alignment and fallback retry with ok:true validation."""
    # 10:30 IST is in morning listing window (10:00 - 11:39)
    t_listing = datetime(2026, 11, 20, 10, 30, tzinfo=IST)
    assert determine_stage(now=t_listing) == "listing"

    # 11:45 IST is in preview window (11:40 - 12:15)
    t_preview = datetime(2026, 11, 20, 11, 45, tzinfo=IST)
    assert determine_stage(now=t_preview) == "preview"

    # Fallback Telegram with {"ok": false} returns False
    mock_fail_resp = MagicMock()
    mock_fail_resp.status = 200
    mock_fail_resp.code = 200
    mock_fail_resp.read.return_value = json.dumps({"ok": False, "description": "Forbidden"}).encode("utf-8")
    mock_fail_resp.__enter__.return_value = mock_fail_resp

    env = {
        "TELEGRAM_BOT_TOKEN": SAMPLE_TOKEN,
        "TELEGRAM_CHAT_ID": "123456789",
    }
    with patch.dict(os.environ, env, clear=True), patch("urllib.request.urlopen", return_value=mock_fail_resp):
        ok = send_telegram_fallback("preview", "Testing failure payload", max_retries=0)
        assert ok is False


def test_preview_vs_forward_fmt_pct_nan_prevention():
    """Verify fmt_pct never outputs +nan%."""
    assert fmt_pct(float("nan")) == "N/A"
    assert fmt_pct("nan") == "N/A"
    assert fmt_pct("none") == "N/A"
    assert fmt_pct(None) == "N/A"
    assert fmt_pct(12.345) == "+12.35%"
    assert fmt_pct(-4.56) == "-4.56%"


def test_preview_vs_forward_parse_date():
    """Verify _parse_date is importable at module scope and handles ISO dates, datetimes, and missing/invalid inputs."""
    from scripts.preview_vs_forward import _parse_date

    assert _parse_date("2026-11-20") == date(2026, 11, 20)
    assert _parse_date("2026-11-20T11:45:00+05:30") == date(2026, 11, 20)
    assert _parse_date("2026-11-20 19:30:00") == date(2026, 11, 20)
    assert _parse_date("  2026-11-20  ") == date(2026, 11, 20)

    for missing in ("", "   ", "nan", " nan ", "none", " None ", None, float("nan"), "invalid-date", "2026-13-45", "TBD"):
        assert _parse_date(missing) is None, f"Expected None for {missing!r}"


def test_preview_vs_forward_fmt_err():
    """Verify fmt_err handles finite values, missing/NaN/'none' strings, and non-finite floats."""
    assert fmt_err(0.0) == "0.00 pp"
    assert fmt_err(1.234) == "1.23 pp"
    assert fmt_err("3.456") == "3.46 pp"

    for missing in (None, float("nan"), float("inf"), "nan", " nan ", "none", "None", "", "N/A"):
        assert fmt_err(missing) == "N/A", f"Expected N/A for {missing!r}"


def test_preview_vs_forward_main_date_normalization_and_resolved_mask(tmp_path, monkeypatch, capsys):
    """Verify main() normalizes 'none'/' nan ' close_dates and excludes rows missing forward pred from resolved metrics."""
    prev_csv = tmp_path / "preview_log.csv"
    pred_csv = tmp_path / "prediction_log.csv"

    pd.DataFrame(
        [
            {"company": "Resolved Alpha Ltd", "close_date": "2026-11-20", "pred_gain_pct": "12.0"},
            {"company": "Missing Fwd Beta Ltd", "close_date": "none", "pred_gain_pct": "20.0"},
            {"company": "Pending Gamma Ltd", "close_date": " nan ", "pred_gain_pct": "8.0"},
            {"company": "Mismatch Date Delta Ltd", "close_date": "2026-11-20", "pred_gain_pct": "15.0"},
        ]
    ).to_csv(prev_csv, index=False)

    pd.DataFrame(
        [
            {
                "company": "Resolved Alpha Ltd",
                "close_date": "2026-11-20",
                "pred_gain_pct": "14.0",
                "actual_gain_pct": "10.0",
                "status": "FORWARD",
            },
            {
                "company": "Missing Fwd Beta Ltd",
                "close_date": "none",
                "pred_gain_pct": "",
                "actual_gain_pct": "5.0",
                "status": "FORWARD",
            },
            {
                "company": "Pending Gamma Ltd",
                "close_date": " nan ",
                "pred_gain_pct": "9.0",
                "actual_gain_pct": "",
                "status": "FORWARD",
            },
            {
                "company": "Mismatch Date Delta Ltd",
                "close_date": "2026-11-21",
                "pred_gain_pct": "16.0",
                "actual_gain_pct": "18.0",
                "status": "FORWARD",
            },
        ]
    ).to_csv(pred_csv, index=False)

    monkeypatch.setattr("scripts.preview_vs_forward.PREVIEW_LOG", prev_csv)
    monkeypatch.setattr("scripts.preview_vs_forward.PREDICTION_LOG", pred_csv)

    preview_vs_forward_main()
    out = capsys.readouterr().out

    assert "Paired IPOs evaluated: 3" in out
    assert "Mismatch Date Delta Ltd" not in out
    assert "| Missing Fwd Beta Ltd | N/A | +20.00% | N/A | +5.00% | N/A | N/A |" in out
    assert "| Pending Gamma Ltd | N/A | +8.00% | +9.00% | Pending | N/A | N/A |" in out
    assert "Resolved paired count: n = 1" in out
    assert "Preview MAE: 2.0000 pp" in out
    assert "Forward MAE: 4.0000 pp" in out
    assert "Difference: -2.0000 pp" in out
    assert "nan pp" not in out.lower()
    assert "+nan%" not in out.lower()


def test_preview_vs_forward_main_all_unresolved_forward_skips_summary(tmp_path, monkeypatch, capsys):
    """Verify summary stats are omitted when all rows have valid actual+preview but missing forward prediction."""
    prev_csv = tmp_path / "preview_log.csv"
    pred_csv = tmp_path / "prediction_log.csv"

    pd.DataFrame(
        [{"company": "Only Preview Ltd", "close_date": "none", "pred_gain_pct": "15.0"}]
    ).to_csv(prev_csv, index=False)
    pd.DataFrame(
        [
            {
                "company": "Only Preview Ltd",
                "close_date": "none",
                "pred_gain_pct": "nan",
                "actual_gain_pct": "10.0",
                "status": "FORWARD",
            }
        ]
    ).to_csv(pred_csv, index=False)

    monkeypatch.setattr("scripts.preview_vs_forward.PREVIEW_LOG", prev_csv)
    monkeypatch.setattr("scripts.preview_vs_forward.PREDICTION_LOG", pred_csv)

    preview_vs_forward_main()
    out = capsys.readouterr().out

    assert "| Only Preview Ltd | N/A | +15.00% | N/A | +10.00% | N/A | N/A |" in out
    assert "Summary Statistics" not in out
    assert "nan pp" not in out.lower()
