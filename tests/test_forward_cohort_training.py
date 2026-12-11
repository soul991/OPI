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
    for number in range(1, 92):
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
    monkeypatch.setattr(trigger, "_baseline_bytes", lambda root: (root / "data/ipo_master.csv").read_bytes())
    original_registry = (root / "model/registry.json").read_bytes()
    original_forecast = (root / "predictions/prediction_log.csv").read_bytes()
    binary = b"verified synthetic candidate"

    def train(**kwargs):
        target = kwargs["challengers_dir"]
        isolated_registry = kwargs["registry_path"]
        assert not isolated_registry.is_relative_to(root)
        assert isolated_registry.read_bytes() == original_registry
        assert not kwargs["master_path"].is_relative_to(root)
        assert kwargs["policy_root"] == root
        assert kwargs["holdout_path"] == root / "data/ipo_holdout_test.csv"
        target.mkdir()
        (target / "candidate.joblib").write_bytes(binary)
        isolated_registry.write_text("hypothetical shadow registry")
        return {"artifact_path": "model/challengers/candidate.joblib",
                "sha256": hashlib.sha256(binary).hexdigest(), "active_champion": "live"}

    monkeypatch.setattr(retrain, "train_monthly_shadow_model", train)
    monkeypatch.setattr(trigger, "cohort_snapshot", lambda view_root, *args, **kwargs: policy.cohort_snapshot(
        view_root, policy.CUTOFF + timedelta(days=35), **kwargs))
    output = tmp_path / "artifact"
    monkeypatch.setenv("GITHUB_SHA", "a" * 40)
    trigger.main(["fit", "--root", str(root), "--output", str(output), "--fit-as-of", "2030-01-01T00:00:00+00:00"])
    receipt = json.loads((output / "receipt.json").read_text())
    assert (receipt["verified"], receipt["source_sha"], receipt["candidate"]["registered"]) == (30, "a" * 40, False)
    assert (output / "candidate.joblib").read_bytes() == binary
    assert len(list(output.iterdir())) == 2
    assert (root / "model/registry.json").read_bytes() == original_registry
    assert (root / "predictions/prediction_log.csv").read_bytes() == original_forecast
    with pytest.raises(ValueError, match="outside"):
        trigger.fit_artifact(root, root / "candidate", evaluation(dataset), "test")


@pytest.mark.parametrize("number,batch,count,ready", [(29,1,29,False),(30,1,30,True),(31,2,1,False),(59,2,29,False),(60,2,30,True)])
def test_sequential_boundary_counts(dataset, number, batch, count, ready):
    root = dataset[0]
    snapshot = policy.cohort_snapshot(root, policy.CUTOFF + timedelta(days=number), batch=batch)
    result = trigger.receipt(snapshot, batch)
    assert (result["verified"], result["ready"]) == (count, ready)


def test_sequential_claims_require_prior_success_and_locked_slots(dataset):
    root = dataset[0]
    issues, comments = [], {}
    env = {"GITHUB_REPOSITORY": trigger.REPOSITORY, "GITHUB_REF": "refs/heads/main",
           "GITHUB_EVENT_NAME": "schedule", "GITHUB_RUN_ID": "42", "GITHUB_SHA": "a" * 40}
    def api(*args):
        if any(a.startswith("repos/soul991/OPI/actions/runs/") for a in args):
            return {"status": "in_progress"}
        path = next(a for a in args if a.startswith(trigger.ISSUES))
        if "--paginate" in args:
            if path.endswith("comments?per_page=100"):
                return [comments.get(int(path.split("/")[-2]), [])]
            return [issues]
        if "POST" in args:
            title = next(a[6:] for a in args if a.startswith("title="))
            body = next(a[5:] for a in args if a.startswith("body="))
            issue = {"number": len(issues)+1, "title": title, "body": body, "user": {"login": trigger.BOT}}
            issues.append(issue)
            return issue
        raise AssertionError(args)
    later = policy.CUTOFF + timedelta(days=60)
    assert trigger.claim_next(root, api, env, later) [:2] == (1, 1)
    with pytest.raises(ValueError, match="upload unconfirmed"):
        trigger.claim_next(root, api, env, later)
    comments[1] = [{"user": {"login": trigger.BOT}, "body": trigger.COMPLETE_MARKER + "\ncompleted"}]
    assert trigger.claim_next(root, api, env, later) [:2] == (2, 2)
    with pytest.raises(ValueError, match="upload unconfirmed"):
        trigger.claim_next(root, api, env, later)
    issue = issues[0]
    lock = json.loads(issue["body"].splitlines()[1]); lock["slots"][0]["issuer_key"] = "wrong"
    issue["body"] = trigger.CLAIM_MARKER + "\n" + json.dumps(lock)
    with pytest.raises(ValueError, match="listing slots changed"):
        trigger.claim_next(root, api, env, later)


