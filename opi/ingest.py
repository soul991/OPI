"""Grounded ingestion and deterministic parsing for IPO candidate inputs.

Fetches overview, subscription, and GMP pages, saves immutable snapshots under
data/evidence/<type>/, hashes them, deterministically parses fields from HTML,
and compares any supplied/proposed values against parsed values, refusing on mismatch.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, date
from pathlib import Path
from typing import Any, Optional, Dict, Tuple
import requests
from bs4 import BeautifulSoup

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}


class IngestionError(ValueError):
    """Raised when ingestion fails, values mismatch parsed snapshot, or sources are invalid."""


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")


def save_raw_market_data(
    raw_bytes: bytes,
    date_str: str,
    source: str = "yfinance",
    output_dir: Optional[Path] = None,
) -> tuple[Path, Path, str]:
    """Save raw market response bytes and metadata manifest with SHA-256 hash."""
    target_dir = Path(output_dir) if output_dir else (ROOT_DIR / "data" / "evidence" / "market")
    target_dir.mkdir(parents=True, exist_ok=True)

    sha256 = hashlib.sha256(raw_bytes).hexdigest()
    raw_path = target_dir / f"{date_str}_market_macro.raw"
    raw_path.write_bytes(raw_bytes)

    meta = {
        "date": date_str,
        "source": source,
        "source_type": "unofficial" if source == "yfinance" else "official",
        "confidence": "medium" if source == "yfinance" else "high",
        "accessed_at": datetime.now().isoformat(),
        "sha256": sha256,
        "raw_file": raw_path.name,
    }
    meta_path = target_dir / f"{date_str}_market_macro.meta.json"
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return raw_path, meta_path, sha256


def parse_chittorgarh_subscription(html_text: str) -> Dict[str, float]:
    """Deterministically parse final category subscriptions from Chittorgarh subscription page."""
    soup = BeautifulSoup(html_text, "html.parser")
    results: Dict[str, float] = {}

    sub_tables = []
    for table in soup.find_all("table"):
        text = " ".join([th.get_text(strip=True).lower() for th in table.find_all(["th", "td"])[:15]])
        if "subscription" in text and ("(x)" in text or "times" in text):
            sub_tables.append(table)

    tables_to_search = sub_tables if sub_tables else soup.find_all("table")

    for table in tables_to_search:
        for tr in table.find_all("tr"):
            cells = [td.get_text(strip=True) for td in tr.find_all(["td", "th"])]
            if len(cells) < 2:
                continue
            label = cells[0].lower().strip()
            val_str = cells[1].replace(",", "").replace("x", "").strip()
            try:
                val = float(val_str)
            except ValueError:
                continue

            if "qualified institutional" in label or ("qib" in label and "anchor" in label):
                results["sub_qib"] = val
            elif label == "qib":
                results.setdefault("sub_qib", val)
            elif "non institutional" in label or label == "nii":
                results["sub_nii"] = val
            elif "retail" in label or "retail individual" in label:
                results["sub_retail"] = val
            elif "total" in label and ("**" in cells[0] or "subscription" in label):
                results["sub_total"] = val

    return results


_MONTH_MAP: Dict[str, int] = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}
_MONTH_PATTERN = (
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
)


def _normalize_gmp_as_of(raw_cell: str, close_date: str) -> str:
    """Normalize InvestorGain GMP cell timestamp into ISO 'YYYY-MM-DD HH:MM' or 'YYYY-MM-DD'."""
    cleaned = re.sub(r"sub\s*:.*$", "", str(raw_cell), flags=re.IGNORECASE).strip()
    cleaned = re.sub(r"[^\w:/\-\s]+$", "", cleaned).strip()

    try:
        close_dt = datetime.strptime(str(close_date)[:10], "%Y-%m-%d").date()
    except Exception:
        close_dt = date.today()

    iso_m = re.match(r"^(\d{4})-(\d{2})-(\d{2})(?:[T\s]+(\d{1,2}):(\d{2}))?", cleaned)
    if iso_m:
        yr, mo, dy, hr, mn = iso_m.groups()
        try:
            resolved = date(int(yr), int(mo), int(dy))
            if hr is not None and mn is not None and 0 <= int(hr) <= 23 and 0 <= int(mn) <= 59:
                return f"{resolved.isoformat()} {int(hr):02d}:{int(mn):02d}"
            return resolved.isoformat()
        except ValueError:
            pass

    m = re.search(
        rf"(\d{{1,2}})[-/\s]+({_MONTH_PATTERN})(?:[-/\s]+(\d{{4}}))?(?:[\s,]+(\d{{1,2}}):(\d{{2}}))?",
        cleaned,
        flags=re.IGNORECASE,
    )
    if not m:
        return cleaned

    day_str, mon_str, yr_str, hr_str, mn_str = m.groups()
    month = _MONTH_MAP.get(mon_str[:3].lower())
    if month is None:
        return cleaned

    if yr_str:
        year = int(yr_str)
    else:
        year = close_dt.year
        # Handle Dec/Jan rollover around close_date
        if close_dt.month == 1 and month == 12:
            year -= 1
        elif close_dt.month == 12 and month == 1:
            year += 1

    try:
        resolved_date = date(year, month, int(day_str))
    except ValueError:
        return cleaned

    if hr_str is not None and mn_str is not None:
        hr, mn = int(hr_str), int(mn_str)
        if 0 <= hr <= 23 and 0 <= mn <= 59:
            return f"{resolved_date.isoformat()} {hr:02d}:{mn:02d}"
    return resolved_date.isoformat()


def parse_investorgain_gmp(html_text: str, close_date: str) -> Tuple[Optional[float], Optional[str]]:
    """Select table row for the last bidding day evening (e.g. 19-Oct 23:37 or 2-Nov 17:37), never top row blindly."""
    soup = BeautifulSoup(html_text, "html.parser")
    try:
        dt = datetime.strptime(close_date, "%Y-%m-%d")
        month_abbr = dt.strftime("%b").lower()
        close_prefixes = [dt.strftime("%d-%b").lower(), f"{dt.day}-{month_abbr}"]
    except Exception:
        close_prefixes = []

    matched_gmp: Optional[float] = None
    matched_as_of: Optional[str] = None

    for tr in soup.find_all("tr"):
        cells = [td.get_text(strip=True) for td in tr.find_all(["td", "th"])]
        if len(cells) < 3:
            continue
        date_cell = cells[0].lower()
        # Look for the row matching the last bidding day with whole-token boundary matching (H-16)
        matched_token = False
        for p in close_prefixes:
            if re.search(r"(?:^|[^0-9a-zA-Z])" + re.escape(p) + r"(?:[^0-9a-zA-Z]|$)", date_cell):
                matched_token = True
                break

        if matched_token:
            gmp_cell = cells[1]
            m = re.search(r"\(([-+]?\d*\.?\d+)\s*%\)", gmp_cell)
            if m:
                matched_gmp = float(m.group(1))
                matched_as_of = _normalize_gmp_as_of(cells[0], close_date)
                break

    return matched_gmp, matched_as_of


def _extract_cr_amount(text: str) -> Optional[float]:
    """Extract numeric Crore amount from Chittorgarh size text."""
    m = re.search(r"(\d+(?:,\d+)*(?:\.\d+)?)\s*cr", text, re.IGNORECASE)
    if m:
        return float(m.group(1).replace(",", ""))
    if re.search(r"\b(?:nil|none)\b", text, re.IGNORECASE):
        return 0.0
    return None


def _populate_issue_split(
    out: Dict[str, Any],
    fresh_cr: Optional[float],
    ofs_cr: Optional[float],
    sale_type: str,
) -> None:
    """Compute fresh_issue_pct and ofs_pct from Fresh/OFS Cr amounts and Sale Type."""
    has_fresh_kw = "fresh" in sale_type
    has_ofs_kw = "ofs" in sale_type or "offer for sale" in sale_type

    if fresh_cr is not None and ofs_cr is not None:
        total_cr = fresh_cr + ofs_cr
        if total_cr > 0:
            fresh_pct = round(fresh_cr / total_cr * 100.0, 1)
            out["fresh_issue_pct"] = fresh_pct
            out["ofs_pct"] = round(100.0 - fresh_pct, 1)
            return

    if has_ofs_kw and not has_fresh_kw:
        out["fresh_issue_pct"] = 0.0
        out["ofs_pct"] = 100.0
        return
    if has_fresh_kw and not has_ofs_kw:
        out["fresh_issue_pct"] = 100.0
        out["ofs_pct"] = 0.0
        return

    issue_size_cr = out.get("issue_size_cr")
    if fresh_cr is not None and ofs_cr is None:
        if issue_size_cr and issue_size_cr > 0 and fresh_cr < issue_size_cr * 0.995:
            fresh_pct = round(fresh_cr / issue_size_cr * 100.0, 1)
            out["fresh_issue_pct"] = fresh_pct
            out["ofs_pct"] = round(100.0 - fresh_pct, 1)
        elif fresh_cr > 0:
            out["fresh_issue_pct"] = 100.0
            out["ofs_pct"] = 0.0
    elif ofs_cr is not None and fresh_cr is None:
        if issue_size_cr and issue_size_cr > 0 and ofs_cr < issue_size_cr * 0.995:
            ofs_pct = round(ofs_cr / issue_size_cr * 100.0, 1)
            out["ofs_pct"] = ofs_pct
            out["fresh_issue_pct"] = round(100.0 - ofs_pct, 1)
        elif ofs_cr > 0:
            out["fresh_issue_pct"] = 0.0
            out["ofs_pct"] = 100.0


def _format_price_band(nums: list[str]) -> str:
    """Format extracted price strings as '<low> - <high>' or '<price>'."""
    if len(nums) >= 2 and nums[0] != nums[1]:
        return f"{nums[0]} - {nums[1]}"
    return nums[0]


def parse_chittorgarh_overview(html_text: str) -> Dict[str, Any]:
    """Deterministically parse IPO parameters from Chittorgarh overview page."""
    soup = BeautifulSoup(html_text, "html.parser")
    out: Dict[str, Any] = {}
    fresh_cr: Optional[float] = None
    ofs_cr: Optional[float] = None
    sale_type = ""

    for tr in soup.find_all("tr"):
        cells = [td.get_text(" ", strip=True) for td in tr.find_all(["td", "th"])]
        if len(cells) != 2:
            continue
        k = cells[0].lower().strip()
        v = cells[1].strip()

        # M-18: Strip commas before float conversion (take upper cap price if band)
        if "price band" in k:
            nums = [x.replace(",", "") for x in re.findall(r"(\d+(?:,\d+)*(?:\.\d+)?)", v)]
            if nums:
                out.setdefault("issue_price", float(nums[1] if len(nums) >= 2 else nums[0]))
                out["price_band"] = _format_price_band(nums)
        elif "issue price" in k:
            nums = [x.replace(",", "") for x in re.findall(r"(\d+(?:,\d+)*(?:\.\d+)?)", v)]
            if nums:
                out["issue_price"] = float(nums[-1])
                out.setdefault("price_band", _format_price_band(nums))
        elif "lot size" in k:
            m = re.search(r"(\d+(?:,\d+)*)", v)
            if m:
                out["lot_size"] = int(m.group(1).replace(",", ""))
        elif "total issue size" in k or k in ("issue size", "issue size:"):
            cr_val = _extract_cr_amount(v)
            if cr_val is not None:
                out["issue_size_cr"] = cr_val
        elif "fresh issue" in k:
            cr_val = _extract_cr_amount(v)
            if cr_val is not None:
                fresh_cr = cr_val
        elif "offer for sale" in k or k in ("ofs", "ofs:"):
            cr_val = _extract_cr_amount(v)
            if cr_val is not None:
                ofs_cr = cr_val
        elif "sale type" in k:
            sale_type = v.lower()
        elif "listing at" in k or k in ("exchange", "exchanges", "listing exchange", "listed at"):
            has_nse = bool(re.search(r"\bnse\b", v, re.IGNORECASE))
            has_bse = bool(re.search(r"\bbse\b", v, re.IGNORECASE))
            if has_nse and has_bse:
                out["exchange"] = "BOTH"
            elif has_nse:
                out["exchange"] = "NSE"
            elif has_bse:
                out["exchange"] = "BSE"

    _populate_issue_split(out, fresh_cr, ofs_cr, sale_type)
    return out


def _fetch_live_html(url: str, timeout: int = 15) -> str:
    """Fetch HTML directly via requests.get and raise IngestionError on non-200 status."""
    resp = requests.get(url, headers=DEFAULT_HEADERS, timeout=timeout)
    if resp.status_code != 200:
        raise IngestionError(f"HTTP {resp.status_code} fetching {url}")
    return resp.text


def fetch_and_save_evidence(
    url: str,
    category: str,
    listing_date: str,
    company: str,
    timeout: int = 15,
) -> tuple[Path, str, str]:
    """Fetch URL, save to data/evidence/<category>/<listing_date>_<company-slug>.html, return (path, sha256, html)."""
    slug = slugify(company)
    target_dir = ROOT_DIR / "data" / "evidence" / category
    target_dir.mkdir(parents=True, exist_ok=True)
    target_file = target_dir / f"{listing_date}_{slug}.html"

    if target_file.exists():
        existing_html = target_file.read_text(encoding="utf-8", errors="replace")
        if "<table" in existing_html:
            sha256 = hashlib.sha256(existing_html.encode("utf-8", errors="replace")).hexdigest()
            return target_file, sha256, existing_html

    html = _fetch_live_html(url, timeout=timeout)
    target_file.write_text(html, encoding="utf-8", errors="replace")
    sha256 = hashlib.sha256(html.encode("utf-8", errors="replace")).hexdigest()
    return target_file, sha256, html


def _retrieve_html(
    url: str,
    category: str,
    listing_date: str,
    company: str,
    save_evidence: bool,
) -> str:
    """Retrieve HTML via evidence cache when save_evidence=True, or directly via HTTP when False."""
    if save_evidence:
        _, _, html = fetch_and_save_evidence(url, category, listing_date, company)
        return html
    return _fetch_live_html(url, timeout=15)


def ingest_ipo_data(
    company: str,
    listing_date: str,
    close_date: str,
    overview_url: str,
    subscription_url: str,
    gmp_url: Optional[str] = None,
    proposed_values: Optional[Dict[str, Any]] = None,
    save_evidence: bool = True,
) -> Dict[str, Any]:
    """Ingest, snapshot (unless save_evidence=False), deterministically parse, and enforce that supplied values match parsed values."""
    # 1. Fetch & parse overview
    overview_html = _retrieve_html(overview_url, "research", listing_date, company, save_evidence)
    parsed_overview = parse_chittorgarh_overview(overview_html)

    # 2. Fetch & parse subscription
    sub_html = _retrieve_html(subscription_url, "subscription", listing_date, company, save_evidence)
    parsed_sub = parse_chittorgarh_subscription(sub_html)

    # 3. Fetch & parse GMP
    parsed_gmp = None
    gmp_as_of = None
    if gmp_url:
        gmp_html = _retrieve_html(gmp_url, "gmp", listing_date, company, save_evidence)
        parsed_gmp, gmp_as_of = parse_investorgain_gmp(gmp_html, close_date)

    combined_parsed: Dict[str, Any] = {
        **parsed_overview,
        **parsed_sub,
    }
    if parsed_gmp is not None:
        combined_parsed["gmp_pct"] = parsed_gmp
        combined_parsed["gmp_as_of_date"] = gmp_as_of

    # 4. Compare proposed/typed values against parsed values
    if proposed_values:
        for k, prop_val in proposed_values.items():
            if prop_val is None or k not in combined_parsed:
                continue
            parsed_val = combined_parsed[k]
            if isinstance(prop_val, (int, float)) and isinstance(parsed_val, (int, float)):
                if abs(float(prop_val) - float(parsed_val)) > 0.1:
                    raise IngestionError(
                        f"Refused mismatch for '{k}': proposed {prop_val} != parsed {parsed_val}"
                    )
            elif str(prop_val).strip() != str(parsed_val).strip():
                raise IngestionError(
                    f"Refused mismatch for '{k}': proposed {prop_val} != parsed {parsed_val}"
                )

    return combined_parsed
