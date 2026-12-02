"""
Unit tests for opi.stage_announce (WS-C: Stage 'announce').
"""

from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest
import requests

from opi.alert_state import already_sent, ensure_alerts_file
from opi.discover import parse_discovery_html
from opi.ingest import DEFAULT_HEADERS
from opi.stage_announce import format_announce_message, run_announce_stage


def test_format_announce_message():
    cand = {
        "company": "Tata Technologies Limited",
        "open_date": "2026-11-20",
        "close_date": "2026-11-22",
        "listing_date": "2026-11-30",
        "price_band": "475 - 500",
        "lot_size": "30",
        "issue_size_cr": "3042.51",
        "fresh_pct": "0.0",
        "ofs_pct": "100.0",
        "exchange": "NSE / BSE",
    }
    msg = format_announce_message(cand)
    assert "📢 OPI IPO ANNOUNCEMENT: Tata Technologies Limited" in msg
    assert "• Bidding Opens: 2026-11-20" in msg
    assert "• Bidding Closes: 2026-11-22" in msg
    assert "• Listing Date: 2026-11-30" in msg
    assert "• Price Band / Price: ₹475 - 500" in msg
    assert "• Lot Size: 30 shares" in msg
    assert "• Issue Size: ₹3042.51 Cr" in msg
    assert "Decision aid only, not financial advice." in msg


@patch("opi.stage_announce.send_telegram", return_value=True)
def test_announce_sends_new_ipo(mock_send, tmp_path):
    alerts_csv = tmp_path / "alerts.csv"
    ensure_alerts_file(alerts_csv)

    candidates = [
        {
            "company": "Alpha Tech Limited",
            "open_date": "2026-12-01",
            "close_date": "2026-12-03",
            "listing_date": "2026-12-10",
            "status": "UPCOMING",
            "type": "Mainboard",
        }
    ]

    # First run: should send and record
    sent = run_announce_stage(candidates=candidates, alerts_csv=alerts_csv)
    assert len(sent) == 1
    assert sent[0]["company"] == "Alpha Tech Limited"
    assert mock_send.call_count == 1
    assert already_sent("Alpha Tech Limited", "2026-12-03", "announce", csv_path=alerts_csv)

    # Second run: should be suppressed by idempotency
    mock_send.reset_mock()
    sent_second = run_announce_stage(candidates=candidates, alerts_csv=alerts_csv)
    assert len(sent_second) == 0
    assert mock_send.call_count == 0


@patch("opi.stage_announce.send_telegram", return_value=True)
def test_announce_skips_sme_and_listed(mock_send, tmp_path):
    alerts_csv = tmp_path / "alerts.csv"
    ensure_alerts_file(alerts_csv)

    candidates = [
        {
            "company": "Small SME Tech",
            "open_date": "2026-12-01",
            "close_date": "2026-12-03",
            "status": "UPCOMING",
            "type": "BSE SME",
        },
        {
            "company": "Old Listed Corp",
            "open_date": "2026-11-01",
            "close_date": "2026-11-03",
            "status": "LISTED",
            "type": "Mainboard",
        },
        {
            "company": "Missing Dates Corp",
            "open_date": "",
            "close_date": "",
            "status": "UPCOMING",
            "type": "Mainboard",
        },
    ]

    sent = run_announce_stage(candidates=candidates, alerts_csv=alerts_csv)
    assert len(sent) == 0
    assert mock_send.call_count == 0


@patch("opi.stage_announce.send_telegram", return_value=True)
def test_announce_with_fixture(mock_send, tmp_path):
    alerts_csv = tmp_path / "alerts.csv"
    ensure_alerts_file(alerts_csv)

    fixture_path = Path("tests/fixtures/discovery_page.html")
    if fixture_path.exists():
        html = fixture_path.read_text(encoding="utf-8")
        candidates = parse_discovery_html(html, as_of_date="2026-10-15")
        # Ensure discovery returns parsed items
        assert isinstance(candidates, list)
        sent = run_announce_stage(candidates=candidates, alerts_csv=alerts_csv)
        # Any sent candidate must have an announce record
        for item in sent:
            assert already_sent(item["company"], item["close_date"], "announce", csv_path=alerts_csv)


