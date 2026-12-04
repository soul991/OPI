#!/usr/bin/env python3
"""tests/test_dashboard.py - Regression tests for D-056 / D-071: Dashboard defect counter and cloud run time."""

import json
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


def _build_synthetic_defects_md() -> str:
    return "\n".join([
        "# Synthetic DEFECTS.md",
        "",
        "| ID | Phase introduced | Description | Severity | Status | Due | Test / evidence |",
        "|---|---|---|---|---|---|---|",
        "| D-901 | 33 | Synthetic open defect | High | OPEN | 33 | tests/test_dashboard.py::test_dashboard_counts_not_fixed_defects |",
        "| D-902 | 33 | Synthetic partial defect | Medium | PARTIAL | 33 | tests/test_dashboard.py::test_dashboard_counts_not_fixed_defects |",
        "| D-903 | 33 | Synthetic not fixed defect A | High | NOT FIXED | 33 | tests/test_dashboard.py::test_dashboard_counts_not_fixed_defects |",
        "| D-904 | 33 | Synthetic not fixed defect B | Low | NOT FIXED | 33 | tests/test_dashboard.py::test_dashboard_counts_not_fixed_defects |",
        "| D-905 | 33 | Synthetic fixed defect | Low | FIXED | 33 | tests/test_dashboard.py::test_dashboard_counts_not_fixed_defects |",
        "| D-906 | 33 | Synthetic accepted defect | Low | ACCEPTED | - | README |",
        "",
    ])


def test_dashboard_counts_not_fixed_defects(tmp_path, monkeypatch):
    """D-071 / D-026: Verify NOT FIXED defects are counted via isolated DEFECTS.md without requiring live NOT FIXED rows."""
    from opi.report import count_open_defects

    # 1. Live DEFECTS.md parity check (must work whether live NOT FIXED count is 0 or > 0)
    live_defects = parse_defects_summary()
    assert live_defects.get("NOT FIXED", 0) >= 0
    expected_live = count_open_defects(live_defects)
    assert expected_live == live_defects["OPEN"] + live_defects["PARTIAL"] + live_defects.get("NOT FIXED", 0)

    # 2. Isolated temporary DEFECTS.md containing explicit synthetic NOT FIXED rows
    fake_defects_path = tmp_path / "DEFECTS.md"
    fake_defects_path.write_text(_build_synthetic_defects_md(), encoding="utf-8")
    monkeypatch.setattr("opi.report.DEFECTS_PATH", fake_defects_path)

    defects = parse_defects_summary()
    assert defects["OPEN"] == 1
    assert defects["PARTIAL"] == 1
    assert defects["NOT FIXED"] == 2
    assert defects["FIXED"] == 1
    assert defects["ACCEPTED"] == 1
    assert defects["TOTAL"] == 6

    expected_unresolved = count_open_defects(defects)
    assert expected_unresolved == 4

    d = generate_dashboard_data()
    assert d["autopilot"]["open_alerts_count"] == expected_unresolved

    render_dashboard_html()
    content = DASHBOARD_PATH.read_text(encoding="utf-8")
    m_card = re.search(r"Open / Partial (?:/ Not Fixed )?Defects.*?<div class=\"card-num\"[^>]*>\s*(\d+)\s*</div>", content, re.DOTALL)
    assert m_card is not None
    assert int(m_card.group(1)) == expected_unresolved
    m_sect = re.search(r"Open/Partial/Not Fixed:\s*<strong>(\d+)</strong>", content)
    assert m_sect is not None
    assert int(m_sect.group(1)) == expected_unresolved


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



