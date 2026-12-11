"""
Stage 'preview' alert runner for OPI.
Evaluates Mainboard IPOs closing today (IST) at 11:45 AM IST snapshot.
Ingests live subscription, fetches GMP with timestamp, executes model scoring
in PREVIEW mode, applies preregistered decision rules, logs to predictions/preview_log.csv,
and dispatches Telegram preview alerts.
"""

from datetime import datetime, date, timezone, timedelta
import csv
import io
import json
import logging
import math
import os
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple
import pandas as pd

from opi.alert_state import already_sent, claim_alert, record_alert_sent
from opi.discover import discover_ipos, get_today_ist
from opi.notify import send_telegram, stage_route
from opi.score import score_ipo
from opi.validate import determine_prediction_mode, validate_mainboard_issue_class

logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_PREVIEW_CSV = ROOT_DIR / "predictions" / "preview_log.csv"

PREVIEW_COLUMNS = [
    "scored_at_ist",
    "company",
    "open_date",
    "close_date",
    "listing_date",
    "issue_price",
    "lot_size",
    "sub_qib",
    "sub_nii",
    "sub_retail",
    "sub_total",
    "gmp_pct",
    "gmp_source",
    "gmp_as_of",
    "pred_gain_pct",
    "pred_prob_gt10",
    "pi_lower",
    "pi_upper",
    "suggestion",
    "suggestion_basis",
    "features_snapshot_json",
    "run_id",
    "used_defaults",
    "fallback_fields",
    "input_source_states",
]

# Legacy baseline defaults historically substituted in preview scoring.
# Retained strictly for explicit allow_defaults=True NON-ACTIONABLE ESTIMATE runs only.
PREVIEW_DEFAULTS: Dict[str, Any] = {
    "nifty_30d_return": 2.0,
    "india_vix": 14.0,
    "recent_ipo_avg_gain": 10.0,
    "issue_size_cr": 500.0,
    "fresh_issue_pct": 50.0,
    "ofs_pct": 50.0,
    "sub_qib": 0.0,
    "sub_nii": 0.0,
    "sub_retail": 0.0,
    "exchange": "BOTH",
}

PREVIEW_NON_DEFAULTABLE_FIELDS: Tuple[str, ...] = ("issue_price", "lot_size", "sub_total")
PREVIEW_MACRO_FIELDS: Tuple[str, ...] = ("nifty_30d_return", "india_vix", "recent_ipo_avg_gain")
PREVIEW_REQUIRED_FIELDS: Tuple[str, ...] = (
    "issue_price",
    "lot_size",
    "issue_size_cr",
    "fresh_issue_pct",
    "ofs_pct",
    "sub_qib",
    "sub_nii",
    "sub_retail",
    "sub_total",
    "nifty_30d_return",
    "india_vix",
    "recent_ipo_avg_gain",
    "exchange",
)
PREVIEW_OPTIONAL_MODEL_FIELDS: Tuple[str, ...] = (
    "gmp_pct",
    "pe_ratio",
    "peer_median_pe",
    "debt_equity",
    "sector",
)

IST = timezone(timedelta(hours=5, minutes=30))


def compute_suggestion(
    gmp_pct: Optional[float],
    pred_gain: Optional[float],
    prob_gt10: Optional[float],
) -> Tuple[str, str]:
    """
    Compute Apply/Marginal/Skip suggestion according to Phase 21 preregistered v2 rules.
    T1 = 10.0%, Marginal band [5.0% to 10.0%) for GMP.
    T2 = 15.0% with P(gain > 10%) >= 0.60 for model fallback (no marginal band on model).
    """
    # Regime A: GMP observed
    if gmp_pct is not None and not pd.isna(gmp_pct):
        g = float(gmp_pct)
        if g >= 10.0:
            return "APPLY", f"Observed GMP (+{g:.1f}%) >= T1 (+10.0%)"
        elif 5.0 <= g < 10.0:
            return "MARGINAL: small expected gain, your call", f"Observed GMP (+{g:.1f}%) is in the marginal band [5.0% to 10.0%)"
        elif 0.0 <= g < 5.0:
            return "SKIP", f"Observed GMP (+{g:.1f}%) below 5.0% minimum threshold; historical mean return is flat/negative"
        else:
            return "SKIP", f"Negative GMP discount ({g:.1f}%) indicates elevated listing risk"

    # Regime B: No GMP recorded (Model fallback)
    if pred_gain is not None and not pd.isna(pred_gain) and prob_gt10 is not None and not pd.isna(prob_gt10):
        pg = float(pred_gain)
        p = float(prob_gt10)
        if pg >= 15.0 and p >= 0.60:
            return "APPLY", f"Model PREVIEW estimate ({pg:+.1f}%) >= T2 (+15.0%) with calibrated P(>10%) >= 60%"
        else:
            return "SKIP", f"Model PREVIEW estimate ({pg:+.1f}%) or calibrated probability ({p*100:.1f}%) below threshold"

    # Regime C: Critical missing data
    return "NO SUGGESTION", "Insufficient data to compute recommendation"


