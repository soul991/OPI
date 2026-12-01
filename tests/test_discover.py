"""Tests for mainboard IPO discovery and filtering rules."""

from pathlib import Path
import pytest
from opi.discover import discover_ipos

ROOT = Path(__file__).resolve().parents[1]


def test_discovers_closed_unlisted_mainboard_ipos_from_fixture():
    """D-027: Test that discovery finds open/closed-unlisted Mainboard IPOs and excludes SME/FPO from fixture."""
    fixture_path = ROOT / "tests" / "fixtures" / "discovery_page.html"
    assert fixture_path.exists(), "tests/fixtures/discovery_page.html must exist"

    html = fixture_path.read_text(encoding="utf-8")
    candidates = discover_ipos(source_html=html, as_of_date="2026-10-21", master_lookup={})

    # Check discovered count
    companies = [c["company"] for c in candidates]
    assert "Jio Platforms Limited" in companies
    assert "Paras Healthcare Limited" in companies
    assert "Zetwerk Manufacturing Business Limited" in companies
    assert "Sahajanand Medical Technologies Limited" in companies

    # Check exclusions (SME and FPO must be excluded)
    assert "Apex Solar Energy Limited" not in companies
    assert "ABC Power FPO" not in companies

    # Check status classifications on 2026-10-21
    jio = next(c for c in candidates if c["company"] == "Jio Platforms Limited")
    assert jio["status"] == "BIDDING_OPEN"

    paras = next(c for c in candidates if c["company"] == "Paras Healthcare Limited")
    assert paras["status"] == "BIDDING_OPEN"

    zet = next(c for c in candidates if c["company"] == "Zetwerk Manufacturing Business Limited")
    assert zet["status"] == "CLOSED_UNLISTED"

    sah = next(c for c in candidates if c["company"] == "Sahajanand Medical Technologies Limited")
    assert sah["status"] == "CLOSED_UNLISTED"


def test_derive_subscription_url_from_overview_url():
    """D-077: Verify derivation of Chittorgarh subscription URL from overview URL using Jio's real URLs."""
    from opi.discover import derive_subscription_url, discover_ipos

    # Jio Platforms real URLs from repo evidence and historical prediction log
    jio_overview = "https://www.chittorgarh.com/ipo/jio-platforms-ipo/3152/"
    expected_jio_sub = "https://www.chittorgarh.com/ipo_subscription/jio-platforms-ipo/3152/"

    # Verify standard absolute URL transformation
    assert derive_subscription_url(jio_overview) == expected_jio_sub

    # Verify URL without trailing slash
    assert derive_subscription_url("https://www.chittorgarh.com/ipo/jio-platforms-ipo/3152") == expected_jio_sub

    # Verify relative URL transformation
    assert derive_subscription_url("/ipo/jio-platforms-ipo/3152/") == expected_jio_sub
    assert derive_subscription_url("/ipo/jio-platforms-ipo/3152") == expected_jio_sub

    # Verify other real IPO URLs from discovery candidates
    mksons_overview = "https://www.chittorgarh.com/ipo/mksons-fine-jewels-ipo/3100/"
    assert derive_subscription_url(mksons_overview) == "https://www.chittorgarh.com/ipo_subscription/mksons-fine-jewels-ipo/3100/"

    # Verify non-matching and empty inputs return None
    assert derive_subscription_url("") is None
    assert derive_subscription_url(None) is None
    assert derive_subscription_url("https://www.chittorgarh.com/ipo_dashboard.asp") is None

    # Verify discovery output populates sub_url for candidate IPOs
    fixture_path = ROOT / "tests" / "fixtures" / "discovery_page.html"
    candidates = discover_ipos(source_html=fixture_path.read_text(encoding="utf-8"), as_of_date="2026-10-21", master_lookup={})
    jio_cand = next(c for c in candidates if c["company"] == "Jio Platforms Limited")
    assert jio_cand["sub_url"] == "https://www.chittorgarh.com/ipo_subscription/jio-platforms-ipo/3095/"


def test_derive_subscription_url_edge_cases():
    """D-078: Test protocol-relative, schemeless, case-insensitivity, alphanumeric IDs, and count=1."""
    from opi.discover import derive_subscription_url

    # Protocol-relative URL
    assert derive_subscription_url("//www.chittorgarh.com/ipo/jio-platforms-ipo/3152/") == (
        "https://www.chittorgarh.com/ipo_subscription/jio-platforms-ipo/3152/"
    )

    # Schemeless www URL
    assert derive_subscription_url("www.chittorgarh.com/ipo/jio-platforms-ipo/3152/") == (
        "https://www.chittorgarh.com/ipo_subscription/jio-platforms-ipo/3152/"
    )

    # Uppercase path
    assert derive_subscription_url("https://www.chittorgarh.com/IPO/jio-platforms-ipo/3152/") == (
        "https://www.chittorgarh.com/ipo_subscription/jio-platforms-ipo/3152/"
    )

    # Alphanumeric ID
    assert derive_subscription_url("https://www.chittorgarh.com/ipo/test-slug/3152b/") == (
        "https://www.chittorgarh.com/ipo_subscription/test-slug/3152b/"
    )

    # Query param containing identical path should not be replaced twice (count=1)
    url_with_param = "https://www.chittorgarh.com/ipo/jio-platforms-ipo/3152/?ref=/ipo/jio-platforms-ipo/3152/"
    expected_with_param = "https://www.chittorgarh.com/ipo_subscription/jio-platforms-ipo/3152/?ref=/ipo/jio-platforms-ipo/3152/"
    assert derive_subscription_url(url_with_param) == expected_with_param

    # Files with extensions should return None
    assert derive_subscription_url("https://www.chittorgarh.com/ipo/general/faq.html") is None

    # Already-subscription URLs should return None
    assert derive_subscription_url("https://www.chittorgarh.com/ipo_subscription/jio-platforms-ipo/3152/") is None




