"""Unit tests for Phase 9 validation, mainboard discipline, and PREVIEW vs FORWARD gating."""

from datetime import datetime, date, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch
import numpy as np
import pandas as pd
import pytest
from opi.validate import (
    validate_mainboard_eligibility,
    determine_prediction_mode,
    validate_candidate_for_forward_logging,
    validate_timing_and_leakage,
    validate_ipo_features,
)


def test_mainboard_eligibility_enforcement():
    """Ensure non-mainboard (SME, FPO, rights issue) or tiny issues are strictly rejected."""
    # 1. SME in company name
    cand_sme_name = {"company": "Acme Widgets SME Limited", "issue_size_cr": 45.0, "exchange": "BSE"}
    ok, issues = validate_mainboard_eligibility(cand_sme_name)
    assert ok is False
    assert any("sme" in iss.lower() for iss in issues)

    # 2. SME in exchange
    cand_sme_exch = {"company": "Zenith Dynamics Limited", "issue_size_cr": 50.0, "exchange": "NSE SME"}
    ok, issues = validate_mainboard_eligibility(cand_sme_exch)
    assert ok is False
    assert any("sme" in iss.lower() for iss in issues)

    # 3. Micro issue below 25 Cr
    cand_tiny = {"company": "Micro Tech Limited", "issue_size_cr": 14.5, "exchange": "BSE"}
    ok, issues = validate_mainboard_eligibility(cand_tiny)
    assert ok is False
    assert any("below standard mainboard threshold" in iss.lower() for iss in issues)

    # 4. Valid mainboard IPO
    cand_valid = {"company": "Bharat Heavy Infra Limited", "issue_size_cr": 850.0, "exchange": "BOTH"}
    ok, issues = validate_mainboard_eligibility(cand_valid)
    assert ok is True
    assert len(issues) == 0


def test_determine_prediction_mode_gating():
    """Ensure predictions scored before bidding close are PREVIEW only and cannot be FORWARD."""
    today = date.today()
    tomorrow = today + timedelta(days=1)
    next_week = today + timedelta(days=6)

    # 1. Scored while bidding is ongoing (close date is tomorrow)
    mode, reasons = determine_prediction_mode(
        close_date_str=tomorrow.isoformat(),
        listing_date_str=next_week.isoformat(),
        scored_at_str=datetime.now().isoformat()
    )
    assert mode == "PREVIEW"
    assert "PREVIEW mode only" in reasons[0]

    # 2. Interim day 1/2 notes force PREVIEW mode even if dates are past
    mode, reasons = determine_prediction_mode(
        close_date_str=(today - timedelta(days=2)).isoformat(),
        listing_date_str=next_week.isoformat(),
        scored_at_str=datetime.now().isoformat(),
        notes="Day 1 live bidding tracking"
    )
    assert mode == "PREVIEW"

    # 3. Post-bidding close before listing date is FORWARD_ELIGIBLE
    close_yesterday = today - timedelta(days=1)
    mode, reasons = determine_prediction_mode(
        close_date_str=close_yesterday.isoformat(),
        listing_date_str=next_week.isoformat(),
        scored_at_str=datetime.now().isoformat()
    )
    assert mode == "FORWARD_ELIGIBLE"

    # 4. Post-listing is INVALID
    past_listing = today - timedelta(days=1)
    mode, reasons = determine_prediction_mode(
        close_date_str=(today - timedelta(days=4)).isoformat(),
        listing_date_str=past_listing.isoformat(),
        scored_at_str=datetime.now().isoformat()
    )
    assert mode == "INVALID"


def test_validate_candidate_for_forward_logging_rejection():
    """Verify that validate_candidate_for_forward_logging blocks PREVIEW and SME candidates."""
    today = date.today()
    tomorrow = today + timedelta(days=1)
    next_week = today + timedelta(days=6)

    # PREVIEW candidate cannot be logged as FORWARD
    preview_cand = {
        "company": "Live Bidding Candidate",
        "close_date": tomorrow.isoformat(),
        "listing_date": next_week.isoformat(),
        "issue_size_cr": 400.0,
        "lot_size": 30,
        "sub_qib": 2.5,
        "sub_nii": 1.2,
        "sub_retail": 1.8,
        "sub_total": 2.0,
        "exchange": "NSE"
    }
    ok, issues = validate_candidate_for_forward_logging(preview_cand)
    assert ok is False
    assert any("preview" in iss.lower() for iss in issues)


