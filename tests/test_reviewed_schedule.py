"""Offline workflow regression for #72. Synthetic HTML and IDs, no historical provider capture."""
import csv
from datetime import date
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from opi import discover, run_daily
from scripts import score_ipo, watchdog

DASHBOARD = """
<table><tr><th>Company</th><th>Status</th></tr>
<tr><td><a href="/ipo/svatantra-microfin-ipo/101/">Svatantra Microfin</a></td><td>P | 16 - 18 Dec</td></tr>
<tr><td><a href="/ipo/sillverton-industries-ipo/102/">Sillverton Industries</a></td><td>P | 16 - 18 Dec</td></tr>
</table>
"""
NAMES = ["Svatantra Microfin", "Sillverton Industries"]


@pytest.fixture
def pipeline(tmp_path, monkeypatch):
    def fetch(url, **kwargs):
        if url == discover.DISCOVERY_URL:
            return SimpleNamespace(status_code=200, text=DASHBOARD)
        if "/101/" in url:
            return SimpleNamespace(status_code=503)
        return SimpleNamespace(status_code=200, text="<table><tr><td>Allotment Date</td><td>Dec 21, 2026</td></tr></table>")

    monkeypatch.setattr(discover, "guarded_get", fetch)
    monkeypatch.setattr("opi.gmp.discover_gmp_url", lambda *a, **kw: None)
    monkeypatch.setattr("opi.market.ensure_market_evidence_for_listed_dates", lambda **kw: {})
    monkeypatch.setattr(run_daily, "render_dashboard_html", lambda: None)
    monkeypatch.delenv("OPI_REPORT_UNSCORED_CLOSINGS", raising=False)
    for module in (discover, run_daily, watchdog):
        monkeypatch.setattr(module, "ROOT_DIR", tmp_path)
    predictions = tmp_path / "predictions"
    predictions.mkdir()
    monkeypatch.setattr(run_daily, "LOG_PATH", predictions / "prediction_log.csv")
    monkeypatch.setattr(run_daily, "RUN_LOG_PATH", predictions / "run_log.csv")

    def run(day):
        today = f"2026-12-{day}"
        for module in (discover, run_daily, score_ipo):
            monkeypatch.setattr(module, "get_today_ist", lambda: today)
        monkeypatch.setattr(run_daily, "get_write_timestamp", lambda: f"{today}T00:09:00+05:30")
        monkeypatch.setattr(sys, "argv", ["opi.run_daily"])
        run_daily.main()
        monkeypatch.setattr(sys, "argv", ["watchdog.py", "--check-overdue-and-coverage"])
        return watchdog.main()

    return run


def test_daily_attempts_ingestion_and_audit_warns_before_threshold(pipeline, monkeypatch, caplog, capsys):
    ingest = Mock(side_effect=score_ipo.IngestionError("overview unavailable"))
    monkeypatch.setattr(score_ipo, "ingest_ipo_data", ingest)
    assert pipeline(20) == 0
    assert "overview HTTP 503" in caplog.text
    assert "no parseable listing date" in caplog.text
    assert [call.kwargs["company"] for call in ingest.call_args_list] == NAMES
    for call in ingest.call_args_list:
        assert call.kwargs["listing_date"] == "2026-12-23"
        assert call.kwargs["proposed_values"] == {"exchange": "BOTH"}
        assert "/ipo_subscription/" in call.kwargs["subscription_url"]
    assert not run_daily.LOG_PATH.exists()
    assert run_daily.RUN_LOG_PATH.read_text().count("SKIPPED_SCORING_ERROR") == 2
    audit = capsys.readouterr().out.split("OPI OVERDUE OUTCOMES & COVERAGE AUDIT")[-1]
    assert audit.count("3 days (2026-12-23)") == 2
    assert "MISSED_FORWARD" not in audit


