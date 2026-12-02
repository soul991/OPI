"""Append-only forward prediction log and outcome recording module."""

import csv
from decimal import Decimal
import hashlib
import json
import logging
import os
from datetime import datetime, date, timezone, timedelta
from pathlib import Path
from typing import Dict, Any, Optional, Tuple, Callable
from urllib.parse import urlsplit
import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parents[1]
LOG_PATH = ROOT_DIR / "predictions" / "prediction_log.csv"
RUN_LOG_PATH = ROOT_DIR / "predictions" / "run_log.csv"
MODEL_VERSIONS_PATH = ROOT_DIR / "predictions" / "model_versions.csv"

MODEL_VERSIONS_COLUMNS = [
    "scored_at",
    "company",
    "listing_date",
    "model_version",
    "role",
    "pred_gain_pct",
    "pred_prob_gt10",
    "backfilled",
]

IST = timezone(timedelta(hours=5, minutes=30))
_TEST_FIXTURE_CLOCK: Optional[Callable[[], str]] = None


def set_test_fixture_clock(clock_fn: Optional[Callable[[], str]] = None):
    """Set or reset an explicit fixture clock strictly for test runs."""
    global _TEST_FIXTURE_CLOCK
    _TEST_FIXTURE_CLOCK = clock_fn


def get_write_timestamp() -> str:
    """Generate ISO 8601 timestamp with timezone offset at write time.
    Never accepts caller-supplied or hardcoded timestamps except via test fixture clock.
    """
    if _TEST_FIXTURE_CLOCK is not None:
        return _TEST_FIXTURE_CLOCK()
    return datetime.now(IST).isoformat()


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
    "notes"
]

EXCLUDE_FROM_SNAPSHOT = {"listing_price", "listing_gain_pct", "label_good"}


def serialize_features_snapshot(features: Dict[str, Any], model_version: Optional[str] = None) -> str:
    """Serialize feature inputs into auditable JSON, excluding outcome labels."""
    clean = {}
    if model_version:
        clean["_model_version"] = model_version
    for k, v in features.items():
        if k in EXCLUDE_FROM_SNAPSHOT:
            continue
        if v is None:
            clean[k] = None
        elif isinstance(v, (list, tuple, dict)):
            clean[k] = v
        elif isinstance(v, (np.ndarray, pd.Series)):
            clean[k] = v.tolist()
        elif pd.isna(v):
            clean[k] = None
        elif isinstance(v, (int, np.integer)):
            clean[k] = int(v)
        elif isinstance(v, (float, np.floating)):
            clean[k] = round(float(v), 4)
        else:
            clean[k] = str(v)
    return json.dumps(clean, ensure_ascii=False, sort_keys=True)


