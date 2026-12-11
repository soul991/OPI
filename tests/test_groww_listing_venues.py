import csv
from datetime import date, datetime, time
from decimal import Decimal
import hashlib
import json
from pathlib import Path

import pytest

from opi import actuals, log
from opi.actuals import parse_source_value_metadata
from scripts.promote_forward_rows import validate_evidence


@pytest.mark.parametrize(("second_clause", "expected"), [
    ("On the NSE, the shares debuted at ₹77", 77),
    ("On the NSE, it opened at ₹945", 945),
])
def test_nse_open_is_bound_to_venue(second_clause, expected):
    html = f"<h1>Premium on BSE</h1><p>The stock opened at ₹950 on the BSE. {second_clause}.</p>"
    result = parse_source_value_metadata(html, date(2026, 12, 10), "Groww", preferred_exchange="NSE")
    assert (result["value"], result["exchange"]) == (expected, "NSE")


# Use the archived publisher bytes without rewriting them. Replay under tmp_path only.
PROJECT = Path(__file__).resolve().parents[1]
ARCHIVED = PROJECT / "data/evidence/actuals"

@pytest.mark.parametrize(
    ("slug", "day", "capture_a", "capture_b", "price", "issue_price", "gain"),
    [
        ("monomark-engineering-india", "2026-12-09", "20261211T132146916619Z", "20261211T132146916043Z", "77.00", "65.00", "18.46"),
        ("encube-ethicals", "2026-12-10", "20261211T132147346481Z", "20261211T132147345922Z", "945.00", "657.00", "43.84"),
    ],
)
def test_phase37_archived_sources_replay_as_tier2b(
    tmp_path, monkeypatch, slug, day, capture_a, capture_b, price, issue_price, gain,
):
    a = json.loads((ARCHIVED / f"{day}_{slug}_chittorgarh_tier2b.manifest.{capture_a}.json").read_bytes())
    b = json.loads((ARCHIVED / f"{day}_{slug}_groww_tier2b.manifest.{capture_b}.json").read_bytes())
    company = a["company"]
    raw_a = (PROJECT / a["snapshot_path"]).read_bytes()
    raw_b = (PROJECT / b["snapshot_path"]).read_bytes()
    assert a["listing_date"] == b["listing_date"] == day
    assert a["company"] == b["company"]
    assert hashlib.sha256(raw_a).hexdigest() == a["snapshot_sha256"]
    assert hashlib.sha256(raw_b).hexdigest() == b["snapshot_sha256"]
    assert hashlib.sha256(raw_a).hexdigest() != hashlib.sha256(raw_b).hexdigest()
    assert hashlib.sha256(raw_a).hexdigest() in {
        hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (ARCHIVED / "pending").glob(f"{day}_{slug}_chittorgarh.*.html")
    }
    assert a["relative_difference_pct"] == 0.0
    assert (a["source_values"][0]["publisher"], a["source_values"][1]["publisher"]) == ("Chittorgarh", "Groww")
    assert all(entry["exchange"] == "NSE" and entry["bar_date"] == day for entry in a["source_values"])
    assert validate_evidence({"company": company, "listing_date": day}, root_dir=PROJECT)[0]

    with (PROJECT / "predictions/prediction_log.csv").open(newline="", encoding="utf-8") as f:
        row = next(
            row for row in csv.DictReader(f)
            if row["company"] == company and row["listing_date"] == day and row["status"] == "FORWARD"
        )
    assert Decimal(row["actual_gain_pct"]) == Decimal(gain)
    pending = dict(row, actual_gain_pct="", notes=row["notes"].split(" | Actual opening price verified via ", 1)[0])
    local_log = tmp_path / "prediction_log.csv"
    with local_log.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(pending))
        writer.writeheader()
        writer.writerow(pending)
    listing_date = date.fromisoformat(day)
    monkeypatch.setattr(actuals, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(log, "ROOT_DIR", tmp_path)

    params = dict(
        company=company, listing_date=listing_date, issue_price=Decimal(issue_price), preferred_exchange="NSE",
        overview_url=a["source_url"], mock_source_a_text=raw_a.decode("utf-8"),
        mock_source_b_url=b["source_url"], mock_source_b_text=raw_b.decode("utf-8"), log_path=local_log,
    )
    skipped = actuals.record_actual_from_tier2b(
        **params, current_dt=datetime.combine(listing_date, time(15, 59), tzinfo=actuals.IST),
    )
    assert skipped["status"] == "SKIPPED_MARKET_IN_PROGRESS"
    assert not (tmp_path / "data").exists()
    result = actuals.record_actual_from_tier2b(
        **params, current_dt=datetime.combine(listing_date, time(16, 0), tzinfo=actuals.IST),
    )
    assert result["status"] == "RECORDED", result.get("reason")
    assert Decimal(str(result["official_opening_price"])) == Decimal(price)
    assert Decimal(str(result["actual_gain_pct"])) == Decimal(gain)
    assert result["manifest"]["exchange"] == "NSE"
    assert (tmp_path / a["snapshot_path"]).read_bytes() == raw_a
    assert (tmp_path / b["snapshot_path"]).read_bytes() == raw_b
    with local_log.open(newline="", encoding="utf-8") as f:
        replay_row = next(csv.DictReader(f))
    assert Decimal(replay_row["actual_gain_pct"]) == Decimal(gain)
    assert replay_row["features_snapshot_json"] == row["features_snapshot_json"]
    assert replay_row["pred_gain_pct"] == row["pred_gain_pct"]
    assert replay_row["scored_at"] == row["scored_at"]


def test_encube_listing_date_uses_immutable_nse_index_evidence():
    market_dir = PROJECT / "data/evidence/market"
    manifest = json.loads((market_dir / "2026-12-10_nifty.manifest.20261211T132802329491Z.json").read_bytes())
    close = {}
    for source in manifest["sources"]:
        blob = (market_dir / source["file"]).read_bytes()
        assert hashlib.sha256(blob).hexdigest() == source["sha256"]
        n = next(row for row in csv.DictReader(blob.decode("utf-8-sig").splitlines()) if row["Index Name"] == "Nifty 50")
        assert datetime.strptime(n["Index Date"], "%d-%m-%Y").date().isoformat() == source["date"]
        close[source["date"]] = Decimal(n["Closing Index Value"])
    end, prior = close["2026-12-10"], close["2026-12-09"]
    assert end == Decimal(str(manifest["nifty_close"]))
    assert prior == Decimal(str(manifest["nifty_prev_close"]))
    assert ((end / prior - 1) * 100).quantize(Decimal("0.01")) == Decimal(str(manifest["nifty_day_return_pct"]))
