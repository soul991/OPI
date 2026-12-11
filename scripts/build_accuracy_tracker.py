"""Rebuild the prediction accuracy ledger and daily UTC summary from local evidence."""

import argparse
import csv
import io
import json
import math
import os
import statistics
import sys
import tempfile
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from opi.evaluation_policy import COHORT_SIZE, CUTOFF, cohort_key, cohort_snapshot
from opi.model_identity import prediction_model_name
from opi.outcomes import effective_outcome, load_corrections
from scripts.apply_master_price_corrections import compute_listing_gain_pct
from scripts.forward_mae import _extract_outcome_source
from scripts.promote_forward_rows import _resolve_and_validate_manifest

IST = ZoneInfo("Asia/Kolkata")
COLUMNS = (
    "company listing_date exchange predicted_at_utc model_version model_name predicted_gain_pct "
    "pred_prob_gt10 interval_low_pct interval_high_pct status actual_listing_price "
    "actual_gain_pct actual_label_good actual_source evidence_file verification_status "
    "error_pct abs_error_pct direction_correct within_interval prediction_made_before_listing "
    "outcome_corrected cohort_slot cohort_status cohort_counted notes"
).split()


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def key(row):
    return row["company"].strip().casefold(), row["listing_date"][:10]


def number(value):
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def flag(value):
    return "TRUE" if value else "FALSE"


def atomic_write(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        pending = Path(stream.name)
        try:
            stream.write(content.encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            pending.unlink(missing_ok=True)
            raise
    try:
        os.replace(pending, path)
    finally:
        pending.unlink(missing_ok=True)


def convert(row, root, corrections, master, price_changes, as_of, models=None):
    listing = date.fromisoformat(row["listing_date"][:10])
    notes = []
    try:
        snap = json.loads(row["features_snapshot_json"])
    except (ValueError, TypeError):
        snap = {}
    if not isinstance(snap, dict):
        snap = {}
    try:
        stamp = datetime.fromisoformat(row["scored_at"])
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=IST)
            notes.append("Legacy timestamp interpreted as IST")
        before = stamp.astimezone(IST).date() < listing
        utc = stamp.astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError):
        before, utc = False, ""
        notes.append("Timestamp unavailable")
    pred = number(row.get("pred_gain_pct"))
    low = number(row.get("interval_low_pct") or row.get("pi_lower") or snap.get("pi_lower"))
    high = number(row.get("interval_high_pct") or row.get("pi_upper") or snap.get("pi_upper"))
    bounds = snap.get("conformal_interval_80")
    if isinstance(bounds, list) and len(bounds) == 2 and low is None and high is None:
        low, high = map(number, bounds)
    if low is not None and high is not None and low > high:
        low = high = None
        notes.append("Inverted interval")
    eff = effective_outcome(row, corrections_df=corrections)
    ok, reason, manifest = _resolve_and_validate_manifest(row, root)
    version = snap.get("_model_version") or row.get("model_version") or ""
    result = dict.fromkeys(COLUMNS, "")
    result.update(company=row["company"], listing_date=listing.isoformat(),
                  predicted_at_utc=utc, exchange=snap.get("exchange", ""),
                  model_version=version, model_name=prediction_model_name(version, models),
                  predicted_gain_pct=pred, pred_prob_gt10=number(row.get("pred_prob_gt10")),
                  interval_low_pct=low, interval_high_pct=high,
                  prediction_made_before_listing=flag(before), outcome_corrected=flag(eff["is_corrected"]),
                  status="PENDING" if as_of < listing else "AWAITING_VERIFIED_ACTUAL")
    if row["status"] != "FORWARD":
        notes.append(row["status"])
    if not before:
        notes.append("Excluded from prospective summary")
    if key(row) in price_changes:
        notes.append("Master price correction recorded")
    if ok and as_of >= listing:
        opening = Decimal(str(manifest["official_opening_price"])).quantize(Decimal("0.01"))
        issue = number(manifest.get("issue_price_in_prediction")) or number(snap.get("issue_price"))
        actual = number(eff["actual_gain_pct"])
        derived = float(compute_listing_gain_pct(opening, Decimal(str(issue)))) if issue and issue > 0 else None
        if actual is None and not eff["is_corrected"]:
            actual = derived
        result.update(actual_source=_extract_outcome_source(manifest), evidence_file=Path(manifest["_manifest_path"]).relative_to(root).as_posix(),
                      verification_status=manifest["verification_status"])
        if actual is not None and derived is not None and abs(actual - derived) <= 0.010000001:
            result.update(status="RESOLVED", actual_listing_price=str(opening), actual_gain_pct=actual,
                          actual_label_good=int(actual > 10))
            if pred is not None:
                error = round(pred - actual, 4)
                result.update(error_pct=error, abs_error_pct=abs(error), direction_correct=flag((pred > 0) == (actual > 0)))
            if low is not None and high is not None:
                result["within_interval"] = flag(low <= actual <= high)
            canonical = master.get(key(row))
            if canonical and number(canonical["listing_price"]) != float(opening):
                notes.append("Master opening differs from evidence")
        else:
            notes.append("Issue price unavailable or gain disagrees with evidence")
    elif as_of >= listing:
        result["verification_status"] = "UNVERIFIED"
        notes.append(reason)
        if eff["is_corrected"]:
            notes.append("Correction lacks qualifying evidence")
    result["notes"] = ". ".join(notes)
    return result


