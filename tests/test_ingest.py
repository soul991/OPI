"""Unit and regression tests for data ingestion, grounding parsers, and market data snapshotting."""

import hashlib
import json
from pathlib import Path
import pytest

from opi.collect import verify_value_in_html

ROOT = Path(__file__).resolve().parents[1]


def test_grounding_accepts_date_format_variants():
    """D-033: Verify that date grounding recognizes various standard date formats in snapshot text."""
    date_val = "2026-10-15"
    
    # 1. Month day, Year
    html1 = "<html><body><p>Bidding closed on Oct 15, 2026 at 5:00 PM</p></body></html>"
    ok1, reason1 = verify_value_in_html(date_val, None, html1)
    assert ok1 is True, f"Failed for 'Oct 15, 2026': {reason1}"

    # 2. Full Month name
    html2 = "<html><body><p>Issue closed October 15, 2026</p></body></html>"
    ok2, reason2 = verify_value_in_html(date_val, None, html2)
    assert ok2 is True, f"Failed for 'October 15, 2026': {reason2}"

    # 3. Day Month Year
    html3 = "<html><body><p>Close Date: 15 Oct 2026</p></body></html>"
    ok3, reason3 = verify_value_in_html(date_val, None, html3)
    assert ok3 is True, f"Failed for '15 Oct 2026': {reason3}"

    # 4. DD-MM-YYYY
    html4 = "<html><body><p>Closing: 15-10-2026</p></body></html>"
    ok4, reason4 = verify_value_in_html(date_val, None, html4)
    assert ok4 is True, f"Failed for '15-10-2026': {reason4}"

    # 5. Non-matching date
    html5 = "<html><body><p>Closed on 20-Oct-2026</p></body></html>"
    ok5, _ = verify_value_in_html(date_val, None, html5)
    assert ok5 is False


def test_mismatch_between_typed_value_and_snapshot_is_refused():
    """D-028: Refuse typed or proposed value that does not match parsed snapshot content."""
    html = "<html><body><p>Issue Price: Rs 271 per share</p><p>Total Subscription: 131.73x</p></body></html>"
    
    # Matching value accepted
    ok_match, _ = verify_value_in_html(271.0, None, html)
    assert ok_match is True

    # Mismatched value refused
    ok_mismatch, reason = verify_value_in_html(350.0, None, html)
    assert ok_mismatch is False
    assert "not found" in reason.lower()


def test_market_data_saved_raw_with_hash(tmp_path):
    """D-030: Verify that market macro data is saved with raw response and SHA-256 hash."""
    from opi.ingest import save_raw_market_data

    sample_raw = b'{"nifty_30d_return": -1.96, "india_vix": 14.77, "source": "yfinance"}'
    saved_path, meta_path, sha = save_raw_market_data(
        raw_bytes=sample_raw,
        date_str="2026-10-19",
        source="yfinance",
        output_dir=tmp_path
    )
    assert saved_path.exists()
    assert meta_path.exists()
    assert hashlib.sha256(sample_raw).hexdigest() == sha

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert meta["source"] == "yfinance"
    assert meta["sha256"] == sha


def test_parse_chittorgarh_overview_comma_prices():
    """M-18: Verify comma prices like '₹1,119 to ₹1,358' are parsed to float 1358.0, not truncated."""
    from opi.ingest import parse_chittorgarh_overview

    html_band = """
    <table>
      <tr><td>Issue Price</td><td>₹1,119 to ₹1,358 per share</td></tr>
      <tr><td>Lot Size</td><td>1,250 Shares</td></tr>
      <tr><td>Total Issue Size</td><td>1,450.50 Cr</td></tr>
    </table>
    """
    out_band = parse_chittorgarh_overview(html_band)
    assert out_band["issue_price"] == 1358.0
    assert out_band["lot_size"] == 1250
    assert out_band["issue_size_cr"] == 1450.50

    html_single = """
    <table>
      <tr><td>Issue Price</td><td>₹1,119 per equity share</td></tr>
    </table>
    """
    out_single = parse_chittorgarh_overview(html_single)
    assert out_single["issue_price"] == 1119.0


def test_parse_investorgain_gmp_anchors_date_tokens():
    """H-16: Ensure 2-Nov does not match 12-Nov, and as_of_date is formatted YYYY-MM-DD."""
    from opi.ingest import parse_investorgain_gmp

    html = """
    <table>
      <tr><th>Date</th><th>GMP</th><th>Rating</th></tr>
      <tr><td>12-Nov 23:30</td><td>₹50 (25.0%)</td><td>Fire</td></tr>
      <tr><td>2-Nov 17:30</td><td>₹30 (15.0%)</td><td>Fire</td></tr>
      <tr><td>1-Nov 17:30</td><td>₹20 (10.0%)</td><td>Neutral</td></tr>
    </table>
    """
    # Close date 2026-11-02 should anchor to 2-Nov (15%), NOT 12-Nov (25%)
    gmp, as_of = parse_investorgain_gmp(html, "2026-11-02")
    assert gmp == 15.0
    assert as_of is not None and "2026-11-02" in as_of