def append_run_log(run_id: str, action: str, company: str, status: str, details: str = "", run_log_path: Optional[Path] = None):
    """Record operational execution status to predictions/run_log.csv."""
    target_path = Path(run_log_path) if run_log_path else RUN_LOG_PATH
    target_path.parent.mkdir(parents=True, exist_ok=True)
    file_exists = target_path.exists()
    with open(target_path, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(["timestamp", "run_id", "action", "company", "status", "details"])
        writer.writerow([get_write_timestamp(), run_id, action, company, status, details])


def append_prediction_log(
    company: str,
    open_date: str,
    close_date: str,
    listing_date: str,
    features: Dict[str, Any],
    pred_gain_pct: float,
    pred_prob_gt10: float,
    gmp_pct_at_scoring: Optional[float],
    status: str = "FORWARD",
    notes: str = "",
    model_version: Optional[str] = None,
    _fixture_clock: Optional[Callable[[], str]] = None,
    log_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Append a verified forward prediction row to predictions/prediction_log.csv (append-only).
    Timestamp is strictly generated at write time with timezone offset.
    """
    target_log = Path(log_path) if log_path else LOG_PATH
    target_log.parent.mkdir(parents=True, exist_ok=True)
    file_exists = target_log.exists() and target_log.stat().st_size > 0
    
    if _fixture_clock is not None:
        timestamp = _fixture_clock()
    else:
        timestamp = get_write_timestamp()
    snapshot_json = serialize_features_snapshot(features, model_version)
    
    row_dict = {
        "scored_at": timestamp,
        "company": company,
        "open_date": open_date,
        "close_date": close_date,
        "listing_date": listing_date,
        "features_snapshot_json": snapshot_json,
        "pred_gain_pct": round(float(pred_gain_pct), 2),
        "pred_prob_gt10": round(float(pred_prob_gt10), 4),
        "gmp_pct_at_scoring": round(float(gmp_pct_at_scoring), 2) if gmp_pct_at_scoring is not None else None,
        "actual_gain_pct": None,
        "status": status,
        "notes": notes
    }
    
    # Check for existing forward duplicate (case-insensitive)
    if file_exists:
        try:
            existing = pd.read_csv(target_log)
            comp_norm = company.strip().lower()
            f_dup = existing[
                (existing["company"].astype(str).str.strip().str.lower() == comp_norm)
                & (existing["listing_date"].astype(str).str.strip() == str(listing_date).strip())
                & (existing["status"] == "FORWARD")
            ]
            if len(f_dup) > 0 and status == "FORWARD":
                raise ValueError(f"Duplicate active FORWARD prediction already logged for {company} listing on {listing_date}")
        except pd.errors.EmptyDataError:
            file_exists = False
            
    with open(target_log, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(LOG_COLUMNS)
        writer.writerow([row_dict[col] for col in LOG_COLUMNS])

    if status == "FORWARD":
        champ_ver = model_version or "v4.0.0-champion"
        try:
            versions_target = (target_log.parent / "model_versions.csv") if log_path else None
            append_model_version_log(
                scored_at=timestamp,
                company=company,
                listing_date=listing_date,
                model_version=champ_ver,
                role="champion",
                pred_gain_pct=pred_gain_pct,
                pred_prob_gt10=pred_prob_gt10,
                backfilled=False,
                versions_path=versions_target,
            )
            _score_and_record_shadow_models(
                scored_at=timestamp,
                company=company,
                listing_date=listing_date,
                features=features,
                versions_path=versions_target,
            )
        except Exception as e:
            logger.error(f"Failed to record model versions for {company}: {e}")
        
    return row_dict


from typing import Dict, Any, Optional, Tuple, Union

def append_model_version_log(
    scored_at: str,
    company: str,
    listing_date: str,
    model_version: str,
    role: str,
    pred_gain_pct: float,
    pred_prob_gt10: float,
    backfilled: bool = False,
    versions_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Append a row to predictions/model_versions.csv with deduplication (D-106)."""
    target = Path(versions_path) if versions_path else MODEL_VERSIONS_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    file_exists = target.exists() and target.stat().st_size > 0
    row_dict = {
        "scored_at": scored_at,
        "company": company,
        "listing_date": listing_date,
        "model_version": model_version,
        "role": role,
        "pred_gain_pct": round(float(pred_gain_pct), 2),
        "pred_prob_gt10": round(float(pred_prob_gt10), 4),
        "backfilled": bool(backfilled),
    }

    if file_exists:
        try:
            existing = pd.read_csv(target)
            comp_norm = company.strip().lower()
            dup = existing[
                (existing["company"].astype(str).str.strip().str.lower() == comp_norm)
                & (existing["listing_date"].astype(str).str.strip() == str(listing_date).strip())
                & (existing["model_version"].astype(str).str.strip() == str(model_version).strip())
            ]
            if len(dup) > 0:
                logger.info(f"Model version log already exists for {company} ({model_version}); skipping append.")
                return row_dict
        except Exception:
            pass

    with open(target, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(MODEL_VERSIONS_COLUMNS)
        writer.writerow([row_dict[c] for c in MODEL_VERSIONS_COLUMNS])
    return row_dict


def _score_and_record_shadow_models(
    scored_at: str,
    company: str,
    listing_date: str,
    features: Dict[str, Any],
    versions_path: Optional[Path] = None,
):
    """Score candidate with all active shadow models in registry and record to model_versions.csv (D-106)."""
    reg_path = ROOT_DIR / "model" / "registry.json"
    if not reg_path.exists():
        return
    try:
        with open(reg_path, "r", encoding="utf-8") as f:
            registry = json.load(f)
    except Exception:
        return

    active_champ = registry.get("active_champion")
    models = registry.get("models", {})

    from opi.score import ModelIntegrityError, score_ipo, verified_joblib_load

    for mod_name, mod_meta in models.items():
        if mod_name == active_champ:
            continue
        if not isinstance(mod_meta, dict):
            continue
        if (
            str(mod_meta.get("role", "")).strip().lower() == "retired"
            or str(mod_meta.get("status", "")).strip().lower() == "retired"
        ):
            continue
        role = mod_meta.get("role") or ("champion" if mod_meta.get("champion") else "shadow")
        if role != "shadow":
            continue
        art_rel = mod_meta.get("artifact_path")
        if not art_rel or not isinstance(art_rel, str):
            logger.error(
                f"SHA-256 verification failed for shadow artifact {mod_name} "
                f"[ModelIntegrityError / integrity]: missing artifact_path"
            )
            continue
        cand_path = Path(art_rel)
        art_path = cand_path if cand_path.is_absolute() else (ROOT_DIR / cand_path)
        exp_sha = mod_meta.get("sha256")
        try:
            art = verified_joblib_load(art_path, exp_sha, label=mod_name)
            res = score_ipo(features, custom_artifact=art, custom_model_version=mod_name)
            append_model_version_log(
                scored_at=scored_at,
                company=company,
                listing_date=listing_date,
                model_version=mod_name,
                role="shadow",
                pred_gain_pct=res["predicted_gain_pct"],
                pred_prob_gt10=res["prob_gt10"],
                backfilled=False,
                versions_path=versions_path,
            )
        except ModelIntegrityError as e:
            logger.error(
                f"SHA-256 verification failed for shadow artifact {art_path} ({mod_name}) "
                f"[ModelIntegrityError / integrity]: {e}"
            )
        except Exception as e:
            logger.error(f"Shadow scoring failed for model {mod_name} on {company}: {e}")


def update_actual_outcome(
    company: str,
    listing_date: str,
    actual_listing_price: Optional[float] = None,
    issue_price: Optional[float] = None,
    actual_gain_pct: Optional[float] = None,
    source_url: str = "",
    source_snapshot_path: Optional[str] = None,
    log_path: Optional[Union[str, Path]] = None,
    outcome_source: str = "tier1",
) -> Tuple[bool, str]:
    """Record an actual only when an official exchange snapshot is present."""
    target_log = Path(log_path) if log_path else LOG_PATH
    if not target_log.exists():
        return False, f"{target_log} does not exist"

    if actual_gain_pct is not None:
        return False, "Direct gain entry is disabled; provide a verified opening price and issue price."
    if not source_url or not source_snapshot_path:
        return False, "An official source URL and saved evidence snapshot are required."
    try:
        source_parts = urlsplit(source_url)
        source_host = (source_parts.hostname or "").lower().rstrip(".")
        allowed_domains = (
            "nseindia.com", "bseindia.com",
            "finance.yahoo.com", "query1.finance.yahoo.com", "query2.finance.yahoo.com",
            "chittorgarh.com", "groww.in"
        )
        official_host = source_parts.scheme == "https" and any(
            source_host == domain or source_host.endswith("." + domain)
            for domain in allowed_domains
        ) and not source_parts.username and not source_parts.password and source_parts.port in (None, 443)
        snapshot = Path(source_snapshot_path)
        if not snapshot.is_absolute():
            snapshot = ROOT_DIR / snapshot
        evidence_root = (ROOT_DIR / "data" / "evidence" / "actuals").resolve()
        snapshot_resolved = snapshot.resolve()
        snapshot_resolved.relative_to(evidence_root)
    except (ValueError, OSError):
        return False, "Evidence snapshot must be saved under data/evidence/actuals/."
    if not official_host:
        return False, "Actual outcomes can only be attributed to an HTTPS NSE or BSE source."
    if not snapshot_resolved.is_file() or snapshot_resolved.stat().st_size == 0:
        return False, "A non-empty saved exchange snapshot is required."
    manifest_path = snapshot_resolved.with_suffix(".json")
    manifest: Optional[Dict[str, Any]] = None
    try:
        if manifest_path.exists() and manifest_path != snapshot_resolved:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        else:
            import re as _re
            from opi.actuals import latest_manifest

            base_stem = _re.sub(r"\.[0-9a-f]{16}$", "", snapshot_resolved.stem)
            manifest = latest_manifest(snapshot_resolved.parent, base_stem)
        if not isinstance(manifest, dict):
            return False, "A readable evidence manifest for the exchange snapshot is required."
        snapshot_hash = hashlib.sha256(snapshot_resolved.read_bytes()).hexdigest()
    except (OSError, json.JSONDecodeError):
        return False, "A readable evidence manifest for the exchange snapshot is required."
    rel_snapshot = snapshot_resolved.relative_to(ROOT_DIR).as_posix()
    snapshot_matches = (
        manifest.get("snapshot_path") == rel_snapshot
        or manifest.get("snapshot_file") == rel_snapshot
        or (manifest.get("snapshot_path") is None and manifest.get("snapshot_file") == snapshot_resolved.name)
    )
    if (
        manifest.get("verification_status") not in (
            "VERIFIED_IN_SNAPSHOT",
            "VERIFIED_TIER2_CROSS_CHECKED",
            "VERIFIED_TIER2B_DUAL_SOURCE",
            "VERIFIED_TIER2B_CROSS_CHECKED",
            "VERIFIED_TIER2_ARBITRATED",
        )
        or not snapshot_matches
        or manifest.get("snapshot_sha256") != snapshot_hash
        or manifest.get("final_url") != source_url
    ):
        return False, "Evidence manifest, snapshot hash, and official source URL do not match."
        
    df = pd.read_csv(target_log, dtype={"notes": object})
    if "notes" in df.columns:
        df["notes"] = df["notes"].astype(object)
    mask = (df["company"] == company) & (df["listing_date"] == listing_date) & (df["status"] == "FORWARD")
    
    if mask.sum() == 0:
        return False, f"No active FORWARD row found for {company} ({listing_date})"

    try:
        listing_day = datetime.strptime(listing_date[:10], "%Y-%m-%d").date()
    except ValueError:
        return False, "Listing date must use YYYY-MM-DD."
    if listing_day > datetime.now(IST).date():
        return False, f"{company} has not reached its listing date ({listing_day})."
    if df.loc[mask, "actual_gain_pct"].notna().any():
        return False, f"An actual outcome is already recorded for {company} ({listing_date}); no overwrite was made."
        
    if actual_listing_price is not None and issue_price is not None and issue_price > 0:
        actual_gain = float(
            ((Decimal(str(actual_listing_price)) - Decimal(str(issue_price))) / Decimal(str(issue_price)) * Decimal("100")).quantize(Decimal("0.01"))
        )
    else:
        return False, "Must provide actual_listing_price and a positive issue_price."
    try:
        manifest_matches_outcome = (
            manifest.get("company") == company
            and manifest.get("listing_date") == listing_day.isoformat()
            and abs(float(manifest.get("official_opening_price")) - float(actual_listing_price)) <= 1e-4
            and abs(float(manifest.get("issue_price_in_prediction")) - float(issue_price)) <= 1e-4
            and abs(float(manifest.get("computed_listing_gain_pct")) - actual_gain) <= 1e-4
        )
    except (TypeError, ValueError):
        manifest_matches_outcome = False
    if not manifest_matches_outcome:
        return False, "Evidence manifest does not match the company, prices, date, or computed gain."

    df.loc[mask, "actual_gain_pct"] = actual_gain
    
    old_notes = str(df.loc[mask, "notes"].iloc[0]) if pd.notna(df.loc[mask, "notes"].iloc[0]) else ""
    evidence_note = (
        f"Actual opening price verified via {source_url}; "
        f"outcome_source={outcome_source}; "
        f"snapshot={Path(source_snapshot_path).as_posix()}"
    )
    df.loc[mask, "notes"] = f"{old_notes} | {evidence_note}".strip(" |")
    
    tmp_target = target_log.with_suffix(".tmp")
    df.to_csv(tmp_target, index=False)
    os.replace(tmp_target, target_log)
    return True, f"Updated {company} actual gain to {actual_gain}%"

