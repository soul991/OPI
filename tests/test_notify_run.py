"""
Unit tests for opi.notify_run (WS-F: Unified notification runner entrypoint).
"""

import subprocess
import sys
from unittest.mock import patch
import pytest

from opi.notify_run import main


def test_notify_run_cli_help():
    res = subprocess.run(
        [sys.executable, "-m", "opi.notify_run", "--help"],
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0
    assert "OPI Stage Notification Dispatcher" in res.stdout
    assert "--stage" in res.stdout


@patch("opi.notify_run.run_announce_stage", return_value=[])
def test_notify_run_announce(mock_announce):
    code = main(["--stage", "announce", "--dry-run"])
    assert code == 0
    mock_announce.assert_called_once_with(dry_run=True)


@patch("opi.notify_run.run_preview_stage", return_value=[])
def test_notify_run_preview(mock_preview):
    code = main(["--stage", "preview", "--dry-run"])
    assert code == 0
    mock_preview.assert_called_once_with(dry_run=True)


@patch("opi.notify_run.run_listing_stage", return_value=[])
def test_notify_run_listing(mock_listing):
    code = main(["--stage", "listing", "--dry-run"])
    assert code == 0
    mock_listing.assert_called_once_with(dry_run=True)


def test_notify_run_invalid_stage():
    with pytest.raises(SystemExit):
        main(["--stage", "invalid_stage"])


def test_notify_workflow_concurrency_and_alerting():
    """D-120: Verify .github/workflows/notify.yml has shared concurrency and failure alerting."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    workflow_path = root / ".github" / "workflows" / "notify.yml"
    assert workflow_path.exists(), "notify.yml workflow must exist"

    text = workflow_path.read_text(encoding="utf-8")
    assert "concurrency:" in text
    assert "group: opi-predictions-writer" in text
    assert "cancel-in-progress: false" in text
    failure_step = text.split("name: Alert on Failure", 1)[1]
    assert "if: failure() && github.ref == 'refs/heads/main' && !inputs.preflight_only && !inputs.dry_run" in failure_step
    assert "manage_alerts.py --on-failure" in text
    assert "python -m opi.notify --message" not in text


@pytest.mark.parametrize("missing", ["TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"])
def test_missing_master_setting_fails_before_stage_can_claim(monkeypatch, missing):
    monkeypatch.delenv("OPI_TELEGRAM_ROUTING", raising=False)
    for setting in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        monkeypatch.setenv(setting, "offline-placeholder")
    monkeypatch.delenv(missing)
    with patch("opi.notify_run.run_announce_stage", return_value=[]) as stage:
        assert main(["--stage", "announce"]) == 1
        stage.assert_not_called()
        monkeypatch.setenv(missing, "offline-restored")
        assert main(["--stage", "announce"]) == 0
        stage.assert_called_once_with(dry_run=False)
