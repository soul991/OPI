"""Streamlit UI tests for OPI application using AppTest (D-159 / A13, A05, A08)."""

import json
import logging
import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from opi.net_guard import NetworkGuardError

APP_PATH = str(Path(__file__).resolve().parents[1] / "app" / "main.py")
FORBIDDEN_ADVISORY = [
    "apply now",
    "avoid this",
    "strong buy",
    "sell recommendation",
    "investment advice",
]


@pytest.fixture(autouse=True)
def test_env_setup(monkeypatch):
    monkeypatch.setenv("OPI_ENV", "test")


def _install_isolated_mock_runner(monkeypatch, tmp_path, *, html_fixtures=None, mock_fixtures=None):
    """Wrap opi.research_agent.execute_research_run so tests write only to tmp_path."""
    import opi.research_agent as ra

    orig_run = ra.execute_research_run
    calls = []

    def wrapped_run(company_name, *args, **kwargs):
        calls.append(company_name)
        if html_fixtures is not None:
            kwargs.setdefault("html_fixtures", html_fixtures)
        if mock_fixtures is not None:
            kwargs.setdefault("mock_fixtures", mock_fixtures)
        return orig_run(
            company_name,
            *args,
            output_dir=tmp_path / "runs",
            evidence_dir=tmp_path / "evidence",
            **kwargs,
        )

    monkeypatch.setattr(ra, "execute_research_run", wrapped_run)
    return calls


def _rendered_ui_text(at: AppTest) -> str:
    parts = (
        [el.value for el in at.title]
        + [el.value for el in at.subheader]
        + [el.value for el in at.markdown]
        + [el.value for el in at.caption]
        + [el.value for el in at.info]
        + [el.value for el in at.warning]
        + [el.value for el in at.error]
        + [el.value for el in at.success]
    )
    return "\n".join(str(p) for p in parts)


def test_streamlit_app_renders_cleanly(monkeypatch):
    """Initial load renders cleanly without exceptions, auto-run metrics, or advisory phrasing."""
    import opi.research_agent as ra

    def fail_if_called(*args, **kwargs):
        raise AssertionError("execute_research_run must not run on initial load")

    monkeypatch.setattr(ra, "execute_research_run", fail_if_called)

    at = AppTest.from_file(APP_PATH).run(timeout=30)
    assert not at.exception, f"App raised unhandled exception: {at.exception}"
    assert not at.error, f"Unexpected error on initial render: {[e.value for e in at.error]}"

    assert len(at.title) >= 1
    assert "Indian Mainboard IPO" in at.title[0].value

    captions = [c.value for c in at.caption]
    assert any("Decision aid, not financial advice" in c for c in captions)

    assert len(at.metric) == 0, "No prediction metrics should render before clicking Analyze IPO"
    assert len(at.info) >= 1

    ui_text = _rendered_ui_text(at)
    for forbidden_leak in ("OPENROUTER_API_KEY", "GEMINI_API_KEY", "OPI_ENV", "Traceback"):
        assert forbidden_leak not in ui_text
    for forbidden in FORBIDDEN_ADVISORY:
        assert forbidden not in ui_text.lower(), f"Forbidden advisory phrase '{forbidden}' found in app UI"


def test_initial_render_does_not_invoke_research_run(monkeypatch):
    """Initial render and text edits without clicking Analyze IPO never invoke execute_research_run."""
    import opi.research_agent as ra

    calls = []

    def spy_research_run(company_name, *args, **kwargs):
        calls.append(company_name)
        raise AssertionError("execute_research_run should not be invoked without clicking Analyze IPO")

    monkeypatch.setattr(ra, "execute_research_run", spy_research_run)

    # 1. Default non-empty text_input on initial load
    at = AppTest.from_file(APP_PATH).run(timeout=30)
    assert not at.exception
    assert calls == []

    # 2. User edits text_input and reruns without clicking Analyze IPO
    at.text_input[0].set_value("Hyundai Motor India").run(timeout=30)
    assert not at.exception
    assert calls == []
    assert len(at.metric) == 0