def test_announce_dry_run_does_not_write_state(tmp_path):
    alerts_csv = tmp_path / "alerts.csv"

    candidates = [
        {
            "company": "DryRun Announce Corp",
            "open_date": "2026-12-01",
            "close_date": "2026-12-03",
            "listing_date": "2026-12-10",
            "status": "UPCOMING",
            "type": "Mainboard",
        }
    ]

    sent = run_announce_stage(candidates=candidates, alerts_csv=alerts_csv, dry_run=True)
    assert len(sent) == 1
    assert sent[0]["status"] == "DRY_RUN"
    assert not already_sent("DryRun Announce Corp", "2026-12-03", "announce", csv_path=alerts_csv)


@patch("opi.stage_announce.send_telegram", return_value=True)
def test_announce_enriches_strategy2_candidate_from_overview(mock_send, tmp_path):
    alerts_csv = tmp_path / "alerts.csv"
    ensure_alerts_file(alerts_csv)

    overview_html = """
    <table>
      <tr><td>Price Band</td><td>₹259 to ₹272</td></tr>
      <tr><td>Lot Size</td><td>55 Shares</td></tr>
      <tr><td>Sale Type</td><td>Fresh capital cum OFS</td></tr>
      <tr><td>Listing At</td><td>BSE, NSE</td></tr>
      <tr><td>Total Issue Size</td><td>1,67,54,274 shares (agg. up to ₹ 455.49 Cr)</td></tr>
      <tr><td>Fresh Issue</td><td>1,30,51,580 shares (agg. up to ₹ 354.77 Cr)</td></tr>
      <tr><td>Offer for Sale</td><td>37,02,694 shares of ₹ 10 (agg. up to ₹ 100.71 Cr)</td></tr>
    </table>
    """
    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.text = overview_html

    candidates = [
        {
            "company": "Encube Ethicals Limited",
            "open_date": "2026-12-01",
            "close_date": "2026-12-03",
            "listing_date": "2026-12-10",
            "status": "UPCOMING",
            "overview_url": "https://www.chittorgarh.com/ipo/encube-ethicals-ipo/9999/",
            "sub_url": "https://www.chittorgarh.com/ipo_subscription/encube-ethicals-ipo/9999/",
            "type": "Mainboard",
            "issue_price": "",
            "issue_size_cr": "",
        }
    ]

    with patch("requests.get", return_value=fake_resp) as mock_get:
        sent = run_announce_stage(candidates=candidates, alerts_csv=alerts_csv)
        assert len(sent) == 1
        assert mock_get.call_count == 1
        mock_get.assert_called_once_with(
            "https://www.chittorgarh.com/ipo/encube-ethicals-ipo/9999/",
            headers=DEFAULT_HEADERS,
            timeout=15,
            allow_redirects=False,
            stream=True,
        )
        assert mock_send.call_count == 1
        sent_text = mock_send.call_args[0][0]
        assert "₹259 - 272" in sent_text
        assert "55 shares" in sent_text
        assert "₹14,960" in sent_text
        assert "₹455.49 Cr" in sent_text
        assert "77.9%" in sent_text
        assert "22.1%" in sent_text
        assert "NSE / BSE" in sent_text
        assert "TBD" not in sent_text
        # Original dict should not be mutated in place
        assert candidates[0]["issue_price"] == ""
        assert candidates[0]["issue_size_cr"] == ""

        # Rerun when already_sent is True must NOT refetch HTTP
        sent_second = run_announce_stage(candidates=candidates, alerts_csv=alerts_csv)
        assert len(sent_second) == 0
        assert mock_get.call_count == 1
        assert mock_send.call_count == 1


