"""Comprehensive SSRF and DNS rebinding defense tests for opi.net_guard (A05)."""

from __future__ import annotations

import socket
from unittest.mock import MagicMock

import pytest
import requests

from opi.net_guard import (
    ALLOWED_COLLECTOR_HOSTS,
    ALLOWED_LLM_HOSTS,
    OFFICIAL_EXCHANGE_HOSTS,
    SAFE_UI_NET_ERROR,
    NetworkGuardError,
    guarded_get,
    resolve_and_validate_host,
    validate_url,
)


def _gai_records(*ips_and_families):
    """Build synthetic socket.getaddrinfo result tuples."""
    out = []
    for ip, fam in ips_and_families:
        sockaddr = (ip, 443) if fam == socket.AF_INET else (ip, 443, 0, 0)
        out.append((fam, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", sockaddr))
    return out


class _StreamResp:
    """Custom streaming response test double mimicking requests.Response."""

    def __init__(self, status_code=200, headers=None, chunks=None, url="https://www.chittorgarh.com/ipo/test/1/"):
        self.status_code = status_code
        self.headers = headers or {}
        self._chunks = list(chunks or [b"<html>ok</html>"])
        self.url = url
        self.closed = False
        self.iter_called = False
        self._content = None
        self._content_consumed = False

    def iter_content(self, chunk_size=65536):
        self.iter_called = True
        for c in self._chunks:
            yield c

    @property
    def content(self):
        return self._content if self._content is not None else b"".join(self._chunks)

    @property
    def text(self):
        return self.content.decode("utf-8", errors="replace")

    def close(self):
        self.closed = True


class _FakeRespNoIter:
    """Minimal offline response double lacking iter_content, headers, and close."""

    def __init__(self, text, status_code=200):
        self.text = text
        self.status_code = status_code


def test_allowed_collector_hosts_strict():
    expected = frozenset({
        "www.chittorgarh.com",
        "www.investorgain.com",
        "www.nseindia.com",
        "api.bseindia.com",
        "groww.in",
        "api.moneycontrol.com",
    })
    assert ALLOWED_COLLECTOR_HOSTS == expected
    for forbidden in (
        "example.com",
        "mock.chittorgarh.com",
        "chittorgarh.com",
        "investorgain.com",
        "nseindia.com",
        "www.bseindia.com",
        "bseindia.com",
        "www.groww.in",
        "www.moneycontrol.com",
        "moneycontrol.com",
        "finance.yahoo.com",
        "query1.finance.yahoo.com",
        "query2.finance.yahoo.com",
        "raw.githubusercontent.com",
        "openrouter.ai",
    ):
        assert forbidden not in ALLOWED_COLLECTOR_HOSTS
    assert OFFICIAL_EXCHANGE_HOSTS == frozenset({
        "www.nseindia.com",
        "www.bseindia.com",
        "api.bseindia.com",
    })
    for forbidden_exch in ("nseindia.com", "bseindia.com", "www.chittorgarh.com", "groww.in"):
        assert forbidden_exch not in OFFICIAL_EXCHANGE_HOSTS
    assert ALLOWED_LLM_HOSTS == frozenset({"openrouter.ai", "generativelanguage.googleapis.com"})
    assert SAFE_UI_NET_ERROR == "source not permitted"


@pytest.mark.parametrize("url", [
    "https://www.chittorgarh.com/ipo/test/1/",
    "https://www.chittorgarh.com:443/ipo/test/1/",
    "HTTPS://WWW.INVESTORGAIN.COM/gmp/test/2/",
    "https://www.nseindia.com/api/quote-equity?symbol=TCS",
    "https://api.bseindia.com/BseIndiaAPI/api/StockReachGraph/w",
    "https://groww.in/blog/test",
    "https://api.moneycontrol.com/mcapi/v1/ipo/get-listed-ipo",
])
def test_validate_url_accepts_allowlisted_https(url):
    assert validate_url(url) == url


@pytest.mark.parametrize("bad_url", [
    "",
    "   ",
    "http://www.chittorgarh.com/ipo/test/1/",
    "file" + ":///etc/passwd",
    "ftp://www.chittorgarh.com/file",
    "javascript:alert(1)",
    "https:///path-without-host",
    "https://user:pass@www.chittorgarh.com/ipo/1/",
    "https://user@www.chittorgarh.com/ipo/1/",
    "https://@www.chittorgarh.com/ipo/1/",
    "https://www.chittorgarh.com:8443/ipo/1/",
    "https://www.chittorgarh.com:8080/ipo/1/",
    "https://www.chittorgarh.com:80/ipo/1/",
    "https://www.chittorgarh.com:/ipo/1/",
    "https://www.chittorgarh.com:abc/ipo/1/",
    "https://www.chittorgarh.com./ipo/1/",
    "https://127.0.0.1/admin",
    "https://169.254.169.254/latest/meta-data/",
    "https://[::1]/",
    "https://[::ffff:127.0.0.1]/",
    "https://93.184.216.34/",
    "https://example.com/overview",
    "https://chittorgarh.com/ipo/test/1/",
    "https://investorgain.com/gmp/test/2/",
    "https://www.groww.in/blog/test",
    "https://www.moneycontrol.com/ipo",
    "https://mock.chittorgarh.com/ipo",
    "https://evil.chittorgarh.com/ipo",
    "https://chittorgarh.com.evil.com/ipo",
    "https://finance.yahoo.com/quote/TCS.NS",
    "https://www.chittorgarh.com\\@evil.com/",
    "https://www.chittorgarh.com/\nInjected",
])
def test_validate_url_rejects_unsafe_urls(bad_url):
    with pytest.raises(NetworkGuardError):
        validate_url(bad_url)


def test_validate_url_rejects_ip_literal_even_with_custom_allowlist():
    with pytest.raises(NetworkGuardError):
        validate_url("https://93.184.216.34/path", allowed_hosts=frozenset({"93.184.216.34"}))
    with pytest.raises(NetworkGuardError):
        validate_url("https://[::1]/path", allowed_hosts=frozenset({"::1"}))


@pytest.mark.parametrize("bad_ip,fam", [
    ("127.0.0.1", socket.AF_INET),
    ("10.0.0.1", socket.AF_INET),
    ("172.16.0.5", socket.AF_INET),
    ("192.168.1.10", socket.AF_INET),
    ("169.254.169.254", socket.AF_INET),
    ("100.64.0.1", socket.AF_INET),
    ("100.127.255.254", socket.AF_INET),
    ("0.0.0.0", socket.AF_INET),
    ("224.0.0.1", socket.AF_INET),
    ("240.0.0.1", socket.AF_INET),
    ("::1", socket.AF_INET6),
    ("::", socket.AF_INET6),
    ("fc00::1", socket.AF_INET6),
    ("fd12:3456:789a::1", socket.AF_INET6),
    ("fe80::1", socket.AF_INET6),
    ("ff02::1", socket.AF_INET6),
    ("::ffff:127.0.0.1", socket.AF_INET6),
    ("::ffff:169.254.169.254", socket.AF_INET6),
    ("::ffff:10.0.0.1", socket.AF_INET6),
    ("::ffff:100.64.0.1", socket.AF_INET6),
])
def test_resolve_and_validate_host_blocks_non_public_ips(monkeypatch, bad_ip, fam):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **kw: _gai_records((bad_ip, fam)))
    with pytest.raises(NetworkGuardError):
        resolve_and_validate_host("www.chittorgarh.com")


def test_resolve_and_validate_host_blocks_mixed_public_and_private_records(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **kw: _gai_records(
            ("93.184.216.34", socket.AF_INET),
            ("127.0.0.1", socket.AF_INET),
        ),
    )
    with pytest.raises(NetworkGuardError):
        resolve_and_validate_host("www.chittorgarh.com")


def test_resolve_and_validate_host_handles_empty_and_gaierror(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **kw: [])
    with pytest.raises(NetworkGuardError):
        resolve_and_validate_host("www.chittorgarh.com")

    def raise_gai(*a, **kw):
        raise socket.gaierror("Name or service not known")

    monkeypatch.setattr(socket, "getaddrinfo", raise_gai)
    with pytest.raises(NetworkGuardError):
        resolve_and_validate_host("www.chittorgarh.com")


def test_resolve_and_validate_host_accepts_public_ips(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **kw: _gai_records(
            ("93.184.216.34", socket.AF_INET),
            ("2606:2800:220:1:248:1893:25c8:1946", socket.AF_INET6),
        ),
    )
    ips = resolve_and_validate_host("www.chittorgarh.com")
    assert set(ips) == {"93.184.216.34", "2606:2800:220:1:248:1893:25c8:1946"}


def test_guarded_get_dns_rebinding_loopback_after_fetch(monkeypatch):
    calls = iter([
        _gai_records(("93.184.216.34", socket.AF_INET)),
        _gai_records(("127.0.0.1", socket.AF_INET)),
    ])
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **kw: next(calls))
    resp = _StreamResp(status_code=200, chunks=[b"secret"])

    with pytest.raises(NetworkGuardError):
        guarded_get("https://www.chittorgarh.com/ipo/test/1/", getter=lambda *a, **kw: resp)

    assert resp.closed is True
    assert resp.iter_called is False


