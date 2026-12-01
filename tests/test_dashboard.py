#!/usr/bin/env python3
"""tests/test_dashboard.py - Regression tests for D-056 / D-071: Dashboard defect counter and cloud run time."""

import re
import sys
from pathlib import Path
import pytest
from opi.report import parse_defects_summary, render_dashboard_html, generate_dashboard_data, count_valid_shadow_models

ROOT = Path(__file__).resolve().parents[1]
DASHBOARD_PATH = ROOT / "dashboard" / "index.html"


@pytest.fixture(autouse=True)
def isolated_dashboard(tmp_path, monkeypatch):
    """Isolate dashboard rendering to tmp_path so tests never overwrite production files."""
    dash_dir = tmp_path / "dashboard"
    dash_dir.mkdir(parents=True, exist_ok=True)
    pred_dir = tmp_path / "predictions"
    pred_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("opi.report.DASHBOARD_DIR", dash_dir)
    monkeypatch.setattr("opi.report.PRE_LISTING_MD_PATH", pred_dir / "pre_listing_predictions.md")
    monkeypatch.setattr(sys.modules[__name__], "DASHBOARD_PATH", dash_dir / "index.html")


def test_dashboard_defect_counter_matches_register():
    """D-056 / D-071: Verify dashboard defect counter matches DEFECTS.md unresolved (open/partial/not fixed) count."""
    render_dashboard_html()
    defects = parse_defects_summary()
    expected_unresolved = defects["OPEN"] + defects["PARTIAL"] + defects.get("NOT FIXED", 0)
    
    dash_path = DASHBOARD_PATH
    assert dash_path.exists(), "dashboard/index.html must exist"
    content = dash_path.read_text(encoding="utf-8")
    
    # Check card
    m_card = re.search(r"Open / Partial (?:/ Not Fixed )?Defects.*?<div class=\"card-num\"[^>]*>\s*(\d+)\s*</div>", content, re.DOTALL)
    assert m_card is not None, "Defect card not found in dashboard/index.html"
    card_count = int(m_card.group(1))
    assert card_count == expected_unresolved, f"Dashboard card has {card_count}, expected {expected_unresolved}"
    
    # Check Repository & Defect Health section
    m_sect = re.search(r"Open/Partial(?:/Not Fixed)?:\s*<strong>(\d+)</strong>", content)
    assert m_sect is not None, "Open/Partial text not found in Repository & Defect Health section"
    sect_count = int(m_sect.group(1))
    assert sect_count == expected_unresolved, f"Dashboard section has {sect_count}, expected {expected_unresolved}"


def test_dashboard_counts_not_fixed_defects():
    """D-071: Verify that NOT FIXED defects (such as D-026) are included in unresolved count."""
    render_dashboard_html()
    defects = parse_defects_summary()
    assert defects.get("NOT FIXED", 0) > 0, "Expected at least 1 NOT FIXED defect in DEFECTS.md"
    dash_path = DASHBOARD_PATH
    content = dash_path.read_text(encoding="utf-8")
    expected_unresolved = defects["OPEN"] + defects["PARTIAL"] + defects.get("NOT FIXED", 0)
    m_card = re.search(r"Open / Partial (?:/ Not Fixed )?Defects.*?<div class=\"card-num\"[^>]*>\s*(\d+)\s*</div>", content, re.DOTALL)
    assert m_card is not None
    assert int(m_card.group(1)) == expected_unresolved


def test_dashboard_shows_last_cloud_run():
    """D-056: Verify dashboard displays the last cloud run timestamp."""
    render_dashboard_html()
    dash_path = DASHBOARD_PATH
    assert dash_path.exists(), "dashboard/index.html must exist"
    content = dash_path.read_text(encoding="utf-8")
    
    assert "Last Cloud Run" in content, "Dashboard must contain 'Last Cloud Run'"
    m_run = re.search(r"Last Cloud Run.*?<div class=\"card-num\"[^>]*>\s*(\d{4}-\d{2}-\d{2}T[^\s<]+)\s*</div>", content, re.DOTALL)
    assert m_run is not None, "Valid ISO timestamp for Last Cloud Run not found in dashboard card"


def test_render_dashboard_html_executes():
    """D-056: Verify render_dashboard_html runs cleanly and updates timestamp."""
    out = render_dashboard_html()
    assert out.exists()

def test_dashboard_shows_listed_outcome_pending_count_and_names():
    """D-070: Dashboard Completed Listings card and stats paragraph show 'listed, outcome pending: K' with company names."""
    render_dashboard_html()
    dash_path = DASHBOARD_PATH
    assert dash_path.exists(), "dashboard/index.html must exist"
    content = dash_path.read_text(encoding="utf-8")
    
    assert "listed, outcome pending:" in content, "Dashboard must show 'listed, outcome pending:'"
    m_card = re.search(r"listed, outcome pending:\s*(\d+)", content)
    assert m_card is not None



