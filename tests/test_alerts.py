from telegram_samples import SAMPLE_TOKEN

from pathlib import Path
"""Unit tests for automated GitHub issue alerts and deduplication (D-057)."""

import json
import os
import subprocess
from unittest.mock import MagicMock, patch
import pytest

ROOT_DIR = Path(__file__).resolve().parents[1]

from scripts.manage_alerts import (
    sanitize_text,
    get_target_repo,
    get_workflow_label,
    list_open_alert_issues,
    handle_failure,
    handle_success,
)


def test_sanitize_text_redacts_keys():
    """Verify secret keys and tokens are strictly redacted and cannot leak into issues."""
    prefix = "".join(["s", "k", "-", "o", "r", "-"])
    fake_openrouter_key = prefix + "v1-" + "a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6q7r8s9t0"
    fake_gh_token = "".join(("ghp_", "1234567890abcdef1234567890abcdef123456"))
    raw_text = f"Error communicating with OpenRouter using key {fake_openrouter_key} and token {fake_gh_token}"

    sanitized = sanitize_text(raw_text)
    assert fake_openrouter_key not in sanitized
    assert fake_gh_token not in sanitized
    assert prefix not in sanitized
    assert "[REDACTED_API_KEY]" in sanitized
    assert "[REDACTED_GH_TOKEN]" in sanitized


def test_sanitize_text_redacts_telegram_secrets(monkeypatch):
    """H-2: Telegram bot token and chat ID must be redacted from alert text and issue comments."""
    fake_token = SAMPLE_TOKEN
    fake_chat = "123456789"
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", fake_token)
    monkeypatch.setenv("TELEGRAM_CHAT_ID", fake_chat)

    text = f"Failed post to https://api.telegram.org/bot{fake_token}/sendMessage with chat_id={fake_chat}"
    sanitized = sanitize_text(text)
    assert fake_token not in sanitized
    assert fake_chat not in sanitized
    assert "[REDACTED" in sanitized


def test_workflow_labels_isolated():
    """H-2: Workflows must be categorized into distinct labels to prevent cross-workflow issue closing."""
    assert get_workflow_label("notify.yml") == "Notify"
    assert get_workflow_label("canary.yml") == "Canary"
    assert get_workflow_label("monthly_retrain.yml") == "Monthly Retrain"
    assert get_workflow_label("daily.yml") == "Daily"
    assert get_workflow_label("watchdog.yml") == "Watchdog"
    assert get_workflow_label("probe_sources.yml") == "Probe Sources"


def test_sanitize_text_redacts_env_secrets(monkeypatch):
    """Verify environment variable values are scrubbed if present in error messages."""
    secret_val = "SuperSecretCustomVal9988!"
    monkeypatch.setenv("OPENROUTER_API_KEY", secret_val)
    raw_text = f"Failed to authenticate with bearer {secret_val}"
    sanitized = sanitize_text(raw_text)
    assert secret_val not in sanitized
    assert "[REDACTED_SECRET]" in sanitized


@patch("scripts.manage_alerts.run_gh_command")
def test_handle_failure_creates_new_issue_when_none_open(mock_gh):
    """When no failure issue is currently open, handle_failure must create a new issue."""
    # First call: list_open_alert_issues -> returns empty list []
    list_result = MagicMock()
    list_result.returncode = 0
    list_result.stdout = "[]"

    # Second call: issue create -> returns success
    create_result = MagicMock()
    create_result.returncode = 0
    create_result.stdout = "https://github.com/soul991/OPI/issues/123"

    mock_gh.side_effect = [list_result, create_result]

    ret = handle_failure(
        repo="soul991/OPI",
        workflow_name="daily.yml",
        run_id="999888777",
        failed_step="Daily Forward Test",
        reason="SKIPPED_BLOCKED_SOURCE: BSE feed unreachable",
    )

    assert ret == 0
    assert mock_gh.call_count == 2
    create_call_args = mock_gh.call_args_list[1][0][0]
    assert create_call_args[0] == "issue"
    assert create_call_args[1] == "create"
    assert "--title" in create_call_args
    idx = create_call_args.index("--title")
    assert "Daily run failed: 999888777" in create_call_args[idx + 1]


@patch("scripts.manage_alerts.run_gh_command")
def test_handle_failure_deduplicates_by_commenting(mock_gh):
    """When an issue for the failure streak is already open, it must comment, not open another issue."""
    # First call: list_open_alert_issues -> returns 1 existing issue
    list_result = MagicMock()
    list_result.returncode = 0
    list_result.stdout = json.dumps([
        {"number": 42, "title": "Daily run failed: 111222333", "body": "Initial failure"}
    ])

    # Second call: issue comment -> returns success
    comment_result = MagicMock()
    comment_result.returncode = 0
    comment_result.stdout = "https://github.com/soul991/OPI/issues/42#issuecomment-1"

    mock_gh.side_effect = [list_result, comment_result]

    ret = handle_failure(
        repo="soul991/OPI",
        workflow_name="daily.yml",
        run_id="444555666",
        failed_step="Repository Verification",
        reason="AssertionError in verify_all.py",
    )

    assert ret == 0
    assert mock_gh.call_count == 2
    comment_call_args = mock_gh.call_args_list[1][0][0]
    assert comment_call_args[0] == "issue"
    assert comment_call_args[1] == "comment"
    assert "42" in comment_call_args
    assert "--body" in comment_call_args
    idx = comment_call_args.index("--body")
    assert "Failure Streak Continues: Run [444555666]" in comment_call_args[idx + 1]


