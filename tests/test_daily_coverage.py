"""Offline daily.yml replay. Provider bytes from cfde651, schedule feed reconstructed."""
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from opi import discover, ingest, log, offer_terms, run_daily
from scripts import manage_alerts, score_ipo, watchdog
from test_offer_terms import clock, SUB

EVIDENCE = Path(__file__).resolve().parents[1] / "data/evidence"
RUN = "daily_50663954054_1"
NAMES = ["Svatantra Microfin", "Sillverton Industries"]


def pinned(category):
    for path in sorted((EVIDENCE / category).glob("*.manifest.20261220T1842*.json")):
        m = json.loads(path.read_text())
        raw = path.with_name(m["snapshot_file"]).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == m["snapshot_sha256"]
        yield m, raw.decode()


def issue(name, number):
    return dict(title=f"Missing closing forecast: {name} (2026-12-23)", number=number,
                body=f"{name} closed on 2026-12-18 and lists on 2026-12-23. No scoreable FORWARD forecast was recorded.",
                created_at="2026-12-20T12:44:00Z", state="open")


@pytest.fixture
def env(clock, tmp_path, monkeypatch):
    clock.stamp = "2026-12-21T00:12:00+05:30"
    predictions = tmp_path / "predictions"
    predictions.mkdir()
    ledger, runs = predictions / "prediction_log.csv", predictions / "run_log.csv"
    ledger.write_text(",".join(log.LOG_COLUMNS) + "\n")
    monkeypatch.setattr(run_daily, "LOG_PATH", ledger)
    monkeypatch.setattr(run_daily, "RUN_LOG_PATH", runs)
    check = watchdog.check_missing_outcomes
    monkeypatch.setattr(watchdog, "check_missing_outcomes",
                        lambda **kw: check(**dict(kw, current_date=clock.now().date())))
    monkeypatch.setattr(run_daily, "render_dashboard_html", Mock())
    monkeypatch.setattr(score_ipo, "render_dashboard_html", Mock())
    monkeypatch.setattr(run_daily, "execute_two_tier_outcome_chain", Mock(return_value={"status": "SKIPPED_MARKET_IN_PROGRESS"}))
    monkeypatch.setattr("opi.market.ensure_market_evidence_for_listed_dates", lambda **kw: {})
    monkeypatch.setattr("opi.research_agent.execute_research_run", Mock(return_value=Mock(
        notes="", to_model_features=lambda: {}, grounding_metrics=lambda: dict(
            populated_fields=0, verified_fields=0, grounding_rate_pct=0))))
    monkeypatch.setattr(log, "_score_and_record_shadow_models", Mock())
    monkeypatch.setenv("OPI_REPORT_UNSCORED_CLOSINGS", "true")
    monkeypatch.setenv("OPI_DAILY_RUN_ID", RUN)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_REPOSITORY", "soul991/OPI")
    pages, urls, gmps = {}, {}, {}
    for category in ("research", "subscription", "gmp"):
        for m, html in pinned(category):
            pages[m["requested_url"]] = html
            if category == "research":
                urls[m["company"]] = m["requested_url"]
            if category == "gmp":
                gmps[m["company"]] = m["requested_url"]
    assert len(pages) == 6
    macro = json.loads(next(pinned("market"))[1])
    market = Mock(return_value=tuple(macro[k] for k in ("nifty_30d_return", "india_vix", "recent_ipo_avg_gain")))
    model = Mock(return_value={"predicted_gain_pct": 0, "prob_gt10": 0.25})
    monkeypatch.setattr(score_ipo, "get_market_data", market)
    monkeypatch.setattr(score_ipo, "score_ipo", model)
    monkeypatch.setattr("opi.gmp.discover_gmp_url", lambda company, **kw: gmps.get(company))
    monkeypatch.setattr(ingest, "_fetch_live_html_with_meta", lambda url, **kw: (pages[url], url))
    state = SimpleNamespace(ledger=ledger, runs=runs, clock=clock, model=model, market=market, pages=pages,
                            issues=[issue(n, i) for i, n in enumerate(NAMES, 73)], urls=urls,
                            data="".join(f'<tr><td><a href="{urls[n]}">{n}</a></td><td>P | 16 - 18 Dec</td></tr>' for n in NAMES))
    def feed(url, **kw):
        html = "<table><tr><th>Company</th><th>Status</th></tr>" + state.data + "</table>" if url == discover.DISCOVERY_URL else pages[url]
        return SimpleNamespace(status_code=200, text=html)
    monkeypatch.setattr(discover, "guarded_get", feed)
    state.gh = Mock(side_effect=lambda args: subprocess.CompletedProcess(args, 0, stdout=json.dumps([state.issues])))
    monkeypatch.setattr(manage_alerts, "run_gh_command", state.gh)

    def execute():
        monkeypatch.setattr(sys, "argv", ["opi.run_daily"])
        run_daily.main()

    def audit(run=RUN):
        if run:
            _, github_id, attempt = run.split("_")
            monkeypatch.setenv("GITHUB_RUN_ID", github_id)
            monkeypatch.setenv("GITHUB_RUN_ATTEMPT", attempt)
        argv = ["watchdog.py", "--check-overdue-and-coverage"]
        monkeypatch.setattr(sys, "argv", argv + (["--daily-run-id", run] if run else []))
        return watchdog.main()

    state.execute, state.audit = execute, audit
    return state


