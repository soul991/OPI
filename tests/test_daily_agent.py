"""Tests for research agent integration in daily scoring pipeline (D-082)."""

import os
from datetime import timedelta
import pytest
from unittest.mock import patch, MagicMock
from pathlib import Path
import pandas as pd

from scripts.score_ipo import score_and_log_ipo
from opi.schema import IPOCandidateSchema, FieldProposal

ROOT_DIR = Path(__file__).resolve().parents[1]


def test_score_ipo_calls_research_agent_for_missing_fields(tmp_path, monkeypatch, ist_today):
    """Verify research agent is called for missing fields and logs stats to run_log.csv."""
    monkeypatch.setenv("OPI_ENV", "test")
    monkeypatch.setenv("OPI_LLM_PROVIDER", "mock")

    # Mock ingest_ipo_data to return deterministic values with missing fundamentals
    mock_parsed = {
        "issue_price": 100.0,
        "issue_size_cr": 200.0,
        "fresh_issue_pct": 50.0,
        "ofs_pct": 50.0,
        "lot_size": 50,
        "sub_qib": 10.0,
        "sub_nii": 5.0,
        "sub_retail": 2.0,
        "sub_total": 7.0,
        "gmp_pct": 15.0,
        "gmp_as_of_date": "2026-11-02",
    }

    mock_schema = MagicMock(spec=IPOCandidateSchema)
    mock_schema.notes = "Research run via mock provider (model: test-model)"
    mock_schema.grounding_metrics.return_value = {
        "total_fields": 18,
        "populated_fields": 15,
        "verified_fields": 12,
        "failed_grounding": 3,
        "fetch_failed": 0,
        "grounding_rate_pct": 80.0,
    }
    mock_schema.to_model_features.return_value = {
        "pe_ratio": 22.5,
        "debt_equity": 0.45,
        "peer_median_pe": 28.0,
    }
    mock_schema.model_dump.return_value = {
        "pe_ratio": {"grounding_status": "VERIFIED_IN_SNAPSHOT"},
        "debt_equity": {"grounding_status": "VERIFIED_IN_SNAPSHOT"},
        "peer_median_pe": {"grounding_status": "NOT_FOUND_IN_SNAPSHOT"},  # Not grounded: must be dropped
    }

    synthetic_run_log = tmp_path / "run_log.csv"
    synthetic_pred_log = tmp_path / "prediction_log.csv"
    monkeypatch.setattr("opi.log.RUN_LOG_PATH", synthetic_run_log)
    monkeypatch.setattr("opi.log.LOG_PATH", synthetic_pred_log)
    monkeypatch.setattr("opi.log.MODEL_VERSIONS_PATH", tmp_path / "model_versions.csv")
    monkeypatch.setattr("scripts.score_ipo.render_dashboard_html", lambda: None)

    with patch("scripts.score_ipo.ingest_ipo_data", return_value=mock_parsed):
        with patch("scripts.score_ipo.get_market_data", return_value=(2.5, 14.0, 15.0)):
            with patch("opi.research_agent.execute_research_run", return_value=mock_schema) as mock_agent:
                dyn_listing = (ist_today + timedelta(days=5)).isoformat()
                dyn_close = (ist_today - timedelta(days=2)).isoformat()
                res = score_and_log_ipo(
                    company="Grounded Agent Test Limited",
                    listing_date=dyn_listing,
                    close_date=dyn_close,
                    overview_url="https://mock.com/overview",
                    sub_url="https://mock.com/sub",
                    dry_run=False,
                )

                assert mock_agent.called, "Research agent was not invoked for missing fundamentals!"
                assert res is not None

                # Verify run_log was appended with agent stats
                assert synthetic_run_log.exists()
                df = pd.read_csv(synthetic_run_log)
                agent_rows = df[df["action"] == "RESEARCH_AGENT"]
                assert not agent_rows.empty, "No RESEARCH_AGENT entry in run_log.csv!"
                details = agent_rows.iloc[-1]["details"]
                assert "provider=" in details
                assert "model=" in details
                assert "grounded=" in details
                assert "grounding_rate=" in details


