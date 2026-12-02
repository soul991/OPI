"""TDD tests for D-142: comma-formatted price extraction and exchange metadata matching."""

from datetime import date
from decimal import Decimal

import pytest

from opi.actuals import (
    _decimal_price_tokens,
    _extract_table_open,
    _is_csv_table_line,
    parse_source_value_metadata,
)


LISTING_DATE = date(2026, 10, 22)


@pytest.mark.parametrize(
    ("raw_cell", "expected"),
    [
        ("1,358.00", Decimal("1358.00")),
        ("12,345.60", Decimal("12345.60")),
        ("₹1,000", Decimal("1000")),
        ("Rs. 1,25,000.50", Decimal("125000.50")),
        ("720.03", Decimal("720.03")),
    ],
)
def test_extract_table_open_tsv_and_space_tables_comma_prices(raw_cell: str, expected: Decimal):
    """TSV, space-aligned, and HTML table rows parse Western/Indian grouped and plain prices."""
    tsv = f"Date\tOpen\tHigh\n22-Oct-2026\t{raw_cell}\t999999.00\n"
    assert _extract_table_open(tsv, LISTING_DATE) == expected

    spaced = f"Date          Open                  High\n22-Oct-2026   {raw_cell}     999999.00\n"
    assert _extract_table_open(spaced, LISTING_DATE) == expected

    single_spaced = f"Date Open High\n22-Oct-2026 {raw_cell} 999999.00\n"
    assert _extract_table_open(single_spaced, LISTING_DATE) == expected

    html = (
        "<table><tr><th>Date</th><th>Open</th><th>High</th></tr>"
        f"<tr><td>22-Oct-2026</td><td>{raw_cell}</td><td>999999.00</td></tr></table>"
    )
    assert _extract_table_open(html, LISTING_DATE) == expected


@pytest.mark.parametrize(
    ("csv_body", "expected"),
    [
        ("Date,Open,High\n22-Oct-2026,720.03,740.00\n", Decimal("720.03")),
        ('Date,Open,High\n22-Oct-2026,"1,358.00",1400.00\n', Decimal("1358.00")),
        ('Date,Open,High\n22-Oct-2026,"12,345.60",13000.00\n', Decimal("12345.60")),
        ('Date,Open,High\n22-Oct-2026,"₹1,000",1050.00\n', Decimal("1000")),
        ('Date,Open,High\n22-Oct-2026,"Rs. 1,25,000.50",130000.00\n', Decimal("125000.50")),
        ("Date,22-Oct-2026\nOpen,720.03,High\n", Decimal("720.03")),
        ('Date,22-Oct-2026\nOpen,"1,358.00",High\n', Decimal("1358.00")),
    ],
)
def test_extract_table_open_csv_delimiter_and_quoted_fields(csv_body: str, expected: Decimal):
    """Genuine CSV rows split by delimiter (Open,720.03,High) and preserve quoted grouped fields."""
    assert _extract_table_open(csv_body, LISTING_DATE) == expected


@pytest.mark.parametrize(
    "bad_body",
    [
        "Date,Open,High\n22-Oct-2026,1,358.00,1400.00\n",
        "Date,22-Oct-2026\nOpen,1,358.00,High\n",
        'Date,Open,High\n22-Oct-2026,"1,35",1400.00\n',
        'Date,Open,High\n22-Oct-2026,"1,3580",1400.00\n',
        "Date\tOpen\tHigh\n22-Oct-2026\t1,35\t1400.00\n",
        "Date\tOpen\tHigh\n22-Oct-2026\t1,3580\t1400.00\n",
        "<table><tr><th>Date</th><th>Open</th></tr><tr><td>22-Oct-2026</td><td>1,35</td></tr></table>",
        "<table><tr><th>Date</th><th>Open</th></tr><tr><td>22-Oct-2026</td><td>1,3580</td></tr></table>",
    ],
)
def test_extract_table_open_rejects_ambiguous_or_truncated_commas(bad_body: str):
    """Ambiguous digit groupings or unquoted split CSV prices return None (never silently guess)."""
    assert _extract_table_open(bad_body, LISTING_DATE) is None


def test_parse_source_value_metadata_prose_western_grouped_exchange():
    """Prose quoting ₹1,358.00 must match extracted_price=1358.0 and resolve NSE (not UNKNOWN)."""
    html = (
        "<html><body><article><p>"
        "Jio Platforms shares listed at ₹1,358.00 on NSE against an issue price of ₹1,119.00."
        "</p></article></body></html>"
    )
    meta = parse_source_value_metadata(
        content=html,
        target_date=date(2026, 10, 28),
        publisher="Groww",
        extracted_price=1358.00,
        url="https://groww.in/blog/jio-platforms-listing",
    )
    assert meta["value"] == 1358.00
    assert meta["exchange"] == "NSE"
    assert meta["quantity"] == "listing_price"

    meta_unextracted = parse_source_value_metadata(
        content=html,
        target_date=date(2026, 10, 28),
        publisher="Groww",
        extracted_price=None,
        url="https://groww.in/blog/jio-platforms-listing",
    )
    assert meta_unextracted["value"] == 1358.00
    assert meta_unextracted["exchange"] == "NSE"
    assert meta_unextracted["quantity"] == "listing_price"


