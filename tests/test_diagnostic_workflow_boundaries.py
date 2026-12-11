"""Exercise main-only mutation guards with a fake CLI and the real workflow scripts."""

import os
from pathlib import Path
import re
import subprocess

import pytest

from test_ci import _load_workflow_yaml, _workflow_on_block


WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"
MAIN = "refs/heads/main"
NON_MAIN = ("refs/heads/review/ops", "refs/heads/MAIN", "refs/tags/main", "")
SCOPES = (
    ("canary.yml", "test-unpinned-dependencies", "Run Test Suite against Latest Dependencies"),
    ("watchdog.yml", "run-watchdog", "Execute Watchdog Health Check"),
    ("monthly_retrain.yml", "monthly-shadow-audit", "Run Governed Row Promotion Dry-Run Audit"),
)
PROMOTION_GATE = "github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main'"


def _run_shell(tmp_path, script, ref):
    marker = tmp_path / "calls"
    fake = tmp_path / "python"
    fake.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$OPI_CALL_LOG"\n')
    fake.chmod(0o755)
    # GitHub expands execution metadata first. Use controlled fixture values,
    # not repository credentials or a runner with access to GitHub.
    data = {"github.run_id": "42", "github.repository": "soul991/OPI"}
    script = re.sub(r"\$\{\{\s*(.*?)\s*\}\}", lambda m: data[m[1]], script)
    env = dict(os.environ, OPI_CALL_LOG=str(marker), PATH=str(tmp_path) + os.pathsep + os.environ["PATH"])
    if ref:
        env["GITHUB_REF"] = ref
    else:
        env.pop("GITHUB_REF", None)
    result = subprocess.run(["bash", "-euc", script], cwd=tmp_path, env=env, capture_output=True, text=True)
    return result, marker.read_text().splitlines() if marker.exists() else []


@pytest.mark.parametrize("workflow,job_name,check_name", SCOPES)
@pytest.mark.parametrize("ref", (MAIN, *NON_MAIN))
@pytest.mark.parametrize("outcome", ("failure", "success"))
def test_only_exact_main_can_open_or_close_issues(tmp_path, workflow, job_name, check_name, ref, outcome):
    data = _load_workflow_yaml(WORKFLOWS / workflow)
    job = data["jobs"][job_name]
    # Branch runs still run their substantive checks. The restriction is only
    # on issue-writing steps, not on the workflow or health-check job.
    assert "workflow_dispatch" in _workflow_on_block(data, workflow)
    assert not job.get("if")
    assert not next(step for step in job["steps"] if step["name"] == check_name).get("if")
    steps = [step for step in job["steps"] if "scripts/manage_alerts.py" in step.get("run", "")]
    assert len(steps) == 2
    writer = next(step for step in steps if f"--on-{outcome}" in step["run"])
    assert writer["if"] == f"github.ref == 'refs/heads/main' && {outcome}()"
    result, calls = _run_shell(tmp_path, writer["run"], ref)
    assert result.returncode == 0, result.stderr
    if ref == MAIN:
        assert len(calls) == 1
        assert calls[0].startswith(f"scripts/manage_alerts.py --on-{outcome} ")
        assert f"--workflow-name {workflow}" in calls[0]
    else:
        assert not calls


@pytest.mark.parametrize("ref", (MAIN, *NON_MAIN))
def test_watchdog_branch_diagnostics_do_not_commit_keeping_health_checks(tmp_path, ref):
    data = _load_workflow_yaml(WORKFLOWS / "watchdog.yml")
    job = data["jobs"]["run-watchdog"]
    check = next(step for step in job["steps"] if step["name"] == "Execute Watchdog Health Check")
    result, calls = _run_shell(tmp_path, check["run"], ref)
    assert result.returncode == 0, result.stderr
    command = "scripts/watchdog.py" if ref == MAIN else "scripts/watchdog.py --dry-run"
    assert calls == [command]


@pytest.mark.parametrize("ref", (MAIN, *NON_MAIN))
def test_protected_legacy_promotion_asserts_exact_main_before_checkout(tmp_path, ref):
    data = _load_workflow_yaml(WORKFLOWS / "monthly_retrain.yml")
    promo = data["jobs"]["model-promotion"]
    assert promo["if"] == PROMOTION_GATE
    assert promo["environment"] == "model-promotion"
    assert promo["needs"] == "monthly-shadow-audit"
    assert promo["steps"][0]["name"] == "Require exact main ref for promotion"
    result, calls = _run_shell(tmp_path, promo["steps"][0]["run"], ref)
    assert not calls
    assert (result.returncode == 0) == (ref == MAIN)