def test_forward_gate_rejects_pre_close_ipo():
    """Phase 22: Forward gate rejects candidate scored before bidding close (pre-close IPO)."""
    today = date.today()
    tomorrow = today + timedelta(days=1)
    next_week = today + timedelta(days=5)

    cand = {
        "company": "Pre Close Test Corp",
        "close_date": tomorrow.isoformat(),
        "listing_date": next_week.isoformat(),
        "issue_size_cr": 250.0,
        "lot_size": 25,
        "sub_qib": 3.0,
        "sub_nii": 2.0,
        "sub_retail": 1.5,
        "sub_total": 2.2,
        "exchange": "BOTH",
        "scored_at": f"{today.isoformat()}T12:00:00",
    }
    ok, issues = validate_candidate_for_forward_logging(cand)
    assert ok is False
    assert any("preview" in iss.lower() or "before bidding closed" in iss.lower() for iss in issues)


def test_forward_gate_rejects_all_nan_features():
    """Phase 22: Forward gate rejects candidate with all-NaN or missing required features."""
    past_close = (date.today() - timedelta(days=2)).isoformat()
    future_listing = (date.today() + timedelta(days=4)).isoformat()

    cand = {
        "company": "All NaN Test Corp",
        "close_date": past_close,
        "listing_date": future_listing,
        "issue_size_cr": np.nan,
        "lot_size": None,
        "sub_qib": None,
        "sub_nii": np.nan,
        "sub_retail": None,
        "sub_total": np.nan,
        "exchange": "BOTH",
        "scored_at": f"{past_close}T19:00:00",
    }
    ok, issues = validate_candidate_for_forward_logging(cand)
    assert ok is False
    assert any("missing required numeric field" in iss.lower() for iss in issues)


def test_forward_gate_rejects_sme_ipo():
    """Phase 22: Forward gate rejects SME segment candidates."""
    past_close = (date.today() - timedelta(days=2)).isoformat()
    future_listing = (date.today() + timedelta(days=4)).isoformat()

    cand = {
        "company": "Micro Cap SME Limited",
        "close_date": past_close,
        "listing_date": future_listing,
        "issue_size_cr": 15.0,  # Below standard mainboard threshold
        "lot_size": 1000,
        "sub_qib": 2.0,
        "sub_nii": 2.0,
        "sub_retail": 2.0,
        "sub_total": 2.0,
        "exchange": "BSE SME",
        "scored_at": f"{past_close}T19:00:00",
    }
    ok, issues = validate_candidate_for_forward_logging(cand)
    assert ok is False
    assert any("sme" in iss.lower() or "below standard mainboard threshold" in iss.lower() for iss in issues)


def test_forward_gate_rejects_leaked_gmp():
    """Phase 22: Forward gate rejects candidate with leaked post-close GMP."""
    past_close = (date.today() - timedelta(days=3)).isoformat()
    leaked_gmp_date = (date.today() - timedelta(days=1)).isoformat()
    future_listing = (date.today() + timedelta(days=4)).isoformat()

    cand = {
        "company": "Leaked GMP Corp",
        "close_date": past_close,
        "listing_date": future_listing,
        "gmp_as_of_date": leaked_gmp_date,  # GMP dated after close date
        "gmp_pct": 25.0,
        "issue_size_cr": 300.0,
        "lot_size": 50,
        "sub_qib": 5.0,
        "sub_nii": 3.0,
        "sub_retail": 2.0,
        "sub_total": 3.5,
        "exchange": "BOTH",
        "scored_at": f"{past_close}T19:00:00",
    }
    ok, issues = validate_candidate_for_forward_logging(cand)
    assert ok is False
    assert any("gmp as_of_date" in iss.lower() and "cannot be after close date" in iss.lower() for iss in issues)


