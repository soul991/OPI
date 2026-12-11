"""Evidence-backed recording of official IPO listing-day opening prices."""

from __future__ import annotations

import csv
import hashlib
import json
import re
import statistics
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation
import logging
from pathlib import Path

logger = logging.getLogger(__name__)
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlsplit

import pandas as pd
import requests
from bs4 import BeautifulSoup

from opi.collect import DEFAULT_HEADERS, extract_clean_text_from_html
from opi.log import IST, LOG_PATH, ROOT_DIR, get_write_timestamp, update_actual_outcome
from opi.net_guard import (
    ALLOWED_COLLECTOR_HOSTS,
    OFFICIAL_EXCHANGE_HOSTS,
    SAFE_UI_NET_ERROR,
    NetworkGuardError,
    guarded_get,
)

MAX_RESPONSE_BYTES = 12 * 1024 * 1024
MAX_REDIRECTS = 3
OFFICIAL_EXCHANGE_DOMAINS = ("nseindia.com", "bseindia.com")
TOLERANCE_PCT: float = 1.0  # Inviolable 1.0% relative tolerance constant (D-100)
TIER2B_SAME_DAY_CUTOFF_IST: time = time(16, 0)  # D-096: same-day Tier 2b eligible only at/after 16:00 IST
PRICE_TOKEN = re.compile(r"(?<![\w])(?:₹\s*)?([0-9][0-9,]*(?:\.[0-9]+)?)(?![\w])")
OPENING_PRICE_LABEL = re.compile(
    r"\b(?:(?:listing|opening|open|first[\s-]+traded?)\s+(?:day\s+)?price|open)\b",
    re.IGNORECASE,
)


class ActualsEvidenceError(ValueError):
    """Raised when source evidence is unsafe, unavailable, or does not prove the input."""


def is_official_exchange_url(url: str) -> bool:
    """Accept HTTPS URLs hosted on NSE or BSE domains only."""
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower().rstrip(".")
        return (
            parts.scheme == "https"
            and not parts.username
            and not parts.password
            and parts.port in (None, 443)
            and any(host == domain or host.endswith("." + domain) for domain in OFFICIAL_EXCHANGE_DOMAINS)
        )
    except ValueError:
        return False


def _read_exchange_response_bytes(response: Any) -> bytes:
    """Extract bounded response bytes from a guarded_get response or test double."""
    raw_content = getattr(response, "content", None)
    if isinstance(raw_content, (bytes, bytearray)):
        return bytes(raw_content)

    iter_fn = getattr(response, "iter_content", None)
    if callable(iter_fn):
        chunks: list[bytes] = []
        total = 0
        try:
            for chunk in iter_fn(chunk_size=64 * 1024):
                if not chunk:
                    continue
                chunk_bytes = chunk.encode("utf-8", errors="replace") if isinstance(chunk, str) else bytes(chunk)
                total += len(chunk_bytes)
                if total > MAX_RESPONSE_BYTES:
                    raise ActualsEvidenceError("Official exchange response exceeded the 12 MiB evidence limit.")
                chunks.append(chunk_bytes)
        except requests.RequestException as exc:
            raise ActualsEvidenceError(f"Could not read official exchange response: {exc}") from exc
        return b"".join(chunks)

    raw_text = getattr(response, "text", None)
    if isinstance(raw_text, str):
        return raw_text.encode("utf-8")
    return b""


def _fetch_exchange_page(url: str, timeout: tuple[int, int] = (6, 20)) -> tuple[str, bytes, str]:
    """Fetch a bounded HTML/text response via net_guard, validating every redirect destination."""
    try:
        response = guarded_get(
            url,
            headers=DEFAULT_HEADERS,
            timeout=timeout,
            max_redirects=MAX_REDIRECTS,
            max_bytes=MAX_RESPONSE_BYTES,
            allowed_hosts=OFFICIAL_EXCHANGE_HOSTS,
            getter=requests.get,
        )
    except NetworkGuardError as exc:
        msg = str(exc)
        if "redirect limit exceeded" in msg:
            raise ActualsEvidenceError(
                f"Official exchange page exceeded the redirect limit ({SAFE_UI_NET_ERROR})."
            ) from exc
        if "redirect missing Location" in msg:
            raise ActualsEvidenceError(
                f"Official exchange returned a redirect without a destination ({SAFE_UI_NET_ERROR})."
            ) from exc
        if "exceeds max_bytes" in msg or "invalid Content-Length" in msg:
            raise ActualsEvidenceError(
                f"Official exchange response exceeded the 12 MiB evidence limit ({SAFE_UI_NET_ERROR})."
            ) from exc
        raise ActualsEvidenceError(
            f"Source and redirect URLs must use HTTPS on NSE or BSE domains ({msg})."
        ) from exc
    except requests.RequestException as exc:
        raise ActualsEvidenceError(f"Could not fetch official exchange page: {exc}") from exc

    try:
        if response.status_code != 200:
            raise ActualsEvidenceError(f"Official exchange returned HTTP {response.status_code}.")

        resp_headers = getattr(response, "headers", None)
        raw_ct = (
            resp_headers.get("Content-Type", "")
            if resp_headers is not None and hasattr(resp_headers, "get")
            else ""
        )
        content_type = str(raw_ct).split(";", 1)[0].strip().lower()
        if content_type not in {
            "text/html", "application/xhtml+xml", "application/json", "text/plain",
        }:
            raise ActualsEvidenceError(
                f"Unsupported exchange response type '{content_type or 'unknown'}'; expected HTML or text."
            )

        body = _read_exchange_response_bytes(response)
        if len(body) > MAX_RESPONSE_BYTES:
            raise ActualsEvidenceError("Official exchange response exceeded the 12 MiB evidence limit.")
        if not body:
            raise ActualsEvidenceError("Official exchange returned an empty page.")
        final_url = response.url if isinstance(getattr(response, "url", None), str) and response.url else url
        return final_url, body, content_type
    finally:
        close_fn = getattr(response, "close", None)
        if callable(close_fn):
            try:
                close_fn()
            except Exception:
                pass


def _date_variants(value: date) -> tuple[str, ...]:
    return (
        value.strftime("%Y-%m-%d"),
        value.strftime("%Y/%m/%d"),
        value.strftime("%d-%b-%Y"),
        value.strftime("%d-%b-%y"),
        value.strftime("%d %b %Y"),
        value.strftime("%b %d, %Y"),
        value.strftime("%d %B %Y"),
        value.strftime("%B %d, %Y"),
        value.strftime("%d/%m/%Y"),
        value.strftime("%d-%m-%Y"),
    )


_STRICT_GROUPED_NUMBER_RE = re.compile(
    r"^(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3}|\d+)(?:\.\d+)?$"
)
_CURRENCY_PREFIX_RE = re.compile(r"^(?:₹|&#8377;|Rs\.?|INR)\s*", re.IGNORECASE)
_TEXT_PRICE_CAPTURE_RE = re.compile(
    r"(?<![\d.])(?<!\d,)(?:(?:₹|&#8377;|Rs\.?|INR)\s*)?([0-9][0-9,]*(?:\.[0-9]+)?)(?![\d.]|,\d)",
    re.IGNORECASE,
)


def _parse_strict_price(raw: str) -> Optional[Decimal]:
    """Parse a price token only if ungrouped or valid Western/Indian digit-grouped."""
    cleaned = _CURRENCY_PREFIX_RE.sub("", (raw or "").strip()).strip()
    if not cleaned or not _STRICT_GROUPED_NUMBER_RE.fullmatch(cleaned):
        return None
    try:
        val = Decimal(cleaned.replace(",", ""))
    except InvalidOperation:
        return None
    return val if val.is_finite() and val >= 0 else None


def _parse_price_cell(cell: str) -> Optional[Decimal]:
    """Parse a table cell into Decimal, refusing ambiguous comma groupings."""
    cleaned = (cell or "").strip()
    if not cleaned:
        return None
    direct = _parse_strict_price(cleaned)
    if direct is not None:
        return direct
    matches = list(_TEXT_PRICE_CAPTURE_RE.finditer(cleaned))
    if not matches:
        return None
    parsed: list[Decimal] = []
    for match in matches:
        val = _parse_strict_price(match.group(1))
        if val is None:
            return None
        parsed.append(val)
    return parsed[0] if len(parsed) == 1 else None


def _group_indian_digits(digits: str) -> str:
    if len(digits) <= 3:
        return digits
    prefix, last3 = digits[:-3], digits[-3:]
    groups: list[str] = []
    while len(prefix) > 2:
        groups.append(prefix[-2:])
        prefix = prefix[:-2]
    if prefix:
        groups.append(prefix)
    return ",".join(reversed(groups)) + "," + last3


def _build_price_patterns(price: float) -> list[str]:
    """Build boundary-safe regex patterns matching ungrouped, Western, and Indian comma forms."""
    raw_candidates = [f"{price:.2f}", f"{price:.1f}", str(price)]
    if float(price).is_integer():
        raw_candidates.append(str(int(round(price))))
    seen: set[str] = set()
    variants: list[str] = []
    for raw in raw_candidates:
        if raw in seen:
            continue
        seen.add(raw)
        variants.append(raw)
        if "." in raw:
            int_part, frac_part = raw.split(".", 1)
            suffix = f".{frac_part}"
        else:
            int_part, suffix = raw, ""
        if int_part.isdigit() and len(int_part) > 3:
            west = f"{int(int_part):,}{suffix}"
            ind = f"{_group_indian_digits(int_part)}{suffix}"
            for grouped in (west, ind):
                if grouped not in seen:
                    seen.add(grouped)
                    variants.append(grouped)
    return [
        rf"(?<![\d.])(?<!\d,)(?:(?:₹|&#8377;|Rs\.?|INR)\s*)?{re.escape(v)}(?![\d.]|,\d)"
        for v in variants
    ]


_CSV_QUOTED_FIELD_RE = re.compile(r'(?:^|,)\s*"[^"]*"\s*(?:,|$)')
_TIGHT_CSV_LINE_RE = re.compile(
    r"(?:^|[^\d\s]),|,(?:[^\d\s]|$)|\d+\.\d+,(?!\s)|\d{4},(?!\s)"
)
_KV_ONE_WORD_LABELS = frozenset({"open", "close", "high", "low", "ltp", "last"})
_KV_TWO_WORD_LABELS = frozenset(
    {
        "open price",
        "opening price",
        "close price",
        "closing price",
        "prev close",
        "prev. close",
        "previous close",
    }
)
_KV_OPEN_LABELS = frozenset({"open", "open price", "opening price"})
_PROSE_OPEN_PRICE_RE = re.compile(
    r"(?<![\w-])(?:"
    r"(?:listed\s+at|shares\s+listed\s+at|opened(?:\s+on\s+(?:nse|bse))?\s+at|opening\s+price(?:\s+of)?|listed\s+on\s+(?:nse|bse)\s+at)\s*(?::\s*)?"
    r"|open(?:[ \t]*:\s*|[ \t]+|(?=[₹>]|&#8377;))"
    r")(?:>=|>)?[ \t]*(?:₹|&#8377;|Rs\.?|INR)?[ \t]*([0-9][0-9,]*(?:\.[0-9]+)?)(?![\d.]|,\d|-\d{2}-|-[A-Za-z]{3}-)",
    re.IGNORECASE,
)
_SENTENCE_BREAK_RE = re.compile(
    r"[;\n<>]|(?<!\bRs)(?<!\bLtd)(?<!\bInc)\.(?=\s|$)",
    re.IGNORECASE,
)
_SECOND_QUOTE_RE = re.compile(
    r"\b(?:open(?:ed|ing)?|listed)\b[^0-9\n]{0,20}\d",
    re.IGNORECASE,
)
_EXCH_TOKEN_RE = re.compile(r"\b(NSE|BSE)\b", re.IGNORECASE)


def _match_sentence_exchange_around_price(text: str, price_patterns: list[str]) -> str:
    """Resolve NSE/BSE within the same sentence/line (<=80 chars) when intermediate prices appear."""
    for pat in price_patterns:
        nse_hit = False
        bse_hit = False
        for m_p in re.finditer(pat, text, re.IGNORECASE):
            left_raw = text[max(0, m_p.start() - 80) : m_p.start()]
            left_breaks = list(_SENTENCE_BREAK_RE.finditer(left_raw))
            left = left_raw[left_breaks[-1].end() :] if left_breaks else left_raw

            right_raw = text[m_p.end() : m_p.end() + 80]
            right_break = _SENTENCE_BREAK_RE.search(right_raw)
            right = right_raw[: right_break.start()] if right_break else right_raw

            for m_ex in _EXCH_TOKEN_RE.finditer(left):
                if not _SECOND_QUOTE_RE.search(left[m_ex.end() :]):
                    if m_ex.group(1).upper() == "NSE":
                        nse_hit = True
                    else:
                        bse_hit = True
            for m_ex in _EXCH_TOKEN_RE.finditer(right):
                if not _SECOND_QUOTE_RE.search(right[: m_ex.start()]):
                    if m_ex.group(1).upper() == "NSE":
                        nse_hit = True
                    else:
                        bse_hit = True
        if nse_hit and not bse_hit:
            return "NSE"
        if bse_hit and not nse_hit:
            return "BSE"
    return "UNKNOWN"


def _extract_prose_open_price(text: str) -> Optional[float]:
    """Extract an explicitly labelled opening/listing price from prose text."""
    m_txt = _PROSE_OPEN_PRICE_RE.search(text)
    if not m_txt:
        return None
    parsed = _parse_strict_price(m_txt.group(1))
    return float(parsed) if parsed is not None else None


def _decimal_price_tokens(text: str) -> set[Decimal]:
    values: set[Decimal] = set()
    for line in (text or "").splitlines() or [""]:
        segments = [line]
        if "," in line and (
            _CSV_QUOTED_FIELD_RE.search(line)
            or _TIGHT_CSV_LINE_RE.search(line)
        ):
            try:
                segments = list(csv.reader([line], skipinitialspace=True))[0]
            except csv.Error:
                pass
        for seg in segments:
            for match in _TEXT_PRICE_CAPTURE_RE.finditer(seg):
                val = _parse_strict_price(match.group(1))
                if val is not None:
                    values.add(val)
    return values


def _is_csv_table_line(line: str) -> bool:
    """Return True when commas in a line act as CSV field delimiters rather than digit grouping."""
    if "," not in line:
        return False
    if _CSV_QUOTED_FIELD_RE.search(line):
        return True
    # Any comma not strictly between two digits (e.g. header words, Open,720.03,High) is a delimiter
    if re.search(r"(?:^|[^\d]),|,(?:[^\d]|$)", line):
        return True
    # Comma after a fractional number (e.g. 720.03,740.00) or after 4+ digits (e.g. 2026,120)
    if re.search(r"\d+\.\d+,|\d{4},", line):
        return True
    return False


def _tokenize_table_line(line: str, table_mode: Optional[str]) -> tuple[list[str], Optional[str]]:
    """Split a tabular text line cleanly using TSV, pipe, csv.reader, wide-space, or space tokens."""
    if "\t" in line:
        return [p.strip() for p in line.rstrip("\r\n").split("\t")], "tab"
    if "|" in line:
        return [p.strip() for p in line.strip().strip("|").split("|")], "pipe"
    if table_mode == "csv" or (table_mode is None and _is_csv_table_line(line)):
        try:
            row = next(csv.reader([line], skipinitialspace=True))
            return [p.strip() for p in row], "csv"
        except csv.Error:
            pass
    stripped = line.strip()
    if not stripped:
        return [], table_mode
    if re.search(r"\s{2,}", stripped):
        return [p.strip() for p in re.split(r"\s{2,}", stripped) if p.strip()], "wide"
    # Merge currency marker with following number in single-space free-text rows (str.split treats \u00a0 as whitespace)
    merged = re.sub(r"\b(Rs\.?|INR)\s+(?=[0-9])", "\\1\x00", stripped, flags=re.IGNORECASE)
    merged = re.sub(r"(₹|&#8377;)\s+(?=[0-9])", "\\1\x00", merged)
    parts = [p.replace("\x00", " ").strip() for p in merged.split() if p.strip()]
    return parts, table_mode or "space"