@pytest.mark.parametrize("day", [21, 22, 23, 24])
def test_cutoff_is_midnight_ist_and_no_backfill(pipeline, monkeypatch, capsys, day):
    score = Mock()
    monkeypatch.setattr(score_ipo, "score_and_log_ipo", score)
    result = pipeline(day)
    missed = run_daily.LOG_PATH.with_name("missed_forward.csv")
    output = capsys.readouterr().out
    if day < 23:
        assert score.call_count == 2 and result == 1
        assert "IMPENDING_LISTING_UNSCORED" in output
        assert not missed.exists()
    else:
        score.assert_not_called()
        assert result == 1
        assert "MISSED_FORWARD" not in output and "ALREADY_LISTED" not in output
        assert output.count("[TENTATIVE_CUTOFF_UNCONFIRMED]") >= 4
        assert "TENTATIVE_CUTOFF_UNCONFIRMED" in run_daily.RUN_LOG_PATH.read_text()
        assert not missed.exists()
    assert not run_daily.LOG_PATH.exists()


def test_overview_revision_takes_priority_and_unrelated_unknown_still_fails(pipeline, monkeypatch):
    monkeypatch.setattr(discover, "guarded_get", lambda *a, **kw: SimpleNamespace(
        status_code=200, text="<table><tr><td>Listing Date</td><td>Dec 24, 2026</td></tr></table>"))
    candidates = discover.parse_discovery_html(DASHBOARD, as_of_date="2026-12-20")
    assert all(c["listing_date"] == "2026-12-24" and "listing_date_source" not in c for c in candidates)
    monkeypatch.setattr(discover, "guarded_get", Mock(side_effect=TimeoutError("sensitive URL")))
    for old, new in [("Sillverton", "Silverton"), ("Sillverton", "Sillverton Holdings"),
                     ("sillverton-industries", "unrelated"), ("18 Dec", "19 Dec"), ("16 -", "15 -")]:
        candidate = discover.parse_discovery_html(DASHBOARD.replace(old, new), as_of_date="2026-12-20")[-1]
        assert candidate["status"] == "UNKNOWN_LISTING_DATE"
        ok, _, issues = watchdog.check_unlogged_closing_ipos([candidate], current_date=date(2026, 12, 21))
        assert not ok and issues[0]["type"] == "UNKNOWN_LISTING_DATE_UNSCORED"


def test_detailed_table_respects_venue_and_observation_date(pipeline):
    table = """<table><tr><td><a href="/ipo/svatantra-microfin-ipo/101/">Svatantra Microfin</a></td>
    <td>2026-12-16</td><td>2026-12-18</td><td></td><td></td><td></td><td>Mainboard</td><td>BSE, NSE</td>
    </tr></table>"""
    assert discover.parse_discovery_html(table, as_of_date="2026-12-20")[0]["listing_date"] == "2026-12-23"
    assert discover.parse_discovery_html(table, as_of_date="2026-12-19")[0]["listing_date"] == ""
    assert discover.parse_discovery_html(table.replace("BSE, NSE", "BSE"), as_of_date="2026-12-20")[0]["listing_date"] == ""
    assert not discover.parse_discovery_html(table.replace("BSE, NSE", "BSE SME"), as_of_date="2026-12-20")


def test_fresh_ingestion_refuses_conflicting_exchange(pipeline, monkeypatch, tmp_path):
    from opi import ingest

    monkeypatch.setattr(ingest, "ROOT_DIR", tmp_path)

    def fetch(url, **kwargs):
        if "/ipo_subscription/" in url:
            return "<table><tr><td>Retail</td><td>2</td></tr></table>", url
        return "<table><tr><td>Listing At</td><td>BSE</td></tr></table>", url

    monkeypatch.setattr(ingest, "_fetch_live_html_with_meta", fetch)
    market = Mock()
    monkeypatch.setattr(score_ipo, "get_market_data", market)
    assert pipeline(21) == 1
    market.assert_not_called()
    assert run_daily.RUN_LOG_PATH.read_text().count("Refused mismatch for 'exchange'") == 2
    assert not run_daily.LOG_PATH.exists()


