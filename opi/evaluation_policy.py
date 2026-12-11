"""Independent forward cohort reserved after the Phase 35 policy cutoff."""

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from opi.discover import normalize_company_name

CUTOFF = date(2026, 12, 4)
COHORT_SIZE = 30
ROOT = Path(__file__).resolve().parents[1]


class CohortIncomplete(ValueError):
    """The reserved listings have insufficient verified pre-listing predictions."""


@dataclass(frozen=True)
class CohortSnapshot:
    day: date
    reserved: dict
    verified: dict


def cohort_key(row):
    day = date.fromisoformat(row["listing_date"][:10])
    issuer = normalize_company_name(row["company"])
    if not issuer:
        raise ValueError("A cohort inventory row has an empty normalized issuer.")
    return day, issuer


def cohort_snapshot(root=ROOT, as_of=None, prediction_log=None, batch=1):
    if not isinstance(batch, int) or batch < 1:
        raise ValueError("Batch must be a positive integer.")
    # The CSV is a view, not an input: always revalidate current evidence.
    from scripts.build_accuracy_tracker import IST, convert, load_corrections, read_rows

    root = Path(root)
    as_of = as_of or datetime.now(IST).date()
    pred = root / "predictions"
    logs = [r for r in read_rows(prediction_log or pred / "prediction_log.csv") if r["status"] == "FORWARD"]
    inventory = read_rows(root / "data/ipo_master.csv") + read_rows(pred / "missed_forward.csv") + logs
    listings = {}
    for row in inventory:
        key = cohort_key(row)
        if CUTOFF < key[0] <= as_of:
            listings.setdefault(key, row["company"])
    # Resolve a same-day boundary deterministically before looking at outcomes.
    keys = sorted(listings)[(batch - 1) * COHORT_SIZE:batch * COHORT_SIZE]
    reserved = {key: listings[key] for key in keys}
    corrections = load_corrections(pred / "outcome_corrections.csv")
    eligible = {}
    for row in logs:
        key = cohort_key(row)
        if key not in reserved:
            continue
        checked = convert(row, root, corrections, {}, set(), as_of)
        if (checked["status"] == "RESOLVED" and checked["prediction_made_before_listing"] == "TRUE"
                and checked["error_pct"] != ""):
            utc = checked["predicted_at_utc"]
            if key not in eligible or utc < eligible[key][0]:
                eligible[key] = (utc, dict(row, actual_gain_pct=checked["actual_gain_pct"],
                                                  model_version=checked["model_version"],
                                                  predicted_at_utc=checked["predicted_at_utc"]))
    return CohortSnapshot(as_of, reserved, {key: row for key, (_, row) in sorted(eligible.items())})


def independent_predictions(root=ROOT, as_of=None, prediction_log=None):
    return cohort_snapshot(root, as_of, prediction_log).verified


def require_verified_cohort(root=ROOT, as_of=None, prediction_log=None):
    rows = independent_predictions(root, as_of, prediction_log)
    results = {key: row["actual_gain_pct"] for key, row in rows.items()}
    if len(results) != COHORT_SIZE:
        raise CohortIncomplete(f"Independent cohort: {len(results)}/{COHORT_SIZE} verified after {CUTOFF}.")
    return results