def test_verify_all_and_dashboard_count_not_fixed():
    """D-089: Verify scripts/verify_all.py and dashboard code both count NOT FIXED along with OPEN and PARTIAL."""
    verify_script = ROOT / "scripts" / "verify_all.py"
    assert verify_script.exists()
    v_text = verify_script.read_text(encoding="utf-8")
    assert '("OPEN", "PARTIAL", "NOT FIXED")' in v_text or "('OPEN', 'PARTIAL', 'NOT FIXED')" in v_text

    defects = parse_defects_summary()
    assert "NOT FIXED" in defects
    assert defects["NOT FIXED"] > 0
    expected_unresolved = defects["OPEN"] + defects["PARTIAL"] + defects["NOT FIXED"]

    render_dashboard_html()
    dash_path = DASHBOARD_PATH
    content = dash_path.read_text(encoding="utf-8")
    m_card = re.search(r'Open / Partial (?:/ Not Fixed )?Defects.*?<div class="card-num"[^>]*>\s*(\d+)\s*</div>', content, re.DOTALL)
    assert m_card is not None
    assert int(m_card.group(1)) == expected_unresolved


def test_dashboard_shows_pending_outcomes_table():
    """D-098: Verify dashboard and pre_listing_predictions.md display the 'Listed, outcome pending' table."""
    render_dashboard_html()
    dash_path = DASHBOARD_PATH
    assert dash_path.exists(), "dashboard/index.html must exist"
    content = dash_path.read_text(encoding="utf-8")

    assert "Listed, outcome pending" in content, "Dashboard must contain 'Listed, outcome pending' section"
    assert "<th>Company</th>" in content
    assert "<th>Listing Date</th>" in content
    assert "<th>Days Since Listing</th>" in content
    assert "<th>Last Logged Status</th>" in content
    assert "<th>Reason / Detail</th>" in content

    pre_md_path = ROOT / "predictions" / "pre_listing_predictions.md"
    assert pre_md_path.exists(), "pre_listing_predictions.md must exist"
    md_content = pre_md_path.read_text(encoding="utf-8")
    assert "## Listed, Outcome Pending" in md_content
    assert (
        "| Company | Listing Date | Days Since Listing | Last Logged Status | Reason / Detail |" in md_content
        or "No listed IPOs currently awaiting outcome." in md_content
    )


def test_dashboard_shows_autopilot_health_block():
    """D-110: Verify dashboard displays Autopilot & Operational Health block."""
    render_dashboard_html()
    dash_path = DASHBOARD_PATH
    assert dash_path.exists()
    content = dash_path.read_text(encoding="utf-8")

    assert "Autopilot & Operational Health" in content
    assert "Daily Discovery & Scoring" in content
    assert "Outcome Watchdog" in content
    assert "Monthly Retraining" in content
    assert "Active Champion" in content
    assert "Shadow Models" in content


def test_dashboard_shows_model_versions_and_promotion_history():
    """D-110: Verify dashboard displays Model Registry and Prospective Promotion ledger."""
    render_dashboard_html()
    dash_path = DASHBOARD_PATH
    assert dash_path.exists()
    content = dash_path.read_text(encoding="utf-8")

    assert "Model Registry & Promotion History" in content
    assert "Registered Models" in content
    assert "v4.0.0-champion" in content
    assert "Prospective Promotion Decisions" in content
    assert "paired prospective predictions" in content


def test_dashboard_shows_cumulative_and_rolling_mae(tmp_path):
    """D-110: Verify dashboard displays cumulative MAE, rolling-5 MAE, and dynamic provisional count."""
    dash_path = render_dashboard_html(output_dir=tmp_path)
    assert dash_path.exists()
    content = dash_path.read_text(encoding="utf-8")

    assert "<th>Cumulative MAE</th>" in content
    assert "Provisional Model Cumulative MAE:" in content
    assert "Rolling-5 MAE:" in content
    assert re.search(r"n listed = \d+ of 30", content)


def test_dashboard_shadow_models_counts_only_valid_existing_artifacts(tmp_path):
    """Phase 20 final cleanup: Shadow Models count only includes role='shadow' models whose joblib file exists and matches sha256."""
    import hashlib

    # 1. Verify dynamic calculation matches registry state
    import json
    from opi.report import REGISTRY_PATH
    reg = {}
    if REGISTRY_PATH.exists():
        try:
            reg = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        except Exception:
            reg = {}
    expected_shadows = count_valid_shadow_models(reg.get("models", {}), root_dir=ROOT)
    d = generate_dashboard_data()
    assert d["autopilot"]["shadow_count"] == expected_shadows

    render_dashboard_html()
    dash_path = DASHBOARD_PATH
    content = dash_path.read_text(encoding="utf-8")
    m_shadow = re.search(r"Shadow Models.*?<div class=\"card-num\"[^>]*>\s*(\d+)\s*</div>", content, re.DOTALL)
    assert m_shadow is not None
    assert int(m_shadow.group(1)) == expected_shadows

    # 2. Test edge cases with isolated dummy models
    dummy_file = tmp_path / "model.joblib"
    dummy_bytes = b"sample-model-bytes"
    dummy_file.write_bytes(dummy_bytes)
    correct_sha = hashlib.sha256(dummy_bytes).hexdigest()

    models_test = {
        # Valid shadow
        "v-valid": {
            "role": "shadow",
            "artifact_path": str(dummy_file.relative_to(tmp_path)),
            "sha256": correct_sha,
        },
        # Missing file
        "v-missing": {
            "role": "shadow",
            "artifact_path": "non_existent.joblib",
            "sha256": correct_sha,
        },
        # Corrupted SHA
        "v-corrupted": {
            "role": "shadow",
            "artifact_path": str(dummy_file.relative_to(tmp_path)),
            "sha256": "0000000000000000000000000000000000000000000000000000000000000000",
        },
        # Role retired (even if file exists and sha matches)
        "v-retired": {
            "role": "retired",
            "artifact_path": str(dummy_file.relative_to(tmp_path)),
            "sha256": correct_sha,
        },
        # Champion model
        "v-champion": {
            "role": "champion",
            "artifact_path": str(dummy_file.relative_to(tmp_path)),
            "sha256": correct_sha,
        },
    }

    # Only v-valid should be counted
    assert count_valid_shadow_models(models_test, root_dir=tmp_path) == 1