def test_parse_investorgain_gmp_strips_sub_suffix_and_formats_iso():
    from opi.ingest import _normalize_gmp_as_of, parse_investorgain_gmp

    html = """
    <table>
      <tr><th>GMP Date</th><th>GMP</th><th>Est</th></tr>
      <tr><td>30-Nov 18:02Sub: 3.10xC</td><td>₹1(0.52%)─</td><td>₹192</td></tr>
    </table>
    """
    gmp, as_of = parse_investorgain_gmp(html, "2026-11-30")
    assert gmp == 0.52
    assert as_of == "2026-11-30 18:02"
    assert _normalize_gmp_as_of("30-NovSub: 3.10xC", "2026-11-30") == "2026-11-30"
    assert _normalize_gmp_as_of("2-nov 09:05", "2026-11-02") == "2026-11-02 09:05"


def test_parse_investorgain_gmp_dec_jan_rollover():
    from opi.ingest import _normalize_gmp_as_of, parse_investorgain_gmp

    assert _normalize_gmp_as_of("31-Dec 22:15Sub: 2.50xC", "2027-01-02") == "2026-12-31 22:15"
    assert _normalize_gmp_as_of("31-Dec", "2027-01-02") == "2026-12-31"

    html2 = """
    <table>
      <tr><td>2-Jan 18:00Sub: 4.10xC</td><td>₹25(12.5%)▲</td><td>₹225</td></tr>
    </table>
    """
    gmp2, as_of2 = parse_investorgain_gmp(html2, "2027-01-02")
    assert gmp2 == 12.5
    assert as_of2 == "2027-01-02 18:00"


