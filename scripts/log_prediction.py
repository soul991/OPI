#!/usr/bin/env python3
"""Forward Prediction Scoring & Logging Script for OPI.

Usage:
    python scripts/log_prediction.py [input_csv] [--notes "analyst note"]

Description:
    1. Loads the SHA-256 verified active champion model from model/registry.json
       via opi.score.load_champion_model() (or a custom registered artifact
       verified via opi.score.verified_joblib_load()).
    2. Reads upcoming or unlisted IPO candidate(s) from input CSV (default: new_ipo.csv).
    3. Runs domain feature engineering via prep() in model/train.py.
    4. Computes estimated listing gain (%) and probability of gain > 10%.
    5. Captures a JSON snapshot of input features for auditable provenance.
    6. Appends prediction rows to predictions/prediction_log.csv (APPEND-ONLY).
    7. Displays prediction summary to the user.
"""

import os
import sys
import csv
import json
import argparse
from datetime import datetime
from pathlib import Path
import numpy as np
import pandas as pd

# Ensure repository root and model directory are on sys.path
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
sys.path.insert(0, os.path.join(ROOT_DIR, "model"))

import opi.score as _opi_score
from opi.score import (
    ModelIntegrityError,
    load_champion_model,
    load_model_registry,
    score_ipo,
    verified_joblib_load,
)
from opi.log import append_prediction_log, serialize_features_snapshot
from train import FEATURES, ALL_NUM, CAT

LOG_PATH = os.path.join(ROOT_DIR, "predictions", "prediction_log.csv")
LOG_COLUMNS = [
    "scored_at",
    "company",
    "open_date",
    "close_date",
    "listing_date",
    "features_snapshot_json",
    "pred_gain_pct",
    "pred_prob_gt10",
    "gmp_pct_at_scoring",
    "actual_gain_pct",
    "status",
    "notes",
]

# Columns representing post-listing outcomes that must NEVER be in feature snapshots
EXCLUDE_SNAPSHOT_COLS = {"listing_price", "listing_gain_pct", "label_good"}


def _resolve_registry_artifact_path(artifact_rel: str, root_dir: Path) -> Path:
    cand = Path(artifact_rel)
    return (cand if cand.is_absolute() else (root_dir / cand)).resolve()


def _resolve_custom_artifact_path(custom_path: str, root_dir: Path) -> Path:
    raw = Path(custom_path)
    if raw.is_absolute():
        return raw.resolve()
    root_candidate = (root_dir / raw).resolve()
    if root_candidate.exists():
        return root_candidate
    return raw.resolve()


def load_model(custom_path=None):
    """Load SHA-256 verified champion model or a registry-verified custom artifact."""
    repo_root = Path(_opi_score.ROOT_DIR).resolve()

    if custom_path is not None:
        if not isinstance(custom_path, (str, os.PathLike)) or not str(custom_path).strip():
            raise ModelIntegrityError("Refusing empty custom model path")

        registry = load_model_registry()
        models = registry.get("models")
        if not isinstance(models, dict):
            raise ModelIntegrityError("Model registry missing valid 'models' mapping")

        target_resolved = _resolve_custom_artifact_path(str(custom_path), repo_root)
        matched_key = None
        matched_meta = None
        matched_path = None

        for model_key, meta in models.items():
            if not isinstance(meta, dict):
                continue
            art_rel = meta.get("artifact_path")
            if not isinstance(art_rel, str) or not art_rel.strip():
                continue
            reg_resolved = _resolve_registry_artifact_path(art_rel, repo_root)
            if target_resolved == reg_resolved:
                matched_key = model_key
                matched_meta = meta
                matched_path = reg_resolved
                break

        if matched_meta is None or matched_key is None or matched_path is None:
            raise ModelIntegrityError(
                f"Refusing to load unregistered or unverified model artifact: {custom_path}"
            )
        if (
            str(matched_meta.get("role", "")).strip().lower() == "retired"
            or str(matched_meta.get("status", "")).strip().lower() == "retired"
        ):
            raise ModelIntegrityError(
                f"Refusing to load retired model artifact '{matched_key}': {matched_path}"
            )

        version = matched_meta.get("model_version") or matched_key
        art = verified_joblib_load(matched_path, matched_meta.get("sha256"), label=matched_key)
        path = str(matched_path)
    else:
        art, version, _ = load_champion_model()
        path = f"registry:{version}"
        try:
            registry = load_model_registry()
            champ_key = registry.get("active_champion")
            champ_meta = (registry.get("models") or {}).get(champ_key, {})
            art_rel = champ_meta.get("artifact_path")
            if isinstance(art_rel, str) and art_rel.strip():
                path = str(_resolve_registry_artifact_path(art_rel, repo_root))
        except ModelIntegrityError:
            pass

    print(f"Loading model artifact: {path} [{version}]")
    return art, path, version


