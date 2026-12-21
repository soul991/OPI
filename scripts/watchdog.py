#!/usr/bin/env python3
"""watchdog.py - Freshness guard, provider health check, and keepalive heartbeat (D-058).

Monitors:
(a) Last successful scheduled daily.yml run freshness (<36 hours).
(b) Live GitHub Pages dashboard freshness (<36 hours, via scripts/verify_pages.py; NOT_CHECKED is never PASS).
(c) OpenRouter free models availability (at least one configured model available in API).
(d) Recent notify.yml dispatch activity on main from the Catalyst credential owner.
Keepalive:
Touches predictions/heartbeat.txt and commits at most once every 30 days if no commits occurred.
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
from typing import Any, Dict, List, Optional, Tuple

import requests

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from opi.net_guard import ALLOWED_LLM_HOSTS, NetworkGuardError, guarded_get

try:
    from scripts.manage_alerts import sanitize_text
except ModuleNotFoundError:
    from manage_alerts import sanitize_text
MAX_STALENESS_HOURS = 36.0
KEEPALIVE_DAYS_THRESHOLD = 30.0


def check_scheduled_run_freshness(max_hours: float = MAX_STALENESS_HOURS) -> Tuple[bool, str]:
    """Check (a): last successful scheduled daily.yml run is younger than max_hours."""
    return _check_run_freshness("daily.yml", "schedule", ["--status", "success"], max_hours)


def check_notification_dispatch_freshness(max_hours: float = MAX_STALENESS_HOURS) -> Tuple[bool, str]:
    # A run is created when GitHub accepts a dispatch, even if a later job fails.
    return _check_run_freshness("notify.yml", "workflow_dispatch", ["--branch", "main", "--user", "soul991"], max_hours)


def _check_run_freshness(workflow: str, event: str, filters: List[str], max_hours: float) -> Tuple[bool, str]:
    gh_bin = shutil.which("gh")
    run_time: Optional[dt.datetime] = None
    problem = ""

    if not gh_bin:
        problem = "GitHub CLI 'gh' is not installed."
    else:
        try:
            res = subprocess.run(
                [
                    gh_bin, "run", "list",
                    "--workflow", workflow,
                    "--event", event,
                    *filters,
                    "--limit", "1",
                    "--json", "createdAt",
                ],
                cwd=str(ROOT_DIR),
                capture_output=True,
                text=True,
                check=False,
                timeout=15,
            )
            if res.returncode == 0:
                data = json.loads(res.stdout)
                if data and "createdAt" in data[0]:
                    ts_str = data[0]["createdAt"].replace("Z", "+00:00")
                    run_time = dt.datetime.fromisoformat(ts_str)
                else:
                    problem = f"GitHub returned no matching {workflow} run."
            else:
                problem = f"gh exited with code {res.returncode}: {(res.stderr or '').strip()[:300]}"
        except Exception as e:
            problem = f"gh query failed: {e}"

    # D-064: never fall back to a date stored in the repo. A monitor that guesses gives a false PASS
    # (while the stored date is recent) and later a false FAIL. If GitHub cannot be queried, say so.
    if run_time is None:
        return False, (
            f"Could not determine last {workflow} run time ({problem}) "
            "Check that the workflow sets GH_TOKEN and 'permissions: actions: read'."
        )

    now_utc = dt.datetime.now(dt.timezone.utc)
    delta_hours = (now_utc - run_time).total_seconds() / 3600.0

    if delta_hours > max_hours:
        return False, (
            f"Last matching {workflow} run is STALE: {delta_hours:.1f}h ago "
            f"(threshold is {max_hours:.1f}h, run time was {run_time.isoformat()})"
        )

    return True, f"Last matching {workflow} run is FRESH: {delta_hours:.1f}h ago (run: {run_time.isoformat()})"


def check_dashboard_freshness() -> Tuple[bool, str]:
    """Check (b): live dashboard freshness via scripts/verify_pages.py.
    
    NOT_CHECKED is explicitly treated as FAIL in the watchdog.
    """
    verify_script = ROOT_DIR / "scripts" / "verify_pages.py"
    if not verify_script.exists():
        return False, "scripts/verify_pages.py missing."

    res = subprocess.run(
        [sys.executable, str(verify_script), "--save-check", ""],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )

    combined_out = (res.stdout + "\n" + res.stderr).strip()

    if "[NOT_CHECKED]" in combined_out:
        return False, f"Dashboard check failed: verify_pages reported NOT_CHECKED (network unreachable or network error):\n{combined_out}"

    if res.returncode != 0 or "[FAIL]" in combined_out:
        return False, f"Dashboard check failed (exit {res.returncode}):\n{combined_out}"

    return True, f"Dashboard verified fresh (HTTP 200 and within staleness window)."


def check_openrouter_free_models(models_json_path: Optional[Path] = None) -> Tuple[bool, str]:
    """Check (c): at least one model configured in config/research_models.json is available."""
    cfg_path = models_json_path or (ROOT_DIR / "config" / "research_models.json")
    if not cfg_path.exists():
        return False, f"Configuration file {cfg_path} not found."

    with open(cfg_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    configured_models = cfg.get("models", [])
    if not configured_models:
        return False, "No models configured in config/research_models.json."

    models_url = cfg.get("openrouter_models_url", "https://openrouter.ai/api/v1/models")

    try:
        resp = guarded_get(
            models_url,
            timeout=15,
            headers={"User-Agent": "OPI-Watchdog/1.0"},
            allowed_hosts=ALLOWED_LLM_HOSTS,
            getter=requests.get,
        )
        try:
            status_code = getattr(resp, "status_code", None)
            if isinstance(status_code, int) and status_code != 200:
                return False, f"Failed to fetch OpenRouter models API at {models_url}: HTTP {status_code}"
            raw_content = getattr(resp, "content", None)
            raw_text = getattr(resp, "text", None)
            if isinstance(raw_content, (bytes, bytearray)):
                data = json.loads(bytes(raw_content).decode("utf-8", errors="replace"))
            elif isinstance(raw_text, str):
                data = json.loads(raw_text)
            else:
                data = resp.json()
        finally:
            close_fn = getattr(resp, "close", None)
            if callable(close_fn):
                try:
                    close_fn()
                except Exception:
                    pass
    except NetworkGuardError as e:
        return False, f"Blocked unsafe OpenRouter models API URL {models_url}: {e}"
    except Exception as e:
        # If external API is unreachable in an airgapped test environment,
        # note network warning but check if configured list is syntactically valid
        return False, f"Failed to fetch OpenRouter models API at {models_url}: {e}"

    available_ids = {m.get("id") for m in data.get("data", []) if "id" in m}
    matching = [m for m in configured_models if m in available_ids]

    if not matching:
        return False, (
            f"None of the configured research models ({configured_models}) "
            f"were found in the live OpenRouter models list ({len(available_ids)} models available)."
        )

    return True, f"OpenRouter models verified: {len(matching)} configured model(s) available ({matching})."


def check_missing_outcomes(
    log_path: Optional[Path] = None,
    run_log_path: Optional[Path] = None,
    current_date: Optional[dt.date] = None,
    threshold_days: int = 2,
    require_log: bool = False,
) -> Tuple[bool, str, List[Dict[str, Any]]]:
    """Check (d): Flag any FORWARD row with listing_date > threshold_days ago lacking actual_gain_pct (D-067).

    Returns (ok, message, overdue_items).
    """
    target_log = log_path or (ROOT_DIR / "predictions" / "prediction_log.csv")
    target_run_log = run_log_path or (ROOT_DIR / "predictions" / "run_log.csv")

    if not target_log.exists():
        return not require_log, "prediction_log.csv does not exist; no outcomes to check.", []

    import pandas as pd
    try:
        df = pd.read_csv(target_log, keep_default_na=False)
    except Exception as e:
        return False, f"Failed to read prediction log: {e}", []

    if "status" not in df.columns or "actual_gain_pct" not in df.columns:
        return not require_log, "prediction_log.csv missing status or actual_gain_pct columns.", []

    fwd = df[df["status"].str.strip() == "FORWARD"].copy()
    if fwd.empty:
        return True, "No FORWARD rows found in prediction log.", []

    today = current_date or dt.datetime.now(dt.timezone.utc).astimezone(dt.timezone(dt.timedelta(hours=5, minutes=30))).date()

    # Load recent run_log entries to extract last logged operational reason per company
    last_reasons: Dict[str, str] = {}
    if target_run_log.exists():
        try:
            r_df = pd.read_csv(target_run_log, keep_default_na=False)
            for _, r in r_df.iterrows():
                co = str(r.get("company", "")).strip()
                st = str(r.get("status", "")).strip()
                det = str(r.get("details", "")).strip()
                if co:
                    last_reasons[co] = f"{st}: {det}" if det else st
        except Exception:
            pass

    overdue: List[Dict[str, Any]] = []
    for _, row in fwd.iterrows():
        comp = str(row.get("company", "")).strip()
        act = str(row.get("actual_gain_pct", "")).strip()
        if act and act.lower() != "nan":
            # Already recorded; ignore
            continue

        raw_ld = str(row.get("listing_date", "")).strip()[:10]
        try:
            ld = dt.datetime.strptime(raw_ld, "%Y-%m-%d").date()
        except Exception:
            continue

        days_ago = (today - ld).days
        if days_ago > threshold_days:
            reason = last_reasons.get(comp, "No recorded fetch attempt in run_log.csv")
            clean_reason = sanitize_text(reason)
            overdue.append({
                "company": comp,
                "listing_date": raw_ld,
                "days_overdue": days_ago,
                "last_reason": clean_reason,
            })

    if overdue:
        summary_lines = [
            f"Overdue listing outcome(s) missing (> {threshold_days} days since listing):",
        ]
        for o in overdue:
            summary_lines.append(
                f"  - {o['company']} (listed {o['listing_date']}, {o['days_overdue']} days ago): {o['last_reason']}"
            )
        msg = "\n".join(summary_lines)
        return False, sanitize_text(msg), overdue

    return True, f"All forward listings within {threshold_days}-day threshold or outcomes recorded.", []


def record_missed_forward(
    company: str,
    close_date: str,
    listing_date: str,
    reason: str,
    missed_path: Optional[Path] = None,
    read_only: bool = False,
) -> bool:
    """Record an unlogged listed IPO into predictions/missed_forward.csv (D-080)."""
    import csv
    target_path = missed_path or (ROOT_DIR / "predictions" / "missed_forward.csv")
    now_iso = dt.datetime.now(dt.timezone.utc).isoformat()
    fieldnames = ["company", "close_date", "listing_date", "status", "reason", "recorded_at"]

    rows = []
    if target_path.exists():
        with open(target_path, "r", encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))

    from opi.offer_terms import issuer_key
    for r in rows:
        if issuer_key(r["company"]) == issuer_key(company) and r["close_date"] == close_date:
            return False  # Already recorded

    if read_only:
        return True  # Missing from the committed ledger. Report without a late write.
    target_path.parent.mkdir(parents=True, exist_ok=True)
    row = {
        "company": company,
        "close_date": close_date,
        "listing_date": listing_date,
        "status": "MISSED_FORWARD",
        "reason": reason,
        "recorded_at": now_iso,
    }

    with open(target_path, "a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if f.tell() == 0:
            writer.writeheader()
        writer.writerow(row)
    return True


def _parse_iso_date(raw: Any) -> Optional[dt.date]:
    """Parse a leading YYYY-MM-DD date string, returning None if blank or invalid."""
    text = str(raw or "").strip()[:10]
    if not text:
        return None
    try:
        return dt.datetime.strptime(text, "%Y-%m-%d").date()
    except Exception:
        return None


def check_unlogged_closing_ipos(
    candidates: Optional[List[Dict[str, Any]]] = None,
    log_path: Optional[Path] = None,
    missed_path: Optional[Path] = None,
    current_date: Optional[dt.date] = None,
    threshold_days: int = 2,
    daily_audit: bool = False,
) -> Tuple[bool, str, List[Dict[str, Any]]]:
    """Check (e): Detect closed IPOs lacking forward predictions near or past listing (D-080, D-136).

    - If closed and unlogged with listing_date <= today + threshold_days: FAIL (urgent alert).
    - If closed and unlogged with listing_date > today + threshold_days: PASS with WARN.
    - A tentative cutoff alone requires confirmation and fails without a permanent record.
    - At a confirmed cutoff, record MISSED_FORWARD and FAIL. Later repeats warn.
    - If closed and unlogged with missing/invalid listing_date: attempt overview confirmation;
      if still unknown, FAIL (UNKNOWN_LISTING_DATE_UNSCORED) when >= 2 days past close or
      close_date is missing, else PASS with WARN.
    """
    from opi.discover import (
        confirm_listing_date_from_overview,
        reviewed_listing_date,
        get_today_ist,
        is_company_in_master,
        scored_offers, covered,
        load_master_companies,
        normalize_company_name,
    )

    if current_date is not None:
        today = current_date
    else:
        today = dt.datetime.strptime(get_today_ist(), "%Y-%m-%d").date()
    target_log = log_path or (ROOT_DIR / "predictions" / "prediction_log.csv")
    target_missed = missed_path or (ROOT_DIR / "predictions" / "missed_forward.csv")

    logged = scored_offers(target_log)
    master = load_master_companies()

    if candidates is None:
        try:
            from opi.discover import discover_ipos
            cands = discover_ipos(confirm_overview=False)
        except Exception as e:
            return False, f"Could not discover candidates: {e}", []
    else:
        cands = candidates

    if daily_audit and not cands:
        return False, "No candidates returned by coverage discovery", []

    urgent_issues: List[Dict[str, Any]] = []
    warnings: List[str] = []

    for cand in cands:
        comp = str(cand.get("company") or "").strip()
        if not comp:
            continue
        norm = normalize_company_name(comp)
        if norm in master or is_company_in_master(comp, master)[0]:
            continue

        raw_ld = str(cand.get("listing_date") or "").strip()[:10]
        raw_cd = str(cand.get("close_date") or "").strip()[:10]
        cand_status = str(cand.get("status") or "").strip()

        cd = _parse_iso_date(raw_cd)

        if cd == today and cand_status == "BIDDING_OPEN":
            warnings.append(f"[WARN] {comp} bidding still open on {raw_cd}.")
            continue
        # Check if bidding has closed before discarding missing/invalid listing_date (D-136)
        is_closed = (
            cand_status in ("CLOSED_UNLISTED", "LISTED", "UNKNOWN_LISTING_DATE")
            or (cd is not None and cd <= today)
        )
        if not is_closed:
            continue

        ld = _parse_iso_date(raw_ld)
        tentative = cand.get("listing_date_source") == "reviewed_schedule"
        if ld is None:
            overview_url = str(cand.get("overview_url") or "").strip()
            if overview_url:
                try:
                    resolved = confirm_listing_date_from_overview(overview_url)
                except Exception:
                    resolved = None
                if isinstance(resolved, dt.datetime):
                    ld = resolved.date()
                elif isinstance(resolved, dt.date):
                    ld = resolved
                elif isinstance(resolved, str):
                    ld = _parse_iso_date(resolved)
            if ld is None:
                ld = reviewed_listing_date(cand, today)
                tentative = ld is not None
            if ld is not None:
                raw_ld = ld.isoformat()

        if covered(logged, comp, raw_cd, raw_ld):
            continue

        if ld is None:
            if cd is None or (today - cd).days >= 2:
                age_detail = (
                    f"{(today - cd).days} days ago"
                    if cd is not None
                    else "close_date unknown"
                )
                urgent_issues.append({
                    "company": comp,
                    "close_date": raw_cd,
                    "listing_date": "",
                    "type": "UNKNOWN_LISTING_DATE_UNSCORED",
                    "message": (
                        f"{comp} bidding closed on {raw_cd or 'N/A'} ({age_detail}), "
                        "but listing_date is unknown and no FORWARD prediction row exists! Check schedule sources and parsing."
                    ),
                })
            else:
                warnings.append(
                    f"[WARN] {comp} bidding closed on {raw_cd} with missing listing_date; "
                    "awaiting listing date confirmation and forward scoring."
                )
            continue

        days_to_listing = (ld - today).days

        if days_to_listing <= 0 and tentative:
            urgent_issues.append({
                "company": comp,
                "close_date": raw_cd,
                "listing_date": raw_ld,
                "days_to_listing": days_to_listing,
                "type": "TENTATIVE_CUTOFF_UNCONFIRMED",
                "message": (f"{comp} has no forward prediction at the tentative cutoff ({raw_ld} IST). "
                            "Confirm the listing schedule before recording a miss."),
            })
        elif days_to_listing <= 0:
            # The scoring window ends at midnight IST, irrespective of actual trading.
            newly_recorded = record_missed_forward(
                company=comp,
                close_date=raw_cd or "N/A",
                listing_date=raw_ld,
                reason=f"No forward prediction before scheduled listing date {raw_ld}",
                missed_path=target_missed,
                read_only=daily_audit,
            )
            if newly_recorded or days_to_listing == 0:
                urgent_issues.append({
                    "company": comp,
                    "close_date": raw_cd,
                    "listing_date": raw_ld,
                    "days_to_listing": days_to_listing,
                    "type": "MISSED_FORWARD",
                    "message": f"{comp} missed the pre-listing cutoff ({raw_ld} IST) without a forward prediction; MISSED_FORWARD.",
                })
            else:
                warnings.append(
                    f"[WARN] {comp} missed the pre-listing cutoff ({raw_ld} IST); already recorded as MISSED_FORWARD."
                )
        elif days_to_listing <= threshold_days or daily_audit:
            # Daily operations also need to catch new failures outside the strict alert horizon.
            urgent_issues.append({
                "company": comp,
                "close_date": raw_cd,
                "listing_date": raw_ld,
                "days_to_listing": days_to_listing,
                "type": "IMPENDING_LISTING_UNSCORED",
                "tentative": tentative,
                "message": (f"{comp} bidding closed on {raw_cd}, "
                            f"{'tentative' if tentative else 'scheduled'} listing in {days_to_listing} days ({raw_ld}), "
                            "but no FORWARD prediction row exists!"),
            })
        else:
            # Listing is > threshold_days away: passes with a warning
            warnings.append(
                f"[WARN] {comp} bidding closed on {raw_cd}, listings in {days_to_listing} days ({raw_ld}); awaiting forward scoring."
            )

    if urgent_issues:
        lines = [f"Coverage alert: {len(urgent_issues)} closed unlogged IPO(s) require attention:"]
        for iss in urgent_issues:
            lines.append(f"  - [{iss['type']}] {iss['message']}")
        if warnings:
            lines.extend(warnings)
        return False, sanitize_text("\n".join(lines)), urgent_issues

    if warnings:
        return True, sanitize_text("\n".join(warnings)), []

    return True, "All closed IPOs have forward predictions or listings outside threshold.", []


def check_verify_extra(verify_script_path: Optional[Path] = None) -> Tuple[bool, str, List[str]]:
    """Check (f): Run scripts/verify_extra.py and report failing checks (D-086)."""
    script = verify_script_path or (ROOT_DIR / "scripts" / "verify_extra.py")
    res = subprocess.run(
        [sys.executable, str(script)],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
    )
    if res.returncode == 0:
        return True, "All verify_extra checks passed.", []

    output_lines = (res.stdout + res.stderr).splitlines()
    failing_lines = [
        line.strip() for line in output_lines
        if line.strip().startswith("[FAIL]") or line.strip().startswith("missing:")
    ]
    if not failing_lines:
        failing_lines = [line.strip() for line in output_lines if "FAIL" in line or "fail" in line]

    msg = f"verify_extra.py failed with exit code {res.returncode}:\n" + "\n".join(f"  {line}" for line in failing_lines)
    return False, sanitize_text(msg), failing_lines


def execute_keepalive_if_needed(dry_run: bool = False) -> Tuple[bool, str]:
    """Check keepalive: commit timestamp to predictions/heartbeat.txt if no commit in 30 days."""
    try:
        res = subprocess.run(
            ["git", "log", "-1", "--format=%ct"],
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            check=True,
        )
        last_commit_ts = int(res.stdout.strip())
    except Exception as e:
        return False, f"Could not determine last commit timestamp: {e}"

    now_ts = int(dt.datetime.now(dt.timezone.utc).timestamp())
    days_since_commit = (now_ts - last_commit_ts) / 86400.0

    if days_since_commit < KEEPALIVE_DAYS_THRESHOLD:
        return True, f"Repository active ({days_since_commit:.1f} days since last commit; threshold {KEEPALIVE_DAYS_THRESHOLD} days). Keepalive not needed."

    heartbeat_file = ROOT_DIR / "predictions" / "heartbeat.txt"
    heartbeat_content = (
        f"# OPI Keepalive Heartbeat\n"
        f"last_heartbeat: {dt.datetime.now(dt.timezone.utc).isoformat()}\n"
        f"reason: prevent GitHub Actions 60-day schedule pause\n"
    )

    if dry_run:
        return True, f"[DRY-RUN] Would update heartbeat.txt (last commit was {days_since_commit:.1f} days ago)."

    heartbeat_file.write_text(heartbeat_content, encoding="utf-8")

    try:
        subprocess.run(["git", "config", "user.name", "github-actions[bot]"], cwd=str(ROOT_DIR), check=True)
        subprocess.run(["git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"], cwd=str(ROOT_DIR), check=True)
        subprocess.run(["git", "add", "predictions/heartbeat.txt"], cwd=str(ROOT_DIR), check=True)
        subprocess.run(
            ["git", "commit", "-m", "chore(keepalive): automated repository heartbeat [skip ci]"],
            cwd=str(ROOT_DIR),
            check=True,
        )
        subprocess.run(["git", "pull", "--rebase"], cwd=str(ROOT_DIR), check=True)
        subprocess.run(["git", "push"], cwd=str(ROOT_DIR), check=True)
        return True, f"Keepalive commit generated and pushed ({days_since_commit:.1f} days since previous commit)."
    except Exception as e:
        return False, f"Failed to commit keepalive heartbeat: {e}"


def run_watchdog(
    max_hours: float = MAX_STALENESS_HOURS,
    dry_run: bool = False,
    skip_network_for_testing: bool = False,
) -> int:
    """Run all watchdog audits and return 0 on pass or 1 on failure."""
    print(f"\n{'='*78}")
    print(f"  OPI AUTOMATED WATCHDOG AUDIT")
    print(f"{'='*78}\n")

    failures: List[str] = []
    failing_check_names: List[str] = []

    # Check (a): Scheduled run freshness
    ok_a, msg_a = check_scheduled_run_freshness(max_hours=max_hours)
    print(f"Check (a) [Scheduled Run Freshness]: {'PASS' if ok_a else 'FAIL'}")
    print(f"  {msg_a}\n")
    if not ok_a:
        failures.append(f"Scheduled Run Staleness: {msg_a}")
        failing_check_names.append("check (a) scheduled run freshness")

    if not skip_network_for_testing:
        dispatch_ok, dispatch_message = check_notification_dispatch_freshness(max_hours=max_hours)
        print(f"Notification dispatch freshness: {dispatch_message}")
        if not dispatch_ok:
            failures.append(f"Notification dispatch freshness: {dispatch_message}")
            failing_check_names.append("notification dispatch freshness")

    # Check (b): Dashboard freshness
    if skip_network_for_testing:
        print("Check (b) [Dashboard Freshness]: SKIPPED (testing flag)\n")
    else:
        ok_b, msg_b = check_dashboard_freshness()
        print(f"Check (b) [Dashboard Freshness]: {'PASS' if ok_b else 'FAIL'}")
        print(f"  {msg_b}\n")
        if not ok_b:
            failures.append(f"Dashboard Staleness: {msg_b}")
            failing_check_names.append("check (b) dashboard freshness")

    # Check (c): OpenRouter free models
    if skip_network_for_testing:
        print("Check (c) [OpenRouter Free Models]: SKIPPED (testing flag)\n")
    else:
        ok_c, msg_c = check_openrouter_free_models()
        print(f"Check (c) [OpenRouter Free Models]: {'PASS' if ok_c else 'FAIL'}")
        print(f"  {msg_c}\n")
        if not ok_c:
            failures.append(f"OpenRouter Model Unavailability: {msg_c}")
            failing_check_names.append("check (c) openrouter free models")

    # Check (d): Missing listing outcomes (D-109: 3-7 days notice, Day 8+ hard failure)
    ok_d, msg_d, overdue_d = check_missing_outcomes()
    critical_overdue = [o for o in overdue_d if o.get("days_overdue", 0) > 7]
    is_pass_d = (not critical_overdue)
    print(f"Check (d) [Missing Listing Outcomes]: {'PASS' if is_pass_d else 'FAIL'}")
    print(f"  {msg_d}\n")
    if critical_overdue:
        crit_msg = "\n".join(f"  - {o['company']} (listed {o['listing_date']}, {o['days_overdue']} days ago)" for o in critical_overdue)
        failures.append(f"Critical Missing Listing Outcomes (> 7 days):\n{crit_msg}")
        failing_check_names.append("check (d) missing outcomes")
    elif overdue_d:
        print(f"  [D-109 NOTICE] {len(overdue_d)} outcome(s) pending review (3-7 days overdue); workflow continues.\n")

    # Check (e): Unlogged closing IPO coverage (D-080)
    if skip_network_for_testing:
        print("Check (e) [Unlogged Closing IPO Coverage]: SKIPPED (testing flag)\n")
    else:
        ok_e, msg_e, urgent_e = check_unlogged_closing_ipos()
        print(f"Check (e) [Unlogged Closing IPO Coverage]: {'PASS' if ok_e else 'FAIL'}")
        print(f"  {msg_e}\n")
        if not ok_e:
            failures.append(f"Unlogged Closing IPO Coverage: {msg_e}")
            failing_check_names.append("check (e) unlogged closing ipos")

    # Check (f): verify_extra.py guard (D-086)
    ok_f, msg_f, failing_f = check_verify_extra()
    print(f"Check (f) [Verification Extra Guard]: {'PASS' if ok_f else 'FAIL'}")
    print(f"  {msg_f}\n")
    if not ok_f:
        failures.append(f"Verification Extra Guard Failure:\n{msg_f}")
        failing_check_names.append("check (f) verify_extra")

    # Keepalive check
    ok_k, msg_k = execute_keepalive_if_needed(dry_run=dry_run)
    print(f"Keepalive Status: {'OK' if ok_k else 'WARN'}")
    print(f"  {msg_k}\n")
    if not ok_k:
        print(f"[WARN] Keepalive check encountered an issue: {msg_k}")

    print(f"{'='*78}")
    if failures:
        failed_step = failing_check_names[0] if failing_check_names else "Execution"
        print(f"FAILED_CHECK: {failed_step}")
        try:
            (ROOT_DIR / "watchdog_failed_step.txt").write_text(failed_step + "\n", encoding="utf-8")
        except Exception:
            pass
        print(f"SUMMARY: Watchdog FAILED with {len(failures)} issue(s):")
        for f in failures:
            print(f"  - {f}")
        return 1

    print("SUMMARY: Watchdog ALL CHECKS PASSED.")
    return 0


def _daily_coverage(run_id, urgent):
    """Classify current-run operational failures separately from strict coverage."""
    import csv
    from collections import Counter
    from opi.offer_terms import issuer_key
    from scripts.manage_alerts import closing_incidents

    with (ROOT_DIR / "predictions/run_log.csv").open(newline="", encoding="utf-8-sig") as stream:
        rows = [r for r in csv.DictReader(stream) if r["run_id"] == run_id]
    if (not rows or rows[0]["action"] != "START" or rows[-1]["action"] != "FINISH"
            or rows[0]["status"] != "STARTED" or rows[-1]["status"] != "SUCCESS"
            or [r["action"] for r in rows if r["action"] in ("START", "FINISH")] != ["START", "FINISH"]):
        raise ValueError("Incomplete or repeated daily run")
    start = dt.datetime.fromisoformat(rows[0]["timestamp"])
    if start.tzinfo is None:
        raise ValueError("Missing run timezone")
    decisions, failures = {}, []
    rejected, alerts = Counter(), set()
    for row in rows:
        status = row["status"]
        issuer = issuer_key(row["company"])
        if status == "REJECTED_FORWARD_VALIDATION" and row["action"] == "VALIDATE":
            rejected[issuer] += 1
        elif status == "MISSING_PRECLOSE_EVIDENCE" and row["action"] == "SCORE":
            details = json.loads(row["details"])
            if issuer in decisions or rejected[issuer] != 1:
                raise ValueError("Inconsistent rejection journal")
            decisions[issuer] = details
        elif status == "COVERAGE_ALERT":
            alerts.add(issuer)
        elif status in {"EMPTY_DISCOVERY", "SKIPPED_FETCH_BLOCKED", "OFFER_CAPTURE_FAILED",
                        "SKIPPED_SCORING_ERROR", "SKIPPED_MARKET_DATA_UNAVAILABLE",
                        "SKIPPED_INSUFFICIENT_SOURCES", "CLOSING_ALERT_FAILED", "FAILED"} or (
                row["action"] == "MARKET_EVIDENCE" and status.startswith("SKIPPED")):
            failures.append(sanitize_text(f"{row['company']}: {status}"))
    if rejected != Counter(decisions.keys()):
        failures.append("Forward validation failed outside a verified missing-terms decision")

    # A second discovery must not silently drop a runner alert or change its schedule.
    if (alerts | decisions.keys()) - {issuer_key(i["company"]) for i in urgent}:
        failures.append("Coverage changed since the daily runner. Recheck schedule and evidence.")
    incidents = closing_incidents() if decisions else {}
    seen = set()
    for gap in urgent:
        issuer = issuer_key(gap["company"])
        key = (issuer, gap["close_date"])
        expected = {k: gap.get(k) for k in ("close_date", "listing_date", "tentative")}
        incident = incidents.get(key)
        if (key not in seen and gap["type"] == "IMPENDING_LISTING_UNSCORED"
                and decisions.get(issuer) == expected and incident and incident[1] == "open"
                and incident[2] < start.replace(microsecond=0)):
            label = "tentative" if gap["tentative"] else "scheduled"
            warning = (f"TRACKED_UNSCORED #{incident[0]} {gap['company']} closed {gap['close_date']}, "
                       f"{label} listing {gap['listing_date']}. Missing pre-close evidence. No FORWARD row.")
            print("::warning::" + sanitize_text(warning).replace("%", "%25").replace("\n", "%0A").replace("\r", "%0D"))
        else:
            reason = ""
            if gap["type"] == "IMPENDING_LISTING_UNSCORED":
                if decisions.get(issuer) != expected:
                    reason = "No matching decision for this run and schedule."
                elif not incident:
                    reason = "No matching coverage incident."
                elif incident[1] != "open":
                    reason = f"Incident #{incident[0]} is closed."
                else:
                    reason = "New or ambiguous incident."
            failures.append(sanitize_text(f"[{gap['type']}] {gap['message']} {reason}"))
        seen.add(key)
    return failures


def run_overdue_and_coverage_check(
    log_path: Optional[Path] = None,
    candidates: Optional[List[Dict[str, Any]]] = None,
    missed_path: Optional[Path] = None,
    current_date: Optional[dt.date] = None,
    daily_run_id: Optional[str] = None,
) -> int:
    """Run overdue outcomes check and unlogged closing coverage check (D-095, D-109).

    D-109: Overdue outcomes between 3 and 7 days show a notice/dashboard banner,
    but do NOT fail the workflow. Day 8 or later (>7 days) triggers a hard failure.
    """
    print(f"\n{'='*78}")
    print("  OPI OVERDUE OUTCOMES & COVERAGE AUDIT")
    print(f"{'='*78}\n")

    failures: List[str] = []

    # Check overdue listing outcomes (>2 days post-listing)
    ok_d, msg_d, overdue_d = check_missing_outcomes(
        log_path=log_path, current_date=current_date, require_log=daily_run_id is not None)
    if not ok_d and not overdue_d:
        failures.append(msg_d)
    critical_overdue = [o for o in overdue_d if o.get("days_overdue", 0) > 7]

    print(f"Check [Missing Listing Outcomes]: {'FAIL' if critical_overdue or failures else 'PASS'}")
    print(f"  {msg_d}\n")
    if critical_overdue:
        crit_msg = "\n".join(f"  - {o['company']} (listed {o['listing_date']}, {o['days_overdue']} days ago)" for o in critical_overdue)
        failures.append(f"Critical Missing Listing Outcomes (> 7 days):\n{crit_msg}")
    elif overdue_d:
        print(f"  [D-109 NOTICE] {len(overdue_d)} outcome(s) pending review (3-7 days overdue); dashboard banner active, workflow continues.")

    # Check unlogged closing IPO coverage
    ok_e, msg_e, urgent_e = check_unlogged_closing_ipos(
        candidates=candidates,
        log_path=log_path,
        missed_path=missed_path,
        current_date=current_date,
        daily_audit=daily_run_id is not None,
    )
    print(f"Check [Unlogged Closing IPO Coverage]: {'PASS' if ok_e else 'FAIL'}")
    print(f"  {msg_e}\n")
    if daily_run_id is not None:
        try:
            failures.extend(_daily_coverage(daily_run_id, urgent_e))
        except (OSError, RuntimeError, ValueError, TypeError, KeyError) as exc:
            failures.append(f"Could not verify current daily journal or coverage incidents ({type(exc).__name__})")
    if not ok_e and (daily_run_id is None or not urgent_e):
        failures.append(f"Unlogged Closing IPO Coverage:\n{msg_e}")

    print(f"{'='*78}")
    if failures:
        print(f"SUMMARY: Overdue & Coverage Audit FAILED with {len(failures)} alert(s):")
        for f in failures:
            print(f"  - {f}")
        return 1

    if not ok_e:
        print("SUMMARY: Daily operations completed with unresolved coverage warnings. Strict coverage FAILED.")
        return 0
    print("SUMMARY: Overdue & Coverage Audit ALL CHECKS PASSED.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="OPI Watchdog and Freshness Auditor")
    parser.add_argument("--max-hours", type=float, default=MAX_STALENESS_HOURS, help="Maximum allowed staleness in hours")
    parser.add_argument("--dry-run", action="store_true", help="Do not commit keepalive heartbeat")
    parser.add_argument("--skip-network-for-testing", action="store_true", help="Skip remote network checks during offline testing")
    parser.add_argument("--check-overdue-and-coverage", action="store_true", help="Audit overdue listing outcomes and unlogged closing coverage only")
    parser.add_argument("--daily-run-id", help="Classify the matching journal after the daily data commit")
    args = parser.parse_args()

    if args.check_overdue_and_coverage:
        if args.daily_run_id is not None:
            expected = f"daily_{os.getenv('GITHUB_RUN_ID')}_{os.getenv('GITHUB_RUN_ATTEMPT')}"
            if args.daily_run_id != expected:
                print("Daily audit requires the current workflow run and attempt.")
                return 1
        return run_overdue_and_coverage_check(daily_run_id=args.daily_run_id)

    return run_watchdog(
        max_hours=args.max_hours,
        dry_run=args.dry_run,
        skip_network_for_testing=args.skip_network_for_testing,
    )


if __name__ == "__main__":
    sys.exit(main())