def test_batch_three_uses_prior_not_current_and_cuts_same_day(dataset, tmp_path, monkeypatch):
    from scripts import promote_forward_rows as promotion
    root, rows, *_ = dataset
    monkeypatch.setattr(trigger, "_baseline_bytes", lambda root: (root / "data/ipo_master.csv").read_bytes())
    dates = [r["listing_date"] for r in rows]
    master = root / "data/ipo_master.csv"
    write_csv(master, ["company", "listing_date", "listing_price"], [
        {"company": "historical", "listing_date": "2020-01-01", "listing_price": "10"},
        {"company": "Issuer 61", "listing_date": dates[60], "listing_price": "10"},
        {"company": "Issuer 86", "listing_date": dates[85], "listing_price": "10"},
    ])
    def promote(**kw):
        with kw["log_path"].open() as f:
            names = {r["company"] for r in csv.DictReader(f)}
        assert names == {f"Issuer {n}" for n in range(31, 91)}
        assert not kw["master_path"].is_relative_to(root)
        with kw["master_path"].open("a", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["company", "listing_date", "listing_price"])
            writer.writerows({"company": r["company"], "listing_date": r["listing_date"], "listing_price": "102"} for r in rows[30:90])
        return []
    def train(**kw):
        with kw["master_path"].open() as f:
            names = {r["company"] for r in csv.DictReader(f)}
        assert names == {"historical"} | {f"Issuer {n}" for n in range(31, 91)}
        assert kw["policy_root"] == root
        target = kw["challengers_dir"]; target.mkdir()
        (target / "candidate.joblib").write_bytes(b"candidate")
        return {"artifact_path": "candidate.joblib", "sha256": hashlib.sha256(b"candidate").hexdigest()}
    original = trigger.cohort_snapshot
    monkeypatch.setattr(trigger, "cohort_snapshot", lambda r, *a, **k: original(r, policy.CUTOFF + timedelta(days=95), **k))
    monkeypatch.setattr(promotion, "promote_forward_rows", promote)
    monkeypatch.setattr(retrain, "train_monthly_shadow_model", train)
    report = trigger.receipt(original(root, policy.CUTOFF + timedelta(days=95), batch=3), 3)
    trigger.fit_artifact(root, tmp_path / "candidate", report, "abc")
    result = json.loads((tmp_path / "candidate/receipt.json").read_text())
    assert result["forward_training_rows"] == 60
    assert result["baseline_listing_through"] == str(policy.CUTOFF)


def test_real_promotion_into_prior_batch_stage(dataset, tmp_path, monkeypatch):
    from scripts.promote_forward_rows import MASTER_COLUMNS
    root, rows, *_ = dataset
    monkeypatch.setattr(trigger, "_baseline_bytes", lambda root: (root / "data/ipo_master.csv").read_bytes())
    write_csv(root / "data/ipo_master.csv", MASTER_COLUMNS, [{"company": "Historic", "listing_date": "2020-01-01", "issue_price": 100, "listing_gain_pct": 1}])
    master_before = (root / "data/ipo_master.csv").read_bytes()
    original = trigger.cohort_snapshot
    monkeypatch.setattr(trigger, "cohort_snapshot", lambda r, *a, **k: original(r, policy.CUTOFF + timedelta(days=95), **k))
    def train(**kw):
        with kw["master_path"].open() as f:
            records = list(csv.DictReader(f))
        assert len(records) == 61
        assert {r["company"] for r in records[1:]} == {f"Issuer {n}" for n in range(31, 91)}
        assert all(r["issue_price"] == "100" and float(r["listing_gain_pct"]) == 2 for r in records[1:])
        target = kw["challengers_dir"]; target.mkdir()
        (target / "candidate.joblib").write_bytes(b"offline")
        return {"artifact_path": "candidate.joblib", "sha256": hashlib.sha256(b"offline").hexdigest()}
    monkeypatch.setattr(retrain, "train_monthly_shadow_model", train)
    report = trigger.receipt(original(root, policy.CUTOFF + timedelta(days=95), batch=3), 3)
    trigger.fit_artifact(root, tmp_path / "candidate", report, "synthetic")
    assert (root / "data/ipo_master.csv").read_bytes() == master_before


