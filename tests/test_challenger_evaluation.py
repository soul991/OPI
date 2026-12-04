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


def _make_synthetic_ipo_row(idx: int, company: str, listing_date_str: str, *, gain_override: float | None = None) -> dict:
    """Create a deterministic, model-compatible synthetic IPO row."""
    sectors = [
        "IT & Technology",
        "Industrial & Manufacturing",
        "Healthcare & Pharma",
        "Financial Services",
        "Consumer & Retail",
    ]
    exchanges = ["BOTH", "NSE", "BSE"]
    ld_ts = pd.Timestamp(listing_date_str)
    open_ts = ld_ts - pd.Timedelta(days=6)
    close_ts = ld_ts - pd.Timedelta(days=4)

    issue_price = 100.0 + (idx % 10) * 45.0
    issue_size_cr = 200.0 + (idx % 14) * 150.0
    fresh_pct = 60.0 if idx % 2 == 0 else 100.0
    ofs_pct = 100.0 - fresh_pct
    sub_qib = round(1.5 + (idx % 11) * 7.5, 2)
    sub_nii = round(1.2 + (idx % 9) * 5.0, 2)
    sub_retail = round(0.9 + (idx % 8) * 2.5, 2)
    sub_total = round(0.5 * sub_qib + 0.15 * sub_nii + 0.35 * sub_retail, 2)
    gmp_pct = round(-8.0 + (idx % 14) * 4.5, 2)
    if gain_override is not None:
        gain = gain_override
    else:
        gain = round(0.75 * gmp_pct + 0.15 * sub_total + ((idx % 7) - 3) * 4.5, 2)
    listing_price = round(issue_price * (1.0 + gain / 100.0), 2)

    return {
        "company": company,
        "sector": sectors[idx % len(sectors)],
        "exchange": exchanges[idx % len(exchanges)],
        "open_date": open_ts.strftime("%Y-%m-%d"),
        "close_date": close_ts.strftime("%Y-%m-%d"),
        "listing_date": ld_ts.strftime("%Y-%m-%d"),
        "issue_price": issue_price,
        "issue_size_cr": issue_size_cr,
        "fresh_issue_pct": fresh_pct,
        "ofs_pct": ofs_pct,
        "lot_size": 25 + (idx % 5) * 15,
        "sub_qib": sub_qib,
        "sub_nii": sub_nii,
        "sub_retail": sub_retail,
        "sub_total": sub_total,
        "pe_ratio": round(15.0 + (idx % 10) * 4.0, 2),
        "peer_median_pe": round(18.0 + (idx % 8) * 3.5, 2),
        "roe": round(12.0 + (idx % 6) * 2.5, 2),
        "roce": round(14.0 + (idx % 6) * 2.5, 2),
        "debt_equity": round(0.1 + (idx % 5) * 0.25, 2),
        "revenue_growth_pct": round(10.0 + (idx % 7) * 5.0, 2),
        "pat_margin_pct": round(6.0 + (idx % 5) * 3.0, 2),
        "gmp_pct": gmp_pct,
        "nifty_30d_return": round(-2.0 + (idx % 9) * 0.8, 2),
        "india_vix": round(12.0 + (idx % 6) * 1.4, 2),
        "recent_ipo_avg_gain": round(8.0 + (idx % 8) * 2.0, 2),
        "listing_price": listing_price,
        "listing_gain_pct": gain,
        "label_good": int(gain > 10.0),
        "source_urls": "https://example.com/synthetic-ipo",
        "notes": "synthetic test row",
        "year": int(ld_ts.year),
        "gmp_status": "OBSERVED",
    }