def test_verify_all_and_dashboard_count_not_fixed(tmp_path, monkeypatch):
    """D-089 / D-026: Verify scripts/verify_all.py and dashboard code agree on OPEN/PARTIAL/NOT FIXED using isolated fixtures and live >=0 parity."""
    import scripts.verify_all as va
    from opi.report import count_open_defects

    verify_script = ROOT / "scripts" / "verify_all.py"
    assert verify_script.exists()
    v_text = verify_script.read_text(encoding="utf-8")
    assert '("OPEN", "PARTIAL", "NOT FIXED")' in v_text or "('OPEN', 'PARTIAL', 'NOT FIXED')" in v_text

    # 1. Live DEFECTS.md parity (>= 0 allowed for NOT FIXED)
    live_defects = parse_defects_summary()
    assert "NOT FIXED" in live_defects
    assert live_defects["NOT FIXED"] >= 0
    expected_live = count_open_defects(live_defects)

    va_live_rows = va.parse_defects()
    assert va_live_rows is not None
    va_live_open = [r for r in va_live_rows if r["status"] in ("OPEN", "PARTIAL", "NOT FIXED")]
    assert len(va_live_open) == expected_live

    render_dashboard_html()
    live_content = DASHBOARD_PATH.read_text(encoding="utf-8")
    m_live = re.search(r'Open / Partial (?:/ Not Fixed )?Defects.*?<div class="card-num"[^>]*>\s*(\d+)\s*</div>', live_content, re.DOTALL)
    assert m_live is not None
    assert int(m_live.group(1)) == expected_live

    # 2. Isolated synthetic DEFECTS.md with explicit NOT FIXED rows
    iso_root = tmp_path / "iso_repo"
    iso_root.mkdir(parents=True, exist_ok=True)
    fake_defects = iso_root / "DEFECTS.md"
    fake_defects.write_text(_build_synthetic_defects_md(), encoding="utf-8")

    monkeypatch.setattr("opi.report.DEFECTS_PATH", fake_defects)
    monkeypatch.setattr(va, "ROOT", iso_root)

    iso_defects = parse_defects_summary()
    assert iso_defects["NOT FIXED"] == 2
    expected_iso = count_open_defects(iso_defects)
    assert expected_iso == 4

    va_iso_rows = va.parse_defects()
    assert va_iso_rows is not None
    va_iso_open = [r for r in va_iso_rows if r["status"] in ("OPEN", "PARTIAL", "NOT FIXED")]
    assert len(va_iso_open) == expected_iso

    render_dashboard_html()
    iso_content = DASHBOARD_PATH.read_text(encoding="utf-8")
    m_iso = re.search(r'Open / Partial (?:/ Not Fixed )?Defects.*?<div class="card-num"[^>]*>\s*(\d+)\s*</div>', iso_content, re.DOTALL)
    assert m_iso is not None
    assert int(m_iso.group(1)) == expected_iso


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
    assert re.search(r"Independent cohort after 4 December 2026: \d+ of 30 verified", content)
    assert "Verified forward headline:" in content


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


def _extract_llm_provider_card(html_content: str) -> str:
    m = re.search(r'<div class="card">\s*<div class="card-label">LLM Provider \(Research\)</div>.*?</div>\s*</div>', html_content, re.DOTALL)
    assert m is not None, "LLM Provider (Research) card not found in rendered HTML"
    return m.group(0)


def test_dashboard_llm_provider_no_mistral_and_default_openrouter(tmp_path, monkeypatch):
    """D-026: generate_dashboard_data and render_dashboard_html never emit hardcoded Mistral and reflect config/research_models.json."""
    monkeypatch.delenv("OPI_LLM_PROVIDER", raising=False)
    cfg = json.loads((ROOT / "config" / "research_models.json").read_text(encoding="utf-8"))
    models = cfg["models"]
    primary_model = models[0]
    model_count = len(models)

    d = generate_dashboard_data()
    out = render_dashboard_html(output_dir=tmp_path)
    content = out.read_text(encoding="utf-8")
    card_html = _extract_llm_provider_card(content)

    assert "mistral" not in d["autopilot"]["openrouter_status"].lower()
    assert "mistral" not in content.lower()
    assert "OpenRouter" in d["autopilot"]["openrouter_status"]
    assert primary_model in card_html
    assert str(model_count) in card_html
    assert "llm_provider_subtitle" in d["autopilot"]
    assert str(model_count) in d["autopilot"]["llm_provider_subtitle"]
    assert primary_model in d["autopilot"]["openrouter_status"] or primary_model in d["autopilot"]["llm_provider_subtitle"]


def test_dashboard_llm_provider_custom_models_config(tmp_path, monkeypatch):
    """D-026: Custom research_models.json list (via monkeypatch or parameter) dynamically updates status and card subtitle."""
    monkeypatch.delenv("OPI_LLM_PROVIDER", raising=False)

    custom_cfg = tmp_path / "custom_research_models.json"
    custom_cfg.write_text(
        json.dumps({"models": ["acme/custom-alpha:free", "acme/custom-beta"]}),
        encoding="utf-8",
    )

    # 1. Via monkeypatched RESEARCH_MODELS_PATH
    monkeypatch.setattr("opi.report.RESEARCH_MODELS_PATH", custom_cfg, raising=False)
    d_mp = generate_dashboard_data()
    out_mp = render_dashboard_html(output_dir=tmp_path / "dash_mp")
    card_mp = _extract_llm_provider_card(out_mp.read_text(encoding="utf-8"))

    assert "acme/custom-alpha:free" in card_mp
    assert "2 model" in card_mp
    assert "1 fallback" in card_mp
    assert "free tier" not in card_mp.lower()
    assert "mistral" not in card_mp.lower()
    assert d_mp["autopilot"]["llm_primary_model"] == "acme/custom-alpha:free"
    assert d_mp["autopilot"]["llm_model_count"] == 2

    # 2. Via explicit parameter with single :free model
    single_cfg = tmp_path / "single_research_models.json"
    single_cfg.write_text(json.dumps({"models": ["acme/solo-model:free"]}), encoding="utf-8")
    d_param = generate_dashboard_data(research_models_path=single_cfg)
    out_param = render_dashboard_html(output_dir=tmp_path / "dash_param", research_models_path=single_cfg)
    card_param = _extract_llm_provider_card(out_param.read_text(encoding="utf-8"))

    assert "acme/solo-model:free" in card_param
    assert "1 model" in card_param
    assert "no fallback" in card_param.lower()
    assert "free tier" in card_param.lower()
    assert d_param["autopilot"]["llm_primary_model"] == "acme/solo-model:free"
    assert d_param["autopilot"]["llm_model_count"] == 1

    # 3. Empty / missing models list must never fall back to static fake model names
    empty_cfg = tmp_path / "empty_models.json"
    empty_cfg.write_text(json.dumps({"models": []}), encoding="utf-8")
    d_empty = generate_dashboard_data(research_models_path=empty_cfg)
    assert d_empty["autopilot"]["llm_model_count"] == 0
    assert "unconfigured" in d_empty["autopilot"]["openrouter_status"].lower()
    assert "mistral" not in d_empty["autopilot"]["openrouter_status"].lower()
    assert "nemotron" not in d_empty["autopilot"]["openrouter_status"].lower()


