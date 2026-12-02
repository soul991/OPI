#!/usr/bin/env python3
"""Champion vs. Challenger Out-of-Sample Evaluation Script (D-140 remediated).

Strictly enforces leak-free governance comparison:
1. Excludes all `data/ipo_holdout_test.csv` rows before training, calibration, or evaluation.
2. Reads the active Champion's `training_window` end date from `model/registry.json` (failing
   closed if missing/unparseable) and evaluates every model strictly past its own last
   training date (`listing_date > max(champ_train_end, chall_train_end)`).
3. Trains in-memory Challenger(s) strictly on pre-evaluation non-holdout partitions (`80/20`
   chronological fit + Platt calibration split) and never writes artifacts to `model/`.
4. Computes Challenger's own 80% empirical conformal half-width from its held-out calibration
   residuals (or reports `"not computed"` when calibration is unavailable), never borrowing
   Champion's conformal half-width.
5. Compares Champion and Challenger on the identical intersected set of eligible rows (`n`),
   failing closed cleanly with `insufficient data (n=...)` below 20 paired samples without
   lowering any policy threshold in `opi/retrain.py` or `docs/retraining_policy.md`.

Usage:
    python scripts/retrain_challenger.py [--data data/ipo_master.csv] [--no-rolling] [--report path.md]
"""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, mean_absolute_error, roc_auc_score

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from model.train import CAT, PlattCalibrator, prep
from opi.discover import normalize_company_name
from opi.retrain import (
    HOLDOUT_PATH,
    MASTER_PATH,
    POLICY_CONFORMAL_COVERAGE_FLOOR,
    REGISTRY_PATH,
    ece_eqfreq,
    paired_bootstrap_diff,
)
from opi.score import ModelIntegrityError, load_champion_model, verified_joblib_load

MIN_EVAL_SAMPLES: int = 20
MIN_TRAIN_ROWS: int = 50
MIN_CAL_ROWS: int = 5
CONFORMAL_COVERAGE_CEILING: float = 0.95
_TRAINING_WINDOW_RE = re.compile(r"^\s*(\d{4}-\d{2}-\d{2})\s+to\s+(\d{4}-\d{2}-\d{2})\s*$")


def _parse_training_window_end(window_str: Any, version_label: str) -> pd.Timestamp:
    """Parse and validate a registry training_window end date; fail closed if invalid."""
    if not isinstance(window_str, str):
        raise ValueError(
            f"Active champion '{version_label}' lacks a valid string training_window: {window_str!r}"
        )
    match = _TRAINING_WINDOW_RE.match(window_str)
    if not match:
        raise ValueError(
            f"Active champion '{version_label}' has unparseable training_window '{window_str}'"
        )
    start_ts = pd.Timestamp(match.group(1))
    end_ts = pd.Timestamp(match.group(2))
    if end_ts < start_ts:
        raise ValueError(
            f"Active champion '{version_label}' training_window end precedes start: '{window_str}'"
        )
    return end_ts


def _load_champion_for_eval(
    registry_path: Path,
) -> Tuple[Dict[str, Any], str, float, pd.Timestamp]:
    """Load verified champion artifact, version, half-width, and cutoff date (fail closed)."""
    resolved = registry_path.resolve()
    if resolved == REGISTRY_PATH.resolve():
        champ_art, champ_version, champ_half_width = load_champion_model()
        cutoff = _resolve_champion_cutoff(resolved, champ_version, champ_art)
        return champ_art, champ_version, champ_half_width, cutoff

    if not resolved.exists():
        raise FileNotFoundError(f"Model registry not found: {resolved}")
    reg = json.loads(resolved.read_text(encoding="utf-8"))
    champ_key = reg.get("active_champion")
    if not isinstance(champ_key, str) or not champ_key.strip():
        raise ModelIntegrityError("Model registry missing valid 'active_champion'")
    models = reg.get("models")
    if not isinstance(models, dict) or champ_key not in models or not isinstance(models[champ_key], dict):
        raise ModelIntegrityError(f"Active champion '{champ_key}' missing from registry['models']")

    champ_meta = models[champ_key]
    if (
        str(champ_meta.get("role", "")).strip().lower() == "retired"
        or str(champ_meta.get("status", "")).strip().lower() == "retired"
    ):
        raise ModelIntegrityError(f"Refusing to load retired model '{champ_key}' as active champion")

    artifact_rel = champ_meta.get("artifact_path")
    if not isinstance(artifact_rel, str) or not artifact_rel.strip():
        raise ModelIntegrityError(f"Champion '{champ_key}' missing 'artifact_path'")
    cand_path = Path(artifact_rel)
    full_path = cand_path if cand_path.is_absolute() else (ROOT_DIR / cand_path)
    champ_art = verified_joblib_load(full_path, champ_meta.get("sha256"), label=champ_key)
    champ_version = str(champ_meta.get("model_version") or champ_key)
    champ_half_width = float(champ_meta.get("conformal_half_width_80", 23.13))
    cutoff = _resolve_champion_cutoff(resolved, champ_version, champ_art)
    return champ_art, champ_version, champ_half_width, cutoff