def test_recovery_only_when_upload_was_conclusively_skipped(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(trigger.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(returncode=0))
    issue = {"number": 8, "body": trigger.CLAIM_MARKER + "\n" + json.dumps({"source_sha": "b" * 40, "fit_as_of_utc": "2027-01-01T00:00:00+00:00"}) + "\nRun: https://github.com/soul991/OPI/actions/runs/12"}
    env = {"GITHUB_RUN_ID": "15", "GITHUB_SHA": "c" * 40}
    state = {"status": "completed", "conclusion": "failure", "upload": "skipped", "artifacts": []}
    def api(*args):
        if "--method" in args:
            body = next(a[5:] for a in args if a.startswith("body="))
            return {"user": {"login": trigger.BOT}, "body": body}
        if "--paginate" in args:
            return [[]]
        path = args[-1]
        if "/jobs?" in path:
            return {"total_count": 1, "jobs": [{"steps": [{"name": "Save candidate and provenance for review", "status": "completed", "conclusion": state["upload"]}]}]}
        if "/artifacts?" in path:
            return {"total_count": len(state["artifacts"]), "artifacts": state["artifacts"]}
        return {"status": state["status"], "conclusion": state["conclusion"], "head_sha": "b" * 40,
                "head_branch": "main", "head_repository": {"full_name": trigger.REPOSITORY},
                "path": ".github/workflows/forward_cohort_training.yml"}
    assert trigger._recover(issue, api, env)
    state["artifacts"] = [{"id": 3}]
    assert not trigger._recover(issue, api, env)
    state["artifacts"] = []; state["upload"] = "success"
    assert not trigger._recover(issue, api, env)
    state["upload"] = "skipped"; state["status"] = "in_progress"
    assert not trigger._recover(issue, api, env)


def test_late_or_undated_correction_blocks_asof(dataset):
    root, rows, *_ = dataset
    key = policy.cohort_key(rows[30])
    correction = {"company": rows[30]["company"], "listing_date": rows[30]["listing_date"],
                  "field": "actual_gain_pct", "old_value": 2, "new_value": 2,
                  "corrected_at": "2027-12-30T00:00:00+00:00"}
    write_csv(root / "predictions/outcome_corrections.csv", CORRECTIONS_COLUMNS, [correction])
    with pytest.raises(ValueError, match="post-cutoff provenance"):
        trigger._check_asof(root, {key: rows[30]}, "2027-02-03T00:00:00+00:00")
    correction["corrected_at"] = ""
    write_csv(root / "predictions/outcome_corrections.csv", CORRECTIONS_COLUMNS, [correction])
    with pytest.raises(ValueError, match="post-cutoff provenance"):
        trigger._check_asof(root, {key: rows[30]}, "2027-02-03T00:00:00+00:00")


def test_frozen_historical_baseline_integrity(tmp_path):
    source = trigger.ROOT / trigger.BASELINE_PATH
    assert hashlib.sha256(source.read_bytes()).hexdigest() == trigger.BASELINE_SHA256
    target = tmp_path / trigger.BASELINE_PATH
    target.parent.mkdir(parents=True)
    target.write_bytes(source.read_bytes())
    assert trigger._baseline_bytes(tmp_path) == source.read_bytes()
    target.write_bytes(target.read_bytes() + b"tampered")
    with pytest.raises(ValueError, match="digest mismatch"):
        trigger._baseline_bytes(tmp_path)


def test_completion_records_digests_and_rejects_tampered_candidate(tmp_path):
    env = {"GITHUB_REPOSITORY": trigger.REPOSITORY, "GITHUB_REF": "refs/heads/main",
           "GITHUB_EVENT_NAME": "schedule", "GITHUB_RUN_ID": "42", "GITHUB_SHA": "a" * 40}
    issue = {"number": 1, "title": trigger.CLAIM_TITLE, "user": {"login": trigger.BOT},
             "body": trigger.CLAIM_MARKER + "\n" + json.dumps({"fit_as_of_utc": "2026-12-11T12:00:00+00:00"}) + f"\nRun: https://github.com/{trigger.REPOSITORY}/actions/runs/42\nSource: {env['GITHUB_SHA']}"}
    binary = b"synthetic candidate"
    (tmp_path / "candidate.joblib").write_bytes(binary)
    (tmp_path / "receipt.json").write_text(json.dumps({"batch": 1, "source_sha": env["GITHUB_SHA"], "fit_as_of_utc": "2026-12-11T12:00:00+00:00",
        "candidate": {"artifact_path": "candidate.joblib", "sha256": hashlib.sha256(binary).hexdigest()}}))
    comments = []
    def api(*args):
        if "--paginate" in args:
            return [comments]
        if "POST" in args:
            body = next(a[5:] for a in args if a.startswith("body="))
            comment = {"body": body, "user": {"login": trigger.BOT}}
            comments.append(comment)
            return comment
        return issue
    trigger.complete_claim(1, 1, tmp_path, api, env)
    proof = json.loads(comments[0]["body"].splitlines()[1])
    assert proof["candidate_sha256"] == hashlib.sha256(binary).hexdigest()
    comments.clear()
    (tmp_path / "candidate.joblib").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="digest mismatch"):
        trigger.complete_claim(1, 1, tmp_path, api, env)
    assert not comments


