"""Regression tests for CI model availability and fresh-clone reproducibility (D-015)."""

import hashlib
import json
import os
import re
import sys
import subprocess
from pathlib import Path
from typing import Any
import pytest

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from opi.score import load_champion_model


def test_model_available_on_fresh_clone():
    """D-015: Champion model binary must be available on a clean clone and match registry hash."""
    reg_path = ROOT_DIR / "model" / "registry.json"
    assert reg_path.exists(), "model/registry.json must exist"

    with open(reg_path, "r", encoding="utf-8") as f:
        meta = json.load(f)

    champ_key = meta.get("active_champion", "v4.0.0-champion")
    champ_meta = meta.get("models", {}).get(champ_key, {})
    art_path = ROOT_DIR / champ_meta.get("artifact_path", "model/ipo_model_phase4.joblib")

    assert art_path.exists(), f"Model artifact must exist at {art_path}"
    assert art_path.stat().st_size > 100_000, "Model binary must be non-trivial (>100KB)"

    expected_hash = champ_meta.get("sha256")
    if expected_hash:
        hasher = hashlib.sha256()
        with open(art_path, "rb") as f:
            while chunk := f.read(65536):
                hasher.update(chunk)
        actual_hash = hasher.hexdigest()
        assert actual_hash.lower() == expected_hash.lower(), (
            f"Model SHA256 mismatch: {actual_hash} vs registry {expected_hash}"
        )

    # Verify model artifact loads successfully
    artifact, version, hw = load_champion_model()
    assert version == champ_key
    assert "reg" in artifact
    assert "cal_clf" in artifact
    assert hw > 0


def test_model_not_ignored_by_git():
    """D-015: Model binaries in model/ must not be ignored by git."""
    model_file = ROOT_DIR / "model" / "ipo_model_phase4.joblib"
    r = subprocess.run(
        ["git", "check-ignore", str(model_file)],
        cwd=ROOT_DIR,
        capture_output=True,
        text=True
    )
    # Return code 1 means NOT ignored (which is what we want)
    assert r.returncode == 1, f"Model file {model_file} is still ignored by git!"


def test_github_actions_evidence_recorded():
    """D-020: The daily GitHub workflow execution must be recorded with run URL and success status."""
    evidence_path = ROOT_DIR / "phases" / "Phase 9" / "actions_run_evidence.md"
    assert evidence_path.exists(), "actions_run_evidence.md must exist"
    content = evidence_path.read_text(encoding="utf-8")
    assert "https://github.com/soul991/OPI/actions/runs/" in content
    assert "SUCCESS" in content


def test_daily_workflow_is_active():
    """D-037: The daily GitHub Actions workflow daily.yml must exist, be scheduled, and be verified active via gh CLI when available."""
    daily_path = ROOT_DIR / ".github" / "workflows" / "daily.yml"
    assert daily_path.exists(), ".github/workflows/daily.yml must exist"
    content = daily_path.read_text(encoding="utf-8")
    assert "schedule:" in content, "daily.yml must configure a scheduled trigger"
    assert "cron:" in content, "daily.yml must have a cron schedule"
    assert "scripts/verify_all.py" in content or "pytest" in content, "daily.yml must execute verification"

    import shutil
    import warnings
    gh_bin = shutil.which("gh")
    if gh_bin:
        try:
            r = subprocess.run([gh_bin, "workflow", "list"], capture_output=True, text=True, timeout=10, cwd=ROOT_DIR)
            if r.returncode == 0:
                lines = [line.lower() for line in r.stdout.splitlines()]
                daily_active = any("active" in line and ("daily" in line or "386343442" in line) for line in lines)
                assert daily_active, f"Daily workflow must be active in GitHub Actions according to 'gh workflow list':\n{r.stdout}"
            else:
                warnings.warn(f"GitHub CLI ('gh') is installed but returned code {r.returncode} ({r.stderr.strip()}); falling back to local file verification.")
        except Exception as e:
            warnings.warn(f"GitHub CLI execution failed ({e}); falling back to local file verification.")
    else:
        warnings.warn("GitHub CLI ('gh') is not installed; verified local workflow configuration only.")


def test_actions_failures_recorded():
    """D-042: Actions runs #9 and #10 failures must be recorded with root cause and resolution."""
    failures_file = ROOT_DIR / "phases" / "Phase 11" / "actions_failures.md"
    assert failures_file.exists(), "phases/Phase 11/actions_failures.md must exist"
    content = failures_file.read_text(encoding="utf-8")
    assert "39248257712" in content
    assert "39312521616" in content
    assert "AssertionError: Hyundai row must be INVALID, got FORWARD" in content
    assert "test_r6_prediction_log_status_and_filtering" in content


