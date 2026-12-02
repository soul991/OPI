"""Offline regression tests for opi/actuals.py and opi/log.update_actual_outcome (no network)."""
import json
from datetime import datetime, timedelta
from decimal import Decimal

import pandas as pd
import pytest

import opi.actuals as actuals
import opi.log as oplog

COLS = ["scored_at", "company", "open_date", "close_date", "listing_date", "features_snapshot_json",
        "pred_gain_pct", "pred_prob_gt10", "gmp_pct_at_scoring", "actual_gain_pct", "status", "notes"]
URL = "https://www.nseindia.com/market-data/listing/test-co"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(actuals, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(oplog, "ROOT_DIR", tmp_path)
    listing = datetime.now(actuals.IST).date() - timedelta(days=1)
    log = tmp_path / "predictions" / "prediction_log.csv"
    log.parent.mkdir(parents=True)
    row = {c: "" for c in COLS}
    row.update(scored_at="2026-10-10T20:00:00+05:30", company="Test Co", listing_date=listing.isoformat(),
               features_snapshot_json=json.dumps({"issue_price": 100.0}), pred_gain_pct="10", status="FORWARD", notes="scored with final data")
    pd.DataFrame([row], columns=COLS).to_csv(log, index=False)
    html = (f"<html><body><p>Test Co Ltd</p><p>Open Price 125.50</p>"
            f"<p>Date {listing.strftime('%d-%b-%Y')}</p></body></html>").encode()
    monkeypatch.setattr(actuals, "_fetch_exchange_page", lambda url, **k: (url, html, "text/html"))
    return dict(root=tmp_path, log=log, listing=listing)


def call(env, **over):
    kw = dict(company="Test Co", source_url=URL, listing_price=125.5, page_date=env["listing"].isoformat(),
              company_quote="Test Co Ltd", price_quote="Open Price 125.50", log_path=env["log"])
    kw.update(over)
    return actuals.record_actual_from_exchange(**kw)


def evidence_files(env):
    d = env["root"] / "data" / "evidence" / "actuals"
    return list(d.glob("*")) if d.exists() else []


def test_success_records_gain_snapshot_and_manifest(env):
    out = call(env)
    assert out["computed_listing_gain_pct"] == 25.5
    df = pd.read_csv(env["log"])
    assert float(df.actual_gain_pct.iloc[0]) == 25.5
    assert URL in str(df.notes.iloc[0])
    assert len(evidence_files(env)) == 2  # html + json manifest


def test_rejects_non_official_url(env):
    with pytest.raises(actuals.ActualsEvidenceError):
        call(env, source_url="https://example.com/x")
    assert evidence_files(env) == []


@pytest.mark.parametrize("bad", ["http://www.nseindia.com/x", "https://nseindia.com.evil.com/x",
                                 "https://user:pw@www.nseindia.com/x", "https://www.nseindia.com:8443/x"])
def test_url_lookalikes_rejected(bad):
    assert not actuals.is_official_exchange_url(bad)


def test_future_listing_rejected(env):
    df = pd.read_csv(env["log"], dtype=str, keep_default_na=False)
    df["listing_date"] = (datetime.now(actuals.IST).date() + timedelta(days=3)).isoformat()
    df.to_csv(env["log"], index=False)
    with pytest.raises(actuals.ActualsEvidenceError):
        call(env, page_date=df.listing_date.iloc[0])


def test_wrong_page_date_rejected(env):
    with pytest.raises(actuals.ActualsEvidenceError):
        call(env, page_date=(env["listing"] - timedelta(days=1)).isoformat())


def test_price_not_on_page_rejected(env):
    with pytest.raises(actuals.ActualsEvidenceError):
        call(env, listing_price=130.0, price_quote="Open Price 130.00")
    assert evidence_files(env) == []  # nothing saved on failure


def test_quote_without_opening_label_rejected(env):
    with pytest.raises(actuals.ActualsEvidenceError):
        call(env, price_quote="Price 125.50")


def test_company_quote_missing_rejected(env):
    with pytest.raises(actuals.ActualsEvidenceError):
        call(env, company_quote="Other Co Ltd")


def test_no_overwrite_second_call(env):
    call(env)
    with pytest.raises(actuals.ActualsEvidenceError):
        call(env)


def test_tampered_snapshot_blocks_log_update(env):
    out = call(env)
    snap = env["root"] / out["snapshot_path"]
    df = pd.read_csv(env["log"]); df["actual_gain_pct"] = float("nan"); df.to_csv(env["log"], index=False)
    snap.write_bytes(snap.read_bytes() + b"<!-- tampered -->")
    ok, msg = oplog.update_actual_outcome(company="Test Co", listing_date=env["listing"].isoformat(),
                                          actual_listing_price=125.5, issue_price=100.0, source_url=URL,
                                          source_snapshot_path=out["snapshot_path"], log_path=env["log"])
    assert not ok


def test_direct_gain_entry_disabled(env):
    ok, _ = oplog.update_actual_outcome(company="Test Co", listing_date=env["listing"].isoformat(), actual_gain_pct=50.0,
                                        log_path=env["log"])
    assert not ok


def test_redirect_to_non_official_host_rejected(monkeypatch):
    class R:
        is_redirect = True; is_permanent_redirect = False; status_code = 302
        headers = {"Location": "https://evil.example.com/x"}
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr(actuals.requests, "get", lambda *a, **k: R())
    with pytest.raises(actuals.ActualsEvidenceError):
        actuals._fetch_exchange_page(URL)


def test_price_token_parsing():
    assert Decimal("1250.50") in actuals._decimal_price_tokens("Open Price Rs 1,250.50")
    assert Decimal("125.5") in actuals._decimal_price_tokens("Open Price 125.5")


def test_price_quote_mismatch_against_page_rejected(env):
    """If price_quote does not appear verbatim in the page, it must be rejected."""
    # env fixture page has 'Open Price 125.50', so passing 'Open 125.50' fails substring verification
    with pytest.raises(actuals.ActualsEvidenceError, match="Opening-price quote was not found in the fetched exchange page"):
        call(env, price_quote="Open 125.50")


def test_all_empty_notes_column_does_not_crash(env):
    """Robustness: a log whose notes column is entirely empty is read as float64 and string assignment can raise."""
    df = pd.read_csv(env["log"], dtype=str, keep_default_na=False)
    df["notes"] = ""
    df.to_csv(env["log"], index=False)
    call(env)  # must not raise TypeError


def test_open_label_accepted_when_present_on_page(env, monkeypatch):
    listing = env["listing"]
    html = (f"<html><body><p>Test Co Ltd</p><p>Open 125.50</p>"
            f"<p>Date {listing.strftime('%d-%b-%Y')}</p></body></html>").encode()
    monkeypatch.setattr(actuals, "_fetch_exchange_page", lambda url, **k: (url, html, "text/html"))
    out = call(env, price_quote="Open 125.50")
    assert out["computed_listing_gain_pct"] == 25.5


def test_evidence_file_success(env, tmp_path):
    listing = env["listing"]
    html_file = tmp_path / "saved_page.html"
    html_file.write_text(
        f"<html><body><p>Test Co Ltd</p><p>Open 125.50</p><p>Date {listing.strftime('%d-%b-%Y')}</p></body></html>",
        encoding="utf-8",
    )
    out = call(env, price_quote="Open 125.50", evidence_file=html_file)
    assert out["computed_listing_gain_pct"] == 25.5
    assert len(evidence_files(env)) == 2


def test_evidence_file_missing_rejected(env, tmp_path):
    missing = tmp_path / "nonexistent.html"
    with pytest.raises(actuals.ActualsEvidenceError, match="Evidence file does not exist"):
        call(env, evidence_file=missing)


# ==============================================================================
# Phase 29 Wave C (A05): SSRF / Redirect / Unsafe-Host Regression Tests
# ==============================================================================


class _FakeNetResp:
    """Minimal response double for guarded_get tests without real sockets."""

    def __init__(self, status_code=200, headers=None, content=b"", url="https://www.nseindia.com/"):
        self.status_code = status_code
        self.headers = headers or {}
        self.content = content
        self.url = url
        self.closed = False

    @property
    def text(self):
        return self.content.decode("utf-8", errors="replace")

    @property
    def is_redirect(self):
        return self.status_code in (301, 302, 303, 307, 308)

    @property
    def is_permanent_redirect(self):
        return self.status_code in (301, 308)

    def json(self):
        return json.loads(self.text)

    def close(self):
        self.closed = True

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
        return False


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://www.nseindia.com/api/quote-equity?symbol=TEST",
        "https://127.0.0.1/api/quote-equity?symbol=TEST",
        "https://169.254.169.254/latest/meta-data/",
        "https://[::1]/api/quote-equity",
        "https://www.chittorgarh.com/ipo/test/1/",  # collector host, not official exchange
        "https://sub.nseindia.com/api/quote-equity",  # subdomain not in OFFICIAL_EXCHANGE_HOSTS
        "https://evil.example.com/nse",
    ],
)
def test_fetch_exchange_page_rejects_unsafe_or_non_official_urls_without_fetch(monkeypatch, bad_url):
    called = []
    monkeypatch.setattr(actuals.requests, "get", lambda url, *a, **k: called.append(url))

    with pytest.raises(actuals.ActualsEvidenceError, match="source not permitted"):
        actuals._fetch_exchange_page(bad_url)

    assert called == []


