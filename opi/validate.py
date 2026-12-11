"""Validation module for IPO features, timing constraints, and data leakage checks."""

import re
from datetime import datetime, date, time, timezone, timedelta
from typing import Dict, Any, List, Tuple, Optional
import pandas as pd

IST = timezone(timedelta(hours=5, minutes=30))

MAX_SUBSCRIPTION_MULTIPLE = 10_000


REQUIRED_NUMERIC_FIELDS = [
    "issue_size_cr", "lot_size", "sub_qib", "sub_nii", "sub_retail", "sub_total"
]

_MONTH_NAMES = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}


def _parse_gmp_as_of_date(raw_str: str, close_dt: date) -> date:
    """Parse GMP as_of_date from ISO timestamps or raw InvestorGain date strings."""
    cleaned = re.sub(r"\s*sub\s*:.*$", "", str(raw_str).strip(), flags=re.IGNORECASE).strip()
    cleaned = re.sub(r"[^0-9a-zA-Z)\]]+$", "", cleaned).strip()
    cleaned = re.sub(r"\s*[\(\[][^)\]]*[\)\]]$", "", cleaned).strip()
    cleaned = re.sub(r"[^0-9a-zA-Z]+$", "", cleaned).strip()
    cleaned = re.sub(r"(\d{1,2}:\d{2}(?::\d{2})?)\s*[CO]$", r"\1", cleaned)
    if not cleaned:
        raise ValueError(f"Empty GMP as_of_date: {raw_str!r}")

    if re.search(r"(?<!\d)\d{4}(?!\d)", cleaned):
        if re.fullmatch(r"\d{4}", cleaned):
            raise ValueError(f"Incomplete GMP as_of_date: {raw_str!r}")
        parsed_ts = pd.to_datetime(cleaned)
        if pd.isna(parsed_ts):
            raise ValueError(f"Unparseable GMP as_of_date: {raw_str!r}")
        return parsed_ts.date()

    m = re.match(
        r"^(\d{1,2})[-\s]([A-Za-z]{3,9})(?:\s+(?:[01]?\d|2[0-3]):[0-5]\d(?::[0-5]\d)?(?:\s*(?:AM|PM|IST|UTC))?)?$",
        cleaned,
        re.IGNORECASE,
    )
    if not m:
        raise ValueError(f"Unrecognized GMP as_of_date format: {raw_str!r}")

    day = int(m.group(1))
    month = _MONTH_NAMES.get(m.group(2).lower())
    if month is None:
        raise ValueError(f"Unknown month in GMP as_of_date: {raw_str!r}")

    year = close_dt.year
    if close_dt.month == 1 and month == 12:
        year -= 1
    elif close_dt.month == 12 and month == 1:
        year += 1

    return date(year, month, day)


