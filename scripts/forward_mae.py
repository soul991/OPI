"""Compute forward cohort listing outcomes, MAE, and evidence metadata.

This script audits predictions/prediction_log.csv against
predictions/outcome_corrections.csv and data/evidence/actuals/ manifests,
calculating cumulative forward MAE and formatting the verified outcomes table.
"""

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

PREDICTION_LOG_PATH = ROOT_DIR / "predictions" / "prediction_log.csv"
OUTCOME_CORRECTIONS_PATH = ROOT_DIR / "predictions" / "outcome_corrections.csv"
EVIDENCE_DIR = ROOT_DIR / "data" / "evidence" / "actuals"

VERIFIED_MANIFEST_STATUSES = frozenset({
    "VERIFIED_IN_SNAPSHOT",
    "VERIFIED_TIER2_CROSS_CHECKED",
    "VERIFIED_TIER2B_DUAL_SOURCE",
    "VERIFIED_TIER2B_CROSS_CHECKED",
    "VERIFIED_TIER2_ARBITRATED",
})


def _clean_str(value: Any) -> str:
    """Convert optional scalar to stripped string, treating NaN/None literals as empty."""
    if value is None:
        return ""
    s = str(value).strip()
    return "" if s.lower() in ("nan", "none", "null") else s


def _is_manifest_verified(md: Optional[Dict[str, Any]]) -> bool:
    """Return True only when manifest has an approved verification_status and non-empty snapshot_sha256."""
    if not isinstance(md, dict):
        return False
    ver_status = md.get("verification_status")
    snap_sha = md.get("snapshot_sha256")
    if not isinstance(ver_status, str) or ver_status.strip() not in VERIFIED_MANIFEST_STATUSES:
        return False
    if not isinstance(snap_sha, str) or snap_sha.strip().lower() in ("", "none", "null"):
        return False
    return True


def _extract_manifest_open_price(md: Optional[Dict[str, Any]]) -> Optional[float]:
    """Extract opening price from official_opening_price or read-only legacy parsed_open_price."""
    if not isinstance(md, dict):
        return None
    for key in ("official_opening_price", "parsed_open_price"):
        val = md.get(key)
        if val is None or isinstance(val, bool) or str(val).strip() == "":
            continue
        try:
            return round(float(val), 2)
        except (TypeError, ValueError):
            continue
    return None


def _extract_outcome_source(md: Optional[Dict[str, Any]], *, fallback: str = "tier1") -> str:
    """Determine outcome_source tier from manifest fields, source_role, or filename stem."""
    if not isinstance(md, dict):
        return fallback
    raw_source = md.get("outcome_source")
    if isinstance(raw_source, str) and raw_source.strip():
        return raw_source.strip()
    if str(md.get("source_role", "")).strip() == "tier2b_primary":
        return "tier2b"
    manifest_path = md.get("_manifest_path")
    stem = Path(manifest_path).stem.lower() if manifest_path else ""
    if "tier2b" in stem:
        return "tier2b"
    ver_status = str(md.get("verification_status", "")).strip()
    if ver_status in ("VERIFIED_TIER2B_DUAL_SOURCE", "VERIFIED_TIER2B_CROSS_CHECKED"):
        return "tier2b"
    if ver_status in ("VERIFIED_TIER2_CROSS_CHECKED", "VERIFIED_TIER2_ARBITRATED"):
        return "tier2"
    return fallback


def _manifest_stem_from_path(ev_path: Path) -> str:
    """Extract base manifest stem from a snapshot, legacy JSON, or revisioned manifest path."""
    name = ev_path.name
    if ".manifest." in name and name.endswith(".json"):
        return name.split(".manifest.", 1)[0]
    if name.endswith(".manifest.json"):
        return name[: -len(".manifest.json")]
    return re.sub(r"\.[0-9a-f]{16}$", "", ev_path.stem)


def _read_direct_legacy_manifest(path: Path) -> Optional[Dict[str, Any]]:
    """Read a JSON manifest file directly when latest_manifest has no matching revision."""
    if not path.is_file() or path.suffix.lower() != ".json":
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    result = dict(data)
    result.setdefault("legacy", ".manifest." not in path.name)
    result["_manifest_path"] = str(path)
    return result