@pytest.mark.parametrize(
    "redirect_target",
    [
        "https://127.0.0.1/internal",
        "http://169.254.169.254/latest/meta-data/",
        "https://www.chittorgarh.com/ipo/test/1/",
        "https://evil.example.com/steal",
    ],
)
def test_fetch_exchange_page_rejects_redirect_to_private_or_non_official_host(monkeypatch, redirect_target):
    fetched = []

    def fake_get(url, *a, **k):
        fetched.append(url)
        return _FakeNetResp(status_code=302, headers={"Location": redirect_target}, url=url)

    monkeypatch.setattr(actuals.requests, "get", fake_get)

    with pytest.raises(actuals.ActualsEvidenceError, match="source not permitted"):
        actuals._fetch_exchange_page(URL)

    assert fetched == [URL]


def test_fetch_exchange_page_blocks_private_dns_and_rebinding(monkeypatch):
    import socket as _socket

    called = []
    monkeypatch.setattr(actuals.requests, "get", lambda url, *a, **k: called.append(url))
    monkeypatch.setattr(
        _socket,
        "getaddrinfo",
        lambda *a, **k: [(_socket.AF_INET, _socket.SOCK_STREAM, _socket.IPPROTO_TCP, "", ("127.0.0.1", 443))],
    )

    with pytest.raises(actuals.ActualsEvidenceError, match="source not permitted"):
        actuals._fetch_exchange_page(URL)
    assert called == []

    # DNS rebinding: initial public IP, post-connect private IP
    dns_replies = iter([
        [(_socket.AF_INET, _socket.SOCK_STREAM, _socket.IPPROTO_TCP, "", ("93.184.216.34", 443))],
        [(_socket.AF_INET, _socket.SOCK_STREAM, _socket.IPPROTO_TCP, "", ("10.0.0.1", 443))],
    ])
    monkeypatch.setattr(_socket, "getaddrinfo", lambda *a, **k: next(dns_replies))
    resp = _FakeNetResp(status_code=200, headers={"Content-Type": "text/html"}, content=b"<html>ok</html>", url=URL)
    monkeypatch.setattr(actuals.requests, "get", lambda *a, **k: resp)

    with pytest.raises(actuals.ActualsEvidenceError, match="source not permitted"):
        actuals._fetch_exchange_page(URL)
    assert resp.closed is True


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://www.chittorgarh.com/ipo/test-co/1/",
        "https://127.0.0.1/admin",
        "https://169.254.169.254/latest/meta-data/",
        "https://evil.example.com/ipo/test-co/1/",
        "https://user:pass@www.chittorgarh.com/ipo/test-co/1/",
    ],
)
def test_resolve_company_symbols_rejects_unsafe_overview_url(monkeypatch, bad_url):
    called = []
    monkeypatch.setattr(actuals.requests, "get", lambda url, *a, **k: called.append(url))

    res = actuals.resolve_company_symbols_and_urls("Test Co", features={"overview_url": bad_url})

    assert called == []
    assert res["nse_symbol"] is None
    assert "source not permitted" in res.get("error", "")


