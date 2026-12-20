"""Grounded ingestion and deterministic parsing for IPO candidate inputs.

Fetches overview, subscription, and GMP pages, saves immutable snapshots under
data/evidence/<type>/, hashes them, deterministically parses fields from HTML,
and compares any supplied/proposed values against parsed values, refusing on mismatch.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import re
from datetime import datetime, date, timezone
from pathlib import Path
from typing import Any, Optional, Dict, Tuple
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
import requests
from opi.validate import MAX_SUBSCRIPTION_MULTIPLE
from bs4 import BeautifulSoup

from opi.actuals import latest_manifest, write_immutable, write_manifest_revision
from opi.net_guard import guarded_get

PARSER_VERSION = "1.0"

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
    """Save raw market response bytes and metadata manifest immutably with SHA-256 hash."""
    target_dir = Path(output_dir) if output_dir else (ROOT_DIR / "data" / "evidence" / "market")
    target_dir.mkdir(parents=True, exist_ok=True)

    stem = f"{date_str}_market_macro"
    sha256 = hashlib.sha256(raw_bytes).hexdigest()
    raw_path = write_immutable(target_dir, stem, ".raw", raw_bytes)

    meta = {
        "date": date_str,
        "source": source,
        "source_type": "unofficial" if source == "yfinance" else "official",
        "confidence": "medium" if source == "yfinance" else "high",
        "accessed_at": datetime.now(timezone.utc).isoformat(),
        "sha256": sha256,
        "raw_file": raw_path.name,
        "snapshot_file": raw_path.name,
        "snapshot_sha256": sha256,
    }
    meta_path = write_manifest_revision(target_dir, stem, meta)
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

            if not 0 <= val <= MAX_SUBSCRIPTION_MULTIPLE:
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


_LISTING_DATE = re.compile(
    rf"\b(?:\d{{4}}-\d{{2}}-\d{{2}}|(?:{_MONTH_PATTERN})\s+\d{{1,2}},?\s+\d{{4}}"
    rf"|\d{{1,2}}[- ](?:{_MONTH_PATTERN}),?[- ]\d{{4}})\b", re.I
)


def overview_listing_dates(html_text: str) -> set[date]:
    """Read explicit listing rows only. Keep conflicting dates for the ingestion guard."""
    dates = set()
    for row in BeautifulSoup(html_text, "html.parser").find_all("tr"):
        cells = row.find_all(["td", "th"], recursive=False)
        if not cells or not re.search(r"\b(listing\s+date|listed\s+on)\b", cells[0].get_text(" ", strip=True), re.I):
            continue
        for token in _LISTING_DATE.findall(row.get_text(" ", strip=True)):
            parts = token.replace(",", "").replace("-", " ").split()
            try:
                if len(parts[0]) == 4:
                    dates.add(date.fromisoformat(token))
                else:
                    if parts[0].isalpha():
                        parts[0], parts[1] = parts[1], parts[0]
                    dates.add(date(int(parts[2]), _MONTH_MAP[parts[1][:3].lower()], int(parts[0])))
            except ValueError:
                continue
    return dates


class ScheduleConflict(IngestionError):
    """Fresh evidence contradicts the schedule used by discovery."""


def _check_listing_date(html: str, listing_date: str) -> None:
    if not listing_date:
        return
    dates = overview_listing_dates(html)
    if dates and {d.isoformat() for d in dates} != {listing_date}:
        actual = ", ".join(str(d) for d in sorted(dates))
        raise ScheduleConflict(f"Refused mismatch for 'listing_date': expected {listing_date}, overview gives {actual}")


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


def normalize_url(url: str) -> str:
    """Canonicalize URL: lowercase scheme/netloc, drop fragment, sort query params, strip trailing path slash."""
    raw = str(url or "").strip()
    if not raw:
        return ""
    parts = urlsplit(raw)
    scheme = parts.scheme.lower()
    netloc = parts.netloc.lower()
    path = parts.path.rstrip("/")
    sorted_query = urlencode(
        sorted(parse_qsl(parts.query, keep_blank_values=True)),
        doseq=True,
    )
    return urlunsplit((scheme, netloc, path, sorted_query, ""))


def url_cache_hash(url: str) -> str:
    """Return the 12-character SHA-256 prefix of the normalized URL."""
    return hashlib.sha256(normalize_url(url).encode("utf-8")).hexdigest()[:12]


def _public_manifest_entry(
    manifest: Dict[str, Any],
    *,
    fallback_url: str,
    sha256: str,
) -> Dict[str, Any]:
    """Extract compact provenance fields for prediction snapshots."""
    req_url = str(manifest.get("requested_url") or fallback_url)
    final_url = str(manifest.get("final_url") or req_url)
    accessed_at = str(
        manifest.get("accessed_at")
        or manifest.get("written_at")
        or datetime.now(timezone.utc).isoformat()
    )
    parser_version = str(manifest.get("parser_version") or PARSER_VERSION)
    return {
        "requested_url": req_url,
        "final_url": final_url,
        "accessed_at": accessed_at,
        "content_sha256": sha256,
        "parser_version": parser_version,
    }


def _resolve_snapshot_in_dir(target_dir: Path, snap_ref: Any) -> Optional[Path]:
    """Resolve a manifest snapshot reference safely inside target_dir."""
    if not snap_ref:
        return None
    ref_p = Path(str(snap_ref))
    if ".." in ref_p.parts:
        return None
    target_resolved = target_dir.resolve()
    if ref_p.is_absolute():
        if ref_p.is_file() and ref_p.resolve().parent == target_resolved:
            return ref_p
        return None
    if len(ref_p.parts) == 1:
        cand = target_dir / ref_p.name
        if cand.is_file() and cand.resolve().parent == target_resolved:
            return cand
        return None
    for base in (ROOT_DIR, *target_dir.parents):
        cand = base / ref_p
        if cand.is_file() and cand.resolve().parent == target_resolved:
            return cand
    return None


def resolve_verified_cached_snapshot(
    target_dir: Path,
    stem: str,
    url: str,
    *,
    snapshot_pattern: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[Tuple[Path, str, str, Dict[str, Any]]]]:
    """Resolve latest manifest for stem and verify normalized URL, snapshot file pattern, and SHA-256.

    Returns (manifest, verified_tuple) where verified_tuple is (path, sha256, html, manifest_entry)
    when valid, or None when absent/invalid. Distinguishes manifest-absent (None, None) from
    manifest-present-but-invalid (manifest, None).
    """
    manifest = latest_manifest(target_dir, stem)
    if manifest is None:
        return None, None

    norm_url = normalize_url(url)
    req_url = str(manifest.get("requested_url") or "")
    if not norm_url or not req_url or normalize_url(req_url) != norm_url:
        return manifest, None

    stored_norm = manifest.get("normalized_url")
    if stored_norm and str(stored_norm) != norm_url:
        return manifest, None

    snap_ref = manifest.get("snapshot_file") or manifest.get("snapshot_path")
    snap_path = _resolve_snapshot_in_dir(target_dir, snap_ref)
    if snap_path is None:
        return manifest, None

    pat = snapshot_pattern or f"{stem}.*.html"
    if not fnmatch.fnmatchcase(snap_path.name, pat):
        return manifest, None

    expected_sha = str(manifest.get("content_sha256") or "").strip().lower()
    if not expected_sha:
        return manifest, None

    raw_bytes = snap_path.read_bytes()
    actual_sha = hashlib.sha256(raw_bytes).hexdigest().lower()
    if actual_sha != expected_sha:
        return manifest, None

    snap_sha = str(manifest.get("snapshot_sha256") or "").strip().lower()
    if snap_sha and snap_sha != actual_sha:
        return manifest, None

    html = raw_bytes.decode("utf-8", errors="replace")
    entry = _public_manifest_entry(manifest, fallback_url=url, sha256=actual_sha)
    return manifest, (snap_path, actual_sha, html, entry)


def _fetch_live_html_with_meta(url: str, timeout: int = 15) -> Tuple[str, str]:
    """Fetch HTML via guarded_get and return (html_text, final_url), raising IngestionError on non-200."""
    resp = guarded_get(url, headers=DEFAULT_HEADERS, timeout=timeout, getter=requests.get)
    if resp.status_code != 200:
        raise IngestionError(f"HTTP {resp.status_code} fetching {url}")
    resp_url = getattr(resp, "url", None)
    final_url = resp_url.strip() if isinstance(resp_url, str) and resp_url.strip() else url
    return resp.text, final_url


def _fetch_live_html(url: str, timeout: int = 15) -> str:
    """Fetch HTML via opi.net_guard.guarded_get and raise IngestionError on non-200 status."""
    html, _ = _fetch_live_html_with_meta(url, timeout=timeout)
    return html


def fetch_and_save_evidence(
    url: str,
    category: str,
    listing_date: str,
    company: str,
    timeout: int = 15,
    offline_cache: bool = False,
) -> tuple[Path, str, str]:
    """Fetch URL (or verified offline cache), save immutable snapshot + manifest, return (path, sha256, html)."""
    slug = slugify(company)
    norm_url = normalize_url(url)
    url_hash12 = url_cache_hash(url)
    stem = f"{listing_date}_{slug}_{url_hash12}"
    target_dir = ROOT_DIR / "data" / "evidence" / category

    if offline_cache:
        _, verified = resolve_verified_cached_snapshot(
            target_dir,
            stem,
            url,
            snapshot_pattern=f"{stem}.*.html",
        )
        if verified is not None:
            cached_path, cached_sha, cached_html, _ = verified
            return cached_path, cached_sha, cached_html

    html, final_url = _fetch_live_html_with_meta(url, timeout=timeout)
    # A conflicting fresh page must never seed the cache under the stale date.
    if category == "research":
        _check_listing_date(html, listing_date)
    html_bytes = html.encode("utf-8", errors="replace")
    sha256 = hashlib.sha256(html_bytes).hexdigest()

    target_dir.mkdir(parents=True, exist_ok=True)
    target_file = write_immutable(target_dir, stem, ".html", html_bytes)
    manifest = {
        "requested_url": url,
        "normalized_url": norm_url,
        "final_url": final_url,
        "accessed_at": datetime.now(timezone.utc).isoformat(),
        "content_sha256": sha256,
        "parser_version": PARSER_VERSION,
        "snapshot_file": target_file.name,
        "snapshot_sha256": sha256,
        "category": category,
        "company": company,
        "listing_date": listing_date,
    }
    write_manifest_revision(target_dir, stem, manifest)
    return target_file, sha256, html


def fetch_and_save_evidence_with_manifest(
    url: str,
    category: str,
    listing_date: str,
    company: str,
    timeout: int = 15,
    offline_cache: bool = False,
) -> tuple[Path, str, str, Dict[str, Any]]:
    """Fetch or reuse verified cached evidence and return (path, sha256, html, manifest_entry)."""
    target_file, sha256, html = fetch_and_save_evidence(
        url,
        category,
        listing_date,
        company,
        timeout=timeout,
        offline_cache=offline_cache,
    )
    stem = f"{listing_date}_{slugify(company)}_{url_cache_hash(url)}"
    target_dir = ROOT_DIR / "data" / "evidence" / category
    manifest = latest_manifest(target_dir, stem) or {}
    entry = _public_manifest_entry(manifest, fallback_url=url, sha256=sha256)
    return target_file, sha256, html, entry


def _retrieve_html_with_manifest(
    url: str,
    category: str,
    listing_date: str,
    company: str,
    save_evidence: bool,
    offline_cache: bool = False,
) -> Tuple[str, Optional[Dict[str, Any]]]:
    """Retrieve HTML and optional manifest metadata via evidence cache or direct HTTP."""
    if save_evidence:
        _, _, html, manifest_entry = fetch_and_save_evidence_with_manifest(
            url,
            category,
            listing_date,
            company,
            offline_cache=offline_cache,
        )
        return html, manifest_entry
    return _fetch_live_html(url, timeout=15), None


def _retrieve_html(
    url: str,
    category: str,
    listing_date: str,
    company: str,
    save_evidence: bool,
    offline_cache: bool = False,
) -> str:
    """Retrieve HTML via evidence cache when save_evidence=True, or directly via HTTP when False."""
    html, _ = _retrieve_html_with_manifest(
        url,
        category,
        listing_date,
        company,
        save_evidence,
        offline_cache=offline_cache,
    )
    return html


def ingest_ipo_data(
    company: str,
    listing_date: str,
    close_date: str,
    overview_url: str,
    subscription_url: str,
    gmp_url: Optional[str] = None,
    proposed_values: Optional[Dict[str, Any]] = None,
    save_evidence: bool = True,
    offline_cache: bool = False,
    forward_terms: bool = False,
) -> Dict[str, Any]:
    """Ingest, snapshot (unless save_evidence=False), deterministically parse, and enforce that supplied values match parsed values."""
    evidence_manifests: Dict[str, Dict[str, Any]] = {}

    # 1. Fetch & parse overview
    overview_html, overview_manifest = _retrieve_html_with_manifest(
        overview_url, "research", listing_date, company, save_evidence, offline_cache=offline_cache
    )
    # Fresh snapshots were checked before writing. Also cover unsaved and cached reads.
    if not save_evidence or offline_cache:
        _check_listing_date(overview_html, listing_date)
    parsed_overview = parse_chittorgarh_overview(overview_html)
    if overview_manifest is not None:
        evidence_manifests["overview"] = overview_manifest

    # 2. Fetch & parse subscription
    sub_html, sub_manifest = _retrieve_html_with_manifest(
        subscription_url, "subscription", listing_date, company, save_evidence, offline_cache=offline_cache
    )
    parsed_sub = parse_chittorgarh_subscription(sub_html)
    if sub_manifest is not None:
        evidence_manifests["subscription"] = sub_manifest

    # 3. Fetch & parse GMP
    parsed_gmp = None
    gmp_as_of = None
    if gmp_url and str(gmp_url).strip():
        gmp_html, gmp_manifest = _retrieve_html_with_manifest(
            gmp_url, "gmp", listing_date, company, save_evidence, offline_cache=offline_cache
        )
        parsed_gmp, gmp_as_of = parse_investorgain_gmp(gmp_html, close_date)
        if gmp_manifest is not None:
            evidence_manifests["gmp"] = gmp_manifest

    combined_parsed: Dict[str, Any] = {
        **parsed_overview,
        **parsed_sub,
    }
    if parsed_gmp is not None:
        combined_parsed["gmp_pct"] = parsed_gmp
        combined_parsed["gmp_as_of_date"] = gmp_as_of

    if forward_terms:
        from opi.offer_terms import FIELDS, _source, extract, reconcile
        terms, sources = reconcile(company, close_date, overview_url, overview_html)
        if (not terms and not offline_cache and overview_manifest and sub_manifest
                and _source(company, overview_url) == "overview"
                and normalize_url(overview_manifest["final_url"]) == normalize_url(overview_url)
                and normalize_url(sub_manifest["final_url"]) == normalize_url(subscription_url)):
            # Distinguish absent early receipts from a broken or wrong-issuer page.
            # No values from this diagnostic enter the feature vector.
            try:
                late, _ = extract(overview_html, company, close_date)
                combined_parsed["complete_late_overview"] = all(
                    k in late and parsed_overview.get(k, late[k]) == late[k] for k in FIELDS
                )
            except IngestionError:
                pass
        for field in FIELDS:
            observed = combined_parsed.pop(field, None)
            if field in terms:
                if observed is not None and observed != terms[field]:
                    raise IngestionError(f"Conflicting overview for {field}")
                combined_parsed[field] = terms[field]
                evidence_manifests[field] = sources[field]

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

    if save_evidence and evidence_manifests:
        combined_parsed["evidence_manifests"] = evidence_manifests

    return combined_parsed