def get_n_listed(log_path: Optional[Path] = None) -> int:
    """Compute count of completed forward predictions (n_listed) dynamically from prediction_log.csv."""
    target_log = Path(log_path) if log_path else ROOT_DIR / "predictions" / "prediction_log.csv"
    if not target_log.exists():
        return 0
    try:
        df = pd.read_csv(target_log, dtype=str, keep_default_na=False)
        fwd = df[df["status"] == "FORWARD"]
        return int(pd.to_numeric(fwd["actual_gain_pct"], errors="coerce").notna().sum())
    except Exception:
        return 0


_MISSING_TEXT_VALUES = {"", "TBD", "₹TBD", "N/A", "NA", "NONE", "NAN", "NULL", "UNKNOWN", "-", "—"}


def _is_missing(val: Any) -> bool:
    """Return True if val is None, NaN/non-finite, or a blank/placeholder string; never treat 0/0.0 as missing."""
    if val is None:
        return True
    if isinstance(val, bool):
        return False
    if isinstance(val, (int, float)):
        return not math.isfinite(float(val))
    try:
        if not isinstance(val, (str, bytes, list, dict, tuple, set)) and pd.isna(val):
            return True
    except Exception:
        pass
    s = str(val).strip()
    if s.upper() in _MISSING_TEXT_VALUES:
        return True
    if s.lstrip("₹").strip().upper() in _MISSING_TEXT_VALUES:
        return True
    return False


def _first_present(*values: Any, default: Any = None) -> Any:
    """Return the first non-missing value (preserving 0 and 0.0)."""
    for val in values:
        if not _is_missing(val):
            return val
    return default


def _first_present_with_source(
    candidates: List[Tuple[Any, str]],
    default: Any = None,
    default_source: str = "missing",
) -> Tuple[Any, str]:
    """Return (value, source_label) for the first non-missing candidate."""
    for val, src in candidates:
        if not _is_missing(val):
            return val, src
    return default, default_source


def _parse_optional_gmp(raw_gmp: Any) -> Optional[float]:
    """Safely parse optional GMP percentage, returning None when missing/TBD/unparseable."""
    if _is_missing(raw_gmp):
        return None
    raw_gmp_clean = str(raw_gmp).strip().rstrip("%").replace("+", "").strip()
    if not raw_gmp_clean or raw_gmp_clean.upper() in _MISSING_TEXT_VALUES:
        return None
    try:
        parsed_gmp_val = float(raw_gmp_clean)
        return parsed_gmp_val if math.isfinite(parsed_gmp_val) else None
    except (ValueError, TypeError):
        return None


