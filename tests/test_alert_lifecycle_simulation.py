"""End-to-end alert and action safety lifecycle simulation (Part 2).

Simulates the complete production alert lifecycle across announce, preview,
and listing stages for:
1. Crystal Crop Protection Limited (closing 2026-11-20, listing 2026-11-26).
2. Mahanadi Coalfields Limited (closing 2026-11-23, listing 2026-11-27).

Invariants verified:
- Exactly 1 alert delivered per stage (announce, preview, listing).
- 0 alerts on rerun / duplicate execution (strict idempotency).
- 0 alerts on missing or incomplete data (safe suppression).
- Total alerts per company over full lifecycle is exactly 3.
- All writes are isolated to tmp_path (clean workspace).
"""

from datetime import date, datetime
import json
from pathlib import Path
from unittest.mock import MagicMock, patch
import pandas as pd
import pytest

from opi.alert_state import ensure_alerts_file, load_sent_keys
from opi.stage_announce import run_announce_stage
from opi.stage_listing import run_listing_stage
from opi.stage_preview import run_preview_stage


@pytest.fixture
def lifecycle_env(tmp_path: Path):
    """Set up isolated directories and state files for lifecycle simulation."""
    alerts_file = tmp_path / "alerts_sent.csv"
    ensure_alerts_file(alerts_file)

    preview_file = tmp_path / "preview_log.csv"
    pred_file = tmp_path / "prediction_log.csv"
    run_log = tmp_path / "run_log.jsonl"

    # Initialize empty prediction log with standard schema
    pred_cols = [
        "scored_at", "company", "open_date", "close_date", "listing_date",
        "features_snapshot_json", "pred_gain_pct", "pred_prob_gt10",
        "gmp_pct_at_scoring", "actual_gain_pct", "official_opening_price",
        "status", "notes"
    ]
    pd.DataFrame(columns=pred_cols).to_csv(pred_file, index=False)

    return {
        "root": tmp_path,
        "alerts_csv": alerts_file,
        "preview_csv": preview_file,
        "pred_csv": pred_file,
        "run_log": run_log,
    }


