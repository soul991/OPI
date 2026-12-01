"""
Stage 'preview' alert runner for OPI.
Evaluates Mainboard IPOs closing today (IST) at 11:45 AM IST snapshot.
Ingests live subscription, fetches GMP with timestamp, executes model scoring
in PREVIEW mode, applies preregistered decision rules, logs to predictions/preview_log.csv,
and dispatches Telegram preview alerts.
"""

from datetime import datetime, date, timezone, timedelta
import json
import logging
import os
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple
import pandas as pd

from opi.alert_state import already_sent, record_alert_sent
from opi.discover import discover_ipos, get_today_ist
from opi.notify import send_telegram
from opi.score import score_ipo
from opi.validate import determine_prediction_mode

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
]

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


_MISSING_TEXT_VALUES = {"", "TBD", "₹TBD", "NONE", "NAN"}


def _is_missing(val: Any) -> bool:
    """Return True if val is None, NaN, or a blank/placeholder string; never treat 0/0.0 as missing."""
    if val is None:
        return True
    if isinstance(val, bool):
        return False
    if isinstance(val, (int, float)):
        return bool(pd.isna(val))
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

    msg = (
        f"🎯 OPI PREVIEW ALERT: {company}\n"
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
        f"  • Model PREVIEW Estimate: {model_line}\n"
        f"  • Calibrated P(Gain > 10%): {prob_line}\n"
        f"  • 80% Conformal Prediction Interval: {pi_line}\n\n"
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


def parse_numeric_or_cutoff(v: Any) -> Optional[float]:
    """Parse numeric value or extract upper end of price band (cutoff price)."""
    if _is_missing(v):
        return None
    s = str(v).replace("₹", "").replace(",", "").strip()
    try:
        val = float(s)
        return None if pd.isna(val) else val
    except (ValueError, TypeError):
        nums = re.findall(r"\d+(?:\.\d+)?", s)
        if nums:
            return float(nums[-1])  # Upper end of band (cut-off)
        return None


def _float_or_default(val: Any, default: float) -> float:
    """Parse float/cutoff from val, returning default only when val is missing/unparseable."""
    parsed_val = parse_numeric_or_cutoff(val)
    return default if parsed_val is None else parsed_val


def run_preview_stage(
    candidates: Optional[List[Dict[str, Any]]] = None,
    dry_run: bool = False,
    run_id: Optional[str] = None,
    alerts_csv: Optional[Any] = None,
    preview_csv: Optional[Any] = None,
    as_of_date: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Run preview stage:
    1. Filter candidates closing today (IST) with BIDDING_OPEN status.
    2. Ingest live subscription & GMP.
    3. Score in PREVIEW mode.
    4. Log exclusively to preview_log.csv (never prediction_log.csv).
    5. Deliver alert and record in alerts_sent.csv.
    """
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
        ipo_type = cand.get("type") or "Mainboard"

        if not company or close_date != today_str:
            continue
        if ipo_type and "sme" in str(ipo_type).lower():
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

        # Extract features without clobbering 0 / 0.0 and treating blank/TBD as missing
        issue_price = _first_present(
            cand.get("issue_price"),
            parsed.get("issue_price"),
            parsed.get("price_band"),
            default="TBD",
        )
        lot_size = _first_present(cand.get("lot_size"), parsed.get("lot_size"), default="TBD")
        sub_qib = _first_present(cand.get("sub_qib"), parsed.get("sub_qib"))
        sub_nii = _first_present(cand.get("sub_nii"), parsed.get("sub_nii"))
        sub_retail = _first_present(cand.get("sub_retail"), parsed.get("sub_retail"))
        sub_total = _first_present(cand.get("sub_total"), parsed.get("sub_total"))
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

        # Safely parse gmp_pct (empty or 'TBD' must not raise ValueError)
        gmp_pct = None
        if not _is_missing(raw_gmp):
            raw_gmp_clean = str(raw_gmp).strip().rstrip("%").replace("+", "")
            if raw_gmp_clean and raw_gmp_clean.upper() not in ("TBD", "NONE", "UNKNOWN", "N/A", "—", "-"):
                try:
                    parsed_gmp_val = float(raw_gmp_clean)
                    if not pd.isna(parsed_gmp_val):
                        gmp_pct = parsed_gmp_val
                except (ValueError, TypeError):
                    gmp_pct = None

        # Execute model scoring strictly if required inputs are present
        pred_gain = None
        prob_gt10 = None
        pi_lower = None
        pi_upper = None
        features_json = "{}"

        ip_num = parse_numeric_or_cutoff(issue_price)
        lot_num = parse_numeric_or_cutoff(lot_size)
        sub_tot_num = parse_numeric_or_cutoff(sub_total)

        if ip_num is not None and lot_num is not None and sub_tot_num is not None:
            # Fetch macro market features
            nifty_30d = 2.0
            vix_val = 14.0
            recent_avg = 10.0
            try:
                from scripts.score_ipo import MarketDataUnavailable, get_market_data
                nifty_30d, vix_val, recent_avg = get_market_data(as_of_date=close_date)
            except MarketDataUnavailable as mdu_err:
                logger.warning(f"Market data unavailable for preview ({company}, {close_date}): {mdu_err}")
            except Exception as me_err:
                logger.debug(f"Market macro fetch fallback for preview: {me_err}")

            size_num = _float_or_default(
                _first_present(cand.get("issue_size_cr"), parsed.get("issue_size_cr")),
                500.0,
            )
            fresh_pct = _float_or_default(
                _first_present(
                    cand.get("fresh_issue_pct"),
                    cand.get("fresh_pct"),
                    parsed.get("fresh_issue_pct"),
                ),
                50.0,
            )
            ofs_pct = _float_or_default(
                _first_present(cand.get("ofs_pct"), parsed.get("ofs_pct")),
                50.0,
            )

            exchange = str(
                _first_present(cand.get("exchange"), parsed.get("exchange"), default="BOTH")
            ).strip()
            open_date_val = str(_first_present(cand.get("open_date"), default=close_date)).strip()
            gmp_as_of_feature = str(_first_present(parsed.get("gmp_as_of_date"), default=close_date)).strip()

            score_features = {
                "company": company,
                "exchange": exchange,
                "open_date": open_date_val,
                "close_date": close_date,
                "listing_date": listing_date or "2099-01-01",
                "issue_price": ip_num,
                "issue_size_cr": size_num,
                "fresh_issue_pct": fresh_pct,
                "ofs_pct": ofs_pct,
                "lot_size": lot_num,
                "sub_qib": _float_or_default(sub_qib, 0.0),
                "sub_nii": _float_or_default(sub_nii, 0.0),
                "sub_retail": _float_or_default(sub_retail, 0.0),
                "sub_total": sub_tot_num,
                "pe_ratio": None,
                "peer_median_pe": None,
                "debt_equity": None,
                "gmp_pct": gmp_pct,
                "gmp_as_of_date": gmp_as_of_feature,
                "nifty_30d_return": nifty_30d,
                "india_vix": vix_val,
                "recent_ipo_avg_gain": recent_avg,
            }

            try:
                score_res = score_ipo(score_features)
                pred_gain = score_res.get("predicted_gain_pct")
                prob_gt10 = score_res.get("prob_gt10")
                ci = score_res.get("conformal_interval_80", [None, None])
                pi_lower, pi_upper = ci[0], ci[1]
                features_json = json.dumps(score_features)
            except Exception as e:
                logger.warning(f"Could not compute model score for {company}: {e}")

        # Compute recommendation rule
        suggestion, suggestion_basis = compute_suggestion(
            gmp_pct=gmp_pct,
            pred_gain=pred_gain,
            prob_gt10=prob_gt10,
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
        )

        # Deliver message
        success = send_telegram(message_text, dry_run=dry_run)
        if success:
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
                }
                pd.DataFrame([row_data]).to_csv(
                    target_preview_csv, mode="a", header=not target_preview_csv.exists(), index=False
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

                sent_previews.append({"company": company, "close_date": close_date, "suggestion": suggestion, "status": "SENT"})
                logger.info(f"Preview alert delivered for {company}.")
            else:
                sent_previews.append({"company": company, "close_date": close_date, "suggestion": suggestion, "status": "DRY_RUN"})
                logger.info(f"[DRY RUN] Preview alert simulated for {company}.")
        else:
            logger.error(f"Failed to deliver preview alert for {company}.")

    return sent_previews