def test_prior_late_correction_before_fit_is_admitted_with_ledger(dataset):
    root, rows, *_ = dataset
    key = policy.cohort_key(rows[30])
    correction = {"company": rows[30]["company"], "listing_date": rows[30]["listing_date"],
                  "field": "actual_gain_pct", "old_value": 2, "new_value": 2,
                  "corrected_at": "2027-02-10T00:00:00+00:00"}
    write_csv(root / "predictions/outcome_corrections.csv", CORRECTIONS_COLUMNS, [correction])
    ledger = trigger._check_asof(root, {key: rows[30]}, "2027-02-12T00:00:00+00:00")
    assert ledger[0]["corrections"][0]["corrected_at"] == correction["corrected_at"]
    assert len(ledger[0]["features_sha256"]) == 64


def test_batch_two_includes_completed_rows_and_replays_identical_inputs(dataset, tmp_path, monkeypatch):
    from scripts.promote_forward_rows import MASTER_COLUMNS
    root, rows, manifests, _ = dataset
    write_csv(root / "data/ipo_master.csv", MASTER_COLUMNS, [{"company": "Historic", "listing_date": "2020-01-01", "issue_price": 100, "listing_gain_pct": 1}])
    monkeypatch.setattr(trigger, "_baseline_bytes", lambda root: (root / "data/ipo_master.csv").read_bytes())
    correction = {"company": rows[30]["company"], "listing_date": rows[30]["listing_date"],
        "field": "actual_gain_pct", "old_value": 2, "new_value": 2,
        "evidence_path": str(manifests[30].relative_to(root)), "corrected_at": "2027-02-10T00:00:00+00:00"}
    write_csv(root / "predictions/outcome_corrections.csv", CORRECTIONS_COLUMNS, [correction])
    original = trigger.cohort_snapshot
    monkeypatch.setattr(trigger, "cohort_snapshot", lambda r, *a, **k: original(r, policy.CUTOFF + timedelta(days=95), **k))
    seen = []
    def train(**kw):
        with kw["master_path"].open() as f:
            records = list(csv.DictReader(f))
        names = {r["company"] for r in records}
        assert names == {"Historic"} | {f"Issuer {n}" for n in range(31, 61)}
        seen.append(hashlib.sha256(kw["master_path"].read_bytes()).hexdigest())
        target = kw["challengers_dir"]; target.mkdir()
        (target / "candidate.joblib").write_bytes(b"offline")
        return {"artifact_path": "candidate.joblib", "sha256": hashlib.sha256(b"offline").hexdigest()}
    monkeypatch.setattr(retrain, "train_monthly_shadow_model", train)
    report = trigger.receipt(original(root, policy.CUTOFF + timedelta(days=95), batch=2), 2)
    report["fit_as_of_utc"] = "2027-02-12T00:00:00+00:00"
    for suffix in ("a", "b"):
        trigger.fit_artifact(root, tmp_path / suffix, report, "same-source")
    a = json.loads((tmp_path / "a/receipt.json").read_text())
    b = json.loads((tmp_path / "b/receipt.json").read_text())
    assert seen[0] == seen[1]
    assert a["forward_training_rows"] == 30
    assert a["forward_admissions"] == b["forward_admissions"]
    assert any(x["corrections"] for x in a["forward_admissions"])