def test_guarded_get_dns_rebinding_different_public_ip_after_fetch(monkeypatch):
    calls = iter([
        _gai_records(("93.184.216.34", socket.AF_INET)),
        _gai_records(("1.1.1.1", socket.AF_INET)),
    ])
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **kw: next(calls))
    resp = _StreamResp(status_code=200, chunks=[b"secret"])

    with pytest.raises(NetworkGuardError):
        guarded_get("https://www.chittorgarh.com/ipo/test/1/", getter=lambda *a, **kw: resp)

    assert resp.closed is True
    assert resp.iter_called is False


def test_guarded_get_allows_subset_after_ips_and_reads_stream(monkeypatch):
    calls = iter([
        _gai_records(("93.184.216.34", socket.AF_INET), ("1.1.1.1", socket.AF_INET)),
        _gai_records(("93.184.216.34", socket.AF_INET)),
    ])
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **kw: next(calls))
    seen_kwargs = {}

    def fake_get(url, **kw):
        seen_kwargs.update(kw)
        return _StreamResp(status_code=200, chunks=[b"hello ", b"world"])

    resp = guarded_get("https://www.chittorgarh.com/ipo/test/1/", timeout=9, getter=fake_get)
    assert seen_kwargs["allow_redirects"] is False
    assert seen_kwargs["stream"] is True
    assert seen_kwargs["timeout"] == 9
    assert resp.text == "hello world"
    assert resp.closed is True