def test_dashboard_publishing_status_documented():
    """D-043: Dashboard publishing status must be verified and documented."""
    doc_file = ROOT_DIR / "phases" / "Phase 11" / "actions_failures.md"
    assert doc_file.exists(), "phases/Phase 11/actions_failures.md must exist"
    content = doc_file.read_text(encoding="utf-8")
    assert "GitHub Pages" in content
    assert "404" in content or "not enabled" in content


def test_schedule_lag_recorded():
    """D-051: Schedule lag of last 10 scheduled runs must be analyzed and recorded."""
    lag_file = ROOT_DIR / "phases" / "Phase 12" / "actions_schedule_lag.md"
    assert lag_file.exists(), "phases/Phase 12/actions_schedule_lag.md must exist"
    content = lag_file.read_text(encoding="utf-8")
    assert "cron: '0 6,14 * * *'" in content
    assert "Last 10 Scheduled Runs" in content
    assert "Mean Schedule Delay" in content
    assert "40084848056" in content

def test_pages_published_and_guarded():
    """D-050: GitHub Pages publishing verified with HTTP 200 check, freshness guard, and README link."""
    verify_script = ROOT_DIR / "scripts" / "verify_pages.py"
    assert verify_script.exists(), "scripts/verify_pages.py must exist"

    check_file = ROOT_DIR / "phases" / "Phase 12" / "pages_check.txt"
    assert check_file.exists(), "phases/Phase 12/pages_check.txt must exist"
    content = check_file.read_text(encoding="utf-8")
    assert "HTTP Status Code: 200" in content, "pages_check.txt must record HTTP 200"
    assert "https://soul991.github.io/OPI/dashboard/" in content
    assert "Verdict: PASS" in content

    readme_file = ROOT_DIR / "README.md"
    assert "https://soul991.github.io/OPI/dashboard/" in readme_file.read_text(encoding="utf-8")



def test_requirements_lock_and_ci_pinning():
    """D-059: Pinned requirements.lock exists and workflows install from it with --require-hashes."""
    lock_file = ROOT_DIR / "requirements.lock"
    assert lock_file.exists(), "requirements.lock must exist"
    lock_text = lock_file.read_text(encoding="utf-8")
    for pkg in ("pandas==", "numpy==", "scikit-learn==", "joblib==", "yfinance==", "pytest=="):
        assert pkg in lock_text, f"{pkg} must be pinned in requirements.lock"
    assert "--hash=sha256:" in lock_text, "requirements.lock must carry sha256 hashes"

    daily_file = ROOT_DIR / ".github" / "workflows" / "daily.yml"
    assert "pip install --require-hashes -r requirements.lock" in daily_file.read_text(encoding="utf-8")

    retrain_file = ROOT_DIR / ".github" / "workflows" / "monthly_retrain.yml"
    assert "pip install --require-hashes -r requirements.lock" in retrain_file.read_text(encoding="utf-8")