def test_recovery_uses_real_ancestor_check_and_original_identity():
    import subprocess
    repo = trigger.ROOT
    current = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
    source = subprocess.check_output(["git", "rev-parse", "HEAD^"], cwd=repo, text=True).strip()
    lock = {"source_sha": source, "fit_as_of_utc": "2026-12-11T12:00:00+00:00"}
    issue = {"number": 11, "body": trigger.CLAIM_MARKER + "\n" + json.dumps(lock) +
             "\nRun: https://github.com/soul991/OPI/actions/runs/12"}
    sent = []
    def api(*args):
        if "--paginate" in args:
            return [[]]
        if "POST" in args:
            body = next(x[5:] for x in args if x.startswith("body="))
            sent.append(json.loads(body.splitlines()[1]))
            return {"body": body, "user": {"login": trigger.BOT}}
        if "/jobs?" in args[-1]:
            return {"total_count": 1, "jobs": [{"steps": [{"name": "Save candidate and provenance for review", "status": "completed", "conclusion": "skipped"}]}]}
        if "/artifacts?" in args[-1]:
            return {"total_count": 0, "artifacts": []}
        return {"status": "completed", "conclusion": "failure", "head_sha": source,
                "head_branch": "main", "head_repository": {"full_name": trigger.REPOSITORY},
                "path": ".github/workflows/forward_cohort_training.yml"}
    with __import__("unittest.mock", fromlist=["patch"]).patch("os.getcwd", return_value=str(repo)):
        # pytest's process cwd is the repository in CI, so the real git ancestry check runs there.
        assert trigger._recover(issue, api, {"GITHUB_RUN_ID": "20", "GITHUB_SHA": current}) == lock["fit_as_of_utc"]
    assert sent[0]["sha"] == source and sent[0]["fit_as_of_utc"] == lock["fit_as_of_utc"]


def test_completion_lost_response_readback_and_confirmed_rejection(tmp_path):
    env = {"GITHUB_REPOSITORY": trigger.REPOSITORY, "GITHUB_REF": "refs/heads/main",
           "GITHUB_EVENT_NAME": "schedule", "GITHUB_RUN_ID": "42", "GITHUB_SHA": "a" * 40}
    timestamp = "2026-12-11T12:00:00+00:00"
    issue = {"number": 1, "title": trigger.CLAIM_TITLE, "user": {"login": trigger.BOT},
             "body": trigger.CLAIM_MARKER + "\n" + json.dumps({"fit_as_of_utc": timestamp}) + f"\nRun: https://github.com/{trigger.REPOSITORY}/actions/runs/42\nSource: {env['GITHUB_SHA']}"}
    binary = b"synthetic candidate"
    (tmp_path / "candidate.joblib").write_bytes(binary)
    (tmp_path / "receipt.json").write_text(json.dumps({"batch": 1, "source_sha": env["GITHUB_SHA"], "fit_as_of_utc": timestamp,
        "candidate": {"artifact_path": "candidate.joblib", "sha256": hashlib.sha256(binary).hexdigest()}}))
    comments, posts = [], []
    def lost(*args):
        if "--paginate" in args: return [comments]
        if "POST" in args:
            body = next(a[5:] for a in args if a.startswith("body="))
            posts.append(body); comments.append({"body": body, "user": {"login": trigger.BOT}})
            raise OSError("response lost after write")
        return issue
    trigger.complete_claim(1, 1, tmp_path, lost, env)
    assert len(posts) == len(comments) == 1
    comments.clear(); posts.clear()
    def rejected(*args):
        if "--paginate" in args: return [[]]
        if "POST" in args:
            posts.append(args)
            return {"body": "rejected", "user": {"login": "not-the-bot"}}
        return issue
    with pytest.raises(RuntimeError, match="rejected"):
        trigger.complete_claim(1, 1, tmp_path, rejected, env)
    assert len(posts) == 1


def test_workflow_uses_claimed_revision_python_and_lock_for_fit_and_completion():
    workflow = (trigger.ROOT / ".github/workflows/forward_cohort_training.yml").read_text()
    names = ["Check out the exact claimed source", "Select claimed source Python",
             "Install claimed source dependencies in an isolated environment",
             "Fit a challenger outside the checkout", "Record successful upload"]
    positions = [workflow.index("- name: " + name) for name in names]
    assert positions == sorted(positions)
    assert "python-version-file: .python-version" in workflow[positions[1]:positions[2]]
    assert "--require-hashes -r requirements.lock" in workflow[positions[2]:positions[3]]
    for i in (3, 4):
        chunk = workflow[positions[i]:positions[i + 1]] if i < 4 else workflow[positions[i]:]
        assert '"$RUNNER_TEMP/opi-fit-venv/bin/python"' in chunk
        assert "if: steps.fit_claim.outputs.claimed == 'true'" in chunk