def test_parse_source_value_metadata_prose_indian_grouping_and_1000_threshold():
    """Prose with Rs. Indian grouping (Rs. 1,25,000.50) and >= ₹1,000 matches cleanly."""
    indian_html = (
        "<html><body><div><p>"
        "Shares opened at Rs. 1,25,000.50 on BSE today."
        "</p></div></body></html>"
    )
    meta_ind = parse_source_value_metadata(
        content=indian_html,
        target_date=LISTING_DATE,
        publisher="Moneycontrol",
        extracted_price=125000.50,
        url="https://api.moneycontrol.com/news/test",
    )
    assert meta_ind["value"] == 125000.50
    assert meta_ind["exchange"] == "BSE"

    threshold_html = "<html><body><p>IPO shares listed on NSE at >= ₹1,000 per share.</p></body></html>"
    meta_1k = parse_source_value_metadata(
        content=threshold_html,
        target_date=LISTING_DATE,
        publisher="Groww",
        extracted_price=1000.0,
        url="https://groww.in/blog/test-1k",
    )
    assert meta_1k["value"] == 1000.0
    assert meta_1k["exchange"] == "NSE"

    meta_1k_unextracted = parse_source_value_metadata(
        content="IPO shares listed on NSE at >= ₹1,000 per share.",
        target_date=LISTING_DATE,
        publisher="Groww",
        extracted_price=None,
        url="https://groww.in/blog/test-1k-plain",
    )
    assert meta_1k_unextracted["value"] == 1000.0
    assert meta_1k_unextracted["exchange"] == "NSE"
    assert meta_1k_unextracted["quantity"] == "listing_price"

    plain_prose = "Company shares listed at ₹1,358.00 on BSE."
    meta_plain = parse_source_value_metadata(
        content=plain_prose,
        target_date=LISTING_DATE,
        publisher="Groww",
        extracted_price=1358.0,
        url="https://groww.in/blog/plain-prose",
    )
    assert meta_plain["value"] == 1358.0
    assert meta_plain["exchange"] == "BSE"
    assert meta_plain["quantity"] == "listing_price"


@pytest.mark.parametrize("bad_token", ["1,35", "1,3580", "₹1,35", "Rs. 1,3580"])
def test_parse_source_value_metadata_rejects_ambiguous_prose_price(bad_token: str):
    """Ambiguous grouped numbers in prose must stay unparsed (value=None), never guessed."""
    html = f"<html><body><p>Shares listed at {bad_token} on NSE.</p></body></html>"
    meta = parse_source_value_metadata(
        content=html,
        target_date=LISTING_DATE,
        publisher="Groww",
        extracted_price=None,
        url="https://groww.in/blog/ambiguous-price",
    )
    assert meta["value"] is None


# ==============================================================================
# Part 1 Step 4 Remediation Regression Tests (D-142 hardening)
# ==============================================================================

OCT_28 = date(2026, 10, 28)


def test_rs_no_space_not_misclassified_as_csv_and_decimal_tokens():
    """Rs.1,000 / Rs.1,35,800.50 (no space after dot) must not trigger CSV splitting."""
    assert _is_csv_table_line("Rs.1,000") is False
    assert _is_csv_table_line("2026-10-28 Rs.1,000 1402.50") is False
    assert _is_csv_table_line("2026-10-28 Rs.1,35,800.50 140000") is False
    assert _is_csv_table_line('Open Price "1,250.50"') is False

    assert _decimal_price_tokens("Rs.1,000") == {Decimal("1000")}
    assert _decimal_price_tokens("Rs.1,35,800.50") == {Decimal("135800.50")}
    assert Decimal("1358.00") in _decimal_price_tokens(
        "Shares listed at ₹1,358.00, against issue price of ₹1,119.00."
    )
    assert Decimal("1358.00") in _decimal_price_tokens('22-Oct-2026, "1,358.00", 1400.00')
    assert Decimal("1358.00") not in _decimal_price_tokens("Open,1,358.00,High")
    assert Decimal("1358.00") not in _decimal_price_tokens("22-Oct-2026,1,358.00,1400.00")