def format_preview_message(
    company: str,
    close_date: str,
    listing_date: str,
    issue_price: Any,
    lot_size: Any,
    sub_qib: Any,
    sub_nii: Any,
    sub_retail: Any,
    sub_total: Any,
    sub_as_of: str,
    gmp_pct: Optional[float],
    gmp_source: Optional[str],
    gmp_as_of: Optional[str],
    pred_gain: Optional[float],
    prob_gt10: Optional[float],
    pi_lower: Optional[float],
    pi_upper: Optional[float],
    suggestion: str,
    suggestion_basis: str,
    n_listed: Optional[int] = None,
    input_status: str = "OK",
    missing_fields: Optional[List[str]] = None,
    missing_reasons: Optional[Dict[str, str]] = None,
    used_defaults: bool = False,
    fallback_fields: Optional[Dict[str, Any]] = None,
    input_source_states: Optional[Dict[str, str]] = None,
) -> str:
    """Format standardized Telegram Preview alert matching preregistration."""
    if n_listed is None:
        n_listed = get_n_listed()
    # Min bid amount
    min_bid = "TBD"
    if not _is_missing(issue_price) and not _is_missing(lot_size):
        try:
            s_price = str(issue_price).replace("₹", "").replace(",", "").strip()
            nums = re.findall(r"\d+(?:\.\d+)?", s_price)
            p_val = float(nums[-1]) if nums else float(s_price)
            l_nums = re.findall(r"\d+", str(lot_size).replace(",", ""))
            l_val = int(l_nums[0]) if l_nums else int(lot_size)
            min_bid = f"₹{int(p_val * l_val):,}"
        except Exception:
            pass

    if _is_missing(issue_price):
        price_display = "TBD"
    else:
        cleaned_price = str(issue_price).strip().lstrip("₹").strip()
        price_display = "TBD" if _is_missing(cleaned_price) else f"₹{cleaned_price}"

    lot_display = "TBD" if _is_missing(lot_size) else str(lot_size).strip()
    listing_display = "TBD" if _is_missing(listing_date) else str(listing_date).strip()
    sub_as_of_display = "TBD" if _is_missing(sub_as_of) else str(sub_as_of).strip()

    # Format live subscription
    def fmt_sub(val: Any) -> str:
        if _is_missing(val):
            return "TBD"
        try:
            num = float(val)
            return "TBD" if pd.isna(num) else f"{num:.2f}x"
        except Exception:
            return str(val).strip() or "TBD"

    # Format GMP line (never print +-X.X%)
    if gmp_pct is not None and not pd.isna(gmp_pct):
        source_str = gmp_source or "Market"
        ts_str = f", as of {gmp_as_of}" if gmp_as_of else ""
        gmp_line = f"{float(gmp_pct):+.1f}% ({source_str}{ts_str})"
    else:
        gmp_line = "No GMP recorded"

    # Format Model lines (never print +-X.X%)
    if pred_gain is not None and not pd.isna(pred_gain):
        model_line = f"{float(pred_gain):+.1f}% (live subscription; model trained on final figures)"
    else:
        model_line = "Not available"

    if prob_gt10 is not None and not pd.isna(prob_gt10):
        prob_line = f"{float(prob_gt10)*100:.1f}%"
    else:
        prob_line = "Not available"

    if pi_lower is not None and pi_upper is not None and not pd.isna(pi_lower) and not pd.isna(pi_upper):
        pi_line = f"[{float(pi_lower):+.1f}%, {float(pi_upper):+.1f}%]"
    else:
        pi_line = "[N/A]"

    banner_prefix = ""
    if used_defaults:
        banner_prefix = "⚠️ NON-ACTIONABLE ESTIMATE (Legacy defaults substituted — not grounded)\n\n"

    disclosure_section = ""
    if input_status == "INCOMPLETE_INPUTS":
        m_fields = missing_fields or []
        m_reasons = missing_reasons or {}
        if m_fields:
            bullets = "\n".join(
                f"  • {f}: {m_reasons.get(f, 'missing/empty/TBD')}" for f in m_fields
            )
            disclosure_section = (
                f"\n⚠️ INCOMPLETE_INPUTS — Model scoring skipped (missing required fields):\n"
                f"{bullets}\n"
            )
        else:
            disclosure_section = "\n⚠️ INCOMPLETE_INPUTS — Model scoring skipped.\n"
    elif used_defaults:
        fb = fallback_fields or {}
        states = input_source_states or {}
        fb_lines = "\n".join(
            f"  • {f}: {val} (source: {states.get(f, 'default')})"
            for f, val in fb.items()
        )
        non_fb_summary = ", ".join(
            f"{f}={states[f]}" for f in PREVIEW_REQUIRED_FIELDS if f in states and f not in fb
        )
        disclosure_section = (
            f"\n📋 Substituted Defaults (Non-Actionable):\n"
            f"{fb_lines}\n"
            + (f"  • Grounded/live inputs: {non_fb_summary}\n" if non_fb_summary else "")
        )

    msg = (
        f"{banner_prefix}"
        f"🎯 OPI Preview: {company}\n"
        f"  • Model PREVIEW Estimate: {model_line}\n"
        f"Status: Bidding Closes Today (11:45 AM IST Snapshot)\n\n"
        f"📅 Key Dates:\n"
        f"  • Bidding Closes: Today ({close_date})\n"
        f"  • Expected Listing: {listing_display}\n"
        f"💰 Issue Price: {price_display} (Lot Size: {lot_display} shares = {min_bid})\n\n"
        f"📊 Live Subscription Status (as of {sub_as_of_display}):\n"
        f"  • QIB: {fmt_sub(sub_qib)}\n"
        f"  • NII: {fmt_sub(sub_nii)}\n"
        f"  • Retail: {fmt_sub(sub_retail)}\n"
        f"  • Total: {fmt_sub(sub_total)}\n\n"
        f"📈 Market Signals:\n"
        f"  • Grey Market Premium (GMP): {gmp_line}\n"
        f"  • Calibrated P(Gain > 10%): {prob_line}\n"
        f"  • 80% Conformal Prediction Interval: {pi_line}\n"
        f"{disclosure_section}\n"
        f"💡 Decision Suggestion: {suggestion}\n"
        f"  • Basis: {suggestion_basis}\n\n"
        f"⚠️ Sample Size Notice: n listed = {n_listed} of 30 (Provisional)\n"
        f"Decision aid only, not financial advice."
    )
    return msg


def ensure_preview_log_file(csv_path: Optional[Path] = None) -> Path:
    target_path = Path(csv_path) if csv_path else DEFAULT_PREVIEW_CSV
    if not target_path.exists():
        target_path.parent.mkdir(parents=True, exist_ok=True)
        with open(target_path, "w", encoding="utf-8") as f:
            f.write(",".join(PREVIEW_COLUMNS) + "\n")
        return target_path

    raw_text = target_path.read_text(encoding="utf-8")
    if not raw_text.strip():
        with open(target_path, "w", encoding="utf-8") as f:
            f.write(",".join(PREVIEW_COLUMNS) + "\n")
        return target_path

    lines = raw_text.splitlines(keepends=True)
    existing_header = next(csv.reader([lines[0].rstrip("\r\n")]))
    missing_cols = [c for c in PREVIEW_COLUMNS if c not in existing_header]
    if not missing_cols:
        return target_path

    # Additive header migration: append missing columns without altering any existing row data
    new_header = existing_header + missing_cols
    pad_str = "," * len(missing_cols)
    parsed_rows = list(csv.reader(io.StringIO(raw_text)))
    if len(parsed_rows) == len(lines):
        migrated_lines = [",".join(new_header) + "\n"]
        for row_line in lines[1:]:
            if row_line.endswith("\r\n"):
                migrated_lines.append(row_line[:-2] + pad_str + "\r\n")
            elif row_line.endswith("\n"):
                migrated_lines.append(row_line[:-1] + pad_str + "\n")
            elif row_line:
                migrated_lines.append(row_line + pad_str + "\n")
        target_path.write_text("".join(migrated_lines), encoding="utf-8")
    else:
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(new_header)
        for row in parsed_rows[1:]:
            if len(row) < len(new_header):
                row = row + [""] * (len(new_header) - len(row))
            writer.writerow(row)
        target_path.write_text(buf.getvalue(), encoding="utf-8")
    return target_path