def test_discovery_independent_of_master_membership():
    """D-093: Discovery classification of candidates remains independent of master dataset membership."""
    fixture_path = ROOT / "tests" / "fixtures" / "discovery_page.html"
    assert fixture_path.exists(), "tests/fixtures/discovery_page.html must exist"
    html = fixture_path.read_text(encoding="utf-8")

    # Even with an empty or non-empty master_lookup, passing an isolated lookup ensures
    # closed unlisted candidates are not prematurely classified as LISTED
    cands_isolated = discover_ipos(source_html=html, as_of_date="2026-10-21", master_lookup={})
    zet = next(c for c in cands_isolated if c["company"] == "Zetwerk Manufacturing Business Limited")
    assert zet["status"] == "CLOSED_UNLISTED", f"Expected CLOSED_UNLISTED, got {zet['status']}"

    jio = next(c for c in cands_isolated if c["company"] == "Jio Platforms Limited")
    assert jio["status"] == "BIDDING_OPEN", f"Expected BIDDING_OPEN, got {jio['status']}"


def test_dec_jan_year_rollover():
    """H-15: Year rollover across Dec/Jan (e.g. 29 Dec - 2 Jan) must not invert date order."""
    html = """
    <table>
      <tr><th>Issuer</th><th>Type</th><th>Status</th><th>Dates</th></tr>
      <tr>
        <td><a href="/ipo/new-year-corp-ipo/9999/">New Year Corp Limited</a></td>
        <td>Mainline</td>
        <td>O</td>
        <td>29 Dec - 2 Jan</td>
      </tr>
    </table>
    """
    cands = discover_ipos(source_html=html, as_of_date="2026-12-30", master_lookup={}, confirm_overview=False)
    assert len(cands) == 1
    assert cands[0]["open_date"] == "2026-12-29"
    assert cands[0]["close_date"] == "2027-01-02"
    assert cands[0]["status"] == "BIDDING_OPEN"
    ny_cand = cands[0]
    assert ny_cand["open_date"] == "2026-12-29"
    assert ny_cand["close_date"] == "2027-01-02"


def test_production_fetch_does_not_fallback_to_fixture(monkeypatch):
    """H-15: Production discovery fetch must not fallback to test fixtures when offline/failing."""
    import requests
    from opi.discover import discover_ipos

    monkeypatch.delenv("OPI_ENV", raising=False)
    monkeypatch.setattr(requests, "get", lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("Network offline")))

    cands = discover_ipos(source_html=None, as_of_date="2026-11-19")
    assert cands == [], "Production fetch must return empty list on failure, not test fixture data"


def test_is_company_in_master_word_boundaries():
    """D-126: is_company_in_master requires word-boundary matching to prevent false collisions."""
    from opi.discover import is_company_in_master

    master_lookup = {
        "inox wind": {"company": "Inox Wind Limited"},
        "bajaj housing finance": {"company": "Bajaj Housing Finance Limited"},
        "swiggy": {"company": "Swiggy Limited"},
    }

    # Direct match should succeed
    in_m1, info1 = is_company_in_master("Swiggy Limited", master_lookup)
    assert in_m1 is True
    assert info1["company"] == "Swiggy Limited"

    # Distinct company with same prefix without word boundary should NOT match
    in_m2, _ = is_company_in_master("Inox Green Energy Limited", master_lookup)
    assert in_m2 is False

    # Substring that does not form a boundary match should NOT match
    in_m3, _ = is_company_in_master("Bajaj Finance Limited", master_lookup)
    assert in_m3 is False


def test_confirm_listing_date_prefers_html_over_filename_prefix(tmp_path, monkeypatch):
    """D-126 / A06: confirm_listing_date_from_overview reads verified URL-hashed manifest HTML over stem date prefix."""
    import datetime as dt
    import hashlib
    from opi.actuals import write_immutable, write_manifest_revision
    from opi.discover import confirm_listing_date_from_overview
    from opi.ingest import PARSER_VERSION, normalize_url, url_cache_hash

    research_dir = tmp_path / "data" / "evidence" / "research"
    research_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("opi.discover.ROOT_DIR", tmp_path)

    overview_url = "https://www.chittorgarh.com/ipo/crystal-crop-protection-ipo/3180/"
    stem = f"2026-11-14_crystal-crop-protection_{url_cache_hash(overview_url)}"
    html_bytes = (
        """
        <html>
          <body>
            <table>
              <tr><td>Listing Date</td><td>Thursday, November 26, 2026</td></tr>
            </table>
          </body>
        </html>
        """
    ).encode("utf-8")
    snap_file = write_immutable(research_dir, stem, ".html", html_bytes)
    content_sha256 = hashlib.sha256(html_bytes).hexdigest()
    write_manifest_revision(
        research_dir,
        stem,
        {
            "requested_url": overview_url,
            "normalized_url": normalize_url(overview_url),
            "final_url": overview_url,
            "accessed_at": "2026-11-14T10:00:00+00:00",
            "content_sha256": content_sha256,
            "parser_version": PARSER_VERSION,
            "snapshot_file": snap_file.name,
            "snapshot_sha256": content_sha256,
            "category": "research",
            "company": "Crystal Crop Protection",
            "listing_date": "2026-11-14",
        },
    )

    ld = confirm_listing_date_from_overview(overview_url)
    assert ld == dt.date(2026, 11, 26), f"Expected 2026-11-26 from HTML, got {ld}"