@patch("opi.stage_announce.send_telegram", return_value=True)
def test_announce_handles_overview_fetch_failure_gracefully(mock_send, tmp_path):
    alerts_csv = tmp_path / "alerts.csv"
    ensure_alerts_file(alerts_csv)

    candidates_timeout = [
        {
            "company": "Timeout Overview Corp",
            "open_date": "2026-12-01",
            "close_date": "2026-12-03",
            "listing_date": "",
            "status": "UPCOMING",
            "overview_url": "https://www.chittorgarh.com/ipo/timeout-corp-ipo/1111/",
            "type": "Mainboard",
            "issue_price": "",
            "issue_size_cr": "",
        }
    ]

    with patch("requests.get", side_effect=requests.exceptions.Timeout("Read timed out")):
        sent = run_announce_stage(candidates=candidates_timeout, alerts_csv=alerts_csv)
    assert len(sent) == 1
    assert mock_send.call_count == 1
    msg_timeout = mock_send.call_args[0][0]
    assert "📢 OPI IPO ANNOUNCEMENT: Timeout Overview Corp" in msg_timeout
    assert "• Listing Date: TBD" in msg_timeout
    assert "• Price Band / Price: TBD" in msg_timeout
    assert "• Issue Size: TBD" in msg_timeout
    assert "₹TBD" not in msg_timeout
    assert "TBD%" not in msg_timeout
    assert "₹ Cr" not in msg_timeout
    assert "🏢 Exchange: TBD" in msg_timeout

    # Non-200 HTTP response should also complete gracefully without crashing
    bad_resp = MagicMock()
    bad_resp.status_code = 503
    bad_resp.text = "Service Unavailable"
    candidates_503 = [
        {
            "company": "Unavailable Overview Corp",
            "open_date": "2026-12-01",
            "close_date": "2026-12-04",
            "listing_date": "",
            "status": "UPCOMING",
            "overview_url": "https://www.chittorgarh.com/ipo/unavailable-corp-ipo/2222/",
            "type": "Mainboard",
            "issue_price": "",
            "issue_size_cr": "",
        }
    ]
    with patch("requests.get", return_value=bad_resp):
        sent_503 = run_announce_stage(candidates=candidates_503, alerts_csv=alerts_csv)
    assert len(sent_503) == 1
    assert mock_send.call_count == 2


def test_format_announce_message_edge_cases():
    # 1. fresh_issue_pct=0.0 alias and 0.0 formatting, BOTH -> NSE / BSE, ₹259 to ₹272 min_bid
    msg_ofs = format_announce_message(
        {
            "company": "Mahanadi Coalfields Limited",
            "open_date": "2026-12-01",
            "close_date": "2026-12-03",
            "listing_date": None,
            "price_band": "₹259 to ₹272",
            "lot_size": 55,
            "issue_size_cr": 8981.12,
            "fresh_issue_pct": 0.0,
            "ofs_pct": 100.0,
            "exchange": "both",
        }
    )
    assert "• Listing Date: TBD" in msg_ofs
    assert "(Minimum Bid: ₹14,960)" in msg_ofs
    assert "(Fresh: 0.0%, OFS: 100.0%)" in msg_ofs
    assert "🏢 Exchange: NSE / BSE" in msg_ofs

    # 2. Single fixed price, ofs_pct=0.0, exchange='NSE'
    msg_nse = format_announce_message(
        {
            "company": "Single Price Corp",
            "open_date": "",
            "close_date": "TBD",
            "listing_date": " ",
            "price_band": "191",
            "lot_size": "78",
            "issue_size_cr": "183",
            "fresh_pct": 100.0,
            "ofs_pct": 0.0,
            "exchange": "NSE",
        }
    )
    assert "• Bidding Opens: TBD" in msg_nse
    assert "• Bidding Closes: TBD" in msg_nse
    assert "• Listing Date: TBD" in msg_nse
    assert "• Price Band / Price: ₹191" in msg_nse
    assert "(Minimum Bid: ₹14,898)" in msg_nse
    assert "(Fresh: 100.0%, OFS: 0.0%)" in msg_nse
    assert "🏢 Exchange: NSE" in msg_nse

    # 3. Empty/None/TBD everywhere
    msg_empty = format_announce_message(
        {
            "company": "Blank Corp",
            "open_date": "",
            "close_date": None,
            "listing_date": "TBD",
            "price_band": "",
            "issue_price": "TBD",
            "lot_size": "",
            "issue_size_cr": "",
            "issue_size": None,
            "fresh_pct": "",
            "ofs_pct": None,
            "exchange": "",
        }
    )
    assert "₹TBD" not in msg_empty
    assert "TBD%" not in msg_empty
    assert "₹ Cr" not in msg_empty
    assert "• Price Band / Price: TBD" in msg_empty
    assert "• Lot Size: TBD shares (Minimum Bid: TBD)" in msg_empty
    assert "• Issue Size: TBD (Fresh: TBD, OFS: TBD)" in msg_empty
    assert "🏢 Exchange: TBD" in msg_empty