def _extract_space_kv_open(
    parts: list[str],
    kind: Optional[str],
    date_vars: set[str],
) -> Decimal | None:
    """Parse strictly alternating OHLC key-value tokens (e.g. 'Open 1,358.00 Close 1,402.50')."""
    idx = 0
    if idx < len(parts):
        first_low = parts[idx].lower()
        if first_low.rstrip(":") == "date" and idx + 1 < len(parts) and parts[idx + 1].lower() in date_vars:
            idx += 2
        elif first_low in date_vars:
            idx += 1

    pairs: list[tuple[str, Decimal, bool]] = []
    while idx < len(parts):
        tok = parts[idx]
        if ":" in tok and not tok.endswith(":"):
            lbl_raw, val_raw = tok.split(":", 1)
            lbl = lbl_raw.strip().lower()
            if lbl in _KV_ONE_WORD_LABELS and val_raw.strip():
                val = _parse_strict_price(val_raw)
                if val is None:
                    return None
                pairs.append((lbl, val, True))
                idx += 1
                continue

        if idx + 1 < len(parts):
            two = f"{tok} {parts[idx + 1]}".lower()
            two_lbl = two.rstrip(":")
            if two_lbl in _KV_TWO_WORD_LABELS:
                if idx + 2 >= len(parts):
                    return None
                val = _parse_strict_price(parts[idx + 2])
                if val is None:
                    return None
                pairs.append((two_lbl, val, two.endswith(":")))
                idx += 3
                continue

        one = tok.lower()
        one_lbl = one.rstrip(":")
        if one_lbl in _KV_ONE_WORD_LABELS:
            if idx + 1 >= len(parts):
                return None
            val = _parse_strict_price(parts[idx + 1])
            if val is None:
                return None
            pairs.append((one_lbl, val, one.endswith(":")))
            idx += 2
            continue

        return None

    if not pairs:
        return None
    if not (len(pairs) >= 2 or any(has_colon for _, _, has_colon in pairs) or kind == "wide"):
        return None
    open_vals = [val for lbl, val, _ in pairs if lbl in _KV_OPEN_LABELS]
    return open_vals[0] if len(open_vals) == 1 else None


def _extract_table_open(content: str, listing_date: date) -> Decimal | None:
    """Extract opening price from a historical price table (HTML, CSV, TSV, or spaced text) for listing_date."""
    date_vars = set(v.casefold() for v in _date_variants(listing_date))
    # 1. HTML table check
    if "<table" in content.lower():
        try:
            soup = BeautifulSoup(content, "html.parser")
            for table in soup.find_all("table"):
                header = None
                for tr in table.find_all("tr"):
                    cells = [td.get_text(strip=True) for td in tr.find_all(["th", "td"])]
                    lower = [c.lower() for c in cells]
                    if any("date" in c for c in lower) and any("open" in c for c in lower):
                        header = lower
                        continue
                    if header and any(any(dv in c.lower() for dv in date_vars) for c in cells):
                        open_indices = [i for i, h in enumerate(header) if "open" in h]
                        if open_indices and open_indices[0] < len(cells):
                            return _parse_price_cell(cells[open_indices[0]])
        except Exception:
            pass
    # 2. Text / CSV / TSV lines (column-header mode)
    header = None
    table_mode: Optional[str] = None
    lines = content.splitlines()
    for line in lines:
        parts, detected_mode = _tokenize_table_line(line, table_mode)
        if not parts:
            continue
        lower = [p.lower() for p in parts]
        if any("date" in p for p in lower) and any("open" in p for p in lower):
            header = lower
            table_mode = detected_mode
            continue
        if header and any(any(dv in p.lower() for dv in date_vars) for p in parts):
            if table_mode == "csv" and len(parts) != len(header):
                # Refuse ambiguous CSV rows where an unquoted comma split columns
                return None
            open_indices = [i for i, h in enumerate(header) if "open" in h]
            if open_indices and open_indices[0] < len(parts):
                return _parse_price_cell(parts[open_indices[0]])

    # 3. Key-value quote lines (delimited CSV/TSV/pipe, or unambiguous OHLC space KV rows)
    # Only when the target listing_date appears verbatim in a delimited cell or dedicated Date row.
    if any("<" in line and ">" in line for line in lines):
        return None
    has_date_line = False
    for line in lines:
        stripped_date = re.sub(r"^\s*date\s*:?\s*", "", line.strip(), flags=re.IGNORECASE).casefold()
        if stripped_date in date_vars:
            has_date_line = True
            break
        line_parts, _ = _tokenize_table_line(line, None)
        if any(any(dv in p.lower() for dv in date_vars) for p in line_parts):
            has_date_line = True
            break

    if has_date_line:
        for line in lines:
            parts, kind = _tokenize_table_line(line, None)
            if not parts:
                continue
            if "\t" in line or "|" in line or _is_csv_table_line(line):
                for idx, cell in enumerate(parts):
                    cell_stripped = cell.strip()
                    if re.fullmatch(r"(?:open(?:\s*price)?|opening\s*price):?", cell_stripped, re.IGNORECASE):
                        if idx + 1 >= len(parts):
                            return None
                        # Guard against unquoted split comma numbers in CSV rows (e.g., Open,1,358.00,High)
                        if kind == "csv" and idx + 2 < len(parts) and re.match(r"^\d", parts[idx + 2]):
                            return None
                        return _parse_price_cell(parts[idx + 1])
                    m_inline = re.fullmatch(
                        r"(?:open(?:\s*price)?|opening\s*price)\s*:\s*(.+)",
                        cell_stripped,
                        re.IGNORECASE,
                    )
                    if m_inline:
                        if kind == "csv" and idx + 1 < len(parts) and re.match(r"^\d", parts[idx + 1]):
                            return None
                        return _parse_price_cell(m_inline.group(1))
            else:
                kv_open = _extract_space_kv_open(parts, kind, date_vars)
                if kv_open is not None:
                    return kv_open
    return None