@patch("scripts.manage_alerts.run_gh_command")
def test_handle_success_closes_open_alert_issues(mock_gh):
    """When a scheduled run succeeds, any open alert issues for that workflow must be closed."""
    # First call: list_open_alert_issues -> returns 1 open issue
    list_result = MagicMock()
    list_result.returncode = 0
    list_result.stdout = json.dumps([
        {"number": 42, "title": "Daily run failed: 111222333", "body": "Failure body"}
    ])

    # Second call: issue close -> returns success
    close_result = MagicMock()
    close_result.returncode = 0
    close_result.stdout = "Closed #42"

    mock_gh.side_effect = [list_result, close_result]

    ret = handle_success(
        repo="soul991/OPI",
        workflow_name="daily.yml",
        run_id="777888999",
    )

    assert ret == 0
    assert mock_gh.call_count == 2
    close_call_args = mock_gh.call_args_list[1][0][0]
    assert close_call_args[0] == "issue"
    assert close_call_args[1] == "close"
    assert "42" in close_call_args
    assert "--reason" in close_call_args
    assert "completed" in close_call_args


@patch("scripts.manage_alerts.run_gh_command")
def test_daily_alert_includes_failed_step_name_and_trace(mock_gh, tmp_path):
    """D-091: Daily failure alerts name the failed step and include the tail of its output from reason file."""
    list_result = MagicMock()
    list_result.returncode = 0
    list_result.stdout = "[]"

    create_result = MagicMock()
    create_result.returncode = 0
    create_result.stdout = "https://github.com/soul991/OPI/issues/130"

    mock_gh.side_effect = [list_result, create_result]

    reason_file = tmp_path / "failed_step_reason.txt"
    trace_lines = [f"Traceback line {i}: error in processing" for i in range(1, 41)]
    reason_file.write_text("\n".join(trace_lines), encoding="utf-8")

    from scripts.manage_alerts import main
    with patch("sys.argv", [
        "manage_alerts.py",
        "--on-failure",
        "--workflow-name", "daily.yml",
        "--run-id", "555666777",
        "--failed-step", "Run Test Suite",
        "--reason-file", str(reason_file)
    ]):
        ret = main()

    assert ret == 0
    assert mock_gh.call_count == 2
    create_call_args = mock_gh.call_args_list[1][0][0]
    assert "--body" in create_call_args
    body_idx = create_call_args.index("--body")
    issue_body = create_call_args[body_idx + 1]

    assert "- **Failed Step / Component**: `Run Test Suite`" in issue_body
    assert "Traceback line 40" in issue_body

    daily_wf = ROOT_DIR / ".github" / "workflows" / "daily.yml"
    assert daily_wf.exists()
    wf_text = daily_wf.read_text(encoding="utf-8")
    assert "id: run_tests" in wf_text
    assert "id: run_daily" in wf_text
    assert "id: verify_all" in wf_text
    assert "--failed-step" in wf_text
    assert "--reason-file" in wf_text