@patch("opi.stage_announce.send_telegram", return_value=True)
def test_announce_preserves_explicit_fields_when_enriching(mock_send, tmp_path):
    alerts_csv = tmp_path / "alerts.csv"
    ensure_alerts_file(alerts_csv)

    overview_html = """
    <table>
      <tr><td>Price Band</td><td>₹259 to ₹272</td></tr>
      <tr><td>Lot Size</td><td>55 Shares</td></tr>
      <tr><td>Sale Type</td><td>Fresh capital cum OFS</td></tr>
      <tr><td>Listing At</td><td>BSE, NSE</td></tr>
      <tr><td>Total Issue Size</td><td>₹ 455.49 Cr</td></tr>
      <tr><td>Fresh Issue</td><td>₹ 354.77 Cr</td></tr>
      <tr><td>Offer for Sale</td><td>₹ 100.71 Cr</td></tr>
    </table>
    """
    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.text = overview_html

    candidates = [
        {
            "company": "Explicit Override Corp",
            "open_date": "2026-12-01",
            "close_date": "2026-12-03",
            "listing_date": "2026-12-10",
            "status": "UPCOMING",
            "overview_url": "https://www.chittorgarh.com/ipo/explicit-corp/3333/",
            "type": "Mainboard",
            "price_band": "300 - 320",
            "issue_size_cr": "",
            "fresh_issue_pct": 0.0,
            "exchange": "BSE",
        }
    ]

    with patch("requests.get", return_value=fake_resp) as mock_get:
        sent = run_announce_stage(candidates=candidates, alerts_csv=alerts_csv)
    assert len(sent) == 1
    assert mock_get.call_count == 1
    sent_text = mock_send.call_args[0][0]
    assert "• Price Band / Price: ₹300 - 320" in sent_text
    assert "• Lot Size: 55 shares (Minimum Bid: ₹17,600)" in sent_text
    assert "• Issue Size: ₹455.49 Cr (Fresh: 0.0%, OFS: 22.1%)" in sent_text
    assert "🏢 Exchange: BSE" in sent_text


@patch("opi.stage_announce.send_telegram", return_value=True)
def test_announce_blocks_unpermitted_overview_url_without_fetching(mock_send, tmp_path):
    alerts_csv = tmp_path / "alerts.csv"
    ensure_alerts_file(alerts_csv)

    candidates = [
        {
            "company": "Blocked SSRF Corp",
            "open_date": "2026-12-01",
            "close_date": "2026-12-03",
            "listing_date": "",
            "status": "UPCOMING",
            "overview_url": "http://169.254.169.254/latest/meta-data/",
            "type": "Mainboard",
            "issue_price": "",
            "issue_size_cr": "",
        }
    ]

    with patch("requests.get", side_effect=AssertionError("Must not call requests.get for blocked URL")):
        sent = run_announce_stage(candidates=candidates, alerts_csv=alerts_csv)

    assert len(sent) == 1
    assert mock_send.call_count == 1
    assert "• Price Band / Price: TBD" in mock_send.call_args[0][0]


def test_exhausted_delivery_marks_stage_failed(tmp_path):
    candidate = {"company": "Failed Delivery", "close_date": "2026-12-01", "status": "UPCOMING"}
    with patch("opi.stage_announce.send_telegram", return_value=False), pytest.raises(RuntimeError, match="Failed to deliver"):
        run_announce_stage([candidate], alerts_csv=tmp_path / "alerts.csv")
    assert not already_sent("Failed Delivery", "2026-12-01", "announce", tmp_path / "alerts.csv")