def _extract_json_open(content: str) -> Decimal | None:
    """Extract opening price from an official exchange JSON payload."""
    stripped = (content or "").lstrip()
    if not stripped.startswith(("{", "[")):
        return None
    try:
        data = json.loads(stripped)
    except (ValueError, json.JSONDecodeError):
        return None
    raw_open: Any = None
    if isinstance(data, dict):
        price_info = data.get("priceInfo")
        if isinstance(price_info, dict) and "open" in price_info:
            raw_open = price_info.get("open")
        elif isinstance(data.get("data"), list) and data["data"]:
            first = data["data"][0]
            if isinstance(first, dict) and "open" in first:
                raw_open = first.get("open")
        elif "open" in data:
            raw_open = data.get("open")
    if raw_open is None or isinstance(raw_open, bool):
        return None
    try:
        val = Decimal(str(raw_open).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return None
    return val if val.is_finite() and val > 0 else None


def make_yfinance_source_value(
    symbol: str,
    target_date: date,
    open_price: float,
) -> dict[str, Any]:
    """Create a structured source value record for Yahoo Finance (D-101)."""
    sym_upper = symbol.upper()
    if sym_upper.endswith(".NS"):
        exch = "NSE"
    elif sym_upper.endswith(".BO"):
        exch = "BSE"
    else:
        exch = "UNKNOWN"
    return {
        "publisher": "Yahoo Finance",
        "exchange": exch,
        "quantity": "open",
        "bar_date": target_date.isoformat(),
        "value": float(open_price),
    }


def _extract_exchange_column_table_open(content: str) -> dict[str, float]:
    """Extract exchange-mapped opening prices from HTML table with exchange column headers (D-112).

    Handles tables such as Chittorgarh's 'Price Details | BSE | NSE' where column headers
    label the exchanges and rows contain metrics such as 'Open'.
    """
    if "<table" not in content.lower():
        return {}
    try:
        soup = BeautifulSoup(content, "html.parser")
        for table in soup.find_all("table"):
            header_tr = table.find("thead")
            if header_tr:
                header_tr = header_tr.find("tr")
            if not header_tr:
                header_tr = table.find("tr")
            if not header_tr:
                continue
            cells = [c.get_text(strip=True).upper() for c in header_tr.find_all(["th", "td"])]
            col_map: dict[int, str] = {}
            for idx, c in enumerate(cells):
                if re.search(r"\bNSE\b", c):
                    col_map[idx] = "NSE"
                elif re.search(r"\bBSE\b", c):
                    col_map[idx] = "BSE"
            if not col_map:
                continue
            for tr in table.find_all("tr"):
                tds = tr.find_all(["td", "th"])
                if not tds:
                    continue
                first = tds[0].get_text(strip=True).lower()
                if first == "open" or re.search(r"^\s*open\s*$", first, re.I):
                    prices: dict[str, float] = {}
                    for idx, exch in col_map.items():
                        if idx < len(tds):
                            parsed_cell = _parse_price_cell(tds[idx].get_text(strip=True))
                            if parsed_cell is not None:
                                prices[exch] = float(parsed_cell)
                    if prices:
                        return prices
    except Exception:
        pass
    return {}


def parse_source_value_metadata(
    content: str | bytes,
    target_date: date,
    publisher: str,
    extracted_price: Optional[float] = None,
    url: str = "",
    preferred_exchange: Optional[str] = None,
    nse_symbol: Optional[str] = None,
    bse_code: Optional[str] = None,
) -> dict[str, Any]:
    """Extract and strictly label source value metadata from HTML or text (D-101, D-112).

    Workstream A & D-112: labels must come from verified page content; if the exchange
    cannot be definitively read from the page, record UNKNOWN. When tables provide
    exchange column headers (e.g. BSE | NSE), the exchange and price follow the
    primary exchange policy (NSE for NSE-listed IPOs, BSE for BSE-only listings).
    """
    text = content.decode("utf-8", errors="replace") if isinstance(content, bytes) else (content or "")
    price = extracted_price
    exchange = "UNKNOWN"
    quantity = "open"

    exch_prices = _extract_exchange_column_table_open(text)
    if not exch_prices and publisher == "Groww" and "flat" in text.lower():
        # This article format quotes both venues. The first price is also the
        # issue price, but only the explicit flat listing establishes an open.
        prose = _extract_clean_visible_text(text)
        flat = re.search(
            r"\bshares listed (?:at )?flat at the IPO issue price of ₹\s*"
            r"([\d,]+(?:\.\d+)?) apiece on the (NSE|BSE)\b",
            prose, re.I,
        )
        if flat:
            value = _parse_strict_price(flat[1])
            if value is not None:
                exch_prices[flat[2].upper()] = float(value)
            other = re.match(
                r"\.\s*On the (NSE|BSE), the stock opened at ₹\s*"
                r"([\d,]+(?:\.\d+)?) per share\b", prose[flat.end():], re.I,
            )
            if other and other[1].upper() != flat[2].upper():
                value = _parse_strict_price(other[2])
                if value is not None:
                    exch_prices[other[1].upper()] = float(value)
    if not exch_prices and publisher == "Groww":
        prose = _extract_clean_visible_text(text)
        quotes = re.findall(
            r"\bOn the (NSE|BSE), (?:the shares|the stock|it) "
            r"(?:debuted|opened|listed) at ₹\s*([\d,]+(?:\.\d+)?)\b",
            prose, re.I,
        )
        for amount, venue in re.findall(
            r"\b(?:the shares|the stock|it) (?:debuted|opened|listed) at "
            r"₹\s*([\d,]+(?:\.\d+)?) (?:apiece |per share )?on the (NSE|BSE)\b",
            prose, re.I,
        ):
            quotes.append((venue, amount))
        for venue, amount in quotes:
            value = _parse_strict_price(amount)
            if value is not None:
                exch_prices[venue.upper()] = float(value)
    if exch_prices:
        # Determine target exchange per Phase 20 exchange policy
        if preferred_exchange:
            target_exch = preferred_exchange.upper()
        elif nse_symbol or bse_code:
            target_exch = "NSE" if (nse_symbol and str(nse_symbol).strip()) else "BSE"
        elif price is not None:
            matched = [e for e, p in exch_prices.items() if abs(p - price) < 0.01]
            if len(matched) == 1:
                target_exch = matched[0]
            elif "NSE" in matched:
                target_exch = "NSE"
            elif "BSE" in matched:
                target_exch = "BSE"
            else:
                target_exch = "NSE" if "NSE" in exch_prices else "BSE"
        else:
            target_exch = "NSE" if "NSE" in exch_prices else "BSE"

        if target_exch in exch_prices:
            chosen_exch = target_exch
            chosen_price = exch_prices[target_exch]
        elif len(exch_prices) == 1:
            chosen_exch = next(iter(exch_prices))
            chosen_price = exch_prices[chosen_exch]
        else:
            chosen_exch = "NSE" if "NSE" in exch_prices else "BSE"
            chosen_price = exch_prices[chosen_exch]

        exchange = chosen_exch
        if price is None:
            price = chosen_price
        else:
            matching_exchs = [e for e, p in exch_prices.items() if abs(p - price) < 0.01]
            if chosen_exch in matching_exchs:
                exchange = chosen_exch
            elif "NSE" in matching_exchs:
                exchange = "NSE"
            elif matching_exchs:
                exchange = matching_exchs[0]
    else:
        if price is None:
            t_open = _extract_table_open(text, target_date)
            if t_open is not None:
                price = float(t_open)
            else:
                m_open = re.search(
                    r"<tr><td>Open</td><td>(?:₹|&#8377;|Rs\.?|INR)?(?:<!-- -->)?\s*([0-9][0-9,]*(?:\.[0-9]+)?)(?![\d.]|,\d)",
                    text,
                    re.IGNORECASE,
                )
                if m_open:
                    parsed_open = _parse_strict_price(m_open.group(1))
                    if parsed_open is not None:
                        price = float(parsed_open)
                else:
                    m_badge = re.search(
                        r"<span>O\s*<b[^>]*>(?:₹|&#8377;|Rs\.?|INR)?\s*([0-9][0-9,]*(?:\.[0-9]+)?)(?![\d.]|,\d)</b></span>",
                        text,
                        re.IGNORECASE,
                    )
                    if m_badge:
                        parsed_badge = _parse_strict_price(m_badge.group(1))
                        if parsed_badge is not None:
                            price = float(parsed_badge)
                    else:
                        prose_price = _extract_prose_open_price(text)
                        if prose_price is not None:
                            price = prose_price

        if price is not None:
            price_patterns = _build_price_patterns(price)
            # 1. BeautifulSoup structural inspection if HTML
            if "<" in text and ">" in text:
                try:
                    soup = BeautifulSoup(text, "html.parser")
                    for el in soup.find_all(["tr", "div", "section", "p", "article"]):
                        el_text = el.get_text(separator=" ", strip=True)
                        if any(re.search(pat, el_text, re.IGNORECASE) for pat in price_patterns):
                            context_str = el_text
                            parent = el.parent
                            if parent:
                                context_str += " " + parent.get_text(separator=" ", strip=True)[:300]
                            has_nse = bool(re.search(r"\bNSE\b", context_str, re.IGNORECASE))
                            has_bse = bool(re.search(r"\bBSE\b", context_str, re.IGNORECASE))
                            if has_nse and not has_bse:
                                exchange = "NSE"
                                break
                            elif has_bse and not has_nse:
                                exchange = "BSE"
                                break
                except Exception:
                    pass

            # 2. Regex matching around price string in raw text if not yet resolved
            if exchange == "UNKNOWN":
                for pat in price_patterns:
                    m_nse = re.search(
                        r"(?:\bNSE\b[^0-9\n]{0,50}" + pat + r"|" + pat + r"[^0-9\n]{0,50}\bNSE\b)",
                        text,
                        re.IGNORECASE,
                    )
                    m_bse = re.search(
                        r"(?:\bBSE\b[^0-9\n]{0,50}" + pat + r"|" + pat + r"[^0-9\n]{0,50}\bBSE\b)",
                        text,
                        re.IGNORECASE,
                    )
                    if m_nse and not m_bse:
                        exchange = "NSE"
                        break
                    elif m_bse and not m_nse:
                        exchange = "BSE"
                        break

            # 3. Same-sentence fallback when intermediate prices (e.g. Close) sit between Open and NSE/BSE
            if exchange == "UNKNOWN":
                exchange = _match_sentence_exchange_around_price(text, price_patterns)

    if price is not None:
        price_patterns = _build_price_patterns(price)
        # Determine quantity: listing_price vs open
        for pat in price_patterns:
            m_lp = re.search(
                r"(?<![\w-])(?:listing\s+price|listed\s+at|listed\s+on\s+(?:nse|bse)\s+at|debuted\s+at)(?:\s*:\s*|\s+|(?=[₹>]|&#8377;))(?:>=|>)?\s*(?:₹|&#8377;|Rs\.?|INR)?\s*" + pat,
                text,
                re.IGNORECASE,
            )
            if m_lp:
                quantity = "listing_price"
                break
            m_op = re.search(
                r"(?<![\w-])(?:opened(?:\s+on\s+(?:nse|bse))?\s+at|opening\s+price(?:\s+of)?|first\s+traded(?:\s+price)?|open(?:\s+price)?)(?:\s*:\s*|\s+|(?=[₹>]|&#8377;))(?:>=|>)?\s*(?:₹|&#8377;|Rs\.?|INR)?\s*" + pat,
                text,
                re.IGNORECASE,
            )
            if m_op:
                quantity = "open"
                break

    resolved_pub = publisher
    if not resolved_pub or resolved_pub == "Unknown":
        if "chittorgarh.com" in url:
            resolved_pub = "Chittorgarh"
        elif "groww.in" in url:
            resolved_pub = "Groww"
        elif "finance.yahoo.com" in url:
            resolved_pub = "Yahoo Finance"

    return {
        "publisher": resolved_pub,
        "exchange": exchange,
        "quantity": quantity,
        "bar_date": target_date.isoformat(),
        "value": float(price) if price is not None else None,
    }



def write_immutable(dir: Path | str, stem: str, ext: str, data: bytes) -> Path:
    """Write data exclusively to `{stem}.{sha256[:16]}{ext}` without overwriting existing files."""
    target_dir = Path(dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    norm_ext = f".{ext.lstrip('.')}" if ext else ""
    full_hash = hashlib.sha256(data).hexdigest()
    path = target_dir / f"{stem}.{full_hash[:16]}{norm_ext}"
    try:
        with path.open("xb") as fh:
            fh.write(data)
    except FileExistsError:
        existing_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        if existing_hash != full_hash:
            raise ActualsEvidenceError(
                f"Hash collision on immutable evidence path {path}: existing bytes differ from new payload."
            )
    return path


def _read_json_dict(path: Path) -> Optional[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _is_manifest_dict(data: Any) -> bool:
    if not isinstance(data, dict):
        return False
    if any(
        key in data
        for key in (
            "verification_status",
            "sources",
            "snapshot_sha256",
            "snapshot_path",
            "snapshot_file",
            "official_opening_price",
            "source_role",
            "parsed_listing_price",
        )
    ):
        return True
    return "company" in data and "listing_date" in data


def latest_manifest(dir: Path | str, stem: str) -> Optional[dict]:
    """Resolve the newest immutable manifest revision for stem, with read-only legacy fallback."""
    target_dir = Path(dir)
    if not target_dir.is_dir():
        return None

    entries = [p for p in target_dir.iterdir() if p.is_file() and p.suffix == ".json"]

    # 1. Exact revisioned: {stem}.manifest.<ts>.json
    exact_rev_re = re.compile(rf"^{re.escape(stem)}\.manifest\.(.+)\.json$")
    exact_revs: list[tuple[str, Path, dict]] = []
    for p in entries:
        m = exact_rev_re.match(p.name)
        if m:
            data = _read_json_dict(p)
            if data is not None:
                exact_revs.append((m.group(1), p, data))
    if exact_revs:
        exact_revs.sort(key=lambda item: (item[0], item[1].name), reverse=True)
        _, best_path, best_data = exact_revs[0]
        result = dict(best_data)
        result["legacy"] = False
        result["_manifest_path"] = str(best_path)
        return result

    # 2. Exact legacy: {stem}.manifest.json or {stem}.json
    for legacy_name in (f"{stem}.manifest.json", f"{stem}.json"):
        legacy_path = target_dir / legacy_name
        if legacy_path.is_file():
            data = _read_json_dict(legacy_path)
            if data is not None:
                result = dict(data)
                result["legacy"] = True
                result["_manifest_path"] = str(legacy_path)
                return result

    # 3. Suffixed revisioned: {stem}_*.manifest.<ts>.json (respecting '_' stem boundary)
    suffixed_rev_re = re.compile(rf"^{re.escape(stem)}_[^/\\]+\.manifest\.(.+)\.json$")
    suffixed_revs: list[tuple[str, Path, dict]] = []
    for p in entries:
        m = suffixed_rev_re.match(p.name)
        if m:
            data = _read_json_dict(p)
            if data is not None:
                suffixed_revs.append((m.group(1), p, data))
    if suffixed_revs:
        primaries = [
            item for item in suffixed_revs if item[2].get("source_role") != "tier2b_independent_second_source"
        ]
        pool = primaries if primaries else suffixed_revs
        pool.sort(key=lambda item: (item[0], item[1].name), reverse=True)
        _, best_path, best_data = pool[0]
        result = dict(best_data)
        result["legacy"] = False
        result["_manifest_path"] = str(best_path)
        return result

    # 4. Suffixed legacy: {stem}_*.json (excluding *.manifest*.json, raw .{16hex}.json blobs,
    #    and tier2b_independent_second_source; preferring verification_status + snapshot_sha256)
    raw_hashed_re = re.compile(r"\.[0-9a-f]{16}$")
    suffixed_prefix = f"{stem}_"
    suffixed_legacy: list[tuple[tuple[bool, bool, bool, str], Path, dict]] = []
    for p in entries:
        if not p.name.startswith(suffixed_prefix):
            continue
        if ".manifest." in p.name or p.name.endswith(".manifest.json"):
            continue
        if raw_hashed_re.search(p.stem):
            continue
        data = _read_json_dict(p)
        if not _is_manifest_dict(data):
            continue
        if data.get("source_role") == "tier2b_independent_second_source":
            continue
        rank = (
            bool(data.get("verification_status") and data.get("snapshot_sha256")),
            bool(data.get("verification_status")),
            bool(data.get("official_opening_price")),
            p.name,
        )
        suffixed_legacy.append((rank, p, data))
    if suffixed_legacy:
        suffixed_legacy.sort(key=lambda item: item[0], reverse=True)
        _, best_path, best_data = suffixed_legacy[0]
        result = dict(best_data)
        result["legacy"] = True
        result["_manifest_path"] = str(best_path)
        return result

    return None


def write_manifest_revision(dir: Path | str, stem: str, manifest: dict) -> Path:
    """Write a new immutable timestamped manifest revision that supersedes any prior revision."""
    target_dir = Path(dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    prev = latest_manifest(target_dir, stem)

    payload = {k: v for k, v in manifest.items() if k not in ("_manifest_path", "legacy")}
    snap_file = payload.get("snapshot_file")
    if snap_file is None:
        if payload.get("snapshot_path"):
            snap_file = Path(str(payload["snapshot_path"])).name
        else:
            for src in payload.get("sources") or []:
                if isinstance(src, dict) and (src.get("file") or src.get("snapshot_path")):
                    snap_file = Path(str(src.get("file") or src.get("snapshot_path"))).name
                    break
    snap_sha = payload.get("snapshot_sha256")
    if snap_sha is None:
        if payload.get("content_sha256"):
            snap_sha = payload["content_sha256"]
        else:
            for src in payload.get("sources") or []:
                if isinstance(src, dict) and src.get("sha256"):
                    snap_sha = src["sha256"]
                    break

    payload["snapshot_file"] = snap_file
    payload["snapshot_sha256"] = snap_sha
    payload["supersedes"] = Path(prev["_manifest_path"]).name if prev and prev.get("_manifest_path") else None

    ts_dt = datetime.now(timezone.utc)
    while True:
        payload["written_at"] = ts_dt.isoformat()
        ts_str = ts_dt.strftime("%Y%m%dT%H%M%S%fZ")
        manifest_path = target_dir / f"{stem}.manifest.{ts_str}.json"
        raw_bytes = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        try:
            with manifest_path.open("xb") as fh:
                fh.write(raw_bytes)
            return manifest_path
        except FileExistsError:
            ts_dt += timedelta(microseconds=1)


def persist_pending_actuals_evidence(
    *,
    company: str,
    listing_date: date,
    status: str,
    reason: str,
    sources: list[dict[str, Any]],
    pending_dir: Optional[Path] = None,
) -> dict[str, Any]:
    """Persist content-addressed pages and revisioned manifests for pending/diverging actuals (D-104).

    When Tier 2 or arbitration terminates in PENDING_REVIEW, SKIPPED_ARBITRATION_*, or SKIPPED_NO_MATCH
    after at least one source page was fetched:
    1. Saves every fetched raw page exclusively via `write_immutable` as
       `<listing_date>_<slug>_<publisher>.<sha256[:16]><ext>`.
    2. Writes a new immutable timestamped manifest revision via `write_manifest_revision`
       (`<listing_date>_<slug>.manifest.<UTCts>.json`) recording publisher, exchange, quantity,
       bar_date, value, url, accessed_at, sha256, and `supersedes`.
    3. Idempotent: repeat run with identical source SHA-256 list and status writes nothing new;
       changed bytes write new hashed files and a new superseding manifest revision without overwriting.
    4. No outcome is written to prediction_log.csv.
    """
    target_dir = pending_dir or (ROOT_DIR / "data" / "evidence" / "actuals" / "pending")
    target_dir.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", company.lower()).strip("-")
    date_str = listing_date.isoformat()
    stem = f"{date_str}_{slug}"

    saved_manifest_sources = []

    for s in sources:
        raw_b = s.get("raw_bytes")
        if raw_b is None:
            content = s.get("content")
            if content is not None:
                raw_b = content.encode("utf-8") if isinstance(content, str) else content

        pub = s.get("publisher", "unknown")
        pub_slug = re.sub(r"[^a-z0-9]+", "-", pub.lower()).strip("-")
        exch = s.get("exchange", "UNKNOWN")
        qty = s.get("quantity", "open")
        bar_d = s.get("bar_date", date_str)
        val = s.get("value")
        url = s.get("url") or s.get("source_url") or ""
        accessed = s.get("accessed_at") or datetime.now(timezone.utc).isoformat()

        file_rel = None
        sha_hex = None

        if raw_b is not None and len(raw_b) > 0:
            sha_hex = hashlib.sha256(raw_b).hexdigest()
            if raw_b.strip().startswith(b"{") or raw_b.strip().startswith(b"["):
                ext = ".json"
            elif b"<html" in raw_b.lower() or b"<!doctype html" in raw_b.lower():
                ext = ".html"
            elif "yahoo" in pub.lower():
                ext = ".json"
            else:
                ext = ".html"

            file_path = write_immutable(target_dir, f"{stem}_{pub_slug}", ext, raw_b)
            try:
                file_rel = str(file_path.relative_to(ROOT_DIR)).replace("\\", "/")
            except ValueError:
                file_rel = str(file_path).replace("\\", "/")

        manifest_entry = {
            "publisher": pub,
            "exchange": exch,
            "quantity": qty,
            "bar_date": bar_d,
            "value": float(val) if val is not None else None,
            "url": url,
            "accessed_at": accessed,
            "sha256": sha_hex,
            "file": file_rel,
        }
        saved_manifest_sources.append(manifest_entry)

    manifest_data = {
        "company": company,
        "listing_date": date_str,
        "status": status,
        "reason": reason,
        "sources": saved_manifest_sources,
    }

    existing_manifest = latest_manifest(target_dir, stem)
    if existing_manifest is not None:
        exist_sources = existing_manifest.get("sources", [])
        exist_shas = [x.get("sha256") for x in exist_sources]
        new_shas = [x.get("sha256") for x in saved_manifest_sources]
        if exist_shas == new_shas and existing_manifest.get("status") == status:
            clean_existing = {
                k: v for k, v in existing_manifest.items() if k not in ("_manifest_path", "legacy")
            }
            return {
                "manifest_path": existing_manifest["_manifest_path"],
                "manifest": clean_existing,
                "sources_count": len(saved_manifest_sources),
            }

    manifest_path = write_manifest_revision(target_dir, stem, manifest_data)
    written_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    return {
        "manifest_path": str(manifest_path),
        "manifest": written_manifest,
        "sources_count": len(saved_manifest_sources),
    }


def _verify_page(
    page_text: str,
    company_quote: str,
    price_quote: str,
    listing_price: Decimal,
    listing_date: date,
    raw_content: str | None = None,
) -> None:
    compact_page = " ".join(page_text.split()).casefold()
    compact_company = " ".join(company_quote.split()).casefold()
    compact_price_quote = " ".join(price_quote.split()).casefold()

    if not compact_company or compact_company not in compact_page:
        raise ActualsEvidenceError("Company quote was not found in the fetched exchange page.")
    if not any(v.casefold() in compact_page for v in _date_variants(listing_date)):
        raise ActualsEvidenceError("The listing date was not found in the fetched exchange page.")

    content_to_check = raw_content or page_text
    table_open = _extract_table_open(content_to_check, listing_date)
    json_open = _extract_json_open(content_to_check) if table_open is None else None
    if table_open is not None:
        if table_open != listing_price:
            raise ActualsEvidenceError(
                f"Historical table row for {listing_date} has Open {table_open}, does not match expected {listing_price}."
            )
        if not compact_price_quote or compact_price_quote not in compact_page:
            raise ActualsEvidenceError("Opening-price quote was not found in the fetched exchange page.")
        if listing_price not in _decimal_price_tokens(price_quote):
            raise ActualsEvidenceError("The supplied opening price does not appear as a number in the price quote.")
    elif json_open is not None:
        if json_open != listing_price:
            raise ActualsEvidenceError(
                f"JSON payload has open {json_open}, does not match expected {listing_price}."
            )
        if not OPENING_PRICE_LABEL.search(compact_price_quote):
            raise ActualsEvidenceError(
                "Price quote must identify an opening/listing price (for example, 'Open Price' or 'Listing Price')."
            )
        if listing_price not in _decimal_price_tokens(price_quote):
            raise ActualsEvidenceError("The supplied opening price does not appear as a number in the price quote.")
        if listing_price not in _decimal_price_tokens(compact_page):
            raise ActualsEvidenceError("The supplied opening price was not found in the exchange page.")
    else:
        if not compact_price_quote or compact_price_quote not in compact_page:
            raise ActualsEvidenceError("Opening-price quote was not found in the fetched exchange page.")
        if not OPENING_PRICE_LABEL.search(compact_price_quote):
            raise ActualsEvidenceError(
                "Price quote must identify an opening/listing price (for example, 'Open Price' or 'Listing Price')."
            )
        if listing_price not in _decimal_price_tokens(price_quote):
            raise ActualsEvidenceError("The supplied opening price does not appear as a number in the price quote.")
        if listing_price not in _decimal_price_tokens(compact_page):
            raise ActualsEvidenceError("The supplied opening price was not found in the exchange page.")


def _pending_row(log_path: Path, company: str) -> tuple[pd.Series, Decimal]:
    if not log_path.is_file():
        raise ActualsEvidenceError(f"Prediction log does not exist: {log_path}")
    frame = pd.read_csv(log_path, dtype=str, keep_default_na=False)
    matches = frame[(frame["company"].str.casefold() == company.strip().casefold()) & (frame["status"] == "FORWARD")]
    if len(matches) != 1:
        raise ActualsEvidenceError(f"Expected exactly one active FORWARD row for '{company}', found {len(matches)}.")
    row = matches.iloc[0]
    if row["actual_gain_pct"].strip():
        raise ActualsEvidenceError(f"'{company}' already has an actual outcome recorded; no overwrite was made.")
    try:
        listing_date = datetime.strptime(row["listing_date"][:10], "%Y-%m-%d").date()
        features: dict[str, Any] = json.loads(row["features_snapshot_json"])
        issue_price = Decimal(str(features["issue_price"]))
    except (ValueError, KeyError, TypeError, json.JSONDecodeError, InvalidOperation) as exc:
        raise ActualsEvidenceError("Prediction row is missing a valid listing date or pre-listing issue price.") from exc
    if listing_date > datetime.now(IST).date():
        raise ActualsEvidenceError(f"'{company}' is scheduled to list on {listing_date}; actuals cannot be recorded yet.")
    if not issue_price.is_finite() or issue_price <= 0:
        raise ActualsEvidenceError("Prediction row has an invalid issue price.")
    return row, issue_price


def record_actual_from_exchange(
    *,
    company: str,
    source_url: str,
    listing_price: float,
    page_date: str,
    company_quote: str,
    price_quote: str,
    log_path: str | Path,
    evidence_file: str | Path | None = None,
) -> dict[str, Any]:
    """Fetch official exchange evidence, verify it, save it, and record the actual outcome."""
    if not is_official_exchange_url(source_url):
        raise ActualsEvidenceError("Source URL must be an HTTPS NSE or BSE URL.")
    row, issue_price = _pending_row(Path(log_path), company)
    listing_date = datetime.strptime(row["listing_date"][:10], "%Y-%m-%d").date()
    try:
        parsed_page_date = datetime.strptime(page_date, "%Y-%m-%d").date()
        price = Decimal(str(listing_price))
    except (ValueError, InvalidOperation) as exc:
        raise ActualsEvidenceError("Page date must be YYYY-MM-DD and opening price must be numeric.") from exc
    if parsed_page_date != listing_date:
        raise ActualsEvidenceError(f"Page date must match this IPO's listing date ({listing_date}).")
    if not price.is_finite() or price <= 0:
        raise ActualsEvidenceError("Opening price must be greater than zero.")

    if evidence_file is not None:
        ev_path = Path(evidence_file).resolve()
        if not ev_path.is_file():
            raise ActualsEvidenceError(f"Evidence file does not exist: {evidence_file}")
        if ev_path.stat().st_size == 0:
            raise ActualsEvidenceError("Evidence file is empty.")
        if ev_path.stat().st_size > MAX_RESPONSE_BYTES:
            raise ActualsEvidenceError("Evidence file exceeds the 12 MiB evidence limit.")
        raw_body = ev_path.read_bytes()
        final_url = source_url
        ext = ev_path.suffix.lower()
        if ext in (".html", ".htm"):
            content_type = "text/html"
        elif ext == ".xhtml":
            content_type = "application/xhtml+xml"
        elif ext == ".json":
            content_type = "application/json"
        elif ext == ".txt":
            content_type = "text/plain"
        else:
            content_type = "text/html"
    else:
        final_url, raw_body, content_type = _fetch_exchange_page(source_url)
    encoding = "utf-8"
    page = raw_body.decode(encoding, errors="replace")
    visible_text = extract_clean_text_from_html(page) if "html" in content_type or "xhtml" in content_type else page
    _verify_page(visible_text, company_quote, price_quote, price, listing_date, raw_content=page)

    content_hash = hashlib.sha256(raw_body).hexdigest()
    evidence_dir = ROOT_DIR / "data" / "evidence" / "actuals"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", company.lower()).strip("-")
    stem = f"{listing_date.isoformat()}_{slug}_tier1"
    if evidence_file is not None:
        ev_resolved = Path(evidence_file).resolve()
        if ev_resolved.parent == evidence_dir.resolve() and re.match(
            rf"^{re.escape(listing_date.isoformat())}_{re.escape(slug)}(?:_[^.]+)?\.[0-9a-f]{{16}}$",
            ev_resolved.stem,
        ):
            stem = re.sub(r"\.[0-9a-f]{16}$", "", ev_resolved.stem)
    extension = "html" if "html" in content_type or "xhtml" in content_type else ("json" if "json" in content_type else "txt")
    snapshot_path = write_immutable(evidence_dir, stem, extension, raw_body)

    gain_pct = ((price - issue_price) / issue_price * Decimal("100")).quantize(Decimal("0.01"))
    manifest = {
        "company": company,
        "listing_date": listing_date.isoformat(),
        "page_date": parsed_page_date.isoformat(),
        "accessed_at": get_write_timestamp(),
        "source_url": source_url,
        "final_url": final_url,
        "source_host": urlsplit(final_url).hostname,
        "exchange_used": "NSE" if "nseindia.com" in source_url else ("BSE" if "bseindia.com" in source_url else "UNKNOWN"),
        "exchange": "NSE" if "nseindia.com" in source_url else ("BSE" if "bseindia.com" in source_url else "UNKNOWN"),
        "quantity": "open",
        "source_publisher": "NSE" if "nseindia.com" in source_url else ("BSE" if "bseindia.com" in source_url else "UNKNOWN"),
        "source_values": [
            {
                "publisher": "NSE" if "nseindia.com" in source_url else ("BSE" if "bseindia.com" in source_url else "UNKNOWN"),
                "exchange": "NSE" if "nseindia.com" in source_url else ("BSE" if "bseindia.com" in source_url else "UNKNOWN"),
                "quantity": "open",
                "bar_date": listing_date.isoformat(),
                "value": float(price),
            }
        ],
        "content_type": content_type,
        "snapshot_file": snapshot_path.name,
        "snapshot_path": snapshot_path.relative_to(ROOT_DIR).as_posix(),
        "snapshot_sha256": content_hash,
        "company_quote": company_quote,
        "opening_price_quote": price_quote,
        "issue_price_in_prediction": float(issue_price),
        "official_opening_price": float(price),
        "computed_listing_gain_pct": float(gain_pct),
        "verification_status": "VERIFIED_IN_SNAPSHOT",
    }
    manifest_path = write_manifest_revision(evidence_dir, stem, manifest)
    manifest_written = json.loads(manifest_path.read_text(encoding="utf-8"))

    ok, message = update_actual_outcome(
        company=company,
        listing_date=listing_date.isoformat(),
        actual_listing_price=float(price),
        issue_price=float(issue_price),
        source_url=final_url,
        source_snapshot_path=snapshot_path.relative_to(ROOT_DIR).as_posix(),
        log_path=log_path,
    )
    if not ok:
        raise ActualsEvidenceError(f"Evidence saved, but prediction log was not changed: {message}")
    return {**manifest_written, "update_message": message}

def record_actual_from_evidence_file(
    *,
    company: str,
    source_url: str,
    evidence_file: str | Path,
    listing_price: float,
    page_date: str,
    company_quote: str,
    price_quote: str,
    log_path: str | Path,
) -> dict[str, Any]:
    """Record an actual outcome from a locally saved official exchange page."""
    return record_actual_from_exchange(
        company=company,
        source_url=source_url,
        listing_price=listing_price,
        page_date=page_date,
        company_quote=company_quote,
        price_quote=price_quote,
        log_path=log_path,
        evidence_file=evidence_file,
    )


def _resolve_ist_now(current_dt: Optional[datetime] = None) -> datetime:
    """Resolve current_dt (or system clock) as an IST-aware datetime."""
    now = current_dt if current_dt is not None else datetime.now(IST)
    if now.tzinfo is None:
        return now.replace(tzinfo=IST)
    return now.astimezone(IST)


def is_listing_ready_for_actuals(listing_date: date, current_dt: Optional[datetime] = None) -> tuple[bool, str]:
    """Determine if an IPO's listing day has passed or market hours have closed (D-069, D-096).

    Rule:
    - listing_date < today (IST): True, market closed on prior day.
    - listing_date == today (IST) and IST time >= TIER2B_SAME_DAY_CUTOFF_IST (16:00): True, market closed for the day.
    - listing_date == today (IST) and IST time < TIER2B_SAME_DAY_CUTOFF_IST (16:00): False, market session in progress.
    - listing_date > today (IST): False, unlisted future date.
    """
    now = _resolve_ist_now(current_dt)
    today = now.date()

    if listing_date < today:
        return True, "Listing date has passed."
    elif listing_date == today:
        if now.time() >= TIER2B_SAME_DAY_CUTOFF_IST:
            return True, "Listing date reached and post-market hours (after 16:00 IST)."
        return False, f"Listing date {listing_date} is today, but market session is in progress (current IST: {now.strftime('%H:%M')}, required >= 16:00)."
    else:
        return False, f"Scheduled listing date {listing_date} is in the future."


def resolve_company_symbols_and_urls(company: str, features: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Dynamically resolve NSE symbol, BSE code, and evidence URLs from features or Chittorgarh."""
    result: dict[str, Any] = {
        "company": company,
        "nse_symbol": None,
        "bse_code": None,
        "overview_url": None,
        "quote_url": None,
    }
    feats = features or {}
    if feats.get("nse_symbol"):
        result["nse_symbol"] = str(feats["nse_symbol"]).strip()
    if feats.get("bse_code"):
        result["bse_code"] = str(feats["bse_code"]).strip()
    if feats.get("symbol") and not result["nse_symbol"]:
        result["nse_symbol"] = str(feats["symbol"]).strip()
    if feats.get("overview_url"):
        result["overview_url"] = str(feats["overview_url"]).strip()
    if feats.get("quote_url"):
        result["quote_url"] = str(feats["quote_url"]).strip()

    source_urls = feats.get("source_urls", []) if isinstance(feats.get("source_urls"), list) else []
    for u in source_urls:
        if "chittorgarh.com/ipo/" in str(u) and not result["overview_url"]:
            result["overview_url"] = str(u)
            break


    if result["overview_url"]:
        try:
            r = guarded_get(
                result["overview_url"],
                headers=DEFAULT_HEADERS,
                timeout=12,
                allowed_hosts=ALLOWED_COLLECTOR_HOSTS,
                getter=requests.get,
            )
            if r.status_code == 200:
                text = r.text
                m_ticker = re.search(r'"tickerSymbol":\s*"([^"]+)"', text)
                if m_ticker:
                    val = m_ticker.group(1)
                    m_n = re.search(r"NSE:\s*([A-Za-z0-9_-]+)", val)
                    m_b = re.search(r"BSE:\s*([0-9]+)", val)
                    if m_n:
                        result["nse_symbol"] = m_n.group(1).strip()
                    if m_b:
                        result["bse_code"] = m_b.group(1).strip()
                if not result["nse_symbol"]:
                    m_n = re.search(r'<span class="sc-sym">([A-Za-z0-9_-]+)</span>\s*<span class="sc-ex">NSE</span>', text)
                    if m_n:
                        result["nse_symbol"] = m_n.group(1).strip()
                if not result["bse_code"]:
                    m_b = re.search(r'<span class="sc-sym">([0-9]{6})</span>\s*<span class="sc-ex">BSE</span>', text)
                    if m_b:
                        result["bse_code"] = m_b.group(1).strip()
                if not result["nse_symbol"]:
                    m_n = re.search(r"NSE\s+Symbol\s*</td>\s*<td[^>]*>([A-Za-z0-9_-]+)</td>", text, re.IGNORECASE)
                    if m_n:
                        result["nse_symbol"] = m_n.group(1).strip()
                if not result["bse_code"]:
                    m_b = re.search(r"BSE\s+Scrip\s+Code\s*</td>\s*<td[^>]*>([0-9]+)</td>", text, re.IGNORECASE)
                    if m_b:
                        result["bse_code"] = m_b.group(1).strip()
                # D-099: Fallback regexes for Next.js JSON embeddings and modern issue pages
                if not result["nse_symbol"]:
                    m_n = re.search(r'\\*"(?:nse_symbol|il_nse_script_symbol)\\*":\s*\\*"([A-Za-z0-9_-]+)\\*"', text, re.IGNORECASE)
                    if m_n and m_n.group(1).strip():
                        result["nse_symbol"] = m_n.group(1).strip()
                if not result["bse_code"]:
                    m_b = re.search(r'\\*"(?:bse_scripcode|il_bse_script_code|bse_code)\\*":\s*\\*"?([0-9]{5,6})\\*"', text, re.IGNORECASE)
                    if m_b and m_b.group(1).strip():
                        result["bse_code"] = m_b.group(1).strip()
                m_q = re.search(r'href="([^"]*/stockpricequote/[^"]+)"', text)
                if m_q:
                    q_val = m_q.group(1)
                    if not q_val.startswith("http"):
                        q_val = "https://www.chittorgarh.com" + q_val
                    result["quote_url"] = q_val
        except NetworkGuardError as exc:
            logger.warning("Symbol resolution fetch blocked for %s: %s", company, exc)
            result["error"] = str(exc)
        except Exception:
            pass

    return result


def fetch_yfinance_first_session_open(
    symbol: str,
    target_date: date,
    mock_history: Optional[pd.DataFrame] = None,
) -> tuple[Optional[float], Optional[str], Optional[bytes]]:
    """Fetch first-session open price for symbol from yfinance."""
    if mock_history is not None:
        hist = mock_history
    else:
        try:
            import yfinance as yf
            ticker = yf.Ticker(symbol)
            hist = ticker.history(period="max")
        except Exception as exc:
            return None, f"yfinance fetch error: {exc}", None

    if hist.empty:
        return None, f"yfinance returned empty price history for {symbol}", None

    hist_sorted = hist.sort_index(ascending=True)
    raw_bytes = hist_sorted.to_json(orient="index", date_format="iso").encode("utf-8")

    matched_open: Optional[float] = None
    first_bar_date: Optional[date] = None

    for idx, row in hist_sorted.iterrows():
        try:
            if hasattr(idx, "tz_convert"):
                ts_ist = idx.tz_convert("Asia/Kolkata")
            elif hasattr(idx, "tz_localize"):
                ts_ist = idx.tz_localize("UTC").tz_convert("Asia/Kolkata")
            else:
                ts_obj = pd.to_datetime(idx)
                if ts_obj.tzinfo is None:
                    ts_ist = ts_obj.tz_localize("UTC").tz_convert("Asia/Kolkata")
                else:
                    ts_ist = ts_obj.tz_convert("Asia/Kolkata")
            bar_date = ts_ist.date()
        except Exception:
            idx_str = str(idx)[:10]
            try:
                bar_date = date.fromisoformat(idx_str)
            except Exception:
                bar_date = None

        if first_bar_date is None and bar_date is not None:
            first_bar_date = bar_date

        if bar_date == target_date:
            matched_open = float(row["Open"])
            break

    if matched_open is None:
        first_date_str = first_bar_date.isoformat() if first_bar_date else "unknown"
        return (
            None,
            f"LISTING_DAY_BAR_MISSING: first bar is {first_date_str}, listing date {target_date.isoformat()}",
            raw_bytes,
        )

    return matched_open, None, raw_bytes


def fetch_second_source_open(
    overview_url: Optional[str],
    quote_url: Optional[str],
    target_date: date,
    mock_text: Optional[str] = None,
    preferred_exchange: Optional[str] = None,
    nse_symbol: Optional[str] = None,
    bse_code: Optional[str] = None,
) -> tuple[Optional[float], Optional[str], Optional[str], Optional[bytes]]:
    """Fetch independent second source listing/opening price from Chittorgarh overview or quote page."""
    if mock_text is not None:
        body = mock_text
        url_used = overview_url or "https://www.chittorgarh.com/mock-overview"
        raw_bytes = mock_text.encode("utf-8")
    else:
        if not overview_url:
            return None, None, "No overview URL available for second source", None
        try:
            r = guarded_get(
                overview_url,
                headers=DEFAULT_HEADERS,
                timeout=15,
                allowed_hosts=ALLOWED_COLLECTOR_HOSTS,
                getter=requests.get,
            )
            if r.status_code != 200:
                return None, None, f"Chittorgarh overview returned HTTP {r.status_code}", None
            body = r.text
            url_used = overview_url
            raw_bytes = r.content
        except NetworkGuardError as exc:
            logger.warning("Second source overview fetch blocked (%s): %s", overview_url, exc)
            return None, None, f"Second source request blocked: {exc}", None
        except Exception as exc:
            return None, None, f"Second source request failed: {exc}", None

    # 1. Check for exchange column table (e.g. Price Details | BSE | NSE) (D-112)
    exch_prices = _extract_exchange_column_table_open(body)
    if exch_prices:
        target_exch = (
            preferred_exchange.upper()
            if preferred_exchange
            else ("NSE" if (nse_symbol and str(nse_symbol).strip()) or (not bse_code and not nse_symbol) else "BSE")
        )
        if target_exch in exch_prices:
            return exch_prices[target_exch], url_used, None, raw_bytes
        elif len(exch_prices) == 1:
            return next(iter(exch_prices.values())), url_used, None, raw_bytes

    m_open = re.search(r"<tr><td>Open</td><td>(?:₹|&#8377;|Rs\.?|INR)?(?:<!-- -->)?\s*([0-9][0-9,]*(?:\.[0-9]+)?)(?![\d.]|,\d)", body, re.IGNORECASE)
    if m_open:
        parsed_open = _parse_strict_price(m_open.group(1))
        if parsed_open is not None:
            return float(parsed_open), url_used, None, raw_bytes

    m_badge = re.search(r"<span>O\s*<b[^>]*>(?:₹|&#8377;|Rs\.?|INR)?\s*([0-9][0-9,]*(?:\.[0-9]+)?)(?![\d.]|,\d)</b></span>", body, re.IGNORECASE)
    if m_badge:
        parsed_badge = _parse_strict_price(m_badge.group(1))
        if parsed_badge is not None:
            return float(parsed_badge), url_used, None, raw_bytes

    table_open = _extract_table_open(body, target_date)
    if table_open is not None:
        return float(table_open), url_used, None, raw_bytes

    if quote_url and quote_url != overview_url:
        try:
            rq = guarded_get(
                quote_url,
                headers=DEFAULT_HEADERS,
                timeout=12,
                allowed_hosts=ALLOWED_COLLECTOR_HOSTS,
                getter=requests.get,
            )
            if rq.status_code == 200:
                q_text = rq.text
                q_exch_prices = _extract_exchange_column_table_open(q_text)
                if q_exch_prices:
                    target_exch = (
                        preferred_exchange.upper()
                        if preferred_exchange
                        else ("NSE" if (nse_symbol and str(nse_symbol).strip()) or (not bse_code and not nse_symbol) else "BSE")
                    )
                    if target_exch in q_exch_prices:
                        return q_exch_prices[target_exch], quote_url, None, rq.content
                    elif len(q_exch_prices) == 1:
                        return next(iter(q_exch_prices.values())), quote_url, None, rq.content
                m_b = re.search(r"<span>O\s*<b[^>]*>(?:₹|&#8377;|Rs\.?|INR)?\s*([0-9][0-9,]*(?:\.[0-9]+)?)(?![\d.]|,\d)</b></span>", q_text, re.IGNORECASE)
                if m_b:
                    parsed_b = _parse_strict_price(m_b.group(1))
                    if parsed_b is not None:
                        return float(parsed_b), quote_url, None, rq.content
                m_o = re.search(r"<tr><td>Open</td><td>(?:₹|&#8377;|Rs\.?|INR)?(?:<!-- -->)?\s*([0-9][0-9,]*(?:\.[0-9]+)?)(?![\d.]|,\d)", q_text, re.IGNORECASE)
                if m_o:
                    parsed_o = _parse_strict_price(m_o.group(1))
                    if parsed_o is not None:
                        return float(parsed_o), quote_url, None, rq.content
        except NetworkGuardError as exc:
            logger.warning("Second source quote fetch blocked (%s): %s", quote_url, exc)
            return None, None, f"Second source quote request blocked: {exc}", raw_bytes
        except Exception:
            pass

    return None, None, "Could not extract listing opening price from second source", raw_bytes


def record_actual_from_tier2(
    *,
    company: str,
    listing_date: date,
    issue_price: Decimal,
    nse_symbol: Optional[str],
    bse_code: Optional[str],
    overview_url: Optional[str],
    quote_url: Optional[str],
    log_path: Path,
    mock_yfinance_history: Optional[pd.DataFrame] = None,
    mock_second_source_text: Optional[str] = None,
) -> dict[str, Any]:
    """Execute Tier 2 (yfinance + independent second-source verification <= 1.0%)."""
    ticker_sym = f"{nse_symbol}.NS" if nse_symbol else f"{bse_code}.BO"
    yf_url = f"https://finance.yahoo.com/quote/{ticker_sym}"

    yf_open, yf_err, yf_raw = fetch_yfinance_first_session_open(
        ticker_sym, listing_date, mock_history=mock_yfinance_history
    )
    if yf_err or yf_open is None or yf_raw is None:
        st = "SKIPPED_NO_MATCH" if yf_err and "LISTING_DAY_BAR_MISSING" in yf_err else "SKIPPED_FETCH_FAILED"
        out_yf_fail: dict[str, Any] = {
            "status": st,
            "reason": f"Tier 2 primary source ({ticker_sym}) failed: {yf_err or 'unknown error'}",
        }
        if yf_raw is not None:
            exch_yf = "NSE" if ticker_sym.upper().endswith(".NS") else ("BSE" if ticker_sym.upper().endswith(".BO") else "UNKNOWN")
            out_yf_fail["fetched_sources"] = [{
                "publisher": "Yahoo Finance",
                "exchange": exch_yf,
                "quantity": "open",
                "bar_date": listing_date.isoformat(),
                "value": None,
                "url": yf_url,
                "source_url": yf_url,
                "raw_bytes": yf_raw,
            }]
        return out_yf_fail

    yf_source_val = make_yfinance_source_value(ticker_sym, listing_date, yf_open)
    yf_source_val["url"] = yf_url
    yf_source_val["raw_bytes"] = yf_raw

    preferred_exchange = "NSE" if (nse_symbol and str(nse_symbol).strip()) else "BSE"
    sec_open, sec_url, sec_err, sec_raw = fetch_second_source_open(
        overview_url,
        quote_url,
        listing_date,
        mock_text=mock_second_source_text,
        preferred_exchange=preferred_exchange,
        nse_symbol=nse_symbol,
        bse_code=bse_code,
    )
    if sec_err or sec_open is None or sec_url is None:
        sec_m = None
        if sec_raw:
            sec_m = parse_source_value_metadata(
                sec_raw,
                target_date=listing_date,
                publisher="Chittorgarh",
                url=overview_url or "",
                preferred_exchange=preferred_exchange,
                nse_symbol=nse_symbol,
                bse_code=bse_code,
            )
            sec_m["raw_bytes"] = sec_raw
        return {
            "status": "PENDING_REVIEW",
            "reason": f"Tier 2 second source missing or unparseable: {sec_err or 'unknown'}",
            "fetched_sources": [yf_source_val] + ([sec_m] if sec_m else []),
        }

    sec_meta = parse_source_value_metadata(
        sec_raw or "",
        target_date=listing_date,
        publisher="Chittorgarh",
        extracted_price=sec_open,
        url=sec_url or overview_url or "",
        preferred_exchange=preferred_exchange,
        nse_symbol=nse_symbol,
        bse_code=bse_code,
    )
    sec_meta["raw_bytes"] = sec_raw
    sec_meta["url"] = sec_url or overview_url or ""
    sec_meta["source_url"] = sec_url or overview_url or ""

    # Check exchange compatibility between Tier 2 sources
    yf_exch = yf_source_val.get("exchange")
    sec_exch = sec_meta.get("exchange")
    if yf_exch in ("NSE", "BSE") and sec_exch in ("NSE", "BSE") and yf_exch != sec_exch:
        return {
            "status": "PENDING_REVIEW",
            "reason": (
                f"Tier 2 exchange mismatch: yfinance quotes {yf_exch} "
                f"vs second_source quotes {sec_exch}"
            ),
            "fetched_sources": [yf_source_val, sec_meta],
        }

    denom = min(yf_open, sec_open)
    if denom <= 0:
        return {
            "status": "PENDING_REVIEW",
            "reason": f"Tier 2 non-positive price extracted: yfinance={yf_open}, second_source={sec_open}",
            "fetched_sources": [yf_source_val, sec_meta],
        }

    rel_diff_pct = abs(yf_open - sec_open) / denom * 100.0
    if rel_diff_pct > 1.0:
        return {
            "status": "PENDING_REVIEW",
            "reason": (
                f"Tier 2 sources diverge beyond 1.0% tolerance: "
                f"yfinance={yf_open} vs second_source={sec_open} (diff={rel_diff_pct:.2f}%)"
            ),
            "fetched_sources": [yf_source_val, sec_meta],
        }

    content_hash = hashlib.sha256(yf_raw).hexdigest()
    evidence_dir = ROOT_DIR / "data" / "evidence" / "actuals"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", company.lower()).strip("-")
    stem = f"{listing_date.isoformat()}_{slug}_tier2"
    snapshot_path = write_immutable(evidence_dir, stem, ".txt", yf_raw)

    gain_pct = ((Decimal(str(yf_open)) - issue_price) / issue_price * Decimal("100")).quantize(Decimal("0.01"))
    yf_source_val = make_yfinance_source_value(ticker_sym, listing_date, yf_open)
    sec_meta = parse_source_value_metadata(
        sec_raw or "",
        target_date=listing_date,
        publisher="Chittorgarh",
        extracted_price=sec_open,
        url=sec_url or overview_url,
        preferred_exchange=preferred_exchange,
        nse_symbol=nse_symbol,
        bse_code=bse_code,
    )
    manifest = {
        "company": company,
        "listing_date": listing_date.isoformat(),
        "page_date": listing_date.isoformat(),
        "accessed_at": get_write_timestamp(),
        "source_url": yf_url,
        "final_url": yf_url,
        "source_host": "finance.yahoo.com",
        "exchange_used": yf_source_val["exchange"],
        "exchange": yf_source_val["exchange"],
        "quantity": yf_source_val["quantity"],
        "source_publisher": yf_source_val["publisher"],
        "source_values": [yf_source_val, sec_meta],
        "content_type": "text/plain",
        "snapshot_file": snapshot_path.name,
        "snapshot_path": snapshot_path.relative_to(ROOT_DIR).as_posix(),
        "snapshot_sha256": content_hash,
        "outcome_source": "tier2",
        "yfinance_symbol": ticker_sym,
        "yfinance_open": yf_open,
        "second_source_name": "Chittorgarh Listing Section",
        "second_source_url": sec_url,
        "second_source_open": sec_open,
        "relative_difference_pct": round(rel_diff_pct, 4),
        "issue_price_in_prediction": float(issue_price),
        "official_opening_price": float(yf_open),
        "computed_listing_gain_pct": float(gain_pct),
        "verification_status": "VERIFIED_TIER2_CROSS_CHECKED",
    }
    manifest_path = write_manifest_revision(evidence_dir, stem, manifest)
    manifest_written = json.loads(manifest_path.read_text(encoding="utf-8"))

    ok, message = update_actual_outcome(
        company=company,
        listing_date=listing_date.isoformat(),
        actual_listing_price=float(yf_open),
        issue_price=float(issue_price),
        source_url=yf_url,
        source_snapshot_path=snapshot_path.relative_to(ROOT_DIR).as_posix(),
        outcome_source="tier2",
        log_path=log_path,
    )
    if not ok:
        return {"status": "SKIPPED_FETCH_FAILED", "reason": f"Failed updating prediction log: {message}"}

    return {
        "status": "RECORDED",
        "tier": "tier2",
        "official_opening_price": yf_open,
        "actual_gain_pct": float(gain_pct),
        "manifest": manifest_written,
        "message": message,
    }


def _normalize_company_name_lazy(name: str) -> str:
    """Import opi.discover.normalize_company_name lazily to avoid opi.discover->opi.ingest->opi.actuals cycle."""
    from opi.discover import normalize_company_name

    return normalize_company_name(name)


def _company_slug_variants(company: str) -> list[str]:
    """Build ordered deduplicated URL slugs from normalized, shortened, and raw legal company names."""
    raw_text = str(company or "").strip()
    if not raw_text:
        return []
    norm_name = _normalize_company_name_lazy(raw_text)
    norm_slug = re.sub(r"[^a-z0-9]+", "-", norm_name).strip("-")

    no_paren = re.sub(r"\(.*?\)", "", raw_text.lower())
    no_suffix_words = re.sub(r"[^a-z0-9]+", " ", no_paren)
    no_suffix_words = re.sub(
        r"\b(limited|ltd|pvt|private|india|co|corp|corporation)\b",
        " ",
        no_suffix_words,
    )
    no_suffix_slug = re.sub(r"[^a-z0-9]+", "-", no_suffix_words).strip("-")
    raw_slug = re.sub(r"[^a-z0-9]+", "-", raw_text.lower()).strip("-")

    variants: list[str] = []
    for cand in (norm_slug, no_suffix_slug):
        if cand and cand not in variants:
            variants.append(cand)
    norm_tokens = [tok for tok in norm_slug.split("-") if tok]
    if len(norm_tokens) >= 3 and len(norm_tokens[1]) >= 2:
        short_slug = "-".join(norm_tokens[:2])
        if short_slug not in variants:
            variants.append(short_slug)
    if raw_slug and raw_slug not in variants:
        variants.append(raw_slug)
    return variants


def _build_groww_candidate_urls(company: str) -> list[str]:
    """Build candidate Groww URLs across normalized, shortened, and raw legal slugs."""
    slugs = _company_slug_variants(company)
    patterns = (
        "https://groww.in/blog/{slug}-shares-make-flat-debut-on-nse-at-ipo-price",
        "https://groww.in/blog/{slug}-shares-list-at-a-premium-on-nse-and-bse",
        "https://groww.in/blog/{slug}-shares-list-at-nse-bse",
        "https://groww.in/blog/{slug}-ipo-listing-news",
        "https://groww.in/blog/{slug}-ipo-listing",
        "https://groww.in/blog/{slug}-shares-debut",
        "https://groww.in/blog/{slug}-listing-news",
        "https://groww.in/ipo/{slug}-ipo",
    )
    urls: list[str] = []
    for slug in slugs:
        for pat in patterns:
            cand = pat.format(slug=slug)
            if cand not in urls:
                urls.append(cand)
    return urls


def _infer_publisher_from_url(url: str, default: str = "Groww") -> str:
    """Infer publisher label from allowlisted source URL hostname."""
    host = (urlsplit(url).hostname or "").lower()
    if "chittorgarh.com" in host:
        return "Chittorgarh"
    if "groww.in" in host:
        return "Groww"
    if "investorgain.com" in host:
        return "InvestorGain"
    if "moneycontrol.com" in host:
        return "Moneycontrol"
    if "nseindia.com" in host:
        return "NSE"
    if "bseindia.com" in host:
        return "BSE"
    if "yahoo.com" in host:
        return "Yahoo Finance"
    return default


def _extract_clean_visible_text(raw_content: str | bytes) -> str:
    """Extract clean visible text removing HTML scripts/styles/meta when HTML is present."""
    raw_str = raw_content.decode("utf-8", errors="replace") if isinstance(raw_content, bytes) else (raw_content or "")
    if "<" in raw_str and ">" in raw_str:
        return extract_clean_text_from_html(raw_str)
    return " ".join(raw_str.split())


def _text_matches_company(clean_text: str, company: str) -> bool:
    """Verify visible text explicitly names the expected company (whole-phrase normalized/raw match)."""
    raw_text = str(clean_text or "")
    comp = str(company or "").strip()
    if not raw_text or not comp:
        return False

    def _words(s: str, expand_amp: bool) -> str:
        t = s.lower()
        if expand_amp:
            t = t.replace("&", " and ")
        t = re.sub(r"['\"’`]", "", t)
        t = re.sub(r"[^a-z0-9]+", " ", t)
        return re.sub(r"\s+", " ", t).strip()

    page_amp = _words(raw_text, True)
    page_no_amp = _words(raw_text, False)
    raw_comp_amp = _words(comp, True)
    raw_comp_no_amp = _words(comp, False)

    if raw_comp_amp and re.search(rf"\b{re.escape(raw_comp_amp)}\b", page_amp):
        return True
    if raw_comp_no_amp and re.search(rf"\b{re.escape(raw_comp_no_amp)}\b", page_no_amp):
        return True

    norm_comp = _normalize_company_name_lazy(comp)
    if not norm_comp:
        return False
    norm_tokens = norm_comp.split()
    if len(norm_tokens) >= 2:
        return bool(re.search(rf"\b{re.escape(norm_comp)}\b", page_amp))

    tok = norm_tokens[0]
    if len(tok) < 3:
        return False
    matches = list(re.finditer(rf"\b{re.escape(tok)}(?:\s+([a-z0-9]+))?", page_amp))
    if not matches:
        return False
    allowed_followers = frozenset({
        "limited", "ltd", "pvt", "private", "india", "co", "corp", "corporation",
        "ipo", "shares", "share", "stock", "stocks", "equity", "listed", "listing",
        "debut", "debuted", "open", "opened", "opening", "price", "details",
        "allotment", "gmp", "issue", "is", "was", "has", "rose", "fell", "gained",
        "at", "on", "for", "of", "the", "and",
    })
    return any(m.group(1) is None or m.group(1) in allowed_followers for m in matches)


def _text_matches_listing_date(clean_text: str, listing_date: date) -> bool:
    """Verify visible text contains the expected listing date using boundary-safe variants."""
    compact = " ".join((clean_text or "").split())
    if not compact:
        return False
    extra_variants = (
        f"{listing_date.day} {listing_date.strftime('%b %Y')}",
        f"{listing_date.strftime('%b')} {listing_date.day}, {listing_date.year}",
        f"{listing_date.day} {listing_date.strftime('%B %Y')}",
        f"{listing_date.strftime('%B')} {listing_date.day}, {listing_date.year}",
    )
    all_variants = dict.fromkeys(_date_variants(listing_date) + extra_variants)
    for var in all_variants:
        if re.search(rf"(?<![0-9A-Za-z]){re.escape(var)}(?![0-9A-Za-z])", compact, re.IGNORECASE):
            return True
    return False


def _verify_tier2b_source_page(
    raw_content: str | bytes,
    *,
    company: str,
    listing_date: date,
    source_label: str,
) -> tuple[bool, str]:
    """Require BOTH company name AND listing date to match on a Tier 2b page."""
    clean_text = _extract_clean_visible_text(raw_content)
    if not _text_matches_company(clean_text, company):
        return (
            False,
            f"Tier 2b {source_label} verification failed: company name '{company}' mismatch or missing",
        )
    if not _text_matches_listing_date(clean_text, listing_date):
        return (
            False,
            f"Tier 2b {source_label} verification failed: listing date {listing_date.isoformat()} mismatch or missing",
        )
    return True, ""


def _extract_source_b_metadata(
    raw_content: str | bytes,
    *,
    listing_date: date,
    url: str,
    preferred_exchange: Optional[str],
    nse_symbol: Optional[str],
    bse_code: Optional[str],
) -> dict[str, Any]:
    """Extract Source B price and metadata with preferred_exchange/symbol/code forwarded."""
    publisher = _infer_publisher_from_url(url, default="Groww")
    meta = parse_source_value_metadata(
        raw_content,
        target_date=listing_date,
        publisher=publisher,
        extracted_price=None,
        url=url,
        preferred_exchange=preferred_exchange,
        nse_symbol=nse_symbol,
        bse_code=bse_code,
    )
    if meta.get("value") is None:
        clean_text = _extract_clean_visible_text(raw_content)
        prose_price = _extract_prose_open_price(clean_text)
        if prose_price is not None:
            meta = parse_source_value_metadata(
                raw_content,
                target_date=listing_date,
                publisher=publisher,
                extracted_price=prose_price,
                url=url,
                preferred_exchange=preferred_exchange,
                nse_symbol=nse_symbol,
                bse_code=bse_code,
            )
    raw_bytes = raw_content.encode("utf-8") if isinstance(raw_content, str) else raw_content
    meta["raw_bytes"] = raw_bytes
    meta["url"] = url
    meta["source_url"] = url
    return meta


def _discover_groww_index_links(company: str, *, timeout: int = 12) -> tuple[list[str], Optional[str]]:
    """Discover Groww listing article URLs from Groww IPO blog index via guarded_get."""
    index_url = "https://groww.in/blog/category/ipo"
    norm_tokens = [t for t in _normalize_company_name_lazy(company).split() if len(t) >= 2]
    if not norm_tokens:
        return [], None
    listing_kws = ("list", "debut", "open", "nse", "bse")
    discovered: list[str] = []
    try:
        resp = guarded_get(
            index_url,
            headers=DEFAULT_HEADERS,
            timeout=timeout,
            allowed_hosts=ALLOWED_COLLECTOR_HOSTS,
            getter=requests.get,
        )
    except NetworkGuardError as exc:
        logger.warning("Tier 2b Groww index fetch blocked (%s): %s", index_url, exc)
        return [], str(exc)
    except Exception as exc:
        logger.warning("Tier 2b Groww index fetch failed (%s): %s", index_url, exc)
        return [], None

    if resp.status_code != 200:
        return [], None

    html = getattr(resp, "text", None) or (resp.content or b"").decode("utf-8", errors="replace")
    cand_slugs: list[str] = []
    try:
        soup = BeautifulSoup(html, "html.parser")
        for a_tag in soup.find_all("a", href=True):
            href = str(a_tag["href"]).strip()
            abs_u = urljoin("https://groww.in", href)
            parsed = urlsplit(abs_u)
            if (parsed.hostname or "").lower() != "groww.in" or "/blog/" not in parsed.path:
                continue
            slug_part = parsed.path.rsplit("/", 1)[-1].lower()
            anchor_txt = a_tag.get_text(" ", strip=True).lower()
            combined = f"{slug_part} {anchor_txt}"
            if all(tok in combined for tok in norm_tokens) and any(kw in combined for kw in listing_kws):
                if abs_u not in discovered:
                    discovered.append(abs_u)
    except Exception as exc:
        logger.debug("Groww index anchor scan failed: %s", exc)

    for m_slug in re.finditer(r'"slug"\s*:\s*"([a-z0-9-]+)"', html):
        s_val = m_slug.group(1).lower()
        if all(tok in s_val for tok in norm_tokens) and any(kw in s_val for kw in listing_kws):
            cand_slugs.append(f"https://groww.in/blog/{s_val}")
    for u in cand_slugs:
        if u not in discovered:
            discovered.append(u)
    return discovered, None


def _resolve_tier2b_source_b(
    *,
    company: str,
    listing_date: date,
    mock_source_b_text: Optional[str],
    mock_source_b_url: Optional[str],
    candidate_urls: Optional[list[str]],
    preferred_exchange: Optional[str],
    nse_symbol: Optional[str],
    bse_code: Optional[str],
) -> tuple[Optional[dict[str, Any]], Optional[str], Optional[bytes], Optional[str]]:
    """Resolve and strictly verify Tier 2b Source B across mock or guarded_get allowlisted candidates."""
    if mock_source_b_text is not None:
        url_b = mock_source_b_url or "https://groww.in/blog/mock-ipo-listing-news"
        raw_b = mock_source_b_text.encode("utf-8")
        meta_b = _extract_source_b_metadata(
            raw_b,
            listing_date=listing_date,
            url=url_b,
            preferred_exchange=preferred_exchange,
            nse_symbol=nse_symbol,
            bse_code=bse_code,
        )
        ok_page, err_page = _verify_tier2b_source_page(
            raw_b, company=company, listing_date=listing_date, source_label="Source B"
        )
        if not ok_page:
            return meta_b, url_b, raw_b, err_page
        if meta_b.get("value") is None:
            return meta_b, url_b, raw_b, "Tier 2b independent second source unavailable or unparseable"
        return meta_b, url_b, raw_b, None

    if mock_source_b_url:
        candidates = [mock_source_b_url]
        timeout_b = 15
    else:
        candidates = list(dict.fromkeys(_build_groww_candidate_urls(company) + (candidate_urls or [])))
        timeout_b = 12

    blocked_reason_b: Optional[str] = None
    rejection_reasons: list[str] = []
    last_rejected_meta: Optional[dict[str, Any]] = None
    last_rejected_url: Optional[str] = None
    last_rejected_raw: Optional[bytes] = None

    def _probe(url_list: list[str]) -> Optional[tuple[dict[str, Any], str, bytes]]:
        nonlocal blocked_reason_b, last_rejected_meta, last_rejected_url, last_rejected_raw
        for cand_url in url_list:
            try:
                r_b = guarded_get(
                    cand_url,
                    headers=DEFAULT_HEADERS,
                    timeout=timeout_b,
                    allowed_hosts=ALLOWED_COLLECTOR_HOSTS,
                    getter=requests.get,
                )
                if r_b.status_code != 200:
                    continue
                raw_cand = getattr(r_b, "content", None)
                if not isinstance(raw_cand, bytes):
                    raw_cand = (getattr(r_b, "text", "") or "").encode("utf-8")
                meta_cand = _extract_source_b_metadata(
                    raw_cand,
                    listing_date=listing_date,
                    url=cand_url,
                    preferred_exchange=preferred_exchange,
                    nse_symbol=nse_symbol,
                    bse_code=bse_code,
                )
                ok_page, err_page = _verify_tier2b_source_page(
                    raw_cand, company=company, listing_date=listing_date, source_label=f"Source B ({cand_url})"
                )
                if not ok_page:
                    rejection_reasons.append(err_page)
                    last_rejected_meta = meta_cand
                    last_rejected_url = cand_url
                    last_rejected_raw = raw_cand
                    continue
                if meta_cand.get("value") is not None:
                    return meta_cand, cand_url, raw_cand
                rejection_reasons.append(f"Tier 2b Source B ({cand_url}) unparseable price")
                last_rejected_meta = meta_cand
                last_rejected_url = cand_url
                last_rejected_raw = raw_cand
            except NetworkGuardError as exc:
                logger.warning("Tier 2b Source B fetch blocked (%s): %s", cand_url, exc)
                if blocked_reason_b is None:
                    blocked_reason_b = str(exc)
            except Exception as exc:
                logger.warning("Tier 2b Source B probe failed (%s): %s", cand_url, exc)
                rejection_reasons.append(f"{cand_url}: {type(exc).__name__}: {exc}")
        return None

    matched = _probe(candidates)
    if matched is not None:
        return matched[0], matched[1], matched[2], None

    if not mock_source_b_url and blocked_reason_b is None:
        discovered_links, idx_blocked = _discover_groww_index_links(company, timeout=timeout_b)
        if idx_blocked and blocked_reason_b is None:
            blocked_reason_b = idx_blocked
        extra_links = [u for u in discovered_links if u not in candidates]
        if extra_links:
            matched_idx = _probe(extra_links)
            if matched_idx is not None:
                return matched_idx[0], matched_idx[1], matched_idx[2], None

    if rejection_reasons:
        err_msg = rejection_reasons[0]
    elif blocked_reason_b:
        err_msg = f"Tier 2b independent second source blocked: {blocked_reason_b}"
    else:
        err_msg = "Tier 2b independent second source unavailable or unparseable"
    return last_rejected_meta, last_rejected_url, last_rejected_raw, err_msg


def _check_tier2b_exchange_consistency(
    meta_a: dict[str, Any],
    meta_b: dict[str, Any],
    preferred_exchange: Optional[str],
) -> tuple[bool, str, str]:
    """Validate exchange agreement between Source A and Source B without silent UNKNOWN degradation."""
    exch_a = str(meta_a.get("exchange") or "UNKNOWN").upper()
    exch_b = str(meta_b.get("exchange") or "UNKNOWN").upper()

    if exch_a in ("NSE", "BSE") and exch_b in ("NSE", "BSE") and exch_a != exch_b:
        return (
            False,
            (
                f"Tier 2b exchange mismatch: Source A ({meta_a.get('publisher', 'Source A')}) "
                f"quotes {exch_a} vs Source B ({meta_b.get('publisher', 'Source B')}) quotes {exch_b}"
            ),
            "MISMATCH",
        )

    if preferred_exchange in ("NSE", "BSE"):
        if exch_a in ("NSE", "BSE") and exch_a != preferred_exchange:
            return (
                False,
                f"Tier 2b exchange mismatch: expected primary exchange {preferred_exchange}, but Source A quotes {exch_a}",
                "MISMATCH",
            )
        if exch_b in ("NSE", "BSE") and exch_b != preferred_exchange:
            return (
                False,
                f"Tier 2b exchange mismatch: expected primary exchange {preferred_exchange}, but Source B quotes {exch_b}",
                "MISMATCH",
            )

    if exch_a in ("NSE", "BSE"):
        return True, "", exch_a
    if exch_b in ("NSE", "BSE"):
        return True, "", exch_b
    if preferred_exchange not in ("NSE", "BSE"):
        return (
            False,
            "Tier 2b exchange cannot be determined: no preferred_exchange, nse_symbol, bse_code, or page exchange label",
            "UNKNOWN",
        )
    return True, "", "UNKNOWN"


def _validate_written_evidence_a02(
    company: str,
    listing_date: str,
    *,
    manifest_path: Path,
    snapshot_path: Path,
    secondary_manifest_path: Optional[Path] = None,
    secondary_snapshot_path: Optional[Path] = None,
) -> tuple[bool, str]:
    """Run A02 validate_evidence parity check on written immutable snapshots and manifests."""
    for p in (manifest_path, snapshot_path, secondary_manifest_path, secondary_snapshot_path):
        if p is not None and (not p.is_file() or p.stat().st_size == 0):
            return False, f"Written evidence artifact missing or empty: {p.name}"
    from scripts.promote_forward_rows import validate_evidence

    ok, reason = validate_evidence({"company": company, "listing_date": listing_date}, root_dir=ROOT_DIR)
    if not ok:
        return False, reason
    return True, reason


def record_actual_from_tier2b(
    *,
    company: str,
    listing_date: date,
    issue_price: Decimal,
    overview_url: Optional[str],
    quote_url: Optional[str] = None,
    log_path: str | Path = LOG_PATH,
    mock_source_a_text: Optional[str] = None,
    mock_source_b_text: Optional[str] = None,
    mock_source_a_url: Optional[str] = None,
    mock_source_b_url: Optional[str] = None,
    nse_symbol: Optional[str] = None,
    bse_code: Optional[str] = None,
    preferred_exchange: Optional[str] = None,
    candidate_urls: Optional[list[str]] = None,
    current_dt: Optional[datetime] = None,
) -> dict[str, Any]:
    """Execute Tier 2b (two independent non-Yahoo sources <= 1.0% tolerance) (D-096)."""
    ready, timing_msg = is_listing_ready_for_actuals(listing_date, current_dt=current_dt)
    if not ready:
        return {
            "status": "SKIPPED_MARKET_IN_PROGRESS",
            "reason": timing_msg,
        }

    if preferred_exchange and str(preferred_exchange).strip():
        pref_exch: Optional[str] = str(preferred_exchange).strip().upper()
    elif nse_symbol and str(nse_symbol).strip():
        pref_exch = "NSE"
    elif bse_code and str(bse_code).strip():
        pref_exch = "BSE"
    else:
        pref_exch = None

    # 1. Source A (Chittorgarh)
    url_a = mock_source_a_url or overview_url or "https://www.chittorgarh.com/mock-overview"
    price_a, url_used_a, err_a, raw_a = fetch_second_source_open(
        overview_url,
        quote_url,
        listing_date,
        mock_text=mock_source_a_text,
        preferred_exchange=pref_exch,
        nse_symbol=nse_symbol,
        bse_code=bse_code,
    )
    meta_a: Optional[dict[str, Any]] = None
    if raw_a is not None:
        resolved_url_a = url_used_a or url_a
        meta_a = parse_source_value_metadata(
            raw_a,
            target_date=listing_date,
            publisher="Chittorgarh",
            extracted_price=price_a,
            url=resolved_url_a,
            preferred_exchange=pref_exch,
            nse_symbol=nse_symbol,
            bse_code=bse_code,
        )
        meta_a["raw_bytes"] = raw_a
        meta_a["url"] = resolved_url_a
        meta_a["source_url"] = resolved_url_a

    # 2. Source B (Groww / allowlisted independent source)
    meta_b, url_b, raw_b, err_b = _resolve_tier2b_source_b(
        company=company,
        listing_date=listing_date,
        mock_source_b_text=mock_source_b_text,
        mock_source_b_url=mock_source_b_url,
        candidate_urls=candidate_urls,
        preferred_exchange=pref_exch,
        nse_symbol=nse_symbol,
        bse_code=bse_code,
    )
    sources_collected = [m for m in (meta_a, meta_b) if m is not None]

    if err_a or price_a is None or raw_a is None or meta_a is None:
        reason_a = f"Tier 2b Source A (Chittorgarh) unavailable: {err_a or 'unknown'}"
        if err_b:
            reason_a = f"{reason_a}; {err_b}"
        return {
            "status": "SKIPPED_TIER2B_UNAVAILABLE",
            "reason": reason_a,
            "sources": sources_collected,
            "all_sources": sources_collected,
        }

    ok_a, err_a_verify = _verify_tier2b_source_page(
        raw_a, company=company, listing_date=listing_date, source_label="Source A (Chittorgarh)"
    )
    if not ok_a:
        return {
            "status": "SKIPPED_TIER2B_UNAVAILABLE",
            "reason": err_a_verify,
            "sources": sources_collected,
            "all_sources": sources_collected,
        }

    if err_b or meta_b is None or meta_b.get("value") is None or raw_b is None or not url_b:
        return {
            "status": "SKIPPED_TIER2B_UNAVAILABLE",
            "reason": err_b or "Tier 2b independent second source unavailable or unparseable",
            "sources": sources_collected,
            "all_sources": sources_collected,
        }
    price_b = float(meta_b["value"])

    # 3. Exchange consistency check (never auto-resolve or degrade NSE vs BSE mismatch)
    exch_ok, exch_err, resolved_exchange = _check_tier2b_exchange_consistency(meta_a, meta_b, pref_exch)
    if not exch_ok:
        status_exch = "SKIPPED_TIER2B_EXCHANGE_MISMATCH" if resolved_exchange == "MISMATCH" else "SKIPPED_TIER2B_UNAVAILABLE"
        return {
            "status": status_exch,
            "reason": exch_err,
            "sources": sources_collected,
            "all_sources": sources_collected,
        }

    # 4. Check 1.0% tolerance
    denom = min(price_a, price_b)
    if denom <= 0:
        return {
            "status": "SKIPPED_TIER2B_UNAVAILABLE",
            "reason": "Invalid non-positive price extracted in Tier 2b",
            "sources": sources_collected,
            "all_sources": sources_collected,
        }

    rel_diff_pct = abs(price_a - price_b) / denom * 100.0
    if rel_diff_pct > TOLERANCE_PCT:
        return {
            "status": "SKIPPED_TIER2B_DISAGREE",
            "reason": (
                f"Tier 2b sources diverge beyond 1.0% tolerance: "
                f"source1={price_a} vs source2={price_b} (diff={rel_diff_pct:.2f}%)"
            ),
            "sources": sources_collected,
            "all_sources": sources_collected,
        }

    # 5. Save immutable evidence and run A02 parity verification BEFORE updating log
    agreed_open = round((price_a + price_b) / 2.0, 2)
    gain_pct = ((Decimal(str(agreed_open)) - issue_price) / issue_price * Decimal("100")).quantize(Decimal("0.01"))

    evidence_dir = ROOT_DIR / "data" / "evidence" / "actuals"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", company.lower()).strip("-")
    ld_str = listing_date.isoformat()

    sha_a = hashlib.sha256(raw_a).hexdigest()
    stem_a = f"{ld_str}_{slug}_chittorgarh_tier2b"
    path_txt_a = write_immutable(evidence_dir, stem_a, ".txt", raw_a)

    sha_b = hashlib.sha256(raw_b).hexdigest()
    stem_b = f"{ld_str}_{slug}_groww_tier2b"
    path_txt_b = write_immutable(evidence_dir, stem_b, ".txt", raw_b)

    clean_meta_a = {k: v for k, v in meta_a.items() if k in ("publisher", "exchange", "quantity", "bar_date", "value")}
    clean_meta_b = {k: v for k, v in meta_b.items() if k in ("publisher", "exchange", "quantity", "bar_date", "value")}
    source_b_name = f"{clean_meta_b.get('publisher', 'Groww')} Financial Research Listing News"

    manifest_b = {
        "company": company,
        "listing_date": ld_str,
        "source_role": "tier2b_independent_second_source",
        "source_name": source_b_name,
        "source_url": url_b,
        "accessed_at": get_write_timestamp(),
        "http_status": 200,
        "content_sha256": sha_b,
        "snapshot_file": path_txt_b.name,
        "snapshot_path": path_txt_b.relative_to(ROOT_DIR).as_posix(),
        "snapshot_sha256": sha_b,
        "exchange": clean_meta_b["exchange"],
        "quantity": clean_meta_b["quantity"],
        "source_publisher": clean_meta_b["publisher"],
        "source_values": [clean_meta_b],
        "parsed_listing_price": price_b,
    }
    path_json_b = write_manifest_revision(evidence_dir, stem_b, manifest_b)

    final_url_a = url_used_a or url_a
    manifest_a = {
        "company": company,
        "listing_date": ld_str,
        "source_role": "tier2b_primary",
        "source_name": "Chittorgarh Listing Section",
        "source_url": final_url_a,
        "accessed_at": get_write_timestamp(),
        "http_status": 200,
        "page_date": ld_str,
        "final_url": final_url_a,
        "snapshot_file": path_txt_a.name,
        "snapshot_path": path_txt_a.relative_to(ROOT_DIR).as_posix(),
        "snapshot_sha256": sha_a,
        "outcome_source": "tier2b",
        "exchange": resolved_exchange,
        "quantity": clean_meta_a["quantity"],
        "source_publisher": f"Chittorgarh / {clean_meta_b.get('publisher', 'Groww')} (Tier 2b)",
        "source_values": [clean_meta_a, clean_meta_b],
        "issue_price_in_prediction": float(issue_price),
        "official_opening_price": float(agreed_open),
        "computed_listing_gain_pct": float(gain_pct),
        "relative_difference_pct": round(rel_diff_pct, 4),
        "second_source_name": source_b_name,
        "second_source_url": url_b,
        "second_source_open": price_b,
        "verification_status": "VERIFIED_TIER2B_DUAL_SOURCE",
    }
    path_json_a = write_manifest_revision(evidence_dir, stem_a, manifest_a)
    written_manifest_a = json.loads(path_json_a.read_text(encoding="utf-8"))

    a02_ok, a02_reason = _validate_written_evidence_a02(
        company,
        ld_str,
        manifest_path=path_json_a,
        snapshot_path=path_txt_a,
        secondary_manifest_path=path_json_b,
        secondary_snapshot_path=path_txt_b,
    )
    if not a02_ok:
        return {
            "status": "SKIPPED_TIER2B_UNAVAILABLE",
            "reason": f"Tier 2b evidence failed A02 validation: {a02_reason}",
            "sources": sources_collected,
            "all_sources": sources_collected,
        }

    # 6. Update log only after A02 validation passes
    ok, message = update_actual_outcome(
        company=company,
        listing_date=ld_str,
        actual_listing_price=float(agreed_open),
        issue_price=float(issue_price),
        source_url=final_url_a,
        source_snapshot_path=path_txt_a.relative_to(ROOT_DIR).as_posix(),
        outcome_source="tier2b",
        log_path=log_path,
    )
    if not ok:
        return {
            "status": "SKIPPED_FETCH_FAILED",
            "reason": f"Failed updating prediction log: {message}",
            "sources": sources_collected,
            "all_sources": sources_collected,
        }

    return {
        "status": "RECORDED",
        "tier": "tier2b",
        "official_opening_price": agreed_open,
        "actual_gain_pct": float(gain_pct),
        "manifest": written_manifest_a,
        "evidence_files": [
            path_txt_a.name, path_json_a.name,
            path_txt_b.name, path_json_b.name,
        ],
        "message": message,
    }


def record_actual_from_tier2_arbitrated(
    *,
    company: str,
    listing_date: date,
    issue_price: Decimal,
    nse_symbol: Optional[str],
    bse_code: Optional[str],
    overview_url: str,
    quote_url: Optional[str] = None,
    log_path: str | Path = LOG_PATH,
    initial_sources: Optional[list[dict[str, Any]]] = None,
    mock_additional_sources: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    """Execute pre-registered divergence arbitration (D-100, Phase 19 Workstream B).

    Rule (preregistration Section 1):
    1. Compares values strictly if and only if exchange (NSE vs BSE) and quantity match.
    2. UNKNOWN exchange or mismatched quantities are excluded from agreement.
    3. Yahoo Finance and any Yahoo-derived source count strictly as one publisher.
    4. Outcome accepted only if >= 2 sources from different publishers agree within TOLERANCE_PCT (1.0%)
       AND the agreeing group constitutes a strict majority (> 50%) of all labelled independent sources
       for that specific (exchange, quantity).
    5. Official price is median of the agreeing majority group.
    """
    target_log = Path(log_path)
    if not target_log.is_file():
        return {"status": "SKIPPED_FETCH_FAILED", "reason": f"Log file not found: {target_log}"}

    # Verify active unrecorded FORWARD row
    frame = pd.read_csv(target_log, dtype=str, keep_default_na=False)
    matches = frame[(frame["company"].str.casefold() == company.strip().casefold()) & (frame["status"] == "FORWARD")]
    if len(matches) != 1:
        return {"status": "SKIPPED_NO_MATCH", "reason": f"Expected 1 active FORWARD row for {company}, found {len(matches)}"}
    row = matches.iloc[0]
    if row["actual_gain_pct"].strip():
        return {"status": "SKIPPED_ALREADY_RECORDED", "reason": f"Outcome already recorded for {company}"}

    # Gather all sources
    all_sources: list[dict[str, Any]] = []
    if initial_sources:
        all_sources.extend(initial_sources)

    # Primary Exchange Policy (D-105, Phase 20 Workstream C / preregistration Section 1):
    # If listed on NSE (nse_symbol provided), outcome is strictly first-session open on NSE.
    # If sole BSE listing (no nse_symbol, bse_code provided), outcome is first-session open on BSE.
    primary_exchange = "NSE" if (nse_symbol and str(nse_symbol).strip()) else "BSE"

    # If additional mock sources are provided, add them
    blocked_reasons: list[str] = []
    if mock_additional_sources:
        all_sources.extend(mock_additional_sources)
    else:
        # Fetch up to 2 reachable independent publishers if available
        # 1. Groww listing news (reusing shared normalized slug candidate builder + metadata extractor)
        groww_candidates = _build_groww_candidate_urls(company)
        for g_url in groww_candidates:
            try:
                rg = guarded_get(
                    g_url,
                    headers=DEFAULT_HEADERS,
                    timeout=12,
                    allowed_hosts=ALLOWED_COLLECTOR_HOSTS,
                    getter=requests.get,
                )
                if rg.status_code == 200:
                    raw_g = getattr(rg, "content", None)
                    if not isinstance(raw_g, bytes):
                        raw_g = (getattr(rg, "text", "") or "").encode("utf-8")
                    ok_g, err_g = _verify_tier2b_source_page(
                        raw_g,
                        company=company,
                        listing_date=listing_date,
                        source_label=f"Arbitration Groww ({g_url})",
                    )
                    if not ok_g:
                        logger.warning("%s", err_g)
                        continue
                    g_meta = _extract_source_b_metadata(
                        raw_g,
                        listing_date=listing_date,
                        url=g_url,
                        preferred_exchange=primary_exchange,
                        nse_symbol=nse_symbol,
                        bse_code=bse_code,
                    )
                    if g_meta.get("value") is not None:
                        all_sources.append(g_meta)
                        break
            except NetworkGuardError as exc:
                logger.warning("Blocked Groww source from %s: %s", g_url, exc)
                blocked_reasons.append(str(exc))
            except Exception as exc:
                logger.warning(f"Failed to fetch Groww source from {g_url}: {exc}")

        # 2. Chittorgarh quote page if different from overview
        if quote_url and quote_url != overview_url:
            try:
                rq = guarded_get(
                    quote_url,
                    headers=DEFAULT_HEADERS,
                    timeout=12,
                    allowed_hosts=ALLOWED_COLLECTOR_HOSTS,
                    getter=requests.get,
                )
                if rq.status_code == 200:
                    q_meta = parse_source_value_metadata(
                        rq.content,
                        target_date=listing_date,
                        publisher="Chittorgarh Quote",
                        url=quote_url,
                        preferred_exchange=primary_exchange,
                        nse_symbol=nse_symbol,
                        bse_code=bse_code,
                    )
                    if q_meta.get("value") is not None:
                        q_meta["source_url"] = quote_url
                        q_meta["raw_bytes"] = rq.content
                        all_sources.append(q_meta)
            except NetworkGuardError as exc:
                logger.warning("Blocked Chittorgarh quote from %s: %s", quote_url, exc)
                blocked_reasons.append(str(exc))
            except Exception as exc:
                logger.warning(f"Failed to fetch Chittorgarh quote from {quote_url}: {exc}")

    # Annotate hypothetical gains for all sources
    for s in all_sources:
        v = s.get("value")
        if v is not None and issue_price > 0:
            try:
                s["hypothetical_gain_pct"] = round(float((Decimal(str(v)) - issue_price) / issue_price * Decimal("100")), 2)
            except Exception:
                s["hypothetical_gain_pct"] = None
        else:
            s["hypothetical_gain_pct"] = None

    # Filter 1: Label compatibility gating (NSE or BSE only; exclude UNKNOWN exchange or missing values)
    labelled = [
        s for s in all_sources
        if s.get("exchange") in ("NSE", "BSE") and s.get("value") is not None and float(s["value"]) > 0
    ]

    primary_labelled = [
        s for s in labelled if s.get("exchange") == primary_exchange
    ]

    if len(primary_labelled) < 2:
        blocked_suffix = f" ({'; '.join(dict.fromkeys(blocked_reasons))})" if blocked_reasons else ""
        distinct_exchs = set(s.get("exchange") for s in all_sources if s.get("value") is not None)
        if len(distinct_exchs - {"UNKNOWN"}) > 1:
            return {
                "status": "PENDING_REVIEW",
                "reason": (
                    f"SKIPPED_POLICY_NO_PRIMARY_EXCHANGE_MAJORITY: "
                    f"SKIPPED_ARBITRATION_EXCHANGE_MISMATCH: sources quote different exchanges without intra-exchange agreement on primary exchange {primary_exchange}{blocked_suffix}"
                ),
                "all_sources": all_sources,
            }
        return {
            "status": "PENDING_REVIEW",
            "reason": (
                f"SKIPPED_POLICY_NO_PRIMARY_EXCHANGE_MAJORITY: "
                f"SKIPPED_ARBITRATION_UNAVAILABLE: fewer than 2 independent labelled sources available on primary exchange {primary_exchange}{blocked_suffix}"
            ),
            "all_sources": all_sources,
        }

    # Group by (exchange, quantity) strictly on primary_exchange
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for s in primary_labelled:
        key = (s["exchange"], s.get("quantity", "open"))
        groups.setdefault(key, []).append(s)

    best_agreement: Optional[dict[str, Any]] = None

    for (exch, qty), group in groups.items():
        # Publisher deduplication: Yahoo-derived count as 1 publisher, Chittorgarh family counts as 1 publisher
        pub_map: dict[str, dict[str, Any]] = {}
        for s in group:
            pub_raw = s.get("publisher", "Unknown")
            if "yahoo" in pub_raw.lower():
                pub_norm = "Yahoo Finance"
            elif "chittorgarh" in pub_raw.lower():
                pub_norm = "Chittorgarh"
            else:
                pub_norm = pub_raw
            if pub_norm not in pub_map:
                pub_map[pub_norm] = s

        distinct_sources = list(pub_map.values())
        n_group = len(distinct_sources)
        if n_group < 2:
            continue

        # Check clusters of agreeing sources within TOLERANCE_PCT (1.0%)
        clusters: list[list[dict[str, Any]]] = []
        for i, s1 in enumerate(distinct_sources):
            current_cluster = [s1]
            p1 = float(s1["value"])
            for j, s2 in enumerate(distinct_sources):
                if i == j:
                    continue
                p2 = float(s2["value"])
                diff_pct = abs(p1 - p2) / min(p1, p2) * 100.0
                if diff_pct <= TOLERANCE_PCT:
                    current_cluster.append(s2)
            if len(current_cluster) >= 2:
                # Confirm all pairwise differences in cluster <= TOLERANCE_PCT
                all_agree = True
                for a in range(len(current_cluster)):
                    for b in range(a + 1, len(current_cluster)):
                        pa = float(current_cluster[a]["value"])
                        pb = float(current_cluster[b]["value"])
                        if (abs(pa - pb) / min(pa, pb) * 100.0) > TOLERANCE_PCT:
                            all_agree = False
                            break
                    if not all_agree:
                        break
                if all_agree:
                    clusters.append(current_cluster)

        # Check strict majority requirement: len(cluster) > n_group / 2
        for c in clusters:
            if len(c) > (n_group / 2.0):
                best_agreement = {
                    "exchange": exch,
                    "quantity": qty,
                    "agreeing_sources": c,
                    "n_group": n_group,
                }
                break
        if best_agreement:
            break

    if not best_agreement:
        blocked_suffix = f" ({'; '.join(dict.fromkeys(blocked_reasons))})" if blocked_reasons else ""
        # Check if exchange mismatch between labelled sources
        exchs = set(s["exchange"] for s in labelled)
        if len(exchs) > 1:
            return {
                "status": "PENDING_REVIEW",
                "reason": (
                    f"SKIPPED_POLICY_NO_PRIMARY_EXCHANGE_MAJORITY: "
                    f"SKIPPED_ARBITRATION_EXCHANGE_MISMATCH: sources quote different exchanges without intra-exchange majority on primary exchange {primary_exchange}{blocked_suffix}"
                ),
                "all_sources": all_sources,
            }
        return {
            "status": "PENDING_REVIEW",
            "reason": (
                f"SKIPPED_POLICY_NO_PRIMARY_EXCHANGE_MAJORITY: "
                f"SKIPPED_ARBITRATION_NO_MAJORITY: no strict majority among agreeing sources on primary exchange {primary_exchange}{blocked_suffix}"
            ),
            "all_sources": all_sources,
        }

    # Strict majority accepted! Compute median agreed opening price
    agreeing = best_agreement["agreeing_sources"]
    prices = [float(s["value"]) for s in agreeing]
    agreed_price = round(float(statistics.median(prices)), 2)
    gain_pct = ((Decimal(str(agreed_price)) - issue_price) / issue_price * Decimal("100")).quantize(Decimal("0.01"))

    evidence_dir = ROOT_DIR / "data" / "evidence" / "actuals"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", company.lower()).strip("-")
    ld_str = listing_date.isoformat()
    stem_arb = f"{ld_str}_{slug}_arbitrated"

    # Primary source URL for log update
    primary_url = str(agreeing[0].get("source_url") or overview_url)

    # Save summary text snapshot of arbitration
    snap_lines = [
        f"Company: {company}",
        f"Listing Date: {ld_str}",
        f"Arbitrated Exchange: {best_agreement['exchange']}",
        f"Arbitrated Quantity: {best_agreement['quantity']}",
        f"Official Opening Price: {agreed_price}",
        f"Computed Listing Gain: {gain_pct}%",
        f"Agreeing Publishers: {', '.join(sorted(set(str(s.get('publisher', '')) for s in agreeing)))}",
        "Source Values Evaluated:",
    ]
    for s in all_sources:
        snap_lines.append(f"  - {s.get('publisher')}: {s.get('exchange')} {s.get('quantity')}={s.get('value')} (gain={s.get('hypothetical_gain_pct')}%)")
    snap_bytes = ("\n".join(snap_lines) + "\n").encode("utf-8")
    snapshot_path = write_immutable(evidence_dir, stem_arb, ".txt", snap_bytes)
    snapshot_hash = hashlib.sha256(snap_bytes).hexdigest()

    # Save any raw bodies from agreeing sources that were fetched
    for idx, s in enumerate(all_sources):
        raw_b = s.get("raw_bytes")
        if raw_b and isinstance(raw_b, bytes):
            pub_slug = re.sub(r"[^a-z0-9]+", "-", str(s.get("publisher", "src")).lower()).strip("-")
            sub_snap = write_immutable(evidence_dir, f"{ld_str}_{slug}_{pub_slug}_{idx}", ".txt", raw_b)
            s["snapshot_path"] = sub_snap.relative_to(ROOT_DIR).as_posix()
        if "raw_bytes" in s:
            del s["raw_bytes"]

    manifest = {
        "company": company,
        "listing_date": ld_str,
        "page_date": ld_str,
        "accessed_at": get_write_timestamp(),
        "source_url": primary_url,
        "final_url": primary_url,
        "source_host": urlsplit(primary_url).hostname,
        "snapshot_file": snapshot_path.name,
        "snapshot_path": snapshot_path.relative_to(ROOT_DIR).as_posix(),
        "snapshot_sha256": snapshot_hash,
        "outcome_source": "tier2_arbitrated",
        "exchange": best_agreement["exchange"],
        "quantity": best_agreement["quantity"],
        "source_publisher": ", ".join(sorted(set(str(s.get("publisher", "")) for s in agreeing))),
        "issue_price_in_prediction": float(issue_price),
        "official_opening_price": float(agreed_price),
        "computed_listing_gain_pct": float(gain_pct),
        "arbitration_rule": "pre_registered_strict_majority",
        "agreeing_publishers": [str(s.get("publisher", "")) for s in agreeing],
        "agreeing_prices": prices,
        "source_values": all_sources,
        "verification_status": "VERIFIED_TIER2_ARBITRATED",
    }
    manifest_path = write_manifest_revision(evidence_dir, stem_arb, manifest)
    manifest_written = json.loads(manifest_path.read_text(encoding="utf-8"))

    a02_ok, a02_reason = _validate_written_evidence_a02(
        company,
        ld_str,
        manifest_path=manifest_path,
        snapshot_path=snapshot_path,
    )
    if not a02_ok:
        return {
            "status": "PENDING_REVIEW",
            "reason": f"Tier 2 arbitrated evidence failed A02 validation: {a02_reason}",
            "all_sources": all_sources,
        }

    ok, message = update_actual_outcome(
        company=company,
        listing_date=ld_str,
        actual_listing_price=float(agreed_price),
        issue_price=float(issue_price),
        source_url=primary_url,
        source_snapshot_path=snapshot_path.relative_to(ROOT_DIR).as_posix(),
        outcome_source="tier2_arbitrated",
        log_path=target_log,
    )
    if not ok:
        return {"status": "SKIPPED_FETCH_FAILED", "reason": f"Failed updating prediction log: {message}"}

    return {
        "status": "RECORDED",
        "tier": "tier2_arbitrated",
        "official_opening_price": agreed_price,
        "actual_gain_pct": float(gain_pct),
        "manifest": manifest_written,
        "message": message,
    }


def execute_two_tier_outcome_chain(
    *,
    company: str,
    log_path: str | Path = LOG_PATH,
    current_dt: Optional[datetime] = None,
    mock_exchange_evidence_file: Optional[Path] = None,
    mock_yfinance_history: Optional[pd.DataFrame] = None,
    mock_second_source_text: Optional[str] = None,
    mock_nse_symbol: Optional[str] = None,
    mock_bse_code: Optional[str] = None,
    mock_tier2b_source_b_text: Optional[str] = None,
    mock_tier2b_source_b_url: Optional[str] = None,
    mock_arbitration_sources: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    """Execute two-tier outcome recording chain for due forward row (D-066, D-069)."""
    target_log = Path(log_path)
    if not target_log.is_file():
        return {"status": "SKIPPED_FETCH_FAILED", "reason": f"Log file not found: {target_log}"}

    frame = pd.read_csv(target_log, dtype=str, keep_default_na=False)
    matches = frame[(frame["company"].str.casefold() == company.strip().casefold()) & (frame["status"] == "FORWARD")]
    if len(matches) != 1:
        return {"status": "SKIPPED_NO_MATCH", "reason": f"Expected 1 active FORWARD row for {company}, found {len(matches)}"}

    row = matches.iloc[0]
    if row["actual_gain_pct"].strip():
        return {"status": "SKIPPED_ALREADY_RECORDED", "reason": f"Outcome already recorded for {company}"}

    try:
        listing_date = datetime.strptime(row["listing_date"][:10], "%Y-%m-%d").date()
        features = json.loads(row["features_snapshot_json"]) if row.get("features_snapshot_json") else {}
        issue_price = Decimal(str(features.get("issue_price", 0)))
    except Exception as exc:
        return {"status": "SKIPPED_FETCH_FAILED", "reason": f"Invalid row metadata: {exc}"}

    if issue_price <= 0:
        return {"status": "SKIPPED_FETCH_FAILED", "reason": "Non-positive issue price in prediction row"}

    ready, timing_msg = is_listing_ready_for_actuals(listing_date, current_dt=current_dt)
    if not ready:
        return {"status": "SKIPPED_MARKET_IN_PROGRESS", "reason": timing_msg}

    symbols_info = resolve_company_symbols_and_urls(company, features)
    nse_sym = mock_nse_symbol or symbols_info.get("nse_symbol")
    bse_code = mock_bse_code or symbols_info.get("bse_code")
    overview_url = symbols_info.get("overview_url")
    quote_url = symbols_info.get("quote_url")

    tier1_error: Optional[str] = None
    if mock_exchange_evidence_file is not None:
        try:
            res_tier1 = record_actual_from_evidence_file(
                company=company,
                source_url="https://www.nseindia.com/get-quote/equity/MOCK",
                evidence_file=mock_exchange_evidence_file,
                listing_price=float(issue_price * Decimal("1.25")),
                page_date=listing_date.isoformat(),
                company_quote=company,
                price_quote=f"Open {float(issue_price * Decimal('1.25')):.2f}",
                log_path=target_log,
            )
            return {"status": "RECORDED", "tier": "tier1", "data": res_tier1}
        except Exception as e:
            tier1_error = str(e)
    elif nse_sym or bse_code:
        official_url = f"https://www.nseindia.com/api/quote-equity?symbol={nse_sym}" if nse_sym else f"https://www.bseindia.com/stock-share-price/.../{bse_code}"
        try:
            r_check = guarded_get(
                official_url,
                headers=DEFAULT_HEADERS,
                timeout=8,
                allowed_hosts=OFFICIAL_EXCHANGE_HOSTS,
                getter=requests.get,
            )
            if r_check.status_code == 200:
                try:
                    data = r_check.json()
                    open_p = None
                    if isinstance(data, dict):
                        if "priceInfo" in data and "open" in data["priceInfo"]:
                            open_p = float(data["priceInfo"]["open"])
                        elif "data" in data and isinstance(data["data"], list) and data["data"]:
                            open_p = float(data["data"][0].get("open", 0))
                    if open_p and open_p > 0:
                        evidence_dir = ROOT_DIR / "data" / "evidence" / "actuals"
                        evidence_dir.mkdir(parents=True, exist_ok=True)
                        slug = re.sub(r"[^a-z0-9]+", "-", company.lower()).strip("-")
                        snap_p = write_immutable(
                            evidence_dir,
                            f"{listing_date.isoformat()}_{slug}_official_tier1",
                            ".json",
                            r_check.content,
                        )
                        open_dec = Decimal(str(open_p))
                        price_quote = f"Open {open_p:.2f}" if open_dec == Decimal(f"{open_p:.2f}") else f"Open {open_dec}"
                        company_quote = company
                        if isinstance(data, dict):
                            raw_text_cf = r_check.content.decode("utf-8", errors="replace").casefold()
                            if company.casefold() not in raw_text_cf:
                                cand_name = None
                                if isinstance(data.get("info"), dict) and data["info"].get("companyName"):
                                    cand_name = str(data["info"]["companyName"]).strip()
                                elif isinstance(data.get("data"), list) and data["data"] and isinstance(data["data"][0], dict):
                                    cand_name = str(data["data"][0].get("companyName") or "").strip() or None
                                if cand_name:
                                    norm_exp = re.sub(r"\b(limited|ltd|india|ipo)\b", "", company.lower()).split()
                                    norm_cand = re.sub(r"\b(limited|ltd|india|ipo)\b", "", cand_name.lower()).split()
                                    if norm_exp and norm_exp == norm_cand:
                                        company_quote = cand_name
                        res_tier1 = record_actual_from_evidence_file(
                            company=company,
                            source_url=official_url,
                            evidence_file=snap_p,
                            listing_price=open_p,
                            page_date=listing_date.isoformat(),
                            company_quote=company_quote,
                            price_quote=price_quote,
                            log_path=target_log,
                        )
                        return {"status": "RECORDED", "tier": "tier1", "data": res_tier1}
                    else:
                        tier1_error = f"Official exchange payload did not contain open price: {str(data)[:100]}"
                except Exception as parse_e:
                    tier1_error = f"Official exchange payload parsing failed: {parse_e}"
            else:
                tier1_error = f"Official exchange returned HTTP {r_check.status_code} (WAF / Access Control)"
        except NetworkGuardError as exc:
            logger.warning("Official exchange Tier 1 fetch blocked (%s): %s", official_url, exc)
            tier1_error = f"Official exchange connection blocked: {exc}"
        except Exception as exc:
            tier1_error = f"Official exchange connection failed: {exc}"
    else:
        tier1_error = f"Could not resolve NSE/BSE symbols for {company}"

    if not nse_sym and not bse_code:
        tier2_res = {
            "status": "SKIPPED_NO_MATCH",
            "reason": f"Could not resolve NSE/BSE symbols for {company}",
        }
    else:
        tier2_res = record_actual_from_tier2(
            company=company,
            listing_date=listing_date,
            issue_price=issue_price,
            nse_symbol=nse_sym,
            bse_code=bse_code,
            overview_url=overview_url,
            quote_url=quote_url,
            log_path=target_log,
            mock_yfinance_history=mock_yfinance_history,
            mock_second_source_text=mock_second_source_text,
        )
    if tier1_error and "manifest" in tier2_res:
        tier2_res["manifest"]["tier1_error"] = tier1_error

    # Pre-registered Divergence Arbitration (D-100, Phase 19 Workstream B):
    # When Tier 2 sources diverge beyond 1.0%, invoke arbitration
    if tier2_res.get("status") == "PENDING_REVIEW" and "diverge beyond 1.0%" in str(tier2_res.get("reason", "")) and overview_url:
        init_sources = []
        if nse_sym or bse_code:
            t_sym = f"{nse_sym}.NS" if nse_sym else f"{bse_code}.BO"
            # Try to get yfinance open if available
            yf_o, yf_e, yf_r = fetch_yfinance_first_session_open(t_sym, listing_date, mock_history=mock_yfinance_history)
            if yf_o is not None:
                yf_sv = make_yfinance_source_value(t_sym, listing_date, yf_o)
                yf_sv["url"] = f"https://finance.yahoo.com/quote/{t_sym}"
                yf_sv["raw_bytes"] = yf_r
                init_sources.append(yf_sv)
        pref_exch = "NSE" if (nse_sym and str(nse_sym).strip()) else "BSE"
        sec_o, sec_u, sec_e, sec_r = fetch_second_source_open(
            overview_url,
            quote_url,
            listing_date,
            mock_text=mock_second_source_text,
            preferred_exchange=pref_exch,
            nse_symbol=nse_sym,
            bse_code=bse_code,
        )
        if sec_o is not None or sec_r is not None:
            sec_sv = parse_source_value_metadata(
                sec_r or "",
                target_date=listing_date,
                publisher="Chittorgarh",
                extracted_price=sec_o,
                url=sec_u or overview_url,
                preferred_exchange=pref_exch,
                nse_symbol=nse_sym,
                bse_code=bse_code,
            )
            sec_sv["raw_bytes"] = sec_r
            init_sources.append(sec_sv)

        arb_res = record_actual_from_tier2_arbitrated(
            company=company,
            listing_date=listing_date,
            issue_price=issue_price,
            nse_symbol=nse_sym,
            bse_code=bse_code,
            overview_url=overview_url,
            quote_url=quote_url,
            log_path=target_log,
            initial_sources=init_sources,
            mock_additional_sources=mock_arbitration_sources,
        )
        if arb_res.get("status") == "RECORDED":
            if tier1_error and "manifest" in arb_res:
                arb_res["manifest"]["tier1_error"] = tier1_error
            return arb_res
        if arb_res.get("status") == "PENDING_REVIEW":
            tier2_res["reason"] = f"{tier2_res['reason']} (arbitration: {arb_res['reason']})"
            tier2_res["all_sources"] = arb_res.get("all_sources", init_sources)

    # Tier 2b fallback (D-096):
    # Evaluate same-day cutoff via injected current_dt; trigger on missing bar, empty history, yfinance errors, or unresolved symbols.
    st2 = tier2_res.get("status")
    r2 = str(tier2_res.get("reason", ""))
    tier2b_ready, _ = is_listing_ready_for_actuals(listing_date, current_dt=current_dt)
    tier2b_trigger = st2 in ("SKIPPED_NO_MATCH", "SKIPPED_FETCH_FAILED") and (
        "LISTING_DAY_BAR_MISSING" in r2
        or "returned empty" in r2.lower()
        or "yfinance fetch error" in r2.lower()
        or "could not resolve nse/bse symbols" in r2.lower()
    )

    prior_fetched_sources = list(tier2_res.get("fetched_sources") or [])
    if tier2b_trigger and tier2b_ready:
        extra_source_b_urls: list[str] = []
        raw_src_urls = features.get("source_urls") if isinstance(features.get("source_urls"), list) else []
        for u in raw_src_urls:
            u_str = str(u or "").strip()
            if not u_str:
                continue
            host = (urlsplit(u_str).hostname or "").lower()
            if host in ALLOWED_COLLECTOR_HOSTS and host not in (
                "www.chittorgarh.com",
                "www.nseindia.com",
                "api.bseindia.com",
            ):
                if u_str not in extra_source_b_urls:
                    extra_source_b_urls.append(u_str)

        tier2b_res = record_actual_from_tier2b(
            company=company,
            listing_date=listing_date,
            issue_price=issue_price,
            overview_url=overview_url,
            quote_url=quote_url,
            log_path=target_log,
            mock_source_a_text=mock_second_source_text,
            mock_source_b_text=mock_tier2b_source_b_text,
            mock_source_b_url=mock_tier2b_source_b_url,
            nse_symbol=nse_sym,
            bse_code=bse_code,
            preferred_exchange="NSE" if nse_sym else ("BSE" if bse_code else None),
            candidate_urls=extra_source_b_urls or None,
            current_dt=current_dt,
        )
        if tier2b_res.get("status") == "RECORDED":
            if tier1_error and "manifest" in tier2b_res:
                tier2b_res["manifest"]["tier1_error"] = tier1_error
            return tier2b_res

        t2b_reason = str(tier2b_res.get("reason", "")).strip()
        combined_reason = f"{r2}; Tier 2b fallback failed: {t2b_reason}" if r2 else t2b_reason
        tier2b_sources = list(tier2b_res.get("sources") or tier2b_res.get("all_sources") or [])
        merged_sources = list(tier2b_sources)
        for src in prior_fetched_sources:
            if src not in merged_sources:
                merged_sources.append(src)
        tier2_res = {
            **tier2b_res,
            "reason": combined_reason,
            "tier2_reason": r2,
            "tier2b_reason": t2b_reason,
            "sources": merged_sources,
            "all_sources": merged_sources,
        }

    # Persist divergence and pending evidence snapshots and manifests (D-104)
    final_status = tier2_res.get("status")
    if final_status != "RECORDED":
        cand_sources = (
            tier2_res.get("all_sources")
            or tier2_res.get("fetched_sources")
            or tier2_res.get("sources")
            or []
        )
        if not cand_sources and 'init_sources' in locals():
            cand_sources = init_sources
        if not cand_sources and 'tier2b_res' in locals() and tier2b_res.get("sources"):
            cand_sources = tier2b_res.get("sources")

        valid_sources = [s for s in cand_sources if s.get("raw_bytes") is not None or s.get("content") is not None]
        if valid_sources:
            pending_out = persist_pending_actuals_evidence(
                company=company,
                listing_date=listing_date,
                status=final_status,
                reason=tier2_res.get("reason", ""),
                sources=valid_sources,
            )
            tier2_res["pending_manifest"] = pending_out

    return tier2_res