@pytest.mark.parametrize(
    ("raw_cell", "expected"),
    [
        ("Rs.1,000", Decimal("1000")),
        ("Rs.1,35,800.50", Decimal("135800.50")),
        ("INR1,358.00", Decimal("1358.00")),
    ],
)
def test_extract_table_open_no_space_currency_in_space_tables(raw_cell: str, expected: Decimal):
    """Space-aligned and single-space tables with Rs.1,000 / Rs.1,35,800.50 must not return None or truncate."""
    single_spaced = f"Date Open Close\n2026-10-28 {raw_cell} 1402.50\n"
    assert _extract_table_open(single_spaced, OCT_28) == expected

    wide_spaced = f"Date          Open                  Close\n2026-10-28    {raw_cell}     1402.50\n"
    assert _extract_table_open(wide_spaced, OCT_28) == expected

    tsv = f"Date\tOpen\tClose\n2026-10-28\t{raw_cell}\t1402.50\n"
    assert _extract_table_open(tsv, OCT_28) == expected

    pipe = f"Date | Open | Close\n2026-10-28 | {raw_cell} | 1402.50\n"
    assert _extract_table_open(pipe, OCT_28) == expected

    csv_quoted = f'Date,Open,Close\n2026-10-28,"{raw_cell}",1402.50\n'
    assert _extract_table_open(csv_quoted, OCT_28) == expected


def test_extract_table_open_no_space_currency_and_wide_comma_date_edge_cases():
    """Verify exact non-truncation on Rs.1,35,800.50, wide comma dates, and refusal of Rs.1,35."""
    # Explicit regression from Step 4: previously returned Decimal('35')
    assert _extract_table_open("Date Open Close\n2026-10-28 Rs.1,35,800.50 140000", OCT_28) == Decimal("135800.50")
    # Wide table whose date cell itself contains a comma ("Oct 28, 2026")
    assert _extract_table_open("Date          Open          Close\nOct 28, 2026  1,358.00      1,402.50", OCT_28) == Decimal("1358.00")
    # Ambiguous grouping still refused
    assert _extract_table_open("Date Open Close\n2026-10-28 Rs.1,35 140000", OCT_28) is None
    assert _extract_table_open("Date Open Close\n2026-10-28 Rs.1,3580 140000", OCT_28) is None


@pytest.mark.parametrize(
    ("raw_val", "expected_dec", "expected_flt"),
    [
        ("1,358.00", Decimal("1358.00"), 1358.0),
        ("1358.00", Decimal("1358.00"), 1358.0),
        ("1,35,800.50", Decimal("135800.50"), 135800.5),
        ("720", Decimal("720"), 720.0),
        ("720.0", Decimal("720.0"), 720.0),
        ("Rs.1,000", Decimal("1000"), 1000.0),
        ("720.03", Decimal("720.03"), 720.03),
    ],
)
def test_step4_cases_headered_tables_and_metadata(raw_val: str, expected_dec: Decimal, expected_flt: float):
    """All Step 4 scalar/comma/currency formats parse consistently across table formats and metadata."""
    space_tbl = f"Date Open Close\n2026-10-28 {raw_val} 1402.50\n"
    assert _extract_table_open(space_tbl, OCT_28) == expected_dec
    meta = parse_source_value_metadata(space_tbl, OCT_28, "Chittorgarh", extracted_price=None)
    assert meta["value"] == expected_flt
    assert meta["quantity"] == "open"


def test_extract_table_open_two_price_and_date_price_inputs():
    """Dated two-price KV quote rows parse Open cleanly; undated or prose sentences stay None."""
    # Undated bare two-price string has no date context -> must not parse as a table
    assert _extract_table_open("Open 1,358.00 Close 1,402.50", OCT_28) is None

    # Dated two-price KV lines -> unambiguously valid
    assert _extract_table_open("2026-10-28\nOpen 1,358.00 Close 1,402.50", OCT_28) == Decimal("1358.00")
    assert _extract_table_open("Date: 2026-10-28\nOpen 1,358.00 Close 1,402.50", OCT_28) == Decimal("1358.00")
    assert _extract_table_open("2026-10-28\nClose 1,402.50 Open 1,358.00", OCT_28) == Decimal("1358.00")
    assert _extract_table_open("2026-10-28\nOpen: Rs.1,000 Close: 1,402.50", OCT_28) == Decimal("1000")

    # Headered CSV and explicit Date + Open: KV
    assert _extract_table_open("Date,Open\n2026-10-28, 720.03", OCT_28) == Decimal("720.03")
    assert _extract_table_open("Date: 2026-10-28, Open: 720.03", OCT_28) == Decimal("720.03")

    # Headerless bare CSV and unquoted split CSV must still be refused
    assert _extract_table_open("2026-10-28, 720.03", OCT_28) is None
    assert _extract_table_open("Date: 2026-10-28, Open: 1,358.00", OCT_28) is None
    assert _extract_table_open("2026-10-28\nOpen 1,35 Close 1,402.50", OCT_28) is None

    # Bare ambiguous prose sentences with a date must NOT be parsed as tables
    assert _extract_table_open("2026-10-28\nWe remain open 24 hours a day.", OCT_28) is None
    assert _extract_table_open("2026-10-28\nShares opened at 1,358.00 and closed at 1,402.50.", OCT_28) is None
    assert _extract_table_open("On 2026-10-28, open 720.03 on NSE", OCT_28) is None


