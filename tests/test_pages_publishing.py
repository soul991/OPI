"""GitHub Pages deployment/packaging regression checks for Watchdog #60."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import subprocess

from test_ci import _load_workflow_yaml


ROOT = Path(__file__).resolve().parents[1]


def test_daily_packages_committed_dashboard_and_retains_public_landing(tmp_path):
    daily = ROOT / ".github/workflows/daily.yml"
    data = _load_workflow_yaml(daily)
    jobs = data["jobs"]
    generation = jobs["run-forward-test"]
    assert data["permissions"] in ({}, "{}")
    assert "pages" not in generation["permissions"]
    steps = generation["steps"]
    locations = {step.get("id"): i for i, step in enumerate(steps)}
    required = [
        "run_daily", "commit_and_push", "stage_pages", "upload_pages",
        "check_overdue_outcomes_and_coverage",
    ]
    assert [locations[n] for n in required] == sorted(locations[n] for n in required)
    assert all("checkout@" not in step.get("uses", "")
               for step in steps[locations["run_daily"] + 1:locations["upload_pages"]])
    assert "/pages/builds" not in daily.read_text()
    assert all("refs/heads/main" in steps[locations[n]]["if"] for n in required[1:-1])
    shared_action = "./.github/actions/prepare-pages"
    assert steps[locations["stage_pages"]]["uses"] == shared_action
    ci = _load_workflow_yaml(ROOT / ".github/workflows/ci.yml")
    smoke = [step for step in ci["jobs"]["verify"]["steps"] if step.get("uses") == shared_action]
    assert len(smoke) == 1 and smoke[0]["if"] == "github.event_name == 'pull_request'"
    ci_text = (ROOT / ".github/workflows/ci.yml").read_text()
    assert "actions/upload-pages-artifact@" not in ci_text and "actions/deploy-pages@" not in ci_text
    composite = _load_workflow_yaml(ROOT / ".github/actions/prepare-pages/action.yml")
    action_steps = {step["id"]: step for step in composite["runs"]["steps"]}
    site = action_steps["build_pages_docs"]
    assert site["with"]["source"] == ".opi-pages-source"
    assert site["with"]["destination"] == ".opi-pages-build"
    assert site["with"]["build_revision"] == "${{ steps.stage_pages_docs.outputs.revision }}"
    assert site["uses"].startswith("actions/jekyll-build-pages@")
    upload = steps[locations["upload_pages"]]
    assert upload["uses"].startswith("actions/upload-pages-artifact@")
    assert upload["with"]["path"] == site["with"]["destination"]

    docs = {
        "README.md": "Root readme",
        "docs/RUNBOOK.md": "Runbook",
        "docs/evaluation_policy.md": "Policy",
        "catalyst/ENV_SETUP.md": "Environment",
        "predictions/accuracy_summary.md": "Summary",
        "predictions/pre_listing_predictions.md": "Predictions",
        "predictions/accuracy_tracker.csv": "Tracker",
        "model/not-for-site.joblib": "Private staging boundary check",
    }
    for relative_path, value in docs.items():
        path = tmp_path / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)
    dashboard = tmp_path / "dashboard/index.html"
    dashboard.parent.mkdir()
    dashboard.write_bytes(b"old checkout")
    subprocess.run(["git", "init", "-q"], check=True, cwd=tmp_path)
    env = dict(os.environ, GIT_AUTHOR_NAME="OPI", GIT_AUTHOR_EMAIL="test@localhost",
               GIT_COMMITTER_NAME="OPI", GIT_COMMITTER_EMAIL="test@localhost")
    subprocess.run(["git", "add", "--all"], check=True, cwd=tmp_path)
    subprocess.run(["git", "commit", "-qm", "old"], check=True, cwd=tmp_path, env=env)
    dashboard.write_bytes(b"regenerated dashboard")
    subprocess.run(["git", "commit", "-qam", "new"], check=True, cwd=tmp_path, env=env)
    dashboard.write_bytes(b"uncommitted bytes are not released")

    def run_step(step, **more):
        result = subprocess.run(["bash", "-euc", action_steps[step]["run"]], cwd=tmp_path,
                                env=dict(env, **more), capture_output=True, text=True)
        assert result.returncode == 0, result.stderr

    run_step("stage_pages_docs", GITHUB_OUTPUT=str(tmp_path / "revision"))
    source = tmp_path / ".opi-pages-source"
    assert (source / "README.md").read_text() == docs["README.md"]
    assert (source / "catalyst/ENV_SETUP.md").is_file()
    assert not (source / "model/not-for-site.joblib").exists()
    build = tmp_path / ".opi-pages-build"
    for route in ("index.html", "docs/RUNBOOK.html", "docs/evaluation_policy.html",
                  "predictions/accuracy_summary.html"):
        path = build / route
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("simulated Jekyll output")
    output = tmp_path / "output"
    run_step("stage_pages", GITHUB_OUTPUT=str(output))
    assert (build / "dashboard/index.html").read_bytes() == b"regenerated dashboard"
    assert output.read_text() == "dashboard_sha256=" + hashlib.sha256(b"regenerated dashboard").hexdigest() + "\n"
    assert (build / "index.html").read_text() == "simulated Jekyll output"

    deploy = jobs["deploy-pages"]
    assert deploy["needs"] == "run-forward-test"
    assert deploy["environment"]["name"] == "github-pages"
    assert deploy["permissions"] == {"pages": "write", "id-token": "write"}
    assert "!cancelled()" in deploy["if"] and "pages_artifact_id" in deploy["if"]
    assert "success()" not in deploy["if"]


def test_pages_release_verifier_rejects_different_bytes(tmp_path, monkeypatch):
    steps = _load_workflow_yaml(ROOT / ".github/workflows/daily.yml")["jobs"]["deploy-pages"]["steps"]
    for binary, body in {
        "curl": "#!/bin/sh\nprintf 'candidate'\n",
        "sleep": "#!/bin/sh\nexit 0\n",
    }.items():
        script = tmp_path / binary
        script.write_text(body)
        script.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
    exp = lambda data: hashlib.sha256(data).hexdigest()
    for expected, status in ((exp(b"candidate"), 0), (exp(b"old render"), 1)):
        env = dict(os.environ, EXPECTED_DASHBOARD_SHA=expected)
        run = subprocess.run(["bash", "-euc", steps[1]["run"]], cwd=tmp_path,
                             env=env, capture_output=True, text=True)
        assert run.returncode == status, run.stdout + run.stderr
