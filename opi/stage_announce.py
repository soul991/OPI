"""
Stage 'announce' alert runner for OPI.
Discovers upcoming and open Mainboard IPOs, formats standardized announcements,
and delivers notifications via Telegram with deduplication.
"""

import logging
import math
import os
import re
from typing import Any, Dict, List, Optional

import requests

from opi.alert_state import already_sent, claim_alert, record_alert_sent
from opi.discover import discover_ipos
from opi.ingest import DEFAULT_HEADERS, parse_chittorgarh_overview
from opi.net_guard import NetworkGuardError, SAFE_UI_NET_ERROR, guarded_get
from opi.notify import send_telegram, stage_route
from opi.validate import validate_mainboard_issue_class

logger = logging.getLogger(__name__)


def _is_missing(val: Any) -> bool:
    """Return True if val is None, NaN, empty/whitespace, or a TBD placeholder."""
    if val is None:
        return True
    if isinstance(val, float) and math.isnan(val):
        return True
    cleaned = str(val).strip().lstrip("₹").strip()
    return not cleaned or cleaned.upper() in ("TBD", "NONE", "NAN")


def _first_present(*values: Any) -> Any:
    """Return the first non-missing value (preserving 0 and 0.0), or None."""
    for val in values:
        if not _is_missing(val):
            return val
    return None


def _format_pct(val: Any) -> str:
    """Format a percentage value as '<val>%' (rendering 0/0.0 as '0.0%') or 'TBD'."""
    if _is_missing(val):
        return "TBD"
    if isinstance(val, (int, float)) and not isinstance(val, bool) and val == 0:
        return "0.0%"
    cleaned = str(val).strip().rstrip("%").strip()
    if cleaned == "0":
        return "0.0%"
    return f"{cleaned}%"


def _format_exchange(val: Any) -> str:
    """Format exchange code for display, mapping 'BOTH' to 'NSE / BSE'."""
    if _is_missing(val):
        return "TBD"
    cleaned = str(val).strip()
    if cleaned.upper() == "BOTH":
        return "NSE / BSE"
    return cleaned


def _compute_min_bid(price_val: Any, lot_val: Any) -> str:
    """Compute formatted minimum bid amount from upper price band and lot size."""
    if _is_missing(price_val) or _is_missing(lot_val):
        return "TBD"
    price_clean = str(price_val).replace("₹", "").replace(",", "")
    lot_clean = str(lot_val).replace("₹", "").replace(",", "")
    price_nums = re.findall(r"\d+(?:\.\d+)?", price_clean)
    lot_nums = re.findall(r"\d+(?:\.\d+)?", lot_clean)
    if not price_nums or not lot_nums:
        return "TBD"
    try:
        upper_price = float(price_nums[-1])
        lots = int(float(lot_nums[0]))
        if upper_price <= 0 or lots <= 0:
            return "TBD"
        return f"₹{round(upper_price * lots):,}"
    except (ValueError, TypeError):
        return "TBD"


def format_announce_message(cand: Dict[str, Any]) -> str:
    """Format standardized Telegram announcement message per Phase 21 preregistration."""
    company_raw = cand.get("company")
    company = str(company_raw).strip() if not _is_missing(company_raw) else "Unknown Company"

    open_raw = _first_present(cand.get("open_date"))
    open_date = str(open_raw).strip() if open_raw is not None else "TBD"
    close_raw = _first_present(cand.get("close_date"))
    close_date = str(close_raw).strip() if close_raw is not None else "TBD"
    listing_raw = _first_present(cand.get("listing_date"))
    listing_date = str(listing_raw).strip() if listing_raw is not None else "TBD"

    price_raw = _first_present(cand.get("price_band"), cand.get("issue_price"))
    if price_raw is not None:
        price_display = f"₹{str(price_raw).strip().lstrip('₹').strip()}"
    else:
        price_display = "TBD"

    lot_raw = _first_present(cand.get("lot_size"))
    lot_size = str(lot_raw).strip() if lot_raw is not None else "TBD"

    issue_size_raw = _first_present(cand.get("issue_size_cr"), cand.get("issue_size"))
    if issue_size_raw is not None:
        size_clean = str(issue_size_raw).strip().lstrip("₹").strip()
        issue_size_display = f"₹{size_clean}" if size_clean.lower().endswith("cr") else f"₹{size_clean} Cr"
    else:
        issue_size_display = "TBD"

    fresh_display = _format_pct(_first_present(cand.get("fresh_pct"), cand.get("fresh_issue_pct")))
    ofs_display = _format_pct(_first_present(cand.get("ofs_pct")))
    exchange = _format_exchange(cand.get("exchange"))

    min_bid = _compute_min_bid(price_raw, lot_raw)

    msg = (
        f"📢 OPI Announcement: {company}\n\n"
        f"  • Price Band / Price: {price_display}\n"
        f"📅 Issue Schedule:\n"
        f"  • Bidding Opens: {open_date}\n"
        f"  • Bidding Closes: {close_date}\n"
        f"  • Listing Date: {listing_date}\n"
        f"💰 Issue Structure:\n"
        f"  • Lot Size: {lot_size} shares (Minimum Bid: {min_bid})\n"
        f"  • Issue Size: {issue_size_display} (Fresh: {fresh_display}, OFS: {ofs_display})\n"
        f"🏢 Exchange: {exchange}\n\n"
        f"ℹ️ First-look notice. Full PREVIEW analysis will be delivered on close date at 11:45 AM IST.\n"
        f"Decision aid only, not financial advice."
    )
    return msg