def _resolve_champion_cutoff(
    registry_path: Path, champ_version: str, champ_art: Dict[str, Any]
) -> pd.Timestamp:
    """Resolve active champion's last training date from registry metadata or artifact."""
    window_str = None
    if registry_path.exists():
        reg_data = json.loads(registry_path.read_text(encoding="utf-8"))
        champ_meta = reg_data.get("models", {}).get(champ_version, {})
        if isinstance(champ_meta, dict):
            window_str = champ_meta.get("training_window")
    if window_str is None:
        window_str = champ_art.get("training_window")
    return _parse_training_window_end(window_str, champ_version)


def _exclude_holdout_rows(df: pd.DataFrame, holdout_path: Path) -> Tuple[pd.DataFrame, int]:
    """Exclude all rows present in ipo_holdout_test.csv before any split or tuning."""
    if not holdout_path.exists():
        raise FileNotFoundError(f"Holdout dataset not found: {holdout_path}")
    holdout_df = pd.read_csv(holdout_path, parse_dates=["listing_date"])
    holdout_keys = {
        (normalize_company_name(row["company"]), row["listing_date"].strftime("%Y-%m-%d"))
        for _, row in holdout_df.iterrows()
        if pd.notna(row.get("listing_date"))
    }
    keep_mask = [
        (normalize_company_name(row["company"]), row["listing_date"].strftime("%Y-%m-%d"))
        not in holdout_keys
        for _, row in df.iterrows()
    ]
    filtered = df[keep_mask].copy().reset_index(drop=True)
    excluded_count = int(len(df) - len(filtered))
    return filtered, excluded_count


def _fit_challenger_bundle(
    train_df: pd.DataFrame, calibrate_conformal: bool = True
) -> Dict[str, Any]:
    """Fit Challenger regressor, classifier, Platt calibrator, and conformal width in-memory."""
    ordered = train_df.sort_values("listing_date").reset_index(drop=True)
    if len(ordered) < MIN_TRAIN_ROWS:
        raise ValueError(
            f"Insufficient Challenger training rows ({len(ordered)} < {MIN_TRAIN_ROWS})."
        )

    split_idx = int(len(ordered) * 0.8)
    tr_sub = ordered.iloc[:split_idx].copy().reset_index(drop=True)
    cal_sub = ordered.iloc[split_idx:].copy().reset_index(drop=True)

    X_tr, levels = prep(tr_sub)
    y_tr_gain = tr_sub["listing_gain_pct"].astype(float)
    y_tr_cls = (y_tr_gain > 10.0).astype(int)
    cat_idx = [list(X_tr.columns).index(c) for c in CAT]

    reg = HistGradientBoostingRegressor(
        loss="absolute_error",
        max_depth=4,
        learning_rate=0.03,
        max_iter=350,
        min_samples_leaf=15,
        l2_regularization=0.1,
        categorical_features=cat_idx,
        random_state=42,
    ).fit(X_tr, y_tr_gain)

    clf = HistGradientBoostingClassifier(
        max_depth=4,
        learning_rate=0.03,
        max_iter=300,
        min_samples_leaf=15,
        l2_regularization=0.5,
        categorical_features=cat_idx,
        random_state=42,
    ).fit(X_tr, y_tr_cls)

    can_calibrate = len(cal_sub) >= MIN_CAL_ROWS
    cal_clf: Optional[PlattCalibrator] = None
    half_width_80: float | str = "not computed"

    if can_calibrate:
        X_cal, _ = prep(cal_sub, cat_levels=levels)
        y_cal_gain = cal_sub["listing_gain_pct"].astype(float)
        y_cal_cls = (y_cal_gain > 10.0).astype(int)

        if y_cal_cls.nunique() >= 2:
            raw_cal_probs = np.clip(clf.predict_proba(X_cal)[:, 1], 1e-8, 1 - 1e-8)
            cal_logits = np.log(raw_cal_probs / (1 - raw_cal_probs))
            platt_lr = LogisticRegression(random_state=42, C=1e10, solver="lbfgs", max_iter=1000)
            platt_lr.fit(cal_logits.reshape(-1, 1), y_cal_cls)
            cal_clf = PlattCalibrator(clf, platt_lr)

        if calibrate_conformal:
            cal_residuals = np.abs(y_cal_gain.values - np.asarray(reg.predict(X_cal), dtype=float))
            half_width_80 = round(float(np.quantile(cal_residuals, 0.80)), 2)

    return {
        "reg": reg,
        "clf": clf,
        "cal_clf": cal_clf,
        "levels": levels,
        "features": list(X_tr.columns),
        "half_width_80": half_width_80,
        "train_max_date": ordered["listing_date"].max().strftime("%Y-%m-%d"),
        "train_rows": int(len(ordered)),
        "cal_rows": int(len(cal_sub)),
    }


