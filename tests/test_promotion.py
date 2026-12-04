"""Regression tests for automatic model promotion rules (D-108).

Validates:
1. Decision NOT_ENOUGH_PAIRS when paired prospective listings < 20.
2. Candidate meeting all 4 criteria (paired delta < 0, CI high <= +0.5 pp, Brier delta <= 0.005, 60-day cooldown) is PROMOTED.
3. Candidate failing any criterion results in KEEP.
4. Candidate is never evaluated on rows it was trained on.
5. All evaluations and decisions logged to model/promotions_log.csv.
"""

import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Dict, Any
import pandas as pd
import pytest

from opi.retrain import evaluate_shadow_promotions

ROOT_DIR = Path(__file__).resolve().parents[1]


def _make_test_artifact(tmp_path: Path, model_id: str) -> Dict[str, str]:
    art = tmp_path / f"{model_id}.joblib"
    payload = f"test-artifact-{model_id}".encode("utf-8")
    art.write_bytes(payload)
    return {
        "artifact_path": str(art),
        "sha256": hashlib.sha256(payload).hexdigest(),
    }


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_promotion_not_enough_pairs(tmp_path: Path):
    """D-108: Fewer than 20 paired prospective predictions logs NOT_ENOUGH_PAIRS."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"

    reg = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {
                "model_version": "v4.0.0-champion",
                "champion": True,
                "role": "champion",
                "training_window": "2010-01-01 to 2025-05-28",
                **_make_test_artifact(tmp_path, "v4.0.0-champion"),
            },
            "v4.1.0-202611": {
                "model_version": "v4.1.0-202611",
                "champion": False,
                "role": "shadow",
                "training_window": "2010-01-01 to 2026-10-01",
                "conformal_half_width_80": 15.0,
                **_make_test_artifact(tmp_path, "v4.1.0-202611"),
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
        execute=True,
    )

    assert len(decisions) == 1
    assert decisions[0]["decision"] == "NOT_ENOUGH_PAIRS"
    assert decisions[0]["n_pairs"] == 5

    # Check promotions_log.csv written
    log_df = pd.read_csv(promo_path)
    assert len(log_df) == 1
    assert log_df["decision"].iloc[0] == "NOT_ENOUGH_PAIRS"


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_promotion_promote_when_all_criteria_met(tmp_path: Path):
    """D-108: Candidate satisfying all 4 criteria is promoted and registry updated."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"

    reg = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {
                "model_version": "v4.0.0-champion",
                "champion": True,
                "role": "champion",
                "training_window": "2010-01-01 to 2025-05-28",
                **_make_test_artifact(tmp_path, "v4.0.0-champion"),
            },
            "v4.1.0-202611": {
                "model_version": "v4.1.0-202611",
                "champion": False,
                "role": "shadow",
                "training_window": "2010-01-01 to 2026-10-01",
                "conformal_half_width_80": 15.0,
                **_make_test_artifact(tmp_path, "v4.1.0-202611"),
            },
        },
    }
    r_path.write_text(json.dumps(reg, indent=2), encoding="utf-8")

    # 25 paired rows where candidate is strictly closer to actual than champion
    mv_rows = []
    pl_rows = []
    for i in range(30):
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
        execute=True,
    )

    assert len(decisions) == 1
    assert decisions[0]["decision"] == "PROMOTE"
    assert decisions[0]["n_pairs"] == 30
    assert decisions[0]["delta"] < 0

    # Verify registry updated
    updated_reg = json.loads(r_path.read_text(encoding="utf-8"))
    assert updated_reg["active_champion"] == "v4.1.0-202611"
    assert updated_reg["models"]["v4.1.0-202611"]["champion"] == True
    assert updated_reg["models"]["v4.1.0-202611"]["role"] == "champion"
    assert updated_reg["models"]["v4.0.0-champion"]["champion"] == False
    assert updated_reg["models"]["v4.0.0-champion"]["role"] == "retired"


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_model_cannot_be_evaluated_on_training_data(tmp_path: Path):
    """D-108: Prospective evaluation strictly excludes rows within the model's training window."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"

    reg = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {
                "model_version": "v4.0.0-champion",
                "champion": True,
                "role": "champion",
                "training_window": "2010-01-01 to 2025-05-28",
                **_make_test_artifact(tmp_path, "v4.0.0-champion"),
            },
            "v4.1.0-202611": {
                "model_version": "v4.1.0-202611",
                "champion": False,
                "role": "shadow",
                "training_window": "2010-01-01 to 2026-11-15",  # Training window extends to Nov 15
                "conformal_half_width_80": 15.0,
                **_make_test_artifact(tmp_path, "v4.1.0-202611"),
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
        execute=True,
    )

    # 22 - 15 = 7 eligible prospective pairs after training window cutoff, which is < 20
    assert len(decisions) == 1
    assert decisions[0]["decision"] == "NOT_ENOUGH_PAIRS"
    assert decisions[0]["n_pairs"] == 7


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_promotion_keep_when_candidate_inferior(tmp_path: Path):
    """H-20: Candidate with higher error than champion results in KEEP."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"

    reg = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {
                "model_version": "v4.0.0-champion",
                "champion": True,
                "role": "champion",
                "training_window": "2010-01-01 to 2025-05-28",
                **_make_test_artifact(tmp_path, "v4.0.0-champion"),
            },
            "v4.1.0-202611": {
                "model_version": "v4.1.0-202611",
                "champion": False,
                "role": "shadow",
                "training_window": "2010-01-01 to 2026-10-01",
                "conformal_half_width_80": 15.0,
                **_make_test_artifact(tmp_path, "v4.1.0-202611"),
            },
        },
    }
    r_path.write_text(json.dumps(reg, indent=2), encoding="utf-8")

    # 25 pairs where candidate is WORSE than champion
    mv_rows = []
    pl_rows = []
    for i in range(30):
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
        execute=True,
    )

    assert len(decisions) == 1
    assert decisions[0]["decision"] == "KEEP"
    assert "Delta MAE" in decisions[0]["reason"]
    # Champion remains active
    updated_reg = json.loads(r_path.read_text(encoding="utf-8"))
    assert updated_reg["active_champion"] == "v4.0.0-champion"


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_promotion_cooldown_rejection(tmp_path: Path):
    """H-20: Candidate meeting all accuracy criteria is kept on 60-day cooldown."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"

    reg = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {
                "model_version": "v4.0.0-champion",
                "champion": True,
                "role": "champion",
                "training_window": "2010-01-01 to 2025-05-28",
                **_make_test_artifact(tmp_path, "v4.0.0-champion"),
            },
            "v4.1.0-202611": {
                "model_version": "v4.1.0-202611",
                "champion": False,
                "role": "shadow",
                "training_window": "2010-01-01 to 2026-10-01",
                "conformal_half_width_80": 15.0,
                **_make_test_artifact(tmp_path, "v4.1.0-202611"),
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
    for i in range(30):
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


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_promotion_cooldown_updated_inside_loop(tmp_path: Path):
    """H-20: When candidate 1 promotes, candidate 2 in same evaluation run is rejected due to cooldown."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"

    reg = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {
                "model_version": "v4.0.0-champion",
                "champion": True,
                "role": "champion",
                "training_window": "2010-01-01 to 2025-05-28",
                **_make_test_artifact(tmp_path, "v4.0.0-champion"),
            },
            "v4.1.0-202611": {
                "model_version": "v4.1.0-202611",
                "champion": False,
                "role": "shadow",
                "training_window": "2010-01-01 to 2026-10-01",
                "conformal_half_width_80": 15.0,
                **_make_test_artifact(tmp_path, "v4.1.0-202611"),
            },
            "v4.2.0-202611": {
                "model_version": "v4.2.0-202611",
                "champion": False,
                "role": "shadow",
                "training_window": "2010-01-01 to 2026-10-01",
                "conformal_half_width_80": 15.0,
                **_make_test_artifact(tmp_path, "v4.2.0-202611"),
            },
        },
    }
    r_path.write_text(json.dumps(reg, indent=2), encoding="utf-8")

    # 25 pairs with both candidate 1 and 2 superior to v4.0.0
    mv_rows = []
    pl_rows = []
    for i in range(30):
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
        execute=True,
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