def _build_synthetic_challenger_fixture(tmp_path: Path) -> dict:
    """Create isolated synthetic master, holdout, and registry fixtures in tmp_path."""
    rows = []
    holdout_rows = []
    idx = 0

    # 70 pre-cutoff training rows (<= 2025-05-28, including exact boundary 2025-05-28)
    train_start = pd.Timestamp("2023-06-01")
    for k in range(69):
        d = (train_start + pd.Timedelta(days=k * 10)).strftime("%Y-%m-%d")
        rows.append(_make_synthetic_ipo_row(idx, f"TrainCo {k:02d} Limited", d))
        idx += 1
    rows.append(_make_synthetic_ipo_row(idx, "TrainBoundary Co Limited", "2025-05-28"))
    idx += 1

    # 10 post-cutoff rows in (2025-05-28, 2025-07-15] (including exact 2025-07-15 boundary)
    bucket_a_dates = [
        "2025-06-05", "2025-06-12", "2025-06-19", "2025-06-26", "2025-07-01",
        "2025-07-03", "2025-07-06", "2025-07-09", "2025-07-12", "2025-07-15",
    ]
    for k, d in enumerate(bucket_a_dates):
        rows.append(_make_synthetic_ipo_row(idx, f"PostEarlyCo {k:02d} Limited", d))
        idx += 1

    # 15 post-cutoff rows in (2025-07-15, 2026-10-20] across multiple quarters
    bucket_b_dates = [
        "2025-07-22", "2025-08-14", "2025-09-18",
        "2025-10-10", "2025-11-12", "2025-12-15",
        "2026-01-20", "2026-02-18", "2026-03-25",
        "2026-04-22", "2026-05-20", "2026-06-24",
        "2026-07-28", "2026-09-16", "2026-10-20",
    ]
    for k, d in enumerate(bucket_b_dates):
        rows.append(_make_synthetic_ipo_row(idx, f"PostMidCo {k:02d} Limited", d))
        idx += 1

    # 12 post-cutoff rows in (2026-10-20, 2026-11-04] (< 20 for fail-closed check)
    bucket_c_dates = [
        "2026-10-21", "2026-10-22", "2026-10-23", "2026-10-24",
        "2026-10-25", "2026-10-27", "2026-10-28", "2026-10-29",
        "2026-10-30", "2026-11-01", "2026-11-02", "2026-11-03",
    ]
    for k, d in enumerate(bucket_c_dates):
        rows.append(_make_synthetic_ipo_row(idx, f"PostLateCo {k:02d} Limited", d))
        idx += 1

    # 15 holdout rows spanning post-cutoff dates (poisoned target 999.0 to catch leakage)
    holdout_dates = [
        "2025-06-10", "2025-07-18", "2025-08-25", "2025-09-30", "2025-10-28",
        "2025-11-26", "2025-12-22", "2026-01-28", "2026-02-25", "2026-03-30",
        "2026-04-28", "2026-05-28", "2026-06-30", "2026-08-18", "2026-09-24",
    ]
    for k, d in enumerate(holdout_dates):
        comp_master = "HoldoutSuffix Co Limited" if k == 0 else f"HoldoutCo {k:02d} Limited"
        comp_holdout = "HoldoutSuffix Co Ltd" if k == 0 else comp_master
        m_row = _make_synthetic_ipo_row(idx, comp_master, d, gain_override=999.0)
        rows.append(m_row)
        h_row = dict(m_row, company=comp_holdout)
        holdout_rows.append(h_row)
        idx += 1

    master_path = tmp_path / "synthetic_ipo_master.csv"
    holdout_path = tmp_path / "synthetic_ipo_holdout_test.csv"
    pd.DataFrame(rows).to_csv(master_path, index=False)
    pd.DataFrame(holdout_rows).drop(columns=["year", "gmp_status"]).to_csv(holdout_path, index=False)

    reg_path = _write_temp_registry(
        tmp_path, half_width_80=23.13, training_window="2010-01-04 to 2025-05-28"
    )
    holdout_keys = {
        (normalize_company_name(r["company"]), r["listing_date"]) for r in holdout_rows
    }
    return {
        "master_path": master_path,
        "holdout_path": holdout_path,
        "registry_path": reg_path,
        "holdout_keys": holdout_keys,
        "n_holdout": len(holdout_rows),
        "n_post_champ": len(bucket_a_dates) + len(bucket_b_dates) + len(bucket_c_dates),
        "n_post_jul15": len(bucket_b_dates) + len(bucket_c_dates),
        "n_post_oct20": len(bucket_c_dates),
    }


