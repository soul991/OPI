"""Audit regression tests for opi/retrain.py::evaluate_shadow_promotions (D-140 / Phase 33).

Covers fail-closed hardening:
1. Active champion training_window cutoff enforcement (max(champ_t_end, cand_t_end)).
2. Missing or unparseable training_window on champion or candidate fails closed (0 pairs / NOT_ENOUGH_PAIRS).
3. Missing, 'not computed', non-positive, or non-finite conformal_half_width_80 on candidate fails closed (KEEP, never borrows 23.13).
4. Missing holdout_path raises FileNotFoundError; normalized holdout date formats exclude holdout rows.
5. NaN/empty/unparseable listing_date, empty/timezone-crossed scored_at, and duplicate candidate rows are rejected cleanly.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd
import pytest

from opi.retrain import evaluate_shadow_promotions


_SENTINEL = object()


def _make_artifact(tmp_path: Path, model_id: str) -> Dict[str, str]:
    art = tmp_path / f"{model_id}.joblib"
    payload = f"audit-artifact-{model_id}".encode("utf-8")
    art.write_bytes(payload)
    return {
        "artifact_path": str(art),
        "sha256": hashlib.sha256(payload).hexdigest(),
    }


def _write_holdout(tmp_path: Path, rows: List[Dict[str, Any]] | None = None) -> Path:
    h_path = tmp_path / "holdout.csv"
    df = pd.DataFrame(rows if rows is not None else [], columns=["company", "listing_date"])
    df.to_csv(h_path, index=False)
    return h_path


def _seed_pairs(
    mv_path: Path,
    pl_path: Path,
    n_pairs: int = 25,
    start_day: int = 1,
    cand_pred: float = 21.0,
    champ_pred: float = 25.0,
    actual: float = 20.0,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    mv_rows: list[dict[str, Any]] = []
    pl_rows: list[dict[str, Any]] = []
    for i in range(n_pairs):
        co = f"AuditCo_{i}"
        ld = f"2026-11-{start_day + i:02d}"
        sa = "2026-10-31T10:00:00+05:30"
        mv_rows.append(
            {
                "scored_at": sa,
                "company": co,
                "listing_date": ld,
                "model_version": "v4.0.0-champion",
                "role": "champion",
                "pred_gain_pct": champ_pred,
                "pred_prob_gt10": 0.60,
                "backfilled": False,
            }
        )
        mv_rows.append(
            {
                "scored_at": sa,
                "company": co,
                "listing_date": ld,
                "model_version": "v4.1.0-202611",
                "role": "shadow",
                "pred_gain_pct": cand_pred,
                "pred_prob_gt10": 0.90,
                "backfilled": False,
            }
        )
        pl_rows.append(
            {
                "scored_at": sa,
                "company": co,
                "listing_date": ld,
                "status": "FORWARD",
                "actual_gain_pct": actual,
                "pred_gain_pct": champ_pred,
                "pred_prob_gt10": 0.60,
                "notes": "",
            }
        )
    pd.DataFrame(mv_rows).to_csv(mv_path, index=False)
    pd.DataFrame(pl_rows).to_csv(pl_path, index=False)
    return mv_rows, pl_rows


def _write_registry(
    r_path: Path,
    tmp_path: Path,
    champ_window: Any = "2010-01-01 to 2025-05-28",
    cand_window: Any = "2010-01-01 to 2026-10-01",
    champ_hw: Any = 23.13,
    cand_hw: Any = 15.0,
) -> None:
    champ_entry: Dict[str, Any] = {
        "model_version": "v4.0.0-champion",
        "champion": True,
        "role": "champion",
        **_make_artifact(tmp_path, "v4.0.0-champion"),
    }
    if champ_window is not _SENTINEL:
        champ_entry["training_window"] = champ_window
    if champ_hw is not _SENTINEL:
        champ_entry["conformal_half_width_80"] = champ_hw

    cand_entry: Dict[str, Any] = {
        "model_version": "v4.1.0-202611",
        "champion": False,
        "role": "shadow",
        **_make_artifact(tmp_path, "v4.1.0-202611"),
    }
    if cand_window is not _SENTINEL:
        cand_entry["training_window"] = cand_window
    if cand_hw is not _SENTINEL:
        cand_entry["conformal_half_width_80"] = cand_hw

    reg = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": champ_entry,
            "v4.1.0-202611": cand_entry,
        },
    }
    r_path.write_text(json.dumps(reg, indent=2), encoding="utf-8")


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_champion_training_window_leakage_excluded(tmp_path: Path):
    """Rows <= active champion's training_window end date must be excluded even if candidate trained earlier."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"
    h_path = _write_holdout(tmp_path)

    # Candidate stopped training on 2026-10-01, but Champion trained through 2026-11-15
    _write_registry(
        r_path,
        tmp_path,
        champ_window="2010-01-01 to 2026-11-15",
        cand_window="2010-01-01 to 2026-10-01",
    )
    # 25 rows spanning 2026-11-01 .. 2026-11-25 -> 15 rows are <= 2026-11-15, only 10 strictly post-cutoff
    _seed_pairs(mv_path, pl_path, n_pairs=25, start_day=1)

    decisions = evaluate_shadow_promotions(
        registry_path=r_path,
        model_versions_path=mv_path,
        prediction_log_path=pl_path,
        promotions_log_path=promo_path,
        holdout_path=h_path,
        current_date=date(2026, 12, 1),
        execute=True,
    )

    assert len(decisions) == 1
    assert decisions[0]["n_pairs"] == 10
    assert decisions[0]["decision"] == "NOT_ENOUGH_PAIRS"
    assert json.loads(r_path.read_text(encoding="utf-8"))["active_champion"] == "v4.0.0-champion"


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_max_cutoff_excludes_only_in_sample_rows_and_evaluates_post_cutoff(tmp_path: Path):
    """Strict max(champ_t_end, cand_t_end) excludes champion-window rows while evaluating post-cutoff pairs."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"
    h_path = _write_holdout(tmp_path)

    _write_registry(
        r_path,
        tmp_path,
        champ_window="2010-01-01 to 2026-11-05",
        cand_window="2010-01-01 to 2026-10-01",
    )

    mv_rows: list[dict[str, Any]] = []
    pl_rows: list[dict[str, Any]] = []
    for i in range(35):
        co = f"MaxCutoffCo_{i}"
        ld = (pd.Timestamp("2026-11-01") + pd.Timedelta(days=i)).date().isoformat()
        sa = "2026-10-31T10:00:00+05:30"
        # First 5 rows (Nov 1..5) are <= champ_t_end (2026-11-05): champion is perfect (20.0), candidate is poisoned (120.0)
        # Next 20 rows (Nov 6..25) are strictly > max cutoff: candidate error 1.0 vs champion error 5.0
        is_leaked = i < 5
        c_pred = 120.0 if is_leaked else 21.0
        ch_pred = 20.0 if is_leaked else 25.0
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.0.0-champion", "role": "champion", "pred_gain_pct": ch_pred, "pred_prob_gt10": 0.60, "backfilled": False})
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.1.0-202611", "role": "shadow", "pred_gain_pct": c_pred, "pred_prob_gt10": 0.90, "backfilled": False})
        pl_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "status": "FORWARD", "actual_gain_pct": 20.0, "pred_gain_pct": ch_pred, "pred_prob_gt10": 0.60, "notes": ""})

    pd.DataFrame(mv_rows).to_csv(mv_path, index=False)
    pd.DataFrame(pl_rows).to_csv(pl_path, index=False)

    decisions = evaluate_shadow_promotions(
        registry_path=r_path,
        model_versions_path=mv_path,
        prediction_log_path=pl_path,
        promotions_log_path=promo_path,
        holdout_path=h_path,
        current_date=date(2026, 12, 1),
        execute=True,
    )

    assert len(decisions) == 1
    assert decisions[0]["n_pairs"] == 30
    assert decisions[0]["mae_candidate"] == pytest.approx(1.0)
    assert decisions[0]["mae_champion"] == pytest.approx(5.0)
    assert decisions[0]["decision"] == "PROMOTE"


@pytest.mark.parametrize(
    ("champ_window", "cand_window"),
    [
        (_SENTINEL, "2010-01-01 to 2026-10-01"),
        (None, "2010-01-01 to 2026-10-01"),
        ("", "2010-01-01 to 2026-10-01"),
        ("invalid-window", "2010-01-01 to 2026-10-01"),
        ("2010 to 2025", "2010-01-01 to 2026-10-01"),
        ("2026-10-01 to 2025-01-01", "2010-01-01 to 2026-10-01"),
        ("2010-01-01 to 2025-05-28 to 2026-01-01", "2010-01-01 to 2026-10-01"),
        ("2010-01-01 to 2026-13-45", "2010-01-01 to 2026-10-01"),
        ("2010-01-01 to 2025-05-28", _SENTINEL),
        ("2010-01-01 to 2025-05-28", None),
        ("2010-01-01 to 2025-05-28", ""),
        ("2010-01-01 to 2025-05-28", "bad"),
        ("2010-01-01 to 2025-05-28", "2010 to 2026"),
        ("2010-01-01 to 2025-05-28", "2026-10-01 to 2025-01-01"),
        ("2010-01-01 to 2025-05-28", "2010-01-01 to 2026-10-01 to 2026-11-01"),
    ],
)
@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_missing_or_unparseable_training_window_fails_closed(
    tmp_path: Path, champ_window: Any, cand_window: Any
):
    """Missing or malformed training_window on either champion or candidate yields 0 pairs / NOT_ENOUGH_PAIRS."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"
    h_path = _write_holdout(tmp_path)

    _write_registry(r_path, tmp_path, champ_window=champ_window, cand_window=cand_window)
    _seed_pairs(mv_path, pl_path, n_pairs=25)

    decisions = evaluate_shadow_promotions(
        registry_path=r_path,
        model_versions_path=mv_path,
        prediction_log_path=pl_path,
        promotions_log_path=promo_path,
        holdout_path=h_path,
        current_date=date(2026, 12, 1),
        execute=True,
    )

    assert len(decisions) == 1
    assert decisions[0]["n_pairs"] == 0
    assert decisions[0]["decision"] == "NOT_ENOUGH_PAIRS"
    assert json.loads(r_path.read_text(encoding="utf-8"))["active_champion"] == "v4.0.0-champion"