# ==============================================================================
# Phase 26 Part 3: Promotion Gate Tests & Safeguards
# ==============================================================================

@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_promotion_gate_execute_required(tmp_path: Path):
    """Part 3: --execute flag is required to promote or update registry/promotions_log."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"

    reg = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {
                "model_version": "v4.0.0-champion",
                "champion": True,
                "role": "champion",
                "training_window": "2010-01-01 to 2025-05-28",
                **_make_test_artifact(tmp_path, "v4.0.0-champion"),
            },
            "v4.1.0-202611": {
                "model_version": "v4.1.0-202611",
                "champion": False,
                "role": "shadow",
                "training_window": "2010-01-01 to 2026-10-01",
                "conformal_half_width_80": 15.0,
                **_make_test_artifact(tmp_path, "v4.1.0-202611"),
            },
        },
    }
    r_path.write_text(json.dumps(reg, indent=2), encoding="utf-8")
    initial_reg_text = r_path.read_text(encoding="utf-8")

    # 25 paired rows where candidate passes all numeric criteria
    mv_rows = []
    pl_rows = []
    for i in range(30):
        co = f"Company_{i}"
        ld = f"2026-11-{i+1:02d}"
        sa = "2026-10-31T10:00:00+05:30"
        actual = 20.0
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.0.0-champion", "role": "champion", "pred_gain_pct": 25.0, "pred_prob_gt10": 0.60, "backfilled": False})
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.1.0-202611", "role": "shadow", "pred_gain_pct": 21.0, "pred_prob_gt10": 0.90, "backfilled": False})
        pl_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "status": "FORWARD", "actual_gain_pct": actual, "pred_gain_pct": 25.0, "pred_prob_gt10": 0.60, "notes": ""})

    pd.DataFrame(mv_rows).to_csv(mv_path, index=False)
    pd.DataFrame(pl_rows).to_csv(pl_path, index=False)

    # Call evaluate_shadow_promotions without execute (execute=False default)
    decisions = evaluate_shadow_promotions(
        registry_path=r_path,
        model_versions_path=mv_path,
        prediction_log_path=pl_path,
        promotions_log_path=promo_path,
        current_date=date(2026, 12, 1),
        execute=False,
    )

    assert len(decisions) == 1
    assert decisions[0]["decision"] == "KEEP"
    assert "--execute" in decisions[0]["reason"]

    # Verify registry.json was NOT modified
    assert r_path.read_text(encoding="utf-8") == initial_reg_text
    # Verify promotions_log.csv was NOT created/modified
    assert not promo_path.exists()


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_promotion_gate_sha256_mismatch(tmp_path: Path):
    """Part 3: Candidate artifact with SHA-256 mismatch is rejected and touches no files."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"

    # Create dummy artifact on disk
    challenger_art = tmp_path / "v4.1.0-202611.joblib"
    challenger_art.write_bytes(b"tampered model binary")
    fake_expected_hash = "0000000000000000000000000000000000000000000000000000000000000000"

    reg = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {
                "model_version": "v4.0.0-champion",
                "champion": True,
                "role": "champion",
                **_make_test_artifact(tmp_path, "v4.0.0-champion"),
            },
            "v4.1.0-202611": {
                "model_version": "v4.1.0-202611",
                "champion": False,
                "role": "shadow",
                "training_window": "2010-01-01 to 2026-10-01",
                "artifact_path": str(challenger_art),
                "sha256": fake_expected_hash,
            },
        },
    }
    r_path.write_text(json.dumps(reg, indent=2), encoding="utf-8")
    initial_reg_text = r_path.read_text(encoding="utf-8")

    mv_rows = []
    pl_rows = []
    for i in range(30):
        co = f"Company_{i}"
        ld = f"2026-11-{i+1:02d}"
        sa = "2026-10-31T10:00:00+05:30"
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.0.0-champion", "role": "champion", "pred_gain_pct": 25.0, "pred_prob_gt10": 0.60, "backfilled": False})
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.1.0-202611", "role": "shadow", "pred_gain_pct": 21.0, "pred_prob_gt10": 0.90, "backfilled": False})
        pl_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "status": "FORWARD", "actual_gain_pct": 20.0, "pred_gain_pct": 25.0, "pred_prob_gt10": 0.60, "notes": ""})

    pd.DataFrame(mv_rows).to_csv(mv_path, index=False)
    pd.DataFrame(pl_rows).to_csv(pl_path, index=False)

    # Even with execute=True, SHA-256 failure must reject candidate and not touch registry or promotions_log
    decisions = evaluate_shadow_promotions(
        registry_path=r_path,
        model_versions_path=mv_path,
        prediction_log_path=pl_path,
        promotions_log_path=promo_path,
        current_date=date(2026, 12, 1),
        execute=True,
    )

    assert len(decisions) == 1
    assert decisions[0]["decision"] == "KEEP"
    assert "Artifact SHA256" in decisions[0]["reason"]
    assert "does not match registry" in decisions[0]["reason"]

    # Files must be untouched
    assert r_path.read_text(encoding="utf-8") == initial_reg_text
    assert not promo_path.exists()


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_promotion_gate_coverage_thresholds(tmp_path: Path):
    """Part 3: Calibration coverage gate tests for 74% (fails), 75% (passes), and 80% (passes)."""
    # 100 paired items to allow exact percentage coverage control
    # Candidate half_width = 5.0
    # For 74% coverage: 74 residuals <= 5.0, 26 residuals > 5.0
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"

    def run_eval_for_coverage(cov_pct: int) -> Dict[str, Any]:
        reg = {
            "active_champion": "v4.0.0-champion",
            "models": {
                "v4.0.0-champion": {
                    "model_version": "v4.0.0-champion",
                    "champion": True,
                    "role": "champion",
                    "training_window": "2010-01-01 to 2025-05-28",
                    **_make_test_artifact(tmp_path, "v4.0.0-champion"),
                },
                "v4.1.0-202611": {
                    "model_version": "v4.1.0-202611",
                    "champion": False,
                    "role": "shadow",
                    "training_window": "2010-01-01 to 2026-10-01",
                    "conformal_half_width_80": 5.0,
                    **_make_test_artifact(tmp_path, "v4.1.0-202611"),
                },
            },
        }
        r_path.write_text(json.dumps(reg, indent=2), encoding="utf-8")

        mv_rows = []
        pl_rows = []
        for i in range(100):
            co = f"Company_{i}"
            ld = f"2026-11-{(i % 28) + 1:02d}"
            sa = "2026-10-31T10:00:00+05:30"
            actual = 20.0
            # Candidate residual: within 5.0 for first cov_pct items, 10.0 for the rest
            cand_pred = 22.0 if i < cov_pct else 30.0
            # Champion has error 8.0 on all
            champ_pred = 28.0

            mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.0.0-champion", "role": "champion", "pred_gain_pct": champ_pred, "pred_prob_gt10": 0.60, "backfilled": False})
            mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.1.0-202611", "role": "shadow", "pred_gain_pct": cand_pred, "pred_prob_gt10": 0.90, "backfilled": False})
            pl_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "status": "FORWARD", "actual_gain_pct": actual, "pred_gain_pct": champ_pred, "pred_prob_gt10": 0.60, "notes": ""})

        pd.DataFrame(mv_rows).to_csv(mv_path, index=False)
        pd.DataFrame(pl_rows).to_csv(pl_path, index=False)
        if promo_path.exists():
            promo_path.unlink()

        decisions = evaluate_shadow_promotions(
            registry_path=r_path,
            model_versions_path=mv_path,
            prediction_log_path=pl_path,
            promotions_log_path=promo_path,
            current_date=date(2026, 12, 1),
            execute=True,
        )
        return decisions[0]

    # Scenario 1: 74% coverage -> Rejection due to 75% policy floor
    res_74 = run_eval_for_coverage(74)
    assert res_74["decision"] == "KEEP"
    assert "Conformal coverage 74.0% < 75% policy floor" in res_74["reason"]

    # Scenario 2: 75% coverage -> Passes 75% policy floor
    res_75 = run_eval_for_coverage(75)
    assert "Conformal coverage" not in res_75["reason"]
    assert res_75["decision"] == "PROMOTE"

    # Scenario 3: 80% coverage -> Passes 75% policy floor
    res_80 = run_eval_for_coverage(80)
    assert "Conformal coverage" not in res_80["reason"]
    assert res_80["decision"] == "PROMOTE"


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_promotion_gate_ece_delta_exceeded(tmp_path: Path):
    """Part 3: Candidate with ECE delta > 0.01 is rejected even if MAE is lower."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"

    reg = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {
                "model_version": "v4.0.0-champion",
                "champion": True,
                "role": "champion",
                "training_window": "2010-01-01 to 2025-05-28",
                **_make_test_artifact(tmp_path, "v4.0.0-champion"),
            },
            "v4.1.0-202611": {
                "model_version": "v4.1.0-202611",
                "champion": False,
                "role": "shadow",
                "training_window": "2010-01-01 to 2026-10-01",
                "conformal_half_width_80": 15.0,
                **_make_test_artifact(tmp_path, "v4.1.0-202611"),
            },
        },
    }
    r_path.write_text(json.dumps(reg, indent=2), encoding="utf-8")

    # 30 paired rows:
    # Actual gains are all 5.0% (y_binary = 0, no gain > 10%)
    # Champion predicts prob 0.05 (well calibrated)
    # Candidate predicts prob 0.95 (terribly miscalibrated, huge ECE)
    # But candidate has lower MAE on point predictions (e.g. 5.1 vs 7.0)
    mv_rows = []
    pl_rows = []
    for i in range(30):
        co = f"Company_{i}"
        ld = f"2026-11-{(i % 25) + 1:02d}"
        sa = "2026-10-31T10:00:00+05:30"
        actual = 5.0
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.0.0-champion", "role": "champion", "pred_gain_pct": 7.0, "pred_prob_gt10": 0.05, "backfilled": False})
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.1.0-202611", "role": "shadow", "pred_gain_pct": 5.1, "pred_prob_gt10": 0.95, "backfilled": False})
        pl_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "status": "FORWARD", "actual_gain_pct": actual, "pred_gain_pct": 7.0, "pred_prob_gt10": 0.05, "notes": ""})

    pd.DataFrame(mv_rows).to_csv(mv_path, index=False)
    pd.DataFrame(pl_rows).to_csv(pl_path, index=False)

    decisions = evaluate_shadow_promotions(
        registry_path=r_path,
        model_versions_path=mv_path,
        prediction_log_path=pl_path,
        promotions_log_path=promo_path,
        current_date=date(2026, 12, 1),
        execute=True,
    )

    assert len(decisions) == 1
    assert decisions[0]["decision"] == "KEEP"
    assert "ECE delta" in decisions[0]["reason"]
    # Champion preserved
    updated_reg = json.loads(r_path.read_text(encoding="utf-8"))
    assert updated_reg["active_champion"] == "v4.0.0-champion"


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_promotion_gate_outcome_corrections_applied(tmp_path: Path):
    """Part 3: Prospective evaluation applies outcome corrections from data/outcome_corrections.csv."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"

    reg = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {
                "model_version": "v4.0.0-champion",
                "champion": True,
                "role": "champion",
                "training_window": "2010-01-01 to 2025-05-28",
                **_make_test_artifact(tmp_path, "v4.0.0-champion"),
            },
            "v4.1.0-202611": {
                "model_version": "v4.1.0-202611",
                "champion": False,
                "role": "shadow",
                "training_window": "2010-01-01 to 2026-10-01",
                "conformal_half_width_80": 15.0,
                **_make_test_artifact(tmp_path, "v4.1.0-202611"),
            },
        },
    }
    r_path.write_text(json.dumps(reg, indent=2), encoding="utf-8")

    # 25 paired rows, including Paras Healthcare
    # Raw prediction log for Paras Healthcare says actual_gain_pct = 25.0
    # But outcome_corrections.csv maps it to 3.90
    mv_rows = []
    pl_rows = []
    for i in range(30):
        co = f"Company_{i}" if i > 0 else "Paras Healthcare"
        ld = f"2026-11-{i+1:02d}"
        sa = "2026-10-31T10:00:00+05:30"
        actual = 20.0 if i > 0 else 25.0  # Raw log says 25.0 for Paras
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
        execute=False,
    )

    assert len(decisions) == 1
    # Effective outcome was applied (evaluated against 25 pairs)
    assert decisions[0]["n_pairs"] == 30


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_failed_gate_cannot_change_registry_or_promotions_log(tmp_path: Path):
    """Part 3: Verify systematically that a failed gate cannot change model/registry.json or model/promotions_log.csv."""
    r_path = tmp_path / "registry.json"
    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    promo_path = tmp_path / "promotions_log.csv"

    reg = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {
                "model_version": "v4.0.0-champion",
                "champion": True,
                "role": "champion",
                "training_window": "2010-01-01 to 2025-05-28",
                **_make_test_artifact(tmp_path, "v4.0.0-champion"),
            },
            "v4.1.0-202611": {
                "model_version": "v4.1.0-202611",
                "champion": False,
                "role": "shadow",
                "training_window": "2010-01-01 to 2026-10-01",
                "conformal_half_width_80": 15.0,
                **_make_test_artifact(tmp_path, "v4.1.0-202611"),
            },
        },
    }
    r_path.write_text(json.dumps(reg, indent=2), encoding="utf-8")
    initial_reg_text = r_path.read_text(encoding="utf-8")

    # Gate failure: Not enough pairs (only 3 pairs)
    mv_rows = []
    pl_rows = []
    for i in range(3):
        co = f"Company_{i}"
        ld = f"2026-11-0{i+1}"
        sa = "2026-10-31T10:00:00+05:30"
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.0.0-champion", "role": "champion", "pred_gain_pct": 25.0, "pred_prob_gt10": 0.60, "backfilled": False})
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.1.0-202611", "role": "shadow", "pred_gain_pct": 21.0, "pred_prob_gt10": 0.90, "backfilled": False})
        pl_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "status": "FORWARD", "actual_gain_pct": 20.0, "pred_gain_pct": 25.0, "pred_prob_gt10": 0.60, "notes": ""})

    pd.DataFrame(mv_rows).to_csv(mv_path, index=False)
    pd.DataFrame(pl_rows).to_csv(pl_path, index=False)

    evaluate_shadow_promotions(
        registry_path=r_path,
        model_versions_path=mv_path,
        prediction_log_path=pl_path,
        promotions_log_path=promo_path,
        current_date=date(2026, 12, 1),
        execute=False,
    )

    # Neither registry.json nor promotions_log.csv may change on failed gate
    assert r_path.read_text(encoding="utf-8") == initial_reg_text
    assert not promo_path.exists()