def _resolve_initial_manifest(
    p_ev: Path,
    ld_date: str,
    slug: str,
    notes: str,
    latest_manifest_fn: Any,
) -> Optional[Dict[str, Any]]:
    """Resolve manifest via latest_manifest, checking _chittorgarh_tier2b when missing or indicated."""
    if not p_ev.exists():
        return None
    base_stem = f"{ld_date}_{slug}"
    t2b_stem = f"{base_stem}_chittorgarh_tier2b"
    md_base = latest_manifest_fn(p_ev, base_stem)
    md_t2b = latest_manifest_fn(p_ev, t2b_stem)
    if md_base is None:
        return md_t2b
    if md_t2b is not None:
        notes_lower = notes.lower()
        if "outcome_source=tier2b" in notes_lower or "_chittorgarh_tier2b" in notes_lower:
            return md_t2b
        if not _is_manifest_verified(md_base) and _is_manifest_verified(md_t2b):
            return md_t2b
    return md_base


def _resolve_correction_manifest(
    ev_path_raw: str,
    p_ev: Path,
    latest_manifest_fn: Any,
) -> Optional[Dict[str, Any]]:
    """Resolve a correction row's manifest via latest_manifest on stem or ROOT_DIR / evidence_path fallback."""
    if not ev_path_raw:
        return None
    ev_p = Path(ev_path_raw)
    corr_stem = _manifest_stem_from_path(ev_p)

    if p_ev.exists():
        md = latest_manifest_fn(p_ev, corr_stem)
        if md is not None:
            return md
        direct_in_ev = _read_direct_legacy_manifest(p_ev / ev_p.name)
        if direct_in_ev is not None:
            return direct_in_ev

    direct_p = ev_p if ev_p.is_absolute() else (ROOT_DIR / ev_p)
    if direct_p.parent.is_dir():
        md = latest_manifest_fn(direct_p.parent, corr_stem)
        if md is not None:
            return md
        direct_md = _read_direct_legacy_manifest(direct_p)
        if direct_md is not None:
            return direct_md

    return None


def get_forward_cohort_data(
    log_path: Path = PREDICTION_LOG_PATH,
    corrections_path: Path = OUTCOME_CORRECTIONS_PATH,
    evidence_dir: Path = EVIDENCE_DIR,
) -> List[Dict[str, Any]]:
    """Extract all evaluated prospective FORWARD rows with their outcome metadata."""
    import pandas as pd

    log_path = Path(log_path)
    if not log_path.exists():
        return []

    df = pd.read_csv(log_path)
    fwd = df[df["status"] == "FORWARD"].copy()

    corr_p = Path(corrections_path)
    corr = pd.read_csv(corr_p) if corr_p.exists() else pd.DataFrame()

    from opi.actuals import latest_manifest

    p_ev = Path(evidence_dir)
    has_corr_keys = not corr.empty and "company" in corr.columns and "listing_date" in corr.columns
    has_field_col = not corr.empty and "field" in corr.columns

    rows = []
    for _, r in fwd.iterrows():
        c = _clean_str(r.get("company"))
        ld = _clean_str(r.get("listing_date"))
        c_norm = c.casefold()
        ld_date = ld[:10]

        matching_corr = []
        if has_corr_keys and c_norm and ld_date:
            for _, crow in corr.iterrows():
                if (
                    _clean_str(crow.get("company")).casefold() == c_norm
                    and _clean_str(crow.get("listing_date"))[:10] == ld_date
                ):
                    matching_corr.append(crow)

        act_val = r.get("actual_gain_pct")
        if has_field_col:
            for crow in matching_corr:
                if _clean_str(crow.get("field")) == "actual_gain_pct":
                    new_val = crow.get("new_value")
                    if pd.notna(new_val) and _clean_str(new_val) != "":
                        act_val = float(new_val)

        if pd.isna(act_val) or _clean_str(act_val) == "":
            continue
        act_pct = float(act_val)
        pred_pct = float(r["pred_gain_pct"])
        abs_err = round(abs(pred_pct - act_pct), 4)

        val = r.get("features_snapshot_json", "")
        if str(val).startswith("{"):
            snap = json.loads(str(val))
        elif Path(str(val)).exists():
            with open(str(val), "r", encoding="utf-8") as f:
                snap = json.load(f)
        else:
            snap = {}
        issue_price = float(snap.get("issue_price", 0.0))

        notes = _clean_str(r.get("notes"))
        default_source = (
            "tier2b"
            if "outcome_source=tier2b" in notes
            else ("tier2" if "outcome_source=tier2" in notes else "tier1")
        )
        ev_file = ""
        out_source = default_source
        rec_open = round(issue_price * (1.0 + act_pct / 100.0), 2)
        evidence_verified = False

        slug = re.sub(r"[^a-z0-9]+", "-", c.lower()).strip("-")
        md = _resolve_initial_manifest(p_ev, ld_date, slug, notes, latest_manifest)
        if md is not None:
            manifest_path = md.get("_manifest_path")
            ev_file = Path(manifest_path).name if manifest_path else ""
            out_source = _extract_outcome_source(md, fallback=default_source)
            evidence_verified = _is_manifest_verified(md)
            manifest_open = _extract_manifest_open_price(md)
            if manifest_open is not None:
                rec_open = manifest_open

        if matching_corr:
            latest_corr = matching_corr[-1]
            ev_path_raw = _clean_str(latest_corr.get("evidence_path"))
            corr_md = _resolve_correction_manifest(ev_path_raw, p_ev, latest_manifest)

            if corr_md is not None and corr_md.get("_manifest_path"):
                ev_file = Path(corr_md["_manifest_path"]).name
            elif ev_path_raw:
                ev_file = Path(ev_path_raw).name

            corr_tier = _clean_str(latest_corr.get("tier"))
            if corr_tier:
                out_source = corr_tier
            elif corr_md is not None:
                out_source = _extract_outcome_source(corr_md, fallback=out_source)

            evidence_verified = _is_manifest_verified(corr_md)

            corr_open = _extract_manifest_open_price(corr_md)
            if corr_open is not None:
                rec_open = corr_open
            else:
                rec_open = round(issue_price * (1.0 + act_pct / 100.0), 2)
                reason_str = _clean_str(latest_corr.get("reason"))
                m = re.search(r"(\d+(?:\.\d+)?),\s*[+-]?\d+", reason_str)
                if m:
                    rec_open = round(float(m.group(1)), 2)

        provenance_status = "verified" if evidence_verified else "unverified"
        rows.append({
            "company": c,
            "listing_date": ld,
            "issue_price": issue_price,
            "recorded_listing_open": rec_open,
            "actual_gain_pct": act_pct,
            "pred_gain_pct": pred_pct,
            "abs_err": abs_err,
            "outcome_source": out_source,
            "evidence_file": ev_file,
            "evidence_verified": evidence_verified,
            "provenance_status": provenance_status,
        })

    return rows