def test_canary_sole_require_hashes_exemption_and_python_311():
    """Phase 30: canary.yml is the sole workflow exempt from --require-hashes, uses 3.11, and never writes/commits/pushes."""
    wf_dir = ROOT_DIR / ".github" / "workflows"
    wf_files = sorted(wf_dir.glob("*.yml"))
    assert len(wf_files) >= 6

    exempt_wfs = []
    for wf in wf_files:
        text = wf.read_text(encoding="utf-8")
        data = _load_workflow_yaml(wf)
        jobs = data["jobs"]

        # Every setup-python step across all workflows must target Python 3.11
        for job_name, job in jobs.items():
            for step in job["steps"]:
                uses = str(step.get("uses", ""))
                if "actions/setup-python" in uses:
                    config = step.get("with") or {}
                    if "python-version-file" in config:
                        assert config["python-version-file"] == ".python-version"
                        assert "python-version" not in config
                        version = (ROOT_DIR / ".python-version").read_text().strip()
                    else:
                        version = str(config.get("python-version"))
                    assert version == "3.11", f"{wf.name}:{job_name} must use Python 3.11"

        if wf.name == "canary.yml":
            exempt_wfs.append(wf.name)
            assert "pip install --upgrade -r requirements.txt" in text
            assert "EXEMPTION" in text or "exempt" in text.lower(), (
                "canary.yml must document its --require-hashes exemption in a comment"
            )
            assert (data.get("permissions") or {}).get("contents") == "read"
            for job_name, job in jobs.items():
                for step in job["steps"]:
                    blob = _step_blob(step)
                    for forbidden in ("git push", "git commit", "git add", "gh pr create"):
                        assert forbidden not in blob, f"canary.yml:{job_name} must not run '{forbidden}'"
        elif wf.name == "catalyst-incident-email.yml":
            # This issue-only job runs one inline script without a checkout or packages.
            steps = jobs["notify"]["steps"]
            assert len(jobs) == len(steps) == 1
            assert steps[0]["shell"] == "python"
            assert "uses:" not in text and "pip " not in text
        else:
            for job_name, job in jobs.items():
                if wf.name == "daily.yml" and job_name == "deploy-pages":
                    # This action-and-curl job never checks out or runs repository code.
                    assert len(job["steps"]) == 2
                    assert job["steps"][0]["uses"].startswith("actions/deploy-pages@")
                    assert "curl " in job["steps"][1]["run"]
                    continue
                assert any("pip install --require-hashes -r requirements.lock" in step.get("run", "")
                           for step in job["steps"]), f"{wf.name}:{job_name} must install locked requirements"
            assert not re.search(r"pip\s+install\s+-r\s+requirements\.lock", text), (
                f"{wf.name} must not run 'pip install -r requirements.lock' without --require-hashes"
            )

    assert exempt_wfs == ["canary.yml"]


def test_failure_alert_and_force_fail_configured():
    """D-057: daily.yml has issues: write permission, force_fail input, and alert steps."""
    daily_file = ROOT_DIR / ".github" / "workflows" / "daily.yml"
    text = daily_file.read_text(encoding="utf-8")
    assert "issues: write" in text, "daily.yml must have issues: write permission"
    assert "force_fail:" in text, "daily.yml must configure force_fail input for testing"
    assert "scripts/manage_alerts.py --on-failure" in text, "daily.yml must call manage_alerts.py on failure"
    assert "scripts/manage_alerts.py --on-success" in text, "daily.yml must call manage_alerts.py on success"


def test_watchdog_and_canary_workflows_configured():
    """D-058: Watchdog and weekly canary workflows exist with schedules and required steps."""
    watchdog_file = ROOT_DIR / ".github" / "workflows" / "watchdog.yml"
    assert watchdog_file.exists(), "watchdog.yml must exist"
    w_text = watchdog_file.read_text(encoding="utf-8")
    assert "cron:" in w_text
    assert "scripts/watchdog.py" in w_text
    assert "manage_alerts.py" in w_text

    canary_file = ROOT_DIR / ".github" / "workflows" / "canary.yml"
    assert canary_file.exists(), "canary.yml must exist"
    c_text = canary_file.read_text(encoding="utf-8")
    assert "cron:" in c_text
    assert "pip install --upgrade -r requirements.txt" in c_text or "pip install -r requirements.txt" in c_text
    assert "pytest" in c_text


def test_workflows_pin_runner_and_node24_actions():
    """D-062: all workflows use a pinned runner image and Node-24 action versions."""
    for wf in (ROOT_DIR / ".github" / "workflows").glob("*.yml"):
        text = wf.read_text(encoding="utf-8")
        assert "ubuntu-latest" not in text, f"{wf.name} must pin the runner image (ubuntu-24.04)"
        assert "actions/checkout@v4" not in text and "actions/setup-python@v5" not in text, f"{wf.name} uses Node-20 actions"


def test_ci_local_replicates_ci_order():
    """Phase 22 / D-063: scripts/ci_local.py runs pytest, then verify_all, then the daily job (same order as daily.yml)."""
    text = (ROOT_DIR / "scripts" / "ci_local.py").read_text(encoding="utf-8")
    assert text.index('"pytest"') < text.index("verify_all.py") < text.index("opi.run_daily")
    daily = (ROOT_DIR / ".github" / "workflows" / "daily.yml").read_text(encoding="utf-8")
    assert daily.index("pytest") < daily.index("verify_all.py") < daily.index("opi.run_daily")



def test_phase15_process_rule_defect_registration_and_branch_pr():
    """D-076: PHASE_PROTOCOL.md mandates register entry, feature branch, PR and ci_local before push."""
    protocol_text = (ROOT_DIR / "PHASE_PROTOCOL.md").read_text(encoding="utf-8")
    assert "D-076" in protocol_text
    assert "branch" in protocol_text.lower()
    assert "pull request" in protocol_text.lower() or "pr" in protocol_text.lower()
    assert "ci_local.py" in protocol_text
    actions_status = (ROOT_DIR / "phases" / "Phase 15" / "actions_status.md").read_text(encoding="utf-8")
    assert "D-076" in actions_status


