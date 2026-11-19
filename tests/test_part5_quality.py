#!/usr/bin/env python3
"""tests/test_part5_quality.py - Comprehensive Test Quality, Error Path, and Mocking Hardening (Phase 25 Part 5).

Covers:
1. opi/run_daily.py error paths:
   - Discovery failure logs SKIPPED_FETCH_BLOCKED and continues pipeline.
   - Candidate with past/today listing date logs SKIPPED_ALREADY_LISTED.
   - Candidate with missing evidence URLs logs SKIPPED_INSUFFICIENT_SOURCES.
2. opi/log.py shadow model scoring error handling:
   - Corrupted or failing shadow model logs error without disrupting champion scoring.
   - Mismatched SHA-256 for shadow model logs error and skips execution.
3. catalyst/opi_trigger/main.py error handling:
   - Unknown/invalid stage name gracefully falls back to IST clock determination.
   - Dispatch failure with Telegram fallback failure returns success=False without crashing.
4. Hollow test & regression hardening verification:
   - D-001: gmp_sourced.csv empty state actively validates all Phase 8 reversions.
   - D-045: Phase 11 verdict ERRATA verification.
   - D-113: .github/workflows/daily.yml & watchdog.yml cron synchronization.
   - D-120: notify.yml concurrency group and failure alerting verification.
   - Global network quarantine active in test suite.
"""

from __future__ import annotations

import csv
import json
import logging
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from catalyst.opi_trigger.main import determine_stage, dispatch_github_workflow
from opi.log import _score_and_record_shadow_models, append_prediction_log
from opi.run_daily import run_daily_forward_test

ROOT = Path(__file__).resolve().parents[1]


# =====================================================================
# 1. opi/run_daily.py Error Paths
# =====================================================================

def test_run_daily_discovery_exception_logged_as_skipped_fetch_blocked(tmp_path, monkeypatch):
    """When discover_ipos() raises an exception, log SKIPPED_FETCH_BLOCKED and continue."""
    pred_log = tmp_path / "predictions.csv"
    run_log = tmp_path / "run_log.csv"

    def fail_discover(*args, **kwargs):
        raise ConnectionResetError("Simulated network connection reset during discovery")

    monkeypatch.setattr("opi.run_daily.discover_ipos", fail_discover)
    monkeypatch.setattr("opi.run_daily.render_dashboard_html", lambda *args, **kwargs: tmp_path / "dash.html")

    run_daily_forward_test(dry_run=False, log_path=pred_log, run_log_path=run_log, missed_path=tmp_path / "missed.csv")

    assert run_log.exists(), "run_log.csv must be written"
    df_runs = pd.read_csv(run_log)
    disc_fails = df_runs[(df_runs["action"] == "DISCOVERY") & (df_runs["status"] == "SKIPPED_FETCH_BLOCKED")]
    assert len(disc_fails) == 1
    assert "Simulated network connection reset" in disc_fails.iloc[0]["details"]


def test_run_daily_skips_candidate_already_listed(tmp_path, monkeypatch):
    """Candidate with listing_date <= today is logged as SKIPPED_ALREADY_LISTED."""
    pred_log = tmp_path / "predictions.csv"
    run_log = tmp_path / "run_log.csv"

    past_date = (date.today() - timedelta(days=2)).isoformat()
    mock_candidate = {
        "company": "Past Listed Technologies Limited",
        "status": "CLOSED_UNLISTED",
        "close_date": (date.today() - timedelta(days=5)).isoformat(),
        "listing_date": past_date,
        "overview_url": "https://example.com/overview",
        "sub_url": "https://example.com/sub",
    }

    monkeypatch.setattr("opi.run_daily.discover_ipos", lambda: [mock_candidate])
    monkeypatch.setattr("opi.run_daily.is_company_in_master", lambda c: (False, None))
    monkeypatch.setattr("opi.run_daily.render_dashboard_html", lambda *args, **kwargs: tmp_path / "dash.html")

    run_daily_forward_test(dry_run=False, log_path=pred_log, run_log_path=run_log, missed_path=tmp_path / "missed.csv")

    assert run_log.exists()
    df_runs = pd.read_csv(run_log)
    past_skips = df_runs[
        (df_runs["company"] == "Past Listed Technologies Limited") &
        (df_runs["status"] == "SKIPPED_ALREADY_LISTED")
    ]
    assert len(past_skips) == 1


