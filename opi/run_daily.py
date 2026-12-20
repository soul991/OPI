"""Daily automated forward test runner for OPI.

Usage:
    python -m opi.run_daily [--dry-run]
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from datetime import datetime, date
from pathlib import Path
import pandas as pd

from scripts.manage_alerts import report_unscored_closing
from opi.offer_terms import capture, issuer_key
from opi.discover import scored_offers, covered, discover_ipos, is_company_in_master, get_today_ist
from opi.ingest import ScheduleConflict
from opi.validate import validate_timing_and_leakage, validate_ipo_features
from opi.score import score_ipo
from opi.log import append_prediction_log, append_run_log, get_write_timestamp, LOG_PATH, RUN_LOG_PATH
from opi.actuals import execute_two_tier_outcome_chain
from opi.report import render_dashboard_html
from opi.notify import sanitize_text

ROOT_DIR = Path(__file__).resolve().parents[1]


def _outcome_diagnostic(outcome):
    """Report only compact, selected fields; raw provider payloads stay in evidence."""
    status = outcome.get("status")
    if not isinstance(status, str) or not re.fullmatch(r"[A-Z0-9_]{3,50}", status):
        status = "UNKNOWN_OUTCOME_STATUS"
    reason = outcome.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        return status, "No outcome diagnostic available; check the evidence."
    if re.search(r"<(?:!doctype\b|/?[A-Z][A-Z0-9:-]*(?:\s|>|/))", reason, re.IGNORECASE):
        return status, "Provider returned markup; check the saved pending evidence."
    secrets = [os.environ.get(key, "") for key in (
        "OPENROUTER_API_KEY", "GH_TOKEN", "GITHUB_TOKEN", "TELEGRAM_BOT_TOKEN"
    )]
    reason = " ".join(sanitize_text(reason, secrets).split())
    return status, reason[:350]


def _alert_unscored_closings(candidates, log_path, run_log_path, run_id):
    if not candidates or os.environ.get("OPI_REPORT_UNSCORED_CLOSINGS") != "true":
        return
    scored = scored_offers(log_path)
    sent = set()
    if run_log_path.exists():
        with run_log_path.open(newline="", encoding="utf-8-sig") as stream:
            for row in csv.DictReader(stream):
                if row["status"] == "CLOSING_ALERT_SENT":
                    sent.add((issuer_key(row["company"]), row["details"]))
    failures = []
    for company, closing, listing in candidates:
        key = (issuer_key(company), "close=" + closing)
        # Older rows store only listing. On revision consult the remote issue
        # body for its close date before creating anything.
        if covered(scored, company, closing, listing) or key in sent or (key[0], listing) in sent:
            continue
        if not validate_timing_and_leakage(closing, listing, get_write_timestamp())[0]:
            continue
        try:
            delivered = report_unscored_closing(company, closing, listing)
        except (RuntimeError, ValueError, OSError):
            delivered = False
            failures.append(company)
        status = "CLOSING_ALERT_SENT" if delivered else "CLOSING_ALERT_FAILED"
        append_run_log(run_id, "ALERT", company, status, key[1], run_log_path=run_log_path)
        if delivered:
            sent.add(key)
    if failures:
        raise RuntimeError("Could not verify missing-forecast issues for " + ", ".join(failures))


def run_daily_forward_test(dry_run: bool = False, log_path: Optional[Path] = None, run_log_path: Optional[Path] = None, missed_path: Optional[Path] = None):
    """Execute the daily forward test pipeline with automated Mainboard discovery."""
    run_id = os.environ.get("OPI_DAILY_RUN_ID") or f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    target_log = Path(log_path) if log_path else LOG_PATH
    target_run_log = Path(run_log_path) if run_log_path else RUN_LOG_PATH
    print(f"\n{'='*78}")
    print(f"  OPI DAILY AUTOMATED FORWARD TEST [{run_id}] {'(DRY RUN)' if dry_run else ''}")
    print(f"{'='*78}")

    if not dry_run:
        append_run_log(run_id, "START", "ALL", "STARTED", f"dry_run={dry_run}", run_log_path=target_run_log)
    else:
        print(f"[DRY RUN] Operation started with run_id={run_id}")

    # 1. Automated Candidate Discovery (Mainboard only)
    print("\n[Step 1] Running Mainboard IPO discovery...")
    discovered = []
    try:
        discovered = discover_ipos()
        if not discovered and not dry_run:
            append_run_log(run_id, "DISCOVERY", "ALL", "EMPTY_DISCOVERY", run_log_path=target_run_log)
        print(f"Discovered {len(discovered)} Mainboard candidate(s).")
    except Exception as e:
        print(f"Discovery warning (fetch blocked or network issue): {e}")
        if not dry_run:
            append_run_log(run_id, "DISCOVERY", "ALL", "SKIPPED_FETCH_BLOCKED", str(e), run_log_path=target_run_log)

    # Also check if manual new_ipo.csv has any rows
    candidate_path = ROOT_DIR / "new_ipo.csv"
    if candidate_path.exists():
        try:
            cand_df = pd.read_csv(candidate_path)
            for _, r in cand_df.iterrows():
                row_dict = r.to_dict()
                if row_dict.get("company") and not any(d["company"] == row_dict["company"] for d in discovered):
                    row_dict["status"] = "MANUAL_INPUT"
                    discovered.append(row_dict)
        except Exception as e:
            print(f"Error reading new_ipo.csv: {e}")

    log_path = target_log
    scored = scored_offers(log_path)
    attempted = set()
    closing_candidates = []
    for cand in discovered:
        company = str(cand.get("company", "UNKNOWN"))
        cand_status = cand.get("status", "UNKNOWN")
        close_date = str(cand.get("close_date", ""))
        listing_date = str(cand.get("listing_date", ""))

        in_master, _ = is_company_in_master(company)
        reviewed_schedule = cand.get("listing_date_source") == "reviewed_schedule"
        if reviewed_schedule and not dry_run:
            append_run_log(run_id, "DISCOVERY", company, "REVIEWED_LISTING_SCHEDULE",
                           f"Tentative NSE/BSE date {listing_date} from Zerodha and Anand Rathi (#72)",
                           run_log_path=target_run_log)
        if cand_status == "TENTATIVE_CUTOFF_UNCONFIRMED":
            reason = f"Tentative cutoff {listing_date} reached. Confirm schedule before classifying a miss."
            print(f"\nCandidate: {company} | {reason}")
            if not dry_run:
                append_run_log(run_id, "DISCOVERY", company, cand_status, reason, run_log_path=target_run_log)
            continue
        if in_master or cand_status == "LISTED":
            reason = "Company in ipo_master or scheduled listing cutoff reached"
            print(f"\nCandidate: {company} | Status: ALREADY_LISTED. {reason}")
            if not dry_run:
                append_run_log(
                    run_id, "DISCOVERY", company, "SKIPPED_ALREADY_LISTED",
                    reason, run_log_path=target_run_log,
                )
            continue

        if listing_date:
            try:
                l_dt = datetime.strptime(listing_date[:10], "%Y-%m-%d").date()
                today_ist_dt = datetime.strptime(get_today_ist(), "%Y-%m-%d").date()
                if l_dt <= today_ist_dt:
                    print(f"\nCandidate: {company} | Listing date {listing_date} is on or before today.")
                    if not dry_run:
                        append_run_log(
                            run_id, "DISCOVERY", company, "SKIPPED_ALREADY_LISTED",
                            f"Listing date {listing_date} is on or before today"
                        , run_log_path=target_run_log)
                    continue
            except Exception:
                pass

        if not dry_run and cand_status in ("BIDDING_OPEN", "UPCOMING", "UNKNOWN_LISTING_DATE") and cand.get("overview_url"):
            try:
                capture(company, close_date, cand["overview_url"])
            except Exception as exc:
                append_run_log(run_id, "INGEST", company, "OFFER_CAPTURE_FAILED",
                               type(exc).__name__, run_log_path=target_run_log)

        if cand_status == "UNKNOWN_LISTING_DATE" or not listing_date:
            print(f"\nCandidate: {company} | Status: UNKNOWN_LISTING_DATE.")
            if not dry_run:
                append_run_log(
                    run_id, "DISCOVERY", company, "SKIPPED_UNKNOWN_LISTING_DATE",
                    "Listing date missing or unknown; cannot score"
                , run_log_path=target_run_log)
            continue

        if cand_status == "BIDDING_OPEN":
            print(f"\nCandidate: {company} | Status: BIDDING_OPEN")
            print(f"  Bidding closes on {close_date}. Forward prediction deferred until bidding concludes.")
            if not dry_run:
                append_run_log(
                    run_id, "DISCOVERY", company, "SKIPPED_BIDDING_OPEN",
                    f"Bidding window open until {close_date}; score only post-close"
                , run_log_path=target_run_log)
            continue

        offer = (issuer_key(company), close_date)
        if covered(scored, company, close_date, listing_date) or offer in attempted:
            print(f"\nCandidate: {company} | Status: ALREADY_LOGGED in prediction_log.csv.")
            continue

        if cand_status in ("CLOSED_UNLISTED", "MANUAL_INPUT"):
            print(f"\nCandidate: {company} | Status: {cand_status} (Close: {close_date}, Listing: {listing_date})")

            attempted.add(offer)
            closing_candidates.append((company, close_date, listing_date))
            # Validate timing and leakage before scoring
            is_valid_timing, timing_issues = validate_timing_and_leakage(
                close_date_str=close_date,
                listing_date_str=listing_date,
                scored_at_str=get_write_timestamp(),
                notes=str(cand.get("notes") or ""),
                gmp_as_of_date_str=cand.get("gmp_as_of_date"),
            )
            if not is_valid_timing:
                reason = "; ".join(timing_issues)
                print(f"  Timing/leakage validation failed for {company}: {reason}")
                if not dry_run:
                    append_run_log(run_id, "VALIDATE", company, "REJECTED_FORWARD_VALIDATION", reason, run_log_path=target_run_log)
                continue

            # Ready for forward scoring if detailed URLs are available
            overview_url = cand.get("overview_url")
            sub_url = cand.get("sub_url")
            gmp_url = cand.get("gmp_url")
            if not gmp_url:
                try:
                    from opi.gmp import discover_gmp_url
                    gmp_url = discover_gmp_url(company, allow_network=True)
                except Exception:
                    pass

            if not overview_url or not sub_url:
                print(f"  Insufficient evidence URLs for automated scoring of {company}. Marking SKIPPED_INSUFFICIENT_SOURCES.")
                if not dry_run:
                    append_run_log(run_id, "INGEST", company, "SKIPPED_INSUFFICIENT_SOURCES", "Overview or subscription URL missing", run_log_path=target_run_log)
                continue

            from scripts.score_ipo import MarketDataUnavailable, MissingPrecloseEvidence, score_and_log_ipo
            try:
                # Score candidate
                score_and_log_ipo(
                    company=company,
                    listing_date=listing_date,
                    close_date=close_date,
                    open_date=cand.get("open_date"),
                    overview_url=overview_url,
                    sub_url=sub_url,
                    gmp_url=gmp_url,
                    # Reject any contrary exchange parsed during fresh ingestion.
                    proposed_values={"exchange": "BOTH"} if reviewed_schedule else None,
                    dry_run=dry_run,
                    log_path=target_log,
                    run_log_path=target_run_log,
                    run_id=run_id,
                )
            except MissingPrecloseEvidence as err:
                print(f"  {company}: {err}")
                if not dry_run:
                    details = json.dumps(dict(close_date=close_date, listing_date=listing_date,
                                              tentative=reviewed_schedule), sort_keys=True)
                    append_run_log(run_id, "SCORE", company, "MISSING_PRECLOSE_EVIDENCE",
                                   details, run_log_path=target_run_log)
            except ScheduleConflict as err:
                # A conflicting fresh schedule invalidates this alert target too.
                closing_candidates.pop()
                print(f"  Schedule conflict for {company}: {err}")
                if not dry_run:
                    append_run_log(run_id, "SCORE", company, "SKIPPED_SCORING_ERROR", str(err), run_log_path=target_run_log)
            except MarketDataUnavailable as mdu_err:
                print(f"  Market data unavailable for {company} (already logged): {mdu_err}")
            except Exception as score_err:
                print(f"  Scoring failed for {company}: {score_err}")
                if not dry_run:
                    append_run_log(run_id, "SCORE", company, "SKIPPED_SCORING_ERROR", str(score_err), run_log_path=target_run_log)

    if not dry_run:
        _alert_unscored_closings(closing_candidates, target_log, target_run_log, run_id)

    # 2. Check for pending forward IPOs needing actuals (D-066, D-068, D-069)
    print("\n[Step 2] Checking pending forward listings for outcome updates...")
    if target_log.exists():
        log_df = pd.read_csv(target_log)
        pending = log_df[(log_df["status"] == "FORWARD") & (log_df["actual_gain_pct"].isna())]
        for _, r in pending.iterrows():
            comp_name = r["company"]
            try:
                l_date = pd.to_datetime(r["listing_date"]).date()
            except Exception:
                continue

            print(f"  - Checking {comp_name} (listing date: {l_date})...")
            if dry_run:
                print(f"    [DRY RUN] Would execute two-tier outcome chain for {comp_name}")
                continue

            outcome_res = execute_two_tier_outcome_chain(
                company=comp_name,
                log_path=target_log,
            )
            st, reason = _outcome_diagnostic(outcome_res)
            if st == "RECORDED":
                price = outcome_res.get("official_opening_price")
                gain = outcome_res.get("actual_gain_pct")
                tier = outcome_res.get("tier")
                print(f"    SUCCESS: Recorded outcome for {comp_name}: ₹{price} (gain: {gain}%) via {tier}")
                append_run_log(
                    run_id, "ACTUALS", comp_name, "RECORDED",
                    f"Recorded opening price ₹{price} via {tier}",
                    run_log_path=target_run_log,
                )
            elif st == "SKIPPED_MARKET_IN_PROGRESS":
                print(f"    In progress: {reason}")
            elif st == "SKIPPED_ALREADY_RECORDED":
                print(f"    Already recorded: {comp_name}")
            elif st == "PENDING_REVIEW":
                print(f"    PENDING_REVIEW: {reason}")
                append_run_log(
                    run_id, "ACTUALS", comp_name, "PENDING_REVIEW",
                    reason,
                    run_log_path=target_run_log,
                )
            elif st in ("SKIPPED_FETCH_FAILED", "SKIPPED_NO_MATCH"):
                print(f"    {st}: {reason}")
                append_run_log(
                    run_id, "ACTUALS", comp_name, st,
                    reason,
                    run_log_path=target_run_log,
                )
            else:
                print(f"    {st}: {reason}")
                append_run_log(
                    run_id, "ACTUALS", comp_name, "SKIPPED_FETCH_FAILED",
                    f"{st}: {reason}",
                    run_log_path=target_run_log,
                )

    # 2b. Market evidence for listed dates (D-085)
    print("\n[Step 2b] Ensuring market evidence for listed dates (D-085)...")
    from opi.market import ensure_market_evidence_for_listed_dates
    m_res = ensure_market_evidence_for_listed_dates(
        log_path=target_log,
        save=(not dry_run),
        run_id=run_id if not dry_run else None,
    )
    print(f"  Market evidence status: {m_res.get('status', 'OK')} (needed: {len(m_res.get('needed_dates', []))}, recorded: {len(m_res.get('recorded', []))}, skipped: {len(m_res.get('skipped', []))})")

    # 3. Regenerate dashboard and pre-listing predictions list (D-079)
    if not dry_run:
        dashboard_path = render_dashboard_html()
        from opi.report import PRE_LISTING_MD_PATH
        print(f"\n[Step 3] Dashboard updated at: {dashboard_path}")
        print(f"         Pre-listing predictions list updated at: {PRE_LISTING_MD_PATH}")
    else:
        print("\n[Step 3] [DRY RUN] Dashboard update skipped in dry-run mode.")
    # 4. Check for overdue unrecorded listing outcomes (D-067, D-095)
    print("\n[Step 4] Checking for overdue unrecorded listing outcomes (D-067, D-095)...")
    from scripts.watchdog import check_missing_outcomes
    ok_d, msg_d, overdue = check_missing_outcomes(log_path=target_log, run_log_path=target_run_log)
    print(f"  {msg_d}")
    if not ok_d:
        for item in overdue:
            if not dry_run:
                append_run_log(
                    run_id, "ALERT", item["company"], "MISSING_OUTCOME_ALERT",
                    f"Listed {item['listing_date']} ({item['days_overdue']}d ago) missing outcome: {item['last_reason']}", run_log_path=target_run_log
                )
        print(f"  [ALERT] Overdue listing outcome(s) missing (> 2 days since listing):\n{msg_d}")

    # 5. Check for unlogged closing IPO coverage (D-080, D-095)
    print("\n[Step 5] Checking for unlogged closing IPO coverage (D-080, D-095)...")
    from scripts.watchdog import check_unlogged_closing_ipos
    ok_e, msg_e, urgent_e = check_unlogged_closing_ipos(candidates=discovered, log_path=target_log, missed_path=missed_path)
    print(f"  {msg_e}")
    if not ok_e:
        for item in urgent_e:
            if not dry_run:
                append_run_log(
                    run_id, "ALERT", item["company"], "COVERAGE_ALERT",
                    item["message"]
                , run_log_path=target_run_log)
        print(f"  [ALERT] Unlogged closing IPO coverage alert:\n{msg_e}")

    if not dry_run:
        append_run_log(run_id, "FINISH", "ALL", "SUCCESS", run_log_path=target_run_log)
    print(f"\n{'='*78}\n")



def main():
    parser = argparse.ArgumentParser(description="OPI Automated Daily Forward Test Runner")
    parser.add_argument("--dry-run", action="store_true", help="Run discovery and scoring without writing to log")
    args = parser.parse_args()
    run_daily_forward_test(dry_run=args.dry_run)


if __name__ == "__main__":
    main()