def test_daily_workflow_commits_data_gated_on_verify_all_success():
    """Phase 22: daily.yml gates commit on verify_all success and runs tests before generate-and-commit."""
    daily = (ROOT_DIR / ".github" / "workflows" / "daily.yml").read_text(encoding="utf-8")
    assert daily.index("id: run_tests") < daily.index("id: verify_all") < daily.index("id: run_daily") < daily.index("id: commit_and_push") < daily.index("id: alert_on_failure")
    assert "steps.verify_all.outcome == 'success'" in daily
    assert 'failed_step_reason.txt"' not in daily


def test_notify_workflow_configuration():
    """Phase 22: notify.yml runs verification before sending alerts, handles state files and retries safely."""
    notify = (ROOT_DIR / ".github" / "workflows" / "notify.yml").read_text(encoding="utf-8")
    # Pytest and verify_all must run BEFORE Telegram send stage runner
    assert notify.index("id: run_pytest") < notify.index("id: run_verify") < notify.index("id: run_notify_stage") < notify.index("id: commit_push")
    # Independent git add calls for state files without silent suppression
    assert "git add predictions/alerts_sent.csv" in notify
    assert "git add predictions/preview_log.csv" in notify
    assert "predictions/preview_log.csv 2>/dev/null || true" not in notify
    # Push retry loop must abort rebase and fail if retries exhausted
    assert "git rebase --abort" in notify
    assert "exit 1" in notify
    # Dry run gating on commit_push
    assert "&& !inputs.dry_run" in notify


def test_no_workflow_cron_uses_minute_zero_or_thirty():
    """Part 4: All workflow crons must avoid peak minute 0 and minute 30 (:00 and :30)."""
    import re
    wf_dir = ROOT_DIR / ".github" / "workflows"
    cron_pattern = re.compile(r"cron:\s*['\"]([^'\"]+)['\"]")
    crons_found = 0
    for wf in sorted(wf_dir.glob("*.yml")):
        content = wf.read_text(encoding="utf-8")
        for match in cron_pattern.finditer(content):
            cron_expr = match.group(1).strip()
            crons_found += 1
            parts = cron_expr.split()
            minute_field = parts[0]
            # Must not be 0, 00, 30, or contain minute 0 or 30
            subparts = minute_field.split(",")
            for sp in subparts:
                assert sp not in ("0", "00", "30", "*/30", "*/0"), (
                    f"{wf.name} has cron '{cron_expr}' with peak minute '{sp}'. Must use off-peak minute (e.g. 17)."
                )
    assert crons_found >= 4, f"Expected at least 4 scheduled workflow crons, found {crons_found}"


def _parse_yaml_scalar(raw: str) -> Any:
    """Parse a YAML scalar literal cleanly for pure-Python fallback validation."""
    s = raw.strip()
    if s in ("true", "True", "TRUE", "yes", "Yes"):
        return True
    if s in ("false", "False", "FALSE", "no", "No"):
        return False
    if s in ("null", "Null", "NULL", "~", ""):
        return None
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        return s[1:-1]
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    if re.fullmatch(r"-?\d+\.\d+", s):
        return float(s)
    return s


def _strip_yaml_comment(line: str) -> str:
    in_sq = False
    in_dq = False
    for idx, ch in enumerate(line):
        if ch == "'" and not in_dq:
            in_sq = not in_sq
        elif ch == '"' and not in_sq:
            in_dq = not in_dq
        elif ch == "#" and not in_sq and not in_dq:
            if idx == 0 or line[idx - 1].isspace():
                return line[:idx]
    return line