def test_resolve_company_symbols_rejects_redirect_to_private_ip(monkeypatch):
    fetched = []

    def fake_get(url, *a, **k):
        fetched.append(url)
        return _FakeNetResp(status_code=302, headers={"Location": "https://127.0.0.1/secret"}, url=url)

    monkeypatch.setattr(actuals.requests, "get", fake_get)
    start_url = "https://www.chittorgarh.com/ipo/test-co/1/"

    res = actuals.resolve_company_symbols_and_urls("Test Co", features={"overview_url": start_url})

    assert fetched == [start_url]
    assert res["nse_symbol"] is None
    assert "source not permitted" in res.get("error", "")


def test_fetch_second_source_open_rejects_unsafe_urls_and_redirects(monkeypatch):
    from datetime import date as _date

    called = []
    monkeypatch.setattr(actuals.requests, "get", lambda url, *a, **k: called.append(url))

    # 1. Unsafe overview_url blocked before fetch
    val, used, err, raw = actuals.fetch_second_source_open(
        "https://169.254.169.254/latest/meta-data/",
        None,
        _date(2026, 10, 28),
    )
    assert called == []
    assert val is None and used is None and raw is None
    assert err is not None and "source not permitted" in err

    # 2. Redirect from overview_url to private IP blocked before 2nd hop
    def fake_redirect(url, *a, **k):
        called.append(url)
        return _FakeNetResp(status_code=302, headers={"Location": "http://127.0.0.1/admin"}, url=url)

    monkeypatch.setattr(actuals.requests, "get", fake_redirect)
    overview = "https://www.chittorgarh.com/ipo/test-co/1/"
    val, used, err, raw = actuals.fetch_second_source_open(overview, None, _date(2026, 10, 28))
    assert called == [overview]
    assert val is None and err is not None and "source not permitted" in err

    # 3. Valid overview without price + unsafe quote_url blocked before fetching quote_url
    called.clear()

    def fake_overview_no_price(url, *a, **k):
        called.append(url)
        return _FakeNetResp(status_code=200, content=b"<html><body>No open price</body></html>", url=url)

    monkeypatch.setattr(actuals.requests, "get", fake_overview_no_price)
    val, used, err, raw = actuals.fetch_second_source_open(
        overview,
        "https://evil.example.com/quote",
        _date(2026, 10, 28),
    )
    assert called == [overview]
    assert val is None and err is not None and "source not permitted" in err


