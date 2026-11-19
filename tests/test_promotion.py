"""Regression tests for automatic model promotion rules (D-108).

Validates:
1. Decision NOT_ENOUGH_PAIRS when paired prospective listings < 20.
2. Candidate meeting all 4 criteria (paired delta < 0, CI high <= +0.5 pp, Brier delta <= 0.005, 60-day cooldown) is PROMOTED.
3. Candidate failing any criterion results in KEEP.
4. Candidate is never evaluated on rows it was trained on.
5. All evaluations and decisions logged to model/promotions_log.csv.
"""

import json
from datetime import date
from pathlib import Path
import pandas as pd
import pytest

from opi.retrain import evaluate_shadow_promotions

ROOT_DIR = Path(__file__).resolve().parents[1]


def test_promotion_not_enough_pairs(tmp_path: Path):
    """D-108: Fewer than 20 paired prospective predictions logs NOT_ENOUGH_PAIRS."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"

    reg = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {"model_version": "v4.0.0-champion", "champion": True, "role": "champion"},
            "v4.1.0-202611": {
                "model_version": "v4.1.0-202611",
                "champion": False,
                "role": "shadow",
                "training_window": "2010-01-01 to 2026-10-01",
            },
        },
    }
    r_path.write_text(json.dumps(reg, indent=2), encoding="utf-8")

    # Only 5 paired rows
    mv_rows = []
    pl_rows = []
    for i in range(5):
        co = f"Company_{i}"
        ld = f"2026-11-0{i+1}"
        sa = "2026-10-31T10:00:00+05:30"
        # Champion row
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.0.0-champion", "role": "champion", "pred_gain_pct": 10.0, "pred_prob_gt10": 0.5, "backfilled": False})
        # Shadow row
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.1.0-202611", "role": "shadow", "pred_gain_pct": 12.0, "pred_prob_gt10": 0.6, "backfilled": False})
        # Actual outcome in prediction log
        pl_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "status": "FORWARD", "actual_gain_pct": 11.0, "pred_gain_pct": 10.0, "pred_prob_gt10": 0.5, "notes": ""})

    pd.DataFrame(mv_rows).to_csv(mv_path, index=False)
    pd.DataFrame(pl_rows).to_csv(pl_path, index=False)

    decisions = evaluate_shadow_promotions(
        registry_path=r_path,
        model_versions_path=mv_path,
        prediction_log_path=pl_path,
        promotions_log_path=promo_path,
    )

    assert len(decisions) == 1
    assert decisions[0]["decision"] == "NOT_ENOUGH_PAIRS"
    assert decisions[0]["n_pairs"] == 5

    # Check promotions_log.csv written
    log_df = pd.read_csv(promo_path)
    assert len(log_df) == 1
    assert log_df["decision"].iloc[0] == "NOT_ENOUGH_PAIRS"


def test_promotion_promote_when_all_criteria_met(tmp_path: Path):
    """D-108: Candidate satisfying all 4 criteria is promoted and registry updated."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"

    reg = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {"model_version": "v4.0.0-champion", "champion": True, "role": "champion"},
            "v4.1.0-202611": {
                "model_version": "v4.1.0-202611",
                "champion": False,
                "role": "shadow",
                "training_window": "2010-01-01 to 2026-10-01",
            },
        },
    }
    r_path.write_text(json.dumps(reg, indent=2), encoding="utf-8")

    # 25 paired rows where candidate is strictly closer to actual than champion
    mv_rows = []
    pl_rows = []
    for i in range(25):
        co = f"Company_{i}"
        ld = f"2026-11-{i+1:02d}"
        sa = "2026-10-31T10:00:00+05:30"
        actual = 20.0
        # Candidate prediction error 1.0 pp (actual 20.0, pred 21.0), prob 0.90
        # Champion prediction error 5.0 pp (actual 20.0, pred 25.0), prob 0.60
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.0.0-champion", "role": "champion", "pred_gain_pct": 25.0, "pred_prob_gt10": 0.60, "backfilled": False})
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.1.0-202611", "role": "shadow", "pred_gain_pct": 21.0, "pred_prob_gt10": 0.90, "backfilled": False})
        pl_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "status": "FORWARD", "actual_gain_pct": actual, "pred_gain_pct": 25.0, "pred_prob_gt10": 0.60, "notes": ""})

    pd.DataFrame(mv_rows).to_csv(mv_path, index=False)
    pd.DataFrame(pl_rows).to_csv(pl_path, index=False)

    decisions = evaluate_shadow_promotions(
        registry_path=r_path,
        model_versions_path=mv_path,
        prediction_log_path=pl_path,
        promotions_log_path=promo_path,
        current_date=date(2026, 12, 1),
    )

    assert len(decisions) == 1
    assert decisions[0]["decision"] == "PROMOTE"
    assert decisions[0]["n_pairs"] == 25
    assert decisions[0]["delta"] < 0

    # Verify registry updated
    updated_reg = json.loads(r_path.read_text(encoding="utf-8"))
    assert updated_reg["active_champion"] == "v4.1.0-202611"
    assert updated_reg["models"]["v4.1.0-202611"]["champion"] == True
    assert updated_reg["models"]["v4.1.0-202611"]["role"] == "champion"
    assert updated_reg["models"]["v4.0.0-champion"]["champion"] == False
    assert updated_reg["models"]["v4.0.0-champion"]["role"] == "retired"


