import csv
import hashlib
import json
from datetime import timedelta

import pytest

from opi import evaluation_policy as policy
from opi import forward_cohort_training as trigger
from opi import retrain
from opi.actuals import write_immutable, write_manifest_revision
from opi.log import LOG_COLUMNS
from opi.outcomes import CORRECTIONS_COLUMNS
from scripts import build_accuracy_tracker as tracker


def write_csv(path, columns, rows=()):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


@pytest.fixture
def dataset(tmp_path):
    root = tmp_path / "repo"
    pred = root / "predictions"
    data = root / "data"
    evidence = data / "evidence/actuals"
    evidence.mkdir(parents=True)
    pred.mkdir()
    (root / "model").mkdir()
    (root / "model/registry.json").write_text('{"active_champion":"live","models":{}}')
    write_csv(data / "ipo_master.csv", ["company", "listing_date", "listing_price"])
    write_csv(data / "ipo_holdout_test.csv", ["company", "listing_date"])
    write_csv(data / "master_corrections.csv", ["company", "listing_date", "column"])
    write_csv(pred / "outcome_corrections.csv", CORRECTIONS_COLUMNS)
    write_csv(pred / "missed_forward.csv", ["company", "listing_date"])
    rows, manifests, snapshots = [], [], []
    for number in range(1, 32):
        day = policy.CUTOFF + timedelta(days=number)
        company = f"Issuer {number}"
        snap = json.dumps({"issue_price": 100, "_model_version": "v-test"})
        raw = f"{company} {day} opened at 102".encode()
        stem = f"{day}_issuer-{number}"
        file = write_immutable(evidence, stem, ".txt", raw)
        manifest = write_manifest_revision(evidence, stem, dict(company=company, listing_date=str(day),
            verification_status="VERIFIED_IN_SNAPSHOT", official_opening_price=102,
            snapshot_file=file.name, snapshot_sha256=hashlib.sha256(raw).hexdigest()))
        rows.append(dict(company=company, listing_date=str(day), status="FORWARD", pred_gain_pct=1.5,
                         actual_gain_pct=2, scored_at=f"{day-timedelta(days=1)}T19:00:00+05:30",
                         features_snapshot_json=snap))
        manifests.append(manifest)
        snapshots.append(file)
    write_csv(pred / "prediction_log.csv", LOG_COLUMNS, rows)
    return root, rows, manifests, snapshots


def evaluation(dataset):
    root = dataset[0]
    return trigger.receipt(policy.cohort_snapshot(root, policy.CUTOFF + timedelta(days=35)))


def test_missing_first_slot_cannot_be_replaced_by_31st(dataset):
    root, rows, _, _ = dataset
    missed = dict(company=rows[0]["company"], listing_date=rows[0]["listing_date"])
    write_csv(root / "predictions/missed_forward.csv", ["company", "listing_date"], [missed])
    write_csv(root / "predictions/prediction_log.csv", LOG_COLUMNS, rows[1:] + [rows[2]])
    report = evaluation(dataset)
    assert (report["verified"], report["reserved"], report["ready"]) == (29, 30, False)
    assert trigger.claim_once(report, api=lambda *args: pytest.fail("called GitHub early")) is False
    with pytest.raises(ValueError, match="incomplete"):
        trigger.fit_artifact(root, root.parent / "unused", report, "test")
    tracker.build(root, policy.CUTOFF + timedelta(days=35))
    csv_rows = tracker.read_rows(root / "predictions/accuracy_tracker.csv")
    missed_row = next(r for r in csv_rows if r["company"] == rows[0]["company"])
    assert (missed_row["cohort_slot"], missed_row["status"], missed_row["cohort_counted"]) == ("1", "MISSED_FORWARD", "FALSE")
    assert csv_rows[-1]["cohort_slot"] == ""
    assert sum(r["cohort_counted"] == "TRUE" for r in csv_rows) == 29