def validate_timing_and_leakage(
    close_date_str: str,
    listing_date_str: str,
    scored_at_str: str,
    notes: Optional[str] = "",
    gmp_as_of_date_str: Optional[str] = None
) -> Tuple[bool, List[str]]:
    """Validate timing order, bidding cutoff, and leakage rules.
    
    Rules:
    - Scored strictly after 18:00 on issue close date.
    - Scored strictly before listing date.
    - GMP as of date not after close date or on/after listing date.
    - Notes must not indicate interim / live bidding (Day 1 / Day 2 / live).
    """
    issues = []
    
    try:
        close_dt = pd.to_datetime(close_date_str).date()
        listing_dt = pd.to_datetime(listing_date_str).date()
        parsed_dt = pd.to_datetime(scored_at_str)
        if parsed_dt.tzinfo is None:
            scored_dt = parsed_dt.tz_localize(IST)
        else:
            scored_dt = parsed_dt.tz_convert(IST)
    except Exception as e:
        return False, [f"Date parsing error: {e}"]

    # 1. Date order check
    if close_dt >= listing_dt:
        issues.append(f"Close date ({close_dt}) must be strictly before listing date ({listing_dt})")

    # 2. Scored before listing date
    if scored_dt.date() >= listing_dt:
        issues.append(f"Scored at timestamp ({scored_dt}) must be strictly before listing date ({listing_dt})")

    # 3. Scored after bidding closed (18:00 on close date) (H-14: IST timezone comparison)
    bidding_close_cutoff = datetime.combine(close_dt, time(18, 0), tzinfo=IST)
    if scored_dt.to_pydatetime() < bidding_close_cutoff:
        issues.append(f"Scored at ({scored_dt}) is before bidding closed at 18:00 IST on {close_dt}")

    # 4. Interim / live bidding flag (M-14: word boundary check; avoid matching 'delivery')
    if notes:
        if re.search(r"\b(?:day\s*[12]|live\s+bidding|live\s+subscription)\b", str(notes), re.IGNORECASE):
            issues.append(f"Interim/live subscription detected in notes ('{notes}'); only final subscription permitted")

    # 5. GMP leakage check
    if gmp_as_of_date_str:
        try:
            gmp_as_of = _parse_gmp_as_of_date(gmp_as_of_date_str, close_dt)
            if gmp_as_of > close_dt:
                issues.append(f"GMP as_of_date ({gmp_as_of}) cannot be after close date ({close_dt})")
            if gmp_as_of >= listing_dt:
                issues.append(f"GMP as_of_date ({gmp_as_of}) cannot be on or after listing date ({listing_dt})")
        except Exception as e:
            issues.append(f"Invalid GMP as_of_date: {e}")

    return len(issues) == 0, issues