def test_model_cannot_be_evaluated_on_training_data(tmp_path: Path):
    """D-108: Prospective evaluation strictly excludes rows within the model's training window."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"

    reg = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {"model_version": "v4.0.0-champion", "champion": True, "role": "champion"},
            "v4.1.0-202611": {
                "model_version": "v4.1.0-202611",
                "champion": False,
                "role": "shadow",
                "training_window": "2010-01-01 to 2026-11-15",  # Training window extends to Nov 15
            },
        },
    }
    r_path.write_text(json.dumps(reg, indent=2), encoding="utf-8")

    # 22 rows, but 10 of them have listing_date <= 2026-11-15 (inside training window)
    mv_rows = []
    pl_rows = []
    for i in range(22):
        co = f"Company_{i}"
        ld = f"2026-11-{i+1:02d}"
        sa = "2026-10-31T10:00:00+05:30"
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.0.0-champion", "role": "champion", "pred_gain_pct": 25.0, "pred_prob_gt10": 0.60, "backfilled": False})
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.1.0-202611", "role": "shadow", "pred_gain_pct": 21.0, "pred_prob_gt10": 0.90, "backfilled": False})
        pl_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "status": "FORWARD", "actual_gain_pct": 20.0, "pred_gain_pct": 25.0, "pred_prob_gt10": 0.60, "notes": ""})

    pd.DataFrame(mv_rows).to_csv(mv_path, index=False)
    pd.DataFrame(pl_rows).to_csv(pl_path, index=False)

    decisions = evaluate_shadow_promotions(
        registry_path=r_path,
        model_versions_path=mv_path,
        prediction_log_path=pl_path,
        promotions_log_path=promo_path,
    )

    # 22 - 15 = 7 eligible prospective pairs after training window cutoff, which is < 20
    assert len(decisions) == 1
    assert decisions[0]["decision"] == "NOT_ENOUGH_PAIRS"
    assert decisions[0]["n_pairs"] == 7


def test_promotion_keep_when_candidate_inferior(tmp_path: Path):
    """H-20: Candidate with higher error than champion results in KEEP."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"

    reg = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {"model_version": "v4.0.0-champion", "champion": True, "role": "champion"},
            "v4.1.0-202611": {
                "model_version": "v4.1.0-202611",
                "champion": False,
                "role": "shadow",
                "training_window": "2010-01-01 to 2026-10-01",
            },
        },
    }
    r_path.write_text(json.dumps(reg, indent=2), encoding="utf-8")

    # 25 pairs where candidate is WORSE than champion
    mv_rows = []
    pl_rows = []
    for i in range(25):
        co = f"Company_{i}"
        ld = f"2026-11-{i+1:02d}"
        sa = "2026-10-31T10:00:00+05:30"
        actual = 20.0
        # Champion is close (error 1.0 pp), Candidate is far (error 10.0 pp)
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.0.0-champion", "role": "champion", "pred_gain_pct": 21.0, "pred_prob_gt10": 0.90, "backfilled": False})
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.1.0-202611", "role": "shadow", "pred_gain_pct": 30.0, "pred_prob_gt10": 0.40, "backfilled": False})
        pl_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "status": "FORWARD", "actual_gain_pct": actual, "pred_gain_pct": 21.0, "pred_prob_gt10": 0.90, "notes": ""})

    pd.DataFrame(mv_rows).to_csv(mv_path, index=False)
    pd.DataFrame(pl_rows).to_csv(pl_path, index=False)

    decisions = evaluate_shadow_promotions(
        registry_path=r_path,
        model_versions_path=mv_path,
        prediction_log_path=pl_path,
        promotions_log_path=promo_path,
        current_date=date(2026, 12, 1),
    )

    assert len(decisions) == 1
    assert decisions[0]["decision"] == "KEEP"
    assert "Delta MAE" in decisions[0]["reason"]
    # Champion remains active
    updated_reg = json.loads(r_path.read_text(encoding="utf-8"))
    assert updated_reg["active_champion"] == "v4.0.0-champion"