def create_feature_snapshot(row):
    """Serialize all available input features into a clean JSON dictionary."""
    snapshot = {}
    for col in row.index:
        if col in EXCLUDE_SNAPSHOT_COLS:
            continue
        val = row[col]
        if pd.isna(val) or val is None:
            snapshot[col] = None
        elif isinstance(val, (np.integer, int)):
            snapshot[col] = int(val)
        elif isinstance(val, (np.floating, float)):
            snapshot[col] = round(float(val), 4)
        else:
            snapshot[col] = str(val)
    return json.dumps(snapshot, ensure_ascii=False, sort_keys=True)


def ensure_log_initialized(log_file=LOG_PATH):
    """Ensure prediction log file and directory exist with header."""
    os.makedirs(os.path.dirname(log_file), exist_ok=True)
    if not os.path.exists(log_file) or os.path.getsize(log_file) == 0:
        with open(log_file, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(LOG_COLUMNS)


def append_prediction_row(record, log_file=LOG_PATH):
    """Append a single prediction record to the prediction log CSV (APPEND-ONLY)."""
    ensure_log_initialized(log_file)
    with open(log_file, mode="a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=LOG_COLUMNS, quoting=csv.QUOTE_MINIMAL, lineterminator="\n")
        writer.writerow(record)


def score_dataframe(df, art, notes_override=None, log_file=LOG_PATH, status="FORWARD", model_version=None):
    """Score all rows in df and append to log via opi package."""
    # Ensure calibrated classifier (cal_clf) is utilized for probabilities
    cal_clf = art.get("cal_clf") if art else None
    scored_records = []

    for idx, row in df.iterrows():
        company_name = str(row.get("company", f"IPO_{idx+1}"))
        
        # Authoritative scoring via opi.score
        scored = score_ipo(row, custom_artifact=art, custom_model_version=model_version)
        pred_gain = scored["predicted_gain_pct"]
        pred_prob = scored["prob_gt10"]
        gmp_at_scoring = scored["gmp_pct"] if scored["gmp_pct"] is not None else ""

        # Notes resolution
        row_notes = str(row.get("notes", "")).strip() if pd.notna(row.get("notes")) else ""
        if notes_override and row_notes:
            combined_notes = f"{row_notes} | {notes_override}"
        elif notes_override:
            combined_notes = notes_override
        else:
            combined_notes = row_notes

        open_d = str(row.get("open_date", "")).strip() if pd.notna(row.get("open_date")) else ""
        close_d = str(row.get("close_date", "")).strip() if pd.notna(row.get("close_date")) else ""
        list_d = str(row.get("listing_date", "")).strip() if pd.notna(row.get("listing_date")) else ""

        if os.path.abspath(log_file) == os.path.abspath(LOG_PATH):
            try:
                record = append_prediction_log(
                    company=company_name,
                    open_date=open_d,
                    close_date=close_d,
                    listing_date=list_d,
                    features=row.to_dict(),
                    pred_gain_pct=pred_gain,
                    pred_prob_gt10=pred_prob,
                    gmp_pct_at_scoring=scored["gmp_pct"],
                    status=str(status or row.get("status") or "FORWARD").strip(),
                    notes=combined_notes,
                    model_version=scored["model_version"]
                )
            except ValueError as dup_err:
                print(f"Notice: {dup_err}")
                continue
        else:
            snapshot_json = create_feature_snapshot(row)
            now_iso = datetime.now().isoformat()
            record = {
                "scored_at": now_iso,
                "company": company_name,
                "open_date": open_d,
                "close_date": close_d,
                "listing_date": list_d,
                "features_snapshot_json": snapshot_json,
                "pred_gain_pct": round(pred_gain, 2),
                "pred_prob_gt10": round(pred_prob, 4),
                "gmp_pct_at_scoring": gmp_at_scoring,
                "actual_gain_pct": "",  # Strictly empty at initial scoring
                "status": str(status or row.get("status") or "FORWARD").strip(),
                "notes": combined_notes,
                "model_version": scored.get("model_version", "v4.0.0-champion"),
            }
            append_prediction_row(record, log_file=log_file)

        scored_records.append(record)

        # Missing input check
        missing = [c for c in FEATURES if pd.isna(row.get(c)) or row.get(c) == ""]

        # Formatted output
        display_scored_at = record.get("scored_at") or datetime.now().isoformat()
        print("\n" + "=" * 78)
        print(f"  PREDICTION LOGGED: {company_name}")
        print("=" * 78)
        print(f"Scored At               : {display_scored_at}")
        print(f"Dates (Open/Close/List) : {record['open_date'] or 'N/A'} / {record['close_date'] or 'N/A'} / {record['listing_date'] or 'N/A'}")
        
        issue_price = f"₹{row.get('issue_price')}" if pd.notna(row.get('issue_price')) else "N/A"
        issue_size = f"₹{row.get('issue_size_cr')} Cr" if pd.notna(row.get('issue_size_cr')) else "N/A"
        print(f"Issue Price / Size (Cr) : {issue_price} / {issue_size}")
        
        sub_tot = f"{row.get('sub_total')}x" if pd.notna(row.get('sub_total')) else "N/A"
        sub_q = f"QIB: {row.get('sub_qib')}x" if pd.notna(row.get('sub_qib')) else "QIB: N/A"
        sub_n = f"NII: {row.get('sub_nii')}x" if pd.notna(row.get('sub_nii')) else "NII: N/A"
        sub_r = f"Retail: {row.get('sub_retail')}x" if pd.notna(row.get('sub_retail')) else "Retail: N/A"
        print(f"Subscription Demand     : {sub_tot} ({sub_q}, {sub_n}, {sub_r})")
        
        gmp_str = f"{gmp_at_scoring:+.2f}%" if gmp_at_scoring != "" else "N/A"
        print(f"GMP % at Scoring        : {gmp_str}")
        print("-" * 78)
        print(f"Estimated Listing Gain  : {pred_gain:+.2f}%")
        print(f"P(Gain > 10%)           : {pred_prob*100:.1f}% (raw prob: {pred_prob:.4f})")
        print("-" * 78)
        print(f"Missing Features ({len(missing)}): {', '.join(missing) if missing else 'None'}")
        if len(missing) > 6:
            print("WARNING: Multiple inputs missing. Confidence in model output is reduced.")
        print(f"Logged Status           : Appended to {os.path.relpath(log_file, ROOT_DIR)} (actual_gain_pct=EMPTY)")
        print("Disclaimer              : Decision aid only. Not financial advice.")
        print("=" * 78)

    return scored_records


def main():
    parser = argparse.ArgumentParser(description="Score new IPOs and log forward predictions.")
    parser.add_argument(
        "csv_path",
        nargs="?",
        default="new_ipo.csv",
        help="Path to input CSV containing IPO features (default: new_ipo.csv)",
    )
    parser.add_argument("--model", type=str, default=None, help="Custom path to model artifact .joblib")
    parser.add_argument("--notes", type=str, default=None, help="Additional qualitative analyst notes")
    parser.add_argument("--status", type=str, default="FORWARD", help="Prediction status: FORWARD (default), TEST_NOT_FORWARD, etc.")
    parser.add_argument("--log", type=str, default=LOG_PATH, help="Path to prediction log CSV")

    args = parser.parse_args()

    input_path = os.path.abspath(args.csv_path)
    if not os.path.exists(input_path):
        print(f"Error: Input file '{args.csv_path}' not found.")
        sys.exit(1)

    df = pd.read_csv(input_path)
    if df.empty:
        print(f"Error: Input file '{args.csv_path}' is empty.")
        sys.exit(1)

    art, model_path, version = load_model(args.model)
    score_dataframe(
        df,
        art,
        notes_override=args.notes,
        log_file=args.log,
        status=args.status,
        model_version=version,
    )


if __name__ == "__main__":
    main()