def test_analyze_button_click_invokes_research_and_renders_grounded_results(monkeypatch, tmp_path):
    """Clicking Analyze IPO executes grounded research, renders metrics/governance, and updates dynamically."""
    import app.main as app_main

    today = date.today()
    open_d = (today - timedelta(days=3)).isoformat()
    close_d = (today - timedelta(days=1)).isoformat()
    list_d = (today + timedelta(days=5)).isoformat()
    company = "Mock Grounded IPO Ltd"
    mock_html = (
        f"<html><body><h1>{company}</h1>"
        f"<p>IPO Open Date {open_d} | IPO Close Date {close_d} | Tentative Listing Date {list_d}</p>"
        "<p>Issue Price Rs 271 per share. Total Issue Size Rs 712.31 Cr. OFS 100%. Minimum Lot Size 55 Shares.</p>"
        "<p>QIB 256.65x NII 203.21x Retail 30.55x Total Subscription 131.73x</p>"
        "<p>P/E ratio of 40.69 vs Peer group median P/E 51.39. Debt to equity ratio 0.15.</p>"
        "<p>Industry: Industrial & Manufacturing. Listing at BSE, NSE.</p>"
        "<p>GMP 30.26% Nifty 30d return -3.03% India VIX 14.12 Recent IPO average gain 17.22%</p>"
        "</body></html>"
    )
    custom_fixture = {
        company: {
            "company": company,
            "open_date": {"value": open_d, "quote": f"IPO Open Date {open_d}", "url": "https://www.chittorgarh.com/ipo/mock-ipo"},
            "close_date": {"value": close_d, "quote": f"IPO Close Date {close_d}", "url": "https://www.chittorgarh.com/ipo/mock-ipo"},
            "listing_date": {"value": list_d, "quote": f"Tentative Listing Date {list_d}", "url": "https://www.chittorgarh.com/ipo/mock-ipo"},
            "issue_price": {"value": 271.0, "quote": "Issue Price Rs 271 per share", "url": "https://www.chittorgarh.com/ipo/mock-ipo"},
            "issue_size_cr": {"value": 712.31, "quote": "Total Issue Size Rs 712.31 Cr", "url": "https://www.chittorgarh.com/ipo/mock-ipo"},
            "fresh_issue_pct": {"value": 0.0, "quote": "OFS 100%", "url": "https://www.chittorgarh.com/ipo/mock-ipo"},
            "ofs_pct": {"value": 100.0, "quote": "OFS 100%", "url": "https://www.chittorgarh.com/ipo/mock-ipo"},
            "lot_size": {"value": 55, "quote": "Minimum Lot Size 55 Shares", "url": "https://www.chittorgarh.com/ipo/mock-ipo"},
            "sub_qib": {"value": 256.65, "quote": "QIB 256.65x", "url": "https://www.chittorgarh.com/ipo/mock-ipo"},
            "sub_nii": {"value": 203.21, "quote": "NII 203.21x", "url": "https://www.chittorgarh.com/ipo/mock-ipo"},
            "sub_retail": {"value": 30.55, "quote": "Retail 30.55x", "url": "https://www.chittorgarh.com/ipo/mock-ipo"},
            "sub_total": {"value": 131.73, "quote": "Total Subscription 131.73x", "url": "https://www.chittorgarh.com/ipo/mock-ipo"},
            "pe_ratio": {"value": 40.69, "quote": "P/E ratio of 40.69", "url": "https://www.chittorgarh.com/ipo/mock-ipo"},
            "peer_median_pe": {"value": 51.39, "quote": "Peer group median P/E 51.39", "url": "https://www.chittorgarh.com/ipo/mock-ipo"},
            "debt_equity": {"value": 0.15, "quote": "Debt to equity ratio 0.15", "url": "https://www.chittorgarh.com/ipo/mock-ipo"},
            "sector": {"value": "Industrial & Manufacturing", "quote": "Industry: Industrial & Manufacturing", "url": "https://www.chittorgarh.com/ipo/mock-ipo"},
            "exchange": {"value": "BOTH", "quote": "Listing at BSE, NSE", "url": "https://www.chittorgarh.com/ipo/mock-ipo"},
            "gmp_pct": {"value": 30.26, "quote": "GMP 30.26%", "url": "https://www.investorgain.com/mock-gmp"},
            "nifty_30d_return": {"value": -3.03, "quote": "Nifty 30d return -3.03%", "url": "https://www.investorgain.com/mock-gmp"},
            "india_vix": {"value": 14.12, "quote": "India VIX 14.12", "url": "https://www.investorgain.com/mock-gmp"},
            "recent_ipo_avg_gain": {"value": 17.22, "quote": "Recent IPO average gain 17.22%", "url": "https://www.investorgain.com/mock-gmp"},
        }
    }

    calls = _install_isolated_mock_runner(
        monkeypatch,
        tmp_path,
        html_fixtures={"default": mock_html},
        mock_fixtures=custom_fixture,
    )

    at = AppTest.from_file(APP_PATH).run(timeout=30)
    assert not at.exception
    assert calls == []

    at.text_input[0].set_value(company)
    at.button[0].click().run(timeout=30)

    assert not at.exception, f"App raised unhandled exception: {at.exception}"
    assert not at.error, f"Unexpected error after Analyze IPO click: {[e.value for e in at.error]}"
    assert calls == [company]

    metric_labels = [m.label for m in at.metric]
    assert "Estimated Listing Gain" in metric_labels
    assert "80% Conformal Interval" in metric_labels
    assert "Active Champion Model" in metric_labels

    reg_data = json.loads((Path(__file__).resolve().parents[1] / "model" / "registry.json").read_text(encoding="utf-8"))
    expected_champ = reg_data["active_champion"]
    champ_metric = next(m for m in at.metric if m.label == "Active Champion Model")
    assert expected_champ in str(champ_metric.value)

    captions = [c.value for c in at.caption]
    assert any("Decision aid, not financial advice" in c for c in captions)
    gov_captions = [c for c in captions if "Governance Policy:" in c]
    assert len(gov_captions) == 1
    gov_text = gov_captions[0]
    assert "read-only" in gov_text.lower()
    assert "workflow_dispatch" in gov_text
    assert "model-promotion" in gov_text
    assert "PR" in gov_text or "pull request" in gov_text.lower()

    ui_text = _rendered_ui_text(at).lower()
    for forbidden in FORBIDDEN_ADVISORY:
        assert forbidden not in ui_text, f"Forbidden advisory phrase '{forbidden}' found in app UI"

    # Verify AppTest dynamically reflects changes in model/registry.json on rerun
    orig_read_text = Path.read_text

    def fake_registry_read(self, *args, **kwargs):
        if self.name == "registry.json" and self.parent.name == "model":
            return json.dumps({
                "active_champion": "v5.0.0-dynamic",
                "models": {"v5.0.0-dynamic": {"calibration": "platt_logistic"}},
            })
        return orig_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", fake_registry_read)
    at.run(timeout=30)
    assert not at.exception
    updated_champ_metric = next(m for m in at.metric if m.label == "Active Champion Model")
    assert updated_champ_metric.value == "v5.0.0-dynamic (Platt-calibrated)"

    # Verify safe fallback when registry.json is missing
    missing_root = tmp_path / "missing_repo"
    monkeypatch.setattr(app_main, "ROOT_DIR", missing_root)
    assert app_main.get_active_champion_display() == "unavailable"