def test_research_agent_failure_falls_back_to_deterministic(tmp_path, monkeypatch, ist_today):
    """Verify that when research agent raises, scoring continues via deterministic path."""
    monkeypatch.setenv("OPI_ENV", "test")
    monkeypatch.setenv("OPI_LLM_PROVIDER", "mock")

    mock_parsed = {
        "issue_price": 80.0,
        "issue_size_cr": 150.0,
        "fresh_issue_pct": 100.0,
        "ofs_pct": 0.0,
        "lot_size": 100,
        "sub_qib": 1.0,
        "sub_nii": 1.0,
        "sub_retail": 1.0,
        "sub_total": 1.0,
        "gmp_pct": None,
        "gmp_as_of_date": "2026-11-02",
    }

    synthetic_run_log = tmp_path / "run_log.csv"
    synthetic_pred_log = tmp_path / "prediction_log.csv"
    monkeypatch.setattr("opi.log.RUN_LOG_PATH", synthetic_run_log)
    monkeypatch.setattr("opi.log.LOG_PATH", synthetic_pred_log)
    monkeypatch.setattr("opi.log.MODEL_VERSIONS_PATH", tmp_path / "model_versions.csv")
    monkeypatch.setattr("scripts.score_ipo.render_dashboard_html", lambda: None)

    with patch("scripts.score_ipo.ingest_ipo_data", return_value=mock_parsed):
        with patch("scripts.score_ipo.get_market_data", return_value=(1.0, 15.0, 10.0)):
            with patch("opi.research_agent.execute_research_run", side_effect=RuntimeError("All OpenRouter models failed")):
                dyn_listing = (ist_today + timedelta(days=5)).isoformat()
                dyn_close = (ist_today - timedelta(days=2)).isoformat()
                res = score_and_log_ipo(
                    company="Fallback Test Limited",
                    listing_date=dyn_listing,
                    close_date=dyn_close,
                    overview_url="https://mock.com/overview",
                    sub_url="https://mock.com/sub",
                    dry_run=False,
                )
                assert res is not None
                assert "predicted_gain_pct" in res
                assert "no GMP" in res.get("rule_applied", "")

                df = pd.read_csv(synthetic_run_log)
                fail_rows = df[(df["action"] == "RESEARCH_AGENT") & (df["status"] == "FAILED")]
                assert not fail_rows.empty


def test_score_ipo_preserves_nan_splits_and_reads_registry_model_version(tmp_path, monkeypatch, ist_today):
    """H-13: score_and_log_ipo must not fabricate 50/50 splits or default sector='Other'."""
    monkeypatch.setenv("OPI_ENV", "test")

    mock_parsed = {
        "issue_price": 120.0,
        "issue_size_cr": 250.0,
        # fresh_issue_pct and ofs_pct intentionally missing
        "lot_size": 100,
        "sub_qib": 5.0,
        "sub_nii": 3.0,
        "sub_retail": 1.5,
        "sub_total": 3.5,
        "gmp_pct": 20.0,
        "gmp_as_of_date": "2026-11-02",
    }

    mock_schema = MagicMock(spec=IPOCandidateSchema)
    mock_schema.notes = "Research run via mock"
    mock_schema.grounding_metrics.return_value = {
        "total_fields": 10,
        "populated_fields": 5,
        "verified_fields": 5,
        "failed_grounding": 0,
        "fetch_failed": 0,
        "grounding_rate_pct": 100.0,
    }
    # Research agent also doesn't find fresh_issue_pct / ofs_pct
    mock_schema.to_model_features.return_value = {}
    mock_schema.model_dump.return_value = {}

    synthetic_run_log = tmp_path / "run_log.csv"
    synthetic_pred_log = tmp_path / "prediction_log.csv"
    monkeypatch.setattr("opi.log.RUN_LOG_PATH", synthetic_run_log)
    monkeypatch.setattr("opi.log.LOG_PATH", synthetic_pred_log)
    monkeypatch.setattr("opi.log.MODEL_VERSIONS_PATH", tmp_path / "model_versions.csv")
    monkeypatch.setattr("scripts.score_ipo.render_dashboard_html", lambda: None)

    with patch("scripts.score_ipo.ingest_ipo_data", return_value=mock_parsed), \
         patch("scripts.score_ipo.get_market_data", return_value=(1.5, 13.5, 12.0)), \
         patch("opi.research_agent.execute_research_run", return_value=mock_schema):
        dyn_listing = (ist_today + timedelta(days=5)).isoformat()
        dyn_close = (ist_today - timedelta(days=2)).isoformat()
        res = score_and_log_ipo(
            company="No Fabricated Splits Limited",
            listing_date=dyn_listing,
            close_date=dyn_close,
            overview_url="https://mock.com/overview",
            sub_url="https://mock.com/sub",
            dry_run=False,
        )
        assert res is not None

        # Check logged prediction row
        pred_df = pd.read_csv(synthetic_pred_log)
        assert len(pred_df) == 1
        logged_row = pred_df.iloc[0]

        # Verify model_version is read from registry.json
        import json
        from opi.log import ROOT_DIR
        reg = json.loads((ROOT_DIR / "model" / "registry.json").read_text(encoding="utf-8"))
        feats = json.loads(logged_row["features_snapshot_json"])
        assert feats.get("_model_version") == reg["active_champion"]

        # Verify model_versions.csv records the champion model version
        mv_df = pd.read_csv(tmp_path / "model_versions.csv")
        assert mv_df.iloc[0]["model_version"] == reg["active_champion"]

        # Verify fresh_issue_pct and ofs_pct are NOT fabricated to 50.0
        assert feats.get("fresh_issue_pct") is None or pd.isna(feats.get("fresh_issue_pct")), "fresh_issue_pct must not default to 50.0"
        assert feats.get("ofs_pct") is None or pd.isna(feats.get("ofs_pct")), "ofs_pct must not default to 50.0"
        assert feats.get("sector") != "Other", "sector must not default to 'Other'"