def test_score_ipo_validation_gate_prevents_logging_and_writes_run_log(tmp_path, monkeypatch):
    """Phase 22: score_and_log_ipo rejects invalid candidate, writes reason to run_log, and leaves prediction_log empty."""
    from scripts.score_ipo import score_and_log_ipo

    test_pred_log = tmp_path / "prediction_log.csv"
    test_run_log = tmp_path / "run_log.csv"
    monkeypatch.setattr("opi.log.LOG_PATH", test_pred_log)
    monkeypatch.setattr("opi.log.RUN_LOG_PATH", test_run_log)

    past_close = (date.today() - timedelta(days=2)).isoformat()
    future_listing = (date.today() + timedelta(days=3)).isoformat()

    # Mock ingest to return an SME candidate that fails forward validation
    mock_parsed = {
        "company": "Small Cap SME Corp",
        "exchange": "BSE SME",
        "close_date": past_close,
        "listing_date": future_listing,
        "issue_size_cr": 12.0,
        "lot_size": 2000,
        "sub_qib": 1.0,
        "sub_nii": 1.0,
        "sub_retail": 1.0,
        "sub_total": 1.0,
        "gmp_pct": 10.0,
    }

    monkeypatch.setattr("scripts.score_ipo.ingest_ipo_data", lambda *args, **kwargs: mock_parsed)
    monkeypatch.setattr("scripts.score_ipo.get_market_data", lambda *args, **kwargs: (2.5, 14.0, 10.0))
    monkeypatch.setattr("scripts.score_ipo.score_ipo", lambda *args, **kwargs: {"predicted_gain_pct": 15.0, "prob_gt10": 0.65, "gmp_pct": 10.0, "rule_applied": "TEST"})
    monkeypatch.setattr("scripts.score_ipo.render_dashboard_html", lambda *args, **kwargs: None)
    monkeypatch.setattr("scripts.score_ipo.is_company_in_master", lambda *args, **kwargs: (False, None))

    with pytest.raises(ValueError, match="REJECTED_FORWARD_VALIDATION"):
        score_and_log_ipo(
            company="Small Cap SME Corp",
            listing_date=future_listing,
            close_date=past_close,
            overview_url="https://example.com/overview",
            sub_url="https://example.com/sub",
        )

    # 1. Prediction log must NOT exist or have zero rows
    assert not test_pred_log.exists() or len(pd.read_csv(test_pred_log)) == 0

    # 2. Run log must record the rejection
    assert test_run_log.exists()
    run_df = pd.read_csv(test_run_log)
    rej_rows = run_df[(run_df["action"] == "VALIDATE") & (run_df["status"] == "REJECTED_FORWARD_VALIDATION")]
    assert len(rej_rows) == 1
    assert "Small Cap SME Corp" in rej_rows.iloc[0]["company"]


def test_validation_cosmetics_and_delivery_not_flagged():
    """M-14: Word boundary checks must not flag 'cosmetics' as SME or 'delivery' as live bidding."""
    # 1. Cosmetics company and notes
    cand = {
        "company": "Luxe Cosmetics India Limited",
        "issue_size_cr": 450.0,
        "exchange": "BOTH",
        "notes": "Leading cosmetics and beauty care retail brand"
    }
    ok_main, issues = validate_mainboard_eligibility(cand)
    assert ok_main is True, f"Cosmetics must not trigger SME rejection: {issues}"

    # 2. Delivery in notes
    ok_timing, issues_timing = validate_timing_and_leakage(
        close_date_str="2026-11-10",
        listing_date_str="2026-11-15",
        scored_at_str="2026-11-10 19:30:00",
        notes="Fast delivery network with nationwide supply chain",
    )
    assert ok_timing is True, f"Delivery must not trigger live bidding rejection: {issues_timing}"


def test_validation_ist_timezone_aware_datetime():
    """H-14: validate_timing_and_leakage must compare IST timezone-aware datetimes without TypeError."""
    ok, issues = validate_timing_and_leakage(
        close_date_str="2026-11-10",
        listing_date_str="2026-11-15",
        scored_at_str="2026-11-10T19:30:00+05:30",
        notes="Final subscription verified",
        gmp_as_of_date_str="2026-11-10",
    )
    assert ok is True, f"Timezone-aware comparison failed: {issues}"
    assert len(issues) == 0