def test_probability_hidden_outside_calibrated_range(monkeypatch, tmp_path):
    """D-029: Verify that probabilities outside the measured calibrated range are hidden after Analyze click."""
    import opi.score as score_module
    from app.main import get_calibrated_probability_range

    cal_min, cal_max = get_calibrated_probability_range()
    assert 0.05 < cal_min < 0.15
    assert 0.80 < cal_max < 0.95

    _install_isolated_mock_runner(monkeypatch, tmp_path)

    orig_score = score_module.score_ipo

    def fake_score(data):
        res = orig_score(data)
        res["prob_gt10"] = 0.965
        return res

    monkeypatch.setattr(score_module, "score_ipo", fake_score)

    at = AppTest.from_file(APP_PATH).run(timeout=30)
    assert not at.exception
    assert len(at.metric) == 0

    at.button[0].click().run(timeout=30)
    assert not at.exception
    metric_values = [m.value for m in at.metric]
    assert "not shown: outside measured range" in metric_values


def test_table_values_are_strings(monkeypatch, tmp_path):
    """D-033: Verify that all values in the grounding evidence table are rendered as strings after click."""
    _install_isolated_mock_runner(monkeypatch, tmp_path)

    at = AppTest.from_file(APP_PATH).run(timeout=30)
    assert not at.exception
    assert len(at.dataframe) == 0

    at.button[0].click().run(timeout=30)
    assert not at.exception
    dfs = at.dataframe
    assert len(dfs) >= 1
    df = dfs[0].value
    assert "Grounded Value" in df.columns
    assert "Raw Value" in df.columns
    for val in df["Grounded Value"]:
        assert isinstance(val, str), f"Grounded Value {val!r} is not string: {type(val)}"
    for val in df["Raw Value"]:
        assert isinstance(val, str), f"Raw Value {val!r} is not string: {type(val)}"


