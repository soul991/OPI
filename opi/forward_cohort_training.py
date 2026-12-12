"""Fail-closed, repeated 30-listing candidate fits; never promote a model."""

import argparse
import csv
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from opi.evaluation_policy import COHORT_SIZE, CUTOFF, ROOT, cohort_snapshot, cohort_key

REPOSITORY = "soul991/OPI"
ISSUES = f"repos/{REPOSITORY}/issues"
CLAIM_TITLE = f"OPI forward cohort challenger claim: {CUTOFF}/{COHORT_SIZE}"
CLAIM_MARKER = "<!-- opi-reserved-cohort-fit-v1 -->"
COMPLETE_MARKER = "<!-- opi-cohort-fit-upload-complete-v2 -->"
RECOVERY_MARKER = "<!-- opi-cohort-fit-recovery-v1 -->"
BOT = "github-actions[bot]"
BASELINE_COMMIT = "ca57c294433db481f0fc02b58b5d3f3a099faa62"
BASELINE_SHA256 = "cd5f2c850b8c92cebb8cd543da186089c277aba001e784206604c21fdc6aac87"
BASELINE_PATH = Path("data/retraining/historical_master_20261204.csv")


def _baseline_bytes(root):
    data = (root / BASELINE_PATH).read_bytes()
    if hashlib.sha256(data).hexdigest() != BASELINE_SHA256:
        raise ValueError("Frozen historical baseline digest mismatch")
    return data


def title_for(batch):
    return CLAIM_TITLE if batch == 1 else f"{CLAIM_TITLE}/batch-{batch}"


def receipt(snapshot, batch=1):
    slots = [{"listing_date": str(day), "issuer_key": normalized}
             for day, normalized in snapshot.reserved]
    entries = [
        {"slot": (batch - 1) * COHORT_SIZE + i, "issuer": issuer,
         "listing_date": str(day), "predicted_at": snapshot.verified[(day, normalized)]["scored_at"],
         "model_version": snapshot.verified[(day, normalized)]["model_version"],
         "predicted_gain_pct": float(snapshot.verified[(day, normalized)]["pred_gain_pct"]),
         "actual_gain_pct": snapshot.verified[(day, normalized)]["actual_gain_pct"]}
        for i, ((day, normalized), issuer) in enumerate(snapshot.reserved.items(), 1)
        if (day, normalized) in snapshot.verified
    ]
    return {"policy": f"consecutive-{COHORT_SIZE}-after-{CUTOFF}", "batch": batch,
            "reporting_date_ist": str(snapshot.day), "reserved": len(slots),
            "verified": len(entries), "expected": COHORT_SIZE,
            "ready": len(slots) == len(entries) == COHORT_SIZE,
            "slots": slots, "entries": entries,
            "fit_as_of_utc": datetime.now(timezone.utc).isoformat()}


def gh_api(*args):
    return json.loads(subprocess.check_output(["gh", "api", *args], text=True))


def _env(env):
    if (env.get("GITHUB_REPOSITORY"), env.get("GITHUB_REF"), env.get("GITHUB_EVENT_NAME")) != (
            REPOSITORY, "refs/heads/main", "schedule"):
        raise ValueError("This automation can only claim on a scheduled run of OPI main.")
    if not re.fullmatch(r"[0-9]+", env.get("GITHUB_RUN_ID", "")) or not re.fullmatch(
            r"[0-9a-f]{40}", env.get("GITHUB_SHA", "")):
        raise ValueError("A GitHub run ID and pinned source commit are required.")


def _body(report, env):
    payload = json.dumps({"batch": report["batch"], "slots": report["slots"],
                          "fit_as_of_utc": report["fit_as_of_utc"], "source_sha": env["GITHUB_SHA"]},
                         sort_keys=True, separators=(",", ":"))
    return (f"{CLAIM_MARKER}\n{payload}\n\nVerified reserved batch; artifact-only fit, no promotion.\n"
            f"Run: https://github.com/{REPOSITORY}/actions/runs/{env['GITHUB_RUN_ID']}\n"
            f"Source: {env['GITHUB_SHA']}\n"
            "Failed or interrupted attempts remain claimed; inspect before manual recovery.")