def test_promotion_cooldown_rejection(tmp_path: Path):
    """H-20: Candidate meeting all accuracy criteria is kept on 60-day cooldown."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"

    reg = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {"model_version": "v4.0.0-champion", "champion": True, "role": "champion"},
            "v4.1.0-202611": {
                "model_version": "v4.1.0-202611",
                "champion": False,
                "role": "shadow",
                "training_window": "2010-01-01 to 2026-10-01",
            },
        },
    }
    r_path.write_text(json.dumps(reg, indent=2), encoding="utf-8")

    # Seed promotions_log with a recent promotion 20 days ago
    prior_promo = [{
        "decided_at": "2026-11-10T10:00:00+05:30",
        "candidate": "v4.0.0-champion",
        "champion": "v3.0.0",
        "n_pairs": 25,
        "mae_candidate": 5.0,
        "mae_champion": 7.0,
        "delta": -2.0,
        "ci_low": -3.0,
        "ci_high": -1.0,
        "decision": "PROMOTE",
        "reason": "All promotion criteria satisfied.",
    }]
    pd.DataFrame(prior_promo).to_csv(promo_path, index=False)

    # 25 pairs with candidate superior
    mv_rows = []
    pl_rows = []
    for i in range(25):
        co = f"Company_{i}"
        ld = f"2026-11-{i+1:02d}"
        sa = "2026-10-31T10:00:00+05:30"
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.0.0-champion", "role": "champion", "pred_gain_pct": 25.0, "pred_prob_gt10": 0.60, "backfilled": False})
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.1.0-202611", "role": "shadow", "pred_gain_pct": 21.0, "pred_prob_gt10": 0.90, "backfilled": False})
        pl_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "status": "FORWARD", "actual_gain_pct": 20.0, "pred_gain_pct": 25.0, "pred_prob_gt10": 0.60, "notes": ""})

    pd.DataFrame(mv_rows).to_csv(mv_path, index=False)
    pd.DataFrame(pl_rows).to_csv(pl_path, index=False)

    decisions = evaluate_shadow_promotions(
        registry_path=r_path,
        model_versions_path=mv_path,
        prediction_log_path=pl_path,
        promotions_log_path=promo_path,
        current_date=date(2026, 11, 30),  # 20 days after 2026-11-10 (< 60)
    )

    assert len(decisions) == 1
    assert decisions[0]["decision"] == "KEEP"
    assert "Cooldown in effect" in decisions[0]["reason"]
    # Champion remains active
    updated_reg = json.loads(r_path.read_text(encoding="utf-8"))
    assert updated_reg["active_champion"] == "v4.0.0-champion"


def test_promotion_cooldown_updated_inside_loop(tmp_path: Path):
    """H-20: When candidate 1 promotes, candidate 2 in same evaluation run is rejected due to cooldown."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"

    reg = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {"model_version": "v4.0.0-champion", "champion": True, "role": "champion"},
            "v4.1.0-202611": {
                "model_version": "v4.1.0-202611",
                "champion": False,
                "role": "shadow",
                "training_window": "2010-01-01 to 2026-10-01",
            },
            "v4.2.0-202611": {
                "model_version": "v4.2.0-202611",
                "champion": False,
                "role": "shadow",
                "training_window": "2010-01-01 to 2026-10-01",
            },
        },
    }
    r_path.write_text(json.dumps(reg, indent=2), encoding="utf-8")

    # 25 pairs with both candidate 1 and 2 superior to v4.0.0
    mv_rows = []
    pl_rows = []
    for i in range(25):
        co = f"Company_{i}"
        ld = f"2026-11-{i+1:02d}"
        sa = "2026-10-31T10:00:00+05:30"
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.0.0-champion", "role": "champion", "pred_gain_pct": 28.0, "pred_prob_gt10": 0.50, "backfilled": False})
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.1.0-202611", "role": "shadow", "pred_gain_pct": 21.0, "pred_prob_gt10": 0.90, "backfilled": False})
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.2.0-202611", "role": "shadow", "pred_gain_pct": 20.5, "pred_prob_gt10": 0.95, "backfilled": False})
        pl_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "status": "FORWARD", "actual_gain_pct": 20.0, "pred_gain_pct": 28.0, "pred_prob_gt10": 0.50, "notes": ""})

    pd.DataFrame(mv_rows).to_csv(mv_path, index=False)
    pd.DataFrame(pl_rows).to_csv(pl_path, index=False)

    decisions = evaluate_shadow_promotions(
        registry_path=r_path,
        model_versions_path=mv_path,
        prediction_log_path=pl_path,
        promotions_log_path=promo_path,
        current_date=date(2026, 12, 1),
    )

    assert len(decisions) == 2
    # Candidate 1 promotes
    assert decisions[0]["candidate"] == "v4.1.0-202611"
    assert decisions[0]["decision"] == "PROMOTE"
    # Candidate 2 is evaluated against updated cooldown and rejected
    assert decisions[1]["candidate"] == "v4.2.0-202611"
    assert decisions[1]["decision"] == "KEEP"
    assert "Cooldown in effect" in decisions[1]["reason"]

    # Active champion is v4.1.0-202611
    updated_reg = json.loads(r_path.read_text(encoding="utf-8"))
    assert updated_reg["active_champion"] == "v4.1.0-202611"

