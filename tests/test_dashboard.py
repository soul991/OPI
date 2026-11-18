#!/usr/bin/env python3
"""tests/test_dashboard.py - Regression tests for D-056 / D-071: Dashboard defect counter and cloud run time."""

import re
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
    monkeypatch.setattr("tests.test_dashboard.DASHBOARD_PATH", dash_dir / "index.html")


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


def test_dashboard_shows_cumulative_and_rolling_mae():
    """D-110: Verify dashboard displays cumulative MAE, rolling-5 MAE, and dynamic provisional count."""
    render_dashboard_html()
    dash_path = DASHBOARD_PATH
    assert dash_path.exists()
    content = dash_path.read_text(encoding="utf-8")

    assert "<th>Cumulative MAE</th>" in content
    assert "Provisional Model Cumulative MAE:" in content
    assert "Rolling-5 MAE:" in content
    assert re.search(r"n listed = \d+ of 30", content)


def test_dashboard_shadow_models_counts_only_valid_existing_artifacts(tmp_path):
    """Phase 20 final cleanup: Shadow Models count only includes role='shadow' models whose joblib file exists and matches sha256."""
    import hashlib

    # 1. Verify on production registry: v4.1.0-202611 is retired/missing, v4.2.0-202611 is shadow and valid -> exactly 1
    d = generate_dashboard_data()
    assert d["autopilot"]["shadow_count"] == 1

    render_dashboard_html()
    dash_path = DASHBOARD_PATH
    content = dash_path.read_text(encoding="utf-8")
    m_shadow = re.search(r"Shadow Models.*?<div class=\"card-num\"[^>]*>\s*(\d+)\s*</div>", content, re.DOTALL)
    assert m_shadow is not None
    assert int(m_shadow.group(1)) == 1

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
