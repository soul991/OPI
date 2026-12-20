"""Close-keyed offer evidence. A listing revision must not move the data cutoff."""
from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import date, datetime, time
from decimal import Decimal
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from opi import ingest
from opi.actuals import write_immutable, write_manifest_revision
from opi.net_guard import OFFICIAL_EXCHANGE_HOSTS, guarded_get
from opi.validate import IST

FIELDS = ("issue_size_cr", "lot_size")
_ISSUERS = {
    "sillverton industries": "www.sillvertonindustries.com",
    "svatantra microfin": "www.svatantramicrofin.com",
}
_NUMBER = r"(?:[1-9]\d{0,2}(?:,\d{3})+|[1-9]\d?(?:,\d{2})+,\d{3}|[1-9]\d*)"


def issuer_key(company):
    name = " ".join(company.casefold().split())
    name = re.sub(r" (?:ltd\.?|limited)$", "", name)
    return "sillverton industries" if name == "silverton industries" else name


def cutoff(closing):
    return datetime.combine(date.fromisoformat(closing), time(18), tzinfo=IST)


def _source(company, url):
    parts = urlsplit(url)
    if parts.scheme != "https":
        return None
    issuer_host = _ISSUERS.get(issuer_key(company))
    if parts.netloc in OFFICIAL_EXCHANGE_HOSTS or (issuer_host and parts.netloc in {issuer_host, issuer_host.removeprefix("www.")}):
        return "official"
    if parts.netloc == "www.chittorgarh.com" and re.fullmatch(r"/ipo/[\w-]+/\d+/?", parts.path):
        if issuer_host:
            slug = parts.path.split("/")[2].removesuffix("-ipo").replace("-", " ")
            if issuer_key(slug) != issuer_key(company):
                return None
        return "overview"
    return None


def _value(label, text):
    if label in {"lot size", "minimum bid lot", "bid lot", "minimum lot size"}:
        match = re.fullmatch(rf"({_NUMBER}) (?:equity )?shares", text, re.I)
        if match:
            return "lot_size", int(match[1].replace(",", ""))
    if label in {"issue size", "total issue size", "total offer size"}:
        match = re.fullmatch(rf"(?:₹|rs\.?|inr)\s*({_NUMBER}(?:\.\d+)?)\s*(cr\.?|crores?|million)", text, re.I)
        if match:
            amount = Decimal(match[1].replace(",", ""))
            crore = float(amount / 10 if match[2].lower() == "million" else amount)
            if math.isfinite(crore) and crore > 0:
                return "issue_size_cr", crore
    return None


def _merge(values, key, value):
    if values.setdefault(key, value) != value:
        raise ingest.IngestionError(f"Conflicting offer evidence for {key}")


def extract(html, company, closing, official=False):
    """Read only labelled terms for this issuer and offer, never share counts or components."""
    soup = BeautifulSoup(html, "html.parser")
    headings = soup.select("h1")
    heading = headings[0].get_text(" ", strip=True) if len(headings) == 1 else ""
    if not heading or issuer_key(re.sub(r" IPO$", "", heading, flags=re.I)) != issuer_key(company):
        raise ingest.IngestionError("Offer issuer mismatch or ambiguous heading")
    pairs = []
    for item in soup.select(".ipo-stats .ipo-stat"):
        label, value = item.select_one(".ipo-stat__label"), item.select_one(".ipo-stat__value")
        if label and value:
            pairs.append((label, value))
    for row in soup.select("tr"):
        cells = row.find_all(["th", "td"], recursive=False)
        if len(cells) == 2:
            pairs.append(cells)
    terms, dates, published = {}, set(), set()
    for label, value in pairs:
        key = label.get_text(" ", strip=True).lower().rstrip(":")
        text = " ".join(value.stripped_strings)
        if key in {"issue close date", "bid closing date", "ipo close date", "close date"}:
            dates.add(text)
        if key in {"publication date", "document date", "date of issue notice"}:
            published.add(text)
        parsed = _value(key, text)
        if parsed:
            _merge(terms, *parsed)
    if not official:
        for p in soup.select("p"):
            dates.update(re.findall(r"\b(?:will close|closes|closed) on (?:\w{3}, )?(\w{3} \d{1,2}, \d{4})",
                                    p.get_text(" ", strip=True), re.I))
    def iso(text):
        for fmt in ("%Y-%m-%d", "%b %d, %Y", "%d-%b-%Y", "%d %B %Y"):
            try:
                return datetime.strptime(text, fmt).date().isoformat()
            except ValueError:
                continue
        raise ingest.IngestionError("Invalid offer document date")

    if {iso(d) for d in dates} != {closing}:
        raise ingest.IngestionError("Missing or conflicting offer close date")
    if official and len(published) != 1:
        raise ingest.IngestionError("Missing or conflicting official document date")
    return terms, iso(next(iter(published))) if official else None