@pytest.mark.parametrize(
    "cand_hw",
    [
        _SENTINEL,
        None,
        "not computed",
        "",
        0,
        0.0,
        -5.0,
        float("nan"),
        float("inf"),
        True,
    ],
)
@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_missing_or_invalid_candidate_conformal_half_width_fails_closed_no_champion_fallback(
    tmp_path: Path, cand_hw: Any
):
    """Candidate lacking valid own conformal_half_width_80 must fail closed (KEEP) and never reuse Champion's 23.13."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"
    h_path = _write_holdout(tmp_path)

    _write_registry(r_path, tmp_path, champ_hw=23.13, cand_hw=cand_hw)
    # Candidate error = 0.0 pp (would achieve 100% coverage under 0.0, True=1.0, or 23.13 fallback!)
    _seed_pairs(mv_path, pl_path, n_pairs=30, cand_pred=20.0, champ_pred=25.0, actual=20.0)

    decisions = evaluate_shadow_promotions(
        registry_path=r_path,
        model_versions_path=mv_path,
        prediction_log_path=pl_path,
        promotions_log_path=promo_path,
        holdout_path=h_path,
        current_date=date(2026, 12, 1),
        execute=True,
    )

    assert len(decisions) == 1
    assert decisions[0]["n_pairs"] == 30
    assert decisions[0]["decision"] == "KEEP"
    assert "conformal_half_width_80" in decisions[0]["reason"]
    assert json.loads(r_path.read_text(encoding="utf-8"))["active_champion"] == "v4.0.0-champion"


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_candidate_uses_own_conformal_half_width_never_champion_23_13(tmp_path: Path):
    """Candidate with tight valid conformal_half_width_80=0.5 uses its own width (0% cov), not Champion's 23.13."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"
    h_path = _write_holdout(tmp_path)

    _write_registry(r_path, tmp_path, champ_hw=23.13, cand_hw=0.5)
    # Candidate error = 1.0 pp (> 0.5 own half-width, <= 23.13 champion half-width)
    _seed_pairs(mv_path, pl_path, n_pairs=30, cand_pred=21.0, champ_pred=25.0, actual=20.0)

    decisions = evaluate_shadow_promotions(
        registry_path=r_path,
        model_versions_path=mv_path,
        prediction_log_path=pl_path,
        promotions_log_path=promo_path,
        holdout_path=h_path,
        current_date=date(2026, 12, 1),
        execute=True,
    )

    assert len(decisions) == 1
    assert decisions[0]["n_pairs"] == 30
    assert decisions[0]["decision"] == "KEEP"
    assert "Conformal coverage 0.0% < 75% policy floor" in decisions[0]["reason"]
    assert json.loads(r_path.read_text(encoding="utf-8"))["active_champion"] == "v4.0.0-champion"


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_missing_holdout_path_raises_file_not_found(tmp_path: Path):
    """Missing holdout_path must fail closed with FileNotFoundError rather than skipping holdout checks."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"

    _write_registry(r_path, tmp_path)
    _seed_pairs(mv_path, pl_path, n_pairs=25)

    with pytest.raises(FileNotFoundError):
        evaluate_shadow_promotions(
            registry_path=r_path,
            model_versions_path=mv_path,
            prediction_log_path=pl_path,
            promotions_log_path=promo_path,
            holdout_path=tmp_path / "nonexistent_holdout.csv",
            current_date=date(2026, 12, 1),
            execute=False,
        )


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_normalized_holdout_date_catches_differently_formatted_dates(tmp_path: Path):
    """Holdout rows with datetime/slash formats (e.g. '2026-11-01 00:00:00') must still exclude matching pairs."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"

    _write_registry(r_path, tmp_path)
    _seed_pairs(mv_path, pl_path, n_pairs=25, start_day=1)

    holdout_rows = [
        {"company": "AuditCo_0", "listing_date": "2026-11-01 00:00:00"},
        {"company": "AuditCo_1", "listing_date": "2026/11/02"},
        {"company": "AuditCo_2", "listing_date": "2026-11-03T00:00:00Z"},
        {"company": "AuditCo_3", "listing_date": "2026-11-04 00:00:00"},
        {"company": "AuditCo_4", "listing_date": "2026-11-05 00:00:00"},
        {"company": "AuditCo_5", "listing_date": "2026-11-06 00:00:00"},
        {"company": "AuditCo_6", "listing_date": "2026-11-07 00:00:00"},
    ]
    h_path = _write_holdout(tmp_path, holdout_rows)

    decisions = evaluate_shadow_promotions(
        registry_path=r_path,
        model_versions_path=mv_path,
        prediction_log_path=pl_path,
        promotions_log_path=promo_path,
        holdout_path=h_path,
        current_date=date(2026, 12, 1),
        execute=True,
    )

    assert len(decisions) == 1
    assert decisions[0]["n_pairs"] == 18
    assert decisions[0]["decision"] == "NOT_ENOUGH_PAIRS"


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_nan_empty_and_timezone_dates_rejected_cleanly(tmp_path: Path):
    """NaN/empty listing_date, empty/UTC-crossed scored_at, and duplicate candidate rows must be rejected."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"
    h_path = _write_holdout(tmp_path)

    _write_registry(r_path, tmp_path)

    mv_rows: list[dict[str, Any]] = []
    pl_rows: list[dict[str, Any]] = []

    # 19 clean valid prospective rows (2026-11-01 .. 2026-11-19)
    for i in range(19):
        co = f"ValidCo_{i}"
        ld = (pd.Timestamp("2026-11-01") + pd.Timedelta(days=i)).date().isoformat()
        sa = "2026-10-31T10:00:00+05:30"
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.0.0-champion", "role": "champion", "pred_gain_pct": 25.0, "pred_prob_gt10": 0.60, "backfilled": False})
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.1.0-202611", "role": "shadow", "pred_gain_pct": 21.0, "pred_prob_gt10": 0.90, "backfilled": False})
        pl_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "status": "FORWARD", "actual_gain_pct": 20.0, "pred_gain_pct": 25.0, "pred_prob_gt10": 0.60, "notes": ""})

    # Duplicate of ValidCo_0 (must not double-count to reach 20!)
    mv_rows.append({"scored_at": "2026-10-31T10:00:00+05:30", "company": "ValidCo_0", "listing_date": "2026-11-01", "model_version": "v4.1.0-202611", "role": "shadow", "pred_gain_pct": 21.0, "pred_prob_gt10": 0.90, "backfilled": False})

    # Poison 1: NaN listing_date in both model_versions and prediction_log
    mv_rows.append({"scored_at": "2026-10-31T10:00:00+05:30", "company": "NanDateCo", "listing_date": float("nan"), "model_version": "v4.0.0-champion", "role": "champion", "pred_gain_pct": 25.0, "pred_prob_gt10": 0.60, "backfilled": False})
    mv_rows.append({"scored_at": "2026-10-31T10:00:00+05:30", "company": "NanDateCo", "listing_date": float("nan"), "model_version": "v4.1.0-202611", "role": "shadow", "pred_gain_pct": 21.0, "pred_prob_gt10": 0.90, "backfilled": False})
    pl_rows.append({"scored_at": "2026-10-31T10:00:00+05:30", "company": "NanDateCo", "listing_date": float("nan"), "status": "FORWARD", "actual_gain_pct": 20.0, "pred_gain_pct": 25.0, "pred_prob_gt10": 0.60, "notes": ""})

    # Poison 2: Empty scored_at on candidate
    mv_rows.append({"scored_at": "2026-10-31T10:00:00+05:30", "company": "EmptyCandSaCo", "listing_date": "2026-11-20", "model_version": "v4.0.0-champion", "role": "champion", "pred_gain_pct": 25.0, "pred_prob_gt10": 0.60, "backfilled": False})
    mv_rows.append({"scored_at": "", "company": "EmptyCandSaCo", "listing_date": "2026-11-20", "model_version": "v4.1.0-202611", "role": "shadow", "pred_gain_pct": 21.0, "pred_prob_gt10": 0.90, "backfilled": False})
    pl_rows.append({"scored_at": "2026-10-31T10:00:00+05:30", "company": "EmptyCandSaCo", "listing_date": "2026-11-20", "status": "FORWARD", "actual_gain_pct": 20.0, "pred_gain_pct": 25.0, "pred_prob_gt10": 0.60, "notes": ""})

    # Poison 3: Empty scored_at on champion
    mv_rows.append({"scored_at": "", "company": "EmptyChampSaCo", "listing_date": "2026-11-21", "model_version": "v4.0.0-champion", "role": "champion", "pred_gain_pct": 25.0, "pred_prob_gt10": 0.60, "backfilled": False})
    mv_rows.append({"scored_at": "2026-10-31T10:00:00+05:30", "company": "EmptyChampSaCo", "listing_date": "2026-11-21", "model_version": "v4.1.0-202611", "role": "shadow", "pred_gain_pct": 21.0, "pred_prob_gt10": 0.90, "backfilled": False})
    pl_rows.append({"scored_at": "2026-10-31T10:00:00+05:30", "company": "EmptyChampSaCo", "listing_date": "2026-11-21", "status": "FORWARD", "actual_gain_pct": 20.0, "pred_gain_pct": 25.0, "pred_prob_gt10": 0.60, "notes": ""})

    # Poison 4: UTC timestamp 2026-11-21T20:00:00Z is 2026-11-22 01:30+05:30 in IST (listing day, not pre-listing!)
    mv_rows.append({"scored_at": "2026-11-21T20:00:00Z", "company": "UtcIstLeakCo", "listing_date": "2026-11-22", "model_version": "v4.0.0-champion", "role": "champion", "pred_gain_pct": 25.0, "pred_prob_gt10": 0.60, "backfilled": False})
    mv_rows.append({"scored_at": "2026-11-21T20:00:00Z", "company": "UtcIstLeakCo", "listing_date": "2026-11-22", "model_version": "v4.1.0-202611", "role": "shadow", "pred_gain_pct": 21.0, "pred_prob_gt10": 0.90, "backfilled": False})
    pl_rows.append({"scored_at": "2026-10-31T10:00:00+05:30", "company": "UtcIstLeakCo", "listing_date": "2026-11-22", "status": "FORWARD", "actual_gain_pct": 20.0, "pred_gain_pct": 25.0, "pred_prob_gt10": 0.60, "notes": ""})

    pd.DataFrame(mv_rows).to_csv(mv_path, index=False)
    pd.DataFrame(pl_rows).to_csv(pl_path, index=False)

    decisions = evaluate_shadow_promotions(
        registry_path=r_path,
        model_versions_path=mv_path,
        prediction_log_path=pl_path,
        promotions_log_path=promo_path,
        holdout_path=h_path,
        current_date=date(2026, 12, 1),
        execute=True,
    )

    assert len(decisions) == 1
    assert decisions[0]["n_pairs"] == 19
    assert decisions[0]["decision"] == "NOT_ENOUGH_PAIRS"