def parse_numeric_or_cutoff(v: Any) -> Optional[float]:
    """Parse numeric value (preserving sign) or extract upper end of price band (cutoff price)."""
    if _is_missing(v) or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        fval = float(v)
        return fval if math.isfinite(fval) else None
    s = str(v).replace("₹", "").replace(",", "").strip()
    try:
        val = float(s)
        return val if math.isfinite(val) else None
    except (ValueError, TypeError):
        # Single signed numeric token with optional unit suffix (e.g. '-3.03%', '131.73x', '55 Shares')
        m_single = re.fullmatch(
            r"(?:Rs\.?\s*)?([-+]?\d+(?:\.\d+)?)\s*(?:%|x|Cr(?:ores?)?|Shares?)?",
            s,
            flags=re.IGNORECASE,
        )
        if m_single:
            val = float(m_single.group(1))
            return val if math.isfinite(val) else None
        # Price band / range fallback (e.g. 'Rs. 250 - 275 per share' -> upper end 275.0)
        nums = re.findall(r"\d+(?:\.\d+)?", s)
        if nums:
            val = float(nums[-1])
            return val if math.isfinite(val) else None
        return None


def _missing_reason_for(field: str, raw_val: Any, market_error: Optional[str]) -> str:
    """Return an explicit, human-readable missing reason for a required field."""
    if field in PREVIEW_MACRO_FIELDS and market_error:
        return str(market_error)
    if _is_missing(raw_val):
        if raw_val is None:
            return "missing/empty/TBD"
        if isinstance(raw_val, float) and not math.isfinite(raw_val):
            return "missing/NaN"
        s = str(raw_val).strip()
        return "missing/empty/TBD" if s == "" else f"missing/empty/TBD ({s!r})"
    return f"invalid/unparseable value ({raw_val!r})"