def _directory():
    return ingest.ROOT_DIR / "data" / "evidence" / "offer_terms"


def _stem(company, closing):
    return f"{closing}_{ingest.slugify(issuer_key(company))}"


def _save(company, closing, url, html, observed):
    source = _source(company, url)
    if not source or observed.tzinfo is None or observed >= cutoff(closing) or datetime.now(IST) >= cutoff(closing):
        return
    terms, published = extract(html, company, closing, source == "official")
    if not terms or (published and published > observed.astimezone(IST).date().isoformat()):
        return
    raw = html.encode()
    stem = _stem(company, closing) + "_" + ingest.url_cache_hash(url)
    path = write_immutable(_directory(), stem, ".html", raw)
    manifest = dict(company=company, close_date=closing, requested_url=url, final_url=url,
                    accessed_at=observed.isoformat(), published_on=published, source=source,
                    content_sha256=hashlib.sha256(raw).hexdigest(), snapshot_file=path.name,
                    fields=terms, parser_version="offer-1")
    # Keep the first acquisition of identical bytes, including across retries.
    if not any(_directory().glob(path.stem + ".manifest.*.json")):
        write_manifest_revision(_directory(), path.stem, manifest)


def capture(company, closing, overview_url):
    """Collect during bidding even if discovery has no listing date yet."""
    if _source(company, overview_url) != "overview" or datetime.now(IST) >= cutoff(closing):
        return
    html, final = ingest._fetch_live_html_with_meta(overview_url)
    observed = datetime.now(IST)
    if ingest.normalize_url(final) != ingest.normalize_url(overview_url):
        raise ingest.IngestionError("Unexpected offer redirect")
    links = [a["href"] for a in BeautifulSoup(html, "html.parser").select("a[href]")
             if _source(company, a["href"]) == "official"
             and re.search(r"price band|offer document|issue details|prospectus|\bRHP\b", a.get_text(" ", strip=True), re.I)]
    for url in list(dict.fromkeys(links))[:2]:
        try:
            response = guarded_get(url, allowed_hosts={urlsplit(url).netloc}, max_redirects=0, timeout=8)
            if response.status_code == 200 and "html" in response.headers.get("Content-Type", ""):
                _save(company, closing, url, response.text, datetime.now(IST))
        except Exception as exc:
            print(f"Official offer document unavailable ({type(exc).__name__})")
    _save(company, closing, overview_url, html, observed)


def reconcile(company, closing, overview_url, live_html):
    """Replay immutable sources. Post-close pages can veto, never populate, terms."""
    values, sources = {}, {}
    prefix = _stem(company, closing)
    for receipt in sorted(_directory().glob(prefix + "_*.manifest.*.json")):
        m = json.loads(receipt.read_text(encoding="utf-8"))
        url = m["requested_url"]
        source = _source(company, url)
        acquired = datetime.fromisoformat(m["accessed_at"])
        written = datetime.fromisoformat(m["written_at"])
        if (not source or m["source"] != source or m["final_url"] != url
                or (source == "overview" and ingest.normalize_url(url) != ingest.normalize_url(overview_url))
                or issuer_key(m["company"]) != issuer_key(company) or m["close_date"] != closing
                or m["snapshot_sha256"] != m["content_sha256"]
                or acquired.tzinfo is None or written.tzinfo is None or acquired > written
                or written >= cutoff(closing) or written > datetime.now(IST)):
            raise ingest.IngestionError("Invalid offer provenance or acquisition time")
        expected = f"{prefix}_{ingest.url_cache_hash(url)}.{m['content_sha256'][:16]}.html"
        path = receipt.with_name(receipt.name.split(".manifest.")[0] + ".html")
        if (path.name != expected or m["snapshot_file"] != expected or path.is_symlink()
                or receipt.is_symlink() or m["parser_version"] != "offer-1"):
            raise ingest.IngestionError("Invalid offer evidence path")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != m["content_sha256"]:
            raise ingest.IngestionError("Invalid offer evidence digest")
        terms, published = extract(raw.decode("utf-8"), company, closing, source == "official")
        if (terms != m["fields"] or published != m["published_on"]
                or (published and published > acquired.astimezone(IST).date().isoformat())):
            raise ingest.IngestionError("Offer manifest mismatch")
        for field, value in terms.items():
            _merge(values, field, value)
            if field not in sources or source == "official":
                sources[field] = m
    if values:
        if _source(company, overview_url) != "overview":
            raise ingest.IngestionError("Unexpected overview source")
        live, _ = extract(live_html, company, closing)
        for field in values.keys() & live.keys():
            _merge(values, field, live[field])
    return values, sources