@pytest.mark.parametrize("revised", ["Dec 22, 2026", "2026-12-24", "22 December 2026",
                                     "December 23, 2026 (revised to December 24, 2026)"])
def test_conflicting_fresh_date_stops_before_scoring(pipeline, monkeypatch, tmp_path, revised):
    from opi import ingest

    monkeypatch.setattr(ingest, "ROOT_DIR", tmp_path)
    html = (f"<table><tr><td>Listing Date</td><td>{revised}</td></tr>"
            "<tr><td>Listing At</td><td>NSE, BSE</td></tr></table>")
    fetch = Mock(side_effect=lambda url, **kw: (html, url))
    monkeypatch.setattr(ingest, "_fetch_live_html_with_meta", fetch)
    market = Mock(side_effect=AssertionError("market lookup must not run"))
    monkeypatch.setattr(score_ipo, "get_market_data", market)
    assert pipeline(22) == 1
    market.assert_not_called()
    assert fetch.call_count == 2
    assert run_daily.RUN_LOG_PATH.read_text().count("Refused mismatch for 'listing_date'") == 2
    assert not run_daily.LOG_PATH.exists()
    assert not (tmp_path / "data" / "evidence").exists()


def test_postponement_then_confirmed_cutoff(pipeline, monkeypatch):
    score = Mock()
    monkeypatch.setattr(score_ipo, "score_and_log_ipo", score)
    missed = run_daily.LOG_PATH.with_name("missed_forward.csv")
    assert pipeline(23) == 1
    score.assert_not_called()
    assert not missed.exists()
    monkeypatch.setattr(discover, "confirm_listing_date_from_overview", lambda url: date(2026, 12, 24))
    assert pipeline(23) == 1
    assert [c.kwargs["listing_date"] for c in score.call_args_list] == ["2026-12-24"] * 2
    assert not missed.exists()
    assert pipeline(24) == 1
    assert score.call_count == 2
    with missed.open() as stream:
        assert [(r["company"], r["listing_date"], r["status"]) for r in csv.DictReader(stream)] == [
            (name, "2026-12-24", "MISSED_FORWARD") for name in NAMES
        ]


@pytest.mark.parametrize("extra,expected", [
    ("<td>150 Shares</td><td>NSE, BSE</td><td>Open</td>", "BOTH"),
    ("<td>150 Shares</td><td>Open</td>", ""),
    ("<td>NSE</td><td>150 Shares</td>", "NSE"),
    ("<td>BSE / NSE</td>", "BOTH"),
])
def test_exchange_uses_only_venue_cells(pipeline, extra, expected):
    html = f"""<table><tr><td>Example Company</td><td>2026-12-20</td><td>2026-12-22</td>
    <td>2026-12-24</td><td>100</td><td>500</td><td>Mainboard</td>{extra}</tr></table>"""
    assert discover.parse_discovery_html(html, as_of_date="2026-12-20")[0]["exchange"] == expected


@pytest.mark.parametrize("save,offline", [(False, False), (True, True)])
def test_cached_and_unsaved_conflicting_overviews_are_rejected(monkeypatch, save, offline):
    from opi import ingest

    html = "<table><tr><td>Listed On</td><td>Tue, Dec 22, 2026</td></tr></table>"
    retrieve = Mock(return_value=(html, None))
    monkeypatch.setattr(ingest, "_retrieve_html_with_manifest", retrieve)
    with pytest.raises(ingest.IngestionError, match="listing_date.*2026-12-23.*2026-12-22"):
        ingest.ingest_ipo_data("Example", "2026-12-23", "2026-12-18", "overview", "subscription",
                               save_evidence=save, offline_cache=offline)
    retrieve.assert_called_once()