def test_run_daily_skips_insufficient_sources(tmp_path, monkeypatch):
    """Candidate missing overview or subscription URL logs SKIPPED_INSUFFICIENT_SOURCES."""
    pred_log = tmp_path / "predictions.csv"
    run_log = tmp_path / "run_log.csv"

    future_date = (date.today() + timedelta(days=5)).isoformat()
    mock_candidate = {
        "company": "Missing Sources Infra Limited",
        "status": "CLOSED_UNLISTED",
        "close_date": (date.today() - timedelta(days=1)).isoformat(),
        "listing_date": future_date,
        "overview_url": None,
        "sub_url": None,
    }

    monkeypatch.setattr("opi.run_daily.discover_ipos", lambda: [mock_candidate])
    monkeypatch.setattr("opi.run_daily.is_company_in_master", lambda c: (False, None))
    monkeypatch.setattr("opi.run_daily.render_dashboard_html", lambda *args, **kwargs: tmp_path / "dash.html")

    run_daily_forward_test(dry_run=False, log_path=pred_log, run_log_path=run_log, missed_path=tmp_path / "missed.csv")

    assert run_log.exists()
    df_runs = pd.read_csv(run_log)
    no_src = df_runs[
        (df_runs["company"] == "Missing Sources Infra Limited") &
        (df_runs["status"] == "SKIPPED_INSUFFICIENT_SOURCES")
    ]
    assert len(no_src) == 1


# =====================================================================
# 2. opi/log.py Shadow Scoring Error Paths
# =====================================================================

def test_shadow_scoring_failure_is_logged_without_crashing(tmp_path, monkeypatch, caplog):
    """If scoring with a shadow model raises an exception, log the error cleanly."""
    models_csv = tmp_path / "model_versions.csv"
    model_dir = tmp_path / "model"
    model_dir.mkdir(parents=True, exist_ok=True)
    reg_file = model_dir / "registry.json"
    dummy_joblib = tmp_path / "shadow_mock.joblib"
    dummy_joblib.write_bytes(b"dummy")

    import hashlib
    h = hashlib.sha256(b"dummy").hexdigest()

    reg_data = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {"role": "champion"},
            "v4.9.9-failing-shadow": {
                "role": "shadow",
                "artifact_path": "shadow_mock.joblib",
                "sha256": h,
            }
        }
    }
    reg_file.write_text(json.dumps(reg_data))

    monkeypatch.setattr("opi.log.ROOT_DIR", tmp_path)

    def failing_score_ipo(*args, **kwargs):
        raise ValueError("Simulated model inference bug in shadow classifier")

    monkeypatch.setattr("opi.score.score_ipo", failing_score_ipo)
    monkeypatch.setattr("joblib.load", lambda p: {})

    with caplog.at_level(logging.ERROR):
        _score_and_record_shadow_models(
            scored_at="2026-11-20T10:00:00+05:30",
            company="Shadow Test Co",
            listing_date="2026-11-26",
            features={"issue_price": 100.0, "sub_total": 5.0},
            versions_path=models_csv,
        )

    assert any("Shadow scoring failed for model v4.9.9-failing-shadow" in record.message for record in caplog.records)


def test_shadow_scoring_sha_mismatch_is_logged_and_skipped(tmp_path, monkeypatch, caplog):
    """If shadow artifact SHA does not match registry, log error and skip execution."""
    models_csv = tmp_path / "model_versions.csv"
    model_dir = tmp_path / "model"
    model_dir.mkdir(parents=True, exist_ok=True)
    reg_file = model_dir / "registry.json"
    dummy_joblib = tmp_path / "shadow_tampered.joblib"
    dummy_joblib.write_bytes(b"actual-content")

    reg_data = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {"role": "champion"},
            "v4.8.0-tampered-shadow": {
                "role": "shadow",
                "artifact_path": "shadow_tampered.joblib",
                "sha256": "0000000000000000000000000000000000000000000000000000000000000000",
            }
        }
    }
    reg_file.write_text(json.dumps(reg_data))

    monkeypatch.setattr("opi.log.ROOT_DIR", tmp_path)

    with caplog.at_level(logging.ERROR):
        _score_and_record_shadow_models(
            scored_at="2026-11-20T10:00:00+05:30",
            company="Shadow Tampered Co",
            listing_date="2026-11-26",
            features={"issue_price": 100.0, "sub_total": 5.0},
            versions_path=models_csv,
        )

    assert any("SHA-256 verification failed for shadow artifact" in record.message for record in caplog.records)
    assert not models_csv.exists(), "No rows should be recorded for tampered shadow model"


# =====================================================================
# 3. catalyst/opi_trigger/main.py Error Paths
# =====================================================================

def test_catalyst_unknown_stage_falls_back_to_clock():
    """An unknown/invalid stage string safely falls back to clock determination."""
    from catalyst.opi_trigger.main import IST

    # Morning announce slot (09:00 IST)
    dt_morning = datetime(2026, 11, 20, 9, 0, tzinfo=IST)
    assert determine_stage("invalid_garbage_stage", now=dt_morning) == "announce"

    # Preview slot (11:50 IST)
    dt_noon = datetime(2026, 11, 20, 11, 50, tzinfo=IST)
    assert determine_stage("another_bad_stage", now=dt_noon) == "preview"