def _parse_simple_yaml(text: str, wf_name: str) -> dict:
    """Strict pure-Python YAML block/list/scalar parser for workflows when PyYAML is unavailable."""
    raw_lines = text.splitlines()
    tokens = []
    idx = 0
    while idx < len(raw_lines):
        raw_line = raw_lines[idx]
        if "\t" in raw_line[: len(raw_line) - len(raw_line.lstrip(" \t"))]:
            raise ValueError(f"{wf_name}:{idx + 1} uses tabs for indentation")
        cleaned = _strip_yaml_comment(raw_line).rstrip()
        if not cleaned.strip():
            idx += 1
            continue
        indent = len(cleaned) - len(cleaned.lstrip(" "))
        content = cleaned.lstrip(" ")
        tokens.append((indent, content, idx + 1, raw_lines))
        idx += 1

    # Iterative stack parser supporting mappings, lists of scalars/mappings, and block '|' scalars
    root: dict = {}
    stack: list[tuple[int, Any]] = [(-1, root)]
    i = 0
    while i < len(tokens):
        indent, content, line_no, all_lines = tokens[i]
        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()
        container = stack[-1][1]

        if content.startswith("- "):
            item_text = content[2:].strip()
            if not isinstance(container, list):
                raise ValueError(f"{wf_name}:{line_no} unexpected list item")
            if ":" in item_text and not item_text.startswith(("'", '"')):
                k, _, v = item_text.partition(":")
                key = k.strip().strip("'\"")
                val_raw = v.strip()
                item_dict: dict = {}
                container.append(item_dict)
                if val_raw == "|":
                    block, i = _consume_block_scalar(all_lines, tokens, i, indent + 2)
                    item_dict[key] = block
                    stack.append((indent + 1, item_dict))
                    continue
                if val_raw == "":
                    # Peek next token to distinguish child list vs mapping
                    next_val: Any = {}
                    if i + 1 < len(tokens) and tokens[i + 1][1].startswith("- "):
                        next_val = []
                    item_dict[key] = next_val
                    stack.append((indent + 1, item_dict))
                    stack.append((indent + 2, next_val))
                else:
                    item_dict[key] = _parse_yaml_scalar(val_raw)
                    stack.append((indent + 1, item_dict))
            else:
                container.append(_parse_yaml_scalar(item_text))
            i += 1
            continue

        if ":" not in content:
            raise ValueError(f"{wf_name}:{line_no} expected key: value, got {content!r}")
        k, _, v = content.partition(":")
        key = k.strip().strip("'\"")
        val_raw = v.strip()
        if not isinstance(container, dict):
            raise ValueError(f"{wf_name}:{line_no} expected mapping container")
        if val_raw == "|":
            block, i = _consume_block_scalar(all_lines, tokens, i, indent)
            container[key] = block
            continue
        if val_raw == "":
            next_val = {}
            if i + 1 < len(tokens) and tokens[i + 1][0] > indent and tokens[i + 1][1].startswith("- "):
                next_val = []
            container[key] = next_val
            stack.append((indent, next_val))
        else:
            container[key] = _parse_yaml_scalar(val_raw)
        i += 1
    return root


def _consume_block_scalar(all_lines: list[str], tokens: list, cur_idx: int, key_indent: int) -> tuple[str, int]:
    """Consume a YAML literal block scalar starting after tokens[cur_idx]."""
    start_raw_idx = tokens[cur_idx][2]  # 1-based line of `key: |` == 0-based index of next line
    block_lines = []
    block_indent = None
    j = start_raw_idx
    while j < len(all_lines):
        line = all_lines[j]
        if not line.strip():
            block_lines.append("")
            j += 1
            continue
        ind = len(line) - len(line.lstrip(" "))
        if ind <= key_indent:
            break
        if block_indent is None:
            block_indent = ind
        block_lines.append(line[block_indent:] if len(line) >= block_indent else line.lstrip(" "))
        j += 1
    next_tok = cur_idx + 1
    while next_tok < len(tokens) and tokens[next_tok][2] <= j:
        next_tok += 1
    return "\n".join(block_lines).rstrip("\n"), next_tok


def _load_workflow_yaml(wf_path: Path) -> dict:
    """Parse a GitHub Actions workflow YAML safely using PyYAML when present or strict fallback."""
    text = wf_path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore

        data = yaml.safe_load(text)
    except ModuleNotFoundError:
        data = _parse_simple_yaml(text, wf_path.name)
    assert isinstance(data, dict), f"{wf_path.name} must parse as a YAML mapping"
    return data


def _workflow_on_block(data: dict, wf_name: str) -> dict:
    """Return workflow `on:` mapping, handling PyYAML 1.1 boolean `True` key."""
    on_block = data["on"] if "on" in data else data.get(True)
    assert isinstance(on_block, dict) and len(on_block) > 0, (
        f"{wf_name} must define a non-empty `on:` trigger mapping"
    )
    return on_block


def _step_blob(step: dict) -> str:
    """Serialize all fields of a workflow step for deterministic inspection."""
    return json.dumps(step, sort_keys=True)


