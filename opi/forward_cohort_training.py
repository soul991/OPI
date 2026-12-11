"""Gate and fit one artifact-only challenger on the reserved forward cohort."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from opi.evaluation_policy import COHORT_SIZE, CUTOFF, ROOT, cohort_snapshot

REPOSITORY = "soul991/OPI"
ISSUES = f"repos/{REPOSITORY}/issues"
CLAIM_TITLE = f"OPI forward cohort challenger claim: {CUTOFF}/{COHORT_SIZE}"
CLAIM_MARKER = "<!-- opi-reserved-cohort-fit-v1 -->"
BOT = "github-actions[bot]"


def receipt(snapshot):
    entries = [
        {
            "slot": i, "issuer": issuer, "listing_date": str(day),
            "predicted_at": snapshot.verified[(day, normalized)]["scored_at"],
            "model_version": snapshot.verified[(day, normalized)]["model_version"],
            "predicted_gain_pct": float(snapshot.verified[(day, normalized)]["pred_gain_pct"]),
            "actual_gain_pct": snapshot.verified[(day, normalized)]["actual_gain_pct"],
        }
        for i, ((day, normalized), issuer) in enumerate(snapshot.reserved.items(), start=1)
        if (day, normalized) in snapshot.verified
    ]
    return {
        "policy": f"first-{COHORT_SIZE}-after-{CUTOFF}",
        "reporting_date_ist": str(snapshot.day),
        "reserved": len(snapshot.reserved),
        "verified": len(entries),
        "expected": COHORT_SIZE,
        "ready": len(snapshot.reserved) == len(entries) == COHORT_SIZE,
        "entries": entries,
    }


def gh_api(*args):
    raw = subprocess.check_output(["gh", "api", *args], text=True)
    return json.loads(raw)


def claim_once(report, api=gh_api, env=None):
    """Persist one claim before fitting; canceled or failed attempts need manual recovery."""
    env = os.environ if env is None else env
    if not report["ready"]:
        return False
    if (env.get("GITHUB_REPOSITORY"), env.get("GITHUB_REF"), env.get("GITHUB_EVENT_NAME")) != (
            REPOSITORY, "refs/heads/main", "schedule"):
        raise ValueError("This automation can only claim on a scheduled run of OPI main.")
    run = env.get("GITHUB_RUN_ID", "")
    commit = env.get("GITHUB_SHA", "")
    if not re.fullmatch(r"[0-9]+", run) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("A GitHub run ID and pinned source commit are required.")
    # Include closed sentinels: closing the record must not cause another training fit.
    pages = api("--paginate", "--slurp", f"{ISSUES}?state=all&per_page=100")
    if any(
        i["title"] == CLAIM_TITLE and "pull_request" not in i and i["user"]["login"] == BOT
        and (i.get("body") or "").startswith(CLAIM_MARKER + "\n")
        for page in pages for i in page
    ):
        return False
    body = (
        f"{CLAIM_MARKER}\n"
        f"All {COHORT_SIZE} first reserved listings have verified forward results. "
        "This records one artifact-only fit; it does not approve registration or promotion.\n\n"
        f"Source: `{commit}`\n"
        f"Run and candidate artifact: https://github.com/{REPOSITORY}/actions/runs/{run}\n\n"
        "Keep this issue record, even if the workflow fails or the issue closes. "
        "Interrupted attempts require deliberate recovery; no new claim is made automatically. "
        "Review any subsequent evidence correction before considering this artifact."
    )
    result = api("--method", "POST", ISSUES, "-f", f"title={CLAIM_TITLE}", "-f", f"body={body}")
    if result.get("title") != CLAIM_TITLE or result.get("user", {}).get("login") != BOT:
        raise RuntimeError("The durable GitHub claim could not be verified; not fitting.")
    return True


def fit_artifact(root, output, report, commit):
    """Run the existing shadow fit with private temporary output, never live model state."""
    if not report["ready"]:
        raise ValueError("The reserved cohort is incomplete; not fitting.")
    from opi.retrain import train_monthly_shadow_model

    root, output = Path(root).resolve(), Path(output).resolve()
    if output.is_relative_to(root) or output.exists():
        raise ValueError("Challenger output must be a new directory outside the checkout.")
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        staged = Path(directory)
        isolated_registry = staged / "registry.json"
        shutil.copyfile(root / "model/registry.json", isolated_registry)
        candidate_dir = staged / "candidate"
        trained = train_monthly_shadow_model(
            master_path=root / "data/ipo_master.csv",
            holdout_path=root / "data/ipo_holdout_test.csv",
            registry_path=isolated_registry,
            challengers_dir=candidate_dir,
        )
        candidate = candidate_dir / Path(trained["artifact_path"]).name
        if hashlib.sha256(candidate.read_bytes()).hexdigest() != trained["sha256"]:
            raise RuntimeError("Isolated artifact digest did not match its verified training receipt.")
        metadata = {
            **report,
            "source_sha": commit,
            "candidate": {**trained, "artifact_path": candidate.name, "registered": False},
        }
        (candidate_dir / "receipt.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        candidate_dir.rename(output)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["status", "claim", "fit"])
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, help="New external directory for the candidate and receipt")
    args = parser.parse_args(argv)
    status = receipt(cohort_snapshot(args.root))
    print(f"Independent cohort: {status['verified']}/{COHORT_SIZE} verified, {status['reserved']}/{COHORT_SIZE} reserved.")
    if args.command == "status":
        additions = {"ready": status["ready"]}
    elif args.command == "claim":
        additions = {"claimed": claim_once(status)}
    else:
        if args.output is None:
            parser.error("fit requires --output")
        fit_artifact(args.root, args.output, status, os.environ.get("GITHUB_SHA"))
        additions = {}
    if additions and os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
            for key, value in additions.items():
                stream.write(f"{key}={str(value).lower()}\n")


if __name__ == "__main__":
    main()
