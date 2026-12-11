"""Automated monthly cloud retraining, shadow registration, and prospective promotion engine (D-107, D-108).

Authoritative module for Workstreams E and F:
1. Retrains monthly candidate model on all verified rows except data/ipo_holdout_test.csv.
2. Names model vMAJOR.MINOR.0-<yyyymm>-<build-id> and registers it as 'shadow' in model/registry.json.
3. Evaluates shadow models on paired prospective forward predictions using pre-registered rules.
4. Logs promotion evaluations and decisions to model/promotions_log.csv.
5. On PROMOTE, elevates candidate to active_champion and retires prior champion.
"""

import argparse
import contextlib
import csv
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone, timedelta, date
from pathlib import Path
from typing import Dict, Any, List, Mapping, Optional, Set, Tuple

import joblib
import numpy as np
import pandas as pd
from opi.discover import normalize_company_name
from opi.evaluation_policy import COHORT_SIZE, CohortIncomplete, require_verified_cohort
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import mean_absolute_error, brier_score_loss

ROOT_DIR = Path(__file__).resolve().parents[1]
model_dir = str(ROOT_DIR / "model")
if model_dir not in sys.path:
    sys.path.insert(0, model_dir)

from model.train import prep, PlattCalibrator, FEATURES, CAT, NUM
from opi.score import ModelIntegrityError, verified_joblib_load, verify_model_artifact

IST = timezone(timedelta(hours=5, minutes=30))
REGISTRY_PATH = ROOT_DIR / "model" / "registry.json"
CHALLENGERS_DIR = ROOT_DIR / "model" / "challengers"
PROMOTIONS_LOG_PATH = ROOT_DIR / "model" / "promotions_log.csv"
MODEL_VERSIONS_PATH = ROOT_DIR / "predictions" / "model_versions.csv"
PREDICTION_LOG_PATH = ROOT_DIR / "predictions" / "prediction_log.csv"
MASTER_PATH = ROOT_DIR / "data" / "ipo_master.csv"
HOLDOUT_PATH = ROOT_DIR / "data" / "ipo_holdout_test.csv"

PROMOTIONS_LOG_COLUMNS = [
    "decided_at",
    "candidate",
    "champion",
    "n_pairs",
    "mae_candidate",
    "mae_champion",
    "delta",
    "ci_low",
    "ci_high",
    "decision",
    "reason",
]

# docs/retraining_policy.md Section 3.3 and Section 4: Conformal coverage floor at 80% confidence
POLICY_CONFORMAL_CALIBRATION_FLOOR: float = 0.75
POLICY_CONFORMAL_COVERAGE_FLOOR: float = POLICY_CONFORMAL_CALIBRATION_FLOOR


def paired_bootstrap_diff(
    y_true: np.ndarray,
    pred_cand: np.ndarray,
    pred_champ: np.ndarray,
    n_resamples: int = 2000,
    seed: int = 42,
) -> Tuple[float, float]:
    """Compute 95% paired bootstrap interval for MAE(Candidate) - MAE(Champion)."""
    rng = np.random.RandomState(seed)
    n = len(y_true)
    err_cand = np.abs(pred_cand - y_true)
    err_champ = np.abs(pred_champ - y_true)
    diffs = []
    for _ in range(n_resamples):
        idx = rng.randint(0, n, size=n)
        diffs.append(err_cand[idx].mean() - err_champ[idx].mean())
    return float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5))