def validate_ipo_features(features: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """Validate feature availability, types, and plausible domain bounds."""
    issues = []

    # Check required numeric fields
    for field in REQUIRED_NUMERIC_FIELDS:
        val = features.get(field)
        if val is None or pd.isna(val):
            issues.append(f"Missing required numeric field: '{field}'")
        else:
            try:
                num = float(val)
                if field in ("issue_size_cr", "lot_size") and num <= 0:
                    issues.append(f"Field '{field}' must be positive, got {num}")
                elif "sub_" in field and num < 0:
                    issues.append(f"Field '{field}' cannot be negative, got {num}")
                elif field.startswith("sub_") and not 0 <= num <= MAX_SUBSCRIPTION_MULTIPLE:
                    issues.append(f"Implausible subscription multiple for '{field}': {num}")
            except (ValueError, TypeError):
                issues.append(f"Field '{field}' could not be converted to float: {val}")

    # GMP range check if provided
    gmp_val = features.get("gmp_pct")
    if gmp_val is not None and not pd.isna(gmp_val) and str(gmp_val).strip() != "":
        try:
            gmp_num = float(gmp_val)
            if gmp_num < -50.0 or gmp_num > 300.0:
                issues.append(f"GMP percentage {gmp_num}% is outside plausible range [-50%, 300%]")
        except (ValueError, TypeError):
            issues.append(f"Invalid GMP value: {gmp_val}")

    return len(issues) == 0, issues


def validate_mainboard_issue_class(features: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """Reject explicitly non-equity-mainboard issue classes before discovery or alerting."""
    issues = []
    company = str(features.get("company", "")).lower()
    notes = " ".join(str(features.get(key) or "") for key in ("notes", "type")).lower()
    exchange = str(features.get("exchange", "")).upper()
    
    # Whole-word, case-insensitive checks avoid rejecting an issuer such as Cosmetics Ltd.
    for keyword in ("sme", "fpo", "rights issue", "invit", "reit", "infrastructure investment trust", "real estate investment trust"):
        pattern = r"\b" + re.escape(keyword) + r"\b"
        if re.search(pattern, company, re.IGNORECASE) or f"({keyword})" in company:
            issues.append(f"Company name contains '{keyword}', indicating non-mainboard issue")
        if re.search(pattern, notes, re.IGNORECASE):
            issues.append(f"Notes indicate non-mainboard issue category: '{keyword}'")

    if re.search(r"\b(?:sme|emerge)\b", exchange, re.IGNORECASE):
        issues.append(f"Exchange '{exchange}' indicates SME segment")

    return len(issues) == 0, issues


def validate_mainboard_eligibility(features: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """Validate issue class plus numeric Mainboard scoring eligibility."""
    _, issues = validate_mainboard_issue_class(features)

    # Mainboard minimum capital / issue size check
    issue_size = features.get("issue_size_cr")
    if issue_size is not None and pd.notna(issue_size):
        try:
            size_num = float(issue_size)
            if size_num < 25.0:
                issues.append(f"Issue size (INR {size_num} Cr) is below standard Mainboard threshold (INR 25 Cr)")
        except (ValueError, TypeError):
            pass

    return len(issues) == 0, issues


def determine_prediction_mode(
    close_date_str: str,
    listing_date_str: str,
    scored_at_str: Optional[str] = None,
    notes: Optional[str] = ""
) -> Tuple[str, List[str]]:
    """Determine whether scoring is PREVIEW (bidding ongoing) or FORWARD_ELIGIBLE (post-close).
    
    Returns:
        mode: "PREVIEW", "FORWARD_ELIGIBLE", or "INVALID"
        reasons: list of explanatory reasons
    """
    reasons = []
    try:
        close_dt = pd.to_datetime(close_date_str).date()
        listing_dt = pd.to_datetime(listing_date_str).date()
        if scored_at_str:
            s_ts = pd.to_datetime(scored_at_str)
            if s_ts.tzinfo is None:
                scored_dt = s_ts.tz_localize(IST)
            else:
                scored_dt = s_ts.tz_convert(IST)
        else:
            scored_dt = datetime.now(IST)
    except Exception as e:
        return "INVALID", [f"Date parsing error: {e}"]

    # Check if listing date passed
    if scored_dt.date() >= listing_dt:
        return "INVALID", [f"Scored date ({scored_dt.date()}) is on or after listing date ({listing_dt})"]

    # Check bidding close cutoff (18:00 IST on close date)
    bidding_close_cutoff = datetime.combine(close_dt, time(18, 0), tzinfo=IST)
    if scored_dt < bidding_close_cutoff or (notes and re.search(r"\bday\s*[12]\b|\blive\b", str(notes), re.I)):
        reasons.append("Bidding is ongoing (scored before 18:00 IST on close date or live data). PREVIEW mode only — cannot be logged as FORWARD.")
        return "PREVIEW", reasons

    reasons.append("Bidding closed and listing date is in future. Eligible for FORWARD prediction logging.")
    return "FORWARD_ELIGIBLE", reasons


def validate_candidate_for_forward_logging(features: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """Comprehensive gate checking before writing a FORWARD row to prediction_log.csv."""
    all_issues = []
    
    # 1. Mainboard check
    mb_ok, mb_issues = validate_mainboard_eligibility(features)
    if not mb_ok:
        all_issues.extend(mb_issues)

    # 2. Timing and leakage check
    scored_at = str(features.get("scored_at")) if features.get("scored_at") else datetime.now(IST).isoformat()
    t_ok, t_issues = validate_timing_and_leakage(
        close_date_str=str(features.get("close_date", "")),
        listing_date_str=str(features.get("listing_date", "")),
        scored_at_str=scored_at,
        notes=str(features.get("notes", "")),
        gmp_as_of_date_str=str(features.get("gmp_as_of_date", "")) if features.get("gmp_as_of_date") else None
    )
    if not t_ok:
        all_issues.extend(t_issues)

    # 3. Feature bounds
    f_ok, f_issues = validate_ipo_features(features)
    if not f_ok:
        all_issues.extend(f_issues)

    # 4. Mode must be FORWARD_ELIGIBLE
    mode, mode_reasons = determine_prediction_mode(
        close_date_str=str(features.get("close_date", "")),
        listing_date_str=str(features.get("listing_date", "")),
        scored_at_str=scored_at,
        notes=str(features.get("notes", ""))
    )
    if mode != "FORWARD_ELIGIBLE":
        all_issues.append(f"Candidate mode is '{mode}', not 'FORWARD_ELIGIBLE': {'; '.join(mode_reasons)}")

    return len(all_issues) == 0, all_issues