def test_all_workflow_yamls_parse_validly_with_pyyaml():
    """Every .yml file in .github/workflows/ must parse cleanly via yaml.safe_load with valid triggers and jobs."""
    wf_dir = ROOT_DIR / ".github" / "workflows"
    wf_files = sorted(wf_dir.glob("*.yml"))
    expected = {
        "canary.yml",
        "ci.yml",
        "daily.yml",
        "monthly_retrain.yml",
        "notify.yml",
        "probe_sources.yml",
        "watchdog.yml",
    }
    assert expected.issubset({p.name for p in wf_files}), (
        f"Missing expected workflow files: {expected - {p.name for p in wf_files}}"
    )

    for wf in wf_files:
        data = _load_workflow_yaml(wf)
        _workflow_on_block(data, wf.name)
        jobs = data.get("jobs")
        assert isinstance(jobs, dict) and len(jobs) > 0, f"{wf.name} must define at least one job"
        for job_name, job in jobs.items():
            assert isinstance(job, dict), f"{wf.name}:{job_name} must be a mapping"
            steps = job.get("steps")
            assert isinstance(steps, list) and len(steps) > 0, (
                f"{wf.name}:{job_name} must define a non-empty steps list"
            )
            for idx, step in enumerate(steps):
                assert isinstance(step, dict), f"{wf.name}:{job_name} step #{idx} must be a mapping"
                assert "uses" in step or "run" in step, (
                    f"{wf.name}:{job_name} step #{idx} must define 'uses' or 'run'"
                )


def test_scheduled_workflows_forbid_execute_apply_and_promotion_env():
    """Scheduled workflows and jobs must never run --execute, --apply, or OPI_PROMOTION_APPROVED."""
    wf_dir = ROOT_DIR / ".github" / "workflows"
    scheduled_names = set()
    forbidden_tokens = ("--execute", "--apply", "OPI_PROMOTION_APPROVED")

    for wf in sorted(wf_dir.glob("*.yml")):
        data = _load_workflow_yaml(wf)
        on_block = _workflow_on_block(data, wf.name)
        if "schedule" not in on_block or not on_block["schedule"]:
            continue
        scheduled_names.add(wf.name)

        for job_name, job in data["jobs"].items():
            # Skip strictly manual-only jobs explicitly gated to workflow_dispatch
            if str(job.get("if", "")).strip() == "github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main'":
                continue
            for idx, step in enumerate(job["steps"]):
                blob = _step_blob(step)
                for token in forbidden_tokens:
                    assert token not in blob, (
                        f"Scheduled workflow {wf.name} job '{job_name}' step #{idx} "
                        f"must not contain '{token}'"
                    )

    assert scheduled_names == {"canary.yml", "daily.yml", "forward_cohort_training.yml", "monthly_retrain.yml", "watchdog.yml"}


def test_scheduled_read_only_workflows_forbid_git_mutations_and_enforce_permissions():
    """monthly-shadow-audit and canary.yml never git push/commit; daily/watchdog stay strictly bounded."""
    wf_dir = ROOT_DIR / ".github" / "workflows"

    # 1. monthly_retrain.yml::monthly-shadow-audit must be strictly read-only
    retrain_data = _load_workflow_yaml(wf_dir / "monthly_retrain.yml")
    assert (retrain_data.get("permissions") or {}).get("contents") == "read"
    audit_job = retrain_data["jobs"]["monthly-shadow-audit"]
    assert (audit_job.get("permissions") or {}).get("contents") == "read"
    for idx, step in enumerate(audit_job["steps"]):
        blob = _step_blob(step)
        for forbidden in ("git push", "git commit", "gh pr create"):
            assert forbidden not in blob, (
                f"monthly-shadow-audit step #{idx} must not run '{forbidden}'"
            )

    # 2. canary.yml must be contents: read and never git push/commit
    canary_data = _load_workflow_yaml(wf_dir / "canary.yml")
    assert (canary_data.get("permissions") or {}).get("contents") == "read"
    for job_name, job in canary_data["jobs"].items():
        job_perms = job.get("permissions") or {}
        if "contents" in job_perms:
            assert job_perms["contents"] == "read"
        for idx, step in enumerate(job["steps"]):
            blob = _step_blob(step)
            for forbidden in ("git push", "git commit"):
                assert forbidden not in blob, (
                    f"canary.yml job '{job_name}' step #{idx} must not run '{forbidden}'"
                )

    # 3. daily.yml may commit/push only predictions/dashboard/evidence/research_runs (never model/master)
    daily_data = _load_workflow_yaml(wf_dir / "daily.yml")
    for job_name, job in daily_data["jobs"].items():
        for idx, step in enumerate(job["steps"]):
            run_cmd = str(step.get("run", ""))
            if "git push" in run_cmd or "git commit" in run_cmd:
                assert step.get("id") == "commit_and_push", (
                    f"Unexpected git mutation in daily.yml:{job_name} step #{idx}"
                )
                assert "model/" not in run_cmd and "ipo_master.csv" not in run_cmd

    # 4. watchdog.yml has no git push/commit in its YAML steps (keepalive only updates heartbeat)
    watchdog_data = _load_workflow_yaml(wf_dir / "watchdog.yml")
    for job_name, job in watchdog_data["jobs"].items():
        for idx, step in enumerate(job["steps"]):
            blob = _step_blob(step)
            assert "git push" not in blob and "git commit" not in blob, (
                f"watchdog.yml:{job_name} step #{idx} must not run git push/commit directly"
            )