def test_parse_chittorgarh_overview_extended_fields():
    from opi.ingest import parse_chittorgarh_overview

    # 1. Mixed Fresh + OFS (Crystal Crop Protection style)
    html_mixed = """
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
    mixed = parse_chittorgarh_overview(html_mixed)
    assert mixed["issue_price"] == 272.0
    assert mixed["price_band"] == "259 - 272"
    assert mixed["lot_size"] == 55
    assert mixed["issue_size_cr"] == 455.49
    assert mixed["fresh_issue_pct"] == 77.9
    assert mixed["ofs_pct"] == 22.1
    assert mixed["exchange"] == "BOTH"

    # 2. 100% OFS with no Fresh Issue row (Mahanadi Coalfields style)
    html_ofs = """
    <table>
      <tr><td>Price Band</td><td>₹129 to ₹136</td></tr>
      <tr><td>Lot Size</td><td>110 Shares</td></tr>
      <tr><td>Sale Type</td><td>OFS only</td></tr>
      <tr><td>Listing At</td><td>BSE, NSE</td></tr>
      <tr><td>Total Issue Size</td><td>66,18,36,300 shares (agg. up to ₹ 8,981.12 Cr)</td></tr>
      <tr><td>Offer for Sale</td><td>66,18,36,300 shares of ₹ 2 (agg. up to ₹ 8,981.12 Cr)</td></tr>
    </table>
    """
    ofs_only = parse_chittorgarh_overview(html_ofs)
    assert ofs_only["issue_price"] == 136.0
    assert ofs_only["price_band"] == "129 - 136"
    assert ofs_only["fresh_issue_pct"] == 0.0
    assert ofs_only["ofs_pct"] == 100.0
    assert ofs_only["exchange"] == "BOTH"

    # 3. 100% Fresh + single fixed price + NSE only
    html_fresh_nse = """
    <table>
      <tr><td>Issue Price</td><td>₹191 per share</td></tr>
      <tr><td>Lot Size</td><td>78 Shares</td></tr>
      <tr><td>Sale Type</td><td>Fresh capital only</td></tr>
      <tr><td>Exchange</td><td>NSE</td></tr>
      <tr><td>Total Issue Size</td><td>₹ 183 Cr</td></tr>
      <tr><td>Fresh Issue</td><td>₹ 183 Cr</td></tr>
    </table>
    """
    fresh_nse = parse_chittorgarh_overview(html_fresh_nse)
    assert fresh_nse["issue_price"] == 191.0
    assert fresh_nse["price_band"] == "191"
    assert fresh_nse["fresh_issue_pct"] == 100.0
    assert fresh_nse["ofs_pct"] == 0.0
    assert fresh_nse["exchange"] == "NSE"

    # 4. BSE only
    html_bse = """
    <table>
      <tr><td>Listing At</td><td>BSE</td></tr>
    </table>
    """
    assert parse_chittorgarh_overview(html_bse)["exchange"] == "BSE"


def test_ingest_ipo_data_no_save_evidence(tmp_path, monkeypatch):
    import opi.ingest as ingest_mod
    from opi.ingest import DEFAULT_HEADERS, IngestionError, ingest_ipo_data

    monkeypatch.setattr(ingest_mod, "ROOT_DIR", tmp_path)

    def fail_if_saved(*args, **kwargs):
        raise AssertionError("fetch_and_save_evidence must not be called when save_evidence=False")

    monkeypatch.setattr(ingest_mod, "fetch_and_save_evidence", fail_if_saved)

    overview_html = """
    <table>
      <tr><td>Price Band</td><td>₹129 to ₹136</td></tr>
      <tr><td>Lot Size</td><td>110 Shares</td></tr>
      <tr><td>Sale Type</td><td>OFS only</td></tr>
      <tr><td>Listing At</td><td>BSE, NSE</td></tr>
      <tr><td>Total Issue Size</td><td>₹ 8,981.12 Cr</td></tr>
      <tr><td>Offer for Sale</td><td>₹ 8,981.12 Cr</td></tr>
    </table>
    """
    sub_html = """
    <table>
      <tr><th>Category</th><th>Subscription (x)</th></tr>
      <tr><td>QIB</td><td>1.77</td></tr>
      <tr><td>Non Institutional</td><td>2.98</td></tr>
      <tr><td>Retail</td><td>7.31</td></tr>
      <tr><td>Total**</td><td>3.10</td></tr>
    </table>
    """
    gmp_html = """
    <table>
      <tr><th>GMP Date</th><th>GMP</th><th>Est</th></tr>
      <tr><td>30-Nov 11:40Sub: 3.10xC</td><td>₹1(0.52%)─</td><td>₹137</td></tr>
    </table>
    """

    class FakeResp:
        def __init__(self, text, status_code=200):
            self.text = text
            self.status_code = status_code

    calls = []

    def fake_get(url, headers=None, timeout=None, **kwargs):
        calls.append((url, headers, timeout))
        if "overview" in url:
            return FakeResp(overview_html)
        if "subscription" in url:
            return FakeResp(sub_html)
        if "gmp" in url:
            return FakeResp(gmp_html)
        return FakeResp("", status_code=404)

    monkeypatch.setattr(ingest_mod.requests, "get", fake_get)

    parsed = ingest_ipo_data(
        company="Test Preview IPO",
        listing_date="2026-12-03",
        close_date="2026-11-30",
        overview_url="https://www.chittorgarh.com/ipo/overview/101/",
        subscription_url="https://www.chittorgarh.com/ipo_subscription/subscription/101/",
        gmp_url="https://www.investorgain.com/gmp/test-preview-ipo/101/",
        save_evidence=False,
    )

    assert len(calls) == 3
    for _, hdrs, to in calls:
        assert hdrs == DEFAULT_HEADERS
        assert to == 15

    assert not (tmp_path / "data" / "evidence").exists()
    assert parsed["issue_price"] == 136.0
    assert parsed["price_band"] == "129 - 136"
    assert parsed["fresh_issue_pct"] == 0.0
    assert parsed["ofs_pct"] == 100.0
    assert parsed["exchange"] == "BOTH"
    assert parsed["sub_total"] == 3.10
    assert parsed["gmp_pct"] == 0.52
    assert parsed["gmp_as_of_date"] == "2026-11-30 11:40"

    # Non-200 status must raise IngestionError
    with pytest.raises(IngestionError):
        ingest_ipo_data(
            company="Test Preview IPO",
            listing_date="2026-12-03",
            close_date="2026-11-30",
            overview_url="https://www.chittorgarh.com/ipo/missing/101/",
            subscription_url="https://www.chittorgarh.com/ipo_subscription/subscription/101/",
            save_evidence=False,
        )


def test_ingest_ipo_data_rejects_unallowlisted_urls(tmp_path, monkeypatch):
    """A05: ingest_ipo_data must reject unallowlisted URLs (e.g. example.com) before any HTTP fetch."""
    import opi.ingest as ingest_mod
    from opi.ingest import ingest_ipo_data
    from opi.net_guard import NetworkGuardError

    monkeypatch.setattr(ingest_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(
        ingest_mod.requests,
        "get",
        lambda *a, **kw: (_ for _ in ()).throw(AssertionError("HTTP get must not be called for blocked host")),
    )

    with pytest.raises(NetworkGuardError):
        ingest_ipo_data(
            company="Blocked Host IPO",
            listing_date="2026-12-03",
            close_date="2026-11-30",
            overview_url="https://example.com/overview",
            subscription_url="https://www.chittorgarh.com/ipo_subscription/test/1/",
            save_evidence=False,
        )


def test_save_raw_market_data_immutable_does_not_overwrite(tmp_path):
    """Part 1 Step 5: Repeated market macro saves must preserve earlier raw bytes and manifests."""
    from opi.actuals import latest_manifest
    from opi.ingest import save_raw_market_data

    payload1 = b'{"nifty_30d_return": -1.5, "india_vix": 14.0}'
    payload2 = b'{"nifty_30d_return": -2.0, "india_vix": 15.0}'

    raw1, man1, sha1 = save_raw_market_data(payload1, "2026-12-01", source="yfinance", output_dir=tmp_path)
    man1_bytes = man1.read_bytes()

    # Identical bytes: raw file content preserved; manifest revisioned without touching man1
    raw_dup, man_dup, sha_dup = save_raw_market_data(payload1, "2026-12-01", source="yfinance", output_dir=tmp_path)
    assert raw_dup == raw1
    assert sha_dup == sha1
    assert man1.read_bytes() == man1_bytes
    assert man_dup != man1

    # Different bytes: new immutable raw file + superseding manifest; original files untouched
    raw2, man2, sha2 = save_raw_market_data(payload2, "2026-12-01", source="yfinance", output_dir=tmp_path)
    assert raw2 != raw1
    assert sha2 != sha1
    assert raw1.read_bytes() == payload1
    assert raw2.read_bytes() == payload2
    assert man1.read_bytes() == man1_bytes
    assert json.loads(man2.read_text(encoding="utf-8"))["supersedes"] == man_dup.name

    latest = latest_manifest(tmp_path, "2026-12-01_market_macro")
    assert latest is not None
    assert latest["snapshot_sha256"] == sha2
    assert latest["snapshot_file"] == raw2.name


def test_collect_evidence_writers_use_immutable_storage(tmp_path, monkeypatch):
    """Part 1 Step 5: Research and legacy collect snapshot writers must never overwrite in place."""
    import opi.collect as collect_mod
    from opi.collect import fetch_and_save_research_snapshot, save_evidence_snapshot

    monkeypatch.setattr(collect_mod, "ROOT_DIR", tmp_path)

    res_dir = tmp_path / "research"
    rel1, sha1, _, err1 = fetch_and_save_research_snapshot(
        url="https://example.com/a",
        run_id="run_test_imm",
        field_name="pe_ratio",
        html_override="<html><body>PE 20x</body></html>",
        target_dir=res_dir,
    )
    rel2, sha2, _, err2 = fetch_and_save_research_snapshot(
        url="https://example.com/a",
        run_id="run_test_imm",
        field_name="pe_ratio",
        html_override="<html><body>PE 25x</body></html>",
        target_dir=res_dir,
    )
    assert err1 is None and err2 is None
    assert sha1 != sha2
    assert rel1 != rel2
    assert (tmp_path / rel1).read_text(encoding="utf-8") == "<html><body>PE 20x</body></html>"
    assert (tmp_path / rel2).read_text(encoding="utf-8") == "<html><body>PE 25x</body></html>"

    p1 = save_evidence_snapshot("sub 1", "subscription", "2026-12-01", "Imm Corp", ext="html")
    p2 = save_evidence_snapshot("sub 2", "subscription", "2026-12-01", "Imm Corp", ext="html")
    assert p1 != p2
    assert p1.read_text(encoding="utf-8") == "sub 1"
    assert p2.read_text(encoding="utf-8") == "sub 2"




def test_share_counts_rejected_as_subscription_multiples():
    from opi import collect, ingest
    from opi.validate import validate_ipo_features
    html = "<table><tr><th>Category</th><th>Subscription (x)</th></tr><tr><td>QIB</td><td>4435511</td></tr></table>"
    for parser in (ingest.parse_chittorgarh_subscription, collect.parse_chittorgarh_subscription):
        assert parser(html).get("sub_qib") is None
    ok, issues = validate_ipo_features(dict(sub_total=18804290))
    assert not ok and any("Implausible subscription" in issue for issue in issues)


def test_real_missed_forecast_gmp_timestamps():
    from opi.ingest import parse_investorgain_gmp
    from opi.validate import validate_timing_and_leakage
    from pathlib import Path
    directory = Path(__file__).resolve().parents[1] / "data/evidence/gmp"
    for filename, close, raw, expected in [
        ("2026-11-26_crystal-crop-protection.html", "2026-11-20", "20-Nov 23:37Sub: 17.68xC", (5.33, "2026-11-20 23:37")),
        ("2026-11-27_mahanadi-coalfields.html", "2026-11-23", "23-Nov 22:37Sub: 1.52xC", (0.0, "2026-11-23 22:37")),
    ]:
        assert parse_investorgain_gmp((directory / filename).read_text(), close) == expected
        assert validate_timing_and_leakage(close, filename[:10], "2026-11-25T23:05:00+05:30", gmp_as_of_date_str=raw)[0]
