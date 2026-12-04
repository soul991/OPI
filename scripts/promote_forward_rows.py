#!/usr/bin/env python3
"""Governed promotion of listed FORWARD prediction rows into training data (D-083, D-092).

Usage:
    python scripts/promote_forward_rows.py [--apply]

Description:
    Inspects predictions/prediction_log.csv for completed FORWARD rows with
    verified actual listing outcomes. Validates eligibility (mainboard,
    no duplicates, verified manifest and snapshot integrity on disk). By default,
    runs in dry-run mode reporting candidate rows and exact rejection reasons.
    Appends to data/ipo_master.csv and logs to data/promotions.csv only when
    --apply is explicitly specified.

    Strict Invariants (D-092):
    - Appends ONLY newly eligible rows; all existing rows in ipo_master.csv remain
      100% byte-identical (0 existing lines modified).
    - Preserves exact 33-column schema defined in ipo_master.csv.
    - Never adds unapproved columns (such as updated_at).
    - Writes integer year (e.g. '2026', not '2026.0').
"""

import argparse
import csv
from datetime import datetime, timezone
from decimal import Decimal, DecimalException
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from opi.actuals import latest_manifest
from opi.outcomes import compute_listing_gain_pct, effective_outcome

LOG_PATH = ROOT_DIR / "predictions" / "prediction_log.csv"
MASTER_PATH = ROOT_DIR / "data" / "ipo_master.csv"
PROMOTIONS_PATH = ROOT_DIR / "data" / "promotions.csv"

ALLOWED_VERIFICATION_STATUSES = frozenset({
    "VERIFIED_IN_SNAPSHOT",
    "VERIFIED_TIER2_CROSS_CHECKED",
    "VERIFIED_TIER2B_DUAL_SOURCE",
    "VERIFIED_TIER2_ARBITRATED",
})

MASTER_COLUMNS = [
    "company", "sector", "exchange", "open_date", "close_date", "listing_date",
    "issue_price", "issue_size_cr", "fresh_issue_pct", "ofs_pct", "lot_size",
    "sub_qib", "sub_nii", "sub_retail", "sub_total", "pe_ratio", "peer_median_pe",
    "roe", "roce", "debt_equity", "revenue_growth_pct", "pat_margin_pct", "gmp_pct",
    "nifty_30d_return", "india_vix", "recent_ipo_avg_gain", "listing_price",
    "listing_gain_pct", "label_good", "source_urls", "notes", "year", "gmp_status",
]


def _clean_val(v: Any) -> str:
    """Format value as string preserving zeros (0, 0.0) without erasure."""
    if v is None or pd.isna(v):
        return ""
    s = str(v).strip()
    if s.lower() in ("nan", "none", "null"):
        return ""
    return s


def _slugify(value: Any) -> str:
    """Normalize company name into lowercase hyphenated slug matching opi/actuals.py."""
    return re.sub(r"[^a-z0-9]+", "-", str(value or "").lower()).strip("-")


def _row_get(row: Any, key: str) -> Any:
    if isinstance(row, dict):
        return row.get(key)
    try:
        return row.get(key)
    except AttributeError:
        return row[key] if key in row else None


def _effective_outcome_for_root(row: Any, root_dir: Optional[Path]) -> Dict[str, Any]:
    """Resolve effective_outcome using root_dir's outcome_corrections.csv when root_dir is given."""
    if root_dir is not None:
        corr_path = Path(root_dir) / "predictions" / "outcome_corrections.csv"
        return effective_outcome(row, corrections_path=corr_path)
    return effective_outcome(row)


