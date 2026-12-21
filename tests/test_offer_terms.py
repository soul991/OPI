"""Regression for the Dec 20 reports. Only hypothetical offers get pre-close fixtures."""
import csv
import hashlib
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from opi import actuals, discover, ingest, log, offer_terms as terms, run_daily, validate
from scripts import manage_alerts, score_ipo, watchdog

ROOT = Path(__file__).resolve().parents[1]
CLOSE = "2026-12-18"
URL = "https://www.chittorgarh.com/ipo/example-ipo/99/"
NAME = "Example Products"
# Sanitized card layout from the committed overviews, with fictional terms.
PAGE = """
<h1>Example Products IPO</h1>
<p>Example Products IPO will close on Dec 18, 2026.</p>
<ul class="ipo-stats">
<li class="ipo-stat"><span class="ipo-stat__label">Lot Size</span>
<span class="ipo-stat__value">50 Shares</span></li>
<li class="ipo-stat"><span class="ipo-stat__label">Issue Size</span>
<span class="ipo-stat__value">₹<!-- -->1,125.00<!-- --> Cr</span>
<span class="ipo-stat__sub">5,90,27,777 shares</span></li></ul>"""
SUB = "<table>" + "".join(f"<tr><td>{label}</td><td>2</td></tr>"
                          for label in ["QIB", "NII", "Retail", "Total Subscription"]) + "</table>"


@pytest.mark.parametrize("run,size,lot", [
    ("run_20261220_124007_svatantra-mi", 2115, 136),
    ("run_20261220_124129_sillverton-i", 425, 208),
])
def test_committed_late_reports_cannot_supply_a_forecast(run, size, lot, monkeypatch, tmp_path):
    report = json.loads((ROOT / "data/research_runs" / (run + ".json")).read_text())
    assert report["issue_size_cr"]["value"] == (425 if lot == 208 else None)
    assert report["lot_size"]["value"] == lot
    for field in [report[k] for k in ("issue_size_cr", "lot_size", "listing_date") if report[k]["value"]]:
        raw = (ROOT / field["snapshot_path"]).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == field["snapshot_hash"]
        assert field["accessed_on"] == "2026-12-20" and not field["page_date"]
    html = raw.decode()
    assert terms.extract(html, report["company"], CLOSE)[0] == dict(issue_size_cr=size, lot_size=lot)
    monkeypatch.setattr(ingest, "ROOT_DIR", tmp_path)
    terms._save(report["company"], CLOSE, field["source_url"], html,
                datetime.fromisoformat("2026-12-20T12:41:00+00:00"))
    assert not list(tmp_path.iterdir())
    assert terms.reconcile(report["company"], CLOSE, field["source_url"], html) == ({}, {})


@pytest.mark.parametrize("bad", ["1125 shares", "₹1,125 lakh", "₹1,125", "USD 1125 Cr", "₹1,12 Cr", "₹-30 Cr"])
def test_only_explicit_total_money(bad):
    assert terms._value("issue size", bad) is None
    assert terms._value("fresh issue", "₹125 Cr") is None


@pytest.mark.parametrize("bad", ["50.5 shares", "0 shares", "-50 shares", "50 lots", "₹50", "50 or 100 shares"])
def test_whole_shares_per_lot(bad):
    assert terms._value("lot size", bad) is None


def test_exact_alias_and_close():
    page = PAGE.replace(NAME, "Silverton Industries Limited")
    assert terms.extract(page, "Sillverton Industries", CLOSE)[0]["lot_size"] == 50
    for wrong in ["Silverton", "Silverton Industries India", "Silverton Industries Holdings"]:
        with pytest.raises(ingest.IngestionError):
            terms.extract(page, wrong, CLOSE)
    with pytest.raises(ingest.IngestionError):
        terms.extract(page, "Sillverton Industries", "2026-12-19")


@pytest.fixture
def clock(monkeypatch, tmp_path):
    class Clock(datetime):
        stamp = "2026-12-17T10:00:00+05:30"

        @classmethod
        def now(cls, tz=None):
            instant = datetime.fromisoformat(cls.stamp)
            return instant.astimezone(tz) if tz else instant.replace(tzinfo=None)

    for module in (ingest, discover, run_daily, watchdog, score_ipo):
        monkeypatch.setattr(module, "ROOT_DIR", tmp_path)
    for module in (terms, actuals, validate, log, discover, run_daily):
        monkeypatch.setattr(module, "datetime", Clock)
    monkeypatch.setattr(log, "_TEST_FIXTURE_CLOCK", None)
    return Clock


