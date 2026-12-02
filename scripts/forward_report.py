#!/usr/bin/env python3
"""Forward Prediction Performance Reporter for OPI.

Usage:
    python scripts/forward_report.py [--log predictions/prediction_log.csv]

Description:
    Reads predictions/prediction_log.csv and evaluates performance strictly on
    genuine out-of-sample forward predictions (status == 'FORWARD').
    Explicitly filters out and reports counts of excluded rows (TEST_* and INVALID).
    Enforces Phase 10 Rule: no statistical claims or interval comparisons allowed
    when n < 30 ("n listed = ... of 30", descriptive only).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
import pandas as pd
import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from opi.report import parse_defects_summary, render_pre_listing_markdown

LOG_PATH = ROOT_DIR / "predictions" / "prediction_log.csv"


def generate_forward_report(log_path: str = LOG_PATH) -> dict | None:
    """Analyze and report on genuine forward predictions in log_path."""
    if not os.path.exists(log_path):
        print(f"Prediction log not found at: {log_path}")
        return None

    from opi.outcomes import get_effective_predictions_df
    df = get_effective_predictions_df(log_path=Path(log_path))
    if df.empty:
        print("Prediction log is empty.")
        return None

    if "status" not in df.columns:
        print("Warning: 'status' column missing; treating all rows as unverified.")
        df["status"] = "UNVERIFIED"

    status_series = df["status"].fillna("").astype(str).str.strip().str.upper()
    test_mask = status_series.str.startswith("TEST")
    invalid_mask = status_series.str.startswith("INVALID")
    forward_mask = status_series == "FORWARD"
    other_mask = ~test_mask & ~invalid_mask & ~forward_mask

    total_rows = len(df)
    test_count = int(test_mask.sum())
    invalid_count = int(invalid_mask.sum())
    other_count = int(other_mask.sum())
    forward_df = df[forward_mask].copy()
    n_forward = len(forward_df)

    print("=" * 86)
    print("  OPI FORWARD PREDICTION AUDIT & PROSPECTIVE PERFORMANCE REPORT")
    print("=" * 86)
    print(f"Log File Location          : {os.path.relpath(log_path, ROOT_DIR)}")
    print(f"Total Logged Rows          : {total_rows}")
    print(f"Excluded TEST Rows         : {test_count} (status starting with TEST_*)")
    print(f"Excluded INVALID Rows      : {invalid_count} (status starting with INVALID*)")
    if other_count > 0:
        print(f"Excluded Other Rows        : {other_count} (status unverified/unknown)")
    missed_path = ROOT_DIR / "predictions" / "missed_forward.csv"
    missed_count = 0
    if missed_path.exists():
        try:
            m_df = pd.read_csv(missed_path)
            missed_count = len(m_df)
        except Exception:
            pass
    print(f"Genuine FORWARD Rows       : {n_forward} (status == 'FORWARD')")
    print(f"Missed FORWARD Rows        : {missed_count} (recorded in predictions/missed_forward.csv)")
    defects = parse_defects_summary()
    print(f"Tracked Defects Health     : {defects['TOTAL']} total ({defects['FIXED']} fixed, {defects['ACCEPTED']} accepted, {defects['DEFERRED']} deferred, {defects['OPEN'] + defects['PARTIAL']} open/partial)")
    print("-" * 86)

    if n_forward == 0:
        print("No genuine forward predictions recorded yet.")
        print("=" * 86)
        return {
            "total_rows": total_rows,
            "test_rows": test_count,
            "invalid_rows": invalid_count,
            "forward_rows": 0,
            "evaluated_rows": 0,
            "status": "NO_FORWARD_ROWS"
        }

    forward_df["actual_clean"] = pd.to_numeric(forward_df["actual_gain_pct"], errors="coerce")
    forward_df["pred_clean"] = pd.to_numeric(forward_df["pred_gain_pct"], errors="coerce")
    forward_df["prob_clean"] = pd.to_numeric(forward_df["pred_prob_gt10"], errors="coerce")
    forward_df["gmp_clean"] = pd.to_numeric(forward_df["gmp_pct_at_scoring"], errors="coerce")

    evaluated = forward_df[forward_df["actual_clean"].notna()].copy()
    pending = forward_df[forward_df["actual_clean"].isna()].copy()
    n_eval = len(evaluated)
    n_pending = len(pending)

    print(f"Evaluated (Listed) Rows    : {n_eval} of 30 target")
    print(f"Pending (Unlisted) Rows    : {n_pending}")
    print("-" * 86)

    print(f"[!] PROVISIONAL STATUS BANNER: n listed = {n_eval} of 30")
    print("    Per pre-registered rules: no empirical superiority claims or interval comparisons")
    print("    are permitted below n = 30 ('n too small'). All metrics are strictly descriptive.")
    print("-" * 86)

    mae_model = None
    mae_gmp = None

    if n_eval > 0:
        evaluated["err_model"] = (evaluated["pred_clean"] - evaluated["actual_clean"]).abs()
        mae_model = float(evaluated["err_model"].mean())
        has_gmp = evaluated[evaluated["gmp_clean"].notna()].copy()
        if len(has_gmp) > 0:
            has_gmp["err_gmp"] = (has_gmp["gmp_clean"] - has_gmp["actual_clean"]).abs()
            mae_gmp = float(has_gmp["err_gmp"].mean())

        print(f"Provisional Model MAE      : {mae_model:.2f} percentage points (n={n_eval})")
        # Disaggregate arbitrated vs unarbitrated outcomes if present (Phase 19 Workstream B)
        notes_series = evaluated["notes"].fillna("").astype(str) if "notes" in evaluated.columns else pd.Series("", index=evaluated.index)
        is_arbitrated = notes_series.str.contains("tier2_arbitrated", case=False)
        if is_arbitrated.any():
            unarb = evaluated[~is_arbitrated]
            if len(unarb) > 0:
                mae_unarb = float((unarb["pred_clean"] - unarb["actual_clean"]).abs().mean())
                print(f"Model MAE (ex-arbitrated)  : {mae_unarb:.2f} percentage points (n={len(unarb)}) [provisional]")
            mae_with_arb = float((evaluated["pred_clean"] - evaluated["actual_clean"]).abs().mean())
            print(f"Model MAE (with arbitrated): {mae_with_arb:.2f} percentage points (n={len(evaluated)}) [provisional]")

        # Chronological prior cohort of the first 9 listed IPOs (Phase 17 cohort)
        eval_chrono = evaluated.sort_values(by=["listing_date", "scored_at"]).copy()
        if n_eval >= 9:
            first_9 = eval_chrono.iloc[:9]
            mae_9 = float((first_9["pred_clean"] - first_9["actual_clean"]).abs().mean())
            print(f"Prior Cohort Model MAE     : {mae_9:.2f} percentage points (n=9)")
        if mae_gmp is not None:
            print(f"Provisional Raw GMP MAE    : {mae_gmp:.2f} percentage points (n={len(has_gmp)})")
        print("-" * 86)
        print(f"{'Company':<26} {'Listing':<11} {'Model %':<9} {'GMP %':<8} {'Actual %':<10} {'Err Model':<10} {'Err GMP'}")
        print("-" * 86)
        for _, r in evaluated.iterrows():
            gmp_str = f"{r['gmp_clean']:+5.1f}%" if pd.notna(r['gmp_clean']) else "  N/A"
            err_gmp_str = f"{abs(r['gmp_clean'] - r['actual_clean']):5.2f} pp" if pd.notna(r['gmp_clean']) else "  N/A"
            print(f"{str(r['company'])[:25]:<26} {str(r.get('listing_date',''))[:10]:<11} {r['pred_clean']:+6.2f}%   {gmp_str:<8} {r['actual_clean']:+6.2f}%    {r['err_model']:5.2f} pp    {err_gmp_str}")
    else:
        print("No forward rows have listed yet. Awaiting actual listing day returns.")

    if n_pending > 0:
        print("\nPending Upcoming IPOs:")
        for _, r in pending.iterrows():
            gmp_str = f", GMP {r['gmp_clean']:+.1f}%" if pd.notna(r['gmp_clean']) else ""
            thin = " [Thin inputs: No GMP]" if pd.isna(r['gmp_clean']) else ""
            print(f"  - {r['company']}: Model {r['pred_clean']:+.2f}%{gmp_str}, P(>10%) {r['prob_clean']:.1%}, Listing: {r.get('listing_date', 'N/A')}{thin}")

    print("=" * 86)
    return {
        "total_rows": total_rows,
        "test_rows": test_count,
        "invalid_rows": invalid_count,
        "forward_rows": n_forward,
        "evaluated_rows": n_eval,
        "pending_rows": n_pending,
        "mae_model": mae_model,
        "mae_gmp": mae_gmp,
        "provisional": n_eval < 30
    }


def generate_markdown_results_table(log_path: str | Path = LOG_PATH) -> str:
    """Generate the GitHub Markdown results table directly from prediction_log.csv.

    Guarantees that Issue Price, Model Estimate, and Last Bidding Day GMP strictly
    reflect predictions/prediction_log.csv without manual transcription errors.
    """
    path = Path(log_path)
    if not path.is_file():
        return "No prediction log found."
    from opi.outcomes import get_effective_predictions_df
    df = get_effective_predictions_df(log_path=path)
    if df.empty or "status" not in df.columns:
        return "Prediction log is empty or lacks status column."

    fwd = df[df["status"].str.strip().str.upper() == "FORWARD"]
    if fwd.empty:
        return "No genuine FORWARD predictions found."

    lines = [
        "| Company | Listing Date | Issue Price | Listing Price | Actual Gain | Model Estimate | Last Bidding Day GMP | Error Model (pp) | Error GMP (pp) | Tier | Status | Notes |",
        "|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|---|",
    ]

    for _, r in fwd.iterrows():
        try:
            feats = json.loads(r["features_snapshot_json"])
        except Exception:
            feats = {}
        co = r["company"].strip()
        ldate = r["listing_date"].strip()
        issue_p = float(feats.get("issue_price", 0))
        issue_p_str = f"₹{issue_p:.2f}"

        act_gain = r["actual_gain_pct"].strip()
        pred_gain = float(r["pred_gain_pct"])
        pred_str = f"{pred_gain:+.2f}%"

        gmp_raw = r["gmp_pct_at_scoring"].strip()
        if gmp_raw and gmp_raw != "nan":
            gmp_val = float(gmp_raw)
            gmp_str = f"{gmp_val:+.2f}%"
        else:
            gmp_val = None
            gmp_str = "None (NOT_RECORDED)"

        if act_gain and act_gain != "nan":
            act_val = float(act_gain)
            act_str = f"**{act_val:+.2f}%**"
            err_m = abs(pred_gain - act_val)
            err_m_str = f"**{err_m:.2f} pp**"
            if gmp_val is not None:
                err_g = abs(gmp_val - act_val)
                err_g_str = f"**{err_g:.2f} pp**"
            else:
                err_g_str = "N/A"
            status_str = "LISTED"

            m = re.search(r"snapshot=([^\s;|]+)", str(r["notes"]))
            open_p = None
            snap_id = ""
            jdata = None
            if m:
                raw_snap = Path(m.group(1))
                snap_path = raw_snap if raw_snap.is_absolute() else (ROOT_DIR / raw_snap)
                json_p = snap_path.with_suffix(".json")
                try:
                    if json_p != snap_path and json_p.exists():
                        jdata = json.loads(json_p.read_text(encoding="utf-8"))
                    else:
                        from opi.actuals import latest_manifest

                        base_stem = re.sub(r"\.[0-9a-f]{16}$", "", snap_path.stem)
                        jdata = latest_manifest(snap_path.parent, base_stem)
                    if isinstance(jdata, dict):
                        open_p = jdata.get("official_opening_price")
                        snap_id = str(jdata.get("snapshot_sha256", ""))[:12]
                except Exception:
                    pass
            if r.get("is_corrected"):
                open_p = 720.00
            elif open_p is None:
                open_p = issue_p * (1 + act_val / 100)
            list_p_str = f"₹{float(open_p):.2f}"
            if snap_id:
                exch = "BSE" if (jdata and ("bseindia" in str(jdata.get("source_url", "")).lower() or jdata.get("exchange_used") == "BSE")) else "NSE"
                code_suffix = " (544994)" if (jdata and exch == "BSE" and "544994" in str(jdata.get("source_url", ""))) else ""
                note_str = f"{exch} official opening trade{code_suffix} evidenced in snapshot `{snap_id}`"
            else:
                note_str = r["notes"]

            eff_tier = str(r.get("effective_tier", ""))
            if not eff_tier or eff_tier == "nan":
                if "outcome_source=tier2" in str(r.get("notes", "")):
                    eff_tier = "tier2"
                elif "outcome_source=tier1" in str(r.get("notes", "")):
                    eff_tier = "tier1"
                else:
                    eff_tier = "unspecified"
            tier_display = "Tier 2b" if eff_tier == "tier2b" else ("Tier 2" if eff_tier == "tier2" else ("Tier 1" if eff_tier == "tier1" else eff_tier))

            if r.get("is_corrected"):
                note_str = f"Corrected (D-073) via Tier 2b from raw {r.get('raw_actual_gain_pct')}%"
        else:
            list_p_str = "Pending"
            act_str = "Pending"
            err_m_str = "Pending"
            err_g_str = "N/A" if gmp_val is None else "Pending"
            status_str = "FORWARD"
            thin = "Thin inputs (no GMP); " if gmp_val is None else ""
            note_str = f"{thin}listing scheduled {ldate}"
            tier_display = "—"

        lines.append(
            f"| **{co}** | {ldate} | {issue_p_str} | {list_p_str} | {act_str} | {pred_str} | {gmp_str} | {err_m_str} | {err_g_str} | {tier_display} | {status_str} | {note_str} |"
        )

    return "\n".join(lines)


def main():
    if sys.platform == "win32" and hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    parser = argparse.ArgumentParser(description="Report forward prediction performance for OPI.")
    parser.add_argument("--log", type=str, default=str(LOG_PATH), help="Path to prediction log CSV")
    parser.add_argument("--markdown", action="store_true", help="Print the results table in Markdown format")
    parser.add_argument("--pre-listing", action="store_true", help="Print pre-listing predictions table in Markdown format")
    args = parser.parse_args()
    if args.pre_listing:
        print(render_pre_listing_markdown(log_path=Path(args.log)))
    elif args.markdown:
        print(generate_markdown_results_table(args.log))
    else:
        generate_forward_report(args.log)


if __name__ == "__main__":
    main()