def _needs_overview_enrichment(cand: Dict[str, Any]) -> bool:
    """Return True if any core issue structure field is missing, empty, or 'TBD'."""
    return (
        _first_present(cand.get("price_band"), cand.get("issue_price")) is None
        or _is_missing(cand.get("lot_size"))
        or _first_present(cand.get("issue_size_cr"), cand.get("issue_size")) is None
        or _first_present(cand.get("fresh_pct"), cand.get("fresh_issue_pct")) is None
        or _is_missing(cand.get("ofs_pct"))
    )


def _merge_overview_fields(cand: Dict[str, Any], parsed: Dict[str, Any]) -> Dict[str, Any]:
    """Merge parsed overview fields into a shallow copy of cand without overwriting explicit values."""
    merged = dict(cand)

    if _first_present(merged.get("price_band"), merged.get("issue_price")) is None:
        if not _is_missing(parsed.get("price_band")):
            merged["price_band"] = parsed["price_band"]
        if not _is_missing(parsed.get("issue_price")):
            merged["issue_price"] = parsed["issue_price"]

    if _is_missing(merged.get("lot_size")) and not _is_missing(parsed.get("lot_size")):
        merged["lot_size"] = parsed["lot_size"]

    if _first_present(merged.get("issue_size_cr"), merged.get("issue_size")) is None:
        if not _is_missing(parsed.get("issue_size_cr")):
            merged["issue_size_cr"] = parsed["issue_size_cr"]

    if _is_missing(merged.get("fresh_pct")):
        if not _is_missing(merged.get("fresh_issue_pct")):
            merged["fresh_pct"] = merged["fresh_issue_pct"]
        elif not _is_missing(parsed.get("fresh_issue_pct")):
            merged["fresh_issue_pct"] = parsed["fresh_issue_pct"]
            merged["fresh_pct"] = parsed["fresh_issue_pct"]

    if _is_missing(merged.get("ofs_pct")) and not _is_missing(parsed.get("ofs_pct")):
        merged["ofs_pct"] = parsed["ofs_pct"]

    if _is_missing(merged.get("exchange")) and not _is_missing(parsed.get("exchange")):
        merged["exchange"] = parsed["exchange"]

    return merged


def _enrich_candidate_from_overview(cand: Dict[str, Any], company: str) -> Dict[str, Any]:
    """Fetch and merge Chittorgarh overview HTML for candidates lacking structure fields."""
    overview_url = str(cand.get("overview_url") or "").strip()
    if not overview_url or not _needs_overview_enrichment(cand):
        return dict(cand)

    try:
        resp = guarded_get(overview_url, headers=DEFAULT_HEADERS, timeout=15, getter=requests.get)
        if resp.status_code != 200:
            logger.warning(
                f"Overview fetch returned HTTP {resp.status_code} for {company}: {overview_url}"
            )
            return dict(cand)
        parsed = parse_chittorgarh_overview(resp.text)
        return _merge_overview_fields(cand, parsed)
    except NetworkGuardError:
        logger.warning(f"Overview fetch blocked for {company}: {SAFE_UI_NET_ERROR}")
        return dict(cand)
    except Exception as exc:
        logger.warning(f"Overview fetch failed for {company} ({overview_url}): {exc}")
        return dict(cand)


def run_announce_stage(
    candidates: Optional[List[Dict[str, Any]]] = None,
    dry_run: bool = False,
    run_id: Optional[str] = None,
    alerts_csv: Optional[Any] = None,
) -> List[Dict[str, Any]]:
    """
    Run announce stage: find eligible Mainboard IPOs, filter duplicates, send alerts.
    """
    route = stage_route("announce", dry_run)
    if candidates is None:
        if os.environ.get("OPI_OFFLINE") == "1" or os.environ.get("PYTEST_CURRENT_TEST"):
            raw_candidates = []
        else:
            raw_candidates = discover_ipos()
    else:
        raw_candidates = candidates

    sent_alerts: List[Dict[str, Any]] = []

    for cand in raw_candidates:
        company = str(cand.get("company") or "").strip()
        close_date = str(cand.get("close_date") or "").strip()
        listing_date = str(cand.get("listing_date") or "").strip()
        status = str(cand.get("status") or "").upper()

        # Inclusions: Mainboard only, UPCOMING or BIDDING_OPEN, must have valid dates
        if not company or not close_date:
            continue
        eligible, _ = validate_mainboard_issue_class(cand)
        if not eligible:
            continue
        if status in ("LISTED", "SKIPPED_ALREADY_LISTED", "CLOSED_UNLISTED"):
            continue
        if status not in ("UPCOMING", "BIDDING_OPEN"):
            continue

        # Check idempotency
        if already_sent(company, close_date, "announce", csv_path=alerts_csv):
            logger.info(f"Skipping {company} (close {close_date}): announce alert already sent.")
            continue

        enriched_cand = _enrich_candidate_from_overview(cand, company)
        message_text = format_announce_message(enriched_cand)

        if not dry_run and not claim_alert(company, "announce", alerts_csv):
            continue
        success = send_telegram(message_text, dry_run=dry_run, **route)
        if success:
            if not dry_run:
                record_alert_sent(
                    company=company,
                    close_date=close_date,
                    listing_date=listing_date,
                    alert_type="announce",
                    stage="announce",
                    text=message_text,
                    run_id=run_id,
                    csv_path=alerts_csv,
                )
                sent_alerts.append({"company": company, "close_date": close_date, "status": "SENT"})
                logger.info(f"Announce alert delivered for {company}.")
            else:
                sent_alerts.append({"company": company, "close_date": close_date, "status": "DRY_RUN"})
                logger.info(f"[DRY RUN] Announce alert simulated for {company}.")
        else:
            raise RuntimeError(f"Failed to deliver announce alert for {company}.")

    return sent_alerts