def test_app_handles_missing_openrouter_key_without_crash(monkeypatch, caplog):
    """D-159 (supersedes D-137): Missing API keys and unexpected errors fail safely on click without leaking secrets."""
    import opi.research_agent as ra

    for env_var in ("OPI_ENV", "OPENROUTER_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(env_var, raising=False)

    # Initial load must succeed cleanly without invoking research or rendering API errors
    at = AppTest.from_file(APP_PATH).run(timeout=30)
    assert not at.exception, f"App raised unhandled exception: {at.exception}"
    assert not at.error, f"Initial load should not emit errors: {[e.value for e in at.error]}"

    # Clicking Analyze IPO triggers missing OPENROUTER_API_KEY error -> caught, logged, safe UI error
    caplog.clear()
    with caplog.at_level(logging.ERROR):
        at.button[0].click().run(timeout=30)

    assert not at.exception, f"App raised unhandled exception: {at.exception}"
    assert len(at.error) == 1
    assert "OPENROUTER_API_KEY" in caplog.text

    ui_text = _rendered_ui_text(at)
    for sensitive in ("OPENROUTER_API_KEY", "GEMINI_API_KEY", "OPI_ENV", "OpenRouterResearchProvider", "Traceback", ".py"):
        assert sensitive not in ui_text, f"Sensitive detail '{sensitive}' leaked to UI: {ui_text}"

    # Unexpected RuntimeError with internal secret/path must also log server-side and hide details from UI
    monkeypatch.setenv("OPI_ENV", "test")

    def boom(*args, **kwargs):
        raise RuntimeError("INTERNAL_SECRET_XYZ_999 failed reading /var/secrets/api_key.json")

    monkeypatch.setattr(ra, "execute_research_run", boom)
    at2 = AppTest.from_file(APP_PATH).run(timeout=30)
    assert not at2.exception
    assert not at2.error

    caplog.clear()
    with caplog.at_level(logging.ERROR):
        at2.button[0].click().run(timeout=30)

    assert not at2.exception
    assert len(at2.error) == 1
    assert "INTERNAL_SECRET_XYZ_999" in caplog.text

    ui_text2 = _rendered_ui_text(at2)
    for sensitive in ("INTERNAL_SECRET_XYZ_999", "/var/secrets/api_key.json", "Traceback", "RuntimeError"):
        assert sensitive not in ui_text2, f"Sensitive exception string '{sensitive}' leaked to UI: {ui_text2}"

    # Bare import outside OPI_ENV=test / OPENROUTER_API_KEY exits cleanly
    repo_root = str(Path(__file__).resolve().parents[1])
    clean_env = os.environ.copy()
    for env_var in ("OPI_ENV", "OPENROUTER_API_KEY", "GEMINI_API_KEY"):
        clean_env.pop(env_var, None)

    proc = subprocess.run(
        [sys.executable, "-c", "import app.main"],
        cwd=repo_root,
        env=clean_env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, f"Bare import failed (rc={proc.returncode}):\n{proc.stderr}"
    assert "Traceback" not in proc.stderr
    assert "ValueError" not in proc.stderr
    assert "KeyError" not in proc.stderr


def test_network_guard_error_renders_safe_message(monkeypatch, caplog):
    """A05/A13: NetworkGuardError or 'source not permitted' renders safely without internal URLs or tracebacks."""
    import opi.research_agent as ra

    cases = [
        (
            NetworkGuardError("source not permitted: host not in allowlist https://169.254.169.254/latest/meta-data/"),
            ("169.254.169.254", "latest/meta-data", "host not in allowlist", "https://", "Traceback", "NetworkGuardError"),
        ),
        (
            RuntimeError("source not permitted: blocked http://10.0.0.42:8080/internal-admin"),
            ("10.0.0.42", "internal-admin", "http://", "Traceback", "RuntimeError"),
        ),
    ]

    for exc_to_raise, forbidden_tokens in cases:
        def raise_guard(*args, _exc=exc_to_raise, **kwargs):
            raise _exc

        monkeypatch.setattr(ra, "execute_research_run", raise_guard)

        at = AppTest.from_file(APP_PATH).run(timeout=30)
        assert not at.exception
        assert not at.error

        caplog.clear()
        with caplog.at_level(logging.ERROR):
            at.button[0].click().run(timeout=30)

        assert not at.exception
        assert len(at.error) == 1
        assert "source not permitted" in at.error[0].value.lower()
        assert "source not permitted" in caplog.text.lower()

        ui_text = _rendered_ui_text(at)
        for token in forbidden_tokens:
            assert token not in ui_text, f"Internal detail '{token}' leaked into UI: {ui_text}"