def test_guarded_get_redirects_valid_up_to_3_and_blocks_exceeding_or_evil():
    hop_urls = []

    def fake_redirect_ok(url, **kw):
        hop_urls.append(url)
        idx = len(hop_urls)
        if idx <= 3:
            return _StreamResp(
                status_code=302,
                headers={"Location": f"/ipo/hop-{idx}/"},
                url=url,
            )
        return _StreamResp(status_code=200, chunks=[b"final"], url=url)

    resp = guarded_get("https://www.chittorgarh.com/ipo/start/", max_redirects=3, getter=fake_redirect_ok)
    assert resp.text == "final"
    assert len(hop_urls) == 4

    # 4 redirects exceeds max_redirects=3
    def fake_too_many(url, **kw):
        return _StreamResp(status_code=302, headers={"Location": "https://www.chittorgarh.com/loop"})

    with pytest.raises(NetworkGuardError):
        guarded_get("https://www.chittorgarh.com/ipo/start/", max_redirects=3, getter=fake_too_many)

    # Redirect to unallowlisted host must fail before second hop is fetched
    fetched = []

    def fake_evil_redirect(url, **kw):
        fetched.append(url)
        return _StreamResp(status_code=302, headers={"Location": "https://evil.example.com/steal"})

    with pytest.raises(NetworkGuardError):
        guarded_get("https://www.chittorgarh.com/ipo/start/", getter=fake_evil_redirect)
    assert fetched == ["https://www.chittorgarh.com/ipo/start/"]

    # Redirect to metadata IP must fail
    def fake_meta_redirect(url, **kw):
        return _StreamResp(status_code=301, headers={"Location": "http://169.254.169.254/latest/meta-data/"})

    with pytest.raises(NetworkGuardError):
        guarded_get("https://www.chittorgarh.com/ipo/start/", getter=fake_meta_redirect)


