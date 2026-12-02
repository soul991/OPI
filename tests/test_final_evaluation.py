"""Unit tests for n=30 prospective final evaluation and claim governance (D-060, D-122, D-155)."""

import re
import subprocess
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pytest

from scripts.final_evaluation import (
    compute_wilson_score_interval,
    run_paired_bootstrap,
    evaluate_cohort,
    generate_evaluation_report,
    get_champion_half_width,
    is_low_confidence_row,
    TARGET_SAMPLE_SIZE,
)

ROOT_DIR = Path(__file__).resolve().parents[1]
FIXTURE_PATH = ROOT_DIR / "tests" / "fixtures" / "synthetic_n30_prediction_log.csv"


def test_final_evaluation_not_ready_below_30():
    """When n < 30 on real prediction_log.csv, final_evaluation.py prints NOT_READY and exits 0."""
    res = subprocess.run(
        [sys.executable, str(ROOT_DIR / "scripts" / "final_evaluation.py")],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0
    assert re.search(r"NOT_READY \(n=\d+ of 30\)", res.stdout)
    assert f"of {TARGET_SAMPLE_SIZE})" in res.stdout


def test_wilson_score_interval():
    """Verify Wilson score confidence interval calculation."""
    low, high = compute_wilson_score_interval(successes=27, total=30, confidence=0.95)
    assert 70.0 < low < 80.0
    assert 94.0 < high <= 98.0
    assert low < 90.0 < high


def test_paired_bootstrap_reproducibility():
    """Paired bootstrap must be deterministic given fixed seed=42."""
    m_err = np.array([5.0, 7.0, 3.0, 10.0, 2.0, 8.0, 4.0, 6.0])
    g_err = np.array([8.0, 10.0, 4.0, 12.0, 5.0, 9.0, 6.0, 7.0])

    diff1, low1, high1 = run_paired_bootstrap(m_err, g_err, n_resamples=500, seed=42)
    diff2, low2, high2 = run_paired_bootstrap(m_err, g_err, n_resamples=500, seed=42)

    assert diff1 == diff2
    assert low1 == low2
    assert high1 == high2
    assert diff1 > 0.0


def test_wording_governance_rules():
    """Verify strict preregistered wording: cannot claim 'beats' unless CI excludes zero."""
    m_err_tie = np.array([5.0, 6.0, 7.0, 8.0])
    g_err_tie = np.array([6.0, 5.0, 8.0, 7.0])
    df_tie = pd.DataFrame({
        "actual_gain_pct": [10.0, 20.0, 30.0, 40.0],
        "pred_gain_pct": [10.0 + e for e in m_err_tie],
        "gmp_pct_at_scoring": [10.0 + e for e in g_err_tie],
        "pred_gain_q05": [5.0] * 4,
        "pred_gain_q95": [45.0] * 4,
        "pred_prob_gt10": [0.8] * 4,
    })
    res_tie = evaluate_cohort(df_tie)
    assert res_tie["wording"] == "statistically indistinguishable"
    assert "statistically indistinguishable" in res_tie["verdict_claim"]
    assert "statistically outperformed" not in res_tie["verdict_claim"]
    assert "brier_score" not in res_tie
    assert "brier_score_supp" not in res_tie


def test_full_evaluation_on_synthetic_fixture(tmp_path):
    """Verify full evaluation execution and Phase 28 addendum alignment on the 30-row fixture."""
    assert FIXTURE_PATH.exists(), f"Synthetic fixture missing at {FIXTURE_PATH}"
    df = pd.read_csv(FIXTURE_PATH)
    assert len(df) == 30

    test_out = tmp_path / "final_report.md"

    res = subprocess.run(
        [
            sys.executable,
            str(ROOT_DIR / "scripts" / "final_evaluation.py"),
            "--log", str(FIXTURE_PATH),
            "--output", str(test_out),
        ],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        check=False,
    )

    assert res.returncode == 0
    assert "[EVALUATION] Proceeding with formal evaluation" in res.stdout
    assert test_out.exists()

    report_text = test_out.read_text(encoding="utf-8")
    assert "# Formal Prospective Evaluation Report (n = 30)" in report_text
    assert "phases/Phase 13/preregistration_final_eval.md" in report_text
    assert "phases/Phase 28/preregistration_addendum.md" in report_text
    assert "Full Cohort (n = 30)" in report_text
    assert "Core Cohort (n = 28)" in report_text
    assert "Model MAE" in report_text
    assert "GMP MAE" in report_text
    assert "Wilson CI" in report_text
    assert "95% Bootstrap CI" in report_text
    assert "80% Conformal Coverage" in report_text
    assert "Nominal 80% (conformal_half_width_80)" in report_text
    assert "90% interval: not computed" in report_text
    assert "brier_gt10" in report_text
    assert "brier_gt0" in report_text
    assert "not computed" in report_text
    assert "brier_score" not in report_text
    assert "brier_score_supp" not in report_text
    assert "not computable" not in report_text


def test_brier_score_evaluates_against_gain_gt_10(tmp_path):
    """Brier score for pred_prob_gt10 evaluates strictly against actual_gain_pct > 10.0 under brier_gt10.

    Hand-computed 2-row check:
      Row 1: actual=5.0 (>10 -> 0), p=0.9 -> (0.9 - 0.0)^2 = 0.81
      Row 2: actual=15.0 (>10 -> 1), p=0.1 -> (0.1 - 1.0)^2 = 0.81
      Mean brier_gt10 = 0.81; dedicated P(gain > 0%) column absent -> brier_gt0 is None.
    """
    df = pd.DataFrame({
        "actual_gain_pct": [5.0, 15.0],
        "pred_gain_pct": [10.0, 20.0],
        "pred_prob_gt10": [0.9, 0.1],
        "gmp_pct_at_scoring": [10.0, 20.0],
    })
    res = evaluate_cohort(df)
    assert res["brier_gt10"] == pytest.approx(0.81, rel=1e-3)
    assert res["brier_gt0"] is None
    assert "brier_score" not in res
    assert "brier_score_supp" not in res

    out_file = tmp_path / "brier_gt10_report.md"
    generate_evaluation_report(res, res, out_path=out_file)
    content = out_file.read_text(encoding="utf-8")
    assert "0.8100" in content
    assert "not computed" in content
    assert "brier_score" not in content


def test_brier_gt10_supports_p_good_alias():
    """Column alias p_good is also scored strictly against actual_gain_pct > 10.0 under brier_gt10."""
    df = pd.DataFrame({
        "actual_gain_pct": [5.0, 15.0],
        "pred_gain_pct": [10.0, 20.0],
        "p_good": [0.9, 0.1],
    })
    res = evaluate_cohort(df)
    assert res["brier_gt10"] == pytest.approx(0.81, rel=1e-3)
    assert res["brier_gt0"] is None
    assert "brier_score" not in res


def test_brier_gt0_computed_when_dedicated_column_provided(tmp_path):
    """When a dedicated P(gain > 0%) column is provided, brier_gt0 scores against actual_gain_pct > 0.0."""
    for col_name in ("pred_prob_gt0", "prob_gt0", "p_gt0"):
        df = pd.DataFrame({
            "actual_gain_pct": [-2.0, 5.0, 15.0],
            "pred_gain_pct": [1.0, 8.0, 18.0],
            "pred_prob_gt10": [0.1, 0.8, 0.9],
            col_name: [0.2, 0.7, 0.9],
        })
        res = evaluate_cohort(df)
        # brier_gt10: ((0.1-0)^2 + (0.8-0)^2 + (0.9-1)^2) / 3 = (0.01 + 0.64 + 0.01) / 3 = 0.22
        assert res["brier_gt10"] == pytest.approx(0.22, rel=1e-4)
        # brier_gt0: ((0.2-0)^2 + (0.7-1)^2 + (0.9-1)^2) / 3 = (0.04 + 0.09 + 0.01) / 3 = 0.14 / 3
        assert res["brier_gt0"] == pytest.approx(0.14 / 3.0, rel=1e-4)
        assert "brier_score" not in res
        assert "brier_score_supp" not in res

    out_file = tmp_path / "with_gt0_report.md"
    generate_evaluation_report(res, res, out_path=out_file)
    content = out_file.read_text(encoding="utf-8")
    assert "0.2200" in content
    assert f"{(0.14 / 3.0):.4f}" in content


def test_brier_score_row_alignment_with_nans():
    """Brier score calculations must preserve row alignment when probabilities contain NaNs."""
    df = pd.DataFrame({
        "actual_gain_pct": [5.0, 25.0, 15.0],
        "pred_gain_pct": [10.0, 20.0, 12.0],
        "pred_prob_gt10": [0.9, np.nan, 0.1],
        "pred_prob_gt0": [0.8, 0.5, np.nan],
        "gmp_pct_at_scoring": [10.0, 20.0, 12.0],
    })
    res = evaluate_cohort(df)
    assert res["brier_gt10"] == pytest.approx(0.81, rel=1e-3)
    # brier_gt0 aligned on rows 0 (actual=5.0>0 -> 1, p=0.8 -> 0.04) and 1 (actual=25.0>0 -> 1, p=0.5 -> 0.25)
    assert res["brier_gt0"] == pytest.approx(0.145, rel=1e-3)
    assert "brier_score" not in res
    assert "brier_score_supp" not in res


def test_brier_score_missing_probabilities_not_computed(tmp_path):
    """When probabilities are missing or all-NaN, brier_gt10 and brier_gt0 are None and report says 'not computed'."""
    df_all_nan = pd.DataFrame({
        "actual_gain_pct": [5.0, 15.0],
        "pred_gain_pct": [10.0, 20.0],
        "pred_prob_gt10": [np.nan, np.nan],
    })
    res_nan = evaluate_cohort(df_all_nan)
    assert res_nan["brier_gt10"] is None
    assert res_nan["brier_gt0"] is None
    assert "brier_score" not in res_nan
    assert "brier_score_supp" not in res_nan

    df_missing_col = pd.DataFrame({
        "actual_gain_pct": [5.0, 15.0],
        "pred_gain_pct": [10.0, 20.0],
    })
    res_missing = evaluate_cohort(df_missing_col)
    assert res_missing["brier_gt10"] is None
    assert res_missing["brier_gt0"] is None

    out_file = tmp_path / "missing_prob_report.md"
    generate_evaluation_report(res_missing, res_missing, out_path=out_file)
    content = out_file.read_text(encoding="utf-8")
    assert "not computed" in content
    assert "not computable" not in content
    assert "0.1500" not in content


def test_conformal_90_not_computed_when_quantiles_missing_or_partial(tmp_path):
    """Missing/partial/invalid 90% quantiles must yield None and '90% interval: not computed', never reusing 80% half-width."""
    half_w_80 = get_champion_half_width()
    assert half_w_80 == pytest.approx(23.13, rel=1e-3)

    # Case 1: No 90% quantile columns at all
    df_missing = pd.DataFrame({
        "actual_gain_pct": [10.0, 15.0],
        "pred_gain_pct": [12.0, 18.0],
        "pred_prob_gt10": [0.7, 0.8],
    })
    res_missing = evaluate_cohort(df_missing)
    assert res_missing["conformal_coverage_90_pct"] is None
    assert res_missing["conformal_covered_count_90"] is None
    assert res_missing["conformal_wilson_ci_90"] is None
    assert "conformal_coverage_pct" not in res_missing
    assert "conformal_covered_count" not in res_missing
    assert "conformal_wilson_ci" not in res_missing
    assert res_missing["conformal_coverage_80_pct"] == pytest.approx(100.0)
    assert res_missing["conformal_covered_count_80"] == 2

    out_file = tmp_path / "missing_90_report.md"
    generate_evaluation_report(res_missing, res_missing, out_path=out_file)
    content = out_file.read_text(encoding="utf-8")
    assert "90% interval: not computed" in content
    assert "80% Conformal Coverage" in content
    assert "Nominal 80% (conformal_half_width_80)" in content

    # Case 2: Only pred_gain_q05 present (partial column set)
    df_only_q05 = pd.DataFrame({
        "actual_gain_pct": [10.0, 15.0],
        "pred_gain_pct": [12.0, 18.0],
        "pred_gain_q05": [0.0, 5.0],
    })
    res_only_q05 = evaluate_cohort(df_only_q05)
    assert res_only_q05["conformal_coverage_90_pct"] is None
    assert res_only_q05["conformal_covered_count_90"] is None
    assert res_only_q05["conformal_wilson_ci_90"] is None

    # Case 3: Both columns exist, but all bounds invalid (NaN / inf / inverted)
    df_invalid = pd.DataFrame({
        "actual_gain_pct": [10.0, 15.0, 20.0],
        "pred_gain_pct": [12.0, 18.0, 22.0],
        "pred_gain_q05": [np.nan, -np.inf, 30.0],
        "pred_gain_q95": [20.0, 30.0, 10.0],
    })
    res_invalid = evaluate_cohort(df_invalid)
    assert res_invalid["conformal_coverage_90_pct"] is None
    assert res_invalid["conformal_covered_count_90"] is None
    assert res_invalid["conformal_wilson_ci_90"] is None

    # Case 4: Mixed rows where row 1 has NaN quantiles while pred_gain_pct ± 23.13 WOULD cover actual=15.0
    # Proves partial missing rows NEVER fall back to conformal_half_width_80
    df_mixed = pd.DataFrame({
        "actual_gain_pct": [15.0, 15.0],
        "pred_gain_pct": [10.0, 10.0],
        "pred_gain_q05": [-1.0, np.nan],
        "pred_gain_q95": [1.0, np.nan],
    })
    res_mixed = evaluate_cohort(df_mixed)
    assert res_mixed["conformal_covered_count_90"] == 0
    assert res_mixed["conformal_coverage_90_pct"] == pytest.approx(0.0)
    assert res_mixed["conformal_covered_count_80"] == 2
    assert res_mixed["conformal_coverage_80_pct"] == pytest.approx(100.0)


def test_conformal_90_computed_when_real_quantiles_present(tmp_path):
    """Genuine pred_gain_q05 & pred_gain_q95 compute real 90% coverage + Wilson CI distinct from 80% half-width."""
    # Construct 10 rows:
    # - Real 90% quantiles [q05, q95] are wide [-35, +35], covering 9/10 rows (row 9 actual=40 is outside).
    # - 80% half-width around pred_gain_pct=0.0 is [-23.13, +23.13], covering only 5/10 rows.
    actuals = [5.0, -10.0, 15.0, -20.0, 10.0, 25.0, -25.0, 30.0, -30.0, 40.0]
    df = pd.DataFrame({
        "actual_gain_pct": actuals,
        "pred_gain_pct": [0.0] * 10,
        "pred_gain_q05": [-35.0] * 10,
        "pred_gain_q95": [35.0] * 10,
        "pred_prob_gt10": [0.5] * 10,
    })
    res = evaluate_cohort(df)
    assert res["conformal_covered_count_90"] == 9
    assert res["conformal_coverage_90_pct"] == pytest.approx(90.0)
    exp_low_90, exp_high_90 = compute_wilson_score_interval(9, 10)
    assert res["conformal_wilson_ci_90"] == pytest.approx((exp_low_90, exp_high_90))

    # 80% coverage uses nominal conformal_half_width_80 (~23.13) -> covers 5/10 rows
    assert res["conformal_covered_count_80"] == 5
    assert res["conformal_coverage_80_pct"] == pytest.approx(50.0)

    out_file = tmp_path / "real_90_report.md"
    generate_evaluation_report(res, res, out_path=out_file)
    content = out_file.read_text(encoding="utf-8")
    assert "90.0% (9/10)" in content
    assert "50.0% (5/10)" in content
    assert "90% interval: not computed" not in content


def test_evaluate_cohort_zero_gmp_does_not_crash(tmp_path):
    """Cohort evaluation with 0 GMP rows must compute valid metrics and not crash in markdown report."""
    df = pd.DataFrame({
        "actual_gain_pct": [5.0, 15.0],
        "pred_gain_pct": [6.0, 14.0],
        "pred_prob_gt10": [0.2, 0.8],
        "gmp_pct_at_scoring": [np.nan, None],
        "company": ["Corp A", "Corp B"],
        "listing_date": ["2026-11-01", "2026-11-02"],
    })
    res = evaluate_cohort(df)
    assert res["n_gmp"] == 0

    out_file = tmp_path / "zero_gmp_report.md"
    generate_evaluation_report(res, res, out_path=out_file)
    assert out_file.exists()
    content = out_file.read_text(encoding="utf-8")
    assert "GMP MAE" in content
    assert "n/a" in content
    assert "90% interval: not computed" in content
    assert "not computed" in content


def test_core_cohort_filters_low_confidence():
    """Core Cohort excludes rows with confidence == 'LOW' via column or features_snapshot_json."""
    row_explicit_low = pd.Series({"confidence": "LOW", "company": "Corp Low"})
    assert is_low_confidence_row(row_explicit_low) is True

    row_explicit_normal = pd.Series({"confidence": "NORMAL", "company": "Corp Normal"})
    assert is_low_confidence_row(row_explicit_normal) is False

    # Out of range issue size (Jio Platforms)
    row_jio = pd.Series({
        "company": "Jio Platforms Limited",
        "features_snapshot_json": '{"issue_size_cr": 30213.0}',
    })
    assert is_low_confidence_row(row_jio) is True

    # Subscription out of range (BLS Polymers: sub_total = 241.22 > 219.14)
    row_bls = pd.Series({
        "company": "BLS Polymers",
        "features_snapshot_json": '{"issue_size_cr": 255.0, "sub_total": 241.22}',
    })
    assert is_low_confidence_row(row_bls) is True