@pytest.mark.parametrize("rolling", [False, True])
@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_challenger_eval_no_window_leakage_strictly_past_cutoffs(tmp_path: Path, rolling: bool):
    """D-140 leakage check: Champion and Challenger are never evaluated on or before their own training end dates."""
    fx = _build_synthetic_challenger_fixture(tmp_path)
    res = run_challenger_comparison(
        fx["master_path"],
        rolling=rolling,
        holdout_path=fx["holdout_path"],
        registry_path=fx["registry_path"],
    )

    if rolling:
        assert sum(f["n"] for f in res["fold_audit"]) == 37
        assert all(f["n"] < 20 and f["status"] == "not evaluated" for f in res["fold_audit"])
        assert res["n_eval"] == 0 and not res["evaluated_rows"]
        return
    assert res["status"] in ("PROMOTE_ELIGIBLE", "DO NOT PROMOTE")
    assert res["n_eval"] == fx["n_post_champ"] == 37
    assert res["n_champ_post_cutoff"] == 37
    assert res["n_chall_post_cutoff"] == 37
    assert res["n_intersection"] == 37
    assert res["holdout_excluded_count"] == fx["n_holdout"] == 15
    assert res["champ_train_end"] == "2025-05-28"

    evaluated = res["evaluated_rows"]
    assert len(evaluated) == 37
    holdout_keys = fx["holdout_keys"]

    for row in evaluated:
        assert row["listing_date"] > "2025-05-28", f"Champion window leaked on {row}"
        key = (normalize_company_name(row["company"]), row["listing_date"])
        assert key not in holdout_keys, f"Holdout row leaked into evaluation: {row}"

    folds = res["fold_audit"]
    assert len(folds) >= (4 if rolling else 1)
    for fold in folds:
        assert fold["eval_min_date"] > fold["champ_train_end"]
        assert fold["eval_min_date"] > fold["train_max_date"]
        assert fold["train_max_date"] < fold["eval_min_date"]


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_challenger_eval_fails_closed_on_missing_champion_training_window(tmp_path: Path):
    """If active champion lacks a parseable training_window, fail closed rather than leaking."""
    reg_path = _write_temp_registry(tmp_path, training_window="invalid-window")
    with pytest.raises(ValueError, match="training_window"):
        run_challenger_comparison(MASTER_PATH, rolling=False, registry_path=reg_path)


@pytest.mark.parametrize("rolling", [False, True])
@pytest.mark.usefixtures("synthetic_verified_cohort")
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


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_holdout_isolation_requires_existing_holdout_file(tmp_path: Path):
    """Missing holdout file must fail closed (FileNotFoundError), never silently evaluate holdout."""
    with pytest.raises(FileNotFoundError, match="Holdout"):
        run_challenger_comparison(
            MASTER_PATH,
            rolling=False,
            holdout_path=tmp_path / "missing_holdout.csv",
        )