def test_crystal_crop_protection_lifecycle_simulation(lifecycle_env, listing_evidence):
    """End-to-end lifecycle simulation for Crystal Crop Protection Limited."""
    alerts_csv = lifecycle_env["alerts_csv"]
    preview_csv = lifecycle_env["preview_csv"]
    pred_csv = lifecycle_env["pred_csv"]
    run_log = lifecycle_env["run_log"]

    company = "Crystal Crop Protection Limited"
    close_date = "2026-11-20"
    listing_date = "2026-11-26"

    # --- STAGE 1: ANNOUNCE ---
    announce_cand = [
        {
            "company": company,
            "open_date": "2026-11-18",
            "close_date": close_date,
            "listing_date": listing_date,
            "status": "UPCOMING",
            "type": "Mainboard",
            "price_band": "680 - 715",
            "lot_size": 20,
            "issue_size_cr": 1200.0,
            "fresh_pct": 50.0,
            "ofs_pct": 50.0,
            "exchange": "NSE / BSE",
        }
    ]

    with patch("opi.stage_announce.send_telegram", return_value=True) as mock_send:
        # Run 1: First announce run sends exactly 1 alert
        sent = run_announce_stage(candidates=announce_cand, alerts_csv=alerts_csv)
        assert len(sent) == 1, f"Expected 1 announce alert, got {len(sent)}"
        assert mock_send.call_count == 1

        # Run 2: Duplicate announce run sends 0 alerts
        sent_dup = run_announce_stage(candidates=announce_cand, alerts_csv=alerts_csv)
        assert len(sent_dup) == 0, "Duplicate announce run must send 0 alerts"
        assert mock_send.call_count == 1

        # Run 3: Incomplete/missing candidate sends 0 alerts
        sent_empty = run_announce_stage(candidates=[{}], alerts_csv=alerts_csv)
        assert len(sent_empty) == 0

    # --- STAGE 2: PREVIEW ---
    preview_cand = [
        {
            "company": company,
            "open_date": "2026-11-18",
            "close_date": close_date,
            "listing_date": listing_date,
            "status": "BIDDING_OPEN",
            "type": "Mainboard",
            "price_band": "680 - 715",
            "lot_size": 20,
            "issue_size_cr": 1200.0,
            "fresh_issue_pct": 50.0,
            "ofs_pct": 50.0,
            "exchange": "BOTH",
            "sub_qib": 3.5,
            "sub_nii": 2.1,
            "sub_retail": 4.2,
            "sub_total": 3.3,
            "gmp_pct": 18.5,
            "gmp_source": "Investorgain",
            "gmp_as_of": "11:00 AM",
        }
    ]

    mock_score = {
        "predicted_gain_pct": 22.4,
        "prob_gt10": 0.88,
        "conformal_interval_80": [10.5, 34.2],
        "model_version": "v4.0.0-champion",
    }

    with patch("opi.stage_preview.send_telegram", return_value=True) as mock_send, \
         patch("scripts.score_ipo.get_market_data", return_value=(2.0, 14.0, 10.0)), \
         patch("opi.stage_preview.score_ipo", return_value=mock_score):
        # Run 1: Preview run on close date sends exactly 1 alert
        sent = run_preview_stage(
            candidates=preview_cand,
            as_of_date=close_date,
            alerts_csv=alerts_csv,
            preview_csv=preview_csv,
        )
        assert len(sent) == 1, f"Expected 1 preview alert, got {len(sent)}"
        assert mock_send.call_count == 1

        # Verify preview was logged to preview_log.csv
        df_prev = pd.read_csv(preview_csv)
        assert len(df_prev) == 1
        assert df_prev.iloc[0]["company"] == company

        # Run 2: Duplicate preview run sends 0 alerts
        sent_dup = run_preview_stage(
            candidates=preview_cand,
            as_of_date=close_date,
            alerts_csv=alerts_csv,
            preview_csv=preview_csv,
        )
        assert len(sent_dup) == 0, "Duplicate preview run must send 0 alerts"
        assert mock_send.call_count == 1

        # Run 3: Incomplete candidate sends 0 alerts
        sent_incomp = run_preview_stage(
            candidates=[{"company": company, "close_date": close_date, "status": "CLOSED"}],
            as_of_date=close_date,
            alerts_csv=alerts_csv,
            preview_csv=preview_csv,
        )
        assert len(sent_incomp) == 0

    # --- STAGE 3: LISTING ---
    # Log candidate to prediction_log as active FORWARD row
    forward_row = {
        "scored_at": "2026-11-20T18:00:00+05:30",
        "company": company,
        "open_date": "2026-11-18",
        "close_date": close_date,
        "listing_date": listing_date,
        "features_snapshot_json": json.dumps({"issue_price": 715.0, "lot_size": 20}),
        "pred_gain_pct": 22.4,
        "pred_prob_gt10": 0.88,
        "gmp_pct_at_scoring": 18.5,
        "actual_gain_pct": "",  # Outcome not yet recorded
        "official_opening_price": "",
        "status": "FORWARD",
        "notes": "",
    }
    pd.DataFrame([forward_row]).to_csv(pred_csv, index=False)

    with patch("opi.stage_listing.send_telegram", return_value=True) as mock_send:
        # Run 1: Listing stage before outcome arrival suppresses alert (0 alerts)
        sent_pre = run_listing_stage(
            today_ist=listing_date,
            alerts_csv=alerts_csv,
            prediction_log_path=pred_csv,
            preview_log_path=preview_csv,
            run_log_path=run_log,
        )
        assert len(sent_pre) == 0, "Listing stage must suppress alert when actuals are missing"
        assert mock_send.call_count == 0

        # Now simulate verified actual outcome arrival
        forward_row["actual_gain_pct"] = "25.87"
        forward_row["official_opening_price"] = "900.0"
        forward_row["notes"] = "Verified official NSE outcome"
        pd.DataFrame([forward_row]).to_csv(pred_csv, index=False)

        listing_evidence(company, listing_date, 900)
        # Run 2: Listing stage with verified outcome delivers exactly 1 alert
        sent_post = run_listing_stage(
            today_ist=listing_date,
            alerts_csv=alerts_csv,
            prediction_log_path=pred_csv,
            preview_log_path=preview_csv,
            run_log_path=run_log,
        )
        assert len(sent_post) == 1, f"Expected 1 listing alert, got {len(sent_post)}"
        assert mock_send.call_count == 1

        # Run 3: Duplicate listing stage run sends 0 alerts
        sent_post_dup = run_listing_stage(
            today_ist=listing_date,
            alerts_csv=alerts_csv,
            prediction_log_path=pred_csv,
            preview_log_path=preview_csv,
            run_log_path=run_log,
        )
        assert len(sent_post_dup) == 0, "Duplicate listing stage run must send 0 alerts"
        assert mock_send.call_count == 1

    # --- VERIFY TOTAL LIFECYCLE ALERTS ---
    keys = load_sent_keys(alerts_csv)
    # Check that Crystal Crop Protection has exactly 3 entries: announce, preview, listing
    crystal_keys = [k for k in keys if "crystal" in k[0].lower()]
    alert_types = {k[2] for k in crystal_keys}
    assert len(alert_types) == 3, f"Expected exactly 3 alert types, got {alert_types}"
    assert alert_types == {"announce", "preview", "listing"}