def _find_claims(api):
    pages = api("--paginate", "--slurp", f"{ISSUES}?state=all&per_page=100")
    return [i for page in pages for i in page if "pull_request" not in i
            and i.get("user", {}).get("login") == BOT
            and (i.get("body") or "").startswith(CLAIM_MARKER + "\n")]


def _comments(issue, api):
    pages = api("--paginate", "--slurp", f"{ISSUES}/{int(issue['number'])}/comments?per_page=100")
    return [c for page in pages for c in page if c.get("user", {}).get("login") == BOT]


def _complete(issue, api):
    return any((c.get("body") or "").startswith(COMPLETE_MARKER + "\n") for c in _comments(issue, api))


def _attempt_run(issue, comments):
    attempts = [c["body"].splitlines()[1] for c in comments
                if (c.get("body") or "").startswith(RECOVERY_MARKER + "\n")]
    if attempts:
        return int(json.loads(attempts[-1])["run_id"])
    match = re.search(r"/actions/runs/(\d+)", issue.get("body", ""))
    if not match:
        raise ValueError("Claim has no recoverable source run")
    return int(match.group(1))


def _recover(issue, api, env):
    """Retry only after the old job conclusively skipped upload and saved no artifact."""
    run_id = _attempt_run(issue, _comments(issue, api))
    run = api(f"repos/{REPOSITORY}/actions/runs/{run_id}")
    if run.get("status") != "completed" or run.get("conclusion") not in {"failure", "cancelled", "timed_out"}:
        return False
    jobs = api(f"repos/{REPOSITORY}/actions/runs/{run_id}/jobs?per_page=100")
    job_list = jobs.get("jobs", [])
    if jobs.get("total_count") != len(job_list) or len(job_list) != 1:
        return False
    steps = [s for s in job_list[0].get("steps", []) if s.get("name") == "Save candidate and provenance for review"]
    if len(steps) != 1 or steps[0].get("status") != "completed" or steps[0].get("conclusion") != "skipped":
        return False
    artifacts = api(f"repos/{REPOSITORY}/actions/runs/{run_id}/artifacts?per_page=100")
    if artifacts.get("total_count") != 0 or artifacts.get("artifacts") != []:
        return False
    lock = json.loads(issue["body"].splitlines()[1])
    source = lock.get("source_sha", "")
    if not re.fullmatch(r"[0-9a-f]{40}", source) or run.get("head_sha") != source:
        return False
    if run.get("head_branch") != "main" or run.get("head_repository", {}).get("full_name") != REPOSITORY:
        return False
    if run.get("path") != ".github/workflows/forward_cohort_training.yml":
        return False
    if subprocess.run(["git", "merge-base", "--is-ancestor", source, env["GITHUB_SHA"]],
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode != 0:
        return False
    recovery = {"run_id": env["GITHUB_RUN_ID"], "sha": lock["source_sha"],
                "fit_as_of_utc": lock["fit_as_of_utc"]}
    body = RECOVERY_MARKER + "\n" + json.dumps(recovery, sort_keys=True)
    response = api("--method", "POST", f"{ISSUES}/{issue['number']}/comments", "-f", f"body={body}")
    if response.get("user", {}).get("login") != BOT or response.get("body") != body:
        raise RuntimeError("Recovery claim not confirmed; not fitting")
    return recovery["fit_as_of_utc"]


def _check_locked(issue, report):
    try:
        lock = json.loads(issue["body"].splitlines()[1])
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError("Unrecognised previous cohort claim; manual reconciliation required.") from exc
    if lock.get("batch") != report["batch"] or lock.get("slots") != report["slots"]:
        raise ValueError("Previously claimed listing slots changed; manual reconciliation required.")


def claim_once(report, api=gh_api, env=None):
    env = os.environ if env is None else env
    if not report["ready"]:
        return False
    _env(env)
    claims = _find_claims(api)
    if any(i["title"] == title_for(report.get("batch", 1)) for i in claims):
        return False
    result = api("--method", "POST", ISSUES, "-f", f"title={title_for(report.get('batch', 1))}",
                 "-f", f"body={_body(report, env)}")
    if result.get("title") != title_for(report.get("batch", 1)) or result.get("user", {}).get("login") != BOT:
        raise RuntimeError("Could not verify the claim; not fitting.")
    return True


def claim_next(root, api=gh_api, env=None, as_of=None):
    """Select the earliest complete unclaimed cohort; a partial/failed predecessor blocks later fits."""
    env = os.environ if env is None else env
    _env(env)
    claims = _find_claims(api)
    batch = 1
    while True:
        rep = receipt(cohort_snapshot(root, as_of, batch=batch), batch)
        matching = [x for x in claims if x["title"] == title_for(batch)]
        if len(matching) > 1:
            raise ValueError("Duplicate cohort claims; manual reconciliation required.")
        if matching:
            _check_locked(matching[0], rep)
            if not rep["ready"]:
                raise ValueError("Prior batch no longer verifies; manual reconciliation required.")
            if not _complete(matching[0], api):
                recovered_as_of = _recover(matching[0], api, env)
                if recovered_as_of:
                    return batch, matching[0]["number"], recovered_as_of, json.loads(matching[0]["body"].splitlines()[1])["source_sha"]
                raise ValueError("Prior candidate upload unconfirmed; manual recovery required.")
            batch += 1
            continue
        if not rep["ready"]:
            return None
        result = api("--method", "POST", ISSUES, "-f", f"title={title_for(batch)}",
                     "-f", f"body={_body(rep, env)}")
        if (result.get("title") != title_for(batch) or result.get("user", {}).get("login") != BOT
                or not isinstance(result.get("number"), int)):
            raise RuntimeError("Could not verify the claim; not fitting.")
        return batch, result["number"], rep["fit_as_of_utc"], env["GITHUB_SHA"]


def _check_asof(root, prior, fit_as_of):
    """Fail closed on late or undated evidence/corrections in the training input."""
    from scripts.promote_forward_rows import find_verified_evidence
    boundary = datetime.fromisoformat(fit_as_of.replace("Z", "+00:00"))
    if boundary.tzinfo is None or boundary.utcoffset() is None:
        raise ValueError("Fit as-of timestamp must include a timezone")
    ledger = []
    ledger_by_key = {}
    def before(value, what):
        try:
            stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            if stamp.tzinfo is None or stamp.utcoffset() is None or stamp >= boundary:
                raise ValueError
        except (ValueError, TypeError):
            raise ValueError(f"{what} has missing, ambiguous, or post-cutoff provenance") from None
    for key, row in prior.items():
        manifest = find_verified_evidence(row["company"], str(key[0]), root_dir=root)
        if not manifest:
            raise ValueError("Missing verified prior-cohort evidence")
        evidence_time = manifest.get("written_at") or manifest.get("accessed_at")
        before(evidence_time, "Prior evidence")
        manifest_path = Path(manifest["_manifest_path"])
        ledger.append({"issuer": row["company"], "listing_date": str(key[0]),
            "scored_at": row["scored_at"], "actual_gain_pct": row["actual_gain_pct"],
            "features_sha256": hashlib.sha256(row["features_snapshot_json"].encode()).hexdigest(),
            "evidence_file": manifest_path.name, "evidence_manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
            "evidence_available_at": evidence_time, "corrections": []})
        ledger_by_key[key] = ledger[-1]
    for path, stamp_col, relevant in (
        (root / "predictions/outcome_corrections.csv", "corrected_at", lambda key: key in prior),
    ):
        with path.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if relevant(cohort_key(row)):
                    before(row.get(stamp_col), "Training correction")
                    entry = ledger_by_key[cohort_key(row)]
                    entry["corrections"].append({k: row.get(k, "") for k in ("field", "old_value", "new_value", "evidence_path", stamp_col)})
    return ledger


def fit_artifact(root, output, report, commit):
    """Build candidate data from verified completed batches, excluding first holdout."""
    if not report["ready"]:
        raise ValueError("The reserved cohort is incomplete; not fitting.")
    from scripts.promote_forward_rows import promote_forward_rows
    from opi.retrain import train_monthly_shadow_model

    root, output = Path(root).resolve(), Path(output).resolve()
    if output.is_relative_to(root) or output.exists():
        raise ValueError("Challenger output must be a new directory outside the checkout.")
    batch = report.get("batch", 1)
    cutoff = date.fromisoformat(report["slots"][0]["listing_date"])
    # First cohort stays held out; the completed current batch can train, not evaluate, the candidate.
    prior = {}
    for n in range(2, batch + 1):
        snap = cohort_snapshot(root, batch=n)
        if len(snap.reserved) != COHORT_SIZE or len(snap.verified) != COHORT_SIZE:
            raise ValueError("Previous batch is no longer fully verified.")
        prior.update(snap.verified)
    admission_ledger = _check_asof(root, prior, report["fit_as_of_utc"])
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        staged = Path(directory)
        isolated_registry = staged / "registry.json"
        shutil.copyfile(root / "model/registry.json", isolated_registry)
        staged_master = staged / "ipo_master.csv"
        with io.StringIO(_baseline_bytes(root).decode("utf-8"), newline="") as src:
            reader = csv.DictReader(src)
            if not reader.fieldnames or "listing_date" not in reader.fieldnames:
                raise ValueError("Master data lacks listing dates.")
            with staged_master.open("w", newline="", encoding="utf-8") as dst:
                writer = csv.DictWriter(dst, fieldnames=reader.fieldnames)
                writer.writeheader()
                for row in reader:
                    if row["listing_date"]:
                        key = cohort_key(row)
                        if key[0] < cutoff and key[0] <= CUTOFF:
                            writer.writerow(row)
        source = root / "predictions/prediction_log.csv"
        staged_log = staged / "eligible_prior_forward.csv"
        with source.open(newline="", encoding="utf-8") as src:
            reader = csv.DictReader(src)
            with staged_log.open("w", newline="", encoding="utf-8") as dst:
                writer = csv.DictWriter(dst, fieldnames=reader.fieldnames)
                writer.writeheader()
                for row in reader:
                    if row.get("status") == "FORWARD" and cohort_key(row) in prior:
                        selected = prior[cohort_key(row)]
                        if row.get("scored_at") == selected.get("scored_at"):
                            writer.writerow(row)
        promote_forward_rows(apply=True, log_path=staged_log, master_path=staged_master,
                             promotions_path=staged / "promotions.csv", root_dir=root)
        # Governance must actually admit every prior row, not silently train stale data.
        with staged_master.open(newline="", encoding="utf-8") as src:
            admitted = {cohort_key(row) for row in csv.DictReader(src)}
        if set(prior) - admitted:
            raise ValueError("Prior verified rows did not pass training-data governance; manual review required.")
        candidate_dir = staged / "candidate"
        trained = train_monthly_shadow_model(master_path=staged_master,
            holdout_path=root / "data/ipo_holdout_test.csv", registry_path=isolated_registry,
            challengers_dir=candidate_dir, policy_root=root)
        candidate = candidate_dir / Path(trained["artifact_path"]).name
        if hashlib.sha256(candidate.read_bytes()).hexdigest() != trained["sha256"]:
            raise RuntimeError("Artifact digest mismatch.")
        metadata = {**report, "source_sha": commit, "baseline_listing_through": str(CUTOFF),
                    "historical_baseline_commit": BASELINE_COMMIT,
                    "historical_baseline_sha256": BASELINE_SHA256,
                    "first_cohort_permanent_holdout": True,
                    "forward_training_rows": len(prior), "forward_admissions": admission_ledger,
                    "candidate": {**trained, "artifact_path": candidate.name, "registered": False}}
        (candidate_dir / "receipt.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        candidate_dir.rename(output)


def complete_claim(number, batch, artifact_dir, api=gh_api, env=None):
    env = os.environ if env is None else env
    _env(env)
    if not isinstance(number, int) or number <= 0 or batch < 1:
        raise ValueError("Invalid claim.")
    issue = api(f"{ISSUES}/{number}")
    fit_sha = env.get("OPI_FIT_SHA", env["GITHUB_SHA"])
    if not re.fullmatch(r"[0-9a-f]{40}", fit_sha):
        raise ValueError("Invalid pinned fit source")
    original = (f"Run: https://github.com/{REPOSITORY}/actions/runs/{env['GITHUB_RUN_ID']}" in issue.get("body", "")
                and f"Source: {fit_sha}" in issue.get("body", ""))
    recovery_attempts = [json.loads(c["body"].splitlines()[1]) for c in _comments(issue, api)
                         if (c.get("body") or "").startswith(RECOVERY_MARKER + "\n")]
    recovery = next((r for r in reversed(recovery_attempts)
                     if r.get("run_id") == env["GITHUB_RUN_ID"] and r.get("sha") == fit_sha), None)
    authorized = original or recovery is not None
    if issue.get("title") != title_for(batch) or issue.get("user", {}).get("login") != BOT or not authorized:
        raise ValueError("Claim identity does not match.")
    if not _complete(issue, api):
        artifact_dir = Path(artifact_dir)
        receipt_bytes = (artifact_dir / "receipt.json").read_bytes()
        details = json.loads(receipt_bytes)
        if details.get("batch") != batch or details.get("source_sha") != fit_sha:
            raise ValueError("Artifact receipt does not match the claimed run")
        if recovery is not None and details.get("fit_as_of_utc") != recovery.get("fit_as_of_utc"):
            raise ValueError("Artifact as-of does not match recovery claim")
        if original:
            try:
                lock = json.loads(issue["body"].splitlines()[1])
                if details.get("fit_as_of_utc") != lock["fit_as_of_utc"]:
                    raise ValueError("Artifact as-of does not match claim")
            except (IndexError, KeyError, json.JSONDecodeError) as exc:
                raise ValueError("Claim lacks pinned as-of") from exc
        candidate = details["candidate"]
        filename = candidate["artifact_path"]
        if Path(filename).name != filename:
            raise ValueError("Invalid candidate artifact path")
        actual = hashlib.sha256((artifact_dir / filename).read_bytes()).hexdigest()
        if actual != candidate.get("sha256"):
            raise ValueError("Candidate digest mismatch")
        proof = {"batch": batch, "run_id": env["GITHUB_RUN_ID"], "source_sha": fit_sha,
                 "candidate_sha256": actual, "receipt_sha256": hashlib.sha256(receipt_bytes).hexdigest(),
                 "artifact_retention_days": 30}
        body = COMPLETE_MARKER + "\n" + json.dumps(proof, sort_keys=True)
        # A response can be lost after the server wrote the comment. Re-read for
        # the exact bot-authored receipt before a bounded retry; identical duplicate
        # receipts are harmless because completion checks are existential.
        for attempt in range(3):
            try:
                result = api("--method", "POST", f"{ISSUES}/{number}/comments", "-f", f"body={body}")
            except Exception:
                try:
                    if any(c.get("body") == body for c in _comments(issue, api)):
                        break
                except Exception:
                    pass
                if attempt == 2:
                    raise RuntimeError("Completion record unconfirmed; operator reconciliation required") from None
                continue
            if result.get("user", {}).get("login") != BOT or result.get("body") != body:
                raise RuntimeError("Completion record rejected; operator reconciliation required")
            break


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["status", "claim", "fit", "complete"])
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--batch", type=int, default=1)
    parser.add_argument("--issue", type=int)
    parser.add_argument("--fit-as-of")
    args = parser.parse_args(argv)
    first = receipt(cohort_snapshot(args.root), 1)
    print(f"Independent cohort: {first['verified']}/{COHORT_SIZE} verified, {first['reserved']}/{COHORT_SIZE} reserved.")
    if args.command == "status":
        additions = {"ready": first["ready"]}
    elif args.command == "claim":
        result = claim_next(args.root) if first["ready"] else None
        additions = {"claimed": bool(result), "batch": result[0] if result else 0,
                     "issue": result[1] if result else 0, "fit_as_of": result[2] if result else "",
                     "source_sha": result[3] if result else ""}
    elif args.command == "complete":
        if args.issue is None or args.output is None:
            parser.error("complete requires --issue and --output")
        complete_claim(args.issue, args.batch, args.output)
        additions = {}
    else:
        if args.output is None:
            parser.error("fit requires --output")
        if not args.fit_as_of:
            parser.error("fit requires the claimed --fit-as-of timestamp")
        report = receipt(cohort_snapshot(args.root, batch=args.batch), args.batch)
        report["fit_as_of_utc"] = args.fit_as_of
        fit_artifact(args.root, args.output, report, os.environ.get("OPI_FIT_SHA", os.environ.get("GITHUB_SHA")))
        additions = {}
    if additions and os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
            for key, value in additions.items():
                stream.write(f"{key}={str(value).lower()}\n")


if __name__ == "__main__":
    main()