def test_parse_source_value_metadata_opened_at_colon_and_two_price_exchange():
    """m_txt supports 'opened at' and 'Open:' colons, and resolves same-sentence NSE past Close price."""
    m_opened = parse_source_value_metadata(
        "Shares opened at 1,358.00 on NSE against an issue price of 1,100.00.",
        OCT_28,
        "Groww",
        extracted_price=None,
    )
    assert m_opened["value"] == 1358.0
    assert m_opened["exchange"] == "NSE"
    assert m_opened["quantity"] == "open"

    m_colon = parse_source_value_metadata(
        "Date: 2026-10-28, Open: 720.03",
        OCT_28,
        "Groww",
        extracted_price=None,
    )
    assert m_colon["value"] == 720.03
    assert m_colon["quantity"] == "open"

    m_colon_plain = parse_source_value_metadata(
        "Open: 720.03",
        OCT_28,
        "Groww",
        extracted_price=None,
    )
    assert m_colon_plain["value"] == 720.03
    assert m_colon_plain["quantity"] == "open"

    # Two-price plain prose: Close price sits between Open price and NSE
    m_two = parse_source_value_metadata(
        "Open 1,358.00 Close 1,402.50 on NSE",
        OCT_28,
        "Groww",
        extracted_price=None,
    )
    assert m_two["value"] == 1358.0
    assert m_two["exchange"] == "NSE"
    assert m_two["quantity"] == "open"

    m_two_ext = parse_source_value_metadata(
        "Open 1,358.00 Close 1,402.50 on NSE",
        OCT_28,
        "Groww",
        extracted_price=1358.0,
    )
    assert m_two_ext["value"] == 1358.0
    assert m_two_ext["exchange"] == "NSE"
    assert m_two_ext["quantity"] == "open"


def test_parse_source_value_metadata_preserves_safety_boundaries():
    """Widened prose/exchange parsing must never break wrong-entity, ambiguity, or JSON guards."""
    # Sentence break blocks attribution from another sentence
    m_sent = parse_source_value_metadata(
        "Open 1,358.00. Close 1,402.50 on NSE.",
        OCT_28,
        "Groww",
        extracted_price=1358.0,
    )
    assert m_sent["exchange"] == "UNKNOWN"

    # Multi-exchange ambiguity in same sentence stays UNKNOWN
    m_both = parse_source_value_metadata(
        "Open 1,358.00 Close 1,402.50 on NSE and BSE",
        OCT_28,
        "Groww",
        extracted_price=1358.0,
    )
    assert m_both["exchange"] == "UNKNOWN"

    # Second open quote in same sentence does not leak exchange to first price
    m_peer = parse_source_value_metadata(
        "Open 1,358.00, Peer Open 900.00 on NSE",
        OCT_28,
        "Groww",
        extracted_price=1358.0,
    )
    assert m_peer["exchange"] == "UNKNOWN"

    # Tight exchange match still picks BSE for 244.10 when both exchanges appear on one line
    m_bse = parse_source_value_metadata(
        "NSE Open 248.00 BSE Open 244.10",
        OCT_28,
        "Groww",
        extracted_price=244.10,
    )
    assert m_bse["exchange"] == "BSE"

    # Wrong-date table header must not capture year 2026 across newline
    m_wrong_date = parse_source_value_metadata(
        "Date Open\n2026-10-29 720.03",
        OCT_28,
        "Chittorgarh",
        extracted_price=None,
    )
    assert m_wrong_date["value"] is None

    # Bare headerless CSV row without Open label must remain unparsed
    m_bare = parse_source_value_metadata("2026-10-28, 720.03", OCT_28, "Groww", extracted_price=None)
    assert m_bare["value"] is None

    # Raw yfinance JSON key '"Open":1358.0' must not be grabbed by prose m_txt
    m_json = parse_source_value_metadata(
        '{"2026-10-27T18:30:00.000Z":{"Open":1358.0,"Close":1417.5}}',
        OCT_28,
        "Yahoo Finance",
        extracted_price=None,
    )
    assert m_json["value"] is None

    # Ambiguous comma groupings with opened at / Open: must remain None
    for bad in ("Shares opened at 1,35 on NSE.", "Open: 1,3580", "Open: 1,35"):
        assert parse_source_value_metadata(bad, OCT_28, "Groww", extracted_price=None)["value"] is None
