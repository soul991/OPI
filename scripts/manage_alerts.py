#!/usr/bin/env python3
"""manage_alerts.py - Automated GitHub issue alerting and deduplication (D-057).

Handles failure notifications and resolution auto-closure for GitHub Actions workflows
(daily forward tests, watchdog freshness checks, and canary dependency builds).
Ensures zero secrets or keys are logged or submitted to issue tracking.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_REPO = "soul991/OPI"
NOTIFY_STAGES = ("announce", "preview", "listing")


def sanitize_text(text: str) -> str:
    """Scrub potential secret keys, API tokens, and credentials from text."""
    if not text:
        return ""
    # Mask any OpenRouter or standard OpenAI secret keys
    or_pat = r"sk" + r"-or-[A-Za-z0-9_\-]+"
    text = re.sub(or_pat, "[REDACTED_API_KEY]", text)
    text = re.sub(r"sk-[A-Za-z0-9_\-]{20,}", "[REDACTED_API_KEY]", text)
    # Mask GitHub personal access tokens
    text = re.sub(r"gh[pousr]_[A-Za-z0-9_]{20,}", "[REDACTED_GH_TOKEN]", text)
    text = re.sub(r"github_pat_[A-Za-z0-9_]{20,}", "[REDACTED_GH_TOKEN]", text)
    # Mask Telegram bot tokens (both standalone and in URLs)
    text = re.sub(r"(?<=/bot)\d{8,12}:[A-Za-z0-9_-]{30,50}\b|\b\d{8,12}:[A-Za-z0-9_-]{30,50}\b", "[REDACTED_TELEGRAM_TOKEN]", text)

    # Mask known environment secret values if present
    for secret_env in ("OPENROUTER_API_KEY", "GH_TOKEN", "GITHUB_TOKEN", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        val = os.environ.get(secret_env)
        if val and len(val) >= 4:
            text = text.replace(val, "[REDACTED_SECRET]")

    return text


def get_target_repo(repo_arg: Optional[str] = None) -> str:
    """Resolve repository slug (owner/repo)."""
    if repo_arg and repo_arg.strip():
        return repo_arg.strip()
    env_repo = os.environ.get("GITHUB_REPOSITORY")
    if env_repo and env_repo.strip():
        return env_repo.strip()
    return DEFAULT_REPO


def get_workflow_label(workflow_name: str) -> str:
    """Classify workflow into a distinct human label for issue titles (H-2)."""
    name = (workflow_name or "").lower().strip()
    if "daily" in name:
        return "Daily"
    if "watchdog" in name:
        return "Watchdog"
    if "notify" in name:
        return "Notify"
    if "retrain" in name or "monthly" in name:
        return "Monthly Retrain"
    if "canary" in name:
        return "Canary"
    if "probe" in name:
        return "Probe Sources"
    clean_name = workflow_name.replace(".yml", "").replace(".yaml", "").replace("_", " ").title()
    return clean_name or "Workflow"


def run_gh_command(args: List[str], env: Optional[Dict[str, str]] = None) -> subprocess.CompletedProcess:
    """Execute gh CLI command with environment inheritance."""
    cmd_env = dict(os.environ)
    if env:
        cmd_env.update(env)
    # Ensure GH_TOKEN is set from GITHUB_TOKEN if present
    if "GH_TOKEN" not in cmd_env and "GITHUB_TOKEN" in cmd_env:
        cmd_env["GH_TOKEN"] = cmd_env["GITHUB_TOKEN"]

    gh_bin = shutil.which("gh")
    if not gh_bin:
        raise RuntimeError("GitHub CLI ('gh') is not installed or not in PATH.")

    return subprocess.run(
        [gh_bin] + args,
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        env=cmd_env,
        check=False,
    )


def closing_incidents():
    """Read the complete issue list once. A failed/incomplete read is never absence."""
    from opi.offer_terms import issuer_key
    repo = get_target_repo()
    lookup = run_gh_command(["api", "--paginate", f"repos/{repo}/issues?state=all&per_page=100", "--slurp"])
    if lookup.returncode:
        raise RuntimeError("Could not check existing missing-forecast issues")
    pages = json.loads(lookup.stdout)
    if not isinstance(pages, list) or not pages:
        raise ValueError("Missing issue pages")
    found = {}
    for index, page in enumerate(pages):
        if not isinstance(page, list) or (index < len(pages) - 1 and len(page) != 100):
            raise ValueError("Incomplete page of issues")
        for issue in page:
            if not isinstance(issue, dict) or not isinstance(issue.get("title"), str):
                raise ValueError("Malformed issue")
            if "pull_request" in issue:
                continue
            title = issue["title"]
            if not title.startswith("Missing closing forecast:"):
                continue
            match = re.fullmatch(r"Missing closing forecast: (.+) \((\d{4}-\d{2}-\d{2})\)", title)
            body = issue.get("body") or ""
            offer = re.match(r"^(.+?) closed on (\d{4}-\d{2}-\d{2}) (?:and lists on |with no scoreable FORWARD )", body)
            if (not match or not offer or issuer_key(match[1]) != issuer_key(offer[1])
                    or len(re.findall(r" closed on ", body)) != 1
                    or issue.get("state") not in ("open", "closed")
                    or type(issue.get("number")) is not int or issue["number"] <= 0):
                raise ValueError("Ambiguous missing-forecast issue")
            key = (issuer_key(match[1]), dt.date.fromisoformat(offer[2]).isoformat())
            created = dt.datetime.fromisoformat(issue.get("created_at") or "")
            if key in found or created.tzinfo is None:
                raise ValueError("Duplicate or undated missing-forecast issue")
            found[key] = (issue["number"], issue["state"], created)
    return found


def report_unscored_closing(company: str, closing: str, listing: str) -> bool:
    """Deduplicate against both open and closed incidents. Only the audit can acknowledge."""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return False
    from opi.offer_terms import issuer_key
    repo = get_target_repo()
    title = f"Missing closing forecast: {company} ({listing})"
    if (issuer_key(company), closing) in closing_incidents():
        return True
    body = (f"{company} closed on {closing} with no scoreable FORWARD forecast recorded. "
            f"Current schedule: {listing} (may be tentative or revised).")
    created = run_gh_command(["issue", "create", "--repo", repo, "--title", title, "--body", body])
    if created.returncode:
        raise RuntimeError("Could not file the missing closing forecast issue")
    return True


def _valid_alert_stage(label: str, stage: Optional[str]) -> bool:
    if label == "Notify":
        if stage in NOTIFY_STAGES:
            return True
    elif stage is None:
        return True
    print("[ERROR] Specify --stage for notify.yml only (announce, preview or listing).", file=sys.stderr)
    return False


def _has_body(item: dict) -> bool:
    return isinstance(item, dict) and isinstance(item.get("body"), str) and bool(item["body"].strip())


def _matches_notify_stage(issue: dict, stage: str) -> bool:
    """Old streaks could mix stages across comments. Require unambiguous evidence throughout."""
    title = re.fullmatch(r"Notify run failed: (?:\[(\w+)\] )?\d+", issue.get("title", ""))
    if not title or title[1] not in (None, stage):
        return False
    comments = issue.get("comments")
    if not isinstance(comments, list):
        return False
    for item in [issue, *comments]:
        if not _has_body(item):
            return False
        body = item["body"]
        # Owner discussion carries no stage. A damaged automation record is
        # different: never silently discard its potentially conflicting stage.
        if item is not issue and not re.search(
            r"Failure Streak Continues|Automated (?:Workflow Failure|Resolution)|"
            r"Failed Step / Component|Alert Runner\s*\(|notify\.yml failed at stage", body, re.I
        ):
            continue
        steps = re.findall(r"^- \*\*Failed Step / Component\*\*: `Alert Runner \((\w+)\)`\s*$", body, re.M)
        reasons = re.findall(r"Workflow notify\.yml failed at stage (\w+)", body)
        runners = re.findall(r"Alert Runner \(([^)]*)\)", body)
        if steps != [stage] or runners != [stage] or any(value != stage for value in reasons):
            return False
    return True


def _github_pages(endpoint: str) -> list[dict]:
    response = run_gh_command(["api", "--paginate", "--slurp", endpoint])
    if response.returncode:
        raise RuntimeError("GitHub history request failed")
    pages = json.loads(response.stdout)
    if not isinstance(pages, list) or not pages or not all(isinstance(page, list) for page in pages):
        raise ValueError("Incomplete GitHub history response")
    return [item for page in pages for item in page]


def _notify_issues(repo: str, title_prefix: str, stage: str) -> list[dict]:
    """Fetch complete histories, verifying the REST comment count before matching."""
    matches = []
    for issue in _github_pages(f"repos/{repo}/issues?state=open&per_page=100"):
        if "pull_request" in issue or not issue["title"].startswith(title_prefix):
            continue
        count = issue.get("comments")
        if type(count) is not int or count < 0:
            raise ValueError("Missing comment count")
        number = issue["number"]
        comments = _github_pages(f"repos/{repo}/issues/{number}/comments?per_page=100") if count else []
        if len(comments) != count or not all(_has_body(item) for item in [issue, *comments]):
            raise ValueError("Incomplete or changed comment history")
        if _matches_notify_stage(dict(issue, comments=comments), stage):
            matches.append(issue)
    return matches


def list_open_alert_issues(repo: str, title_prefix: str, stage: Optional[str] = None) -> Optional[List[Dict[str, Any]]]:
    """None signals an incomplete lookup. Do not create duplicates or claim a recovery."""
    if stage is not None:
        try:
            return _notify_issues(repo, title_prefix, stage)
        except (RuntimeError, ValueError, TypeError, KeyError, AttributeError):
            print("[ERROR] Could not verify notification issue history. No issue changes.", file=sys.stderr)
            return None
    res = run_gh_command(["issue", "list", "--repo", repo, "--state", "open", "--limit", "50", "--json", "number,title,body"])
    if res.returncode != 0:
        print("[ERROR] Could not verify open workflow alerts.", file=sys.stderr)
        return None
    try:
        issues = json.loads(res.stdout)
        if (not isinstance(issues, list) or len(issues) >= 50
                or any(not isinstance(i.get("title"), str) or type(i.get("number")) is not int for i in issues)):
            raise ValueError("Incomplete workflow issue lookup")
        matches = [
            iss for iss in issues
            if str(iss.get("title", "")).startswith(title_prefix)
        ]
        if title_prefix == "Daily run failed:" and len(matches) > 1:
            raise ValueError("Duplicate daily failure alerts")
        return matches
    except (ValueError, AttributeError, TypeError):
        print("[ERROR] Could not verify workflow alert history.", file=sys.stderr)
        return None


def infer_failing_step_from_output(output_text: str) -> Optional[str]:
    """Extract specific failing check/step from watchdog or daily runner output (D-091)."""
    if not output_text:
        return None
    m_fc = re.search(r"^FAILED_CHECK:\s*(.+)$", output_text, re.MULTILINE)
    if m_fc:
        return m_fc.group(1).strip()
    if re.search(r"Check \(d\) \[Missing Listing Outcomes\]:\s*FAIL|Missing Listing Outcomes", output_text, re.IGNORECASE):
        return "check (d) missing outcomes"
    if re.search(r"Check \(f\) \[Verification Extra Guard\]:\s*FAIL|verify_extra\.py failed", output_text, re.IGNORECASE):
        return "check (f) verify_extra"
    if re.search(r"Check \(a\) \[Scheduled Run Freshness\]:\s*FAIL|Scheduled Run Staleness", output_text, re.IGNORECASE):
        return "check (a) scheduled run freshness"
    if re.search(r"Check \(b\) \[Dashboard Freshness\]:\s*FAIL|Dashboard Staleness", output_text, re.IGNORECASE):
        return "check (b) dashboard freshness"
    if re.search(r"Check \(c\) \[OpenRouter Free Models\]:\s*FAIL|OpenRouter", output_text, re.IGNORECASE):
        return "check (c) openrouter free models"
    if re.search(r"Check \(e\) \[Unlogged Closing IPO Coverage\]:\s*FAIL|Unlogged Closing", output_text, re.IGNORECASE):
        return "check (e) unlogged closing ipos"
    if re.search(r"Overdue & Coverage Audit FAILED", output_text, re.IGNORECASE):
        return "Check overdue outcomes and coverage"
    return None


def handle_failure(
    repo: str,
    workflow_name: str,
    run_id: str,
    failed_step: Optional[str] = None,
    reason: Optional[str] = None,
    run_url: Optional[str] = None,
    stage: Optional[str] = None,
) -> int:
    """Open a new failure alert issue or append comment to existing open streak issue."""
    wf_label = get_workflow_label(workflow_name)
    if not _valid_alert_stage(wf_label, stage):
        return 1
    title_prefix = f"{wf_label} run failed:"

    resolved_run_url = run_url or (f"https://github.com/{repo}/actions/runs/{run_id}" if run_id else "N/A")
    now_utc = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    open_issues = list_open_alert_issues(repo, title_prefix, stage)
    if open_issues is None:
        return 1

    # D-091: If failed_step is unstated or generic Execution, infer the specific failing check from output/reason
    effective_step = f"Alert Runner ({stage})" if stage else failed_step
    if not effective_step or effective_step.strip() in ("", "Execution", "None"):
        inferred = infer_failing_step_from_output(reason or "")
        if inferred:
            effective_step = inferred
        else:
            step_file = ROOT_DIR / "watchdog_failed_step.txt"
            if step_file.exists():
                try:
                    effective_step = step_file.read_text(encoding="utf-8").strip()
                except Exception:
                    pass
    clean_step = sanitize_text(effective_step or "Execution")
    clean_reason = sanitize_text(reason or "Workflow step returned non-zero exit code or validation failure")
    clean_run_id = sanitize_text(run_id or "unknown")

    recovery = f"the next successful live {stage} run" if stage else "the next successful scheduled run"
    if open_issues:
        # Deduplicate: append comment to the first open issue in the failure streak
        existing = open_issues[0]
        issue_num = existing["number"]
        comment_body = (
            f"### Failure Streak Continues: Run [{clean_run_id}]({resolved_run_url})\n\n"
            f"- **Timestamp**: `{now_utc}`\n"
            f"- **Workflow**: `{workflow_name}`\n"
            f"- **Failed Step / Component**: `{clean_step}`\n"
            f"- **Reason / Diagnosis**: {clean_reason}\n\n"
            f"*(This issue will be closed automatically on {recovery}.)*"
        )
        comment_body = sanitize_text(comment_body)
        res = run_gh_command(["issue", "comment", str(issue_num), "--repo", repo, "--body", comment_body])
        if res.returncode == 0:
            print(f"[ALERT] Updated open issue #{issue_num} with failure streak run {clean_run_id}.")
            return 0
        else:
            print(f"[ERROR] Failed to comment on issue #{issue_num}: {res.stderr.strip()}", file=sys.stderr)
            return 1
    else:
        # Open a new issue
        stage_tag = f"[{stage}] " if stage else ""
        issue_title = sanitize_text(f"{title_prefix} {stage_tag}{clean_run_id}")
        issue_body = (
            f"## Automated Workflow Failure Notification\n\n"
            f"A scheduled or dispatched automated execution failed in repository `{repo}`.\n\n"
            f"- **Run ID**: [{clean_run_id}]({resolved_run_url})\n"
            f"- **Workflow**: `{workflow_name}`\n"
            f"- **Failed Step / Component**: `{clean_step}`\n"
            f"- **Timestamp**: `{now_utc}`\n"
            f"- **Failure Reason**: {clean_reason}\n\n"
            f"### Action Required\n"
            f"1. Check the [Actions run logs]({resolved_run_url}) for failure trace.\n"
            f"2. If an IPO data source was blocked or changed, refer to `docs/RUNBOOK.md`.\n"
            f"3. Note: This issue will automatically close on {recovery}."
        )
        issue_body = sanitize_text(issue_body)
        res = run_gh_command([
            "issue", "create",
            "--repo", repo,
            "--title", issue_title,
            "--body", issue_body,
        ])
        if res.returncode == 0:
            print(f"[ALERT] Opened new alert issue: {issue_title} ({res.stdout.strip()})")
            return 0
        else:
            print(f"[ERROR] Failed to create alert issue: {res.stderr.strip()}", file=sys.stderr)
            return 1


def handle_success(
    repo: str,
    workflow_name: str,
    run_id: str,
    stage: Optional[str] = None,
) -> int:
    """Automatically close any open alert issues for this workflow upon a green run."""
    wf_label = get_workflow_label(workflow_name)
    if not _valid_alert_stage(wf_label, stage):
        return 1
    title_prefix = f"{wf_label} run failed:"

    open_issues = list_open_alert_issues(repo, title_prefix, stage)
    if open_issues is None:
        return 1
    if not open_issues:
        print(f"[OK] No open alert issues matching prefix '{title_prefix}'.")
        return 0

    now_utc = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    clean_run_id = sanitize_text(run_id or "unknown")
    run_url = f"https://github.com/{repo}/actions/runs/{clean_run_id}"

    success_count = 0
    for iss in open_issues:
        issue_num = iss["number"]
        label = f"live {stage}" if stage else "green"
        close_comment = sanitize_text(
            f"### Automated Resolution\n\n"
            f"Resolved by {label} run [{clean_run_id}]({run_url}) at `{now_utc}`.\n"
            + ("Daily operations completed. Missing-forecast incidents are tracked separately."
               if wf_label == "Daily" else "All verification and pipeline steps completed successfully.")
        )
        res = run_gh_command([
            "issue", "close", str(issue_num),
            "--repo", repo,
            "--comment", close_comment,
            "--reason", "completed",
        ])
        if res.returncode == 0:
            print(f"[RESOLVED] Closed alert issue #{issue_num}.")
            success_count += 1
        else:
            print(f"[WARN] Failed to close alert issue #{issue_num}: {res.stderr.strip()}", file=sys.stderr)

    return 0 if success_count == len(open_issues) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Manage automated GitHub issue failure alerts and resolution")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--on-failure", action="store_true", help="Record a failure: open issue or append comment")
    group.add_argument("--on-success", action="store_true", help="Record a success: auto-close open failure issues")

    parser.add_argument("--workflow-name", default="daily.yml", help="Name of workflow (e.g. daily.yml, watchdog.yml)")
    parser.add_argument("--run-id", default=os.environ.get("GITHUB_RUN_ID", ""), help="GitHub Actions run ID")
    parser.add_argument("--stage", choices=NOTIFY_STAGES, help="Required for notify.yml alerts")
    parser.add_argument("--failed-step", default="", help="Step name that encountered failure")
    parser.add_argument("--reason", default="", help="Description or error code of failure")
    parser.add_argument("--reason-file", default="", help="Text file whose SUMMARY section (or last 1500 chars) is used as the failure reason")
    parser.add_argument("--run-url", default="", help="URL to the GitHub Actions run")
    parser.add_argument("--repo", default="", help="GitHub repository (owner/repo)")

    args = parser.parse_args()
    repo = get_target_repo(args.repo)
    if args.reason_file and not args.reason:
        try:
            txt = open(args.reason_file, encoding="utf-8", errors="replace").read()
            args.reason = (txt[txt.index("SUMMARY"):] if "SUMMARY" in txt else txt)[-1500:]
        except OSError:
            pass

    if args.on_failure:
        return handle_failure(
            repo=repo,
            workflow_name=args.workflow_name,
            run_id=args.run_id,
            stage=args.stage,
            failed_step=args.failed_step,
            reason=args.reason,
            run_url=args.run_url,
        )
    elif args.on_success:
        return handle_success(
            repo=repo,
            workflow_name=args.workflow_name,
            run_id=args.run_id,
            stage=args.stage,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
