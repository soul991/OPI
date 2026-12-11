"""Regression checks for live, dry-run and preflight Actions boundaries."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from test_ci import _load_workflow_yaml


WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/notify.yml"


@pytest.mark.parametrize(
    "ref,mode,expected",
    [
        ("refs/heads/main", "live", "-m opi.notify_run --stage preview"),
        ("refs/heads/review/changes", "live", None),
        ("refs/tags/release", "live", None),
        ("refs/heads/main", "dry", "-m opi.notify_run --stage preview --dry-run"),
        ("refs/heads/review/changes", "dry", "-m opi.notify_run --stage preview --dry-run"),
        ("refs/heads/review/changes", "preflight", "-m opi.notify_run --preflight"),
    ],
)
def test_runner_step_isolation(tmp_path, ref, mode, expected):
    job = _load_workflow_yaml(WORKFLOW)["jobs"]["run-notify"]
    assert job["if"] == "github.ref == 'refs/heads/main' || inputs.preflight_only || inputs.dry_run"
    stage = next(step for step in job["steps"] if step.get("id") == "run_notify_stage")
    output = tmp_path / "calls"
    fake = tmp_path / "python"
    fake.write_text('#!/bin/sh\nprintf "%s\\n" "$*" > "$OPI_CALL_LOG"\n')
    fake.chmod(0o755)
    env = dict(os.environ, OPI_STAGE="preview", GITHUB_REF=ref, OPI_CALL_LOG=str(output),
               OPI_DRY_RUN=str(mode == "dry").lower(),
               OPI_PREFLIGHT_ONLY=str(mode == "preflight").lower(),
               PATH=str(tmp_path) + os.pathsep + os.environ["PATH"])
    result = subprocess.run(["bash", "-euc", stage["run"]], cwd=tmp_path,
                            env=env, capture_output=True, text=True)
    if expected is None:
        assert result.returncode != 0
        assert not output.exists()
    else:
        assert result.returncode == 0, result.stderr
        assert output.read_text().strip() == expected


def test_only_main_live_delivery_can_change_state_or_issues():
    steps = _load_workflow_yaml(WORKFLOW)["jobs"]["run-notify"]["steps"]
    writes = [
        step for step in steps if step.get("id") == "commit_push"
        or "scripts/manage_alerts.py" in step.get("run", "")
    ]
    assert len(writes) == 3
    required = "github.ref == 'refs/heads/main' && !inputs.preflight_only && !inputs.dry_run"
    for step in writes:
        assert required in step["if"]
        assert "${{ github.event.inputs.stage }}" not in step["run"]
