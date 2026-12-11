import json
import subprocess
import textwrap
from pathlib import Path

import pytest

WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/catalyst-incident-email.yml"


@pytest.fixture
def event():
    return {"action": "opened", "repository": {"full_name": "soul991/OPI"}, "issue": {
        "state": "open", "number": 123, "user": {"login": "soul991"},
        "title": "Catalyst dispatch failed: preview 2026-12-11 AM IST",
        "body": "The preview dispatch failed after retries (HTTP 403). Inspect the Catalyst job log.",
    }}


def run_step(event, tmp_path, monkeypatch):
    path = tmp_path / "payload.json"
    path.write_text(json.dumps(event))
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(path))
    workflow = WORKFLOW.read_text()
    assert "types: [opened]" in workflow and "shell: python" in workflow
    exec(textwrap.dedent(workflow.split("        run: |\n")[1]), {})


@pytest.mark.parametrize("field,value", [
    ("action", "closed"), ("action", "reopened"), ("repository", {"full_name": "someone/OPI"}),
    ("user", {"login": "someone"}), ("title", "IPO result"), ("title", "Catalyst dispatch failed: preview 2026-02-31 AM IST"),
    ("body", "The listing dispatch failed after retries (HTTP 403). Inspect the Catalyst job log."),
    ("body", "$(echo invalid)"), ("state", "closed"),
])
def test_unmatched_events_skip_api(event, field, value, tmp_path, monkeypatch):
    (event if field in event else event["issue"])[field] = value
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **kw: pytest.fail("unexpected GitHub call"))
    run_step(event, tmp_path, monkeypatch)


def test_rerun_checks_all_pages_and_live_state(event, tmp_path, monkeypatch):
    comments = []
    issue = dict(event["issue"])
    path = "repos/soul991/OPI/issues/123"
    def api(args, text):
        assert args[:2] == ["gh", "api"]
        if args[2:] == [path]:
            return json.dumps(issue)
        if args[2:] == ["--paginate", "--slurp", path + "/comments?per_page=100"]:
            return json.dumps([[], comments])
        assert args[2:-1] == ["--method", "POST", path + "/comments", "-f"]
        assert args[-1].startswith("body=Catalyst could not dispatch")
        comments.append({"user": {"login": "github-actions[bot]"}, "body": args[-1].removeprefix("body=")})
        return "{}"
    monkeypatch.setattr(subprocess, "check_output", api)
    issue["state"] = "closed"
    run_step(event, tmp_path, monkeypatch)
    assert comments == []
    issue["state"] = "open"
    for _ in range(2):
        run_step(event, tmp_path, monkeypatch)
    assert len(comments) == 1
