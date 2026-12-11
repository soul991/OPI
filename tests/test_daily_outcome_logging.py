"""Ensure provider bodies stay in evidence rather than daily workflow logs."""
from __future__ import annotations

import csv

import opi.run_daily as daily


def test_daily_does_not_dump_tier2b_sources(tmp_path, monkeypatch, capsys):
    payload = "<html>RAW_PROVIDER_BODY_SENTINEL</html>"
    prediction = tmp_path / "prediction_log.csv"
    prediction.write_text(
        "company,listing_date,status,actual_gain_pct\n"
        "Example IPO,2026-12-09,FORWARD,\n"
    )
    run_log = tmp_path / "run_log.csv"
    monkeypatch.setattr(daily, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(daily, "discover_ipos", lambda: [])
    monkeypatch.setattr(daily, "render_dashboard_html", lambda: tmp_path / "dummy.html")
    monkeypatch.setattr("opi.market.ensure_market_evidence_for_listed_dates", lambda **_: {})
    monkeypatch.setattr("scripts.watchdog.check_missing_outcomes", lambda **_: (True, "ok", []))
    monkeypatch.setattr("scripts.watchdog.check_unlogged_closing_ipos", lambda **_: (True, "ok", []))
    monkeypatch.setattr(
        daily, "execute_two_tier_outcome_chain", lambda **_: {
            "status": "SKIPPED_TIER2B_UNAVAILABLE",
            "reason": "Second provider had no verified opening quote",
            "sources": [{"raw_bytes": payload.encode()}],
        },
    )
    daily.run_daily_forward_test(log_path=prediction, run_log_path=run_log)
    stdout = capsys.readouterr().out
    assert "SKIPPED_TIER2B_UNAVAILABLE: Second provider had no verified opening quote" in stdout
    assert "RAW_PROVIDER_BODY_SENTINEL" not in stdout + run_log.read_text()
    with run_log.open() as f:
        outcomes = [r for r in csv.DictReader(f) if r["action"] == "ACTUALS"]
    assert [r["status"] for r in outcomes] == ["SKIPPED_FETCH_FAILED"]
    assert "SKIPPED_TIER2B_UNAVAILABLE" in outcomes[0]["details"]


def test_outcome_diagnostic_is_single_line_bounded_and_redacted(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sample_private_key")
    status, reason = daily._outcome_diagnostic(
        {"status": "SKIPPED_FETCH_FAILED", "reason": "Lookup failed\nsample_private_key " + "x" * 500}
    )
    assert status == "SKIPPED_FETCH_FAILED"
    assert "\n" not in reason and len(reason) == 350 and "sample_private_key" not in reason
    assert daily._outcome_diagnostic(
        {"status": "<bad>", "reason": "<html>provider details</html>"}
    ) == ("UNKNOWN_OUTCOME_STATUS", "Provider returned markup; check the saved pending evidence.")
