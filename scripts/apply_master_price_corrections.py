#!/usr/bin/env python3
"""Append-only evidence-backed listing price correction for data/ipo_master.csv (D-152).

Usage:
    python scripts/apply_master_price_corrections.py [--dry-run | --apply]

Defaults to --dry-run (writes nothing to disk). When --apply is passed:
- Evaluates rows in data/ipo_master.csv with listing_date >= min_listing_date
  strictly by (company, listing_date) key (never by row index).
- Validates disk evidence via scripts.promote_forward_rows.validate_evidence.
- Normalizes verified manifest official_opening_price via Decimal.quantize("0.01")
  only when abs(raw_dec - norm_dec) <= Decimal("0.005").
- Applies price updates only when 0 < abs(old_price - norm_dec) <= Decimal("0.50"),
  recomputing listing_gain_pct and label_good with the project Decimal formula
  and rejecting any row where label_good flips or |gain_diff| > Decimal("0.05").
- Updates only changed cells in data/ipo_master.csv while preserving CSV
  formatting and appends audit records strictly to data/master_corrections.csv.
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import io
import math
import os
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from opi.actuals import latest_manifest
from scripts.promote_forward_rows import (
    ALLOWED_VERIFICATION_STATUSES,
    _clean_val,
    _resolve_and_validate_manifest,
    _resolve_snapshot_path,
    _slugify,
    validate_evidence,
)

MASTER_PATH = ROOT_DIR / "data" / "ipo_master.csv"
CORRECTIONS_PATH = ROOT_DIR / "data" / "master_corrections.csv"
EVIDENCE_DIR = ROOT_DIR / "data" / "evidence" / "actuals"
DEFAULT_MIN_LISTING_DATE = "2026-10-21"

MAX_QUANTIZE_DIFF = Decimal("0.005")
MAX_PRICE_DIFF = Decimal("0.50")
MAX_GAIN_DIFF = Decimal("0.05")

MASTER_CORRECTIONS_COLUMNS = [
    "row_index",
    "company",
    "listing_date",
    "column",
    "old_value",
    "new_value",
    "manifest_filename",
    "manifest_sha256",
    "reason",
    "applied_at",
]


def compute_listing_gain_pct(open_price: Decimal, issue_price: Decimal) -> Decimal:
    """Compute listing gain (%) using the project Decimal formula (opi/actuals.py, opi/log.py)."""
    return ((open_price - issue_price) / issue_price * Decimal("100")).quantize(Decimal("0.01"))


def compute_label_good(gain_pct: Decimal) -> int:
    """Compute binary label_good matching scripts/promote_forward_rows.py (> 10.0%)."""
    return 1 if float(gain_pct) > 10.0 else 0


def _format_decimal_like_master(val: Decimal) -> str:
    """Format quantized Decimal cleanly matching master float style (e.g., 334.4, 305.0, 159.25)."""
    return str(float(val))


def _looks_like_standard_actuals_dir(path: Path) -> bool:
    """Return True if path ends with .../data/evidence/actuals."""
    parts = path.resolve().parts
    return len(parts) >= 3 and parts[-3:] == ("data", "evidence", "actuals")


def _resolve_paths(
    master_path: Optional[Path | str],
    corrections_path: Optional[Path | str],
    root_dir: Optional[Path | str],
    evidence_dir: Optional[Path | str],
) -> Tuple[Path, Path, Path, Path]:
    """Resolve effective root, master, corrections, and evidence paths cleanly."""
    if root_dir is not None:
        effective_root = Path(root_dir)
        target_master = Path(master_path) if master_path is not None else effective_root / "data" / "ipo_master.csv"
        target_corrections = (
            Path(corrections_path) if corrections_path is not None else effective_root / "data" / "master_corrections.csv"
        )
        target_evidence = (
            Path(evidence_dir) if evidence_dir is not None else effective_root / "data" / "evidence" / "actuals"
        )
        return effective_root, target_master, target_corrections, target_evidence

    if evidence_dir is not None and _looks_like_standard_actuals_dir(Path(evidence_dir)):
        effective_root = Path(evidence_dir).resolve().parents[2]
    else:
        effective_root = ROOT_DIR

    target_master = Path(master_path) if master_path is not None else MASTER_PATH
    target_corrections = Path(corrections_path) if corrections_path is not None else CORRECTIONS_PATH
    target_evidence = Path(evidence_dir) if evidence_dir is not None else EVIDENCE_DIR
    return effective_root, target_master, target_corrections, target_evidence


def _validate_custom_evidence_dir(
    row_dict: Dict[str, str],
    evidence_dir: Path,
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """Validate manifest inside a non-standard custom evidence_dir using promote_forward_rows rules."""
    company = _clean_val(row_dict.get("company"))
    listing_date = _clean_val(row_dict.get("listing_date"))[:10]
    if not company or len(listing_date) != 10:
        return False, "Missing company or listing_date", None

    slug = _slugify(company)
    manifest = latest_manifest(evidence_dir, f"{listing_date}_{slug}")
    if manifest is None:
        return False, "Missing verified evidence snapshot and manifest on disk", None

    ver_status = manifest.get("verification_status")
    if not isinstance(ver_status, str) or ver_status.strip() not in ALLOWED_VERIFICATION_STATUSES:
        return False, f"Invalid or missing verification_status in manifest: {ver_status!r}", None

    manifest_company = _clean_val(manifest.get("company"))
    manifest_slug = _slugify(manifest_company)
    if not slug or not manifest_slug or manifest_slug != slug:
        return False, f"Company slug mismatch: manifest={manifest_company!r} vs row={company!r}", None

    manifest_ld = _clean_val(manifest.get("listing_date"))[:10]
    if not manifest_ld or manifest_ld != listing_date:
        return False, f"Listing date mismatch: manifest={manifest_ld!r} vs row={listing_date!r}", None

    stored_sha = manifest.get("snapshot_sha256")
    if not isinstance(stored_sha, str) or not stored_sha.strip():
        return False, "Missing or empty snapshot_sha256 in evidence manifest", None
    stored_sha = stored_sha.strip().lower()

    snap_ok, snap_err, snap_resolved = _resolve_snapshot_path(manifest, evidence_dir, evidence_dir)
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


def _validate_and_load_manifest(
    row_dict: Dict[str, str],
    effective_root: Path,
    target_evidence: Path,
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """Validate row evidence via validate_evidence (or custom evidence_dir fallback) and load manifest."""
    standard_actuals = (effective_root / "data" / "evidence" / "actuals").resolve()
    if target_evidence.resolve() == standard_actuals:
        ev_ok, ev_reason = validate_evidence(row_dict, root_dir=effective_root)
        if not ev_ok:
            return False, ev_reason, None
        m_ok, m_reason, manifest = _resolve_and_validate_manifest(row_dict, root_dir=effective_root)
        if not m_ok or manifest is None:
            return False, m_reason, None
        return True, ev_reason, manifest

    return _validate_custom_evidence_dir(row_dict, target_evidence)


def _evaluate_row(
    row_index: int,
    row_dict: Dict[str, str],
    effective_root: Path,
    target_evidence: Path,
) -> Dict[str, Any]:
    """Evaluate a single in-scope master row against its verified evidence manifest."""
    company = _clean_val(row_dict.get("company"))
    listing_date = _clean_val(row_dict.get("listing_date"))[:10]

    base_entry: Dict[str, Any] = {
        "row_index": row_index,
        "company": company,
        "listing_date": listing_date,
        "issue_price": _clean_val(row_dict.get("issue_price")),
        "old_listing_price": _clean_val(row_dict.get("listing_price")),
        "old_listing_gain_pct": _clean_val(row_dict.get("listing_gain_pct")),
        "old_label_good": _clean_val(row_dict.get("label_good")),
    }

    ev_ok, ev_reason, manifest = _validate_and_load_manifest(row_dict, effective_root, target_evidence)
    if not ev_ok or manifest is None:
        return {**base_entry, "status": "EXCLUDED", "reason": ev_reason}

    manifest_path_str = _clean_val(manifest.get("_manifest_path"))
    if not manifest_path_str or not Path(manifest_path_str).is_file():
        return {**base_entry, "status": "EXCLUDED", "reason": "Verified manifest path missing on disk"}

    manifest_path = Path(manifest_path_str)
    manifest_filename = manifest_path.name
    manifest_sha256 = hashlib.sha256(manifest_path.read_bytes()).hexdigest()

    raw_open = manifest.get("official_opening_price")
    try:
        raw_dec = Decimal(str(raw_open))
        if not raw_dec.is_finite():
            raise InvalidOperation("non-finite")
        norm_dec = raw_dec.quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError, TypeError) as exc:
        return {
            **base_entry,
            "status": "EXCLUDED",
            "manifest_filename": manifest_filename,
            "manifest_sha256": manifest_sha256,
            "reason": f"Invalid manifest official_opening_price {raw_open!r}: {exc}",
        }

    quant_diff = abs(raw_dec - norm_dec)
    if quant_diff > MAX_QUANTIZE_DIFF:
        return {
            **base_entry,
            "status": "EXCLUDED",
            "manifest_filename": manifest_filename,
            "manifest_sha256": manifest_sha256,
            "raw_open_price": str(raw_dec),
            "reason": (
                f"Manifest opening price {raw_dec} differs from quantize('0.01') value {norm_dec} "
                f"by {quant_diff} > {MAX_QUANTIZE_DIFF}; excluded without normalizing"
            ),
        }

    try:
        old_price_dec = Decimal(base_entry["old_listing_price"])
        issue_dec = Decimal(base_entry["issue_price"])
        old_gain_dec = Decimal(base_entry["old_listing_gain_pct"])
        old_label_int = int(Decimal(base_entry["old_label_good"]))
        if issue_dec <= 0:
            raise ValueError("issue_price must be positive")
    except (InvalidOperation, ValueError, TypeError) as exc:
        return {
            **base_entry,
            "status": "EXCLUDED",
            "manifest_filename": manifest_filename,
            "manifest_sha256": manifest_sha256,
            "reason": f"Invalid numeric field in master row: {exc}",
        }

    price_diff = abs(old_price_dec - norm_dec)
    new_price_str = _format_decimal_like_master(norm_dec)
    common_meta = {
        **base_entry,
        "manifest_filename": manifest_filename,
        "manifest_sha256": manifest_sha256,
        "raw_open_price": str(raw_dec),
        "normalized_open_price": str(norm_dec),
        "new_listing_price": new_price_str,
        "price_diff": str(price_diff),
    }

    if price_diff == Decimal("0"):
        return {
            **common_meta,
            "status": "UNCHANGED",
            "new_listing_gain_pct": base_entry["old_listing_gain_pct"],
            "new_label_good": str(old_label_int),
            "reason": "Listing price already matches verified manifest",
        }

    if price_diff > MAX_PRICE_DIFF:
        return {
            **common_meta,
            "status": "REJECTED",
            "reason": f"Price difference {price_diff} exceeds maximum tolerance {MAX_PRICE_DIFF}",
        }

    new_gain_dec = compute_listing_gain_pct(norm_dec, issue_dec)
    new_label_int = compute_label_good(new_gain_dec)
    gain_diff = abs(new_gain_dec - old_gain_dec)

    if new_label_int != old_label_int:
        return {
            **common_meta,
            "status": "REJECTED",
            "new_listing_gain_pct": _format_decimal_like_master(new_gain_dec),
            "new_label_good": str(new_label_int),
            "gain_diff": str(gain_diff),
            "reason": f"label_good flip rejected ({old_label_int} -> {new_label_int})",
        }

    if gain_diff > MAX_GAIN_DIFF:
        return {
            **common_meta,
            "status": "REJECTED",
            "new_listing_gain_pct": _format_decimal_like_master(new_gain_dec),
            "new_label_good": str(new_label_int),
            "gain_diff": str(gain_diff),
            "reason": f"Listing gain delta {gain_diff} pp exceeds maximum {MAX_GAIN_DIFF} pp",
        }

    changed_columns: List[Tuple[str, str, str]] = [
        ("listing_price", base_entry["old_listing_price"], new_price_str),
    ]
    new_gain_str = base_entry["old_listing_gain_pct"]
    if new_gain_dec != old_gain_dec:
        new_gain_str = _format_decimal_like_master(new_gain_dec)
        changed_columns.append(("listing_gain_pct", base_entry["old_listing_gain_pct"], new_gain_str))

    return {
        **common_meta,
        "status": "CORRECT",
        "new_listing_gain_pct": new_gain_str,
        "new_label_good": str(new_label_int),
        "gain_diff": str(gain_diff),
        "changed_columns": changed_columns,
        "reason": f"D-152 verified manifest correction (|diff|={price_diff} INR, |gain_diff|={gain_diff} pp)",
    }


def _write_master_preserving_format(
    target_master: Path,
    fieldnames: List[str],
    rows: List[Dict[str, str]],
    lineterminator: str,
) -> None:
    """Atomically write updated master CSV preserving fieldnames and line terminators."""
    tmp_path = target_master.with_name(f".{target_master.name}.tmp")
    with open(tmp_path, "w", newline="", encoding="utf-8") as f_out:
        writer = csv.DictWriter(
            f_out,
            fieldnames=fieldnames,
            lineterminator=lineterminator,
            quoting=csv.QUOTE_MINIMAL,
        )
        writer.writeheader()
        writer.writerows(rows)
    os.replace(tmp_path, target_master)


def _append_corrections_ledger(
    target_corrections: Path,
    records: List[Dict[str, Any]],
) -> None:
    """Strictly append new correction rows to master_corrections.csv (create header if absent)."""
    if not records:
        return
    target_corrections.parent.mkdir(parents=True, exist_ok=True)
    exists_nonempty = target_corrections.exists() and target_corrections.stat().st_size > 0
    if exists_nonempty:
        existing_text = target_corrections.read_text(encoding="utf-8")
        if existing_text and not existing_text.endswith("\n"):
            with open(target_corrections, "a", encoding="utf-8") as f_nl:
                f_nl.write("\n")

    with open(target_corrections, "a", newline="", encoding="utf-8") as f_out:
        writer = csv.DictWriter(
            f_out,
            fieldnames=MASTER_CORRECTIONS_COLUMNS,
            lineterminator="\n",
            quoting=csv.QUOTE_MINIMAL,
        )
        if not exists_nonempty:
            writer.writeheader()
        for rec in records:
            writer.writerow(rec)


def apply_master_price_corrections(
    apply: bool = False,
    master_path: Optional[Path | str] = None,
    corrections_path: Optional[Path | str] = None,
    root_dir: Optional[Path | str] = None,
    evidence_dir: Optional[Path | str] = None,
    min_listing_date: str = DEFAULT_MIN_LISTING_DATE,
) -> Dict[str, Any]:
    """Audit (and optionally apply) verified manifest listing price corrections for D-152."""
    effective_root, target_master, target_corrections, target_evidence = _resolve_paths(
        master_path=master_path,
        corrections_path=corrections_path,
        root_dir=root_dir,
        evidence_dir=evidence_dir,
    )

    if not target_master.exists():
        raise FileNotFoundError(f"Master CSV not found: {target_master}")

    raw_text = target_master.read_text(encoding="utf-8")
    lineterminator = "\r\n" if "\r\n" in raw_text else "\n"
    reader = csv.DictReader(io.StringIO(raw_text, newline=""))
    fieldnames = list(reader.fieldnames or [])
    rows = list(reader)

    in_scope_items: List[Tuple[int, Tuple[str, str], Dict[str, str]]] = []
    seen_keys: set[Tuple[str, str]] = set()
    for idx, row in enumerate(rows):
        listing_date = _clean_val(row.get("listing_date"))[:10]
        if len(listing_date) == 10 and listing_date >= min_listing_date:
            key = (_clean_val(row.get("company")), listing_date)
            if key in seen_keys:
                raise ValueError(f"Duplicate in-scope (company, listing_date) key in master CSV: {key}")
            seen_keys.add(key)
            in_scope_items.append((idx, key, row))

    candidates: List[Dict[str, Any]] = []
    unchanged: List[Dict[str, Any]] = []
    excluded: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    updates_by_key: Dict[Tuple[str, str], Dict[str, Any]] = {}

    for idx, key, row in in_scope_items:
        result = _evaluate_row(idx, row, effective_root, target_evidence)
        status = result["status"]
        if status == "CORRECT":
            candidates.append(result)
            updates_by_key[key] = result
        elif status == "UNCHANGED":
            unchanged.append(result)
        elif status == "EXCLUDED":
            excluded.append(result)
        else:
            rejected.append(result)

    applied_records: List[Dict[str, Any]] = []
    if apply and updates_by_key:
        applied_at = datetime.now(timezone.utc).isoformat()
        # Lookup and mutate strictly by (company, listing_date), never by row index.
        for row in rows:
            listing_date = _clean_val(row.get("listing_date"))[:10]
            if len(listing_date) != 10 or listing_date < min_listing_date:
                continue
            key = (_clean_val(row.get("company")), listing_date)
            update_spec = updates_by_key.get(key)
            if update_spec is None:
                continue
            for col_name, old_val, new_val in update_spec["changed_columns"]:
                row[col_name] = new_val
                applied_records.append({
                    "row_index": update_spec["row_index"],
                    "company": update_spec["company"],
                    "listing_date": update_spec["listing_date"],
                    "column": col_name,
                    "old_value": old_val,
                    "new_value": new_val,
                    "manifest_filename": update_spec["manifest_filename"],
                    "manifest_sha256": update_spec["manifest_sha256"],
                    "reason": update_spec["reason"],
                    "applied_at": applied_at,
                })
            update_spec["status"] = "APPLIED"

        _write_master_preserving_format(target_master, fieldnames, rows, lineterminator)
        _append_corrections_ledger(target_corrections, applied_records)

    return {
        "apply": apply,
        "min_listing_date": min_listing_date,
        "total_master_rows": len(rows),
        "in_scope_count": len(in_scope_items),
        "candidates": candidates,
        "applied": applied_records,
        "unchanged": unchanged,
        "excluded": excluded,
        "rejected": rejected,
        "master_path": str(target_master),
        "corrections_path": str(target_corrections),
    }


def _print_summary(report: Dict[str, Any]) -> None:
    mode = "APPLY" if report["apply"] else "DRY-RUN"
    print("=" * 78)
    print(f"  OPI D-152 MASTER PRICE CORRECTIONS [{mode}]")
    print("=" * 78)
    print(f"Master rows total : {report['total_master_rows']}")
    print(f"In-scope (>= {report['min_listing_date']}) : {report['in_scope_count']}")
    print(f"To correct / applied : {len(report['candidates'])} / {len(report['applied'])}")
    print(f"Unchanged (diff == 0): {len(report['unchanged'])}")
    print(f"Excluded             : {len(report['excluded'])}")
    print(f"Rejected             : {len(report['rejected'])}")
    print("-" * 78)
    for item in report["candidates"]:
        print(
            f"  [{item['status']}] idx={item['row_index']} {item['company']} ({item['listing_date']}): "
            f"{item['old_listing_price']} -> {item['new_listing_price']} "
            f"(gain {item['old_listing_gain_pct']} -> {item['new_listing_gain_pct']}, "
            f"label {item['old_label_good']} -> {item['new_label_good']}) [{item['manifest_filename']}]"
        )
    for item in report["unchanged"]:
        print(
            f"  [UNCHANGED] idx={item['row_index']} {item['company']} ({item['listing_date']}): "
            f"{item['old_listing_price']} == {item['new_listing_price']}"
        )
    for item in report["excluded"]:
        print(
            f"  [EXCLUDED] idx={item['row_index']} {item['company']} ({item['listing_date']}): "
            f"{item['reason']}"
        )
    for item in report["rejected"]:
        print(
            f"  [REJECTED] idx={item['row_index']} {item['company']} ({item['listing_date']}): "
            f"{item['reason']}"
        )
    print("=" * 78)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit and apply verified manifest price corrections to data/ipo_master.csv (D-152)."
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("--dry-run", action="store_true", help="Report planned corrections without writing (default)")
    mode_group.add_argument("--apply", action="store_true", help="Apply corrections to master CSV and append ledger")
    parser.add_argument("--master-path", type=Path, default=None, help="Optional custom ipo_master.csv path")
    parser.add_argument("--corrections-path", type=Path, default=None, help="Optional custom master_corrections.csv path")
    parser.add_argument("--root-dir", type=Path, default=None, help="Optional custom repository root directory")
    parser.add_argument("--evidence-dir", type=Path, default=None, help="Optional custom actuals evidence directory")
    parser.add_argument("--min-listing-date", default=DEFAULT_MIN_LISTING_DATE, help="Minimum listing_date (YYYY-MM-DD)")
    args = parser.parse_args(argv)

    report = apply_master_price_corrections(
        apply=args.apply,
        master_path=args.master_path,
        corrections_path=args.corrections_path,
        root_dir=args.root_dir,
        evidence_dir=args.evidence_dir,
        min_listing_date=args.min_listing_date,
    )
    _print_summary(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