def test_dashboard_llm_provider_gemini_mock_and_custom_env(tmp_path, monkeypatch):
    """D-026: OPI_LLM_PROVIDER handles gemini, mock, whitespace/empty default, and custom providers."""
    # Gemini (with whitespace and uppercase to verify normalization)
    monkeypatch.setenv("OPI_LLM_PROVIDER", "  GEMINI  ")
    d_gem = generate_dashboard_data()
    out_gem = render_dashboard_html(output_dir=tmp_path / "gem")
    card_gem = _extract_llm_provider_card(out_gem.read_text(encoding="utf-8"))
    assert "Gemini" in d_gem["autopilot"]["openrouter_status"]
    assert "gemini-2.5-flash" in card_gem
    assert "openrouter" not in card_gem.lower()
    assert "mistral" not in card_gem.lower()

    # Mock
    monkeypatch.setenv("OPI_LLM_PROVIDER", "mock")
    d_mock = generate_dashboard_data()
    out_mock = render_dashboard_html(output_dir=tmp_path / "mock")
    card_mock = _extract_llm_provider_card(out_mock.read_text(encoding="utf-8"))
    assert "Mock" in d_mock["autopilot"]["openrouter_status"]
    assert "Mock" in card_mock
    assert "openrouter" not in card_mock.lower()
    assert "mistral" not in card_mock.lower()

    # Unknown / custom provider
    monkeypatch.setenv("OPI_LLM_PROVIDER", "local-vllm")
    d_cust = generate_dashboard_data()
    out_cust = render_dashboard_html(output_dir=tmp_path / "cust")
    card_cust = _extract_llm_provider_card(out_cust.read_text(encoding="utf-8"))
    assert "local-vllm" in d_cust["autopilot"]["openrouter_status"]
    assert "local-vllm" in card_cust
    assert "mistral" not in card_cust.lower()

    # Empty whitespace string defaults to openrouter
    monkeypatch.setenv("OPI_LLM_PROVIDER", "   ")
    d_blank = generate_dashboard_data()
    assert "OpenRouter" in d_blank["autopilot"]["openrouter_status"]


def test_dashboard_html_escapes_dynamic_llm_provider_strings(tmp_path, monkeypatch):
    """D-026: Rendered dashboard HTML safely escapes dynamic LLM provider status and subtitle strings."""
    # 1. XSS via OPI_LLM_PROVIDER
    xss_prov = '<script>alert("xss-prov")</script>'
    monkeypatch.setenv("OPI_LLM_PROVIDER", xss_prov)
    out1 = render_dashboard_html(output_dir=tmp_path / "xss1")
    html1 = out1.read_text(encoding="utf-8")
    assert xss_prov not in html1
    assert "&lt;script&gt;alert(" in html1

    # 2. XSS via custom config/research_models.json model name
    monkeypatch.setenv("OPI_LLM_PROVIDER", "openrouter")
    xss_model = '<img src=x onerror="alert(2)">:free'
    bad_cfg = tmp_path / "xss_models.json"
    bad_cfg.write_text(json.dumps({"models": [xss_model]}), encoding="utf-8")
    out2 = render_dashboard_html(output_dir=tmp_path / "xss2", research_models_path=bad_cfg)
    html2 = out2.read_text(encoding="utf-8")
    assert '<img src=x' not in html2
    assert "&lt;img src=x" in html2

    # 3. XSS via mocked generate_dashboard_data autopilot status/subtitle
    d = generate_dashboard_data()
    d["autopilot"]["openrouter_status"] = '<b>bad</b><script>alert("s")</script>'
    d["autopilot"]["llm_provider_subtitle"] = '<svg onload="alert(3)">'
    monkeypatch.setattr("opi.report.generate_dashboard_data", lambda: d)
    out3 = render_dashboard_html(output_dir=tmp_path / "xss3")
    html3 = out3.read_text(encoding="utf-8")
    assert '<script>alert("s")</script>' not in html3
    assert '<svg onload=' not in html3
    assert '&lt;script&gt;alert(' in html3
    assert '&lt;svg onload=' in html3