def test_76_real_sources_both_issue_states_and_strict_audit(env, capsys):
    original = env.ledger.read_bytes()
    env.issues[0]["state"] = "closed"  # actual state at run 50663954054
    env.execute()
    assert env.runs.read_text().count("MISSING_PRECLOSE_EVIDENCE") == 2
    assert not env.model.called and env.market.call_count == 2
    before = env.runs.read_bytes()
    assert env.audit() == 1
    out = capsys.readouterr().out
    assert "TRACKED_UNSCORED #74" in out and "TRACKED_UNSCORED #73" not in out
    assert "tentative listing 2026-12-23" in out
    assert "IMPENDING_LISTING_UNSCORED] Svatantra" in out and "Incident #73 is closed" in out
    env.issues[0]["state"] = "open"
    env.issues[1] = issue("Silverton Industries Ltd", 74)
    for _ in range(2):
        assert env.audit() == 0
        out = capsys.readouterr().out
        assert out.count("::warning::TRACKED_UNSCORED") == 2
        assert "Strict coverage FAILED" in out and "ALL CHECKS PASSED" not in out
    assert env.audit(None) == 1
    assert env.audit("daily_50663954054_2") == 1
    assert all(call.args[0][0] == "api" for call in env.gh.call_args_list)
    assert env.runs.read_bytes() == before and env.ledger.read_bytes() == original
    assert not env.ledger.with_name("missed_forward.csv").exists()


def test_new_gap_lookup_failure_and_contradictions_fail_closed(env):
    env.execute()
    original = env.issues[0]
    for item in [None, dict(original, body=""), dict(original, body=original["body"].replace("18", "19")),
                 dict(original, created_at="2026-12-20T18:42:01Z"), dict(original, pull_request={}),
                 dict(original, title=env.issues[1]["title"]), dict(original, state="closed")]:
        env.issues = [issue(NAMES[1], 74)] + ([item] if item else [])
        assert env.audit() == 1
    env.issues = [original, original]
    assert env.audit() == 1
    for rc, text in [(1, ""), (0, ""), (0, "[]"), (0, "[[], []]"), (0, "garbage")]:
        env.gh.side_effect = None
        env.gh.return_value = subprocess.CompletedProcess([], rc, stdout=text)
        assert env.audit() == 1
        with pytest.raises((RuntimeError, ValueError)):
            manage_alerts.report_unscored_closing(NAMES[0], "2026-12-18", "2026-12-23")
    assert all(call.args[0][0] == "api" for call in env.gh.call_args_list)


def test_cutoff_and_revision_no_post_commit_writes(env, monkeypatch, capsys):
    env.execute()
    missed = env.ledger.with_name("missed_forward.csv")
    env.clock.stamp = "2026-12-23T00:00:00+05:30"
    assert env.audit() == 1
    assert "TENTATIVE_CUTOFF_UNCONFIRMED" in capsys.readouterr().out and not missed.exists()
    for url in env.urls.values():
        env.pages[url] += "<table><tr><td>Listing Date</td><td>2026-12-24</td></tr></table>"
    assert env.audit() == 1  # conflicting with this attempt
    monkeypatch.setenv("OPI_DAILY_RUN_ID", "daily_2_1")
    env.execute()
    assert env.audit("daily_2_1") == 0 and not missed.exists()
    env.clock.stamp = "2026-12-24T00:00:00+05:30"
    assert env.audit("daily_2_1") == 1 and not missed.exists()
    monkeypatch.setenv("OPI_DAILY_RUN_ID", "daily_3_1")
    env.execute()
    committed = missed.read_bytes()
    assert committed.count(b"MISSED_FORWARD") == 2
    assert env.audit("daily_3_1") == 1 and missed.read_bytes() == committed
    assert not env.model.called and all(c.args[0][0] == "api" for c in env.gh.call_args_list)


