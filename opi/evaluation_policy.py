"""Independent forward cohort reserved after the Phase 35 policy cutoff."""

from datetime import date, datetime
from pathlib import Path

from opi.discover import normalize_company_name

CUTOFF = date(2026, 12, 4)
COHORT_SIZE = 30
ROOT = Path(__file__).resolve().parents[1]


class CohortIncomplete(ValueError):
    """The reserved listings have insufficient verified pre-listing predictions."""


def independent_predictions(root=ROOT, as_of=None, prediction_log=None):
    # Revalidate the actual evidence each time. Generated reports can be stale.
    from scripts.build_accuracy_tracker import IST, convert, load_corrections, read_rows

    as_of = as_of or datetime.now(IST).date()
    pred = root / "predictions"
    logs = [r for r in read_rows(prediction_log or pred / "prediction_log.csv") if r["status"] == "FORWARD"]
    inventory = read_rows(root / "data/ipo_master.csv") + read_rows(pred / "missed_forward.csv") + logs
    listings = set()
    for row in inventory:
        day = date.fromisoformat(row["listing_date"][:10])
        if CUTOFF < day <= as_of:
            listings.add((day, normalize_company_name(row["company"])))
    # Resolve a same-day boundary deterministically before looking at outcomes.
    reserved = set(sorted(listings)[:COHORT_SIZE])
    corrections = load_corrections(pred / "outcome_corrections.csv")
    eligible = {}
    for row in logs:
        day = date.fromisoformat(row["listing_date"][:10])
        key = (day, normalize_company_name(row["company"]))
        if key not in reserved:
            continue
        checked = convert(row, root, corrections, {}, set(), as_of)
        if (checked["status"] == "RESOLVED" and checked["prediction_made_before_listing"] == "TRUE"
                and checked["error_pct"] != ""):
            utc = checked["predicted_at_utc"]
            if key not in eligible or utc < eligible[key][0]:
                eligible[key] = (utc, dict(row, actual_gain_pct=checked["actual_gain_pct"]))
    return {key: row for key, (_, row) in sorted(eligible.items())}


def require_verified_cohort(root=ROOT, as_of=None, prediction_log=None):
    rows = independent_predictions(root, as_of, prediction_log)
    results = {key: row["actual_gain_pct"] for key, row in rows.items()}
    if len(results) < COHORT_SIZE:
        raise CohortIncomplete(f"Independent cohort: {len(results)}/{COHORT_SIZE} verified after {CUTOFF}.")
    return results
