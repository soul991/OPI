import csv
import hashlib
import json
from datetime import date, timedelta

import pytest

from opi import evaluation_policy as policy
from opi import retrain
from opi.actuals import write_immutable, write_manifest_revision


def test_promotion_requires_all_first_30_listings_verified(tmp_path):
    from scripts.build_accuracy_tracker import read_rows
    root = policy.ROOT
    pred = tmp_path / "predictions"
    data = tmp_path / "data"
    pred.mkdir()
    data.mkdir()
    log = pred / "prediction_log.csv"
    model_log = pred / "model_versions.csv"
    model_log.touch()
    registry = tmp_path / "registry.json"
    registry.write_text("{}")
    holdout = data / "ipo_holdout_test.csv"
    holdout.write_text("company,listing_date\n")
    (data / "ipo_master.csv").write_text("company,listing_date\n")
    (pred / "missed_forward.csv").write_text("company,listing_date\n")
    (pred / "outcome_corrections.csv").write_text("company,listing_date,field,old_value,new_value\n")
    example = read_rows(root / "predictions/prediction_log.csv")[0]
    evidence = data / "evidence/actuals"
    evidence.mkdir(parents=True)
    rows = []
    for i in range(32):
        day = policy.CUTOFF + timedelta(days=i)
        company = f"Issuer{i}"
        stem = f"{day}_{company.lower()}"
        row = dict.fromkeys(example, "")
        row.update(company=company, listing_date=day.isoformat(), scored_at=f"{day-timedelta(days=1)}T19:00:00+05:30",
                   status="FORWARD", pred_gain_pct="1", actual_gain_pct="2",
                   features_snapshot_json=json.dumps({"issue_price": 100}))
        raw = f"{company} {day} opened at 102".encode()
        snap = write_immutable(evidence, stem, ".txt", raw)
        write_manifest_revision(evidence, stem, dict(company=company, listing_date=str(day),
            verification_status="VERIFIED_IN_SNAPSHOT", official_opening_price=102,
            snapshot_file=snap.name, snapshot_sha256=hashlib.sha256(raw).hexdigest()))
        rows.append(row)
    def write():
        with log.open("w", newline="") as stream:
            w = csv.DictWriter(stream, fieldnames=example)
            w.writeheader()
            w.writerows(rows)
    day = policy.CUTOFF + timedelta(days=32)
    write()
    assert len(policy.require_verified_cohort(tmp_path, day)) == 30
    # The 31st eligible IPO and a duplicate cannot replace the late forecast.
    rows[1]["scored_at"] = rows[1]["listing_date"] + "T03:00:00+05:30"
    rows.append(rows[2])
    write()
    with pytest.raises(policy.CohortIncomplete, match="29/30"):
        retrain.evaluate_shadow_promotions(registry, model_log, log, tmp_path / "promotions.csv",
                                          holdout, current_date=day, execute=True)
    assert registry.read_text() == "{}" and not (tmp_path / "promotions.csv").exists()