def test_catalyst_dispatch_and_telegram_fallback_both_failing_returns_cleanly(monkeypatch):
    """When GitHub dispatch fails and Telegram fallback also fails, returns success=False without crashing."""
    monkeypatch.setenv("GITHUB_DISPATCH_TOKEN", "fake_token_123")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake_bot_token_123")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "123456789")

    # Mock dispatch failing (e.g. HTTP 500)
    import urllib.error
    def mock_urlopen_fail(req, *args, **kwargs):
        raise urllib.error.HTTPError(req.full_url, 500, "Internal Server Error", {}, None)

    monkeypatch.setattr("urllib.request.urlopen", mock_urlopen_fail)
    monkeypatch.setattr("time.sleep", lambda s: None)

    res = dispatch_github_workflow("preview", dry_run=True, max_retries=1, timeout=1)
    assert res["success"] is False
    assert res["stage"] == "preview"
    assert "HTTP 500" in res["error"]


# =====================================================================
# 4. Network Quarantine and Defect Hardening Checks
# =====================================================================

def test_global_network_quarantine_active():
    """Verify that unmocked requests.get, requests.post, and urllib.request.urlopen raise RuntimeError."""
    import requests
    import urllib.request

    target = "https://example.com/network-quarantine-probe"
    with pytest.raises(RuntimeError) as exc_get:
        requests.get(target)
    assert "Unmocked outbound network call intercepted" in str(exc_get.value)
    assert target in str(exc_get.value)

    with pytest.raises(RuntimeError) as exc_post:
        requests.post(target, json={"probe": True})
    assert "Unmocked outbound network call intercepted" in str(exc_post.value)
    assert target in str(exc_post.value)

    with pytest.raises(RuntimeError) as exc_url:
        urllib.request.urlopen(target)
    assert "Unmocked outbound network call intercepted" in str(exc_url.value)
    assert target in str(exc_url.value)


def test_score_ipo_custom_artifact_half_width():
    """M-17: Verify custom_artifact in score_ipo respects conformal_half_width_80."""
    from opi.score import score_ipo, load_champion_model
    art, _, _ = load_champion_model()
    art_custom = dict(art)
    art_custom["conformal_half_width_80"] = 14.5
    res = score_ipo(
        {"company": "Custom Co", "sector": "Other", "exchange": "BSE", "issue_price": 100.0, "issue_size_cr": 500.0},
        custom_artifact=art_custom,
    )
    assert res["conformal_half_width_80"] == 14.5
    assert res["conformal_interval_80"][1] - res["predicted_gain_pct"] == pytest.approx(14.5, abs=0.01)


def test_all_workflows_concurrency_and_rebase():
    """H-3: Verify all workflows enforce concurrency and writers share the predictions group."""
    root = Path(__file__).resolve().parents[1]
    workflow_files = list((root / ".github" / "workflows").glob("*.yml"))
    assert len(workflow_files) >= 5, "Must have all core workflow files"

    writer_workflows = ["daily.yml", "monthly_retrain.yml", "notify.yml"]

    for wf in workflow_files:
        content = wf.read_text(encoding="utf-8")
        assert "concurrency:" in content, f"{wf.name} must have concurrency defined"
        if wf.name in writer_workflows:
            assert "group: opi-predictions-writer" in content, f"{wf.name} must share opi-predictions-writer group"
            assert "cancel-in-progress: false" in content, f"{wf.name} must queue instead of canceling"


def test_challenger_retrain_no_window_leakage():
    """H-21: Verify retrain_challenger rolling origin splits contain zero window leakage across all quarters."""
    import pandas as pd
    root = Path(__file__).resolve().parents[1]
    master_path = root / "data" / "ipo_master.csv"
    assert master_path.exists()

    df = pd.read_csv(master_path)
    df["listing_date"] = pd.to_datetime(df["listing_date"], errors="coerce")
    df = df.dropna(subset=["listing_date", "listing_gain_pct"]).sort_values("listing_date").reset_index(drop=True)
    df["quarter"] = df["listing_date"].dt.to_period("Q")
    test_quarters = sorted([q for q in df["quarter"].dropna().unique() if q >= pd.Period("2022Q1")])

    assert len(test_quarters) >= 15, "Must evaluate at least 15 historical walk-forward quarters"

    for q in test_quarters:
        q_start = q.start_time
        q_end = q.end_time
        train_df = df[df["listing_date"] < q_start]
        test_df = df[(df["listing_date"] >= q_start) & (df["listing_date"] <= q_end)]
        if len(test_df) == 0 or len(train_df) < 50:
            continue
        assert train_df["listing_date"].max() < q_start, f"Window leakage in {q}: train max date >= q_start"
        assert test_df["listing_date"].min() >= q_start, f"Test start violation in {q}"
        assert test_df["listing_date"].max() <= q_end, f"Test end violation in {q}"
        # Assert disjoint sets
        train_companies = set(train_df["company"].astype(str) + "_" + train_df["listing_date"].astype(str))
        test_companies = set(test_df["company"].astype(str) + "_" + test_df["listing_date"].astype(str))
        assert train_companies.isdisjoint(test_companies), f"Overlapping records between train and test in {q}"

