"""Tests for D-140: leak-free, holdout-isolated challenger evaluation in scripts/retrain_challenger.py."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from opi.discover import normalize_company_name
from scripts.retrain_challenger import run_challenger_comparison

ROOT = Path(__file__).resolve().parents[1]
MASTER_PATH = ROOT / "data" / "ipo_master.csv"
HOLDOUT_PATH = ROOT / "data" / "ipo_holdout_test.csv"
REGISTRY_PATH = ROOT / "model" / "registry.json"


def _holdout_key_set() -> set[tuple[str, str]]:
    h_df = pd.read_csv(HOLDOUT_PATH, parse_dates=["listing_date"])
    return set(
        zip(
            h_df["company"].astype(str).apply(normalize_company_name),
            h_df["listing_date"].dt.strftime("%Y-%m-%d"),
        )
    )


def _write_temp_registry(tmp_path: Path, half_width_80: float = 23.13, training_window: str = "2010-01-04 to 2025-05-28") -> Path:
    reg = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    champ = reg["active_champion"]
    reg["models"][champ]["conformal_half_width_80"] = half_width_80
    reg["models"][champ]["training_window"] = training_window
    out = tmp_path / "registry.json"
    out.write_text(json.dumps(reg, indent=2), encoding="utf-8")
    return out


@pytest.mark.parametrize("rolling", [False, True])
def test_challenger_eval_no_window_leakage_strictly_past_cutoffs(rolling: bool):
    """D-140 leakage check: Champion and Challenger are never evaluated on or before their own training end dates."""
    res = run_challenger_comparison(MASTER_PATH, rolling=rolling)

    assert res["status"] == "DO NOT PROMOTE" or res["status"].startswith(("PROMOTE", "DO NOT PROMOTE", "insufficient"))
    assert res["n_eval"] == 53
    assert res["n_champ_post_cutoff"] == 53
    assert res["n_chall_post_cutoff"] == 53
    assert res["n_intersection"] == 53
    assert res["holdout_excluded_count"] == 149
    assert res["champ_train_end"] == "2025-05-28"

    evaluated = res["evaluated_rows"]
    assert len(evaluated) == 53
    holdout_keys = _holdout_key_set()

    for row in evaluated:
        assert row["listing_date"] > "2025-05-28", f"Champion window leaked on {row}"
        key = (normalize_company_name(row["company"]), row["listing_date"])
        assert key not in holdout_keys, f"Holdout row leaked into evaluation: {row}"

    folds = res["fold_audit"]
    assert len(folds) >= 1
    for fold in folds:
        assert fold["eval_min_date"] > fold["champ_train_end"]
        assert fold["eval_min_date"] > fold["train_max_date"]
        assert fold["train_max_date"] < fold["eval_min_date"]


def test_challenger_eval_fails_closed_on_missing_champion_training_window(tmp_path: Path):
    """If active champion lacks a parseable training_window, fail closed rather than leaking."""
    reg_path = _write_temp_registry(tmp_path, training_window="invalid-window")
    with pytest.raises(ValueError, match="training_window"):
        run_challenger_comparison(MASTER_PATH, rolling=False, registry_path=reg_path)


@pytest.mark.parametrize("rolling", [False, True])
def test_holdout_isolation_invariant_to_poisoned_holdout_targets(tmp_path: Path, rolling: bool):
    """D-140 holdout isolation: corrupting every holdout row in master must leave metrics unchanged."""
    clean_res = run_challenger_comparison(MASTER_PATH, rolling=rolling)

    df = pd.read_csv(MASTER_PATH)
    df["_dt"] = pd.to_datetime(df["listing_date"], errors="coerce").dt.strftime("%Y-%m-%d")
    holdout_keys = _holdout_key_set()
    mask = [
        (normalize_company_name(r["company"]), r["_dt"]) in holdout_keys
        for _, r in df.iterrows()
    ]
    assert sum(mask) == 149
    df.loc[mask, "listing_gain_pct"] = 9999.0
    df = df.drop(columns=["_dt"])

    poison_master = tmp_path / "ipo_master_poison.csv"
    df.to_csv(poison_master, index=False)

    poison_res = run_challenger_comparison(poison_master, rolling=rolling)

    for key in (
        "n_eval",
        "holdout_excluded_count",
        "mae_champ",
        "mae_challenger",
        "point_diff",
        "ece_champ",
        "ece_challenger",
        "brier_champ",
        "brier_challenger",
        "auc_champ",
        "auc_challenger",
        "champ_cov",
        "chall_cov",
        "chall_half_width",
        "evaluated_rows",
    ):
        assert poison_res[key] == clean_res[key], f"Holdout poison altered '{key}'"


def test_holdout_isolation_requires_existing_holdout_file(tmp_path: Path):
    """Missing holdout file must fail closed (FileNotFoundError), never silently evaluate holdout."""
    with pytest.raises(FileNotFoundError, match="Holdout"):
        run_challenger_comparison(
            MASTER_PATH,
            rolling=False,
            holdout_path=tmp_path / "missing_holdout.csv",
        )


def test_challenger_uses_own_conformal_half_width_not_champion(tmp_path: Path):
    """D-140: Challenger computes its own calibration conformal width, completely independent of Champion's."""
    (tmp_path / "tiny").mkdir(exist_ok=True)
    reg_tiny = _write_temp_registry(tmp_path / "tiny", half_width_80=0.01)
    (tmp_path / "huge").mkdir(exist_ok=True)
    reg_huge = _write_temp_registry(tmp_path / "huge", half_width_80=99.0)

    res_tiny = run_challenger_comparison(MASTER_PATH, rolling=False, registry_path=reg_tiny)
    res_huge = run_challenger_comparison(MASTER_PATH, rolling=False, registry_path=reg_huge)

    assert res_tiny["champ_half_width"] == pytest.approx(0.01)
    assert res_huge["champ_half_width"] == pytest.approx(99.0)
    assert res_tiny["champ_cov"] < 0.1
    assert res_huge["champ_cov"] == pytest.approx(1.0)

    # Challenger's own quantile & coverage must be identical regardless of Champion's half-width
    assert res_tiny["chall_half_width"] == pytest.approx(res_huge["chall_half_width"])
    assert res_tiny["chall_half_width"] != pytest.approx(23.13)
    assert res_tiny["chall_cov"] == pytest.approx(res_huge["chall_cov"])