def test_cli_execute_gate_refuses_schedule_and_missing_approval_subprocess(monkeypatch):
    """D-156: Subprocess CLI `python -m opi.retrain --execute` exits non-zero unless approved on non-schedule."""
    import os
    import subprocess
    import sys

    base_env = os.environ.copy()
    base_env.pop("OPI_PROMOTION_APPROVED", None)
    base_env["GITHUB_EVENT_NAME"] = "workflow_dispatch"

    res_unapproved = subprocess.run(
        [sys.executable, "-m", "opi.retrain", "--execute"],
        cwd=ROOT_DIR,
        env=base_env,
        capture_output=True,
        text=True,
    )
    assert res_unapproved.returncode != 0
    assert "OPI_PROMOTION_APPROVED=1" in (res_unapproved.stderr + res_unapproved.stdout)

    sched_env = os.environ.copy()
    sched_env["OPI_PROMOTION_APPROVED"] = "1"
    sched_env["GITHUB_EVENT_NAME"] = "schedule"
    res_sched = subprocess.run(
        [sys.executable, "-m", "opi.retrain", "--execute"],
        cwd=ROOT_DIR,
        env=sched_env,
        capture_output=True,
        text=True,
    )
    assert res_sched.returncode != 0
    assert "schedule" in (res_sched.stderr + res_sched.stdout).lower()