def _resolve_snapshot_path(
    manifest: Dict[str, Any],
    base_dir: Path,
    actuals_dir: Path,
) -> Tuple[bool, str, Optional[Path]]:
    """Verify manifest snapshot_path / snapshot_file stays within base_dir/actuals_dir and exists non-empty."""
    raw_snap_path = manifest.get("snapshot_path")
    raw_snap_file = manifest.get("snapshot_file")
    snap_path_str = "" if isinstance(raw_snap_path, bool) else _clean_val(raw_snap_path)
    snap_file_str = "" if isinstance(raw_snap_file, bool) else _clean_val(raw_snap_file)

    if not snap_path_str and not snap_file_str:
        return False, "Missing snapshot_file/snapshot_path in evidence manifest", None

    base_resolved = base_dir.resolve()
    actuals_resolved = actuals_dir.resolve()
    manifest_dir = (
        Path(manifest["_manifest_path"]).resolve().parent
        if manifest.get("_manifest_path")
        else actuals_resolved
    )

    resolved_candidates: List[Path] = []
    if snap_path_str:
        p = Path(snap_path_str)
        cand = p.resolve() if p.is_absolute() else (base_resolved / p).resolve()
        if not cand.is_relative_to(base_resolved) or not cand.is_relative_to(actuals_resolved):
            return False, f"Snapshot path escapes evidence directory: {snap_path_str!r}", None
        resolved_candidates.append(cand)

    if snap_file_str:
        pf = Path(snap_file_str)
        if pf.is_absolute():
            cand_f = pf.resolve()
        elif "/" in snap_file_str or "\\" in snap_file_str:
            cand_f = (base_resolved / pf).resolve()
        else:
            cand_f = (manifest_dir / pf).resolve()
        if not cand_f.is_relative_to(base_resolved) or not cand_f.is_relative_to(actuals_resolved):
            return False, f"Snapshot file escapes evidence directory: {snap_file_str!r}", None
        resolved_candidates.append(cand_f)

    if len(resolved_candidates) == 2 and resolved_candidates[0] != resolved_candidates[1]:
        return (
            False,
            f"Inconsistent snapshot_path ({snap_path_str!r}) and snapshot_file ({snap_file_str!r}) in evidence manifest",
            None,
        )

    snap_resolved = resolved_candidates[0]
    if not snap_resolved.is_file():
        return (
            False,
            f"Missing verified evidence snapshot and manifest on disk: snapshot file not found ({snap_resolved.name})",
            None,
        )
    if snap_resolved.stat().st_size == 0:
        return False, f"Evidence snapshot file is empty: {snap_resolved.name}", None

    return True, "", snap_resolved