def test_mahanadi_coalfields_lifecycle_simulation(lifecycle_env, listing_evidence):
    """End-to-end lifecycle simulation for Mahanadi Coalfields Limited."""
    alerts_csv = lifecycle_env["alerts_csv"]
    preview_csv = lifecycle_env["preview_csv"]
    pred_csv = lifecycle_env["pred_csv"]
    run_log = lifecycle_env["run_log"]

    company = "Mahanadi Coalfields Limited"
    close_date = "2026-11-23"
    listing_date = "2026-11-27"

    # --- STAGE 1: ANNOUNCE ---
    announce_cand = [
        {
            "company": company,
            "open_date": "2026-11-20",
            "close_date": close_date,
            "listing_date": listing_date,
            "status": "UPCOMING",
            "type": "Mainboard",
            "price_band": "320 - 340",
            "lot_size": 40,
            "issue_size_cr": 3500.0,
            "fresh_pct": 100.0,
            "ofs_pct": 0.0,
            "exchange": "NSE / BSE",
        }
    ]

    with patch("opi.stage_announce.send_telegram", return_value=True) as mock_send:
        sent = run_announce_stage(candidates=announce_cand, alerts_csv=alerts_csv)
        assert len(sent) == 1
        assert mock_send.call_count == 1

        # Idempotency rerun
        sent_dup = run_announce_stage(candidates=announce_cand, alerts_csv=alerts_csv)
        assert len(sent_dup) == 0
        assert mock_send.call_count == 1

    # --- STAGE 2: PREVIEW ---
    preview_cand = [
        {
            "company": company,
            "open_date": "2026-11-20",
            "close_date": close_date,
            "listing_date": listing_date,
            "status": "BIDDING_OPEN",
            "type": "Mainboard",
            "price_band": "320 - 340",
            "lot_size": 40,
            "issue_size_cr": 3500.0,
            "fresh_issue_pct": 100.0,
            "ofs_pct": 0.0,
            "exchange": "BOTH",
            "sub_qib": 12.0,
            "sub_nii": 8.5,
            "sub_retail": 15.2,
            "sub_total": 12.8,
            "gmp_pct": 45.0,
            "gmp_source": "Investorgain",
            "gmp_as_of": "11:00 AM",
        }
    ]

    mock_score = {
        "predicted_gain_pct": 42.0,
        "prob_gt10": 0.96,
        "conformal_interval_80": [28.0, 55.0],
        "model_version": "v4.0.0-champion",
    }

    with patch("opi.stage_preview.send_telegram", return_value=True) as mock_send, \
         patch("scripts.score_ipo.get_market_data", return_value=(2.0, 14.0, 10.0)), \
         patch("opi.stage_preview.score_ipo", return_value=mock_score):
        sent = run_preview_stage(
            candidates=preview_cand,
            as_of_date=close_date,
            alerts_csv=alerts_csv,
            preview_csv=preview_csv,
        )
        assert len(sent) == 1
        assert mock_send.call_count == 1

        # Idempotency rerun
        sent_dup = run_preview_stage(
            candidates=preview_cand,
            as_of_date=close_date,
            alerts_csv=alerts_csv,
            preview_csv=preview_csv,
        )
        assert len(sent_dup) == 0
        assert mock_send.call_count == 1

    # --- STAGE 3: LISTING ---
    forward_row = {
        "scored_at": "2026-11-23T18:00:00+05:30",
        "company": company,
        "open_date": "2026-11-20",
        "close_date": close_date,
        "listing_date": listing_date,
        "features_snapshot_json": json.dumps({"issue_price": 340.0, "lot_size": 40}),
        "pred_gain_pct": 42.0,
        "pred_prob_gt10": 0.96,
        "gmp_pct_at_scoring": 45.0,
        "actual_gain_pct": "",
        "official_opening_price": "",
        "status": "FORWARD",
        "notes": "",
    }
    pd.DataFrame([forward_row]).to_csv(pred_csv, index=False)

    with patch("opi.stage_listing.send_telegram", return_value=True) as mock_send:
        # Pre-actuals: suppressed
        sent_pre = run_listing_stage(
            today_ist=listing_date,
            alerts_csv=alerts_csv,
            prediction_log_path=pred_csv,
            preview_log_path=preview_csv,
            run_log_path=run_log,
        )
        assert len(sent_pre) == 0
        assert mock_send.call_count == 0

        # Verified actuals arrive
        forward_row["actual_gain_pct"] = "50.00"
        forward_row["official_opening_price"] = "510.0"
        forward_row["notes"] = "Verified official NSE outcome"
        pd.DataFrame([forward_row]).to_csv(pred_csv, index=False)

        listing_evidence(company, listing_date, 510)
        # Listing alert delivered
        sent_post = run_listing_stage(
            today_ist=listing_date,
            alerts_csv=alerts_csv,
            prediction_log_path=pred_csv,
            preview_log_path=preview_csv,
            run_log_path=run_log,
        )
        assert len(sent_post) == 1
        assert mock_send.call_count == 1

        # Idempotency rerun
        sent_post_dup = run_listing_stage(
            today_ist=listing_date,
            alerts_csv=alerts_csv,
            prediction_log_path=pred_csv,
            preview_log_path=preview_csv,
            run_log_path=run_log,
        )
        assert len(sent_post_dup) == 0
        assert mock_send.call_count == 1

    # Verify 3 alert types recorded
    keys = load_sent_keys(alerts_csv)
    mahanadi_keys = [k for k in keys if "mahanadi" in k[0].lower()]
    alert_types = {k[2] for k in mahanadi_keys}
    assert len(alert_types) == 3
    assert alert_types == {"announce", "preview", "listing"}