def test_challenger_conformal_reports_not_computed_when_uncalibrated(tmp_path: Path):
    """When Challenger cannot calibrate a conformal half-width, report 'not computed' and fail closed."""
    res = run_challenger_comparison(MASTER_PATH, rolling=False, calibrate_conformal=False)
    assert res["chall_half_width"] == "not computed"
    assert res["chall_cov"] == "not computed"
    assert res["eligible_for_review"] is False


def test_same_rows_intersection_reported_when_cutoffs_differ(tmp_path: Path):
    """When Challenger trains later than Champion, both are compared strictly on the intersected post-cutoff rows."""
    res = run_challenger_comparison(
        MASTER_PATH,
        rolling=False,
        challenger_train_end="2025-07-15",
    )
    assert res["champ_train_end"] == "2025-05-28"
    assert res["chall_train_end"] == "2025-07-15"
    # Champion alone would have 53 post-cutoff rows, but intersection past 2025-07-15 is smaller
    assert res["n_champ_post_cutoff"] == 53
    assert res["n_eval"] == res["n_intersection"] == res["n_chall_post_cutoff"]
    assert 20 <= res["n_eval"] < 53
    assert all(r["listing_date"] > "2025-07-15" for r in res["evaluated_rows"])

    report_path = tmp_path / "intersection_report.md"
    run_challenger_comparison(
        MASTER_PATH,
        rolling=False,
        challenger_train_end="2025-07-15",
        report_path=report_path,
    )
    md = report_path.read_text(encoding="utf-8")
    assert f"n={res['n_eval']}" in md


def test_same_rows_intersection_drops_nan_prediction_from_both(monkeypatch):
    """If either Champion or Challenger fails/returns NaN on rows, both compare on the strict intersection."""
    import scripts.retrain_challenger as rc

    orig_predict = rc._predict_bundle
    call_counter = {"n": 0}

    def flaky_predict(eval_df, reg, prob_model, levels, feature_cols=None):
        p_g, p_c, valid = orig_predict(eval_df, reg, prob_model, levels, feature_cols)
        call_counter["n"] += 1
        if call_counter["n"] == 1:
            valid = valid.copy()
            valid[:3] = False
        return p_g, p_c, valid

    monkeypatch.setattr(rc, "_predict_bundle", flaky_predict)
    res = run_challenger_comparison(MASTER_PATH, rolling=False)
    assert res["n_eval"] == 50
    assert res["n_intersection"] == 50
    assert len(res["evaluated_rows"]) == 50


@pytest.mark.parametrize(
    ("cutoff", "expected_n"),
    [
        ("2026-10-20", 12),
        ("2026-11-04", 0),
    ],
)
def test_insufficient_post_cutoff_data_fails_closed(tmp_path: Path, cutoff: str, expected_n: int):
    """D-140: Cohorts smaller than 20 rows must fail closed with 'insufficient data (n=...)' and never lower thresholds."""
    report_path = tmp_path / f"report_{expected_n}.md"
    res = run_challenger_comparison(
        MASTER_PATH,
        rolling=False,
        challenger_train_end=cutoff,
        report_path=report_path,
    )
    assert res["n_eval"] == expected_n
    assert res["eligible_for_review"] is False
    assert res["status"] == f"insufficient data (n={expected_n})"
    md = report_path.read_text(encoding="utf-8")
    assert f"insufficient data (n={expected_n})" in md
    assert "DO NOT PROMOTE" in md
    if expected_n == 0:
        assert res["mae_champ"] == "not computed"
        assert res["mae_challenger"] == "not computed"
        assert res["chall_half_width"] == "not computed"
        assert res["chall_cov"] == "not computed"