def _resolve_and_validate_manifest(
    row: Any,
    root_dir: Optional[Path] = None,
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """Resolve latest manifest (respecting outcome_corrections) and enforce all integrity checks."""
    base_dir = Path(root_dir) if root_dir is not None else ROOT_DIR
    actuals_dir = base_dir / "data" / "evidence" / "actuals"
    actuals_resolved = actuals_dir.resolve()

    company = _clean_val(_row_get(row, "company"))
    listing_date = _clean_val(_row_get(row, "listing_date"))[:10]
    if not company or len(listing_date) != 10:
        return (
            False,
            "Missing verified evidence snapshot and manifest on disk (missing company or listing_date)",
            None,
        )

    eff_res = _effective_outcome_for_root(row, root_dir)
    ev_path_raw = _clean_val(eff_res.get("evidence_path"))
    if eff_res.get("is_corrected") and ev_path_raw:
        ev_p = Path(ev_path_raw)
        ev_p = ev_p.resolve() if ev_p.is_absolute() else (base_dir.resolve() / ev_p).resolve()
        if not ev_p.is_relative_to(base_dir.resolve()) or not ev_p.is_relative_to(actuals_resolved):
            return False, f"Corrected evidence path escapes actuals directory: {ev_path_raw!r}", None
        ev_name = ev_p.name
        if ".manifest." in ev_name and ev_name.endswith(".json"):
            stem = ev_name.split(".manifest.", 1)[0]
        elif ev_name.endswith(".manifest.json"):
            stem = ev_name[: -len(".manifest.json")]
        else:
            stem = re.sub(r"\.[0-9a-f]{16}$", "", ev_p.stem)
        manifest = latest_manifest(ev_p.parent, stem)
    else:
        slug = _slugify(company)
        manifest = latest_manifest(actuals_dir, f"{listing_date}_{slug}")

    if manifest is None:
        return False, "Missing verified evidence snapshot and manifest on disk", None

    ver_status = manifest.get("verification_status")
    if not isinstance(ver_status, str) or ver_status.strip() not in ALLOWED_VERIFICATION_STATUSES:
        return False, f"Invalid or missing verification_status in manifest: {ver_status!r}", None

    row_slug = _slugify(company)
    manifest_company = _clean_val(manifest.get("company"))
    manifest_slug = _slugify(manifest_company)
    if not row_slug or not manifest_slug or manifest_slug != row_slug:
        return (
            False,
            f"Company slug mismatch: manifest={manifest_company!r} ({manifest_slug!r}) vs row={company!r} ({row_slug!r})",
            None,
        )

    manifest_ld = _clean_val(manifest.get("listing_date"))[:10]
    if not manifest_ld or manifest_ld != listing_date:
        return (
            False,
            f"Listing date mismatch: manifest={manifest_ld!r} vs row={listing_date!r}",
            None,
        )

    stored_sha = manifest.get("snapshot_sha256")
    if not isinstance(stored_sha, str) or not stored_sha.strip():
        return False, "Missing or empty snapshot_sha256 in evidence manifest", None
    stored_sha = stored_sha.strip().lower()

    snap_ok, snap_err, snap_resolved = _resolve_snapshot_path(manifest, base_dir, actuals_dir)
    if not snap_ok or snap_resolved is None:
        return False, snap_err, None

    actual_sha = hashlib.sha256(snap_resolved.read_bytes()).hexdigest().lower()
    if actual_sha != stored_sha:
        return False, f"Snapshot SHA-256 mismatch: expected {stored_sha}, got {actual_sha}", None

    raw_open = manifest.get("official_opening_price")
    if raw_open is None or isinstance(raw_open, bool) or str(raw_open).strip() == "":
        return False, "Missing official_opening_price in evidence manifest", None
    try:
        open_val = float(raw_open)
    except (TypeError, ValueError):
        return False, f"Invalid official_opening_price in evidence manifest: {raw_open!r}", None
    if not math.isfinite(open_val) or open_val <= 0:
        return False, f"Non-positive or non-finite official_opening_price in evidence manifest: {open_val}", None

    manifest_name = Path(manifest.get("_manifest_path", "manifest")).name
    return True, f"Verified manifest {manifest_name} ({ver_status.strip()})", manifest


def validate_evidence(row: Any, root_dir: Optional[Path] = None) -> Tuple[bool, str]:
    """Validate that row has verified, hash-checked, schema-compliant actuals evidence on disk."""
    ok, reason, _ = _resolve_and_validate_manifest(row, root_dir=root_dir)
    return ok, reason


def find_verified_evidence(
    company: str,
    listing_date: str,
    root_dir: Optional[Path] = None,
) -> Optional[dict]:
    """Locate and strictly validate verified actuals evidence manifest on disk."""
    ok, _, manifest = _resolve_and_validate_manifest(
        {"company": company, "listing_date": listing_date},
        root_dir=root_dir,
    )
    return manifest if ok else None


def _promotion_manifest(row, features, gain, root_dir):
    ok, reason, manifest = _resolve_and_validate_manifest(row, root_dir=root_dir)
    if not ok:
        return False, reason, None
    try:
        issue = Decimal(str(features.get("issue_price")))
        if not issue.is_finite() or issue <= 0:
            return False, "Missing or invalid prediction issue price", None
        opening = Decimal(str(manifest["official_opening_price"]))
        expected = compute_listing_gain_pct(opening, issue)
        if Decimal(str(gain)) != expected:
            return False, f"Effective gain {gain} disagrees with price-derived gain {expected}", None
    except DecimalException:
        return False, "Invalid issue price or effective gain", None
    return True, reason, manifest


def check_forward_row_eligibility(
    row: pd.Series,
    master_df: pd.DataFrame,
    root_dir: Optional[Path] = None,
) -> Tuple[bool, str, Dict[str, Any]]:
    """Verify whether a listed forward row qualifies for promotion to training data."""
    company = _clean_val(_row_get(row, "company"))
    listing_date = _clean_val(_row_get(row, "listing_date"))[:10]

    # 1. Status must be FORWARD
    status_val = _clean_val(_row_get(row, "status"))
    if status_val != "FORWARD":
        return False, f"Status is '{status_val}', not 'FORWARD'", {}

    # 2. Actual outcome must be recorded and non-null (accounting for corrections)
    eff_res = _effective_outcome_for_root(row, root_dir)
    eff_gain = eff_res["actual_gain_pct"]
    if eff_gain is None:
        return False, "Actual listing gain is not yet recorded (pending listing)", {}

    # 3. Not already in master dataset
    if not master_df.empty and "company" in master_df.columns and "listing_date" in master_df.columns:
        existing = master_df[
            (master_df["company"].astype(str).str.strip().str.lower() == company.lower())
            & (master_df["listing_date"].astype(str).str.strip().str[:10] == listing_date)
        ]
        if len(existing) > 0:
            return False, f"Already present in data/ipo_master.csv (index {existing.index[0]})", {}

    # 4. Feature snapshot parseable
    snap_str = _row_get(row, "features_snapshot_json")
    if snap_str is None or pd.isna(snap_str) or not str(snap_str).strip():
        return False, "Missing features_snapshot_json", {}

    try:
        features = json.loads(str(snap_str))
    except Exception as e:
        return False, f"Failed to parse features_snapshot_json: {e}", {}
    if not isinstance(features, dict):
        return False, "features_snapshot_json must decode to a JSON object", {}

    # 5. Mainboard verification
    issue_size = features.get("issue_size_cr")
    if issue_size is not None:
        try:
            if float(issue_size) < 25.0:
                return False, f"Issue size ({issue_size} Cr) below Mainboard threshold", features
        except (TypeError, ValueError):
            pass

    # 6. Strict verified disk evidence validation (no note or column bypasses)
    ev_ok, ev_reason, _ = _promotion_manifest(row, features, eff_gain, root_dir)
    if not ev_ok:
        return False, ev_reason, features

    return True, "Eligible for promotion", features


def _resolve_effective_root(target_log: Path, root_dir: Optional[Path]) -> Path:
    if root_dir is not None:
        return Path(root_dir)
    if target_log.parent.name == "predictions":
        return target_log.resolve().parents[1]
    if (target_log.parent / "data" / "evidence").exists():
        return target_log.parent
    return ROOT_DIR


def promote_forward_rows(
    apply: bool = False,
    log_path: Optional[Path] = None,
    master_path: Optional[Path] = None,
    promotions_path: Optional[Path] = None,
    root_dir: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Scan prediction log and evaluate/promote eligible completed forward rows.

    Guarantees that existing lines in master_path remain byte-identical (D-092).
    """
    target_log = log_path or LOG_PATH
    target_master = master_path or MASTER_PATH
    target_promotions = promotions_path or PROMOTIONS_PATH
    effective_root = _resolve_effective_root(target_log, root_dir)

    if not target_log.exists():
        print(f"Prediction log not found at {target_log}")
        return []

    # Read master with dtype=str to avoid any automatic numeric conversion
    master_df = pd.read_csv(target_master, dtype=str, keep_default_na=False) if target_master.exists() else pd.DataFrame()
    log_df = pd.read_csv(target_log, dtype=str, keep_default_na=False)

    forward_candidates = log_df[log_df["status"].str.strip().str.upper() == "FORWARD"].copy()
    print("\n=================================================================")
    print(f"  OPI GOVERNED ROW PROMOTION RUN [{'APPLY' if apply else 'DRY RUN'}]")
    print("=================================================================")
    print(f"Total FORWARD rows in log: {len(forward_candidates)}")

    eligible_rows = []
    for _, row in forward_candidates.iterrows():
        is_eligible, reason, feats = check_forward_row_eligibility(
            row, master_df, root_dir=effective_root
        )
        ev_manifest: Optional[Dict[str, Any]] = None
        if is_eligible:
            gain = _effective_outcome_for_root(row, effective_root)["actual_gain_pct"]
            ev_ok, ev_reason, ev_manifest = _promotion_manifest(row, feats, gain, effective_root)
            if not ev_ok or ev_manifest is None:
                is_eligible = False
                reason = ev_reason

        company = _clean_val(_row_get(row, "company"))
        listing_date = _clean_val(_row_get(row, "listing_date"))
        actual_gain_disp = _clean_val(_row_get(row, "actual_gain_pct")) or "None"
        print(f"\nCandidate: {company} (Listing Date: {listing_date})")
        print(f"  Status        : {_clean_val(_row_get(row, 'status'))}")
        print(f"  Actual Gain   : {actual_gain_disp}")
        print(f"  Audit Verdict : {'ELIGIBLE' if is_eligible else 'INELIGIBLE'} ({reason})")

        if is_eligible and ev_manifest is not None:
            eligible_rows.append({
                "log_row": row,
                "features": feats,
                "manifest": ev_manifest,
            })

    print(f"\nSummary: {len(eligible_rows)} eligible candidate(s) found.")

    if apply and eligible_rows:
        new_master_rows = []
        promotions = []
        now_iso = datetime.now(timezone.utc).isoformat()

        for item in eligible_rows:
            r = item["log_row"]
            f = item["features"]

            eff_res = _effective_outcome_for_root(r, effective_root)
            eff_gain = eff_res["actual_gain_pct"]

            # Strictly require verified manifest official_opening_price (never back-calculate)
            ev_ok, ev_reason, rechecked = _promotion_manifest(r, f, eff_gain, effective_root)
            if not ev_ok or rechecked is None or rechecked.get("official_opening_price") is None:
                print(f"  Skipped on apply for {_clean_val(_row_get(r, 'company'))}: {ev_reason}")
                continue
            lp_str = str(float(rechecked["official_opening_price"]))

            # Check GMP status
            gmp_raw = f.get("gmp_pct")
            has_gmp = gmp_raw is not None and str(gmp_raw).strip() not in ("", "nan", "None")
            gmp_status = "OBSERVED" if has_gmp else "NOT_RECORDED"

            # Integer year as string
            l_date_str = _clean_val(_row_get(r, "listing_date"))
            year_str = l_date_str[:4] if len(l_date_str) >= 4 else ""

            # Label good
            label_good = "1" if (eff_gain is not None and float(eff_gain) > 10.0) else "0"

            master_rec = {
                "company": _clean_val(_row_get(r, "company")),
                "sector": _clean_val(f.get("sector")),
                "exchange": _clean_val(f.get("exchange")),
                "open_date": _clean_val(_row_get(r, "open_date")),
                "close_date": _clean_val(_row_get(r, "close_date")),
                "listing_date": l_date_str,
                "issue_price": _clean_val(f.get("issue_price")),
                "issue_size_cr": _clean_val(f.get("issue_size_cr")),
                "fresh_issue_pct": _clean_val(f.get("fresh_issue_pct")),
                "ofs_pct": _clean_val(f.get("ofs_pct")),
                "lot_size": _clean_val(f.get("lot_size")),
                "sub_qib": _clean_val(f.get("sub_qib")),
                "sub_nii": _clean_val(f.get("sub_nii")),
                "sub_retail": _clean_val(f.get("sub_retail")),
                "sub_total": _clean_val(f.get("sub_total")),
                "pe_ratio": _clean_val(f.get("pe_ratio")),
                "peer_median_pe": _clean_val(f.get("peer_median_pe")),
                "roe": _clean_val(f.get("roe")),
                "roce": _clean_val(f.get("roce")),
                "debt_equity": _clean_val(f.get("debt_equity")),
                "revenue_growth_pct": _clean_val(f.get("revenue_growth_pct")),
                "pat_margin_pct": _clean_val(f.get("pat_margin_pct")),
                "gmp_pct": _clean_val(f.get("gmp_pct")),
                "nifty_30d_return": _clean_val(f.get("nifty_30d_return")),
                "india_vix": _clean_val(f.get("india_vix")),
                "recent_ipo_avg_gain": _clean_val(f.get("recent_ipo_avg_gain")),
                "listing_price": lp_str,
                "listing_gain_pct": str(eff_gain),
                "label_good": label_good,
                "source_urls": _clean_val(f.get("source_urls")),
                "notes": _clean_val(f.get("notes")) or "Promoted from forward prediction log",
                "year": year_str,
                "gmp_status": gmp_status,
            }
            new_master_rows.append(master_rec)

            manifest_path_str = _clean_val(rechecked.get("_manifest_path"))
            if manifest_path_str:
                try:
                    evidence_ref = (
                        Path(manifest_path_str)
                        .resolve()
                        .relative_to(effective_root.resolve())
                        .as_posix()
                    )
                except ValueError:
                    evidence_ref = Path(manifest_path_str).name
            else:
                evidence_ref = str(f.get("source_urls", "N/A"))

            promotions.append({
                "promoted_at": now_iso,
                "company": _clean_val(_row_get(r, "company")),
                "listing_date": l_date_str,
                "actual_gain_pct": str(eff_gain),
                "model_version": str(f.get("_model_version", "v4.0.0-champion")),
                "evidence_paths": evidence_ref,
                "promoted_by": "scripts/promote_forward_rows.py",
            })

        if new_master_rows:
            target_master.parent.mkdir(parents=True, exist_ok=True)
            # Append strictly without modifying existing lines (D-092)
            if target_master.exists():
                existing_content = target_master.read_text(encoding="utf-8")
                if existing_content and not existing_content.endswith("\n"):
                    with open(target_master, "a", encoding="utf-8") as f_out:
                        f_out.write("\n")

            with open(target_master, "a", newline="", encoding="utf-8") as f_out:
                writer = csv.DictWriter(f_out, fieldnames=MASTER_COLUMNS, lineterminator="\n")
                if not target_master.exists() or os.path.getsize(target_master) == 0:
                    writer.writeheader()
                for row_dict in new_master_rows:
                    writer.writerow(row_dict)

            print(f"Appended {len(new_master_rows)} row(s) to {target_master}")

            target_promotions.parent.mkdir(parents=True, exist_ok=True)
            prom_header = [
                "promoted_at", "company", "listing_date", "actual_gain_pct",
                "model_version", "evidence_paths", "promoted_by",
            ]
            prom_exists = target_promotions.exists() and os.path.getsize(target_promotions) > 0
            with open(target_promotions, "a", newline="", encoding="utf-8") as pf:
                p_writer = csv.DictWriter(pf, fieldnames=prom_header, lineterminator="\n")
                if not prom_exists:
                    p_writer.writeheader()
                for p_dict in promotions:
                    p_writer.writerow(p_dict)

            print(f"Logged {len(promotions)} promotion event(s) to {target_promotions}")

    elif not apply and eligible_rows:
        print("Dry run completed. Run with --apply to execute row promotion.")

    return eligible_rows


def main():
    parser = argparse.ArgumentParser(description="Audit and promote eligible forward prediction rows to master data.")
    parser.add_argument("--apply", action="store_true", help="Execute row promotion (modifies ipo_master.csv and promotions.csv)")
    args = parser.parse_args()

    if args.apply:
        from opi.evaluation_policy import require_verified_cohort
        require_verified_cohort()
    promote_forward_rows(apply=args.apply)


if __name__ == "__main__":
    main()