def test_validation_handles_raw_investorgain_gmp_date_string():
    """D-133: Raw InvestorGain GMP date strings, unpadded D-Mon, trailing markers, and Dec-in-Jan rollover pass cleanly."""
    ok, issues = validate_timing_and_leakage(
        close_date_str="2026-11-30",
        listing_date_str="2026-12-03",
        scored_at_str="2026-11-30T19:45:00+05:30",
        gmp_as_of_date_str="30-Nov 18:02Sub: 3.10xC",
    )
    assert ok is True, f"Raw InvestorGain string should normalize cleanly: {issues}"

    ok_unpadded, issues_unpadded = validate_timing_and_leakage(
        close_date_str="2026-11-02",
        listing_date_str="2026-11-06",
        scored_at_str="2026-11-02T19:45:00+05:30",
        gmp_as_of_date_str="2-Nov 17:30",
    )
    assert ok_unpadded is True, f"Unpadded D-Mon string should parse cleanly: {issues_unpadded}"

    ok_marker, issues_marker = validate_timing_and_leakage(
        close_date_str="2026-11-30",
        listing_date_str="2026-12-03",
        scored_at_str="2026-11-30T19:45:00+05:30",
        gmp_as_of_date_str="30-Nov 18:02▲",
    )
    assert ok_marker is True, f"Trailing marker should be stripped cleanly: {issues_marker}"

    ok_iso_time, issues_iso_time = validate_timing_and_leakage(
        close_date_str="2026-11-30",
        listing_date_str="2026-12-03",
        scored_at_str="2026-11-30T19:45:00+05:30",
        gmp_as_of_date_str="2026-11-30 18:02",
    )
    assert ok_iso_time is True, f"ISO timestamp with HH:MM should parse cleanly: {issues_iso_time}"

    ok_rollover, issues_rollover = validate_timing_and_leakage(
        close_date_str="2027-01-02",
        listing_date_str="2027-01-06",
        scored_at_str="2027-01-02T19:45:00+05:30",
        gmp_as_of_date_str="31-Dec 23:37Sub: 4.2x",
    )
    assert ok_rollover is True, f"Dec-in-Jan rollover should resolve to prior year 2026-12-31: {issues_rollover}"


def test_validation_rejects_leaked_and_garbage_raw_gmp_dates():
    """D-133: Post-close, listing-date, Jan-in-Dec rollover leaks, and unparseable GMP strings are rejected."""
    ok_leak, issues_leak = validate_timing_and_leakage(
        close_date_str="2026-11-30",
        listing_date_str="2026-12-03",
        scored_at_str="2026-11-30T19:45:00+05:30",
        gmp_as_of_date_str="01-Dec 10:00Sub: 3.10xC",
    )
    assert ok_leak is False
    assert any("cannot be after close date" in i.lower() for i in issues_leak)

    ok_listing, issues_listing = validate_timing_and_leakage(
        close_date_str="2026-11-30",
        listing_date_str="2026-12-03",
        scored_at_str="2026-11-30T19:45:00+05:30",
        gmp_as_of_date_str="03-Dec 09:00Sub: 3.10xC",
    )
    assert ok_listing is False
    assert any("cannot be on or after listing date" in i.lower() for i in issues_listing)

    ok_jan_rollover, issues_jan_rollover = validate_timing_and_leakage(
        close_date_str="2026-12-30",
        listing_date_str="2027-01-04",
        scored_at_str="2026-12-30T19:45:00+05:30",
        gmp_as_of_date_str="01-Jan 10:00Sub: 2.0x",
    )
    assert ok_jan_rollover is False
    assert any("cannot be after close date" in i.lower() for i in issues_jan_rollover)

    ok_unpadded_leak, issues_unpadded_leak = validate_timing_and_leakage(
        close_date_str="2026-11-02",
        listing_date_str="2026-11-06",
        scored_at_str="2026-11-02T19:45:00+05:30",
        gmp_as_of_date_str="3-Nov 17:30",
    )
    assert ok_unpadded_leak is False
    assert any("cannot be after close date" in i.lower() for i in issues_unpadded_leak)

    for bad_val in ["not-a-date", "32-Nov 10:00Sub: 1.0x", "15-Foo 10:00"]:
        ok_bad, issues_bad = validate_timing_and_leakage(
            close_date_str="2026-11-30",
            listing_date_str="2026-12-03",
            scored_at_str="2026-11-30T19:45:00+05:30",
            gmp_as_of_date_str=bad_val,
        )
        assert ok_bad is False, f"Expected rejection for {bad_val!r}"
        assert any("invalid gmp as_of_date" in i.lower() for i in issues_bad), f"Missing invalid msg for {bad_val!r}: {issues_bad}"

