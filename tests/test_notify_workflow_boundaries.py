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


def test_notify_issue_steps_only_mutate_matching_streaks(tmp_path):
    """Execute both workflow shell steps and the real argparse handlers against a fake gh."""
    import json
    import sys

    steps = _load_workflow_yaml(WORKFLOW)["jobs"]["run-notify"]["steps"]
    fake = tmp_path / "gh"
    fake.write_text(r"""#!/bin/sh
if [ "$1" = api ]; then
  [ "$2" = --paginate ] && [ "$3" = --slurp ] || exit 2
  case "$4" in
    */issues\?state=open*) cat "$ISSUES" ;;
    */issues/*/comments\?*) cat "$ISSUES.$(echo "$4" | cut -d/ -f5)" ;;
    *) exit 2 ;;
  esac
else
  printf '%s\n' "$@" >> "$ACTIONS"
fi
""")
    fake.chmod(0o755)
    issues = tmp_path / "issues"
    actions = tmp_path / "actions"
    legacy = dict(number=71, title="Notify run failed: 48939172293",
                  body="- **Failed Step / Component**: `Alert Runner (listing)`")
    open_issues = [dict(legacy, number=1, body="unknown stage"),
                   dict(legacy, number=2, comments=[{"body": legacy["body"].replace("listing", "preview")}]),
                   dict(legacy, number=3, body=legacy["body"] + "\nWorkflow notify.yml failed at stage announce."),
                   dict(legacy, number=4, title="Notify run failed: [preview] 123"),
                   dict(legacy, comments=[{"body": "Investigating."}, {"body": legacy["body"]}])]

    def run(outcome, stage):
        rows = []
        for issue in open_issues:
            comments = issue.get("comments", [])
            rows.append(dict(issue, comments=len(comments)))
            # Split both issues and comments across fake REST pages.
            (tmp_path / f"issues.{issue['number']}").write_text(json.dumps([[c] for c in comments]))
        issues.write_text(json.dumps([rows[:1], rows[1:]]))
        actions.write_text("")
        step = next(s for s in steps if f"--on-{outcome}" in s.get("run", ""))
        assert step["env"]["OPI_STAGE"] == "${{ inputs.stage }}"
        script = step["run"].replace("${{ github.run_id }}", "42").replace("${{ github.repository }}", "o/r")
        env = dict(OPI_STAGE=stage, ISSUES=str(issues), ACTIONS=str(actions),
                   PATH=os.pathsep.join([str(tmp_path), str(Path(sys.executable).parent), "/usr/bin", "/bin"]))
        result = subprocess.run(["bash", "-euc", script], cwd=WORKFLOW.parents[2],
                                env=env, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        return actions.read_text().splitlines()

    assert not run("success", "preview")
    assert not run("success", "announce")
    assert run("failure", "listing")[:3] == ["issue", "comment", "71"]
    assert run("success", "listing")[:3] == ["issue", "close", "71"]
    created = run("failure", "preview")
    assert created[:2] == ["issue", "create"]
    title = created[created.index("--title") + 1]
    assert title == "Notify run failed: [preview] 42"
    open_issues.append(dict(number=99, title=title, body="\n".join(created[created.index("--body") + 1:])))
    assert run("failure", "preview")[:3] == ["issue", "comment", "99"]
    assert run("success", "preview")[:3] == ["issue", "close", "99"]


def test_notify_alerts_without_stage_stop_before_github(monkeypatch):
    from scripts import manage_alerts

    monkeypatch.setattr(manage_alerts, "run_gh_command", lambda *args: pytest.fail("unexpected gh"))
    for handler in (manage_alerts.handle_success, manage_alerts.handle_failure):
        assert handler("owner/repo", "notify.yml", "42") == 1