def test_dated_official_priority_cutoff_replay_and_conflict(clock, monkeypatch):
    url = "https://www.nseindia.com/offer/99"
    official = """<h1>Example Products Limited</h1><table>
    <tr><td>Document Date</td><td>2026-12-11</td></tr>
    <tr><td>Bid Closing Date</td><td>2026-12-18</td></tr>
    <tr><td>Total Offer Size</td><td>INR 11,250 million</td></tr></table>"""
    monkeypatch.setattr(terms, "guarded_get", lambda *a, **kw: SimpleNamespace(
        status_code=200, text=official, headers={"Content-Type": "text/html"}))
    page = PAGE + f'<a href="{url}">Price band</a>'
    monkeypatch.setattr(ingest, "_fetch_live_html_with_meta", lambda u: (page, u))
    clock.stamp = "2026-12-18T12:29:59+00:00"
    terms.capture(NAME, CLOSE, URL)
    files = {p: p.read_bytes() for p in terms._directory().iterdir()}
    terms.capture(NAME, CLOSE, URL)
    clock.stamp = "2026-12-18T12:30:00+00:00"
    terms._save(NAME, CLOSE, URL, PAGE.replace("50 Shares", "51 Shares"), clock.now(validate.IST))
    assert files == {p: p.read_bytes() for p in terms._directory().iterdir()}
    values, sources = terms.reconcile(NAME, CLOSE, URL, PAGE)
    assert values == dict(lot_size=50, issue_size_cr=1125)
    assert sources["issue_size_cr"]["published_on"] == "2026-12-11"
    assert sources["issue_size_cr"]["requested_url"] == url
    assert sources["lot_size"]["requested_url"] == URL
    with pytest.raises(ingest.IngestionError, match="Conflicting"):
        terms.reconcile(NAME, CLOSE, URL, PAGE.replace("50 Shares", "51 Shares"))
    next(terms._directory().glob("*.html")).write_bytes(b"damaged")
    with pytest.raises(ingest.IngestionError, match="digest"):
        terms.reconcile(NAME, CLOSE, URL, PAGE)


@pytest.mark.parametrize("early", [True, False])
def test_daily_and_audit_entrypoints(clock, tmp_path, monkeypatch, early):
    predictions = tmp_path / "predictions"
    predictions.mkdir()
    ledger = predictions / "prediction_log.csv"
    runs = predictions / "run_log.csv"
    monkeypatch.setattr(run_daily, "LOG_PATH", ledger)
    monkeypatch.setattr(run_daily, "RUN_LOG_PATH", runs)
    monkeypatch.setattr(run_daily, "render_dashboard_html", Mock())
    monkeypatch.setattr(score_ipo, "render_dashboard_html", Mock())
    monkeypatch.setattr("opi.market.ensure_market_evidence_for_listed_dates", lambda **kw: {})
    monkeypatch.setattr("opi.gmp.discover_gmp_url", lambda *a, **kw: None)
    monkeypatch.setattr("opi.research_agent.execute_research_run", Mock(return_value=Mock(to_model_features=lambda: {})))
    monkeypatch.setattr(score_ipo, "get_market_data", lambda **kw: (1, 15, 3))
    model = Mock(return_value={"predicted_gain_pct": 0, "prob_gt10": 0.4})
    monkeypatch.setattr(score_ipo, "score_ipo", model)
    monkeypatch.setattr(log, "_score_and_record_shadow_models", Mock())
    monkeypatch.setattr(run_daily, "execute_two_tier_outcome_chain", Mock(return_value={"status": "SKIPPED_MARKET_IN_PROGRESS"}))
    monkeypatch.setenv("OPI_REPORT_UNSCORED_CLOSINGS", "true")
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_REPOSITORY", "soul991/OPI")
    calls = []
    def github(args):
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, stdout="[[]]")
    monkeypatch.setattr(manage_alerts, "run_gh_command", github)
    monkeypatch.setattr(ingest, "_fetch_live_html_with_meta",
                        lambda u, **kw: (SUB if "subscription" in u else PAGE, u))
    def cycle(day, listing):
        clock.stamp = f"2026-12-{day}T19:00:00+05:30"
        dashboard = (f'<table><tr><td><a href="{URL}">{NAME}</a></td><td>2026-12-16</td>'
                     f'<td>{CLOSE}</td><td>{listing}</td><td></td><td></td><td>Mainboard</td></tr></table>')
        monkeypatch.setattr(discover, "guarded_get", lambda *a, **kw: SimpleNamespace(status_code=200, text=dashboard))
        monkeypatch.setattr(sys, "argv", ["opi.run_daily"])
        run_daily.main()
        monkeypatch.setattr(sys, "argv", ["watchdog.py", "--check-overdue-and-coverage"])
        return watchdog.main()

    if early:
        assert cycle(17, "") == 0
        assert not ledger.exists() and not calls
    assert cycle(20, "2026-12-23") == 0
    previous = ledger.read_bytes() if early else None
    assert cycle(21, "2026-12-23") == (0 if early else 1)
    assert cycle(22, "2026-12-24") == (0 if early else 1)
    assert cycle(24, "2026-12-24") == (0 if early else 1)
    if early:
        assert not calls and model.call_count == 1
        assert ledger.read_bytes() == previous
        with ledger.open() as stream:
            row, = csv.DictReader(stream)
        features = json.loads(row["features_snapshot_json"])
        assert row["status"] == "FORWARD" and features["lot_size"] == 50
        assert features["issue_size_cr"] == 1125
        assert features["evidence_manifests"]["lot_size"]["accessed_at"].startswith("2026-12-17")
    else:
        assert not ledger.exists() and not model.called
        assert "REJECTED_FORWARD_VALIDATION" in runs.read_text()
        assert len(calls) == 2 and calls[-1][:2] == ["issue", "create"]
        assert (predictions / "missed_forward.csv").read_text().count("MISSED_FORWARD") == 1