def test_promotion_gate_and_manual_only_workflows():
    """model-promotion is workflow_dispatch-only with environment gate; notify/probe_sources have no schedule."""
    wf_dir = ROOT_DIR / ".github" / "workflows"

    retrain_data = _load_workflow_yaml(wf_dir / "monthly_retrain.yml")
    retrain_on = _workflow_on_block(retrain_data, "monthly_retrain.yml")
    assert "schedule" in retrain_on and "workflow_dispatch" in retrain_on

    promo_job = retrain_data["jobs"]["model-promotion"]
    assert str(promo_job.get("if", "")).strip() == "github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main'"
    assert promo_job.get("environment") == "model-promotion"
    needs = promo_job.get("needs")
    assert needs == "monthly-shadow-audit" or (isinstance(needs, list) and "monthly-shadow-audit" in needs)
    promo_perms = promo_job.get("permissions") or {}
    assert promo_perms.get("contents") == "write"
    assert promo_perms.get("pull-requests") == "write"
    for idx, step in enumerate(promo_job["steps"]):
        assert "git push origin main" not in _step_blob(step), (
            f"model-promotion step #{idx} must never push directly to main"
        )

    for manual_wf in ("notify.yml", "probe_sources.yml"):
        data = _load_workflow_yaml(wf_dir / manual_wf)
        on_block = _workflow_on_block(data, manual_wf)
        assert "schedule" not in on_block, f"{manual_wf} must NOT have a schedule trigger"
        assert "workflow_dispatch" in on_block, f"{manual_wf} must support workflow_dispatch"
        for job_name, job in data["jobs"].items():
            for idx, step in enumerate(job["steps"]):
                blob = _step_blob(step)
                for forbidden in ("--execute", "--apply", "OPI_PROMOTION_APPROVED"):
                    assert forbidden not in blob, (
                        f"{manual_wf}:{job_name} step #{idx} must not contain '{forbidden}'"
                    )



def test_daily_tracker_publishes_with_other_writers_serialized():
    workflows = ROOT_DIR / ".github" / "workflows"
    daily = _load_workflow_yaml(workflows / "daily.yml")
    steps = {step["id"]: step for step in daily["jobs"]["run-forward-test"]["steps"] if "id" in step}
    assert "accuracy_tracker" in steps
    ids = list(steps)
    assert ids.index("run_daily") < ids.index("accuracy_tracker") < ids.index("commit_and_push")
    outputs = "git add -- predictions/accuracy_tracker.csv predictions/accuracy_summary.md"
    generator = "python scripts/build_accuracy_tracker.py"
    assert generator in steps["accuracy_tracker"]["run"] and outputs in steps["accuracy_tracker"]["run"]
    assert "steps.accuracy_tracker.outcome == 'success'" in steps["commit_and_push"]["if"]
    for name in ("daily", "notify", "probe_sources", "monthly_retrain", "watchdog"):
        concurrency = _load_workflow_yaml(workflows / f"{name}.yml")["concurrency"]
        assert concurrency == {"group": "opi-predictions-writer", "cancel-in-progress": False}
    publish = steps["commit_and_push"]["run"]
    assert publish.index("for attempt in 1 2 3") < publish.index("git fetch origin main")
    assert publish.index("git rebase origin/main") < publish.index(generator) < publish.index("git push")
    assert "git rebase --abort" in publish and "exit 1" in publish
    assert "--force" not in publish