@pytest.mark.usefixtures("synthetic_verified_cohort")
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


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_challenger_conformal_reports_not_computed_when_uncalibrated(tmp_path: Path):
    """When Challenger cannot calibrate a conformal half-width, report 'not computed' and fail closed."""
    res = run_challenger_comparison(MASTER_PATH, rolling=False, calibrate_conformal=False)
    assert res["chall_half_width"] == "not computed"
    assert res["chall_cov"] == "not computed"
    assert res["eligible_for_review"] is False


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_same_rows_intersection_reported_when_cutoffs_differ(tmp_path: Path):
    """When Challenger trains later than Champion, both are compared strictly on the intersected post-cutoff rows."""
    fx = _build_synthetic_challenger_fixture(tmp_path)
    res = run_challenger_comparison(
        fx["master_path"],
        rolling=False,
        holdout_path=fx["holdout_path"],
        registry_path=fx["registry_path"],
        challenger_train_end="2025-07-15",
    )
    assert res["champ_train_end"] == "2025-05-28"
    assert res["chall_train_end"] == "2025-07-15"
    # Champion alone has 37 post-cutoff rows, but intersection past 2025-07-15 is 27
    assert res["n_champ_post_cutoff"] == 37
    assert res["n_eval"] == res["n_intersection"] == res["n_chall_post_cutoff"] == 27
    assert 20 <= res["n_eval"] < 37
    assert all(r["listing_date"] > "2025-07-15" for r in res["evaluated_rows"])

    report_path = tmp_path / "intersection_report.md"
    run_challenger_comparison(
        fx["master_path"],
        rolling=False,
        holdout_path=fx["holdout_path"],
        registry_path=fx["registry_path"],
        challenger_train_end="2025-07-15",
        report_path=report_path,
    )
    md = report_path.read_text(encoding="utf-8")
    assert f"n={res['n_eval']}" in md


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_same_rows_intersection_drops_nan_prediction_from_both(tmp_path: Path, monkeypatch):
    """If either Champion or Challenger fails/returns NaN on rows, both compare on the strict intersection."""
    import scripts.retrain_challenger as rc

    fx = _build_synthetic_challenger_fixture(tmp_path)
    orig_predict = rc._predict_bundle
    call_counter = {"n": 0}
    dropped_companies = []

    def flaky_predict(eval_df, reg, prob_model, levels, feature_cols=None):
        p_g, p_c, valid = orig_predict(eval_df, reg, prob_model, levels, feature_cols)
        call_counter["n"] += 1
        valid = valid.copy()
        if call_counter["n"] == 1:
            dropped_companies.extend(eval_df.iloc[:3]["company"].tolist())
            valid[:3] = False
        elif call_counter["n"] == 2:
            dropped_companies.extend(eval_df.iloc[-2:]["company"].tolist())
            valid[-2:] = False
        return p_g, p_c, valid

    monkeypatch.setattr(rc, "_predict_bundle", flaky_predict)
    res = run_challenger_comparison(
        fx["master_path"],
        rolling=False,
        holdout_path=fx["holdout_path"],
        registry_path=fx["registry_path"],
    )
    assert res["n_eval"] == 32
    assert res["n_intersection"] == 32
    assert len(res["evaluated_rows"]) == 32
    eval_names = {r["company"] for r in res["evaluated_rows"]}
    for dropped in dropped_companies:
        assert dropped not in eval_names


@pytest.mark.parametrize(
    ("cutoff", "expected_n"),
    [
        ("2026-10-20", 12),
        ("2026-11-04", 0),
    ],
)
@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_insufficient_post_cutoff_data_fails_closed(tmp_path: Path, cutoff: str, expected_n: int):
    """D-140: Cohorts smaller than 20 rows must fail closed with 'insufficient data (n=...)' and never lower thresholds."""
    fx = _build_synthetic_challenger_fixture(tmp_path)
    report_path = tmp_path / f"report_{expected_n}.md"
    res = run_challenger_comparison(
        fx["master_path"],
        rolling=False,
        holdout_path=fx["holdout_path"],
        registry_path=fx["registry_path"],
        challenger_train_end=cutoff,
        report_path=report_path,
    )
    assert res["fold_audit"][0]["n"] == expected_n
    assert res["fold_audit"][0]["status"] == "not evaluated"
    assert res["n_eval"] == 0
    assert res["eligible_for_review"] is False
    assert res["status"] == "insufficient data (n=0)"
    md = report_path.read_text(encoding="utf-8")
    assert "insufficient data (n=0)" in md
    assert "DO NOT PROMOTE" in md
    if expected_n == 0:
        assert res["mae_champ"] == "not computed"
        assert res["mae_challenger"] == "not computed"
        assert res["chall_half_width"] == "not computed"
        assert res["chall_cov"] == "not computed"