def test_evidence_correction_can_break_ready_without_rewriting_forecasts(dataset):
    root, rows, manifests, _ = dataset
    report = evaluation(dataset)
    assert (report["verified"], report["reserved"], report["ready"]) == (30, 30, True)
    assert report["entries"][0]["model_version"] == "v-test"
    pred = root / "predictions"
    unchanged = (pred / "prediction_log.csv").read_bytes()
    correction = dict(company=rows[0]["company"], listing_date=rows[0]["listing_date"],
                      field="actual_gain_pct", old_value=2, new_value=3,
                      evidence_path=str(manifests[0].relative_to(root)))
    # The correction is newer, but the recorded evidence still shows 2%; fail closed.
    write_csv(pred / "outcome_corrections.csv", CORRECTIONS_COLUMNS, [correction])
    assert evaluation(dataset)["verified"] == 29
    assert (pred / "prediction_log.csv").read_bytes() == unchanged

    raw = f"{rows[0]['company']} {rows[0]['listing_date']} opened at 103".encode()
    stem = f"{rows[0]['listing_date']}_issuer-1"
    updated = write_immutable(manifests[0].parent, stem, ".txt", raw)
    latest = write_manifest_revision(manifests[0].parent, stem, dict(
        company=rows[0]["company"], listing_date=rows[0]["listing_date"],
        verification_status="VERIFIED_IN_SNAPSHOT", official_opening_price=103,
        snapshot_file=updated.name, snapshot_sha256=hashlib.sha256(raw).hexdigest()))
    correction["evidence_path"] = str(latest.relative_to(root))
    write_csv(pred / "outcome_corrections.csv", CORRECTIONS_COLUMNS, [correction])
    corrected = evaluation(dataset)
    assert corrected["ready"] and corrected["entries"][0]["actual_gain_pct"] == 3
    assert corrected["entries"][0]["predicted_gain_pct"] == 1.5
    assert (pred / "prediction_log.csv").read_bytes() == unchanged


def test_missing_snapshot_breaks_ready(dataset):
    assert evaluation(dataset)["ready"]
    dataset[3][10].unlink()
    assert evaluation(dataset)["verified"] == 29


def test_exact_30_claim_once_even_when_closed_and_corrected(dataset):
    report = evaluation(dataset)
    bot_issue = {"title": trigger.CLAIM_TITLE, "user": {"login": trigger.BOT},
                 "body": trigger.CLAIM_MARKER + "\nrecord", "state": "closed"}
    bogus_issue = {**bot_issue, "user": {"login": "anonymous"}}
    pages, writes = [[bogus_issue]], []

    def api(*args):
        if "--paginate" in args:
            assert "state=all" in args[-1]
            return pages
        writes.append(args)
        pages.append([bot_issue])
        return bot_issue

    env = {"GITHUB_REPOSITORY": trigger.REPOSITORY, "GITHUB_REF": "refs/heads/main",
           "GITHUB_EVENT_NAME": "schedule", "GITHUB_RUN_ID": "42", "GITHUB_SHA": "a" * 40}
    assert trigger.claim_once(report, api=api, env=env)
    assert not trigger.claim_once(report, api=api, env=env)
    amended = {**report, "entries": report["entries"][1:]}
    assert not trigger.claim_once(amended, api=api, env=env)
    assert len(writes) == 1
    with pytest.raises(ValueError, match="OPI main"):
        trigger.claim_once(report, api=api, env={**env, "GITHUB_REF": "refs/heads/other"})


def test_fit_entrypoint_writes_candidate_and_receipt_only(dataset, tmp_path, monkeypatch):
    root = dataset[0]
    original_registry = (root / "model/registry.json").read_bytes()
    original_forecast = (root / "predictions/prediction_log.csv").read_bytes()
    binary = b"verified synthetic candidate"

    def train(**kwargs):
        target = kwargs["challengers_dir"]
        isolated_registry = kwargs["registry_path"]
        assert not isolated_registry.is_relative_to(root)
        assert isolated_registry.read_bytes() == original_registry
        assert kwargs["master_path"] == root / "data/ipo_master.csv"
        assert kwargs["holdout_path"] == root / "data/ipo_holdout_test.csv"
        target.mkdir()
        (target / "candidate.joblib").write_bytes(binary)
        isolated_registry.write_text("hypothetical shadow registry")
        return {"artifact_path": "model/challengers/candidate.joblib",
                "sha256": hashlib.sha256(binary).hexdigest(), "active_champion": "live"}

    monkeypatch.setattr(retrain, "train_monthly_shadow_model", train)
    monkeypatch.setattr(trigger, "cohort_snapshot", lambda view_root: policy.cohort_snapshot(
        view_root, policy.CUTOFF + timedelta(days=35)))
    output = tmp_path / "artifact"
    monkeypatch.setenv("GITHUB_SHA", "a" * 40)
    trigger.main(["fit", "--root", str(root), "--output", str(output)])
    receipt = json.loads((output / "receipt.json").read_text())
    assert (receipt["verified"], receipt["source_sha"], receipt["candidate"]["registered"]) == (30, "a" * 40, False)
    assert (output / "candidate.joblib").read_bytes() == binary
    assert len(list(output.iterdir())) == 2
    assert (root / "model/registry.json").read_bytes() == original_registry
    assert (root / "predictions/prediction_log.csv").read_bytes() == original_forecast
    with pytest.raises(ValueError, match="outside"):
        trigger.fit_artifact(root, root / "candidate", evaluation(dataset), "test")