def test_other_failures_still_block_daily(env, monkeypatch):
    env.execute()
    env.data = ""
    assert env.audit() == 1
    env.data = '<tr><td><a href="/ipo/untracked-ipo/333/">Untracked</a></td><td>P | 16 - 18 Dec</td></tr>'
    assert env.audit() == 1
    env.market.side_effect = RuntimeError("provider down")
    env.data = "".join(f'<tr><td><a href="{url}">{name}</a></td><td>P | 16 - 18 Dec</td></tr>'
                       for name, url in env.urls.items())
    monkeypatch.setenv("OPI_DAILY_RUN_ID", "daily_2_1")
    env.execute()
    assert "SKIPPED_SCORING_ERROR" in env.runs.read_text()
    assert env.audit("daily_2_1") == 1
    monkeypatch.setattr(watchdog, "check_missing_outcomes", lambda **kw: (
        False, "overdue", [dict(company="Prior IPO", listing_date="2026-12-13", days_overdue=8)]))
    assert env.audit() == 1
    monkeypatch.setattr(run_daily, "render_dashboard_html", Mock(side_effect=RuntimeError("dashboard failure")))
    monkeypatch.setenv("OPI_DAILY_RUN_ID", "daily_3_1")
    with pytest.raises(RuntimeError, match="dashboard failure"):
        env.execute()
    assert env.audit("daily_3_1") == 1


def test_dec21_actual_captures_and_hypothetical_close(env, monkeypatch, tmp_path):
    manifests = list(pinned("offer_terms"))
    assert len(manifests) == 8
    env.data = ""
    for m, html in manifests:
        url = m["requested_url"]
        assert set(m["fields"]) == set(offer_terms.FIELDS)
        assert offer_terms.extract(html, m["company"], m["close_date"])[0] == m["fields"]
        if m["close_date"] == "2026-12-21":
            env.pages[url] = html
            env.pages[discover.derive_subscription_url(url)] = SUB
            env.data += (f'<tr><td><a href="{url}">{m["company"]}</a></td><td>2026-12-17</td>'
                         '<td>2026-12-21</td><td></td><td></td><td></td><td>Mainboard</td></tr>')
    env.execute()
    assert not env.model.called and not env.gh.called
    directory = tmp_path / "data/evidence/offer_terms"
    saved = {p: p.read_bytes() for p in directory.iterdir()}
    assert len(saved) == 8
    env.data = env.data.replace("2026-12-21</td><td></td>", "2026-12-21</td><td>2026-12-28</td>")
    env.clock.stamp = "2026-12-21T19:00:00+05:30"
    monkeypatch.setenv("OPI_DAILY_RUN_ID", "daily_2_1")
    env.execute()
    assert env.audit("daily_2_1") == 0
    assert env.model.call_count == 4 and not env.gh.called
    with env.ledger.open() as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 4
    for row in rows:
        m = next(m for m, _ in manifests if m["company"] == row["company"])
        snapshot = json.loads(row["features_snapshot_json"])
        assert all(snapshot[k] == v for k, v in m["fields"].items())
        assert snapshot["evidence_manifests"]["lot_size"]["content_sha256"] == m["snapshot_sha256"]
    assert saved == {p: p.read_bytes() for p in directory.iterdir()}


@pytest.mark.parametrize("fault", ["wrong_issuer", "subscription", "same_run_issue"])
def test_only_missing_timely_terms_can_be_acknowledged(env, fault):
    if fault == "wrong_issuer":
        url = env.urls[NAMES[0]]
        env.pages[url] = env.pages[url].replace(NAMES[0], "Different Issuer")
    elif fault == "subscription":
        env.pages[discover.derive_subscription_url(env.urls[NAMES[0]])] = "<html>Unavailable</html>"
    else:
        env.issues[0]["created_at"] = "2026-12-20T18:42:00Z"
    env.execute()
    assert env.audit() == 1
    assert not env.model.called


@pytest.mark.parametrize("handler", [manage_alerts.handle_failure, manage_alerts.handle_success])
def test_bad_workflow_lookup_cannot_create_or_resolve_alerts(handler, monkeypatch):
    duplicate = dict(title="Daily run failed: 50663954054", number=76)
    for rc, stdout in [(1, ""), (0, "null"), (0, json.dumps([duplicate, duplicate]))]:
        github = Mock(return_value=subprocess.CompletedProcess([], rc, stdout=stdout))
        monkeypatch.setattr(manage_alerts, "run_gh_command", github)
        assert handler("soul991/OPI", "daily.yml", "42") == 1
        assert github.call_count == 1 and github.call_args.args[0][:2] == ["issue", "list"]