def test_legacy_incident_survives_revision_and_lost_receipt(monkeypatch):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_REPOSITORY", "soul991/OPI")
    old = {"title": "Missing closing forecast: Sillverton Industries (2026-12-23)",
           "body": "Sillverton Industries closed on 2026-12-18 and lists on 2026-12-23."}
    old.update(number=74, state="open", created_at="2026-12-20T12:44:00Z")
    github = Mock(return_value=subprocess.CompletedProcess([], 0, stdout=json.dumps([[old]])))
    monkeypatch.setattr(manage_alerts, "run_gh_command", github)
    assert manage_alerts.report_unscored_closing("Silverton Industries Ltd", CLOSE, "2026-12-24")
    assert github.call_count == 1
    assert manage_alerts.report_unscored_closing("Svatantra Microfin", CLOSE, "2026-12-24")
    assert github.call_count == 3



def test_current_schedule_beats_old_cache_and_tentative_does_not_confirm(clock, monkeypatch):
    def table(label, day):
        return f"<table><tr><td>{label}</td><td>Dec {day}, 2026</td></tr></table>"

    monkeypatch.setattr(ingest, "_fetch_live_html_with_meta", lambda u, **kw: (table("Listing Date", 23), u))
    ingest.fetch_and_save_evidence(URL, "research", "2026-12-23", NAME)
    for label, expected in [("Listing Date", "2026-12-24"), ("Tentative Listing Date", "None")]:
        monkeypatch.setattr(discover, "guarded_get", lambda *a, **kw: SimpleNamespace(
            status_code=200, text=table(label, 24)))
        assert str(discover.confirm_listing_date_from_overview(URL)) == expected


def test_failure_retries_per_issuer_and_never_after_cutoff(clock, monkeypatch, tmp_path):
    monkeypatch.setenv("OPI_REPORT_UNSCORED_CLOSINGS", "true")
    clock.stamp = "2026-12-21T10:00:00+05:30"
    deliver = Mock(side_effect=[RuntimeError("lookup failed"), True, True])
    monkeypatch.setattr(run_daily, "report_unscored_closing", deliver)
    ledger = tmp_path / "rows.csv"
    ledger.write_text("company,status,close_date,listing_date,scored_at,pred_gain_pct\n"
                      "A,PREVIEW,2026-12-18,2026-12-23,2026-12-19T19:00:00+05:30,3\n"
                      "B,FORWARD,2026-12-18,2026-12-23,2026-12-19T19:00:00+05:30,nan\n")
    def attempt(listing):
        run_daily._alert_unscored_closings([(c, CLOSE, listing) for c in "AB"], ledger, tmp_path / "run.csv", "run")
    with pytest.raises(RuntimeError):
        attempt("2026-12-23")
    attempt("2026-12-24")
    attempt("2026-12-25")
    assert [call.args[0] for call in deliver.call_args_list] == ["A", "B", "A"]
    run_daily._alert_unscored_closings([("C", CLOSE, "2026-12-21")], ledger, tmp_path / "run.csv", "run")
    assert deliver.call_count == 3


def test_undated_official_and_wrong_offer_are_refused(clock):
    link = "https://www.nseindia.com/offer/example"
    with pytest.raises(ingest.IngestionError, match="document date"):
        terms._save(NAME, CLOSE, link, PAGE + f"<table><tr><td>Close Date</td><td>{CLOSE}</td></tr></table>",
                    clock.now(validate.IST))
    terms._save(NAME, CLOSE, URL, PAGE, clock.now(validate.IST))
    with pytest.raises(ingest.IngestionError, match="provenance"):
        terms.reconcile(NAME, CLOSE, URL.replace("99", "999"), PAGE)
    receipt, = terms._directory().glob("*.json")
    metadata = json.loads(receipt.read_text())
    metadata["accessed_at"] = "2026-12-20T12:40:00+00:00"
    receipt.write_text(json.dumps(metadata))
    with pytest.raises(ingest.IngestionError, match="provenance"):
        terms.reconcile(NAME, CLOSE, URL, PAGE)