def summary(groups, snapshot):
    lines = ["# Prediction accuracy", "", f"Listing reporting date (IST): {snapshot.day.isoformat()}", "",
             (f"Reserved cohort after {CUTOFF}: **{len(snapshot.verified)}/{COHORT_SIZE} verified** "
              f"({len(snapshot.reserved)}/{COHORT_SIZE} listing slots observed). Early results are descriptive; "
              "later IPOs cannot replace a missed slot."), "",
             "Only the earliest eligible FORWARD prediction per IPO with verified evidence and a pre-listing timestamp counts. Direction compares positive versus non-positive gains. Interval coverage uses available recorded bounds.", "",
             "| Cohort | n | MAE (pp) | Median absolute error (pp) | Bias (pp) | Direction | Within interval |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for label, rows in groups:
        if not rows:
            lines.append(f"| {label} | 0 | — | — | — | — | — |")
            continue
        err = [r["error_pct"] for r in rows]
        absolute = [abs(v) for v in err]
        coverage = [r["within_interval"] == "TRUE" for r in rows if r["within_interval"]]
        interval = f"{statistics.mean(coverage):.1%} ({len(coverage)})" if coverage else "— (0)"
        direction = statistics.mean(r["direction_correct"] == "TRUE" for r in rows)
        lines.append(f"| {label} | {len(rows)} | {statistics.mean(absolute):.4f} | {statistics.median(absolute):.4f} | {statistics.mean(err):+.4f} | {direction:.1%} | {interval} |")
    return "\n".join(lines) + "\n"


def collect_accuracy(root, day):
    pred = root / "predictions"
    corrections = load_corrections(pred / "outcome_corrections.csv")
    master = {key(r): r for r in read_rows(root / "data/ipo_master.csv")}
    price_changes = {key(r) for r in read_rows(root / "data/master_corrections.csv") if r["column"] == "listing_price"}
    logged = read_rows(pred / "prediction_log.csv")
    registry_path = root / "model" / "registry.json"
    try:
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        models = registry.get("models", {}) if isinstance(registry, dict) else {}
        if not isinstance(models, dict):
            models = {}
    except (OSError, ValueError):
        models = {}
    records = []
    published_errors = []
    for r in logged:
        records.append((r["status"], convert(r, root, corrections, master, price_changes, day, models)))
        if r["status"] == "FORWARD":
            actual = number(effective_outcome(r, corrections_df=corrections)["actual_gain_pct"])
            predicted = number(r["pred_gain_pct"])
            if actual is not None and predicted is not None:
                published_errors.append(round(abs(predicted - actual), 4))
    records.sort(key=lambda item: (item[1]["listing_date"], item[1]["predicted_at_utc"], item[1]["company"]))
    eligible = {}
    for source_status, r in records:
        if source_status == "FORWARD" and r["status"] == "RESOLVED" and r["prediction_made_before_listing"] == "TRUE" and r["error_pct"] != "":
            if key(r) in eligible:
                r["notes"] += ". Duplicate forward prediction excluded"
            else:
                eligible[key(r)] = r
    return records, list(eligible.values()), published_errors


def annotate_cohort(records, snapshot):
    """Tag the canonical cohort in the existing tracker, including slots without forecasts."""
    positions = {key: i for i, key in enumerate(snapshot.reserved, start=1)}
    seen, counted = set(), set()
    for source_status, row in records:
        key = cohort_key(row)
        if key not in positions:
            continue
        seen.add(key)
        verified = snapshot.verified.get(key)
        qualifies = (
            verified is not None and key not in counted and source_status == "FORWARD"
            and row["status"] == "RESOLVED" and row["prediction_made_before_listing"] == "TRUE"
            and row["predicted_at_utc"] == verified["predicted_at_utc"]
            and row["predicted_gain_pct"] == number(verified["pred_gain_pct"])
        )
        if qualifies:
            counted.add(key)
        row.update(
            cohort_slot=positions[key], cohort_status="VERIFIED" if verified else "AWAITING_ELIGIBLE_RESULT",
            cohort_counted=flag(qualifies),
        )
    for key, issuer in snapshot.reserved.items():
        if key in seen:
            continue
        row = dict.fromkeys(COLUMNS, "")
        row.update(
            company=issuer, listing_date=str(key[0]), status="MISSED_FORWARD",
            verification_status="UNVERIFIED", prediction_made_before_listing="FALSE",
            cohort_slot=positions[key], cohort_status="AWAITING_ELIGIBLE_RESULT", cohort_counted="FALSE",
            notes="Reserved listing with no recorded forward forecast",
        )
        records.append(("MISSED_FORWARD", row))
    records.sort(key=lambda item: (item[1]["listing_date"], item[1]["predicted_at_utc"], item[1]["company"]))


def build(root=ROOT, as_of=None):
    root = Path(root).resolve()
    day = as_of or datetime.now(IST).date()
    pred = root / "predictions"
    records, rows, published_errors = collect_accuracy(root, day)
    snapshot = cohort_snapshot(root, day)
    annotate_cohort(records, snapshot)
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(r for _, r in records)
    atomic_write(pred / "accuracy_tracker.csv", buf.getvalue())
    report = summary([("All", rows), ("Last 5", rows[-5:]), ("Last 10", rows[-10:])], snapshot)
    if published_errors:
        report += (f"\nPublished forward-report comparison: n={len(published_errors)}, "
                   f"MAE={statistics.mean(published_errors):.4f} pp. This comparison includes "
                   "logged FORWARD outcomes regardless of strict evidence eligibility or timing.\n")
    atomic_write(pred / "accuracy_summary.md", report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", type=date.fromisoformat, help="Reporting date in India (YYYY-MM-DD)")
    build(as_of=parser.parse_args().as_of)