def compute_forward_cohort_mae(
    log_path: Path = PREDICTION_LOG_PATH,
    corrections_path: Path = OUTCOME_CORRECTIONS_PATH,
    evidence_dir: Path = EVIDENCE_DIR,
) -> Dict[str, Any]:
    """Calculate sample size and cumulative MAE across all evaluated forward rows."""
    rows = get_forward_cohort_data(log_path, corrections_path, evidence_dir)
    errors = [r["abs_err"] for r in rows]
    mae = sum(errors) / len(errors) if errors else 0.0
    return {
        "n": len(rows),
        "mae": round(mae, 4),
        "rows": rows,
    }


def generate_forward_cohort_markdown_table(rows: List[Dict[str, Any]]) -> str:
    """Generate Markdown table for forward cohort outcomes, provenance, and evidence."""
    lines = [
        "| Company | Issue Price | Recorded Listing Open | Actual % | Outcome Source | Provenance | Evidence File |",
        "|---|:---:|:---:|:---:|:---:|:---:|---|",
    ]
    for r in rows:
        sign = "+" if r["actual_gain_pct"] >= 0 else ""
        prov = r.get("provenance_status")
        if not prov:
            prov = "verified" if r.get("evidence_verified") else "unverified"
        lines.append(
            f"| **{r['company']}** | ₹{r['issue_price']:.2f} | ₹{r['recorded_listing_open']:.2f} | **{sign}{r['actual_gain_pct']:.2f}%** | `{r['outcome_source']}` | `{prov}` | `{r['evidence_file']}` |"
        )
    return "\n".join(lines)


def main() -> int:
    res = compute_forward_cohort_mae()
    print("=" * 78)
    print("  OPI PROSPECTIVE FORWARD COHORT PERFORMANCE & EVIDENCE AUDIT")
    print("=" * 78)
    print(f"Sample Size (n) : {res['n']}")
    print(f"Cumulative MAE  : {res['mae']:.4f} pp")
    print("-" * 78)
    print("Per-IPO Predictions, Outcomes, and Errors:")
    for r in res["rows"]:
        sign_p = "+" if r["pred_gain_pct"] >= 0 else ""
        sign_a = "+" if r["actual_gain_pct"] >= 0 else ""
        print(f"  - {r['company']} ({r['listing_date']}): Pred={sign_p}{r['pred_gain_pct']:.2f}%, Actual={sign_a}{r['actual_gain_pct']:.2f}%, Abs Err={r['abs_err']:.4f} pp")
    print("-" * 78)
    print("Forward Outcomes Evidence & Provenance Table:")
    print(generate_forward_cohort_markdown_table(res["rows"]))
    print("=" * 78)
    return 0


if __name__ == "__main__":
    sys.exit(main())
