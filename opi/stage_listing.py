"""
Stage 'listing' alert runner for OPI.
Evaluates IPOs listing on or before today (IST) with verified exchange outcomes.
Computes profit/loss per lot, performs pre-listing signal audit vs Raw GMP,
final model prediction, and 12 PM preview estimate. Suppresses delivery if
outcome is unverified/pending.
"""

from decimal import Decimal
from datetime import datetime, date, timezone, timedelta
import json
import logging
import math
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional
import pandas as pd

from opi.actuals import execute_two_tier_outcome_chain
from opi.alert_state import already_sent, claim_alert, record_alert_sent
from opi.discover import get_today_ist
from opi.log import append_run_log, RUN_LOG_PATH
from opi.notify import send_telegram, stage_route
from scripts.promote_forward_rows import _resolve_and_validate_manifest

logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_PREDICTION_LOG = ROOT_DIR / "predictions" / "prediction_log.csv"
DEFAULT_PREVIEW_LOG = ROOT_DIR / "predictions" / "preview_log.csv"

IST = timezone(timedelta(hours=5, minutes=30))


def _safe_finite_float(val: Any) -> Optional[float]:
    """Parse val as a finite float, returning None for missing, NaN, 'none', or non-finite values."""
    if val is None or pd.isna(val):
        return None
    if str(val).strip().lower() in {"", "nan", "none", "nat"}:
        return None
    try:
        f_val = float(val)
    except Exception:
        return None
    return f_val if math.isfinite(f_val) else None


def _is_missing_outcome(val: Any) -> bool:
    """Return True when an actual outcome value is missing, pending, NaN/'none', or non-finite."""
    if val is None or pd.isna(val):
        return True
    if str(val).strip().upper() in ("", "PENDING", "NAN", "NONE", "NAT"):
        return True
    return _safe_finite_float(val) is None


def format_listing_message(
    company: str,
    issue_price: float,
    listing_open: float,
    actual_gain_pct: float,
    lot_size: int,
    exchange: str,
    raw_gmp: Optional[float],
    model_final: Optional[float],
    preview_est: Optional[float],
    provenance_tier: str,
    provenance_digest: str,
) -> str:
    """Format standardized listing day outcome Telegram alert matching preregistration."""
    pnl = (listing_open - issue_price) * lot_size
    pnl_sign = "+" if pnl > 0 else ("-" if pnl < 0 else "")
    pnl_str = f"{pnl_sign}₹{abs(pnl):,.2f}"

    f_act = _safe_finite_float(actual_gain_pct)

    def fmt_signal(val: Optional[float]) -> str:
        f_val = _safe_finite_float(val)
        if f_val is None:
            return "N/A"
        if f_act is None:
            return f"{f_val:+.2f}% (Error: N/A)"
        err = abs(f_val - f_act)
        if not math.isfinite(err):
            return f"{f_val:+.2f}% (Error: N/A)"
        return f"{f_val:+.2f}% (Error: {err:.2f} pp)"

    gmp_str = fmt_signal(raw_gmp)
    model_str = fmt_signal(model_final)
    preview_str = fmt_signal(preview_est)

    act_gain_str = f"{f_act:+.2f}%" if f_act is not None else "N/A"

    msg = (
        f"🔔 OPI Result: {company}\n"
        f"  • Verified Listing Open: ₹{listing_open:,.2f} (Exchange: {exchange})\n"
        f"  • Actual Listing Gain: {act_gain_str}\n"
        f"  • Model Final Prediction: {model_str}\n"
        f"Status: Listing outcome verified against recorded evidence\n\n"
        f"💰 Outcome & Per-Lot Return:\n"
        f"  • Issue Price: ₹{issue_price:,.2f}\n"
        f"  • Profit / Loss per Lot: {pnl_str} ({lot_size} shares)\n\n"
        f"📊 Pre-Listing Signal Audit:\n"
        f"  • Raw GMP at Close: {gmp_str}\n"
        f"  • Closing-day Preview Estimate: {preview_str}\n\n"
        f"🔍 Verification Provenance: {provenance_digest} (Tier {provenance_tier})\n"
        f"Decision aid only, not financial advice."
    )
    return msg