def prepare_preview_scoring_inputs(
    inputs: Dict[str, Any],
    source_states: Optional[Dict[str, str]] = None,
    allow_defaults: bool = False,
    market_error: Optional[str] = None,
) -> Dict[str, Any]:
    """Validate preview scoring inputs against model-derived required features.

    Enforces A07: never substitutes silent defaults unless allow_defaults=True,
    and refuses scoring if any non-defaultable field (issue_price, lot_size, sub_total)
    is missing.
    """
    src_map = source_states or {}
    resolved: Dict[str, Any] = {}
    raw_source_states: Dict[str, str] = {}
    raw_missing_reasons: Dict[str, str] = {}

    for field in PREVIEW_REQUIRED_FIELDS:
        if field == "issue_price":
            raw_val, src_key = _first_present_with_source(
                [(inputs.get("issue_price"), "issue_price"), (inputs.get("price_band"), "price_band")],
                default=inputs.get("issue_price"),
                default_source="issue_price",
            )
        elif field == "fresh_issue_pct":
            raw_val, src_key = _first_present_with_source(
                [(inputs.get("fresh_issue_pct"), "fresh_issue_pct"), (inputs.get("fresh_pct"), "fresh_pct")],
                default=inputs.get("fresh_issue_pct"),
                default_source="fresh_issue_pct",
            )
        else:
            raw_val = inputs.get(field)
            src_key = field

        if field == "exchange":
            if _is_missing(raw_val):
                raw_missing_reasons[field] = _missing_reason_for(field, raw_val, market_error)
            else:
                resolved[field] = str(raw_val).strip()
                st_val = src_map.get(field) or src_map.get(src_key)
                raw_source_states[field] = st_val if st_val in ("live", "snapshot") else "live"
        else:
            if _is_missing(raw_val):
                raw_missing_reasons[field] = _missing_reason_for(field, raw_val, market_error)
            else:
                parsed_num = parse_numeric_or_cutoff(raw_val)
                if parsed_num is None:
                    raw_missing_reasons[field] = _missing_reason_for(field, raw_val, market_error)
                else:
                    if field == "lot_size" and float(parsed_num).is_integer():
                        resolved[field] = int(parsed_num)
                    else:
                        resolved[field] = float(parsed_num)
                    st_val = src_map.get(field) or src_map.get(src_key)
                    raw_source_states[field] = st_val if st_val in ("live", "snapshot") else "live"

    missing_non_defaultable = [f for f in PREVIEW_NON_DEFAULTABLE_FIELDS if f in raw_missing_reasons]

    if not raw_missing_reasons:
        status = "OK"
        can_score = True
        missing_fields: List[str] = []
        missing_reasons: Dict[str, str] = {}
        used_defaults = False
        fallback_fields: Dict[str, Any] = {}
        input_source_states = dict(raw_source_states)
        label = ""
    elif allow_defaults and not missing_non_defaultable:
        fallback_fields = {}
        input_source_states = {}
        for field in PREVIEW_REQUIRED_FIELDS:
            if field in raw_missing_reasons:
                default_val = PREVIEW_DEFAULTS[field]
                resolved[field] = default_val
                fallback_fields[field] = default_val
                input_source_states[field] = "default"
            else:
                input_source_states[field] = raw_source_states[field]
        status = "OK"
        can_score = True
        missing_fields = []
        missing_reasons = {}
        used_defaults = len(fallback_fields) > 0
        label = "NON-ACTIONABLE ESTIMATE" if used_defaults else ""
    else:
        status = "INCOMPLETE_INPUTS"
        can_score = False
        missing_fields = [f for f in PREVIEW_REQUIRED_FIELDS if f in raw_missing_reasons]
        missing_reasons = {f: raw_missing_reasons[f] for f in missing_fields}
        used_defaults = False
        fallback_fields = {}
        input_source_states = {
            f: ("missing" if f in raw_missing_reasons else raw_source_states[f])
            for f in PREVIEW_REQUIRED_FIELDS
        }
        label = ""

    features: Optional[Dict[str, Any]] = None
    if can_score:
        raw_sector = inputs.get("sector")
        features = {
            "company": str(inputs.get("company") or "").strip(),
            "open_date": inputs.get("open_date") if not _is_missing(inputs.get("open_date")) else "",
            "close_date": inputs.get("close_date") if not _is_missing(inputs.get("close_date")) else "",
            "listing_date": inputs.get("listing_date") if not _is_missing(inputs.get("listing_date")) else "",
            "issue_price": resolved["issue_price"],
            "issue_size_cr": resolved["issue_size_cr"],
            "fresh_issue_pct": resolved["fresh_issue_pct"],
            "ofs_pct": resolved["ofs_pct"],
            "lot_size": resolved["lot_size"],
            "sub_qib": resolved["sub_qib"],
            "sub_nii": resolved["sub_nii"],
            "sub_retail": resolved["sub_retail"],
            "sub_total": resolved["sub_total"],
            "pe_ratio": parse_numeric_or_cutoff(inputs.get("pe_ratio")),
            "peer_median_pe": parse_numeric_or_cutoff(inputs.get("peer_median_pe")),
            "debt_equity": parse_numeric_or_cutoff(inputs.get("debt_equity")),
            "sector": None if _is_missing(raw_sector) else str(raw_sector).strip(),
            "exchange": resolved["exchange"],
            "gmp_pct": _parse_optional_gmp(inputs.get("gmp_pct")),
            "gmp_as_of_date": inputs.get("gmp_as_of_date") or inputs.get("gmp_as_of"),
            "nifty_30d_return": resolved["nifty_30d_return"],
            "india_vix": resolved["india_vix"],
            "recent_ipo_avg_gain": resolved["recent_ipo_avg_gain"],
            "notes": inputs.get("notes") or "",
        }

    return {
        "status": status,
        "can_score": can_score,
        "missing_fields": missing_fields,
        "missing_reasons": missing_reasons,
        "features": features,
        "used_defaults": used_defaults,
        "fallback_fields": fallback_fields,
        "input_source_states": input_source_states,
        "label": label,
    }