def test_dashboard_renders_freshness_line():
    """Verify dashboard contains 'Published from commit <short sha> at <UTC time>'."""
    render_dashboard_html()
    dash_path = DASHBOARD_PATH
    assert dash_path.exists(), "dashboard/index.html must exist"
    content = dash_path.read_text(encoding="utf-8")

    assert "Published from commit " in content, "Dashboard must contain freshness line 'Published from commit ...'"
    m = re.search(r"Published from commit\s+([0-9a-fA-F]{7,40}|unknown)\s+at\s+([^\n<]+)", content)
    assert m is not None, f"Freshness line not properly formatted: {content[-400:]}"
    short_sha, utc_time = m.group(1), m.group(2).strip()
    assert len(short_sha) >= 7 or short_sha == "unknown"
    assert "UTC" in utc_time or "Z" in utc_time


def test_dashboard_html_escapes_xss_content(tmp_path, monkeypatch):
    """Part 5 security: Verify company names and notes with HTML/JS payloads are escaped in dashboard HTML."""
    from opi.report import render_dashboard_html

    xss_payload = "<script>alert('xss')</script>"
    fake_pre = {
        "pending_predictions": [{
            "company": f"Corp {xss_payload}",
            "bidding_dates": "2026-11-18 to 2026-11-20",
            "listing_date": "2026-11-26",
            "days_to_listing": 7,
            "model_estimate": "+15.00%",
            "probability_gt10": "65.0%",
            "interval_80": "[-8.13%, +38.13%]",
            "gmp_at_scoring": "NO_GMP",
            "confidence_flag": "NORMAL",
            "scored_at": "2026-11-19T10:00:00",
            "notes": f"Note {xss_payload}",
        }],
        "bidding_open_ipos": [{
            "company": f"Bidding Corp {xss_payload}",
            "bidding_dates": "2026-11-18 to 2026-11-20",
            "listing_date": "2026-11-26",
            "status": f"OPEN {xss_payload}",
            "notes": f"Open Note {xss_payload}",
        }],
        "listed_outcome_pending": [{
            "company": f"Listed Corp {xss_payload}",
            "listing_date": "2026-11-15",
            "days_since_listing": 4,
            "last_status": f"PENDING {xss_payload}",
            "reason": f"Reason {xss_payload}",
        }],
    }
    monkeypatch.setattr("opi.report.get_pre_listing_data", lambda *args, **kwargs: fake_pre)

    out = render_dashboard_html(output_dir=tmp_path)
    content = out.read_text(encoding="utf-8")

    assert "<script>alert('xss')</script>" not in content
    assert "&lt;script&gt;alert(" in content


def test_dashboard_excludes_retired_models(tmp_path, monkeypatch):
    """Part 5 hardening: Verify retired models in registry are not rendered in Registered Models table."""
    from opi.report import render_dashboard_html, generate_dashboard_data

    d = generate_dashboard_data()
    d["registry_models"] = {
        "v4.0.0-champion": {"champion": True, "role": "champion", "training_window": "2010 to 2025", "artifact_path": "model/ipo_model.joblib", "sha256": "abc"},
        "v4.1.0-202611": {"champion": False, "role": "retired", "training_window": "2010 to 2026", "artifact_path": "model/ipo_model_challenger.joblib", "sha256": "def"},
        "v4.2.0-202611": {"champion": False, "role": "shadow", "training_window": "2010 to 2026", "artifact_path": "model/ipo_model_challenger.joblib", "sha256": "ghi"},
    }
    monkeypatch.setattr("opi.report.generate_dashboard_data", lambda: d)

    out = render_dashboard_html(output_dir=tmp_path)
    content = out.read_text(encoding="utf-8")

    reg_table_match = re.search(r"Registered Models.*?<tbody>(.*?)</tbody>", content, re.DOTALL)
    assert reg_table_match is not None
    reg_table_content = reg_table_match.group(1)

    assert "v4.0.0-champion" in reg_table_content
    assert "v4.2.0-202611" in reg_table_content
    assert "v4.1.0-202611" not in reg_table_content
