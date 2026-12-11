import csv
import hashlib
import json
from datetime import date

import pytest

from opi.actuals import write_immutable, write_manifest_revision
from opi.log import LOG_COLUMNS
from opi.outcomes import CORRECTIONS_COLUMNS
from scripts import build_accuracy_tracker as tracker
from scripts.forward_mae import compute_forward_cohort_mae


def write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


@pytest.fixture
def case(tmp_path):
    pred = tmp_path / "predictions"
    data = tmp_path / "data"
    write_csv(data / "ipo_master.csv", ["company", "listing_date", "listing_price"], [])
    write_csv(data / "master_corrections.csv", ["company", "listing_date", "column"], [])
    write_csv(pred / "outcome_corrections.csv", CORRECTIONS_COLUMNS, [])
    write_csv(pred / "missed_forward.csv", ["company", "listing_date"], [])
    row = dict(company="Fixture Co", listing_date="2026-11-20", scored_at="2026-11-18T13:00:00Z",
               pred_gain_pct=17, actual_gain_pct=20, pred_prob_gt10=.8, status="FORWARD",
               features_snapshot_json=json.dumps({"issue_price": 100, "_model_version": "v-test",
                                                  "exchange": "NSE", "conformal_interval_80": [10, 22]}))
    return tmp_path, row


def evidence(root):
    directory = root / "data/evidence/actuals"
    directory.mkdir(parents=True)
    stem = "2026-11-20_fixture-co"
    raw = b"Fixture Co official opening 120"
    path = write_immutable(directory, stem, ".txt", raw)
    manifest = write_manifest_revision(directory, stem, dict(
        company="Fixture Co", listing_date="2026-11-20", verification_status="VERIFIED_IN_SNAPSHOT",
        official_opening_price=120, snapshot_file=path.name, snapshot_sha256=hashlib.sha256(raw).hexdigest()))
    return path, manifest


def run(case, day=21, extra=()):
    root, row = case
    pred = root / "predictions"
    write_csv(pred / "prediction_log.csv", LOG_COLUMNS, [row, *extra])
    tracker.build(root, date(2026, 11, day))
    return tracker.read_rows(pred / "accuracy_tracker.csv"), (pred / "accuracy_summary.md").read_text()


def test_pending(case):
    assert run(case, day=19)[0][0]["status"] == "PENDING"


def test_awaiting_actual(case):
    case[1]["actual_gain_pct"] = ""
    r = run(case)[0][0]
    assert r["status"] == "AWAITING_VERIFIED_ACTUAL" and not r["actual_listing_price"]


def test_resolved_and_forward_agreement(case):
    root, _ = case
    evidence(root)
    rows, summary = run(case)
    r = rows[0]
    assert (r["status"], r["actual_listing_price"], r["error_pct"], r["within_interval"]) == ("RESOLVED", "120.00", "-3.0", "TRUE")
    pred = root / "predictions"
    reference = compute_forward_cohort_mae(pred / "prediction_log.csv", pred / "outcome_corrections.csv", root / "data/evidence/actuals")
    assert f'| All | {reference["n"]} | {reference["mae"]:.4f} |' in summary


def test_correction(case):
    root, row = case
    row["actual_gain_pct"] = 25
    _, manifest = evidence(root)
    write_csv(root / "predictions/outcome_corrections.csv", CORRECTIONS_COLUMNS, [
        dict(company=row["company"], listing_date=row["listing_date"], field="actual_gain_pct",
             old_value=25, new_value=20, evidence_path=str(manifest.relative_to(root)))])
    r = run(case)[0][0]
    assert (r["outcome_corrected"], r["actual_gain_pct"], r["status"]) == ("TRUE", "20.0", "RESOLVED")


def test_late_prediction(case):
    evidence(case[0])
    case[1]["scored_at"] = "2026-11-20T23:00:00Z"
    rows, summary = run(case)
    assert rows[0]["prediction_made_before_listing"] == "FALSE"
    assert "| All | 0 |" in summary


def test_duplicate(case):
    evidence(case[0])
    rows, summary = run(case, extra=[dict(case[1], scored_at="2026-11-19T10:00:00Z")])
    assert len(rows) == 2 and "Duplicate" in rows[1]["notes"] and "| All | 1 |" in summary


def test_missing_or_corrupt_snapshot(case):
    path, _ = evidence(case[0])
    path.write_bytes(b"corrupt")
    assert run(case)[0][0]["status"] == "AWAITING_VERIFIED_ACTUAL"
    path.unlink()
    assert not run(case)[0][0]["actual_listing_price"]


def test_idempotent(case):
    evidence(case[0])
    run(case)
    paths = list((case[0] / "predictions").glob("accuracy_*"))
    before = [p.read_bytes() for p in paths]
    tracker.build(case[0], date(2026, 11, 21))
    assert len(paths) == 2 and before == [p.read_bytes() for p in paths]


def test_atomic_write_preserves_old_file(tmp_path, monkeypatch):
    path = tmp_path / "output.csv"
    path.write_bytes(b"previous")

    def reject(pending, destination):
        assert pending.parent == path.parent and destination == path
        assert pending.read_bytes() == b"replacement"
        raise OSError("injected failure")

    monkeypatch.setattr(tracker.os, "replace", reject)
    with pytest.raises(OSError, match="injected failure"):
        tracker.atomic_write(path, "replacement")
    assert path.read_bytes() == b"previous" and list(tmp_path.iterdir()) == [path]


def test_tracker_resolves_recorded_model_not_current_champion(case):
    root, row = case
    registry = root / "model" / "registry.json"
    registry.parent.mkdir()
    registry.write_text(json.dumps({"active_champion": "other", "models": {
        "v-test": {"model_version": "v-test", "model_name": "OPI-v-test-2026-11-01-" + "a" * 32},
        "other": {"model_version": "other", "model_name": "OPI-other"},
    }}))
    before = row["features_snapshot_json"]
    record = run(case)[0][0]
    assert record["model_version"] == "v-test"
    assert record["model_name"] == "OPI-v-test-2026-11-01-" + "a" * 32
    assert row["features_snapshot_json"] == before


def test_tracker_unknown_model_without_recorded_id(case):
    root, row = case
    row["features_snapshot_json"] = "{}"
    record = run(case)[0][0]
    assert record["model_version"] == ""
    assert record["model_name"] == "OPI unknown model (no recorded model version)"


def test_tracker_frozen_snapshot_id_wins_over_unfrozen_row_field(case):
    root, row = case
    result = tracker.convert(dict(row, model_version="other"), root, None, {}, set(), date(2026, 11, 19))
    assert result["model_version"] == "v-test"
    assert "training date unknown" in result["model_name"]
