"""TDD tests for D-142: comma-formatted price extraction and exchange metadata matching."""

from datetime import date
from decimal import Decimal

import pytest

from opi.actuals import _extract_table_open, parse_source_value_metadata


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
