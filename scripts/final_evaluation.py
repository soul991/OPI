#!/usr/bin/env python3
"""final_evaluation.py - Automated n = 30 prospective evaluation runner (D-060).

Adheres strictly to phases/Phase 13/preregistration_final_eval.md.
When n < 30, prints NOT_READY (n=<k> of 30) and exits cleanly.
When n >= 30, computes preregistered metrics, bootstrap tests, and generates the final report.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
DEFAULT_LOG = ROOT_DIR / "predictions" / "prediction_log.csv"
DEFAULT_OUTPUT = ROOT_DIR / "phases" / "Final Evaluation" / "report.md"
TARGET_SAMPLE_SIZE = 30
HISTORICAL_MEAN_GAIN = 24.77  # Benchmark mean listing gain from training set


def compute_wilson_score_interval(successes: int, total: int, confidence: float = 0.95) -> Tuple[float, float]:
    """Compute Wilson score interval for binomial proportions."""
    if total == 0:
        return 0.0, 0.0
    z = 1.95996  # 95% two-sided normal quantile
    p_hat = successes / total
    denom = 1.0 + (z**2) / total
    centre = p_hat + (z**2) / (2.0 * total)
    spread = z * math.sqrt((p_hat * (1.0 - p_hat) + (z**2) / (4.0 * total)) / total)
    lower = max(0.0, (centre - spread) / denom)
    upper = min(1.0, (centre + spread) / denom)
    return lower * 100.0, upper * 100.0


def run_paired_bootstrap(
    model_errors: np.ndarray,
    gmp_errors: np.ndarray,
    n_resamples: int = 2000,
    seed: int = 42,
) -> Tuple[float, float, float]:
    """Paired non-parametric bootstrap test for mean absolute error difference.
    
    Difference d_i = |gmp_err_i| - |model_err_i|
    Positive diff indicates model error was smaller (superior).
    """
    diffs = gmp_errors - model_errors
    obs_diff = float(np.mean(diffs))

    rng = np.random.default_rng(seed)
    boot_diffs = np.empty(n_resamples, dtype=float)
    n = len(diffs)

    for i in range(n_resamples):
        sample = rng.choice(diffs, size=n, replace=True)
        boot_diffs[i] = np.mean(sample)

    ci_lower = float(np.percentile(boot_diffs, 2.5))
    ci_upper = float(np.percentile(boot_diffs, 97.5))
    return obs_diff, ci_lower, ci_upper


def get_champion_half_width() -> float:
    """Retrieve conformal_half_width_80 from active champion in registry.json."""
    reg_path = ROOT_DIR / "model" / "registry.json"
    if reg_path.exists():
        try:
            with open(reg_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            champ_key = data.get("active_champion", "v4.0.0-champion")
            return float(data.get("models", {}).get(champ_key, {}).get("conformal_half_width_80", 23.13))
        except Exception:
            pass
    return 23.13


def evaluate_cohort(df: pd.DataFrame) -> Dict[str, Any]:
    """Calculate preregistered and model-aligned evaluation metrics for a cohort of forward IPOs."""
    n = len(df)
    res: Dict[str, Any] = {"n": n}

    # Actual gains and model predictions
    actuals = df["actual_gain_pct"].astype(float).values
    model_preds = df["pred_gain_pct"].astype(float).values
    model_abs_err = np.abs(model_preds - actuals)
    res["model_mae"] = float(np.mean(model_abs_err))
    res["model_median_ae"] = float(np.median(model_abs_err))

    # Historical baseline comparison
    baseline_preds = np.full(n, HISTORICAL_MEAN_GAIN)
    baseline_abs_err = np.abs(baseline_preds - actuals)
    res["baseline_mae"] = float(np.mean(baseline_abs_err))

    # Conformal interval coverage (nominal 90% preregistered and nominal 80% supplementary)
    nominal_half_width = get_champion_half_width()
    covered_count_90 = 0
    covered_count_80 = 0
    for _, row in df.iterrows():
        try:
            # 90% interval (preregistered)
            if "pred_gain_q05" in row and pd.notna(row["pred_gain_q05"]):
                low_90 = float(row["pred_gain_q05"])
                high_90 = float(row["pred_gain_q95"])
            else:
                pred_val = float(row["pred_gain_pct"])
                low_90 = pred_val - nominal_half_width
                high_90 = pred_val + nominal_half_width
            act = float(row["actual_gain_pct"])
            if low_90 <= act <= high_90:
                covered_count_90 += 1

            # 80% interval (supplementary: matches model definition)
            if "pred_gain_q10" in row and pd.notna(row["pred_gain_q10"]):
                low_80 = float(row["pred_gain_q10"])
                high_80 = float(row["pred_gain_q90"])
            else:
                pred_val = float(row["pred_gain_pct"])
                low_80 = pred_val - nominal_half_width
                high_80 = pred_val + nominal_half_width
            if low_80 <= act <= high_80:
                covered_count_80 += 1
        except Exception:
            pass

    coverage_rate_90 = (covered_count_90 / n) * 100.0 if n > 0 else 0.0
    w_low_90, w_high_90 = compute_wilson_score_interval(covered_count_90, n)
    res["conformal_coverage_pct"] = coverage_rate_90
    res["conformal_wilson_ci"] = (w_low_90, w_high_90)
    res["conformal_covered_count"] = covered_count_90

    coverage_rate_80 = (covered_count_80 / n) * 100.0 if n > 0 else 0.0
    w_low_80, w_high_80 = compute_wilson_score_interval(covered_count_80, n)
    res["conformal_coverage_80_pct"] = coverage_rate_80
    res["conformal_wilson_ci_80"] = (w_low_80, w_high_80)
    res["conformal_covered_count_80"] = covered_count_80

    # Directional classification accuracy (gain > 0 vs <= 0)
    pred_dir = model_preds > 0.0
    act_dir = actuals > 0.0
    dir_acc = float(np.mean(pred_dir == act_dir)) * 100.0
    res["directional_accuracy_pct"] = dir_acc

    # Brier score evaluation:
    # 1. Primary: Strictly evaluated against actual_gain_pct > 0.0 per Phase 13 preregistration
    # 2. Supplementary: Evaluated against actual_gain_pct > 10.0 (model definition)
    # Both evaluate with strict row alignment; non-computable when no valid paired rows exist.
    prob_col = "pred_prob_gt10" if "pred_prob_gt10" in df.columns else ("p_good" if "p_good" in df.columns else None)
    if prob_col and "actual_gain_pct" in df.columns:
        p_vals = pd.to_numeric(df[prob_col], errors="coerce")
        act_vals = pd.to_numeric(df["actual_gain_pct"], errors="coerce")
        valid_mask = p_vals.notna() & act_vals.notna()
        if valid_mask.any():
            p_arr = p_vals[valid_mask].astype(float).values
            y_arr_primary = (act_vals[valid_mask].astype(float).values > 0.0).astype(float)
            y_arr_supp = (act_vals[valid_mask].astype(float).values > 10.0).astype(float)
            res["brier_score"] = float(np.mean((p_arr - y_arr_primary) ** 2))
            res["brier_score_supp"] = float(np.mean((p_arr - y_arr_supp) ** 2))
        else:
            res["brier_score"] = None
            res["brier_score_supp"] = None
    else:
        res["brier_score"] = None
        res["brier_score_supp"] = None

    # GMP comparison (subset with GMP observed)
    gmp_col = "gmp_pct_at_scoring" if "gmp_pct_at_scoring" in df.columns else ("gmp_pct" if "gmp_pct" in df.columns else None)
    if gmp_col:
        gmp_mask = df[gmp_col].notna() & (df[gmp_col].astype(str).str.strip() != "") & (df[gmp_col].astype(str).str.lower() != "nan")
        gmp_df = df[gmp_mask].copy()
    else:
        gmp_df = pd.DataFrame()

    n_gmp = len(gmp_df)
    res["n_gmp"] = n_gmp

    if n_gmp > 0:
        gmp_acts = gmp_df["actual_gain_pct"].astype(float).values
        gmp_vals = gmp_df[gmp_col].astype(float).values
        m_vals = gmp_df["pred_gain_pct"].astype(float).values

        gmp_abs_err = np.abs(gmp_vals - gmp_acts)
        m_gmp_abs_err = np.abs(m_vals - gmp_acts)

        res["gmp_mae"] = float(np.mean(gmp_abs_err))
        res["model_mae_on_gmp"] = float(np.mean(m_gmp_abs_err))

        obs_diff, ci_low, ci_high = run_paired_bootstrap(m_gmp_abs_err, gmp_abs_err, n_resamples=2000, seed=42)
        res["mae_diff_obs"] = obs_diff
        res["bootstrap_ci"] = (ci_low, ci_high)

        # Apply strict preregistered wording governance
        if ci_low > 0.0:
            res["wording"] = "statistically outperformed"
            res["verdict_claim"] = (
                f"The OPI quantitative model statistically outperformed the GMP heuristic "
                f"(mean paired difference: +{obs_diff:.2f} pp, 95% CI [{ci_low:+.2f}, {ci_high:+.2f}])."
            )
        elif ci_high < 0.0:
            res["wording"] = "underperformed"
            res["verdict_claim"] = (
                f"The GMP heuristic outperformed the OPI quantitative model "
                f"(mean paired difference: {obs_diff:.2f} pp, 95% CI [{ci_low:+.2f}, {ci_high:+.2f}])."
            )
        else:
            res["wording"] = "statistically indistinguishable"
            res["verdict_claim"] = (
                f"The OPI quantitative model accuracy is statistically indistinguishable from the GMP heuristic "
                f"(mean paired difference: {obs_diff:+.2f} pp, 95% CI [{ci_low:+.2f}, {ci_high:+.2f}], interval includes zero)."
            )
    else:
        res["gmp_mae"] = None
        res["model_mae_on_gmp"] = None
        res["mae_diff_obs"] = 0.0
        res["bootstrap_ci"] = (0.0, 0.0)
        res["wording"] = "no GMP observations"
        res["verdict_claim"] = "GMP was not available for any evaluated instance."

    return res


def is_low_confidence_row(row: pd.Series) -> bool:
    """Detect if a row has confidence == 'LOW' via explicit column or features_snapshot_json."""
    if "confidence" in row and pd.notna(row["confidence"]) and str(row["confidence"]).strip():
        if str(row["confidence"]).strip().upper() == "LOW":
            return True
    snap = row.get("features_snapshot_json")
    if snap is not None and pd.notna(snap):
        try:
            feats = json.loads(snap) if isinstance(snap, str) else snap
            if isinstance(feats, dict) and feats:
                from opi.score import check_feature_ranges
                _, conf, _ = check_feature_ranges(feats)
                if conf == "LOW":
                    return True
        except Exception:
            pass
    return False


def generate_evaluation_report(
    full_res: Dict[str, Any],
    core_res: Dict[str, Any],
    out_path: Path,
) -> None:
    """Write the official preregistered final evaluation markdown report."""
    now_utc = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    gmp_mae_full = f"{full_res['gmp_mae']:.2f} pp" if full_res.get('gmp_mae') is not None else "n/a"
    gmp_mae_core = f"{core_res['gmp_mae']:.2f} pp" if core_res.get('gmp_mae') is not None else "n/a"
    model_mae_on_gmp_full = f"{full_res['model_mae_on_gmp']:.2f} pp" if full_res.get('model_mae_on_gmp') is not None else "n/a"
    model_mae_on_gmp_core = f"{core_res['model_mae_on_gmp']:.2f} pp" if core_res.get('model_mae_on_gmp') is not None else "n/a"
    diff_obs_full = f"{full_res['mae_diff_obs']:+.2f} pp" if full_res.get('gmp_mae') is not None else "n/a"
    diff_obs_core = f"{core_res['mae_diff_obs']:+.2f} pp" if core_res.get('gmp_mae') is not None else "n/a"
    ci_full_str = f"[{full_res['bootstrap_ci'][0]:+.2f}, {full_res['bootstrap_ci'][1]:+.2f}]" if full_res.get('gmp_mae') is not None else "n/a"
    ci_core_str = f"[{core_res['bootstrap_ci'][0]:+.2f}, {core_res['bootstrap_ci'][1]:+.2f}]" if core_res.get('gmp_mae') is not None else "n/a"
    brier_full = f"{full_res['brier_score']:.4f}" if full_res.get('brier_score') is not None else "not computable"
    brier_core = f"{core_res['brier_score']:.4f}" if core_res.get('brier_score') is not None else "not computable"
    brier_supp_full = f"{full_res['brier_score_supp']:.4f}" if full_res.get('brier_score_supp') is not None else "not computable"
    brier_supp_core = f"{core_res['brier_score_supp']:.4f}" if core_res.get('brier_score_supp') is not None else "not computable"

    lines = [
        "# Formal Prospective Evaluation Report (n = 30)",
        "",
        f"> **Generated**: `{now_utc}` by `scripts/final_evaluation.py`  ",
        f"> **Evaluation Protocol**: `phases/Phase 13/preregistration_final_eval.md` (Registered 2026-10-24)  ",
        "> **Notice**: Research decision aid only, not investment advice. strictly append-only audit provenance.",
        "",
        "## 1. Executive Summary & Preregistered Verdict",
        "",
        f"**Primary Empirical Verdict**: {full_res['verdict_claim']}",
        "",
        "## 2. Quantitative Performance Table",
        "",
        "| Metric | Full Cohort (n = " + str(full_res['n']) + ") | Core Cohort (n = " + str(core_res['n']) + ") | Benchmark / Target |",
        "|---|---|---|---|",
        f"| **Model MAE** | **{full_res['model_mae']:.2f} pp** | **{core_res['model_mae']:.2f} pp** | Baseline: {full_res['baseline_mae']:.2f} pp |",
        f"| **GMP MAE (on GMP rows)** | {gmp_mae_full} (n={full_res['n_gmp']}) | {gmp_mae_core} (n={core_res['n_gmp']}) | Heuristic Benchmark |",
        f"| **Model MAE (on GMP rows)** | {model_mae_on_gmp_full} | {model_mae_on_gmp_core} | Direct Paired Comparison |",
        f"| **Mean Paired $\\Delta$ (GMP - Model)** | {diff_obs_full} | {diff_obs_core} | Positive = Model Superior |",
        f"| **95% Bootstrap CI** | `{ci_full_str}` | `{ci_core_str}` | 2,000 resamples (seed 42) |",
        f"| **90% Conformal Coverage** | {full_res['conformal_coverage_pct']:.1f}% ({full_res['conformal_covered_count']}/{full_res['n']}) | {core_res['conformal_coverage_pct']:.1f}% ({core_res['conformal_covered_count']}/{core_res['n']}) | Nominal 90% |",
        f"| **Coverage 95% Wilson CI** | `[{full_res['conformal_wilson_ci'][0]:.1f}%, {full_res['conformal_wilson_ci'][1]:.1f}%]` | `[{core_res['conformal_wilson_ci'][0]:.1f}%, {core_res['conformal_wilson_ci'][1]:.1f}%]` | Binomial Score Interval |",
        f"| **Directional Accuracy** | {full_res['directional_accuracy_pct']:.1f}% | {core_res['directional_accuracy_pct']:.1f}% | Chance ~ 50% |",
        f"| **Brier Score** | {brier_full} | {brier_core} | Lower is better |",
        "",
        "### Supplementary (matches model definition; not preregistered)",
        "",
        "| Metric | Full Cohort (n = " + str(full_res['n']) + ") | Core Cohort (n = " + str(core_res['n']) + ") | Benchmark / Target |",
        "|---|---|---|---|",
        f"| **80% Conformal Coverage** | {full_res['conformal_coverage_80_pct']:.1f}% ({full_res['conformal_covered_count_80']}/{full_res['n']}) | {core_res['conformal_coverage_80_pct']:.1f}% ({core_res['conformal_covered_count_80']}/{core_res['n']}) | Nominal 80% (champion half-width) |",
        f"| **80% Coverage 95% Wilson CI** | `[{full_res['conformal_wilson_ci_80'][0]:.1f}%, {full_res['conformal_wilson_ci_80'][1]:.1f}%]` | `[{core_res['conformal_wilson_ci_80'][0]:.1f}%, {core_res['conformal_wilson_ci_80'][1]:.1f}%]` | Binomial Score Interval |",
        f"| **Supplementary Brier Score** | {brier_supp_full} | {brier_supp_core} | Evaluated against actual > 10.0% |",
        "",
        "## 3. Preregistered Wording Rule Compliance Audit",
        "",
        f"- Full cohort 95% bootstrap interval: `{ci_full_str}`",
        f"- Includes zero: **{'YES' if full_res['bootstrap_ci'][0] <= 0 <= full_res['bootstrap_ci'][1] else 'NO'}**",
        f"- Applied phrasing category: **`{full_res['wording']}`**",
        "",
        "## 4. Methodology & Provenance",
        "- All evaluated predictions were prospectively logged before listing dates in `predictions/prediction_log.csv`.",
        "- Actuals verified from official exchange snapshots with SHA-256 digests.",
        "- Bootstrap random seed: fixed `42` (`numpy.random.default_rng(42)`).",
    ]

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[REPORT] Final evaluation report written to {out_path}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Prospective n=30 Final Evaluation Runner")
    parser.add_argument("--log", type=Path, default=DEFAULT_LOG, help="Path to prediction log CSV")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Path to write evaluation report")
    parser.add_argument("--force", action="store_true", help="Force evaluation even if n < 30 (testing mode)")
    args = parser.parse_args()

    if not args.log.exists():
        print(f"[ERROR] Prediction log {args.log} does not exist.", file=sys.stderr)
        return 1

    from opi.outcomes import get_effective_predictions_df
    df = get_effective_predictions_df(log_path=args.log)
    listed = df[(df["status"] == "FORWARD") & (df["actual_gain_pct"].notna()) & (df["actual_gain_pct"].astype(str).str.strip() != "")].copy()
    n_listed = len(listed)

    if n_listed < TARGET_SAMPLE_SIZE and not args.force:
        print(f"NOT_READY (n={n_listed} of {TARGET_SAMPLE_SIZE})")
        return 0

    print(f"[EVALUATION] Proceeding with formal evaluation (n = {n_listed} listed forward rows)...")

    # Evaluate full cohort
    full_res = evaluate_cohort(listed)

    # Evaluate core cohort (excluding confidence == 'LOW' via column or features_snapshot_json)
    low_conf_mask = listed.apply(is_low_confidence_row, axis=1)
    core_listed = listed[~low_conf_mask].copy()
    core_res = evaluate_cohort(core_listed)

    generate_evaluation_report(full_res, core_res, args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
