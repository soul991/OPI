import csv
import hashlib
import json
import subprocess
from datetime import date
from pathlib import Path

import pytest

from opi.ingest import parse_investorgain_gmp
from opi.actuals import _build_groww_candidate_urls, parse_source_value_metadata


ROOT = Path(__file__).resolve().parents[1]


def test_matangi_flat_listing_keeps_each_exchange_price():
    url = "https://groww.in/blog/matangi-rubber-shares-make-flat-debut-on-nse-at-ipo-price"
    assert url in _build_groww_candidate_urls("Matangi Rubber")
    paragraph = ("The shares listed at flat at the IPO issue price of ₹172 apiece on the NSE. "
                 "On the BSE, the stock opened at ₹173 per share, marking a 0.58% premium.")
    for exchange, expected in [("NSE", 172), ("BSE", 173)]:
        meta = parse_source_value_metadata(paragraph, date(2026, 12, 8), "Groww",
                                           url=url, preferred_exchange=exchange)
        assert (meta["exchange"], meta["value"]) == (exchange, expected)
    issue_only = parse_source_value_metadata("IPO issue price of ₹172 apiece on the NSE.",
                                             date(2026, 12, 8), "Groww", preferred_exchange="NSE")
    assert issue_only["value"] is None


@pytest.mark.parametrize("outcome,expected", [("skipped", True), ("failure", False)])
def test_skipped_daily_capture_is_in_failure_issue(tmp_path, outcome, expected):
    workflow = (ROOT / ".github/workflows/daily.yml").read_text()
    start = workflow.index('if [ "${{ steps.run_daily.outcome }}" = "skipped" ]')
    block = workflow[start:workflow.index("          fi", start) + len("          fi")]
    reason = tmp_path / "failed_step_reason.txt"
    reason.write_text("original test failure\n")
    subprocess.run(["bash", "-c", block.replace("${{ steps.run_daily.outcome }}", outcome)],
                   cwd=tmp_path, check=True)
    assert reason.read_text().startswith("original test failure\n")
    assert ("Daily capture did not start" in reason.read_text()) == expected
    assert "--reason-file failed_step_reason.txt" in workflow[start:]


def test_closing_quotes_replay_from_december_5_recovery():
    with (ROOT / "predictions/prediction_log.csv").open() as stream:
        forecasts = {row["company"]: row for row in csv.DictReader(stream)
                     if row["status"] == "FORWARD" and row["listing_date"] == "2026-12-09"}
    evidence = ROOT / "data/evidence/gmp"
    for company, slug in [("Swara Baby Products", "swara"), ("Monomark Engineering (India)", "monomark")]:
        manifest, = evidence.glob(f"2026-12-09_{slug}*.manifest.20261205*.json")
        meta = json.loads(manifest.read_text())
        raw = (evidence / meta["snapshot_file"]).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == meta["snapshot_sha256"]
        quote, timestamp = parse_investorgain_gmp(raw.decode(), "2026-12-04")
        forecast = forecasts[company]
        assert timestamp == "2026-12-04 23:37"
        assert quote == float(forecast["gmp_pct_at_scoring"])
        assert forecast["scored_at"].startswith("2026-12-05")
