"""Regression and unit tests for Phase 25 Part 3.

Covers:
- opi/retrain.py: Holdout exclusion via normalize_company_name, warning on holdout under different date, shadow promotion holdout exclusion.
- scripts/promote_forward_rows.py: Mandatory disk evidence validation, exact verified opening price usage without back-calculation drift.
- data/ipo_holdout_test.csv: Innovision duplicate audit and single verified row preservation.
"""

from datetime import date, datetime
import json
import logging
from pathlib import Path
from unittest.mock import MagicMock, patch
import pandas as pd
import pytest

from opi.discover import normalize_company_name
from opi.retrain import evaluate_shadow_promotions, train_monthly_shadow_model
from scripts.promote_forward_rows import (
    MASTER_COLUMNS,
    check_forward_row_eligibility,
    find_verified_evidence,
    promote_forward_rows,
)

ROOT = Path(__file__).resolve().parents[1]


def test_innovision_duplicate_resolved_in_holdout():
    """Verify Innovision duplicate is resolved in data/ipo_holdout_test.csv."""
    holdout_path = ROOT / "data" / "ipo_holdout_test.csv"
    assert holdout_path.exists()
    df = pd.read_csv(holdout_path)
    innovision_rows = df[df["company"].astype(str).str.strip().str.lower() == "innovision"]
    assert len(innovision_rows) == 1, f"Expected exactly 1 Innovision row, found {len(innovision_rows)}"
    row = innovision_rows.iloc[0]
    assert str(row["listing_date"]).strip() == "2026-03-23"
    assert pd.notna(row["fresh_issue_pct"])
    assert pd.notna(row["ofs_pct"])


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_holdout_exclusion_via_normalize_company_name(tmp_path):
    """Verify holdout exclusion in train_monthly_shadow_model normalizes company names."""
    master_csv = tmp_path / "master.csv"
    holdout_csv = tmp_path / "holdout.csv"

    # Create dummy master with 60 rows
    rows = []
    base_date = pd.Timestamp("2024-01-01")
    for i in range(60):
        d = (base_date + pd.Timedelta(days=i * 5)).strftime("%Y-%m-%d")
        comp = f"Company {i} Limited" if i > 0 else "Alpha Technology Limited"
        gain = 15.0 if i % 2 == 0 else 5.0
        rows.append({
            "company": comp,
            "sector": "IT & Technology",
            "exchange": "NSE",
            "open_date": d,
            "close_date": d,
            "listing_date": d,
            "issue_price": 100.0,
            "issue_size_cr": 500.0,
            "fresh_issue_pct": 50.0,
            "ofs_pct": 50.0,
            "lot_size": 50,
            "sub_qib": 2.0,
            "sub_nii": 2.0,
            "sub_retail": 2.0,
            "sub_total": 2.0,
            "pe_ratio": 25.0,
            "peer_median_pe": 25.0,
            "roe": 15.0,
            "roce": 18.0,
            "debt_equity": 0.5,
            "revenue_growth_pct": 20.0,
            "pat_margin_pct": 12.0,
            "gmp_pct": 10.0,
            "nifty_30d_return": 1.5,
            "india_vix": 14.0,
            "recent_ipo_avg_gain": 8.0,
            "listing_price": 100.0 + gain,
            "listing_gain_pct": gain,
            "label_good": 1 if gain > 10.0 else 0,
            "source_urls": "https://example.com",
            "notes": "test",
            "year": "2024",
            "gmp_status": "OBSERVED",
        })
    pd.DataFrame(rows).to_csv(master_csv, index=False)

    # Holdout has "Alpha Technology Ltd" (abbreviated Ltd vs Limited)
    holdout_row = rows[0].copy()
    holdout_row["company"] = "Alpha Technology Ltd"
    pd.DataFrame([holdout_row]).to_csv(holdout_csv, index=False)

    reg_file = tmp_path / "registry.json"
    reg_file.write_text(json.dumps({"active_champion": "v4.0.0-champion", "models": {}}))
    challengers_dir = tmp_path / "challengers"
    challengers_dir.mkdir(parents=True, exist_ok=True)

    res = train_monthly_shadow_model(
        master_path=master_csv,
        holdout_path=holdout_csv,
        registry_path=reg_file,
        challengers_dir=challengers_dir,
    )
    # 60 total rows - 1 holdout row = 59 training rows
    assert res["train_rows"] == 59

    # Repeat against the same initial registry and synthetic inputs: each fitted artifact
    # must have a unique machine identity and the saved metadata must agree exactly.
    import joblib
    second_registry = tmp_path / "registry2.json"
    second_registry.write_text(json.dumps({"active_champion": "v4.0.0-champion", "models": {}}))
    second = train_monthly_shadow_model(master_path=master_csv, holdout_path=holdout_csv,
        registry_path=second_registry, challengers_dir=tmp_path / "challengers2")
    assert res["model_version"] != second["model_version"]
    assert res["build_id"] != second["build_id"]
    saved = joblib.load(challengers_dir / (res["model_version"] + ".joblib"))
    registered = json.loads(reg_file.read_text())["models"][res["model_version"]]
    for field in ("model_version", "model_name", "trained_at_utc", "build_id"):
        assert saved[field] == registered[field] == res[field]
    assert res["model_version"].endswith(res["build_id"])
    assert res["model_name"].count(res["build_id"]) == 1


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_holdout_company_different_date_warning(tmp_path, capsys):
    """Verify warning is printed when a holdout company appears in master under a different listing date."""
    master_csv = tmp_path / "master.csv"
    holdout_csv = tmp_path / "holdout.csv"

    # Create dummy master with 60 rows
    rows = []
    base_date = pd.Timestamp("2024-01-01")
    for i in range(60):
        d = (base_date + pd.Timedelta(days=i * 5)).strftime("%Y-%m-%d")
        comp = f"Company {i} Limited" if i > 0 else "Alpha Technology Limited"
        gain = 15.0 if i % 2 == 0 else 5.0
        # Row 0 in master has date 2024-01-01
        rows.append({
            "company": comp,
            "sector": "IT & Technology",
            "exchange": "NSE",
            "open_date": d,
            "close_date": d,
            "listing_date": d,
            "issue_price": 100.0,
            "issue_size_cr": 500.0,
            "fresh_issue_pct": 50.0,
            "ofs_pct": 50.0,
            "lot_size": 50,
            "sub_qib": 2.0,
            "sub_nii": 2.0,
            "sub_retail": 2.0,
            "sub_total": 2.0,
            "pe_ratio": 25.0,
            "peer_median_pe": 25.0,
            "roe": 15.0,
            "roce": 18.0,
            "debt_equity": 0.5,
            "revenue_growth_pct": 20.0,
            "pat_margin_pct": 12.0,
            "gmp_pct": 10.0,
            "nifty_30d_return": 1.5,
            "india_vix": 14.0,
            "recent_ipo_avg_gain": 8.0,
            "listing_price": 100.0 + gain,
            "listing_gain_pct": gain,
            "label_good": 1 if gain > 10.0 else 0,
            "source_urls": "https://example.com",
            "notes": "test",
            "year": "2024",
            "gmp_status": "OBSERVED",
        })
    pd.DataFrame(rows).to_csv(master_csv, index=False)

    # Holdout has same company under DIFFERENT date 2024-01-10
    holdout_row = rows[0].copy()
    holdout_row["listing_date"] = "2024-01-10"
    pd.DataFrame([holdout_row]).to_csv(holdout_csv, index=False)

    reg_file = tmp_path / "registry.json"
    reg_file.write_text(json.dumps({"active_champion": "v4.0.0-champion", "models": {}}))
    challengers_dir = tmp_path / "challengers"
    challengers_dir.mkdir(parents=True, exist_ok=True)

    train_monthly_shadow_model(
        master_path=master_csv,
        holdout_path=holdout_csv,
        registry_path=reg_file,
        challengers_dir=challengers_dir,
    )
    captured = capsys.readouterr()
    assert "Holdout company Alpha Technology Limited found in master under different date" in captured.err


