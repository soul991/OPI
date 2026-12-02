#!/usr/bin/env python3
"""
Comparison report: 11:45 AM PREVIEW estimate vs final FORWARD estimate vs actual listing gain.
Read-only research benchmark. Informs future exploration of intraday subscription modeling.
"""

from datetime import date
import math
from pathlib import Path
import sys
from typing import Any, Optional
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from opi.discover import normalize_company_name
PREVIEW_LOG = ROOT_DIR / "predictions" / "preview_log.csv"
PREDICTION_LOG = ROOT_DIR / "predictions" / "prediction_log.csv"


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


def _parse_date(d: Any) -> Optional[date]:
    """Parse an ISO date or datetime string into a date, returning None for missing/invalid values."""
    if d is None or pd.isna(d):
        return None
    s = str(d).strip()
    if not s or s.lower() in {"nan", "none", "nat"}:
        return None
    try:
        parsed = pd.to_datetime(s[:10], format="%Y-%m-%d", errors="coerce")
        if pd.isna(parsed):
            parsed = pd.to_datetime(s, errors="coerce")
        if pd.isna(parsed):
            return None
        return parsed.date()
    except Exception:
        return None


def fmt_pct(val: Any) -> str:
    """Format float percentage safely, never printing +nan%."""
    f_val = _safe_finite_float(val)
    return f"{f_val:+.2f}%" if f_val is not None else "N/A"


def fmt_err(err: Any) -> str:
    """Format error in percentage points safely."""
    f_err = _safe_finite_float(err)
    return f"{f_err:.2f} pp" if f_err is not None else "N/A"


def main() -> None:
    print("=" * 80)
    print("  OPI PREVIEW vs FORWARD ESTIMATE ACCURACY COMPARISON REPORT")
    print("=" * 80)

    if not PREVIEW_LOG.exists():
        print(f"No preview log found at {PREVIEW_LOG}. 0 preview records collected.")
        return

    preview_df = pd.read_csv(PREVIEW_LOG, dtype=str)
    if len(preview_df) == 0:
        print("preview_log.csv is empty (0 records).")
        return

    if not PREDICTION_LOG.exists():
        print("prediction_log.csv not found.")
        return

    pred_df = pd.read_csv(PREDICTION_LOG, dtype=str)
    forward_df = pred_df[pred_df["status"].astype(str).str.strip() == "FORWARD"].copy()

    # Normalize company names
    preview_df["norm_company"] = preview_df["company"].astype(str).apply(normalize_company_name)
    forward_df["norm_company"] = forward_df["company"].astype(str).apply(normalize_company_name)

    # Normalize dates as date objects, converting "nan" / "none" to None
    preview_df["close_date_dt"] = preview_df["close_date"].apply(_parse_date)
    forward_df["close_date_dt"] = forward_df["close_date"].apply(_parse_date)

    # Merge on norm_company
    merged = pd.merge(
        preview_df,
        forward_df[["norm_company", "close_date_dt", "pred_gain_pct", "actual_gain_pct"]],
        on="norm_company",
        suffixes=("_preview", "_forward"),
        how="inner",
    )

    # Filter date alignment if both have dates
    def _date_match(r: pd.Series) -> bool:
        d_prev = r.get("close_date_dt_preview")
        d_fwd = r.get("close_date_dt_forward")
        if d_prev is not None and d_fwd is not None:
            return d_prev == d_fwd
        return True

    if not merged.empty:
        merged = merged[merged.apply(_date_match, axis=1)]

    if len(merged) == 0:
        print(f"Total preview rows: {len(preview_df)}. Matching listed FORWARD rows: 0.")
        print("No paired PREVIEW vs FORWARD records resolved with actuals yet.")
        return

    print(f"\nPaired IPOs evaluated: {len(merged)}\n")
    print("| Company | Close Date | Preview Est | Forward Est | Actual Gain | Preview Error | Forward Error |")
    print("|---|:---:|:---:|:---:|:---:|:---:|:---:|")

    for _, row in merged.iterrows():
        comp = row.get("company", "")
        c_date = row.get("close_date", "")
        if c_date is None or pd.isna(c_date) or str(c_date).strip().lower() in {"", "nan", "none"}:
            c_date = "N/A"
        else:
            c_date = str(c_date).strip()

        p_str = fmt_pct(row.get("pred_gain_pct_preview"))
        f_str = fmt_pct(row.get("pred_gain_pct_forward"))
        act_str = fmt_pct(row.get("actual_gain_pct"))

        act_val = pd.to_numeric(row.get("actual_gain_pct"), errors="coerce")
        p_val = pd.to_numeric(row.get("pred_gain_pct_preview"), errors="coerce")
        f_val = pd.to_numeric(row.get("pred_gain_pct_forward"), errors="coerce")

        if pd.notna(act_val) and pd.notna(p_val) and pd.notna(f_val):
            p_err = fmt_err(abs(p_val - act_val))
            f_err = fmt_err(abs(f_val - act_val))
            print(f"| {comp} | {c_date} | {p_str} | {f_str} | {act_str} | {p_err} | {f_err} |")
        else:
            print(f"| {comp} | {c_date} | {p_str} | {f_str} | {act_str if act_str != 'N/A' else 'Pending'} | N/A | N/A |")

    resolved_mask = (
        pd.to_numeric(merged["actual_gain_pct"], errors="coerce").notna()
        & pd.to_numeric(merged["pred_gain_pct_preview"], errors="coerce").notna()
        & pd.to_numeric(merged["pred_gain_pct_forward"], errors="coerce").notna()
    )
    resolved = merged[resolved_mask]
    if len(resolved) > 0:
        p_act = pd.to_numeric(resolved["actual_gain_pct"])
        p_prev = pd.to_numeric(resolved["pred_gain_pct_preview"])
        p_fwd = pd.to_numeric(resolved["pred_gain_pct_forward"])
        p_mae = (p_prev - p_act).abs().mean()
        f_mae = (p_fwd - p_act).abs().mean()
        print("\nSummary Statistics (Descriptive Only):")
        print(f"  • Resolved paired count: n = {len(resolved)}")
        print(f"  • Preview MAE: {p_mae:.4f} pp")
        print(f"  • Forward MAE: {f_mae:.4f} pp")
        print(f"  • Difference: {p_mae - f_mae:+.4f} pp")


if __name__ == "__main__":
    main()
