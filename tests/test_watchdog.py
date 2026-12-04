import pandas as pd
"""Unit tests for watchdog staleness thresholds, checks, and keepalive logic (D-058)."""

import datetime as dt
import json
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

from scripts.watchdog import (
    check_missing_outcomes,
    check_scheduled_run_freshness,
    check_dashboard_freshness,
    check_openrouter_free_models,
    execute_keepalive_if_needed,
    run_watchdog,
)

ROOT_DIR = Path(__file__).resolve().parents[1]


def test_scheduled_run_freshness_fresh():
    """Verify check_scheduled_run_freshness returns True when last run is within threshold."""
    now_utc = dt.datetime.now(dt.timezone.utc)
    recent_time = (now_utc - dt.timedelta(hours=5)).strftime("%Y-%m-%dT%H:%M:%SZ")

    mock_res = MagicMock()
    mock_res.returncode = 0
    mock_res.stdout = json.dumps([{"createdAt": recent_time}])

    with patch("subprocess.run", return_value=mock_res):
        with patch("shutil.which", return_value="/usr/bin/gh"):
            ok, msg = check_scheduled_run_freshness(max_hours=36.0)
            assert ok is True
            assert "FRESH" in msg


def test_scheduled_run_freshness_stale():
    """Verify check_scheduled_run_freshness returns False when last run exceeds 36 hours."""
    now_utc = dt.datetime.now(dt.timezone.utc)
    stale_time = (now_utc - dt.timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M:%SZ")

    mock_res = MagicMock()
    mock_res.returncode = 0
    mock_res.stdout = json.dumps([{"createdAt": stale_time}])

    with patch("subprocess.run", return_value=mock_res):
        with patch("shutil.which", return_value="/usr/bin/gh"):
            ok, msg = check_scheduled_run_freshness(max_hours=36.0)
            assert ok is False
            assert "STALE" in msg


def test_dashboard_freshness_not_checked_is_fail():
    """Rule: NOT_CHECKED is never PASS in the watchdog."""
    mock_res = MagicMock()
    mock_res.returncode = 0
    mock_res.stdout = "[NOT_CHECKED] Live GitHub Pages unreachable from environment"
    mock_res.stderr = ""

    with patch("subprocess.run", return_value=mock_res):
        ok, msg = check_dashboard_freshness()
        assert ok is False
        assert "NOT_CHECKED" in msg


def test_dashboard_freshness_pass():
    """Verify successful dashboard verification returns True."""
    mock_res = MagicMock()
    mock_res.returncode = 0
    mock_res.stdout = "[PASS] Live GitHub Pages dashboard verified (HTTP 200) - FRESH"
    mock_res.stderr = ""

    with patch("subprocess.run", return_value=mock_res):
        ok, msg = check_dashboard_freshness()
        assert ok is True
        assert "HTTP 200" in msg


class _FakeOpenRouterResp:
    def __init__(self, payload=None, status_code=200, headers=None, url="https://openrouter.ai/api/v1/models"):
        self.status_code = status_code
        self.headers = headers or {}
        self.url = url
        self.content = json.dumps(payload).encode("utf-8") if payload is not None else b""
        self.closed = False

    def json(self):
        return json.loads(self.content.decode("utf-8", errors="replace"))

    def close(self):
        self.closed = True


def test_openrouter_free_models_matching():
    """Verify check_openrouter_free_models passes when configured models are in API response."""
    fake_api_data = {
        "data": [
            {"id": "nvidia/nemotron-3.5-super-vl:free"},
            {"id": "some/other-model"},
        ]
    }
    fake_resp = _FakeOpenRouterResp(payload=fake_api_data)

    with patch("requests.get", return_value=fake_resp) as mock_get:
        ok, msg = check_openrouter_free_models()
        assert ok is True
        assert "1 configured model(s) available" in msg
        assert mock_get.call_count == 1
        assert mock_get.call_args.kwargs.get("allow_redirects") is False
        assert fake_resp.closed is True


def test_openrouter_free_models_none_available():
    """Verify check_openrouter_free_models fails when none of the configured models are found."""
    fake_api_data = {
        "data": [
            {"id": "unrelated/model-a"},
            {"id": "unrelated/model-b"},
        ]
    }
    fake_resp = _FakeOpenRouterResp(payload=fake_api_data)

    with patch("requests.get", return_value=fake_resp) as mock_get:
        ok, msg = check_openrouter_free_models()
        assert ok is False
        assert "None of the configured research models" in msg
        assert mock_get.call_count == 1
        assert fake_resp.closed is True


@pytest.mark.parametrize(
    "unsafe_url",
    [
        "http://169.254.169.254/latest/meta-data/",
        "https://127.0.0.1/api/v1/models",
        "https://evil.example.com/api/v1/models",
        "http://openrouter.ai/api/v1/models",
    ],
)
def test_openrouter_free_models_blocks_unsafe_url_via_net_guard(tmp_path, unsafe_url):
    """Verify unsafe openrouter_models_url in custom config is blocked before HTTP fetch."""
    cfg_file = tmp_path / "custom_models.json"
    cfg_file.write_text(
        json.dumps({
            "models": ["nvidia/nemotron-3.5-super-vl:free"],
            "openrouter_models_url": unsafe_url,
        }),
        encoding="utf-8",
    )
    called = []
    with patch("requests.get", side_effect=lambda url, *a, **kw: called.append(url)):
        ok, msg = check_openrouter_free_models(models_json_path=cfg_file)

    assert called == []
    assert ok is False
    assert "source not permitted" in msg


def test_openrouter_free_models_blocks_unsafe_redirect(tmp_path):
    """Verify redirects from openrouter_models_url to non-LLM/private hosts are blocked."""
    cfg_file = tmp_path / "custom_models.json"
    cfg_file.write_text(
        json.dumps({
            "models": ["nvidia/nemotron-3.5-super-vl:free"],
            "openrouter_models_url": "https://openrouter.ai/api/v1/models",
        }),
        encoding="utf-8",
    )
    fetched = []

    def fake_redirect(url, *a, **kw):
        fetched.append(url)
        return _FakeOpenRouterResp(
            status_code=302,
            headers={"Location": "http://127.0.0.1/internal"},
            url=url,
        )

    with patch("requests.get", side_effect=fake_redirect):
        ok, msg = check_openrouter_free_models(models_json_path=cfg_file)

    assert fetched == ["https://openrouter.ai/api/v1/models"]
    assert ok is False
    assert "source not permitted" in msg


def test_keepalive_logic_under_threshold():
    """Verify keepalive does not trigger a commit when recent commits exist."""
    now_ts = int(dt.datetime.now(dt.timezone.utc).timestamp())
    recent_commit_ts = now_ts - (5 * 86400)  # 5 days ago

    mock_res = MagicMock()
    mock_res.returncode = 0
    mock_res.stdout = str(recent_commit_ts)

    with patch("subprocess.run", return_value=mock_res):
        ok, msg = execute_keepalive_if_needed(dry_run=True)
        assert ok is True
        assert "Keepalive not needed" in msg


def test_keepalive_logic_over_threshold():
    """Verify keepalive triggers when repo inactivity reaches or exceeds 30 days."""
    now_ts = int(dt.datetime.now(dt.timezone.utc).timestamp())
    stale_commit_ts = now_ts - (35 * 86400)  # 35 days ago

    mock_res = MagicMock()
    mock_res.returncode = 0
    mock_res.stdout = str(stale_commit_ts)

    with patch("subprocess.run", return_value=mock_res):
        ok, msg = execute_keepalive_if_needed(dry_run=True)
        assert ok is True
        assert "Would update heartbeat.txt" in msg


# ---- D-064: regression tests for the 2026-10-26 watchdog false failure -------------------------
def test_check_a_never_falls_back_to_a_stored_date(tmp_path):
    """D-064: if gh cannot query Actions (no token), check (a) must FAIL with the reason,
    not read a date from phases/*.md (that gave a false PASS at 28 h and a false FAIL at 55 h)."""
    mock_res = MagicMock()
    mock_res.returncode = 4
    mock_res.stdout = ""
    mock_res.stderr = "gh: To use GitHub CLI in a GitHub Actions workflow, set the GH_TOKEN environment variable."
    with patch("subprocess.run", return_value=mock_res):
        with patch("shutil.which", return_value="/usr/bin/gh"):
            ok, msg = check_scheduled_run_freshness(max_hours=36.0)
    assert ok is False
    assert "Could not determine" in msg and "GH_TOKEN" in msg
    src = (ROOT_DIR / "scripts" / "watchdog.py").read_text(encoding="utf-8")
    assert "actions_status" not in src and "actions_schedule_lag" not in src


def test_watchdog_workflow_has_token_and_actions_read():
    """D-064: watchdog.yml gives the check step GH_TOKEN and 'actions: read', and passes details to the alert."""
    text = (ROOT_DIR / ".github" / "workflows" / "watchdog.yml").read_text(encoding="utf-8")
    assert "actions: read" in text
    step = text[text.index("Execute Watchdog Health Check"):text.index("Alert on Failure")]
    assert "GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}" in step
    assert "pipefail" in step and "watchdog_output.txt" in step
    assert "--reason-file watchdog_output.txt" in text


def _fake_page(ts: str):
    resp = MagicMock()
    resp.status = 200
    body = f"<html>Generated automatically by <code>opi.report</code> at {ts} IST</html>" if ts else "<html>no stamp</html>"
    resp.read.return_value = body.encode()
    cm = MagicMock()
    cm.__enter__.return_value = resp
    cm.__exit__.return_value = False
    return cm


def test_verify_pages_measures_age_against_now(capsys):
    """D-064: an old dashboard is STALE (vs now), a fresh one PASSes, a missing timestamp FAILs."""
    import scripts.verify_pages as vp
    ist = dt.timezone(dt.timedelta(hours=5, minutes=30))
    now_ist = dt.datetime.now(dt.timezone.utc).astimezone(ist)
    fresh = (now_ist - dt.timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%S.000000")
    old = (now_ist - dt.timedelta(hours=60)).strftime("%Y-%m-%dT%H:%M:%S.000000")
    with patch("urllib.request.urlopen", return_value=_fake_page(fresh)), patch.object(vp, "get_last_scheduled_run_time", return_value=None):
        assert vp.verify_pages() == 0
    assert "FRESH" in capsys.readouterr().out
    with patch("urllib.request.urlopen", return_value=_fake_page(old)), patch.object(vp, "get_last_scheduled_run_time", return_value=None):
        assert vp.verify_pages() == 1
    assert "STALE" in capsys.readouterr().out
    with patch("urllib.request.urlopen", return_value=_fake_page("")), patch.object(vp, "get_last_scheduled_run_time", return_value=None):
        assert vp.verify_pages() == 1


def test_verify_pages_private_repo_404_fallback(capsys):
    """When GitHub Pages returns HTTP 404 on private repo, falls back to local dashboard/index.html."""
    import scripts.verify_pages as vp
    import urllib.error
    ist = dt.timezone(dt.timedelta(hours=5, minutes=30))
    now_ist = dt.datetime.now(dt.timezone.utc).astimezone(ist)
    fresh_time = (now_ist - dt.timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%S.000000")
    fresh_html = f"<html>Generated automatically by <code>opi.report</code> at {fresh_time} IST</html>"
    stale_time = (now_ist - dt.timedelta(hours=50)).strftime("%Y-%m-%dT%H:%M:%S.000000")
    stale_html = f"<html>Generated automatically by <code>opi.report</code> at {stale_time} IST</html>"

    err_404 = urllib.error.HTTPError("http://example.com", 404, "Not Found", {}, None)

    mock_fresh = MagicMock()
    mock_fresh.exists.return_value = True
    mock_fresh.read_text.return_value = fresh_html

    mock_stale = MagicMock()
    mock_stale.exists.return_value = True
    mock_stale.read_text.return_value = stale_html

    mock_missing = MagicMock()
    mock_missing.exists.return_value = False

    # 1. 404 with fresh local file -> PASS (0)
    with patch("urllib.request.urlopen", side_effect=err_404), \
         patch.object(vp, "LOCAL_DASHBOARD_PATH", mock_fresh), \
         patch.object(vp, "get_last_scheduled_run_time", return_value=None):
        assert vp.verify_pages() == 0
    out = capsys.readouterr().out
    assert "[PASS]" in out
    assert "private repo fallback" in out
    assert "FRESH" in out

    # 2. 404 with stale local file -> FAIL (1)
    with patch("urllib.request.urlopen", side_effect=err_404), \
         patch.object(vp, "LOCAL_DASHBOARD_PATH", mock_stale), \
         patch.object(vp, "get_last_scheduled_run_time", return_value=None):
        assert vp.verify_pages() == 1
    out = capsys.readouterr().out
    assert "[FAIL]" in out
    assert "STALE" in out

    # 3. 404 with missing local file -> FAIL (1)
    with patch("urllib.request.urlopen", side_effect=err_404), \
         patch.object(vp, "LOCAL_DASHBOARD_PATH", mock_missing), \
         patch.object(vp, "get_last_scheduled_run_time", return_value=None):
        assert vp.verify_pages() == 1
    out = capsys.readouterr().out
    assert "[FAIL]" in out



def test_alert_reason_file_is_used(tmp_path):
    """D-065: alert issues carry the watchdog SUMMARY text, not only a generic message."""
    import scripts.manage_alerts as ma
    f = tmp_path / "out.txt"
    f.write_text("noise\nSUMMARY: Watchdog FAILED with 1 issue(s):\n  - Scheduled Run Staleness: example reason\n", encoding="utf-8")
    captured = {}
    with patch.object(ma, "handle_failure", side_effect=lambda **kw: captured.update(kw) or 0), \
         patch("sys.argv", ["manage_alerts.py", "--on-failure", "--run-id", "1", "--workflow-name", "watchdog.yml", "--repo", "o/r", "--reason-file", str(f)]):
        assert ma.main() == 0
    assert "Scheduled Run Staleness: example reason" in captured["reason"]
    assert "noise" not in captured["reason"]

def test_missing_outcomes_threshold_boundary(tmp_path):
    """D-067: Threshold boundary check - exactly 2 days passes, 3 days fails."""
    log_csv = tmp_path / "synthetic_log.csv"
    run_log_csv = tmp_path / "synthetic_run_log.csv"

    # Synthetic log with one FORWARD row listed on 2026-10-28 lacking actual_gain_pct
    log_csv.write_text(
        "company,listing_date,status,pred_gain_pct,actual_gain_pct\n"
        "Boundary Tech Limited,2026-10-28,FORWARD,15.0,\n",
        encoding="utf-8"
    )
    run_log_csv.write_text(
        "timestamp,run_id,action,company,status,details\n"
        "2026-10-28T18:00:00+05:30,run_1,ACTUALS,Boundary Tech Limited,SKIPPED_FETCH_FAILED,403 Forbidden\n",
        encoding="utf-8"
    )

    # Day 0: 2026-10-28 (0 days) -> PASS
    ok0, _, overdue0 = check_missing_outcomes(log_path=log_csv, run_log_path=run_log_csv, current_date=dt.date(2026, 10, 28))
    assert ok0 is True
    assert len(overdue0) == 0

    # Day 2: 2026-10-30 (exactly 2 days) -> PASS
    ok2, _, overdue2 = check_missing_outcomes(log_path=log_csv, run_log_path=run_log_csv, current_date=dt.date(2026, 10, 30))
    assert ok2 is True
    assert len(overdue2) == 0

    # Day 3: 2026-10-31 (3 days) -> FAIL
    ok3, msg3, overdue3 = check_missing_outcomes(log_path=log_csv, run_log_path=run_log_csv, current_date=dt.date(2026, 10, 31))
    assert ok3 is False
    assert len(overdue3) == 1
    assert overdue3[0]["company"] == "Boundary Tech Limited"
    assert overdue3[0]["days_overdue"] == 3
    assert "Boundary Tech Limited" in msg3
    assert "403 Forbidden" in msg3


def test_missing_outcomes_recorded_rows_ignored(tmp_path):
    """D-067: Completed forward rows with outcomes recorded are ignored regardless of age."""
    log_csv = tmp_path / "synthetic_log.csv"
    log_csv.write_text(
        "company,listing_date,status,pred_gain_pct,actual_gain_pct\n"
        "Old Completed Corp,2026-09-01,FORWARD,20.0,22.5\n",
        encoding="utf-8"
    )
    ok, _, overdue = check_missing_outcomes(log_path=log_csv, current_date=dt.date(2026, 10, 30))
    assert ok is True
    assert len(overdue) == 0


def test_missing_outcomes_alert_names_company_and_no_key_material(tmp_path):
    """D-067: Alert message contains company name and sanitizes any sensitive API token."""
    log_csv = tmp_path / "synthetic_log.csv"
    run_log_csv = tmp_path / "synthetic_run_log.csv"

    log_csv.write_text(
        "company,listing_date,status,pred_gain_pct,actual_gain_pct\n"
        "Sensitive Data Corp,2026-10-20,FORWARD,10.0,\n",
        encoding="utf-8"
    )
    mock_key = "sk" + "-or-v1-abcdef0123456789abcdef0123456789"
    run_log_csv.write_text(
        f"timestamp,run_id,action,company,status,details\n"
        f"2026-10-21T18:00:00+05:30,run_2,ACTUALS,Sensitive Data Corp,SKIPPED_ERROR,Auth failed with {mock_key}\n",
        encoding="utf-8"
    )

    ok, msg, overdue = check_missing_outcomes(log_path=log_csv, run_log_path=run_log_csv, current_date=dt.date(2026, 10, 30))
    assert ok is False
    assert len(overdue) == 1
    assert "Sensitive Data Corp" in msg
    assert "sk" + "-or-" not in msg
    assert "[REDACTED_API_KEY]" in msg



def test_watchdog_script_standalone_execution():
    """Verify scripts/watchdog.py can be invoked directly as a script without PYTHONPATH set."""
    import os
    import subprocess
    import sys
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    res = subprocess.run(
        [sys.executable, str(ROOT_DIR / "scripts" / "watchdog.py"), "--help"],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        env=env,
    )
    assert res.returncode == 0
    assert "watchdog.py" in res.stdout or "usage:" in res.stdout


def test_coverage_alert_threshold_boundaries(tmp_path):
    """D-080: Coverage check flags closed unlogged IPOs within 2 days of listing, warns for 5 days."""
    from scripts.watchdog import check_unlogged_closing_ipos
    log_csv = tmp_path / "synthetic_log.csv"
    log_csv.write_text("company,listing_date,status\nAlready Logged Co,2026-11-04,FORWARD\n", encoding="utf-8")
    missed_csv = tmp_path / "missed.csv"
    today = dt.date(2026, 11, 2)

    # 1. Closed, unlogged, listing in 2 days (boundary <= 2 days) -> FAIL
    cands_urgent = [
        {
            "company": "Urgent Listing Ltd",
            "close_date": "2026-11-01",
            "listing_date": "2026-11-04",  # (2026-11-04 - 2026-11-02) = 2 days
            "status": "CLOSED_UNLISTED"
        }
    ]
    ok1, msg1, urgent1 = check_unlogged_closing_ipos(
        candidates=cands_urgent, log_path=log_csv, missed_path=missed_csv, current_date=today, threshold_days=2
    )
    assert ok1 is False
    assert len(urgent1) == 1
    assert urgent1[0]["company"] == "Urgent Listing Ltd"
    assert urgent1[0]["type"] == "IMPENDING_LISTING_UNSCORED"
    assert "Urgent Listing Ltd" in msg1

    # 2. Closed, unlogged, listing in 5 days (boundary > 2 days) -> PASS with warning
    cands_warn = [
        {
            "company": "Future Listing Ltd",
            "close_date": "2026-11-01",
            "listing_date": "2026-11-07",  # 5 days
            "status": "CLOSED_UNLISTED"
        }
    ]
    ok2, msg2, urgent2 = check_unlogged_closing_ipos(
        candidates=cands_warn, log_path=log_csv, missed_path=missed_csv, current_date=today, threshold_days=2
    )
    assert ok2 is True
    assert len(urgent2) == 0
    assert "[WARN]" in msg2
    assert "Future Listing Ltd" in msg2

    # 3. Candidate already logged in prediction_log.csv -> PASS
    cands_logged = [
        {
            "company": "Already Logged Co",
            "close_date": "2026-11-01",
            "listing_date": "2026-11-04",
            "status": "CLOSED_UNLISTED"
        }
    ]
    ok3, msg3, urgent3 = check_unlogged_closing_ipos(
        candidates=cands_logged, log_path=log_csv, missed_path=missed_csv, current_date=today, threshold_days=2
    )
    assert ok3 is True
    assert len(urgent3) == 0

    # 4. Candidate with bidding open -> PASS
    cands_open = [
        {
            "company": "Bidding Open Ltd",
            "close_date": "2026-11-05",
            "listing_date": "2026-11-10",
            "status": "BIDDING_OPEN"
        }
    ]
    ok4, msg4, urgent4 = check_unlogged_closing_ipos(
        candidates=cands_open, log_path=log_csv, missed_path=missed_csv, current_date=today, threshold_days=2
    )
    assert ok4 is True
    assert len(urgent4) == 0


def test_missed_forward_csv_recording(tmp_path):
    """D-080: Listed unlogged IPOs are recorded into missed_forward.csv as MISSED_FORWARD."""
    from scripts.watchdog import check_unlogged_closing_ipos
    log_csv = tmp_path / "synthetic_log.csv"
    log_csv.write_text("company,listing_date,status\n", encoding="utf-8")
    missed_csv = tmp_path / "missed.csv"
    today = dt.date(2026, 11, 2)

    cands = [
        {
            "company": "Overdue Unscored Ltd",
            "close_date": "2026-10-25",
            "listing_date": "2026-10-28",  # Listed 5 days ago!
            "status": "LISTED"
        }
    ]
    ok, msg, urgent = check_unlogged_closing_ipos(
        candidates=cands, log_path=log_csv, missed_path=missed_csv, current_date=today
    )
    assert ok is False
    assert len(urgent) == 1
    assert urgent[0]["type"] == "MISSED_FORWARD"
    assert missed_csv.exists()

    content = missed_csv.read_text(encoding="utf-8")
    assert "Overdue Unscored Ltd" in content
    assert "MISSED_FORWARD" in content

    # Test idempotence: running again doesn't duplicate
    check_unlogged_closing_ipos(candidates=cands, log_path=log_csv, missed_path=missed_csv, current_date=today)
    lines = [l for l in missed_csv.read_text(encoding="utf-8").splitlines() if "Overdue Unscored Ltd" in l]
    assert len(lines) == 1


def test_watchdog_runs_verify_extra_and_reports_failure():
    """D-086: Watchdog executes verify_extra.py and reports failing check lines."""
    from scripts.watchdog import check_verify_extra

    mock_res = MagicMock()
    mock_res.returncode = 1
    mock_res.stdout = (
        "[PASS] subscription figures in Phase 11+ reports equal prediction_log values\n"
        "[FAIL] each listed date has a parsed Nifty evidence file: missing: 2026-11-02\n"
        "\nSUMMARY: 6 pass, 0 warn, 1 fail\n"
    )
    mock_res.stderr = ""

    with patch("subprocess.run", return_value=mock_res):
        ok, msg, failing = check_verify_extra()
        assert ok is False
        assert len(failing) >= 1
        assert "each listed date has a parsed Nifty evidence file" in msg
        assert "missing: 2026-11-02" in msg



def test_missing_outcomes_alert_does_not_block_run_daily(tmp_path):
    """D-095: Overdue outcomes or coverage alerts must not make run_daily raise.

    (a) run_daily exits 0 and records MISSING_OUTCOME_ALERT in run_log.csv for overdue row.
    (b) daily.yml runs check_overdue_outcomes_and_coverage after commit_and_push with no continue-on-error.
    (c) Real exceptions inside discovery/scoring/outcomes still cause run_daily to fail.
    """
    from opi.run_daily import run_daily_forward_test
    from scripts.watchdog import run_overdue_and_coverage_check

    # 1. Setup synthetic environment with an overdue unrecorded listing (>2 days ago)
    log_file = tmp_path / "prediction_log.csv"
    run_log_file = tmp_path / "run_log.csv"
    
    overdue_df = pd.DataFrame([{
        "scored_at": "2026-10-25T18:30:00+05:30",
        "company": "Overdue Corp",
        "open_date": "2026-10-20",
        "close_date": "2026-10-24",
        "listing_date": "2026-10-28",  # >2 days ago
        "features_snapshot_json": '{"issue_price": 100.0}',
        "pred_gain_pct": "12.0",
        "pred_prob_gt10": "0.60",
        "gmp_pct_at_scoring": "10.0",
        "actual_gain_pct": "",
        "status": "FORWARD",
        "notes": "synthetic row"
    }])
    overdue_df.to_csv(log_file, index=False)

    with patch("opi.log.LOG_PATH", log_file), \
         patch("opi.log.RUN_LOG_PATH", run_log_file), \
         patch("opi.discover.discover_ipos", return_value=[]), \
         patch("opi.market.ensure_market_evidence_for_listed_dates", return_value={"status": "OK"}), \
         patch("opi.run_daily.render_dashboard_html", return_value=tmp_path / "dash.html"), \
         patch("opi.report.render_pre_listing_markdown", return_value=""), \
         patch("opi.run_daily.execute_two_tier_outcome_chain", return_value={"status": "SKIPPED_NO_MATCH", "reason": "test mock"}):
        
        # run_daily must NOT raise RuntimeError
        run_daily_forward_test(dry_run=False, log_path=log_file, run_log_path=run_log_file, missed_path=tmp_path / 'missed.csv')

    # Verify run_log contains MISSING_OUTCOME_ALERT
    assert run_log_file.exists()
    rl_df = pd.read_csv(run_log_file)
    alert_rows = rl_df[(rl_df["company"] == "Overdue Corp") & (rl_df["status"] == "MISSING_OUTCOME_ALERT")]
    assert len(alert_rows) >= 1

    # Verify watchdog CLI function returns 1 (alert condition exists)
    with patch("opi.log.LOG_PATH", log_file), patch("opi.log.RUN_LOG_PATH", run_log_file):
        missed_file = tmp_path / 'missed_forward.csv'
        ret_alert = run_overdue_and_coverage_check(log_path=log_file, candidates=[], missed_path=missed_file)
        assert ret_alert == 1

    # 2. Workflow-order test
    daily_wf = ROOT_DIR / ".github" / "workflows" / "daily.yml"
    assert daily_wf.exists()
    wf_text = daily_wf.read_text(encoding="utf-8")
    assert "id: commit_and_push" in wf_text
    assert "id: check_overdue_outcomes_and_coverage" in wf_text
    assert "id: alert_on_failure" in wf_text
    
    idx_commit = wf_text.index("id: commit_and_push")
    idx_alert_step = wf_text.index("id: check_overdue_outcomes_and_coverage")
    idx_failure = wf_text.index("id: alert_on_failure")
    
    assert idx_commit < idx_alert_step < idx_failure, "Alert step must run after commit_and_push and before alert_on_failure"
    
    # Assert alert step has no continue-on-error
    alert_step_block = wf_text[idx_alert_step:idx_failure]
    assert "continue-on-error: true" not in alert_step_block

    # 3. Verify real exception inside execution chain still fails run_daily
    with patch("opi.log.LOG_PATH", log_file), \
         patch("opi.log.RUN_LOG_PATH", run_log_file), \
         patch("opi.discover.discover_ipos", return_value=[]), \
         patch("opi.run_daily.execute_two_tier_outcome_chain", side_effect=RuntimeError("Simulated outcome crash")):
        with pytest.raises(RuntimeError, match="Simulated outcome crash"):
            run_daily_forward_test(dry_run=False, log_path=log_file, run_log_path=run_log_file, missed_path=tmp_path / 'missed.csv')

def test_overdue_outcomes_alert_thresholds(tmp_path):
    """D-109: Overdue outcomes between 3-7 days do not fail watchdog; 8+ days fail."""
    from scripts.watchdog import run_overdue_and_coverage_check
    import datetime as dt
    log_file = tmp_path / "prediction_log.csv"
    cur_date = dt.date(2026, 11, 10)

    # 1. 3 days overdue (listed 2026-11-07 vs cur_date 2026-11-10): PASS (returns 0)
    df_3d = pd.DataFrame([{
        "scored_at": "2026-11-05T18:30:00+05:30",
        "company": "Three Day Corp",
        "listing_date": "2026-11-07",
        "status": "FORWARD",
        "actual_gain_pct": "",
    }])
    df_3d.to_csv(log_file, index=False)
    ret_3d = run_overdue_and_coverage_check(log_path=log_file, candidates=[], missed_path=tmp_path / "m1.csv", current_date=cur_date)
    assert ret_3d == 0, "3 days overdue outcome must not fail the workflow"

    # 2. 8 days overdue (listed 2026-11-02 vs cur_date 2026-11-10): FAIL (returns 1)
    df_8d = pd.DataFrame([{
        "scored_at": "2026-10-31T18:30:00+05:30",
        "company": "Eight Day Corp",
        "listing_date": "2026-11-02",
        "status": "FORWARD",
        "actual_gain_pct": "",
    }])
    df_8d.to_csv(log_file, index=False)
    ret_8d = run_overdue_and_coverage_check(log_path=log_file, candidates=[], missed_path=tmp_path / "m2.csv", current_date=cur_date)
    assert ret_8d == 1, "8 days overdue outcome must fail the workflow"


def test_run_watchdog_respects_d109_day8_threshold(tmp_path):
    """H-6: run_watchdog must allow 3-7 day overdue outcomes and only hard-fail on Day 8+."""
    from scripts.watchdog import run_watchdog

    # 1. 3-day overdue: check_missing_outcomes returns overdue_d with days_overdue=3
    mock_overdue_3d = [{"company": "Three Day Corp", "listing_date": "2026-11-07", "days_overdue": 3}]
    with patch("scripts.watchdog.ROOT_DIR", tmp_path), \
         patch("scripts.watchdog.check_scheduled_run_freshness", return_value=(True, "OK")), \
         patch("scripts.watchdog.check_dashboard_freshness", return_value=(True, "OK")), \
         patch("scripts.watchdog.check_missing_outcomes", return_value=(False, "3 days overdue", mock_overdue_3d)), \
         patch("scripts.watchdog.check_unlogged_closing_ipos", return_value=(True, "OK", [])), \
         patch("scripts.watchdog.check_verify_extra", return_value=(True, "OK", [])), \
         patch("scripts.watchdog.execute_keepalive_if_needed", return_value=(True, "OK")):
        res_3d = run_watchdog(skip_network_for_testing=True)
        assert res_3d == 0, "run_watchdog must PASS on 3-7 days overdue outcomes per D-109"

    # 2. 8-day overdue: check_missing_outcomes returns overdue_d with days_overdue=8
    mock_overdue_8d = [{"company": "Eight Day Corp", "listing_date": "2026-11-02", "days_overdue": 8}]
    with patch("scripts.watchdog.ROOT_DIR", tmp_path), \
         patch("scripts.watchdog.check_scheduled_run_freshness", return_value=(True, "OK")), \
         patch("scripts.watchdog.check_dashboard_freshness", return_value=(True, "OK")), \
         patch("scripts.watchdog.check_missing_outcomes", return_value=(False, "8 days overdue", mock_overdue_8d)), \
         patch("scripts.watchdog.check_unlogged_closing_ipos", return_value=(True, "OK", [])), \
         patch("scripts.watchdog.check_verify_extra", return_value=(True, "OK", [])), \
         patch("scripts.watchdog.execute_keepalive_if_needed", return_value=(True, "OK")):
        res_8d = run_watchdog(skip_network_for_testing=True)
        assert res_8d == 1, "run_watchdog must FAIL on 8+ days overdue outcomes per D-109"


def test_already_recorded_missed_forward_does_not_fail_watchdog(tmp_path):
    """D-124: If an unlogged listed IPO is already in missed_forward.csv, it must warn, not fail."""
    from scripts.watchdog import check_unlogged_closing_ipos
    log_csv = tmp_path / "synthetic_log.csv"
    log_csv.write_text("company,listing_date,status\n", encoding="utf-8")
    missed_csv = tmp_path / "missed.csv"
    today = dt.date(2026, 11, 2)

    cands = [
        {
            "company": "Past Listed Co",
            "close_date": "2026-10-25",
            "listing_date": "2026-10-28",
            "status": "LISTED",
        }
    ]

    # Run 1: First time discovered -> recorded as MISSED_FORWARD, triggers urgent alert
    ok1, msg1, urgent1 = check_unlogged_closing_ipos(
        candidates=cands, log_path=log_csv, missed_path=missed_csv, current_date=today
    )
    assert ok1 is False
    assert len(urgent1) == 1
    assert urgent1[0]["type"] == "MISSED_FORWARD"

    # Run 2: Next run / next day -> already recorded in missed_forward.csv, must NOT fail
    ok2, msg2, urgent2 = check_unlogged_closing_ipos(
        candidates=cands, log_path=log_csv, missed_path=missed_csv, current_date=today
    )
    assert ok2 is True
    assert len(urgent2) == 0
    assert "[WARN]" in msg2
    assert "already recorded as MISSED_FORWARD" in msg2


def test_run_overdue_and_coverage_check_passes_current_date(tmp_path):
    """D-124: run_overdue_and_coverage_check passes current_date to check_unlogged_closing_ipos."""
    from scripts.watchdog import run_overdue_and_coverage_check

    log_file = tmp_path / "pred_log.csv"
    log_file.write_text("company,listing_date,status,actual_gain_pct\n", encoding="utf-8")
    missed_file = tmp_path / "missed.csv"
    eval_date = dt.date(2026, 11, 10)

    # Candidate listed on 2026-11-09 (1 day before eval_date, but days in past relative to today)
    # If current_date is properly passed, days_to_listing is -1 -> newly recorded as MISSED_FORWARD and fails
    cands = [
        {
            "company": "Relative Date IPO",
            "close_date": "2026-11-05",
            "listing_date": "2026-11-09",
            "status": "LISTED",
        }
    ]

    ret = run_overdue_and_coverage_check(
        log_path=log_file,
        candidates=cands,
        missed_path=missed_file,
        current_date=eval_date,
    )
    assert ret == 1
    assert missed_file.exists()


def test_record_schedule_lag_before_6am():
    """D-123: compute_schedule_lag handles runs started before 06:00 UTC without pd.Timedelta error."""
    from scripts.record_schedule_lag import compute_schedule_lag

    fake_runs = [
        {
            "databaseId": 12345678,
            "createdAt": "2026-11-19T05:25:00Z",
            "startedAt": "2026-11-19T05:30:00Z",
            "status": "completed",
            "conclusion": "success",
        }
    ]

    records = compute_schedule_lag(runs=fake_runs)
    assert len(records) == 1
    # Intended should be previous day 14:00 UTC
    assert records[0]["intended_cron_utc"] == "2026-11-18 14:00 UTC"
    assert records[0]["started_at_utc"] == "2026-11-19 05:30:00 UTC"
    assert records[0]["lag_hours"] == 15.5


def test_record_schedule_lag_empty_runs():
    """D-123: generate_markdown handles empty runs without ZeroDivisionError."""
    from scripts.record_schedule_lag import generate_markdown

    md = generate_markdown([])
    assert "No scheduled runs found" in md


def test_watchdog_resolves_blank_listing_date_via_overview(tmp_path):
    """D-136: Closed unlogged IPOs missing listing_date resolve via confirm_listing_date_from_overview."""
    from scripts.watchdog import check_unlogged_closing_ipos

    log_csv = tmp_path / "synthetic_log.csv"
    log_csv.write_text("company,listing_date,status\n", encoding="utf-8")
    missed_csv = tmp_path / "missed.csv"
    today = dt.date(2026, 11, 30)

    # 1. Closed IPO with blank listing_date resolves to impending listing (<= threshold_days) -> FAIL
    cands_impending = [
        {
            "company": "Synthetic Resolved Blank Listing Corp",
            "close_date": "2026-11-28",
            "listing_date": "",
            "status": "UNKNOWN_LISTING_DATE",
            "overview_url": "https://example.com/ipo/test/1/",
        }
    ]
    with patch("opi.discover.confirm_listing_date_from_overview", return_value=dt.date(2026, 12, 2)) as mock_confirm:
        ok, msg, urgent = check_unlogged_closing_ipos(
            candidates=cands_impending,
            log_path=log_csv,
            missed_path=missed_csv,
            current_date=today,
            threshold_days=2,
        )
    mock_confirm.assert_called_once_with("https://example.com/ipo/test/1/")
    assert ok is False
    assert len(urgent) == 1
    assert urgent[0]["type"] == "IMPENDING_LISTING_UNSCORED"
    assert urgent[0]["company"] == "Synthetic Resolved Blank Listing Corp"
    assert urgent[0]["listing_date"] == "2026-12-02"
    assert "Synthetic Resolved Blank Listing Corp" in msg

    # 2. Resolved to far-future listing (> threshold_days) -> PASS with [WARN]
    with patch("opi.discover.confirm_listing_date_from_overview", return_value=dt.date(2026, 12, 5)):
        ok_far, msg_far, urgent_far = check_unlogged_closing_ipos(
            candidates=cands_impending,
            log_path=log_csv,
            missed_path=missed_csv,
            current_date=today,
            threshold_days=2,
        )
    assert ok_far is True
    assert len(urgent_far) == 0
    assert "[WARN]" in msg_far
    assert "2026-12-05" in msg_far

    # 3. Resolved to past listing date -> MISSED_FORWARD recorded (D-080) and idempotent on rerun (D-124)
    cands_past = [
        {
            "company": "Synthetic Resolved Past Listed Corp",
            "close_date": "2026-11-25",
            "listing_date": "",
            "status": "UNKNOWN_LISTING_DATE",
            "overview_url": "https://example.com/ipo/test/2/",
        }
    ]
    with patch("opi.discover.confirm_listing_date_from_overview", return_value=dt.date(2026, 11, 29)):
        ok_past, _, urgent_past = check_unlogged_closing_ipos(
            candidates=cands_past,
            log_path=log_csv,
            missed_path=missed_csv,
            current_date=today,
        )
        assert ok_past is False
        assert len(urgent_past) == 1
        assert urgent_past[0]["type"] == "MISSED_FORWARD"
        assert missed_csv.exists()

        ok_rerun, msg_rerun, urgent_rerun = check_unlogged_closing_ipos(
            candidates=cands_past,
            log_path=log_csv,
            missed_path=missed_csv,
            current_date=today,
        )
        assert ok_rerun is True
        assert len(urgent_rerun) == 0
        assert "[WARN]" in msg_rerun
        assert "already recorded as MISSED_FORWARD" in msg_rerun


def test_watchdog_flags_unresolved_blank_listing_date_closed_ipo(tmp_path):
    """D-136: Closed unlogged IPOs whose listing_date remains unresolved must alert (>=2d) or warn (<2d)."""
    from scripts.watchdog import check_unlogged_closing_ipos

    log_csv = tmp_path / "synthetic_log.csv"
    log_csv.write_text("company,listing_date,status\n", encoding="utf-8")
    missed_csv = tmp_path / "missed.csv"
    today = dt.date(2026, 11, 30)

    # 1. Closed 3 days ago with blank listing_date and confirm returning None -> urgent FAIL
    cands_3d = [
        {
            "company": "Synthetic Unresolved Stale Corp",
            "close_date": "2026-11-27",
            "listing_date": "",
            "status": "UNKNOWN_LISTING_DATE",
            "overview_url": "https://example.com/ipo/unresolved/1/",
        }
    ]
    with patch("opi.discover.confirm_listing_date_from_overview", return_value=None) as mock_confirm:
        ok_3d, msg_3d, urgent_3d = check_unlogged_closing_ipos(
            candidates=cands_3d,
            log_path=log_csv,
            missed_path=missed_csv,
            current_date=today,
        )
    mock_confirm.assert_called_once_with("https://example.com/ipo/unresolved/1/")
    assert ok_3d is False
    assert len(urgent_3d) == 1
    assert urgent_3d[0]["type"] == "UNKNOWN_LISTING_DATE_UNSCORED"
    assert urgent_3d[0]["company"] == "Synthetic Unresolved Stale Corp"
    assert urgent_3d[0]["close_date"] == "2026-11-27"
    assert "Synthetic Unresolved Stale Corp" in msg_3d
    assert "UNKNOWN_LISTING_DATE_UNSCORED" in msg_3d

    # 2. Boundary: closed exactly 2 days ago with missing listing_date -> urgent FAIL
    cands_2d = [
        {
            "company": "Synthetic Unresolved TwoDay Corp",
            "close_date": "2026-11-28",
            "listing_date": "TBD",
            "status": "CLOSED_UNLISTED",
            "overview_url": "",
        }
    ]
    with patch("opi.discover.confirm_listing_date_from_overview", return_value=None):
        ok_2d, msg_2d, urgent_2d = check_unlogged_closing_ipos(
            candidates=cands_2d,
            log_path=log_csv,
            missed_path=missed_csv,
            current_date=today,
        )
    assert ok_2d is False
    assert len(urgent_2d) == 1
    assert urgent_2d[0]["type"] == "UNKNOWN_LISTING_DATE_UNSCORED"
    assert "Synthetic Unresolved TwoDay Corp" in msg_2d

    # 3. Closed < 2 days ago (1 day ago) with missing listing_date -> PASS with [WARN]
    cands_1d = [
        {
            "company": "Synthetic Unresolved Fresh Corp",
            "close_date": "2026-11-29",
            "listing_date": "",
            "status": "UNKNOWN_LISTING_DATE",
            "overview_url": "https://example.com/ipo/unresolved/2/",
        }
    ]
    with patch("opi.discover.confirm_listing_date_from_overview", return_value=None):
        ok_1d, msg_1d, urgent_1d = check_unlogged_closing_ipos(
            candidates=cands_1d,
            log_path=log_csv,
            missed_path=missed_csv,
            current_date=today,
        )
    assert ok_1d is True
    assert len(urgent_1d) == 0
    assert "[WARN]" in msg_1d
    assert "Synthetic Unresolved Fresh Corp" in msg_1d

    # 4. Closed with missing close_date and missing listing_date -> urgent FAIL
    cands_no_cd = [
        {
            "company": "Synthetic Unresolved NoCloseDate Corp",
            "close_date": "",
            "listing_date": "",
            "status": "UNKNOWN_LISTING_DATE",
            "overview_url": "",
        }
    ]
    ok_nocd, msg_nocd, urgent_nocd = check_unlogged_closing_ipos(
        candidates=cands_no_cd,
        log_path=log_csv,
        missed_path=missed_csv,
        current_date=today,
    )
    assert ok_nocd is False
    assert len(urgent_nocd) == 1
    assert urgent_nocd[0]["type"] == "UNKNOWN_LISTING_DATE_UNSCORED"
    assert "Synthetic Unresolved NoCloseDate Corp" in msg_nocd

    # 5. BIDDING_OPEN IPO with blank listing_date must not fetch overview or warn/fail
    cands_open = [
        {
            "company": "Synthetic Still Open Corp",
            "close_date": "2026-12-03",
            "listing_date": "",
            "status": "BIDDING_OPEN",
            "overview_url": "https://example.com/ipo/open/1/",
        }
    ]
    with patch("opi.discover.confirm_listing_date_from_overview") as mock_open_confirm:
        ok_open, msg_open, urgent_open = check_unlogged_closing_ipos(
            candidates=cands_open,
            log_path=log_csv,
            missed_path=missed_csv,
            current_date=today,
        )
    mock_open_confirm.assert_not_called()
    assert ok_open is True
    assert len(urgent_open) == 0
    assert "[WARN]" not in msg_open




@pytest.mark.parametrize("dispatch_age,expected", [(None, 1), (48, 1), (2, 0)])
def test_watchdog_detects_missing_notification_dispatch(tmp_path, monkeypatch, dispatch_age, expected):
    from scripts import watchdog

    def gh_run(args, **kwargs):
        workflow = args[args.index("--workflow") + 1]
        if workflow == "daily.yml":
            age = 1  # A healthy daily workflow cannot mask a silent dispatcher.
        else:
            assert workflow == "notify.yml"
            assert args[args.index("--branch") + 1] == "main"
            assert args[args.index("--event") + 1] == "workflow_dispatch"
            assert args[args.index("--user") + 1] == "soul991"
            assert "--status" not in args
            age = dispatch_age
        now = dt.datetime.now(dt.timezone.utc)
        rows = [] if age is None else [{"createdAt": (now - dt.timedelta(hours=age)).isoformat()}]
        return subprocess.CompletedProcess(args, 0, json.dumps(rows), "")

    monkeypatch.setattr(watchdog, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(watchdog.shutil, "which", lambda name: "gh")
    monkeypatch.setattr(watchdog.subprocess, "run", gh_run)
    for name in ("check_dashboard_freshness", "check_openrouter_free_models", "execute_keepalive_if_needed"):
        monkeypatch.setattr(watchdog, name, lambda **kwargs: (True, "OK"))
    for name in ("check_missing_outcomes", "check_unlogged_closing_ipos", "check_verify_extra"):
        monkeypatch.setattr(watchdog, name, lambda: (True, "OK", []))

    assert watchdog.run_watchdog() == expected
    if expected:
        assert (tmp_path / "watchdog_failed_step.txt").read_text().strip() == "notification dispatch freshness"