def ece_eqfreq(p: np.ndarray, y: np.ndarray, k: int = 10) -> float:
    """Compute Equal-Frequency Expected Calibration Error with k bins."""
    p_arr = np.asarray(p, dtype=float)
    y_arr = np.asarray(y, dtype=float)
    if len(p_arr) == 0:
        return 0.0
    k_adj = min(k, max(1, len(p_arr) // 2))
    if k_adj <= 1:
        return float(abs(p_arr.mean() - y_arr.mean()))
    o = np.argsort(p_arr)
    chunks = np.array_split(o, k_adj)
    t = 0.0
    for c in chunks:
        if len(c) > 0:
            t += (len(c) / len(p_arr)) * abs(p_arr[c].mean() - y_arr[c].mean())
    return float(t)


def check_artifact_git_ignored(
    artifact_path: Path | str,
    repo_root: Optional[Path] = None,
) -> bool:
    """Return True if git check-ignore indicates the artifact path is ignored."""
    root = repo_root or ROOT_DIR
    try:
        proc = subprocess.run(
            ["git", "check-ignore", str(artifact_path)],
            cwd=str(root),
            capture_output=True,
            text=True,
            check=False,
        )
        return proc.returncode == 0
    except Exception:
        return False


def get_next_minor_version(registry_data: Dict[str, Any], year_month: Optional[str] = None) -> str:
    """Derive next version name vMAJOR.MINOR.0-<yyyymm> incrementing MINOR (D-107)."""
    ym = year_month or datetime.now(IST).strftime("%Y%m")
    models = registry_data.get("models", {})
    max_minor = 0
    major = 4
    for m_key in models.keys():
        match = re.match(r"v(\d+)\.(\d+)\.", m_key)
        if match:
            maj = int(match.group(1))
            min_val = int(match.group(2))
            major = max(major, maj)
            max_minor = max(max_minor, min_val)
    next_minor = max_minor + 1
    return f"v{major}.{next_minor}.0-{ym}"


def train_monthly_shadow_model(
    master_path: Optional[Path] = None,
    holdout_path: Optional[Path] = None,
    registry_path: Optional[Path] = None,
    challengers_dir: Optional[Path] = None,
    as_of_date: Optional[date] = None,
    dry_run: bool = False,
    policy_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Train new candidate model on all verified master rows excluding holdout (D-107).

    Registers the newly trained model strictly as 'shadow' in model/registry.json.
    Never alters active_champion during retraining. When dry_run=True, trains and
    verifies the artifact in a temporary directory without writing model/challengers/
    or model/registry.json.
    """
    m_path = Path(master_path) if master_path else MASTER_PATH
    h_path = Path(holdout_path) if holdout_path else HOLDOUT_PATH
    r_path = Path(registry_path) if registry_path else REGISTRY_PATH
    c_dir = Path(challengers_dir) if challengers_dir else CHALLENGERS_DIR

    if not m_path.exists():
        raise FileNotFoundError(f"Master dataset not found: {m_path}")
    if not h_path.exists():
        raise FileNotFoundError(f"Holdout dataset not found: {h_path}")

    reserved = require_verified_cohort(policy_root or m_path.parent.parent)
    master_df = pd.read_csv(m_path, parse_dates=["listing_date"]).dropna(subset=["listing_gain_pct"]).reset_index(drop=True)
    holdout_df = pd.read_csv(h_path, parse_dates=["listing_date"])

    # Exclude holdout rows by (normalize_company_name(company), listing_date)
    h_keys = set(zip(holdout_df["company"].astype(str).apply(normalize_company_name), holdout_df["listing_date"].dt.strftime("%Y-%m-%d")))
    h_comps = set(holdout_df["company"].astype(str).apply(normalize_company_name))

    for _, r in master_df.iterrows():
        norm_c = normalize_company_name(r["company"])
        r_date = r["listing_date"].strftime("%Y-%m-%d")
        if norm_c in h_comps and (norm_c, r_date) not in h_keys:
            print(f"[WARN] Holdout company {r['company']} found in master under different date {r_date} vs holdout", file=sys.stderr)

    train_mask = [
        (normalize_company_name(r["company"]), r["listing_date"].strftime("%Y-%m-%d")) not in h_keys
        and (r["listing_date"].date(), normalize_company_name(r["company"])) not in reserved
        for _, r in master_df.iterrows()
    ]
    train_df = master_df[train_mask].copy().sort_values("listing_date").reset_index(drop=True)

    if len(train_df) < 50:
        raise ValueError(f"Insufficient training rows ({len(train_df)}) after excluding holdout.")

    # C-9: Chronological partition into model fitting (80%) and held-out calibration (20%)
    split_idx = int(len(train_df) * 0.8)
    train_fit = train_df.iloc[:split_idx].copy().reset_index(drop=True)
    cal_df = train_df.iloc[split_idx:].copy().reset_index(drop=True)

    # Prepare features on train_fit
    Xtr, levels = prep(train_fit)
    ytr_r = train_fit["listing_gain_pct"].astype(float)
    ytr_c = (ytr_r > 10.0).astype(int)
    cat_idx = [list(Xtr.columns).index(c) for c in CAT]

    # Fit Regressor using unchanged model/train.py hyper-parameters on train_fit
    reg = HistGradientBoostingRegressor(
        loss="absolute_error",
        max_depth=4,
        learning_rate=0.03,
        max_iter=350,
        min_samples_leaf=15,
        l2_regularization=0.1,
        categorical_features=cat_idx,
        random_state=42,
    ).fit(Xtr, ytr_r)

    # Fit Classifier on train_fit
    clf = HistGradientBoostingClassifier(
        max_depth=4,
        learning_rate=0.03,
        max_iter=300,
        min_samples_leaf=15,
        l2_regularization=0.5,
        categorical_features=cat_idx,
        random_state=42,
    ).fit(Xtr, ytr_c)

    # Prepare held-out calibration split
    Xcal, _ = prep(cal_df, cat_levels=levels)
    ycal_r = cal_df["listing_gain_pct"].astype(float)
    ycal_c = (ycal_r > 10.0).astype(int)

    # Fit PlattCalibrator strictly on held-out calibration split
    raw_cal_probs = clf.predict_proba(Xcal)[:, 1]
    raw_cal_clipped = np.clip(raw_cal_probs, 1e-8, 1 - 1e-8)
    cal_logits = np.log(raw_cal_clipped / (1 - raw_cal_clipped))
    platt_lr = LogisticRegression(random_state=42, C=1e10, solver="lbfgs", max_iter=1000)
    platt_lr.fit(cal_logits.reshape(-1, 1), ycal_c)
    cal_clf = PlattCalibrator(clf, platt_lr)

    # Conformal half width (80% empirical residual quantile on held-out calibration split)
    cal_residuals = np.abs(reg.predict(Xcal) - ycal_r)
    half_width_80 = round(float(np.quantile(cal_residuals, 0.80)), 2)
    cal_coverage = float(np.mean(cal_residuals <= half_width_80))

    # Policy floor coverage check (docs/retraining_policy.md: minimum required at 80% confidence)
    if cal_coverage < POLICY_CONFORMAL_COVERAGE_FLOOR:
        raise ValueError(
            f"Conformal calibration coverage {cal_coverage:.1%} violates policy floor (minimum {POLICY_CONFORMAL_COVERAGE_FLOOR:.0%} required at 80% confidence)."
        )

    # Load registry
    if r_path.exists():
        with open(r_path, "r", encoding="utf-8") as f:
            registry = json.load(f)
    else:
        registry = {"active_champion": "v4.0.0-champion", "models": {}}

    now_ist = datetime.now(IST)
    ym = as_of_date.strftime("%Y%m") if as_of_date else now_ist.strftime("%Y%m")
    build_id = uuid.uuid4().hex
    version_name = f"{get_next_minor_version(registry, year_month=ym)}-{build_id}"
    if version_name in registry.get("models", {}):
        raise ValueError(f"Refusing to overwrite existing model identity {version_name}")
    from opi.model_identity import new_model_identity
    identity = new_model_identity(version_name, datetime.now(timezone.utc), build_id)

    artifact_filename = f"{version_name}.joblib"
    artifact_rel_path = f"model/challengers/{artifact_filename}"

    date_min = train_df["listing_date"].min().strftime("%Y-%m-%d")
    date_max = train_df["listing_date"].max().strftime("%Y-%m-%d")
    training_window = f"{date_min} to {date_max}"

    artifact_dict = {
        "reg": reg,
        "clf": clf,
        "cal_clf": cal_clf,
        "levels": levels,
        "features": list(Xtr.columns),
        "base_features": FEATURES,
        "cat_idx": cat_idx,
        "train_rows": len(train_df),
        "train_fit_rows": len(train_fit),
        "cal_rows": len(cal_df),
        "training_window": training_window,
        "conformal_half_width_80": half_width_80,
        "conformal_cal_coverage": round(cal_coverage, 4),
        "created_at": now_ist.isoformat(),
        **identity,
    }

    with (tempfile.TemporaryDirectory() if dry_run else contextlib.nullcontext(c_dir)) as target_dir_raw:
        target_dir = Path(target_dir_raw)
        if not dry_run:
            target_dir.mkdir(parents=True, exist_ok=True)
        artifact_full_path = target_dir / artifact_filename

        # Never replace an existing binary, even if a random identifier collides.
        if artifact_full_path.exists():
            raise ValueError(f"Refusing to overwrite existing artifact {artifact_full_path}")
        joblib.dump(artifact_dict, artifact_full_path)

        # Verify artifact exists on disk before proceeding
        if not artifact_full_path.exists() or not artifact_full_path.is_file():
            raise RuntimeError(
                f"Cannot register shadow model {version_name}: artifact file {artifact_full_path} is missing"
            )

        # Calculate SHA256
        with open(artifact_full_path, "rb") as f:
            sha256_hash = hashlib.sha256(f.read()).hexdigest()

        # Verify artifact loads cleanly
        try:
            loaded = verified_joblib_load(artifact_full_path, sha256_hash, label=version_name)
            assert "reg" in loaded and "clf" in loaded and "cal_clf" in loaded, "Corrupt model artifact dictionary"
        except Exception as e:
            if artifact_full_path.exists():
                artifact_full_path.unlink()
            raise RuntimeError(f"Artifact loading verification failed for {version_name}: {e}")

        # Verify artifact exists on disk before registration
        if not artifact_full_path.exists() or not artifact_full_path.is_file():
            raise RuntimeError(
                f"Cannot register shadow model {version_name}: artifact file {artifact_full_path} is missing"
            )

        # Verify artifact is not git-ignored
        git_root = ROOT_DIR
        try:
            curr = (c_dir / artifact_filename).resolve() if dry_run else artifact_full_path.resolve()
            for parent in [curr.parent] + list(curr.parents):
                if (parent / ".git").exists():
                    git_root = parent
                    break
        except Exception:
            pass

        paths_to_check = [artifact_rel_path]
        if not dry_run:
            try:
                if artifact_full_path.is_relative_to(git_root):
                    paths_to_check.append(str(artifact_full_path.relative_to(git_root)))
            except (ValueError, AttributeError):
                pass

        for p in paths_to_check:
            if check_artifact_git_ignored(p, repo_root=git_root):
                if artifact_full_path.exists():
                    artifact_full_path.unlink()
                raise RuntimeError(
                    f"Cannot register shadow model {version_name}: artifact {p} is git-ignored"
                )

        if git_root != ROOT_DIR and check_artifact_git_ignored(artifact_rel_path, repo_root=ROOT_DIR):
            if artifact_full_path.exists():
                artifact_full_path.unlink()
            raise RuntimeError(
                f"Cannot register shadow model {version_name}: artifact {artifact_rel_path} is git-ignored"
            )

    current_champion = registry.get("active_champion", "v4.0.0-champion")

    if not dry_run:
        # Register as SHADOW in registry (never change active_champion here)
        if "models" not in registry:
            registry["models"] = {}

        registry["models"][version_name] = {
            **identity,
            "artifact_path": artifact_rel_path,
            "training_window": training_window,
            "train_rows": len(train_df),
            "created_at": now_ist.isoformat(),
            "champion": False,
            "role": "shadow",
            "sha256": sha256_hash,
            "conformal_half_width_80": half_width_80,
            "description": f"Retrained HistGradientBoosting shadow model on {len(train_df)} master rows ({training_window})",
        }
        # Ensure active champion remains untouched
        registry["active_champion"] = current_champion

        with open(r_path, "w", encoding="utf-8") as f:
            json.dump(registry, f, indent=2)

    return {
        **identity,
        "artifact_path": artifact_rel_path,
        "sha256": sha256_hash,
        "train_rows": len(train_df),
        "training_window": training_window,
        "conformal_half_width_80": half_width_80,
        "conformal_cal_coverage": round(cal_coverage, 4),
        "active_champion": current_champion,
        "dry_run": dry_run,
    }


_TRAINING_WINDOW_RE = re.compile(r"^\s*(\d{4}-\d{2}-\d{2})\s+to\s+(\d{4}-\d{2}-\d{2})\s*$")


def _parse_iso_date(val: Any, *, convert_tz_to_ist: bool = False) -> Optional[date]:
    """Parse a date or timestamp value into a calendar date, returning None if missing or invalid."""
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, datetime):
        dt = val.astimezone(IST) if (convert_tz_to_ist and val.tzinfo is not None) else val
        return dt.date()
    if isinstance(val, date):
        return val
    if isinstance(val, (int, float)):
        return None
    try:
        if pd.isna(val):
            return None
    except (TypeError, ValueError):
        pass
    s = str(val).strip()
    if not s or s.lower() in {"nan", "nat", "none", "null"}:
        return None
    if re.fullmatch(r"\d+(?:[-/]\d+)?", s):
        return None
    try:
        dt = datetime.fromisoformat(s)
        if convert_tz_to_ist and dt.tzinfo is not None:
            dt = dt.astimezone(IST)
        return dt.date()
    except ValueError:
        pass
    ts = pd.to_datetime(s, errors="coerce")
    if pd.isna(ts):
        return None
    if isinstance(ts, pd.Timestamp):
        if convert_tz_to_ist and ts.tzinfo is not None:
            ts = ts.tz_convert(IST)
        return ts.date()
    return None


def _parse_training_window_end(window_str: Any) -> Optional[date]:
    """Parse and validate a registry training_window 'YYYY-MM-DD to YYYY-MM-DD' end date."""
    if not isinstance(window_str, str):
        return None
    match = _TRAINING_WINDOW_RE.match(window_str)
    if not match:
        return None
    try:
        start_d = date.fromisoformat(match.group(1))
        end_d = date.fromisoformat(match.group(2))
    except ValueError:
        return None
    if end_d < start_d:
        return None
    return end_d


def _parse_positive_float(val: Any) -> Optional[float]:
    """Parse a finite strictly positive float, returning None if missing or invalid."""
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, str):
        s = val.strip()
        if not s or s.lower() in {"nan", "inf", "-inf", "+inf", "none", "null", "not computed"}:
            return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num) or num <= 0.0:
        return None
    return num


def _clean_company_name(val: Any) -> Optional[str]:
    """Return stripped company name or None when missing/null-like."""
    if val is None or isinstance(val, bool):
        return None
    try:
        if pd.isna(val):
            return None
    except (TypeError, ValueError):
        pass
    s = str(val).strip()
    if not s or s.lower() in {"nan", "none", "null"}:
        return None
    return s


def _resolve_artifact_path(meta: Any) -> Optional[Path]:
    """Resolve a registry artifact_path relative to ROOT_DIR."""
    if not isinstance(meta, dict):
        return None
    rel = meta.get("artifact_path")
    if not isinstance(rel, str) or not rel.strip():
        return None
    cand = Path(rel)
    return cand if cand.is_absolute() else (ROOT_DIR / cand)


def evaluate_shadow_promotions(
    registry_path: Optional[Path] = None,
    model_versions_path: Optional[Path] = None,
    prediction_log_path: Optional[Path] = None,
    promotions_log_path: Optional[Path] = None,
    holdout_path: Optional[Path] = None,
    current_date: Optional[date] = None,
    execute: bool = False,
) -> List[Dict[str, Any]]:
    """Evaluate registered shadow models for promotion against Section 6 (7) rules (D-108).

    Rules:
    - At least 30 verified independent IPOs scored by both models prior to listing.
    - Neither model trained on the evaluated rows.
    - Not evaluated on holdout rows.
    - Point estimate Delta(MAE) < 0 (candidate strictly lower error).
    - 95% paired bootstrap CI upper bound <= +0.5 percentage points (2000 resamples, seed 42).
    - Candidate Brier score not worse than champion by > 0.005.
    - No promotion within 60 days of prior promotion.
    """
    r_path = Path(registry_path) if registry_path else REGISTRY_PATH
    mv_path = Path(model_versions_path) if model_versions_path else MODEL_VERSIONS_PATH
    pl_path = Path(prediction_log_path) if prediction_log_path else PREDICTION_LOG_PATH
    promo_path = Path(promotions_log_path) if promotions_log_path else PROMOTIONS_LOG_PATH
    h_path = Path(holdout_path) if holdout_path else HOLDOUT_PATH

    if not h_path.exists() or not h_path.is_file():
        raise FileNotFoundError(f"Holdout dataset not found: {h_path}")

    now_ist = datetime.now(IST)
    decided_at = now_ist.isoformat()
    today = current_date or now_ist.date()

    if not r_path.exists() or not mv_path.exists() or not pl_path.exists():
        return []

    verified = require_verified_cohort(pl_path.parent.parent, today, prediction_log=pl_path)

    with open(r_path, "r", encoding="utf-8") as f:
        registry = json.load(f)

    champ_version = registry.get("active_champion", "v4.0.0-champion")
    models = registry.get("models", {})

    mv_df = pd.read_csv(mv_path)
    pl_df = pd.read_csv(pl_path)

    # Filter prediction log for listed forward rows with actual outcome
    actuals_df = pl_df[
        (pl_df["status"] == "FORWARD") &
        (pl_df["actual_gain_pct"].notna()) &
        (pl_df["actual_gain_pct"].astype(str).str.strip() != "")
    ].copy()

    # H-20: Apply outcome corrections (e.g. Paras Healthcare 3.90% actual)
    actual_map: Dict[Tuple[str, date], float] = {}
    for _, a_row in actuals_df.iterrows():
        co_k = _clean_company_name(a_row.get("company"))
        ld_k = _parse_iso_date(a_row.get("listing_date"))
        if co_k is None or ld_k is None:
            continue
        verified_key = (ld_k, normalize_company_name(co_k))
        if verified_key in verified:
            actual_map[(co_k, ld_k)] = verified[verified_key]

    # Holdout keys to exclude (fail closed above if missing; normalized dates)
    h_df = pd.read_csv(h_path)
    h_keys: Set[Tuple[str, date]] = set()
    for _, h_row in h_df.iterrows():
        co_h = _clean_company_name(h_row.get("company"))
        ld_h = _parse_iso_date(h_row.get("listing_date"))
        if co_h is not None and ld_h is not None:
            norm_co_h = normalize_company_name(co_h)
            if norm_co_h:
                h_keys.add((norm_co_h, ld_h))

    # Check 60-day cooldown from promotions log
    last_promo_date: Optional[date] = None
    if promo_path.exists():
        try:
            p_df = pd.read_csv(promo_path)
            promoted_rows = p_df[p_df["decision"] == "PROMOTE"]
            promo_dates = [
                d for d in (
                    _parse_iso_date(v, convert_tz_to_ist=True)
                    for v in promoted_rows["decided_at"]
                )
                if d is not None
            ]
            if promo_dates:
                last_promo_date = max(promo_dates)
        except Exception:
            pass

    decisions: List[Dict[str, Any]] = []

    for mod_name, mod_meta in list(models.items()):
        if mod_name == champ_version:
            continue
        if (
            str(mod_meta.get("role", "")).strip().lower() == "retired"
            or str(mod_meta.get("status", "")).strip().lower() == "retired"
        ):
            continue
        role = mod_meta.get("role") or ("champion" if mod_meta.get("champion") else "shadow")
        if role != "shadow":
            continue

        champ_at_eval_start = champ_version

        # Fail-closed SHA-256 verification of BOTH champion and candidate before evaluation/load
        integrity_failure_reason: Optional[str] = None
        champ_meta = models.get(champ_at_eval_start)
        if not isinstance(champ_meta, dict):
            integrity_failure_reason = (
                f"Model integrity / SHA256 verification failed for champion '{champ_at_eval_start}': "
                "missing registry entry"
            )
        else:
            try:
                verify_model_artifact(
                    _resolve_artifact_path(champ_meta),  # type: ignore[arg-type]
                    champ_meta.get("sha256"),
                    label=champ_at_eval_start,
                )
            except ModelIntegrityError as exc:
                integrity_failure_reason = (
                    f"Model integrity / SHA256 verification failed for champion '{champ_at_eval_start}': {exc}"
                )

        if integrity_failure_reason is None:
            try:
                verify_model_artifact(
                    _resolve_artifact_path(mod_meta),  # type: ignore[arg-type]
                    mod_meta.get("sha256"),
                    label=mod_name,
                )
            except ModelIntegrityError as exc:
                integrity_failure_reason = (
                    f"Model integrity / SHA256 verification failed for candidate '{mod_name}': {exc}"
                )

        if integrity_failure_reason is not None:
            dec = {
                "decided_at": decided_at,
                "candidate": mod_name,
                "champion": champ_at_eval_start,
                "n_pairs": 0,
                "mae_candidate": "",
                "mae_champion": "",
                "delta": "",
                "ci_low": "",
                "ci_high": "",
                "decision": "KEEP",
                "reason": integrity_failure_reason,
            }
            decisions.append(dec)
            continue

        # D-140 fail-closed training window parsing for BOTH champion and candidate
        champ_t_end = _parse_training_window_end(champ_meta.get("training_window"))
        cand_t_end = _parse_training_window_end(mod_meta.get("training_window"))
        if champ_t_end is None or cand_t_end is None:
            dec = {
                "decided_at": decided_at,
                "candidate": mod_name,
                "champion": champ_at_eval_start,
                "n_pairs": 0,
                "mae_candidate": "",
                "mae_champion": "",
                "delta": "",
                "ci_low": "",
                "ci_high": "",
                "decision": "NOT_ENOUGH_PAIRS",
                "reason": (
                    "Missing or unparseable training_window on champion or candidate "
                    "(0 prospective paired predictions available, threshold >= 30)"
                ),
            }
            decisions.append(dec)
            continue

        cutoff_end = max(champ_t_end, cand_t_end)

        cand_df = mv_df[mv_df["model_version"] == mod_name]
        champ_df = mv_df[mv_df["model_version"] == champ_at_eval_start]

        # Pre-index valid pre-listing, post-cutoff champion predictions
        champ_by_key: Dict[Tuple[str, date], Tuple[float, float]] = {}
        for _, ch_row in champ_df.iterrows():
            ch_co = _clean_company_name(ch_row.get("company"))
            ch_ld = _parse_iso_date(ch_row.get("listing_date"))
            ch_sa = _parse_iso_date(ch_row.get("scored_at"), convert_tz_to_ist=True)
            if ch_co is None or ch_ld is None or ch_sa is None:
                continue
            if ch_ld <= ch_sa or ch_ld <= cutoff_end:
                continue
            try:
                p_ch = float(ch_row["pred_gain_pct"])
                prob_ch = float(ch_row["pred_prob_gt10"])
            except (TypeError, ValueError):
                continue
            if not (math.isfinite(p_ch) and math.isfinite(prob_ch)):
                continue
            champ_by_key.setdefault((ch_co, ch_ld), (p_ch, prob_ch))

        # Find paired predictions scored strictly before listing date and strictly past max cutoff
        paired_records = []
        seen_pairs: Set[Tuple[str, date]] = set()
        for _, c_row in cand_df.iterrows():
            co = _clean_company_name(c_row.get("company"))
            ld_date = _parse_iso_date(c_row.get("listing_date"))
            sa_date = _parse_iso_date(c_row.get("scored_at"), convert_tz_to_ist=True)
            if co is None or ld_date is None or sa_date is None:
                continue

            # Prospective requirement: scored strictly before listing date
            if ld_date <= sa_date:
                continue
            # Invariant: neither champion nor candidate trained on this row
            if ld_date <= cutoff_end:
                continue
            # Must have actual outcome
            if (co, ld_date) not in actual_map:
                continue
            # Exclude holdout
            norm_co = normalize_company_name(co)
            if (norm_co, ld_date) in h_keys:
                continue
            # Deduplicate candidate rows per company + listing_date
            pair_key = (norm_co, ld_date)
            if pair_key in seen_pairs:
                continue

            # Must also have valid pre-listing champion prediction
            champ_preds = champ_by_key.get((co, ld_date))
            if champ_preds is None:
                continue
            p_champ, prob_champ = champ_preds

            try:
                p_cand = float(c_row["pred_gain_pct"])
                prob_cand = float(c_row["pred_prob_gt10"])
            except (TypeError, ValueError):
                continue
            if not (math.isfinite(p_cand) and math.isfinite(prob_cand)):
                continue

            y_val = actual_map[(co, ld_date)]
            seen_pairs.add(pair_key)
            paired_records.append({
                "company": co,
                "listing_date": ld_date.isoformat(),
                "actual": y_val,
                "pred_cand": p_cand,
                "pred_champ": p_champ,
                "prob_cand": prob_cand,
                "prob_champ": prob_champ,
            })

        n_pairs = len(paired_records)

        if n_pairs < COHORT_SIZE:
            dec = {
                "decided_at": decided_at,
                "candidate": mod_name,
                "champion": champ_at_eval_start,
                "n_pairs": n_pairs,
                "mae_candidate": "",
                "mae_champion": "",
                "delta": "",
                "ci_low": "",
                "ci_high": "",
                "decision": "NOT_ENOUGH_PAIRS",
                "reason": f"Only {n_pairs} prospective paired predictions available (threshold >= 30)",
            }
            decisions.append(dec)
            continue

        # Evaluate metrics on paired cohort
        y_true = np.array([r["actual"] for r in paired_records])
        pred_cand = np.array([r["pred_cand"] for r in paired_records])
        pred_champ = np.array([r["pred_champ"] for r in paired_records])
        prob_cand = np.array([r["prob_cand"] for r in paired_records])
        prob_champ = np.array([r["prob_champ"] for r in paired_records])
        y_binary = (y_true > 10.0).astype(int)

        mae_cand = mean_absolute_error(y_true, pred_cand)
        mae_champ = mean_absolute_error(y_true, pred_champ)
        delta = mae_cand - mae_champ
        ci_low, ci_high = paired_bootstrap_diff(y_true, pred_cand, pred_champ, n_resamples=2000, seed=42)

        brier_cand = brier_score_loss(y_binary, prob_cand)
        brier_champ = brier_score_loss(y_binary, prob_champ)
        brier_delta = brier_cand - brier_champ

        # H-20: ECE delta check
        ece_cand = ece_eqfreq(prob_cand, y_binary, k=10)
        ece_champ = ece_eqfreq(prob_champ, y_binary, k=10)
        ece_delta = ece_cand - ece_champ

        # D-140 / H-20: Conformal coverage check on paired cohort using candidate's own half-width (fail closed)
        raw_half_w = mod_meta.get("conformal_half_width_80")
        half_w = _parse_positive_float(raw_half_w)
        cov_cand: Optional[float] = None
        if half_w is None:
            coverage_ok = False
        else:
            cov_cand = float(np.mean(np.abs(y_true - pred_cand) <= half_w))
            coverage_ok = cov_cand >= POLICY_CONFORMAL_COVERAGE_FLOOR

        cooldown_ok = True
        cooldown_reason = ""
        if last_promo_date is not None:
            days_since_promo = (today - last_promo_date).days
            if days_since_promo < 60:
                cooldown_ok = False
                cooldown_reason = f"Cooldown in effect ({days_since_promo} days < 60 days required)"

        passes_all = (
            delta < 0.0 and
            ci_high <= 0.5 and
            brier_delta <= 0.005 and
            ece_delta <= 0.01 and
            coverage_ok and
            cooldown_ok
        )

        if passes_all:
            if not execute:
                decision = "KEEP"
                reason = "Promotion criteria satisfied on prospective paired cohort, but --execute flag not provided (dry-run)."
            else:
                decision = "PROMOTE"
                reason = "All promotion criteria satisfied on prospective paired cohort."
                # Elevate candidate to active_champion in registry
                registry["models"][champ_at_eval_start]["champion"] = False
                registry["models"][champ_at_eval_start]["role"] = "retired"
                registry["models"][champ_at_eval_start]["retired_at"] = decided_at

                registry["models"][mod_name]["champion"] = True
                registry["models"][mod_name]["role"] = "champion"
                registry["active_champion"] = mod_name

                with open(r_path, "w", encoding="utf-8") as f:
                    json.dump(registry, f, indent=2)

                # H-20: Update last_promo_date and champ_version inside loop for subsequent candidates
                last_promo_date = today
                champ_version = mod_name
        else:
            decision = "KEEP"
            reasons = []
            if delta >= 0:
                reasons.append(f"Delta MAE {delta:+.2f} pp not < 0")
            if ci_high > 0.5:
                reasons.append(f"Bootstrap 95% CI upper bound {ci_high:+.2f} pp > +0.5 pp")
            if brier_delta > 0.005:
                reasons.append(f"Brier score delta {brier_delta:+.4f} > +0.005")
            if ece_delta > 0.01:
                reasons.append(f"ECE delta {ece_delta:+.4f} > +0.01")
            if not coverage_ok:
                if cov_cand is None:
                    reasons.append(
                        f"Missing or invalid candidate conformal_half_width_80 ({raw_half_w!r}); conformal coverage check failed closed"
                    )
                else:
                    reasons.append(f"Conformal coverage {cov_cand:.1%} < {POLICY_CONFORMAL_COVERAGE_FLOOR:.0%} policy floor")
            if not cooldown_ok:
                reasons.append(cooldown_reason)
            reason = "; ".join(reasons)

        dec = {
            "decided_at": decided_at,
            "candidate": mod_name,
            "champion": champ_at_eval_start,
            "n_pairs": n_pairs,
            "mae_candidate": round(float(mae_cand), 4),
            "mae_champion": round(float(mae_champ), 4),
            "delta": round(float(delta), 4),
            "ci_low": round(float(ci_low), 4),
            "ci_high": round(float(ci_high), 4),
            "decision": decision,
            "reason": reason,
        }
        decisions.append(dec)

    # Log decisions to promotions_log.csv only when execute=True and no integrity failure occurred
    if execute and decisions:
        has_sha_mismatch = any(
            "SHA256" in d.get("reason", "") or "integrity" in d.get("reason", "").lower()
            for d in decisions
        )
        if not has_sha_mismatch:
            promo_path.parent.mkdir(parents=True, exist_ok=True)
            file_exists = promo_path.exists() and promo_path.stat().st_size > 0
            with open(promo_path, "a", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                if not file_exists:
                    writer.writerow(PROMOTIONS_LOG_COLUMNS)
                for d in decisions:
                    writer.writerow([d[c] for c in PROMOTIONS_LOG_COLUMNS])

    return decisions


def validate_execute_environment(env: Optional[Mapping[str, str]] = None) -> None:
    """Enforce D-156 execution gate: block schedule runs and require OPI_PROMOTION_APPROVED=1."""
    environ = os.environ if env is None else env
    event_name = str(environ.get("GITHUB_EVENT_NAME") or "").strip().lower()
    if event_name == "schedule":
        raise RuntimeError(
            "Refusing --execute under GITHUB_EVENT_NAME=schedule: "
            "scheduled workflows are strictly read-only."
        )
    if str(environ.get("OPI_PROMOTION_APPROVED") or "") != "1":
        raise RuntimeError(
            "Refusing --execute without OPI_PROMOTION_APPROVED=1: "
            "model retraining/promotion requires manual workflow_dispatch approval under environment 'model-promotion'."
        )


def run_monthly_retrain_cli(argv: Optional[List[str]] = None) -> int:
    """CLI entrypoint for .github/workflows/monthly_retrain.yml."""
    parser = argparse.ArgumentParser(description="Monthly Retraining and Promotion Runner")
    parser.add_argument("--execute", action="store_true", help="Execute retraining and promotion evaluation")
    args = parser.parse_args(argv)

    if args.execute:
        validate_execute_environment()
    try:
        require_verified_cohort()
    except CohortIncomplete as exc:
        if args.execute:
            raise
        print(exc)
        return 0

    if not args.execute:
        print("=" * 78)
        print("  OPI AUTOMATED MONTHLY RETRAINING & PROMOTION RUNNER (DRY RUN)")
        print("=" * 78)
        print("Dry run: --execute flag not provided. Running read-only shadow training & promotion audit...")

        res = train_monthly_shadow_model(dry_run=True)
        print(f"  Candidate Version (preview): {res['model_version']}")
        print(f"  SHA-256 Digest (ephemeral) : {res['sha256']}")
        print(f"  Training Window            : {res['training_window']} ({res['train_rows']} rows)")
        print(f"  Conformal 80% Half-Width   : {res['conformal_half_width_80']} (cal coverage {res['conformal_cal_coverage']:.1%})")
        print(f"  Active Champion            : {res['active_champion']} (UNMODIFIED)")

        decisions = evaluate_shadow_promotions(execute=False)
        if not decisions:
            print("  No shadow models eligible for prospective evaluation.")
        for d in decisions:
            print(f"  Candidate: {d['candidate']} vs Champion: {d['champion']}")
            print(f"    Pairs: {d['n_pairs']} | Decision: {d['decision']} | Reason: {d['reason']}")

        print("Dry run complete: model/registry.json, model/challengers/, and model/promotions_log.csv were NOT modified.")
        return 0

    print("=" * 78)
    print("  OPI AUTOMATED MONTHLY RETRAINING & PROMOTION RUNNER")
    print("=" * 78)

    # 1. Train monthly shadow model
    print("\n[Step 1] Retraining monthly shadow model on verified data...")
    res = train_monthly_shadow_model()
    print(f"  Trained Model Version : {res['model_version']}")
    print(f"  Artifact Path         : {res['artifact_path']}")
    print(f"  SHA-256 Digest        : {res['sha256']}")
    print(f"  Training Window       : {res['training_window']} ({res['train_rows']} rows)")
    print(f"  Active Champion       : {res['active_champion']} (UNMODIFIED)")

    # 2. Evaluate promotion rules
    print("\n[Step 2] Evaluating promotion criteria for shadow models...")
    decisions = evaluate_shadow_promotions(execute=args.execute)
    if not decisions:
        print("  No shadow models eligible for prospective evaluation.")
    for d in decisions:
        print(f"  Candidate: {d['candidate']} vs Champion: {d['champion']}")
        print(f"    Pairs: {d['n_pairs']} | Decision: {d['decision']} | Reason: {d['reason']}")

    # 3. Update dashboard with new shadow model and count
    print("\n[Step 3] Updating dashboard with new model registry and shadow count...")
    try:
        from opi.report import render_dashboard_html
        render_dashboard_html()
        print("  Dashboard successfully updated.")
    except Exception as e:
        print(f"  Warning: dashboard update encountered: {e}")

    print("\n[Step 4] Monthly retraining execution complete.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(run_monthly_retrain_cli())
    except RuntimeError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)