def test_record_actual_from_tier2b_rejects_unsafe_url_and_redirect(tmp_path, monkeypatch):
    from datetime import date as _date

    monkeypatch.setattr(actuals, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(oplog, "ROOT_DIR", tmp_path)
    called = []
    monkeypatch.setattr(actuals.requests, "get", lambda url, *a, **k: called.append(url))

    res = actuals.record_actual_from_tier2b(
        company="Test Co",
        listing_date=_date(2026, 10, 28),
        issue_price=Decimal("100.0"),
        overview_url="https://www.chittorgarh.com/ipo/test-co/1/",
        mock_source_a_text="<html><body>Test Co 2026-10-28 <table><tr><td>Open</td><td>₹120.00</td></tr></table></body></html>",
        mock_source_b_url="http://127.0.0.1/internal",
        nse_symbol="TEST",
    )
    assert called == []
    assert res["status"] == "SKIPPED_TIER2B_UNAVAILABLE"
    assert "source not permitted" in res["reason"]

    # Redirect from Groww candidate to private IP
    def fake_groww_redirect(url, *a, **k):
        called.append(url)
        return _FakeNetResp(status_code=302, headers={"Location": "http://169.254.169.254/latest/meta-data/"}, url=url)

    monkeypatch.setattr(actuals.requests, "get", fake_groww_redirect)
    res_redir = actuals.record_actual_from_tier2b(
        company="Test Co",
        listing_date=_date(2026, 10, 28),
        issue_price=Decimal("100.0"),
        overview_url="https://www.chittorgarh.com/ipo/test-co/1/",
        mock_source_a_text="<html><body>Test Co 2026-10-28 <table><tr><td>Open</td><td>₹120.00</td></tr></table></body></html>",
        mock_source_b_url=None,
        nse_symbol="TEST",
    )
    assert all(u.startswith("https://groww.in/") for u in called)
    assert res_redir["status"] == "SKIPPED_TIER2B_UNAVAILABLE"
    assert "source not permitted" in res_redir["reason"]


def test_record_actual_from_tier2_arbitrated_rejects_unsafe_quote_and_redirect(tmp_path, monkeypatch):
    from datetime import date as _date

    monkeypatch.setattr(actuals, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(oplog, "ROOT_DIR", tmp_path)
    log = tmp_path / "predictions" / "prediction_log.csv"
    log.parent.mkdir(parents=True)
    row = {c: "" for c in COLS}
    row.update(
        scored_at="2026-10-25T20:00:00+05:30",
        company="Test Co",
        listing_date="2026-10-28",
        features_snapshot_json=json.dumps({"issue_price": 100.0}),
        pred_gain_pct="10",
        status="FORWARD",
        notes="",
    )
    pd.DataFrame([row], columns=COLS).to_csv(log, index=False)

    called = []

    def fake_get(url, *a, **k):
        called.append(url)
        return _FakeNetResp(status_code=302, headers={"Location": "https://10.0.0.1/steal"}, url=url)

    monkeypatch.setattr(actuals.requests, "get", fake_get)

    res = actuals.record_actual_from_tier2_arbitrated(
        company="Test Co",
        listing_date=_date(2026, 10, 28),
        issue_price=Decimal("100.0"),
        nse_symbol="TEST",
        bse_code=None,
        overview_url="https://www.chittorgarh.com/ipo/test-co/1/",
        quote_url="https://evil.example.com/quote",
        log_path=log,
        initial_sources=[
            {"publisher": "Yahoo Finance", "exchange": "NSE", "quantity": "open", "bar_date": "2026-10-28", "value": 120.0}
        ],
    )
    assert "https://evil.example.com/quote" not in called
    assert all(u.startswith("https://groww.in/") for u in called)
    assert res["status"] == "PENDING_REVIEW"
    assert "source not permitted" in res["reason"]


def test_execute_chain_tier1_blocks_redirect_to_non_official_or_private_host(env, monkeypatch):
    # Give the row an overview_url so Tier 2 records and surfaces manifest["tier1_error"]
    df = pd.read_csv(env["log"], dtype=str, keep_default_na=False)
    df.loc[0, "features_snapshot_json"] = json.dumps({
        "issue_price": 100.0,
        "overview_url": "https://www.chittorgarh.com/ipo/test-co/1/",
    })
    df.to_csv(env["log"], index=False)

    fetched = []

    def fake_get(url, *a, **k):
        fetched.append(url)
        if url.startswith("https://www.nseindia.com/"):
            return _FakeNetResp(status_code=302, headers={"Location": "https://www.chittorgarh.com/hijack"}, url=url)
        return _FakeNetResp(status_code=200, content=b"<html></html>", url=url)

    monkeypatch.setattr(actuals.requests, "get", fake_get)
    mock_hist = pd.DataFrame(
        [{"Open": 125.0, "High": 130.0, "Low": 120.0, "Close": 128.0, "Volume": 1000}],
        index=[pd.Timestamp(f"{env['listing'].isoformat()} 00:00:00+05:30")],
    )
    mock_sec = "<html><body><div class='nse'>NSE</div><table><tr><td>Open</td><td>125.00</td></tr></table></body></html>"

    res = actuals.execute_two_tier_outcome_chain(
        company="Test Co",
        log_path=env["log"],
        current_dt=datetime.combine(env["listing"] + timedelta(days=1), datetime.min.time(), tzinfo=actuals.IST),
        mock_yfinance_history=mock_hist,
        mock_second_source_text=mock_sec,
        mock_nse_symbol="TESTCO",
    )
    # Must fetch NSE URL once (not follow redirect to chittorgarh as Tier 1), reject via net_guard, and surface tier1_error
    nse_calls = [u for u in fetched if u.startswith("https://www.nseindia.com/")]
    assert len(nse_calls) == 1
    assert not any(u == "https://www.chittorgarh.com/hijack" for u in fetched)
    assert res["status"] == "RECORDED"
    assert "source not permitted" in res["manifest"]["tier1_error"]


def test_fetch_exchange_page_rejects_more_than_three_redirects(monkeypatch):
    """_fetch_exchange_page aligns MAX_REDIRECTS=3 with net_guard and rejects >3 redirects."""
    from opi.net_guard import NetworkGuardError

    assert actuals.MAX_REDIRECTS == 3

    # 3 redirects (4 total hops) on official host succeeds
    ok_hops = []

    def fake_get_three_redirects(url, *a, **k):
        ok_hops.append(url)
        idx = len(ok_hops)
        if idx <= 3:
            return _FakeNetResp(
                status_code=302,
                headers={"Location": f"https://www.nseindia.com/hop-{idx}"},
                url=url,
            )
        return _FakeNetResp(
            status_code=200,
            headers={"Content-Type": "text/html"},
            content=b"<html><body>ok</body></html>",
            url=url,
        )

    monkeypatch.setattr(actuals.requests, "get", fake_get_three_redirects)
    final_url, body, content_type = actuals._fetch_exchange_page(URL)
    assert len(ok_hops) == 4
    assert final_url == "https://www.nseindia.com/hop-3"
    assert body == b"<html><body>ok</body></html>"
    assert content_type == "text/html"

    # 4 redirects (>3) must be rejected cleanly with ActualsEvidenceError wrapping NetworkGuardError
    too_many_hops = []

    def fake_get_four_redirects(url, *a, **k):
        too_many_hops.append(url)
        return _FakeNetResp(
            status_code=302,
            headers={"Location": f"https://www.nseindia.com/loop-{len(too_many_hops)}"},
            url=url,
        )

    monkeypatch.setattr(actuals.requests, "get", fake_get_four_redirects)
    with pytest.raises(actuals.ActualsEvidenceError, match="redirect limit") as exc_info:
        actuals._fetch_exchange_page(URL)
    assert isinstance(exc_info.value.__cause__, NetworkGuardError)
    assert len(too_many_hops) == 4