def test_monthly_artifact_retention():
    workflow = _load_workflow_yaml(ROOT_DIR / ".github/workflows/monthly_retrain.yml")
    uploads = [
        step for job in workflow["jobs"].values() for step in job["steps"]
        if step.get("uses", "").startswith("actions/upload-artifact@")
    ]
    assert uploads
    assert all(step["with"]["retention-days"] == 14 for step in uploads)


def test_pr_ci_is_read_only_and_runs_the_locked_suite():
    path = ROOT_DIR / ".github/workflows/ci.yml"
    workflow = _load_workflow_yaml(path)
    events = _workflow_on_block(workflow, path.name)
    assert set(events) == {"push", "pull_request", "workflow_dispatch"}
    assert events["push"] == {"branches": ["main"]}
    assert not events["pull_request"] and not events["workflow_dispatch"]
    assert workflow["permissions"] == {"contents": "read"}
    assert "secrets." not in path.read_text().lower()
    assert set(workflow["jobs"]) == {"verify"}
    job = workflow["jobs"]["verify"]
    assert 0 < job["timeout-minutes"] <= 60
    assert "permissions" not in job and "env" not in job
    checkout, setup, *commands = job["steps"]
    assert checkout["with"]["persist-credentials"] is False
    assert checkout["with"]["fetch-depth"] == 0
    assert setup["with"] == {"python-version-file": ".python-version"}
    for step, action in [(checkout, "actions/checkout"), (setup, "actions/setup-python")]:
        assert re.fullmatch(action + r"@[0-9a-f]{40}", step["uses"])
        assert re.search(re.escape(step["uses"]) + r"\s+# v\d+\.\d+\.\d+", path.read_text())
    assert commands[-1]["uses"] == "./.github/actions/prepare-pages"
    assert commands[-1]["if"] == "github.event_name == 'pull_request'"
    assert [step["run"] for step in commands[:-1]] == [
        "python -m pip install --require-hashes -r requirements.lock",
        "python -m pytest -q",
        "python scripts/verify_all.py",
    ]


def test_queued_announce_observes_previous_runners_published_claim(tmp_path, monkeypatch):
    """Two dispatches share an event SHA. The second starts after the first publishes."""
    from unittest.mock import Mock
    from opi.stage_announce import run_announce_stage

    def git(repo, *args):
        return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()

    main = tmp_path / "source"
    main.mkdir()
    git(main, "init", "-q", "-b", "main")
    git(main, "config", "user.name", "Fixture")
    git(main, "config", "user.email", "fixture@example.invalid")
    git(main, "commit", "-q", "--allow-empty", "-m", "Before both dispatches")
    dispatch_sha = git(main, "rev-parse", "HEAD")

    send = Mock(return_value=True)
    monkeypatch.setattr("opi.stage_announce.send_telegram", send)
    candidate = {"company": "Integris Medtech", "type": "Mainboard", "status": "UPCOMING",
                 "close_date": "2026-12-01", "listing_date": "2026-12-04"}
    ledger = Path("predictions/alerts_sent.csv")
    run_announce_stage(candidates=[candidate], alerts_csv=main / ledger)
    send.assert_called_once()
    git(main, "add", "predictions")
    git(main, "commit", "-qm", "Publish first runner's ledger and claim")

    workflow = _load_workflow_yaml(ROOT_DIR / ".github/workflows/notify.yml")
    steps = workflow["jobs"]["run-notify"]["steps"]
    checkout = next(step for step in steps if step.get("id") == "checkout")
    # actions/checkout uses the workflow event SHA when ref is omitted.
    ref = checkout.get("with", {}).get("ref", dispatch_sha)
    if ref in ("${{ github.ref }}", "${{ github.ref_name }}", "refs/heads/main"):
        ref = "main"
    queued = tmp_path / "queued"
    git(tmp_path, "clone", "-q", "--no-checkout", str(main), str(queued))
    git(queued, "checkout", "-q", ref)
    candidate.update(close_date="2026-12-08", listing_date="2026-12-11")
    run_announce_stage(candidates=[candidate], alerts_csv=queued / ledger)
    assert send.call_count == 1, "The queued runner resent the already published announcement"


def test_audited_packages_meet_phase35_patch_floors():
    from packaging.version import Version
    import re
    lock = (Path(__file__).resolve().parents[1] / "requirements.lock").read_text()
    pins = dict(re.findall(r"^([\w-]+)==([^\s]+)", lock, re.M))
    for name, floor in {"certifi": "2026.11.20", "pillow": "13.0", "soupsieve": "4.1.4", "urllib3": "2.8"}.items():
        assert Version(pins[name]) >= Version(floor)