def test_promote_forward_rows_requires_disk_evidence(tmp_path):
    """Verify check_forward_row_eligibility rejects row when evidence snapshot/manifest is missing on disk."""
    row = pd.Series({
        "company": "No Evidence IPO Limited",
        "listing_date": "2026-11-20",
        "status": "FORWARD",
        "actual_gain_pct": "15.0",
        "features_snapshot_json": json.dumps({"issue_price": 100.0, "issue_size_cr": 500.0}),
        "notes": "Some unverified note without snapshot",
    })
    master_df = pd.DataFrame(columns=["company", "listing_date"])
    ok, reason, _ = check_forward_row_eligibility(row, master_df, root_dir=tmp_path)
    assert ok is False
    assert "Missing verified evidence snapshot and manifest on disk" in reason


def test_promote_forward_rows_uses_manifest_listing_price_without_drift(tmp_path):
    """Verify promote_forward_rows takes exact official opening price from manifest without back-calculating."""
    import hashlib

    actuals_dir = tmp_path / "data" / "evidence" / "actuals"
    actuals_dir.mkdir(parents=True, exist_ok=True)

    company = "Verified Precision Limited"
    listing_date = "2026-11-20"
    slug = "verified-precision-limited"

    snap_bytes = b"<html><body>Open 334.40</body></html>"
    snap_file = actuals_dir / f"{listing_date}_{slug}_abc123.html"
    snap_file.write_bytes(snap_bytes)

    manifest_file = actuals_dir / f"{listing_date}_{slug}_abc123.json"
    manifest_data = {
        "company": company,
        "listing_date": listing_date,
        "official_opening_price": 334.4,
        "issue_price_in_prediction": 271.0,
        "computed_listing_gain_pct": 23.39,
        "verification_status": "VERIFIED_IN_SNAPSHOT",
        "snapshot_path": f"data/evidence/actuals/{snap_file.name}",
        "snapshot_sha256": hashlib.sha256(snap_bytes).hexdigest(),
    }
    manifest_file.write_text(json.dumps(manifest_data))

    log_file = tmp_path / "predictions" / "prediction_log.csv"
    log_file.parent.mkdir(parents=True, exist_ok=True)
    forward_row = {
        "scored_at": "2026-11-15T18:00:00+05:30",
        "company": company,
        "open_date": "2026-11-12",
        "close_date": "2026-11-15",
        "listing_date": listing_date,
        "features_snapshot_json": json.dumps({
            "issue_price": 271.0,
            "issue_size_cr": 500.0,
            "fresh_issue_pct": 50.0,
            "ofs_pct": 50.0,
            "lot_size": 40,
            "sub_total": 5.0,
            "gmp_pct": 20.0,
        }),
        "pred_gain_pct": 22.0,
        "pred_prob_gt10": 0.85,
        "gmp_pct_at_scoring": 20.0,
        "actual_gain_pct": "23.39",
        "status": "FORWARD",
        "notes": f"outcome_source=tier1; snapshot={snap_file.name}",
    }
    pd.DataFrame([forward_row]).to_csv(log_file, index=False)

    master_file = tmp_path / "data" / "ipo_master.csv"
    master_file.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(columns=MASTER_COLUMNS).to_csv(master_file, index=False)

    promos_file = tmp_path / "data" / "promotions.csv"

    res = promote_forward_rows(
        apply=True,
        log_path=log_file,
        master_path=master_file,
        promotions_path=promos_file,
    )
    assert len(res) == 1
    m_df = pd.read_csv(master_file)
    promoted = m_df[m_df["company"] == company].iloc[0]
    # Exact 334.4 from manifest, not re-computed with floating-point drift
    assert str(promoted["listing_price"]) == "334.4"
    assert str(promoted["listing_gain_pct"]) == "23.39"