@patch("scripts.manage_alerts.run_gh_command")
def test_watchdog_alert_names_failing_check_from_reason_file(mock_gh, tmp_path):
    """Phase 19 Workstream D (D-091): Watchdog alert names specific failing check (e.g. check (d) missing outcomes)."""
    list_result = MagicMock()
    list_result.returncode = 0
    list_result.stdout = "[]"

    create_result = MagicMock()
    create_result.returncode = 0
    create_result.stdout = "https://github.com/soul991/OPI/issues/135"

    mock_gh.side_effect = [list_result, create_result]

    watchdog_output = tmp_path / "watchdog_output.txt"
    output_content = (
        "==============================================================================\n"
        "  OPI AUTOMATED WATCHDOG AUDIT\n"
        "==============================================================================\n\n"
        "Check (a) [Scheduled Run Freshness]: PASS\n\n"
        "Check (b) [Dashboard Freshness]: PASS\n\n"
        "Check (c) [OpenRouter Free Models]: PASS\n\n"
        "Check (d) [Missing Listing Outcomes]: FAIL\n"
        "  Overdue listing outcome(s) missing (> 2 days since listing):\n"
        "    - BLS Polymers (listed 2026-11-03, 4 days ago): PENDING_REVIEW: Tier 2 sources diverge beyond 1.0% tolerance: yfinance=248.0 vs second_source=244.1 (diff=1.57%)\n\n"
        "FAILED_CHECK: check (d) missing outcomes\n"
        "SUMMARY: Watchdog FAILED with 1 issue(s):\n"
        "  - Missing Listing Outcomes:\n"
        "  Overdue listing outcome(s) missing (> 2 days since listing):\n"
        "    - BLS Polymers (listed 2026-11-03, 4 days ago): PENDING_REVIEW: Tier 2 sources diverge beyond 1.0% tolerance: yfinance=248.0 vs second_source=244.1 (diff=1.57%)\n"
    )
    watchdog_output.write_text(output_content, encoding="utf-8")

    from scripts.manage_alerts import main
    # Scenario: invoked without explicit failed-step or with generic Execution
    with patch("sys.argv", [
        "manage_alerts.py",
        "--on-failure",
        "--workflow-name", "watchdog.yml",
        "--run-id", "42259466958",
        "--reason-file", str(watchdog_output),
    ]):
        ret = main()

    assert ret == 0
    assert mock_gh.call_count == 2
    create_call_args = mock_gh.call_args_list[1][0][0]
    assert "--body" in create_call_args
    body_idx = create_call_args.index("--body")
    issue_body = create_call_args[body_idx + 1]

    # Must name specific check, not generic Execution
    assert "- **Failed Step / Component**: `check (d) missing outcomes`" in issue_body
    # Must name company, days overdue, and divergence reason
    assert "BLS Polymers" in issue_body
    assert "4 days ago" in issue_body
    assert "diverge beyond 1.0%" in issue_body



def test_missing_forecast_issue_survives_local_ledger_loss(monkeypatch):
    import json
    from scripts import manage_alerts

    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_REPOSITORY", "soul991/OPI")
    title = "Missing closing forecast: Example (2026-12-11)"
    created = []
    def github(args):
        if args[0] == "api":
            assert "--paginate" in args and "state=all" in args[2]
            assert "--slurp" in args
            items = [dict(title=t, number=7, state="open", created_at="2026-12-09T00:00:00Z",
                          body="Example closed on 2026-12-08 with no scoreable FORWARD forecast recorded.")
                     for t in created]
            return subprocess.CompletedProcess(args, 0, stdout=json.dumps([items]))
        assert args[:2] == ["issue", "create"]
        created.append(args[args.index("--title") + 1])
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(manage_alerts, "run_gh_command", github)
    for _ in range(2):
        assert manage_alerts.report_unscored_closing("Example", "2026-12-08", "2026-12-11")
    assert created == [title]


@pytest.mark.parametrize("comments,expected", [
    ([], True),
    ([{"body": "Investigating. Preview ran fine."}], True),
    ([{"body": "### Failure Streak Continues: Run 5"}], False),
    ([{"body": "Workflow notify.yml failed at stage preview."}], False),
    ([{"body": "- **Failed Step / Component**: `Alert Runner (preview)`"}], False),
    ([{"body": "- **Failed Step / Component**: `Alert Runner (listing)`"}], True),
    ([{}], False),
    ([{"body": None}], False),
    (None, False),
    ("", False),
])
def test_notify_history_must_be_complete_and_unambiguous(comments, expected):
    from scripts.manage_alerts import _matches_notify_stage

    legacy = dict(title="Notify run failed: 48939172293",
                  body="- **Failed Step / Component**: `Alert Runner (listing)`")
    assert not _matches_notify_stage(legacy, "listing")
    for title in (legacy["title"], "Notify run failed: [listing] 42"):
        issue = dict(legacy, title=title, comments=comments)
        assert _matches_notify_stage(issue, "listing") is expected
        assert not _matches_notify_stage(issue, "preview")


@pytest.mark.parametrize("metadata,pages", [
    ({}, None),
    ({"comments": None}, None),
    ({"comments": 2}, [[{"body": "Investigating."}]]),
    ({"comments": 1}, None),
    ({"comments": 1}, []),
    ({"comments": 1}, [[{}]]),
    ({"comments": 1}, [[{"body": ""}]]),
])
@pytest.mark.parametrize("handler", [handle_failure, handle_success])
def test_notify_history_lookup_failure_never_mutates(handler, metadata, pages, monkeypatch):
    legacy = dict(number=71, title="Notify run failed: 48939172293",
                  body="- **Failed Step / Component**: `Alert Runner (listing)`", **metadata)

    def github(args):
        assert args[:3] == ["api", "--paginate", "--slurp"]
        if "/comments?" in args[-1]:
            return subprocess.CompletedProcess(args, int(pages is None), json.dumps(pages))
        return subprocess.CompletedProcess(args, 0, json.dumps([[legacy]]))

    monkeypatch.setattr("scripts.manage_alerts.run_gh_command", github)
    assert handler("owner/repo", "notify.yml", "42", stage="listing") == 1
