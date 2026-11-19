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
    try:
        s_price = str(issue_price).replace("₹", "").replace(",", "").strip()
        nums = re.findall(r"\d+(?:\.\d+)?", s_price)
        p_val = float(nums[-1]) if nums else float(s_price)
        l_nums = re.findall(r"\d+", str(lot_size).replace(",", ""))
        l_val = int(l_nums[0]) if l_nums else int(lot_size)
        min_bid = f"₹{int(p_val * l_val):,}"
    except Exception:
        pass

    # Format live subscription
    def fmt_sub(val: Any) -> str:
        try:
            return f"{float(val):.2f}x"
        except Exception:
            return str(val) if val else "TBD"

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

    if pi_lower is not None and pi_upper is not None:
        pi_line = f"[{float(pi_lower):+.1f}%, {float(pi_upper):+.1f}%]"
    else:
        pi_line = "[N/A]"

    msg = (
        f"🎯 OPI PREVIEW ALERT: {company}\n"
        f"Status: Bidding Closes Today (11:45 AM IST Snapshot)\n\n"
        f"📅 Key Dates:\n"
        f"  • Bidding Closes: Today ({close_date})\n"
        f"  • Expected Listing: {listing_date or 'TBD'}\n"
        f"💰 Issue Price: ₹{issue_price} (Lot Size: {lot_size} shares = {min_bid})\n\n"
        f"📊 Live Subscription Status (as of {sub_as_of}):\n"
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
    if v is None:
        return None
    s = str(v).replace("₹", "").replace(",", "").strip()
    if not s or s.lower() == "tbd":
        return None
    try:
        return float(s)
    except (ValueError, TypeError):
        nums = re.findall(r"\d+(?:\.\d+)?", s)
        if nums:
            return float(nums[-1])  # Upper end of band (cut-off)
        return None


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
    today_str = as_of_date or get_today_ist()
    target_preview_csv = Path(preview_csv) if preview_csv else DEFAULT_PREVIEW_CSV

    if candidates is None:
        raw_candidates = discover_ipos(as_of_date=today_str)
    else:
        raw_candidates = candidates

    sent_previews: List[Dict[str, Any]] = []

    for cand in raw_candidates:
        company = cand.get("company", "").strip()
        close_date = str(cand.get("close_date", "")).strip()
        listing_date = str(cand.get("listing_date", "")).strip()
        status = cand.get("status", "").upper()
        ipo_type = cand.get("type", "Mainboard")

        if not company or close_date != today_str:
            continue
        if ipo_type and "sme" in ipo_type.lower():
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
        overview_url = cand.get("overview_url")
        sub_url = cand.get("sub_url")
        gmp_url = cand.get("gmp_url")
        if not gmp_url and overview_url:
            try:
                from opi.gmp import discover_gmp_url
                gmp_url = discover_gmp_url(company, allow_network=True)
            except Exception:
                pass

        parsed = {}
        if overview_url and sub_url:
            try:
                from opi.ingest import ingest_ipo_data
                parsed = ingest_ipo_data(
                    company=company,
                    overview_url=overview_url,
                    sub_url=sub_url,
                    gmp_url=gmp_url,
                )
            except Exception as ing_err:
                logger.warning(f"Live ingestion failed for {company}: {ing_err}")

        # Extract features (prefer parsed live data, fallback to cand values)
        issue_price = cand.get("issue_price") or parsed.get("issue_price") or "TBD"
        lot_size = cand.get("lot_size") or parsed.get("lot_size") or "TBD"
        sub_qib = cand.get("sub_qib") if cand.get("sub_qib") is not None else parsed.get("sub_qib")
        sub_nii = cand.get("sub_nii") if cand.get("sub_nii") is not None else parsed.get("sub_nii")
        sub_retail = cand.get("sub_retail") if cand.get("sub_retail") is not None else parsed.get("sub_retail")
        sub_total = cand.get("sub_total") if cand.get("sub_total") is not None else parsed.get("sub_total")
        sub_as_of = cand.get("sub_as_of") or parsed.get("sub_as_of") or datetime.now(IST).strftime("%H:%M IST")

        raw_gmp = cand.get("gmp_pct") if cand.get("gmp_pct") is not None else parsed.get("gmp_pct")
        gmp_source = cand.get("gmp_source") or parsed.get("gmp_source") or cand.get("source_url") or "Market"
        gmp_as_of = cand.get("gmp_as_of") or parsed.get("gmp_as_of") or datetime.now(IST).strftime("%Y-%m-%d %H:%M IST")

        # Safely parse gmp_pct (empty or 'TBD' must not raise ValueError)
        gmp_pct = None
        if raw_gmp is not None and not pd.isna(raw_gmp):
            raw_gmp_clean = str(raw_gmp).strip().rstrip("%").replace("+", "")
            if raw_gmp_clean and raw_gmp_clean.upper() not in ("TBD", "NONE", "UNKNOWN", "N/A", "—", "-"):
                try:
                    gmp_pct = float(raw_gmp_clean)
                except (ValueError, TypeError):
                    gmp_pct = None

        # Execute model scoring strictly if required inputs are present
        pred_gain = None
        prob_gt10 = None
        pi_lower = None
        pi_upper = None
        features_json = "{}"

        _to_float = parse_numeric_or_cutoff

        ip_num = _to_float(issue_price)
        lot_num = _to_float(lot_size)
        sub_tot_num = _to_float(sub_total)

        if ip_num is not None and lot_num is not None and sub_tot_num is not None:
            # Fetch macro market features
            nifty_30d = 2.0
            vix_val = 14.0
            recent_avg = 10.0
            try:
                from scripts.score_ipo import get_market_data
                nifty_30d, vix_val, recent_avg = get_market_data(close_date)
            except Exception as me_err:
                logger.debug(f"Market macro fetch fallback for preview: {me_err}")

            issue_size_cr = cand.get("issue_size_cr") or parsed.get("issue_size_cr")
            size_num = _to_float(issue_size_cr) or 500.0
            fresh_pct = _to_float(cand.get("fresh_issue_pct") or parsed.get("fresh_issue_pct")) or 50.0
            ofs_pct = _to_float(cand.get("ofs_pct") or parsed.get("ofs_pct")) or 50.0

            score_features = {
                "company": company,
                "exchange": cand.get("exchange", "BOTH"),
                "open_date": cand.get("open_date", close_date),
                "close_date": close_date,
                "listing_date": listing_date or "2099-01-01",
                "issue_price": ip_num,
                "issue_size_cr": size_num,
                "fresh_issue_pct": fresh_pct,
                "ofs_pct": ofs_pct,
                "lot_size": lot_num,
                "sub_qib": _to_float(sub_qib) or 0.0,
                "sub_nii": _to_float(sub_nii) or 0.0,
                "sub_retail": _to_float(sub_retail) or 0.0,
                "sub_total": sub_tot_num,
                "pe_ratio": None,
                "peer_median_pe": None,
                "debt_equity": None,
                "gmp_pct": gmp_pct,
                "gmp_as_of_date": close_date,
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
                    "open_date": str(cand.get("open_date", "")),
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
