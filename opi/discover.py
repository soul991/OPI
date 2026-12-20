"""Mainboard IPO discovery module.

Discovers active, upcoming, and closed-unlisted Mainboard IPOs from official/aggregator
sources. Enforces inclusion criteria (Mainboard equity only; excludes SME, FPO, rights issues, InvITs and REITs).
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import math
import os
import re
import sys
from datetime import datetime, date
from pathlib import Path
from typing import List, Dict, Any, Optional
import pandas as pd
import requests
from bs4 import BeautifulSoup

from opi.ingest import normalize_url, overview_listing_dates, resolve_verified_cached_snapshot, url_cache_hash
from opi.net_guard import NetworkGuardError, SAFE_UI_NET_ERROR, guarded_get
from opi.validate import validate_mainboard_issue_class, validate_timing_and_leakage
from opi.offer_terms import issuer_key

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}
DISCOVERY_URL = "https://www.chittorgarh.com/ipo/ipo_dashboard.asp"


def get_today_ist() -> str:
    """Return today's date in IST (YYYY-MM-DD)."""
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%Y-%m-%d")
    except Exception:
        return date.today().strftime("%Y-%m-%d")


def normalize_company_name(name: str) -> str:
    """Normalize company name ignoring legal/regional suffixes, punctuation, and extra spaces."""
    s = str(name).lower()
    s = s.replace("&", " and ")
    s = re.sub(r"\(.*?\)", "", s)
    s = re.sub(r"['\"’`]", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    s = re.sub(r"\b(limited|ltd|pvt|private|india|co|corp|corporation)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def load_master_companies() -> dict[str, dict[str, Any]]:
    """Load normalized company lookup map from data/ipo_master.csv."""
    master_path = ROOT_DIR / "data" / "ipo_master.csv"
    lookup: dict[str, dict[str, Any]] = {}
    if master_path.exists():
        try:
            df = pd.read_csv(master_path)
            for _, row in df.iterrows():
                comp = str(row.get("company", ""))
                norm = normalize_company_name(comp)
                if norm:
                    lookup[norm] = {
                        "company": comp,
                        "listing_date": str(row.get("listing_date", "")),
                        "issue_price": str(row.get("issue_price", "")),
                        "listing_price": str(row.get("listing_price", "")),
                    }
        except Exception:
            pass
    return lookup


def scored_offers(path):
    """Use one coverage definition for retries, incident reporting and the audit."""
    result = {}
    if not path.exists():
        return result
    with path.open(newline="", encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            if row.get("status") != "FORWARD":
                continue
            try:
                if (row.get("company") and row.get("close_date") and row.get("listing_date")
                        and math.isfinite(float(row["pred_gain_pct"])) and row["scored_at"]
                        and validate_timing_and_leakage(row["close_date"], row["listing_date"],
                                                        row["scored_at"], row.get("notes", ""))[0]):
                    result[issuer_key(row["company"]), row["close_date"]] = row
            except (KeyError, TypeError, ValueError):
                continue
    return result


def covered(offers, company, closing, listing):
    row = offers.get((issuer_key(company), closing))
    return bool(row and (not listing or validate_timing_and_leakage(
        closing, listing, row["scored_at"])[0]))


def load_logged_companies(log_path: Optional[Path] = None) -> dict[str, dict[str, Any]]:
    """Load normalized company lookup map from predictions/prediction_log.csv."""
    target_path = log_path or (ROOT_DIR / "predictions" / "prediction_log.csv")
    return {issuer_key(row["company"]): row for row in scored_offers(target_path).values()}


def is_company_in_master(
    name: str,
    master_lookup: Optional[dict[str, dict[str, Any]]] = None,
) -> tuple[bool, Optional[dict[str, Any]]]:
    """Check if company exists in data/ipo_master.csv with flexible normalized matching."""
    if master_lookup is None:
        master_lookup = load_master_companies()
    n = normalize_company_name(name)
    if not n:
        return False, None
    if n in master_lookup:
        return True, master_lookup[n]
    for norm_m, info in master_lookup.items():
        if n == norm_m:
            return True, info
        if len(n) >= 5 and len(norm_m) >= 5:
            if n.startswith(norm_m + " ") or norm_m.startswith(n + " "):
                return True, info
    return False, None


def parse_listing_date_from_overview_html(html_text: str) -> Optional[date]:
    """An ambiguous overview cannot establish a single scoring cutoff."""
    for row in BeautifulSoup(html_text, "html.parser").select("tr"):
        text = row.get_text(" ", strip=True)
        if re.search(r"listing\s+date", text, re.I) and re.search(r"tentative|expected|indicative", text, re.I):
            return None
    dates = overview_listing_dates(html_text)
    return next(iter(dates)) if len(dates) == 1 else None


def derive_subscription_url(overview_url: Optional[str]) -> Optional[str]:
    """Derive Chittorgarh subscription URL from overview URL.

    Transforms /ipo/<slug>/<id>/ into /ipo_subscription/<slug>/<id>/.
    Returns None if overview_url cannot be parsed.
    """
    if not overview_url or not isinstance(overview_url, str):
        return None
    url = overview_url.strip()
    if not url:
        return None
    if url.startswith("//"):
        url = f"https:{url}"
    elif url.startswith("/"):
        url = f"https://www.chittorgarh.com{url}"
    elif url.startswith("www."):
        url = f"https://{url}"

    m = re.search(r"/ipo/([^/?#]+)/([^/?#]+)/?", url, flags=re.IGNORECASE)
    if not m:
        return None
    slug, ipo_id = m.group(1), m.group(2)
    if "." in ipo_id:
        return None
    return re.sub(
        r"/ipo/" + re.escape(slug) + r"/" + re.escape(ipo_id) + r"/?",
        f"/ipo_subscription/{slug}/{ipo_id}/",
        url,
        count=1,
        flags=re.IGNORECASE,
    )



def confirm_listing_date_from_overview(overview_url: str, timeout: int = 5) -> Optional[date]:
    """Try to extract listing date from overview page HTML or verified local evidence snapshot."""
    if not overview_url:
        return None
    norm_url = normalize_url(overview_url)
    if not norm_url:
        return None
    uhash = url_cache_hash(overview_url)
    cached = None
    # Check if a verified manifest + snapshot exists in data/evidence/research
    research_dir = ROOT_DIR / "data" / "evidence" / "research"
    if research_dir.is_dir():
        rev_re = re.compile(rf"^(.+_{re.escape(uhash)})\.manifest\.(.+)\.json$")
        legacy_man_re = re.compile(rf"^(.+_{re.escape(uhash)})\.manifest\.json$")
        legacy_json_re = re.compile(rf"^(.+_{re.escape(uhash)})\.json$")
        stems: set[str] = set()
        for entry in research_dir.iterdir():
            if not entry.is_file() or entry.suffix != ".json":
                continue
            for pat in (rev_re, legacy_man_re, legacy_json_re):
                m = pat.match(entry.name)
                if m:
                    stems.add(m.group(1))
                    break

        verified_entries: list[tuple[str, str, str, str]] = []
        for stem in sorted(stems):
            try:
                manifest, verified = resolve_verified_cached_snapshot(
                    research_dir,
                    stem,
                    overview_url,
                    snapshot_pattern=f"*_{uhash}.*.html",
                )
            except Exception:
                continue
            if manifest is not None and verified is not None:
                ts_key = str(manifest.get("accessed_at") or manifest.get("written_at") or "")
                m_name = Path(str(manifest.get("_manifest_path") or "")).name
                verified_entries.append((ts_key, m_name, stem, verified[2]))

        verified_entries.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
        for _, _, _, txt in verified_entries[:1]:
            try:
                parsed = parse_listing_date_from_overview_html(txt)
                if parsed:
                    cached = parsed
            except Exception:
                pass
    # Live fetch attempt if URL is valid
    if overview_url.startswith("http"):
        try:
            resp = guarded_get(overview_url, headers=DEFAULT_HEADERS, timeout=timeout, getter=requests.get)
            if resp.status_code == 200:
                parsed = parse_listing_date_from_overview_html(resp.text)
                if parsed is not None:
                    return parsed
                # A fresh page that withdrew or qualified the date supersedes the cache.
                cached = None
                detail = "no parseable listing date in HTTP 200 overview"
            else:
                detail = f"overview HTTP {resp.status_code}"
        except Exception as exc:
            detail = f"overview lookup failed ({type(exc).__name__})"
        logging.getLogger(__name__).warning("Listing date unresolved [%s]: %s", uhash, detail)
    return cached


# Mainboard schedules checked 2026-12-20 IST. Zerodha gives the offer window
# and indicative date, Anand Rathi independently lists both BSE and NSE.
# These are schedule evidence only, never evidence of trading or a price.
_REVIEWED_SCHEDULES = {
    "Svatantra Microfin": (
        "svatantra-microfin",
        "https://zerodha.com/ipo/465169/svatantra-microfin/",
        "https://anandrathi.com/blog/svatantra-microfin-ipo-details",
    ),
    "Sillverton Industries": (
        "sillverton-industries",
        "https://zerodha.com/ipo/419916/silverton-industries/",
        "https://anandrathi.com/blog/sillverton-industries-ipo-details",
    ),
}


def reviewed_listing_date(candidate: dict, as_of: date) -> Optional[date]:
    """Last resort for the two specific offers in #72, after normal sources fail."""
    company = candidate.get("company")
    schedule = _REVIEWED_SCHEDULES.get(company)
    if not schedule or as_of < date(2026, 12, 20):
        return None
    if (candidate.get("open_date"), candidate.get("close_date")) != ("2026-12-16", "2026-12-18"):
        return None
    venue = re.sub(r"[,/\s&]+", " ", str(candidate.get("exchange") or "").upper()).strip()
    if candidate.get("type") != "Mainboard" or venue not in ("", "BOTH", "NSE BSE", "BSE NSE"):
        return None
    slug, zerodha, anand_rathi = schedule
    if not re.fullmatch(rf"https://(?:www\.)?chittorgarh\.com/ipo/{slug}(?:-ipo)?/\d+/?",
                        candidate.get("overview_url") or ""):
        return None
    listing = date(2026, 12, 23)
    print(f"{company}: using tentative NSE/BSE schedule {listing} ({zerodha}, {anand_rathi})")
    return listing


def _schedule_exchange(cells: list[str]) -> str:
    """Read complete venue values, ignoring unrelated lot size and status columns."""
    venues = set()
    for cell in cells:
        value = re.sub(r"[,/\s&]+", " ", cell.upper()).strip()
        if value in ("NSE BSE", "BSE NSE", "BOTH"):
            return "BOTH"
        if value in ("NSE", "BSE"):
            venues.add(value)
    return "BOTH" if len(venues) == 2 else next(iter(venues), "")


def parse_discovery_html(
    html_text: str,
    as_of_date: Optional[str] = None,
    master_lookup: Optional[dict[str, dict[str, Any]]] = None,
    confirm_overview: bool = True,
) -> List[Dict[str, Any]]:
    """Parse HTML containing IPO listings table and extract eligible Mainboard candidates."""
    if master_lookup is None:
        master_lookup = load_master_companies()
    logged_lookup = load_logged_companies()

    ref_date_str = as_of_date or get_today_ist()
    ref_date = datetime.strptime(ref_date_str, "%Y-%m-%d").date()
    soup = BeautifulSoup(html_text, "html.parser")
    candidates: List[Dict[str, Any]] = []

    # Strategy 1: Check multi-column detailed tables (e.g. from fixtures or full schedule pages)
    for tr in soup.find_all("tr"):
        cells = tr.find_all(["td", "th"])
        if len(cells) < 6:
            continue
        first_td = tr.find("td")
        if not first_td:
            continue

        a_tag = first_td.find("a")
        company = a_tag.get_text(strip=True) if a_tag else first_td.get_text(strip=True)
        if not company or company.lower() in ("issuer company", "company name"):
            continue

        url_path = a_tag.get("href", "") if a_tag else ""
        full_url = f"https://www.chittorgarh.com{url_path}" if url_path.startswith("/") else url_path

        cell_texts = [td.get_text(strip=True) for td in cells]
        open_date_str = cell_texts[1]
        close_date_str = cell_texts[2]
        listing_date_str = cell_texts[3] if len(cell_texts) > 3 else ""
        issue_price_str = cell_texts[4] if len(cell_texts) > 4 else ""
        issue_size_str = cell_texts[5] if len(cell_texts) > 5 else ""
        ipo_type = cell_texts[6].lower() if len(cell_texts) > 6 else ""

        eligible, _ = validate_mainboard_issue_class(
            {"company": company, "type": ipo_type, "exchange": " ".join(cell_texts[6:])}
        )
        if not eligible:
            continue

        try:
            c_date = datetime.strptime(close_date_str[:10], "%Y-%m-%d").date()
        except Exception:
            continue

        try:
            o_date = datetime.strptime(open_date_str[:10], "%Y-%m-%d").date()
        except Exception:
            o_date = c_date

        try:
            l_date = datetime.strptime(listing_date_str[:10], "%Y-%m-%d").date() if listing_date_str else None
        except Exception:
            l_date = None

        in_master, m_info = is_company_in_master(company, master_lookup)
        if in_master and not l_date and m_info and m_info.get("listing_date"):
            try:
                l_date = datetime.strptime(m_info["listing_date"][:10], "%Y-%m-%d").date()
            except Exception:
                pass

        # Check logged companies if not in master
        norm_c = normalize_company_name(company)
        if not l_date and logged_lookup.get(issuer_key(company), {}).get("close_date") == str(c_date):
            try:
                l_date = datetime.strptime(logged_lookup[issuer_key(company)]["listing_date"][:10], "%Y-%m-%d").date()
            except Exception:
                pass

        is_closed = False
        if ref_date < o_date:
            status = "UPCOMING"
        elif ref_date < c_date:
            status = "BIDDING_OPEN"
        elif ref_date == c_date:
            today_str = get_today_ist()
            now_ist = datetime.now()
            try:
                from zoneinfo import ZoneInfo
                now_ist = datetime.now(ZoneInfo("Asia/Kolkata"))
            except Exception:
                pass
            if ref_date_str == today_str and (now_ist.hour > 18 or (now_ist.hour == 18 and now_ist.minute >= 0)):
                is_closed = True
            else:
                status = "BIDDING_OPEN"
        else:
            is_closed = True

        if is_closed:
            if in_master or (l_date and ref_date >= l_date):
                status = "LISTED"
            elif l_date and ref_date < l_date:
                status = "CLOSED_UNLISTED"
            else:
                conf_l_date = confirm_listing_date_from_overview(full_url) if confirm_overview else None
                if conf_l_date:
                    l_date = conf_l_date
                    if ref_date >= conf_l_date:
                        status = "LISTED"
                    else:
                        status = "CLOSED_UNLISTED"
                else:
                    status = "UNKNOWN_LISTING_DATE"

        sub_url = derive_subscription_url(full_url)
        candidates.append({
            "company": company,
            "open_date": str(o_date),
            "close_date": str(c_date),
            "listing_date": str(l_date) if l_date else "",
            "status": status,
            "overview_url": full_url,
            "sub_url": sub_url or "",
            "type": "Mainboard",
            "issue_price": issue_price_str,
            "issue_size_cr": issue_size_str,
            "exchange": _schedule_exchange(cell_texts[6:]),
        })

    # Strategy 2: Check 2-column dashboard tables (Chittorgarh ipo_dashboard.asp Table 0)
    seen_companies = {normalize_company_name(c["company"]): i for i, c in enumerate(candidates)}
    tables = soup.find_all("table")
    if tables:
        t0 = tables[0]
        cur_year = ref_date.year
        for tr in t0.find_all("tr")[1:]:
            a = tr.find("a")
            if not a:
                continue
            comp = a.get_text(strip=True)
            href = a.get("href", "")
            eligible, _ = validate_mainboard_issue_class({"company": comp, "type": href})
            if not eligible:
                continue
            url = f"https://www.chittorgarh.com{href}" if href.startswith("/") else href
            row_text = tr.get_text(" | ", strip=True)
            parts = [p.strip() for p in row_text.split("|")]
            is_open = "O" in parts

            date_part = parts[-1]
            m = re.search(r"(\d+)\s*([A-Za-z]*)\s*-\s*(\d+)\s*([A-Za-z]+)", date_part)
            if not m:
                continue
            d1, m1, d2, m2 = m.groups()
            mon1 = m1.strip() or m2.strip()
            mon2 = m2.strip()
            try:
                open_dt = datetime.strptime(f"{d1} {mon1} {cur_year}", "%d %b %Y").date()
                close_dt = datetime.strptime(f"{d2} {mon2} {cur_year}", "%d %b %Y").date()
                # H-15: Year rollover across Dec/Jan (e.g. 29 Dec - 2 Jan)
                if open_dt > close_dt and open_dt.month == 12 and close_dt.month == 1:
                    close_dt = datetime.strptime(f"{d2} {mon2} {cur_year + 1}", "%d %b %Y").date()
                elif open_dt > close_dt and ref_date.month == 1 and open_dt.month == 12:
                    open_dt = datetime.strptime(f"{d1} {mon1} {cur_year - 1}", "%d %b %Y").date()
            except Exception:
                continue

            in_master, m_info = is_company_in_master(comp, master_lookup)
            l_date_str = ""
            if in_master and m_info and m_info.get("listing_date"):
                l_date_str = m_info["listing_date"]

            norm_c = normalize_company_name(comp)
            if not l_date_str and logged_lookup.get(issuer_key(comp), {}).get("close_date") == str(close_dt):
                l_date_str = logged_lookup[issuer_key(comp)]["listing_date"]
            if not l_date_str and confirm_overview:
                conf_l_date = confirm_listing_date_from_overview(url)
                if conf_l_date:
                    l_date_str = str(conf_l_date)

            is_closed = False
            if ref_date < open_dt:
                status = "UPCOMING"
            elif ref_date < close_dt:
                status = "BIDDING_OPEN"
            elif ref_date == close_dt:
                today_str = get_today_ist()
                now_ist = datetime.now()
                try:
                    from zoneinfo import ZoneInfo
                    now_ist = datetime.now(ZoneInfo("Asia/Kolkata"))
                except Exception:
                    pass
                if not is_open and ref_date_str == today_str and (now_ist.hour > 18 or (now_ist.hour == 18 and now_ist.minute >= 0)):
                    is_closed = True
                else:
                    status = "BIDDING_OPEN"
            else:
                is_closed = True

            if is_closed:
                if in_master:
                    status = "LISTED"
                elif l_date_str:
                    try:
                        l_dt = datetime.strptime(l_date_str[:10], "%Y-%m-%d").date()
                        if ref_date >= l_dt:
                            status = "LISTED"
                        else:
                            status = "CLOSED_UNLISTED"
                    except Exception:
                        status = "UNKNOWN_LISTING_DATE"
                else:
                    status = "UNKNOWN_LISTING_DATE"

            sub_url = derive_subscription_url(url)
            cand_obj = {
                "company": comp,
                "open_date": str(open_dt),
                "close_date": str(close_dt),
                "listing_date": l_date_str,
                "status": status,
                "overview_url": url,
                "sub_url": sub_url or "",
                "type": "Mainboard",
                "issue_price": "",
                "issue_size_cr": "",
            }
            if norm_c in seen_companies:
                idx = seen_companies[norm_c]
                if not candidates[idx].get("sub_url") and sub_url:
                    candidates[idx]["sub_url"] = sub_url
                if not candidates[idx].get("listing_date") and l_date_str:
                    candidates[idx]["listing_date"] = l_date_str
                if candidates[idx].get("status") in ("BIDDING_OPEN", "UPCOMING", "UNKNOWN_LISTING_DATE") and status == "CLOSED_UNLISTED":
                    candidates[idx]["status"] = status
            else:
                seen_companies[norm_c] = len(candidates)
                candidates.append(cand_obj)

    # Apply only after merging both table formats. The lightweight watchdog
    # path resolves its own overview first, so never preempt that lookup.
    if confirm_overview:
        for cand in candidates:
            if cand["status"] == "UNKNOWN_LISTING_DATE" and not cand["listing_date"]:
                reviewed = reviewed_listing_date(cand, ref_date)
                if reviewed:
                    cand["listing_date"] = reviewed.isoformat()
                    cand["listing_date_source"] = "reviewed_schedule"
                    cand["status"] = "CLOSED_UNLISTED" if ref_date < reviewed else "TENTATIVE_CUTOFF_UNCONFIRMED"

    try:
        from opi.gmp import discover_gmp_url
        for cand in candidates:
            if not cand.get("gmp_url"):
                cand["gmp_url"] = discover_gmp_url(cand["company"], allow_network=True) or ""
    except Exception:
        pass

    return candidates


def discover_ipos(
    source_html: Optional[str] = None,
    as_of_date: Optional[str] = None,
    timeout: int = 10,
    confirm_overview: bool = True,
    master_lookup: Optional[dict[str, dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Discover Mainboard IPO candidates from provided HTML or live web."""
    if source_html is not None:
        return parse_discovery_html(
            source_html,
            as_of_date=as_of_date,
            confirm_overview=confirm_overview,
            master_lookup=master_lookup,
        )

    # Try live fetch
    try:
        resp = guarded_get(DISCOVERY_URL, headers=DEFAULT_HEADERS, timeout=timeout, getter=requests.get)
        if resp.status_code == 200:
            return parse_discovery_html(
                resp.text,
                as_of_date=as_of_date,
                confirm_overview=confirm_overview,
                master_lookup=master_lookup,
            )
    except NetworkGuardError:
        print(f"Warning: Live discovery fetch failed: {SAFE_UI_NET_ERROR}")
    except Exception as e:
        print(f"Warning: Live discovery fetch failed: {e}")

    # H-15: Fallback to local test fixture strictly in test environment
    if os.getenv("OPI_ENV") == "test":
        fixture_path = ROOT_DIR / "tests" / "fixtures" / "discovery_page.html"
        if fixture_path.exists():
            print("Using discovery fixture as test environment fallback.")
            return parse_discovery_html(
                fixture_path.read_text(encoding="utf-8"),
                as_of_date=as_of_date,
                confirm_overview=confirm_overview,
                master_lookup=master_lookup,
            )

    return []


def main():
    today_ist = get_today_ist()
    parser = argparse.ArgumentParser(description="Discover active and upcoming Mainboard IPOs.")
    parser.add_argument("--dry-run", action="store_true", help="List discovered candidates without actions")
    parser.add_argument(
        "--as-of-date",
        default=today_ist,
        help=f"Reference date YYYY-MM-DD (defaults to today in IST: {today_ist})",
    )
    args = parser.parse_args()

    candidates = discover_ipos(as_of_date=args.as_of_date)
    print(f"\nDiscovered {len(candidates)} eligible Mainboard candidate(s) (as of {args.as_of_date}):")
    for c in candidates:
        print(f"  - {c['company']} | Close: {c['close_date']} | Status: {c['status']} | URL: {c['overview_url']}")


if __name__ == "__main__":
    main()