def run_preview_stage(
    candidates: Optional[List[Dict[str, Any]]] = None,
    dry_run: bool = False,
    run_id: Optional[str] = None,
    alerts_csv: Optional[Any] = None,
    preview_csv: Optional[Any] = None,
    as_of_date: Optional[str] = None,
    allow_defaults: bool = False,
) -> List[Dict[str, Any]]:
    """
    Run preview stage:
    1. Filter candidates closing today (IST) with BIDDING_OPEN status.
    2. Ingest live subscription & GMP.
    3. Score in PREVIEW mode.
    4. Log exclusively to preview_log.csv (never prediction_log.csv).
    5. Deliver alert and record in alerts_sent.csv.
    """
    route = stage_route("preview", dry_run)
    today_ist_str = get_today_ist()
    raw_as_of = as_of_date.strip() if isinstance(as_of_date, str) else as_of_date
    today_str = raw_as_of or today_ist_str
    parsed_as_of_ts = pd.to_datetime(today_str, errors="coerce")
    if pd.isna(parsed_as_of_ts):
        raise ValueError(f"Invalid as_of_date: {today_str!r}")
    if parsed_as_of_ts.tzinfo is not None:
        parsed_as_of_ts = parsed_as_of_ts.tz_convert(IST).tz_localize(None)
    parsed_as_of = parsed_as_of_ts.normalize().date()
    today_ist_dt = pd.to_datetime(today_ist_str).normalize().date()
    if parsed_as_of > today_ist_dt:
        raise ValueError(f"Refusing preview with future as_of_date {today_str} after today ({today_ist_str})")
    today_str = parsed_as_of.isoformat()
    target_preview_csv = Path(preview_csv) if preview_csv else DEFAULT_PREVIEW_CSV

    if candidates is None:
        raw_candidates = discover_ipos(as_of_date=today_str)
    else:
        raw_candidates = candidates

    sent_previews: List[Dict[str, Any]] = []

    for cand in raw_candidates:
        company = str(cand.get("company") or "").strip()
        close_date = "" if _is_missing(cand.get("close_date")) else str(cand.get("close_date")).strip()
        listing_date = "" if _is_missing(cand.get("listing_date")) else str(cand.get("listing_date")).strip()
        status = str(cand.get("status") or "").strip().upper()

        if not company or close_date != today_str:
            continue
        eligible, _ = validate_mainboard_issue_class(cand)
        if not eligible:
            continue
        if status not in ("BIDDING_OPEN", "UPCOMING"):
            continue

        # Check idempotency
        if already_sent(company, close_date, "preview", csv_path=alerts_csv):
            logger.info(f"Skipping {company}: preview alert already sent for close_date {close_date}.")
            continue

        # Validate prediction mode is strictly PREVIEW
        mode, reasons = determine_prediction_mode(
            close_date_str=close_date,
            listing_date_str=listing_date or "2099-01-01",
            notes="live bidding 11:45 AM preview",
        )
        if mode != "PREVIEW":
            logger.warning(f"Unexpected prediction mode '{mode}' for preview candidate {company}: {reasons}")

        # Extract features
        raw_overview = cand.get("overview_url")
        overview_url = None if _is_missing(raw_overview) else str(raw_overview).strip()
        raw_sub = _first_present(cand.get("sub_url"), cand.get("subscription_url"))
        sub_url = None if raw_sub is None else str(raw_sub).strip()
        if overview_url and not sub_url:
            try:
                from opi.discover import derive_subscription_url
                sub_url = derive_subscription_url(overview_url)
            except Exception:
                pass

        raw_gmp_url = cand.get("gmp_url")
        gmp_url = None if _is_missing(raw_gmp_url) else str(raw_gmp_url).strip()
        if not gmp_url and overview_url:
            try:
                from opi.gmp import discover_gmp_url
                gmp_url = discover_gmp_url(company, allow_network=True)
            except Exception:
                pass

        parsed: Dict[str, Any] = {}
        if overview_url and sub_url:
            try:
                from opi.ingest import ingest_ipo_data
                parsed = ingest_ipo_data(
                    company=company,
                    listing_date=listing_date or close_date,
                    close_date=close_date,
                    overview_url=overview_url,
                    subscription_url=sub_url,
                    gmp_url=gmp_url,
                    save_evidence=False,
                )
            except Exception as ing_err:
                logger.warning(f"Live ingestion failed for {company}: {ing_err}")

        # Extract features with genuine source-state tracking (cand="live", ingest="snapshot")
        issue_price, issue_price_src = _first_present_with_source(
            [
                (cand.get("issue_price"), "live"),
                (cand.get("price_band"), "live"),
                (parsed.get("issue_price"), "snapshot"),
                (parsed.get("price_band"), "snapshot"),
            ],
            default=_first_present(cand.get("issue_price"), cand.get("price_band"), default="TBD"),
            default_source="missing",
        )
        lot_size, lot_size_src = _first_present_with_source(
            [(cand.get("lot_size"), "live"), (parsed.get("lot_size"), "snapshot")],
            default=_first_present(cand.get("lot_size"), default="TBD"),
            default_source="missing",
        )
        issue_size_cr, issue_size_src = _first_present_with_source(
            [(cand.get("issue_size_cr"), "live"), (parsed.get("issue_size_cr"), "snapshot")],
        )
        fresh_issue_pct, fresh_src = _first_present_with_source(
            [
                (cand.get("fresh_issue_pct"), "live"),
                (cand.get("fresh_pct"), "live"),
                (parsed.get("fresh_issue_pct"), "snapshot"),
            ],
        )
        ofs_pct, ofs_src = _first_present_with_source(
            [(cand.get("ofs_pct"), "live"), (parsed.get("ofs_pct"), "snapshot")],
        )
        sub_qib, sub_qib_src = _first_present_with_source(
            [(cand.get("sub_qib"), "live"), (parsed.get("sub_qib"), "snapshot")],
        )
        sub_nii, sub_nii_src = _first_present_with_source(
            [(cand.get("sub_nii"), "live"), (parsed.get("sub_nii"), "snapshot")],
        )
        sub_retail, sub_retail_src = _first_present_with_source(
            [(cand.get("sub_retail"), "live"), (parsed.get("sub_retail"), "snapshot")],
        )
        sub_total, sub_total_src = _first_present_with_source(
            [(cand.get("sub_total"), "live"), (parsed.get("sub_total"), "snapshot")],
        )
        exchange_val, exchange_src = _first_present_with_source(
            [(cand.get("exchange"), "live"), (parsed.get("exchange"), "snapshot")],
        )
        sub_as_of = _first_present(
            cand.get("sub_as_of"),
            parsed.get("sub_as_of"),
            default=datetime.now(IST).strftime("%H:%M IST"),
        )

        raw_gmp = _first_present(cand.get("gmp_pct"), parsed.get("gmp_pct"))
        gmp_source = _first_present(
            cand.get("gmp_source"),
            parsed.get("gmp_source"),
            cand.get("source_url"),
            default="Market",
        )
        gmp_as_of = _first_present(
            cand.get("gmp_as_of"),
            parsed.get("gmp_as_of_date"),
            parsed.get("gmp_as_of"),
            default=datetime.now(IST).strftime("%Y-%m-%d %H:%M IST"),
        )

        # Safely parse optional gmp_pct (empty or 'TBD' must not raise ValueError)
        gmp_pct = _parse_optional_gmp(raw_gmp)

        nifty_30d, nifty_src = _first_present_with_source(
            [(cand.get("nifty_30d_return"), "live"), (parsed.get("nifty_30d_return"), "snapshot")],
        )
        vix_val, vix_src = _first_present_with_source(
            [(cand.get("india_vix"), "live"), (parsed.get("india_vix"), "snapshot")],
        )
        recent_avg, recent_src = _first_present_with_source(
            [(cand.get("recent_ipo_avg_gain"), "live"), (parsed.get("recent_ipo_avg_gain"), "snapshot")],
        )

        market_error: Optional[str] = None
        if any(_is_missing(v) for v in (nifty_30d, vix_val, recent_avg)):
            try:
                from scripts.score_ipo import MarketDataUnavailable, get_market_data
                fetched_nifty, fetched_vix, fetched_recent = get_market_data(as_of_date=close_date, save_evidence=not dry_run)
                if _is_missing(nifty_30d) and not _is_missing(fetched_nifty):
                    nifty_30d, nifty_src = fetched_nifty, "live"
                if _is_missing(vix_val) and not _is_missing(fetched_vix):
                    vix_val, vix_src = fetched_vix, "live"
                if _is_missing(recent_avg) and not _is_missing(fetched_recent):
                    recent_avg, recent_src = fetched_recent, "live"
            except MarketDataUnavailable as mdu_err:
                market_error = f"MarketDataUnavailable: {mdu_err}"
                logger.warning(f"Market data unavailable for preview ({company}, {close_date}): {mdu_err}")
            except ValueError as val_err:
                market_error = f"ValueError: {val_err}"
                logger.warning(f"Recent IPO / market data ValueError for preview ({company}, {close_date}): {val_err}")
            except Exception as me_err:
                market_error = f"{type(me_err).__name__}: {me_err}"
                logger.warning(f"Market macro fetch failed for preview ({company}, {close_date}): {me_err}")

        open_date_val = str(_first_present(cand.get("open_date"), default=close_date)).strip()
        gmp_as_of_feature = str(_first_present(parsed.get("gmp_as_of_date"), cand.get("gmp_as_of"), default=close_date)).strip()

        raw_inputs: Dict[str, Any] = {
            "company": company,
            "open_date": open_date_val,
            "close_date": close_date,
            "listing_date": listing_date or "2099-01-01",
            "issue_price": None if issue_price_src == "missing" else issue_price,
            "lot_size": None if lot_size_src == "missing" else lot_size,
            "issue_size_cr": issue_size_cr,
            "fresh_issue_pct": fresh_issue_pct,
            "ofs_pct": ofs_pct,
            "sub_qib": sub_qib,
            "sub_nii": sub_nii,
            "sub_retail": sub_retail,
            "sub_total": sub_total,
            "exchange": exchange_val,
            "nifty_30d_return": nifty_30d,
            "india_vix": vix_val,
            "recent_ipo_avg_gain": recent_avg,
            "gmp_pct": gmp_pct,
            "gmp_as_of_date": gmp_as_of_feature,
            "pe_ratio": _first_present(cand.get("pe_ratio"), parsed.get("pe_ratio")),
            "peer_median_pe": _first_present(cand.get("peer_median_pe"), parsed.get("peer_median_pe")),
            "debt_equity": _first_present(cand.get("debt_equity"), parsed.get("debt_equity")),
            "sector": _first_present(cand.get("sector"), parsed.get("sector")),
            "notes": cand.get("notes") or "live bidding 11:45 AM preview",
        }
        source_states: Dict[str, str] = {
            "issue_price": issue_price_src,
            "lot_size": lot_size_src,
            "issue_size_cr": issue_size_src,
            "fresh_issue_pct": fresh_src,
            "ofs_pct": ofs_src,
            "sub_qib": sub_qib_src,
            "sub_nii": sub_nii_src,
            "sub_retail": sub_retail_src,
            "sub_total": sub_total_src,
            "exchange": exchange_src,
            "nifty_30d_return": nifty_src,
            "india_vix": vix_src,
            "recent_ipo_avg_gain": recent_src,
        }

        prep = prepare_preview_scoring_inputs(
            raw_inputs,
            source_states=source_states,
            allow_defaults=allow_defaults,
            market_error=market_error,
        )

        # Execute model scoring strictly when validation passes
        pred_gain = None
        prob_gt10 = None
        pi_lower = None
        pi_upper = None
        if prep["can_score"] and prep["features"] is not None:
            features_json = "{}"
            try:
                score_res = score_ipo(prep["features"])
                pred_gain = score_res.get("predicted_gain_pct")
                prob_gt10 = score_res.get("prob_gt10")
                ci = score_res.get("conformal_interval_80", [None, None])
                pi_lower, pi_upper = ci[0], ci[1]
                features_json = json.dumps(prep["features"])
            except Exception as e:
                logger.warning(f"Could not compute model score for {company}: {e}")
        else:
            features_json = json.dumps({
                "status": prep["status"],
                "missing_fields": prep["missing_fields"],
                "missing_reasons": prep["missing_reasons"],
            })

        # Compute recommendation rule
        suggestion, suggestion_basis = compute_suggestion(
            gmp_pct=gmp_pct,
            pred_gain=pred_gain,
            prob_gt10=prob_gt10,
        )
        if prep["status"] == "INCOMPLETE_INPUTS" and suggestion == "NO SUGGESTION":
            suggestion_basis = (
                f"{suggestion_basis} (INCOMPLETE_INPUTS: missing {', '.join(prep['missing_fields'])})"
            )

        dynamic_n_listed = get_n_listed(preview_csv.parent / "prediction_log.csv" if preview_csv else None)

        # Format message
        message_text = format_preview_message(
            company=company,
            close_date=close_date,
            listing_date=listing_date,
            issue_price=issue_price,
            lot_size=lot_size,
            sub_qib=sub_qib,
            sub_nii=sub_nii,
            sub_retail=sub_retail,
            sub_total=sub_total,
            sub_as_of=sub_as_of,
            gmp_pct=gmp_pct,
            gmp_source=gmp_source,
            gmp_as_of=gmp_as_of,
            pred_gain=pred_gain,
            prob_gt10=prob_gt10,
            pi_lower=pi_lower,
            pi_upper=pi_upper,
            suggestion=suggestion,
            suggestion_basis=suggestion_basis,
            n_listed=dynamic_n_listed,
            input_status=prep["status"],
            missing_fields=prep["missing_fields"],
            missing_reasons=prep["missing_reasons"],
            used_defaults=prep["used_defaults"],
            fallback_fields=prep["fallback_fields"],
            input_source_states=prep["input_source_states"],
        )

        # Deliver message
        if not dry_run and not claim_alert(company, "preview", alerts_csv):
            continue
        success = send_telegram(message_text, dry_run=dry_run, **route)
        if success:
            delivery_state = "DRY_RUN" if dry_run else "SENT"
            result_status = "INCOMPLETE_INPUTS" if prep["status"] == "INCOMPLETE_INPUTS" else delivery_state
            if not dry_run:
                # Append strictly to preview_log.csv
                target_preview_csv = ensure_preview_log_file(target_preview_csv)
                sent_at = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")
                row_data = {
                    "scored_at_ist": sent_at,
                    "company": company,
                    "open_date": str(_first_present(cand.get("open_date"), default="")),
                    "close_date": close_date,
                    "listing_date": listing_date,
                    "issue_price": str(issue_price),
                    "lot_size": str(lot_size),
                    "sub_qib": str(sub_qib) if sub_qib is not None else "",
                    "sub_nii": str(sub_nii) if sub_nii is not None else "",
                    "sub_retail": str(sub_retail) if sub_retail is not None else "",
                    "sub_total": str(sub_total) if sub_total is not None else "",
                    "gmp_pct": str(gmp_pct) if gmp_pct is not None else "",
                    "gmp_source": str(gmp_source),
                    "gmp_as_of": str(gmp_as_of),
                    "pred_gain_pct": str(pred_gain) if pred_gain is not None else "",
                    "pred_prob_gt10": str(prob_gt10) if prob_gt10 is not None else "",
                    "pi_lower": str(pi_lower) if pi_lower is not None else "",
                    "pi_upper": str(pi_upper) if pi_upper is not None else "",
                    "suggestion": suggestion,
                    "suggestion_basis": suggestion_basis,
                    "features_snapshot_json": features_json,
                    "run_id": str(run_id or os.environ.get("GITHUB_RUN_ID", "local")),
                    "used_defaults": str(bool(prep["used_defaults"])),
                    "fallback_fields": json.dumps(prep["fallback_fields"]),
                    "input_source_states": json.dumps(prep["input_source_states"]),
                }
                with open(target_preview_csv, "r", encoding="utf-8") as hf:
                    header_cols = next(csv.reader([hf.readline().rstrip("\r\n")]), PREVIEW_COLUMNS)
                pd.DataFrame([row_data], columns=header_cols).to_csv(
                    target_preview_csv, mode="a", header=False, index=False
                )

                # Record alert in alerts_sent.csv
                record_alert_sent(
                    company=company,
                    close_date=close_date,
                    listing_date=listing_date,
                    alert_type="preview",
                    stage="preview",
                    text=message_text,
                    run_id=run_id,
                    csv_path=alerts_csv,
                )

                logger.info(f"Preview alert delivered for {company} ({result_status}).")
            else:
                logger.info(f"[DRY RUN] Preview alert simulated for {company} ({result_status}).")

            sent_previews.append(
                {
                    "company": company,
                    "close_date": close_date,
                    "suggestion": suggestion,
                    "status": result_status,
                    "delivery_status": delivery_state,
                    "input_status": prep["status"],
                    "missing_fields": prep["missing_fields"],
                    "missing_reasons": prep["missing_reasons"],
                    "used_defaults": prep["used_defaults"],
                    "fallback_fields": prep["fallback_fields"],
                    "input_source_states": prep["input_source_states"],
                    "label": prep["label"],
                }
            )
        else:
            raise RuntimeError(f"Failed to deliver preview alert for {company}.")

    return sent_previews
