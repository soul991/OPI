"""Unit tests for n=30 prospective final evaluation and claim governance (D-060)."""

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
    is_low_confidence_row,
    TARGET_SAMPLE_SIZE,
)

ROOT_DIR = Path(__file__).resolve().parents[1]
FIXTURE_PATH = ROOT_DIR / "tests" / "fixtures" / "synthetic_n30_prediction_log.csv"


def test_final_evaluation_not_ready_below_30(capsys):
    """When n < 30 on real prediction_log.csv, final_evaluation.py prints NOT_READY and exits 0."""
    res = subprocess.run(
        [sys.executable, str(ROOT_DIR / "scripts" / "final_evaluation.py")],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0
    assert "NOT_READY" in res.stdout
    assert "of 30)" in res.stdout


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
    # Case 1: CI includes zero -> statistically indistinguishable
    m_err_tie = np.array([5.0, 6.0, 7.0, 8.0])
    g_err_tie = np.array([6.0, 5.0, 8.0, 7.0])
    df_tie = pd.DataFrame({
        "actual_gain_pct": [10.0, 20.0, 30.0, 40.0],
        "pred_gain_pct": [10.0 + e for e in m_err_tie],
        "gmp_pct_at_scoring": [10.0 + e for e in g_err_tie],
        "pred_gain_q05": [5.0]*4,
        "pred_gain_q95": [45.0]*4,
        "pred_prob_gt10": [0.8]*4,
    })
    res_tie = evaluate_cohort(df_tie)
    assert res_tie["wording"] == "statistically indistinguishable"
    assert "statistically indistinguishable" in res_tie["verdict_claim"]
    assert "statistically outperformed" not in res_tie["verdict_claim"]


def test_full_evaluation_on_synthetic_fixture(tmp_path):
    """Verify full evaluation execution against the synthetic 30-row fixture."""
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
    assert "Full Cohort (n = 30)" in report_text
    assert "Core Cohort (n = 28)" in report_text
    assert "Model MAE" in report_text
    assert "GMP MAE" in report_text
    assert "Wilson CI" in report_text
    assert "95% Bootstrap CI" in report_text
    assert "Supplementary (matches model definition; not preregistered)" in report_text
    assert "80% Conformal Coverage" in report_text


def test_brier_score_evaluates_against_preregistered_gain_gt_0():
    """Brier score per Phase 13 preregistration is evaluated against actual_gain_pct > 0.0."""
    df = pd.DataFrame({
        "actual_gain_pct": [5.0, 15.0],
        "pred_gain_pct": [10.0, 20.0],
        "pred_prob_gt10": [0.9, 0.1],
        "gmp_pct_at_scoring": [10.0, 20.0],
    })
    res = evaluate_cohort(df)
    assert res["brier_score"] == pytest.approx(0.41, rel=1e-3)


def test_supplementary_brier_score_evaluates_against_gain_gt_10():
    """Supplementary Brier score evaluates against actual_gain_pct > 10.0."""
    df = pd.DataFrame({
        "actual_gain_pct": [5.0, 15.0],
        "pred_gain_pct": [10.0, 20.0],
        "pred_prob_gt10": [0.9, 0.1],
        "gmp_pct_at_scoring": [10.0, 20.0],
    })
    res = evaluate_cohort(df)
    assert res["brier_score_supp"] == pytest.approx(0.81, rel=1e-3)


def test_brier_score_evaluates_against_gain_gt_10():
    """Compatibility alias for DEFECTS.md D-122 test check."""
    test_supplementary_brier_score_evaluates_against_gain_gt_10()


def test_primary_and_supplementary_brier_hand_computed_tworow():
    """Hand-computed 2-row example verifying both primary and supplementary Brier scores.
    
    Row 1: actual=5.0, prob=0.9
      - primary: actual > 0 is True (y=1), (0.9 - 1.0)^2 = 0.01
      - supplementary: actual > 10 is False (y=0), (0.9 - 0.0)^2 = 0.81
    Row 2: actual=15.0, prob=0.1
      - primary: actual > 0 is True (y=1), (0.1 - 1.0)^2 = 0.81
      - supplementary: actual > 10 is True (y=1), (0.1 - 1.0)^2 = 0.81
    Primary mean: (0.01 + 0.81)/2 = 0.41
    Supplementary mean: (0.81 + 0.81)/2 = 0.81
    """
    df = pd.DataFrame({
        "actual_gain_pct": [5.0, 15.0],
        "pred_gain_pct": [10.0, 20.0],
        "pred_prob_gt10": [0.9, 0.1],
        "gmp_pct_at_scoring": [10.0, 20.0],
    })
    res = evaluate_cohort(df)
    assert res["brier_score"] == pytest.approx(0.41, rel=1e-3)
    assert res["brier_score_supp"] == pytest.approx(0.81, rel=1e-3)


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


def test_brier_score_row_alignment_with_nans():
    """Brier score calculation must preserve row alignment when probabilities contain NaNs."""
    df = pd.DataFrame({
        "actual_gain_pct": [5.0, 25.0, 15.0],
        "pred_gain_pct": [10.0, 20.0, 12.0],
        "pred_prob_gt10": [0.9, np.nan, 0.1],
        "gmp_pct_at_scoring": [10.0, 20.0, 12.0],
    })
    res = evaluate_cohort(df)
    assert res["brier_score"] == pytest.approx(0.41, rel=1e-3)
    assert res["brier_score_supp"] == pytest.approx(0.81, rel=1e-3)


def test_brier_score_missing_probabilities_not_computable(tmp_path):
    """When probabilities are missing/all-NaN, Brier score is not computable (no fabricated numbers)."""
    df = pd.DataFrame({
        "actual_gain_pct": [5.0, 15.0],
        "pred_gain_pct": [10.0, 20.0],
        "pred_prob_gt10": [np.nan, np.nan],
    })
    res = evaluate_cohort(df)
    assert res["brier_score"] is None
    assert res["brier_score_supp"] is None

    out_file = tmp_path / "missing_prob_report.md"
    generate_evaluation_report(res, res, out_path=out_file)
    content = out_file.read_text(encoding="utf-8")
    assert "not computable" in content
    assert "0.1500" not in content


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