def test_guarded_get_ignores_magicmock_is_redirect_when_200():
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.text = "<html>ok</html>"
    assert bool(mock_resp.is_redirect) is True

    resp = guarded_get("https://www.chittorgarh.com/ipo/test/1/", getter=lambda *a, **kw: mock_resp)
    assert resp.text == "<html>ok</html>"


def test_guarded_get_enforces_max_bytes_header_stream_and_fake_resp():
    # 1. Content-Length header over cap
    r_hdr = _StreamResp(status_code=200, headers={"Content-Length": "100"}, chunks=[b"x" * 10])
    with pytest.raises(NetworkGuardError):
        guarded_get("https://www.chittorgarh.com/ipo/test/1/", max_bytes=50, getter=lambda *a, **kw: r_hdr)
    assert r_hdr.closed is True
    assert r_hdr.iter_called is False

    # 2. Streamed chunks exceed cap
    r_stream = _StreamResp(status_code=200, chunks=[b"a" * 30, b"b" * 30])
    with pytest.raises(NetworkGuardError):
        guarded_get("https://www.chittorgarh.com/ipo/test/1/", max_bytes=50, getter=lambda *a, **kw: r_stream)
    assert r_stream.closed is True

    # 3. Simple _FakeResp without iter_content exceeding cap
    r_fake = _FakeRespNoIter("z" * 100, status_code=200)
    with pytest.raises(NetworkGuardError):
        guarded_get("https://www.chittorgarh.com/ipo/test/1/", max_bytes=50, getter=lambda *a, **kw: r_fake)


def test_guarded_get_uses_session_and_llm_hosts():
    sess = requests.Session()
    seen = []

    def fake_session_get(url, **kw):
        seen.append(url)
        return _StreamResp(status_code=200, chunks=[b"{}"], url=url)

    sess.get = fake_session_get
    r = guarded_get("https://openrouter.ai/api/v1/models", allowed_hosts=ALLOWED_LLM_HOSTS, session=sess)
    assert r.text == "{}"
    assert seen == ["https://openrouter.ai/api/v1/models"]


def test_conftest_getaddrinfo_quarantine_behavior():
    res = socket.getaddrinfo("www.chittorgarh.com", 443, type=socket.SOCK_STREAM)
    assert res[0][4][:2] == ("93.184.216.34", 443)

    res_llm = socket.getaddrinfo("openrouter.ai", 443, type=socket.SOCK_STREAM)
    assert res_llm[0][4][:2] == ("93.184.216.34", 443)

    with pytest.raises(RuntimeError, match="NETWORK QUARANTINE VIOLATION"):
        socket.getaddrinfo("unmocked-host.example.com", 443, type=socket.SOCK_STREAM)


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_transport_pins_address_after_validation(monkeypatch, method):
    from requests import Response
    from opi import net_guard

    host = "openrouter.ai"
    approved = "93.184.216.34"
    answers = iter([frozenset({approved}), frozenset({"1.1.1.1"})])
    monkeypatch.setattr(net_guard, "resolve_and_validate_host", lambda *a, **k: next(answers))
    destinations = []

    def inspect_transport(adapter, request, **kwargs):
        pool = adapter.get_connection_with_tls_context(request, verify=True)
        destinations.append((pool.host, pool.conn_kw["server_hostname"], pool.assert_hostname,
                             request.headers["Host"]))
        response = Response()
        response.status_code = 200
        response._content = b""
        response._content_consumed = True
        return response

    monkeypatch.setattr(net_guard._PinnedHTTPSAdapter, "send", inspect_transport)
    monkeypatch.setattr(requests, method.lower(), getattr(requests.api, method.lower()))
    call = net_guard.guarded_post if method == "POST" else net_guard.guarded_get
    with pytest.raises(net_guard.NetworkGuardError, match="rebinding"):
        call(f"https://{host}/", allowed_hosts={host})
    assert destinations == [(approved, host, host, host)]