def _predict_bundle(
    eval_df: pd.DataFrame,
    reg: Any,
    prob_model: Any,
    levels: Any,
    feature_cols: Optional[List[str]] = None,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Generate aligned continuous gain and probability predictions with finite validity mask."""
    X_ev, _ = prep(eval_df, cat_levels=levels)
    if feature_cols:
        X_ev = X_ev[feature_cols]
    pred_gain = np.asarray(reg.predict(X_ev), dtype=float)
    pred_prob = np.asarray(prob_model.predict_proba(X_ev)[:, 1], dtype=float)
    valid = np.isfinite(pred_gain) & np.isfinite(pred_prob)
    return pred_gain, pred_prob, valid


def _fmt_metric(val: Any, suffix: str = "", fmt: str = ".2f") -> str:
    if isinstance(val, str):
        return val
    return f"{val:{fmt}}{suffix}"


def _format_markdown_report(summary: Dict[str, Any]) -> str:
    """Format Champion vs. Challenger comparison summary as Markdown."""
    n_eval = summary["n_eval"]
    status = summary["status"]
    ci = summary["ci_95"]
    if isinstance(ci, tuple):
        ci_str = f"[{ci[0]:+.2f}%, {ci[1]:+.2f}%]"
    else:
        ci_str = str(ci)

    ece_delta = (
        f"{summary['ece_challenger'] - summary['ece_champ']:+.4f}"
        if isinstance(summary["ece_challenger"], float) and isinstance(summary["ece_champ"], float)
        else "not computed"
    )
    brier_delta = (
        f"{summary['brier_challenger'] - summary['brier_champ']:+.4f}"
        if isinstance(summary["brier_challenger"], float) and isinstance(summary["brier_champ"], float)
        else "not computed"
    )
    auc_delta = (
        f"{summary['auc_challenger'] - summary['auc_champ']:+.4f}"
        if isinstance(summary["auc_challenger"], float) and isinstance(summary["auc_champ"], float)
        else "not computed"
    )
    cov_delta = (
        f"{(summary['chall_cov'] - summary['champ_cov']) * 100:+.1f} pp"
        if isinstance(summary["chall_cov"], float) and isinstance(summary["champ_cov"], float)
        else "not computed"
    )

    champ_cov_str = (
        f"{summary['champ_cov'] * 100:.1f}%"
        if isinstance(summary["champ_cov"], float)
        else str(summary["champ_cov"])
    )
    chall_cov_str = (
        f"{summary['chall_cov'] * 100:.1f}%"
        if isinstance(summary["chall_cov"], float)
        else str(summary["chall_cov"])
    )
    champ_mae_str = (
        f"{summary['mae_champ']:.2f}%"
        if isinstance(summary["mae_champ"], float)
        else str(summary["mae_champ"])
    )
    chall_mae_str = (
        f"{summary['mae_challenger']:.2f}%"
        if isinstance(summary["mae_challenger"], float)
        else str(summary["mae_challenger"])
    )
    delta_mae_str = (
        f"{summary['point_diff']:+.2f}%"
        if isinstance(summary["point_diff"], float)
        else str(summary["point_diff"])
    )

    lines = [
        "# Monthly Challenger Model Evaluation Report\n",
        f"- **Evaluation Mode**: `{summary['mode']}`",
        f"- **Champion Training Cutoff**: `{summary['champ_train_end']}`",
        f"- **Challenger Training Cutoff**: `{summary['chall_train_end']}`",
        f"- **Holdout Rows Excluded (`data/ipo_holdout_test.csv`)**: `{summary['holdout_excluded_count']}`",
        f"- **Evaluated Intersected Out-of-Sample Cohort**: `n={n_eval}` (minimum required: `{summary['min_eval_samples']}`)",
        f"- **Challenger 80% Conformal Half-Width (own calibration)**: `{_fmt_metric(summary['chall_half_width'], '%')}`\n",
        f"| Metric | Champion ({summary['champ_version']}) | Challenger | Delta | Policy Threshold | Status |",
        "|---|---|---|---|---|---|",
        f"| Sample Size (Paired Intersection) | - | - | n={n_eval} | n >= {summary['min_eval_samples']} | {'PASS' if n_eval >= summary['min_eval_samples'] else 'FAIL'} |",
        f"| Point MAE | {champ_mae_str} | {chall_mae_str} | {delta_mae_str} | Delta <= 0.0% | {'PASS' if summary['crit_1'] else 'FAIL'} |",
        f"| 95% Paired Bootstrap CI | - | - | {ci_str} | Upper CI <= +0.50% | {'PASS' if summary['crit_1'] else 'FAIL'} |",
        f"| Equal-Frequency ECE | {_fmt_metric(summary['ece_champ'], fmt='.4f')} | {_fmt_metric(summary['ece_challenger'], fmt='.4f')} | {ece_delta} | ECE_chall <= ECE_champ + 0.01 | {'PASS' if summary['crit_2'] else 'FAIL'} |",
        f"| Brier Score Loss | {_fmt_metric(summary['brier_champ'], fmt='.4f')} | {_fmt_metric(summary['brier_challenger'], fmt='.4f')} | {brier_delta} | Brier_chall <= Brier_champ + 0.005 | {'PASS' if summary['crit_3'] else 'FAIL'} |",
        f"| ROC-AUC | {_fmt_metric(summary['auc_champ'], fmt='.4f')} | {_fmt_metric(summary['auc_challenger'], fmt='.4f')} | {auc_delta} | Information only | - |",
        f"| 80% Conformal Coverage | {champ_cov_str} (hw={summary['champ_half_width']}%) | {chall_cov_str} (hw={_fmt_metric(summary['chall_half_width'], '%')}) | {cov_delta} | Range [75%, 95%] | {'PASS' if summary['crit_4'] else 'FAIL'} |",
        "\n### Governance Decision",
    ]
    if summary["eligible_for_review"]:
        lines.append("- **Promotion Status**: **ELIGIBLE FOR HUMAN PROMOTION REVIEW** (All policy criteria passed)")
    elif status.startswith("insufficient data"):
        lines.append(f"- **Promotion Status**: **DO NOT PROMOTE ({status})**")
    else:
        lines.append("- **Promotion Status**: **DO NOT PROMOTE (Challenger does not demonstrate non-inferiority)**")
    lines.append(
        "- **Champion Artifact**: Model file in `model/` was **NOT modified** (automatic model promotion strictly prohibited)."
    )
    return "\n".join(lines) + "\n"


def run_challenger_comparison(
    data_path: Path = MASTER_PATH,
    rolling: bool = True,
    report_path: Optional[Path] = None,
    holdout_path: Optional[Path] = None,
    registry_path: Optional[Path] = None,
    challenger_train_end: Optional[str | pd.Timestamp] = None,
    calibrate_conformal: bool = True,
    min_eval_samples: int = MIN_EVAL_SAMPLES,
) -> Dict[str, Any]:
    """Compare active Champion vs. Challenger strictly out-of-sample past each model's cutoff."""
    d_path = Path(data_path)
    h_path = Path(holdout_path) if holdout_path else HOLDOUT_PATH
    r_path = Path(registry_path) if registry_path else REGISTRY_PATH

    if not d_path.exists():
        raise FileNotFoundError(f"Master dataset not found at {d_path}")

    champ_art, champ_version, champ_half_width, champ_train_end_ts = _load_champion_for_eval(r_path)
    champ_reg = champ_art["reg"]
    champ_clf = champ_art.get("cal_clf", champ_art.get("clf"))
    champ_levels = champ_art["levels"]
    champ_features = champ_art.get("features")
    champ_train_end_str = champ_train_end_ts.strftime("%Y-%m-%d")

    df_raw = pd.read_csv(d_path)
    df_raw["listing_date"] = pd.to_datetime(df_raw["listing_date"], errors="coerce")
    df_valid = df_raw.dropna(subset=["listing_date", "listing_gain_pct"]).sort_values("listing_date").reset_index(drop=True)

    df_nh, holdout_excluded_count = _exclude_holdout_rows(df_valid, h_path)

    explicit_chall_end_ts = (
        pd.Timestamp(challenger_train_end) if challenger_train_end is not None else None
    )
    effective_cutoff_ts = (
        max(champ_train_end_ts, explicit_chall_end_ts)
        if explicit_chall_end_ts is not None
        else champ_train_end_ts
    )

    n_champ_post_cutoff = int((df_nh["listing_date"] > champ_train_end_ts).sum())

    eval_y_gain: List[float] = []
    eval_y_cls: List[int] = []
    eval_p_champ: List[float] = []
    eval_c_champ: List[float] = []
    eval_p_chall: List[float] = []
    eval_c_chall: List[float] = []
    chall_covered_flags: List[bool] = []
    fold_half_widths: List[Any] = []
    fold_audit: List[Dict[str, Any]] = []
    evaluated_rows: List[Dict[str, str]] = []

    chall_post_pool = df_nh[df_nh["listing_date"] > effective_cutoff_ts].copy()
    n_chall_post_cutoff = int(len(chall_post_pool))
    mode_label = "walk-forward post-cutoff" if rolling else "static post-cutoff"
    chall_train_end_display = (
        explicit_chall_end_ts.strftime("%Y-%m-%d")
        if explicit_chall_end_ts is not None
        else champ_train_end_str
    )

    if len(chall_post_pool) > 0:
        if rolling:
            chall_post_pool["quarter"] = chall_post_pool["listing_date"].dt.to_period("Q")
            for q in sorted(chall_post_pool["quarter"].dropna().unique()):
                te_df = chall_post_pool[chall_post_pool["quarter"] == q].copy().reset_index(drop=True)
                eval_min_ts = te_df["listing_date"].min()
                train_upper_ts = (
                    min(explicit_chall_end_ts, eval_min_ts - pd.Timedelta(nanoseconds=1))
                    if explicit_chall_end_ts is not None
                    else eval_min_ts - pd.Timedelta(nanoseconds=1)
                )
                tr_df = df_nh[df_nh["listing_date"] <= train_upper_ts].copy().reset_index(drop=True)
                if len(tr_df) < MIN_TRAIN_ROWS or len(te_df) == 0:
                    continue

                bundle = _fit_challenger_bundle(tr_df, calibrate_conformal=calibrate_conformal)
                chall_prob_model = bundle["cal_clf"] if bundle["cal_clf"] is not None else bundle["clf"]

                p_ch, c_ch, v_ch = _predict_bundle(te_df, champ_reg, champ_clf, champ_levels, champ_features)
                p_cl, c_cl, v_cl = _predict_bundle(te_df, bundle["reg"], chall_prob_model, bundle["levels"], bundle["features"])

                y_te_raw = pd.to_numeric(te_df["listing_gain_pct"], errors="coerce").to_numpy(dtype=float)
                both_valid = v_ch & v_cl & np.isfinite(y_te_raw)
                if not np.any(both_valid):
                    continue

                te_matched = te_df.loc[both_valid].reset_index(drop=True)
                y_f = y_te_raw[both_valid]
                p_ch_f, c_ch_f = p_ch[both_valid], c_ch[both_valid]
                p_cl_f, c_cl_f = p_cl[both_valid], c_cl[both_valid]

                eval_y_gain.extend(y_f.tolist())
                eval_y_cls.extend((y_f > 10.0).astype(int).tolist())
                eval_p_champ.extend(p_ch_f.tolist())
                eval_c_champ.extend(c_ch_f.tolist())
                eval_p_chall.extend(p_cl_f.tolist())
                eval_c_chall.extend(c_cl_f.tolist())

                hw = bundle["half_width_80"]
                fold_half_widths.append(hw)
                if isinstance(hw, float):
                    chall_covered_flags.extend((np.abs(y_f - p_cl_f) <= hw).tolist())

                fold_audit.append(
                    {
                        "quarter": str(q),
                        "champ_train_end": champ_train_end_str,
                        "train_max_date": bundle["train_max_date"],
                        "eval_min_date": te_matched["listing_date"].min().strftime("%Y-%m-%d"),
                        "eval_max_date": te_matched["listing_date"].max().strftime("%Y-%m-%d"),
                        "n": int(len(te_matched)),
                        "chall_half_width": hw,
                    }
                )
                for _, row in te_matched.iterrows():
                    evaluated_rows.append(
                        {
                            "company": str(row["company"]),
                            "listing_date": row["listing_date"].strftime("%Y-%m-%d"),
                        }
                    )
                chall_train_end_display = bundle["train_max_date"]
        else:
            tr_df = df_nh[df_nh["listing_date"] <= effective_cutoff_ts].copy().reset_index(drop=True)
            te_df = chall_post_pool.copy().reset_index(drop=True)
            if len(tr_df) >= MIN_TRAIN_ROWS and len(te_df) > 0:
                bundle = _fit_challenger_bundle(tr_df, calibrate_conformal=calibrate_conformal)
                chall_prob_model = bundle["cal_clf"] if bundle["cal_clf"] is not None else bundle["clf"]

                p_ch, c_ch, v_ch = _predict_bundle(te_df, champ_reg, champ_clf, champ_levels, champ_features)
                p_cl, c_cl, v_cl = _predict_bundle(te_df, bundle["reg"], chall_prob_model, bundle["levels"], bundle["features"])

                y_te_raw = pd.to_numeric(te_df["listing_gain_pct"], errors="coerce").to_numpy(dtype=float)
                both_valid = v_ch & v_cl & np.isfinite(y_te_raw)
                if np.any(both_valid):
                    te_matched = te_df.loc[both_valid].reset_index(drop=True)
                    y_f = y_te_raw[both_valid]
                    p_ch_f, c_ch_f = p_ch[both_valid], c_ch[both_valid]
                    p_cl_f, c_cl_f = p_cl[both_valid], c_cl[both_valid]

                    eval_y_gain.extend(y_f.tolist())
                    eval_y_cls.extend((y_f > 10.0).astype(int).tolist())
                    eval_p_champ.extend(p_ch_f.tolist())
                    eval_c_champ.extend(c_ch_f.tolist())
                    eval_p_chall.extend(p_cl_f.tolist())
                    eval_c_chall.extend(c_cl_f.tolist())

                    hw = bundle["half_width_80"]
                    fold_half_widths.append(hw)
                    if isinstance(hw, float):
                        chall_covered_flags.extend((np.abs(y_f - p_cl_f) <= hw).tolist())

                    fold_audit.append(
                        {
                            "quarter": "static_post_cutoff",
                            "champ_train_end": champ_train_end_str,
                            "train_max_date": bundle["train_max_date"],
                            "eval_min_date": te_matched["listing_date"].min().strftime("%Y-%m-%d"),
                            "eval_max_date": te_matched["listing_date"].max().strftime("%Y-%m-%d"),
                            "n": int(len(te_matched)),
                            "chall_half_width": hw,
                        }
                    )
                    for _, row in te_matched.iterrows():
                        evaluated_rows.append(
                            {
                                "company": str(row["company"]),
                                "listing_date": row["listing_date"].strftime("%Y-%m-%d"),
                            }
                        )
                    chall_train_end_display = (
                        explicit_chall_end_ts.strftime("%Y-%m-%d")
                        if explicit_chall_end_ts is not None
                        else bundle["train_max_date"]
                    )

    n_eval = len(eval_y_gain)
    has_enough_samples = n_eval >= min_eval_samples

    print("==============================================================================")
    print("  OPI RETRAINING GOVERNANCE: CHAMPION VS CHALLENGER EVALUATION")
    print("==============================================================================")
    print(f"Active Champion Version : {champ_version} (cutoff <= {champ_train_end_str})")
    print(f"Challenger Cutoff       : <= {chall_train_end_display}")
    print(f"Holdout Rows Excluded   : {holdout_excluded_count}")
    print(f"Evaluated Paired Rows n : {n_eval} (min required: {min_eval_samples})")

    if n_eval == 0:
        chall_hw_out: Any = "not computed"
        summary: Dict[str, Any] = {
            "mode": mode_label,
            "champ_version": champ_version,
            "champ_train_end": champ_train_end_str,
            "chall_train_end": chall_train_end_display,
            "holdout_excluded_count": holdout_excluded_count,
            "min_eval_samples": min_eval_samples,
            "n_eval": 0,
            "n_champ_post_cutoff": n_champ_post_cutoff,
            "n_chall_post_cutoff": n_chall_post_cutoff,
            "n_intersection": 0,
            "champ_half_width": champ_half_width,
            "chall_half_width": chall_hw_out,
            "mae_champ": "not computed",
            "mae_challenger": "not computed",
            "point_diff": "not computed",
            "ci_95": "not computed",
            "ece_champ": "not computed",
            "ece_challenger": "not computed",
            "brier_champ": "not computed",
            "brier_challenger": "not computed",
            "auc_champ": "not computed",
            "auc_challenger": "not computed",
            "champ_cov": "not computed",
            "chall_cov": "not computed",
            "crit_1": False,
            "crit_2": False,
            "crit_3": False,
            "crit_4": False,
            "eligible_for_review": False,
            "status": "insufficient data (n=0)",
            "fold_audit": fold_audit,
            "evaluated_rows": evaluated_rows,
        }
    else:
        y_arr = np.asarray(eval_y_gain, dtype=float)
        y_cls_arr = np.asarray(eval_y_cls, dtype=int)
        p_ch_arr = np.asarray(eval_p_champ, dtype=float)
        c_ch_arr = np.asarray(eval_c_champ, dtype=float)
        p_cl_arr = np.asarray(eval_p_chall, dtype=float)
        c_cl_arr = np.asarray(eval_c_chall, dtype=float)

        mae_champ = float(mean_absolute_error(y_arr, p_ch_arr))
        mae_challenger = float(mean_absolute_error(y_arr, p_cl_arr))
        point_diff = float(mae_challenger - mae_champ)
        ci_low, ci_high = paired_bootstrap_diff(y_arr, p_cl_arr, p_ch_arr, n_resamples=2000, seed=42)

        ece_champ = ece_eqfreq(c_ch_arr, y_cls_arr, k=10)
        ece_challenger = ece_eqfreq(c_cl_arr, y_cls_arr, k=10)
        brier_champ = float(brier_score_loss(y_cls_arr, c_ch_arr))
        brier_challenger = float(brier_score_loss(y_cls_arr, c_cl_arr))

        if len(np.unique(y_cls_arr)) >= 2:
            auc_champ: Any = float(roc_auc_score(y_cls_arr, c_ch_arr))
            auc_challenger: Any = float(roc_auc_score(y_cls_arr, c_cl_arr))
        else:
            auc_champ = "not computed"
            auc_challenger = "not computed"

        champ_cov = float(np.mean(np.abs(y_arr - p_ch_arr) <= champ_half_width))
        all_hw_numeric = bool(fold_half_widths) and all(isinstance(hw, float) for hw in fold_half_widths)
        if all_hw_numeric and len(chall_covered_flags) == n_eval:
            chall_hw_out = (
                fold_half_widths[0]
                if len(fold_half_widths) == 1
                else round(float(np.mean(fold_half_widths)), 2)
            )
            chall_cov: Any = float(np.mean(chall_covered_flags))
        else:
            chall_hw_out = "not computed"
            chall_cov = "not computed"

        crit_1 = bool((ci_high <= 0.50) and (point_diff <= 0.0))
        crit_2 = bool(ece_challenger <= (ece_champ + 0.01))
        crit_3 = bool(brier_challenger <= (brier_champ + 0.005))
        crit_4 = bool(
            isinstance(chall_cov, float)
            and (POLICY_CONFORMAL_COVERAGE_FLOOR <= chall_cov <= CONFORMAL_COVERAGE_CEILING)
        )
        eligible_for_review = bool(has_enough_samples and crit_1 and crit_2 and crit_3 and crit_4)
        status = (
            f"insufficient data (n={n_eval})"
            if not has_enough_samples
            else ("PROMOTE_ELIGIBLE" if eligible_for_review else "DO NOT PROMOTE")
        )

        summary = {
            "mode": mode_label,
            "champ_version": champ_version,
            "champ_train_end": champ_train_end_str,
            "chall_train_end": chall_train_end_display,
            "holdout_excluded_count": holdout_excluded_count,
            "min_eval_samples": min_eval_samples,
            "n_eval": n_eval,
            "n_champ_post_cutoff": n_champ_post_cutoff,
            "n_chall_post_cutoff": n_chall_post_cutoff,
            "n_intersection": n_eval,
            "champ_half_width": champ_half_width,
            "chall_half_width": chall_hw_out,
            "mae_champ": mae_champ,
            "mae_challenger": mae_challenger,
            "point_diff": point_diff,
            "ci_95": (ci_low, ci_high),
            "ece_champ": ece_champ,
            "ece_challenger": ece_challenger,
            "brier_champ": brier_champ,
            "brier_challenger": brier_challenger,
            "auc_champ": auc_champ,
            "auc_challenger": auc_challenger,
            "champ_cov": champ_cov,
            "chall_cov": chall_cov,
            "crit_1": crit_1,
            "crit_2": crit_2,
            "crit_3": crit_3,
            "crit_4": crit_4,
            "eligible_for_review": eligible_for_review,
            "status": status,
            "fold_audit": fold_audit,
            "evaluated_rows": evaluated_rows,
        }

    print("\n------------------------------------------------------------------------------")
    print("  EVALUATION RESULTS SUMMARY")
    print("------------------------------------------------------------------------------")
    print(f"Champion MAE                    : {_fmt_metric(summary['mae_champ'], '%')}")
    print(f"Challenger MAE                  : {_fmt_metric(summary['mae_challenger'], '%')}")
    print(f"Delta(MAE) [Challenger - Champ] : {_fmt_metric(summary['point_diff'], '%', '+.2f')}")
    print(f"95% Paired Bootstrap Interval   : {summary['ci_95']}")
    print(f"Equal-Frequency ECE (Chp/Chl)   : {_fmt_metric(summary['ece_champ'], fmt='.4f')} / {_fmt_metric(summary['ece_challenger'], fmt='.4f')}")
    print(f"Brier Score Loss (Chp/Chl)      : {_fmt_metric(summary['brier_champ'], fmt='.4f')} / {_fmt_metric(summary['brier_challenger'], fmt='.4f')}")
    print(f"ROC-AUC (Chp/Chl)               : {_fmt_metric(summary['auc_champ'], fmt='.4f')} / {_fmt_metric(summary['auc_challenger'], fmt='.4f')}")
    champ_cov_disp = f"{summary['champ_cov'] * 100:.1f}%" if isinstance(summary["champ_cov"], float) else str(summary["champ_cov"])
    chall_cov_disp = f"{summary['chall_cov'] * 100:.1f}%" if isinstance(summary["chall_cov"], float) else str(summary["chall_cov"])
    print(f"80% Conformal Coverage (Champ)  : {champ_cov_disp} (half-width: {champ_half_width}%)")
    print(f"80% Conformal Coverage (Chall)  : {chall_cov_disp} (half-width: {_fmt_metric(summary['chall_half_width'], '%')})")
    print("------------------------------------------------------------------------------")
    print("\nGovernance Policy Checklist (docs/retraining_policy.md Section 4):")
    print(f"  0. Minimum Paired Sample Size (n >= {min_eval_samples})                   : {'PASS' if has_enough_samples else 'FAIL'} (n={n_eval})")
    print(f"  1. Non-inferior Point Accuracy (CI_high <= +0.50%, Delta <= 0.0): {'PASS' if summary['crit_1'] else 'FAIL'}")
    print(f"  2. Calibration ECE Safeguard (ECE_chall <= ECE_champ + 0.01)    : {'PASS' if summary['crit_2'] else 'FAIL'}")
    print(f"  3. Brier Score Loss Parity (Brier_chall <= Brier_champ + 0.005) : {'PASS' if summary['crit_3'] else 'FAIL'}")
    print(f"  4. Conformal 80% Coverage in [75%, 95%] (own width)             : {'PASS' if summary['crit_4'] else 'FAIL'}")
    print("\nGovernance Recommendation:")
    print(f"  [{summary['status']}] Evaluation is read-only and fail-closed on sample size/leakage.")
    print("  Notice: Champion model remains active in model/registry.json. No files were modified.")
    print("==============================================================================")

    if report_path is not None:
        r_out = Path(report_path)
        r_out.parent.mkdir(parents=True, exist_ok=True)
        r_out.write_text(_format_markdown_report(summary), encoding="utf-8")
        print(f"\nChallenger evaluation report written to {r_out}")

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Leak-free out-of-sample Challenger vs. Champion evaluation"
    )
    parser.add_argument("--data", type=str, default=str(MASTER_PATH), help="Path to ipo_master.csv")
    parser.add_argument(
        "--no-rolling",
        action="store_true",
        help="Use single static pre/post-cutoff split instead of walk-forward quarters",
    )
    parser.add_argument("--report", type=str, default=None, help="Output markdown report path")
    args = parser.parse_args()

    report_p = Path(args.report) if args.report else None
    run_challenger_comparison(Path(args.data), rolling=not args.no_rolling, report_path=report_p)


if __name__ == "__main__":
    main()