def run_listing_stage(
    today_ist: Optional[str] = None,
    dry_run: bool = False,
    run_id: Optional[str] = None,
    alerts_csv: Optional[Any] = None,
    prediction_log_path: Optional[Any] = None,
    preview_log_path: Optional[Any] = None,
    run_log_path: Optional[Any] = None,
) -> List[Dict[str, Any]]:
    """
    Run listing stage:
    1. Scan prediction_log.csv for FORWARD rows with listing_date <= today_ist.
    2. Check if actual_gain_pct is verified (not NaN/empty/pending).
    3. If verified and not already sent, dispatch listing alert.
    4. Suppress delivery completely if pending.
    """
    route = stage_route("listing", dry_run)
    ref_date_str = today_ist or get_today_ist()
    pred_path = Path(prediction_log_path) if prediction_log_path else DEFAULT_PREDICTION_LOG
    prev_path = Path(preview_log_path) if preview_log_path else DEFAULT_PREVIEW_LOG
    actual_run_log_path = Path(run_log_path) if run_log_path else RUN_LOG_PATH

    if not pred_path.exists():
        logger.warning(f"Prediction log not found at {pred_path}")
        return []

    pred_df = pd.read_csv(pred_path)
    forward_rows = pred_df[pred_df["status"] == "FORWARD"].copy()

    from opi.discover import normalize_company_name

    preview_lookup: Dict[str, float] = {}
    if prev_path.exists():
        try:
            prev_df = pd.read_csv(prev_path)
            for _, r in prev_df.iterrows():
                c_name = str(r.get("company", "")).strip()
                p_val = _safe_finite_float(r.get("pred_gain_pct"))
                if c_name and p_val is not None:
                    norm_k = normalize_company_name(c_name)
                    preview_lookup[norm_k] = p_val
                    preview_lookup[c_name.lower()] = p_val
        except Exception:
            pass

    sent_listing_alerts: List[Dict[str, Any]] = []

    for _, row in forward_rows.iterrows():
        comp = str(row.get("company", "")).strip()
        close_date_raw = str(row.get("close_date", "")).strip()
        close_date = "" if close_date_raw.lower() in ("nan", "none") else close_date_raw
        listing_date = str(row.get("listing_date", "")).strip()

        # Parse reference date and listing date as date objects
        try:
            ref_dt = datetime.strptime(ref_date_str[:10], "%Y-%m-%d").date()
            l_dt = datetime.strptime(listing_date[:10], "%Y-%m-%d").date()
        except Exception:
            continue

        # Lookback cutoff (H-8): listing date must be within [today - 2 days, today]
        if not (ref_dt - timedelta(days=2) <= l_dt <= ref_dt):
            logger.info(f"Skipping {comp}: listing date {listing_date} outside 2-day lookback window (ref {ref_date_str}).")
            continue

        # Check outcome is verified
        act_val = row.get("actual_gain_pct")
        if dry_run and _is_missing_outcome(act_val):
            logger.info("Dry run: skipping %s pending a verified outcome", comp)
            continue
        if _is_missing_outcome(act_val):
            logger.info(f"Actual outcome missing in log for {comp}; attempting outcome recording via opi.actuals...")
            outcome_res = execute_two_tier_outcome_chain(
                company=comp,
                log_path=pred_path,
            )
            st = outcome_res.get("status")
            if st == "RECORDED":
                try:
                    reloaded_df = pd.read_csv(pred_path)
                    m = reloaded_df[(reloaded_df["company"].str.casefold() == comp.casefold()) & (reloaded_df["status"] == "FORWARD") & (reloaded_df["listing_date"] == listing_date)]
                    if not m.empty:
                        row = m.iloc[0]
                        act_val = row.get("actual_gain_pct")
                except Exception:
                    pass
            else:
                reason = outcome_res.get("reason", f"Status: {st}")
                logger.info(f"Outcome unverified for {comp}: {reason}; suppressing alert.")
                append_run_log(
                    run_id or "stage_listing",
                    "STAGE_LISTING",
                    comp,
                    "SKIPPED_UNVERIFIED_OUTCOME",
                    reason,
                    run_log_path=actual_run_log_path,
                )
                continue

        if _is_missing_outcome(act_val):
            logger.info(f"Outcome still unverified for {comp}; suppressing alert.")
            append_run_log(
                run_id or "stage_listing",
                "STAGE_LISTING",
                comp,
                "SKIPPED_UNVERIFIED_OUTCOME",
                "Missing actual_gain_pct after outcome chain",
                run_log_path=actual_run_log_path,
            )
            continue

        # Check idempotency
        if already_sent(comp, close_date, "listing", csv_path=alerts_csv):
            logger.info(f"Skipping {comp}: listing alert already sent.")
            continue

        actual_gain = float(act_val)

        # Parse feature snapshot for issue price, lot size, exchange
        issue_price = None
        lot_size = None
        exchange = "NSE"
        raw_gmp = None

        try:
            feats = json.loads(str(row.get("features_snapshot_json", "{}")))
            if "issue_price" in feats:
                p_data = feats["issue_price"]
                p_val = p_data.get("value") if isinstance(p_data, dict) else p_data
                if p_val is not None and str(p_val).strip() != "":
                    issue_price = float(p_val)
            if "lot_size" in feats:
                l_data = feats["lot_size"]
                l_val = l_data.get("value") if isinstance(l_data, dict) else l_data
                if l_val is not None and str(l_val).strip() != "":
                    lot_size = int(float(l_val))
            if "exchange" in feats:
                ex_val = feats["exchange"]
                ex_str = ex_val.get("value") if isinstance(ex_val, dict) else ex_val
                if ex_str and str(ex_str).strip():
                    exchange = str(ex_str).strip()
            if "gmp_pct" in feats:
                g_data = feats["gmp_pct"]
                g_val = g_data.get("value") if isinstance(g_data, dict) else g_data
                raw_gmp = _safe_finite_float(g_val)
        except Exception:
            pass

        # If issue_price or lot_size are missing, do not send alert (data missing/unverified)
        if issue_price is None or not math.isfinite(issue_price) or issue_price <= 0 or lot_size is None or lot_size <= 0:
            logger.warning(f"Missing issue_price ({issue_price}) or lot_size ({lot_size}) for {comp}; suppressing alert.")
            if not dry_run:
                append_run_log(
                    run_id or "stage_listing",
                    "STAGE_LISTING",
                    comp,
                    "SKIPPED_MISSING_DATA",
                    f"issue_price={issue_price}, lot_size={lot_size}",
                    run_log_path=actual_run_log_path,
                )
            continue

        # Fallback for raw_gmp
        if raw_gmp is None:
            raw_gmp = _safe_finite_float(row.get("gmp_pct_at_scoring"))

        verified, reason, manifest = _resolve_and_validate_manifest(row, root_dir=ROOT_DIR)
        if not verified:
            logger.warning("Skipping listing for %s: %s", comp, reason)
            if not dry_run:
                append_run_log(run_id or "stage_listing", "STAGE_LISTING", comp,
                               "SKIPPED_UNVERIFIED_OUTCOME", reason, run_log_path=actual_run_log_path)
            continue

        listing_open = float(manifest["official_opening_price"])
        issue = Decimal(str(issue_price))
        actual_gain = float(((Decimal(str(listing_open)) - issue) * 100 / issue).quantize(Decimal("0.01")))
        provenance_digest = manifest["verification_status"]
        provenance_tier = str(manifest.get("outcome_source") or "tier1").removeprefix("tier")
        host = str(manifest.get("source_host", "")).lower()
        exchange = manifest.get("exchange_used") or manifest.get("exchange") or exchange
        if host.endswith(".bseindia.com"):
            exchange = "BSE"
        elif host.endswith(".nseindia.com"):
            exchange = "NSE"

        model_final = _safe_finite_float(row.get("pred_gain_pct"))
        norm_comp = normalize_company_name(comp)
        preview_est = preview_lookup.get(norm_comp) if norm_comp in preview_lookup else preview_lookup.get(comp.lower())

        message_text = format_listing_message(
            company=comp,
            issue_price=issue_price,
            listing_open=listing_open,
            actual_gain_pct=actual_gain,
            lot_size=lot_size,
            exchange=exchange,
            raw_gmp=raw_gmp,
            model_final=model_final,
            preview_est=preview_est,
            provenance_tier=provenance_tier,
            provenance_digest=provenance_digest,
        )

        if not dry_run and not claim_alert(comp, "listing", alerts_csv):
            continue
        success = send_telegram(message_text, dry_run=dry_run, **route)
        if success:
            if not dry_run:
                record_alert_sent(
                    company=comp,
                    close_date=close_date,
                    listing_date=listing_date,
                    alert_type="listing",
                    stage="listing",
                    text=message_text,
                    run_id=run_id,
                    csv_path=alerts_csv,
                )
                sent_listing_alerts.append(
                    {"company": comp, "listing_date": listing_date, "actual_gain_pct": actual_gain}
                )
                logger.info(f"Listing alert delivered for {comp}.")
            else:
                sent_listing_alerts.append(
                    {"company": comp, "listing_date": listing_date, "actual_gain_pct": actual_gain, "status": "DRY_RUN"}
                )
                logger.info(f"[DRY RUN] Listing alert simulated for {comp}.")
        else:
            raise RuntimeError(f"Failed to deliver listing alert for {comp}.")

    return sent_listing_alerts
