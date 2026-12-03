"""Central SSRF protection and DNS rebinding defense for outbound HTTP requests (A05)."""

from __future__ import annotations

from copy import copy
import inspect
import ipaddress
import socket
from typing import AbstractSet, Any, Dict, Optional
from unittest.mock import NonCallableMock, sentinel
from urllib.parse import urljoin, urlsplit

import requests

SAFE_UI_NET_ERROR = "source not permitted"

ALLOWED_COLLECTOR_HOSTS: frozenset[str] = frozenset({
    "www.chittorgarh.com",
    "www.investorgain.com",
    "www.nseindia.com",
    "api.bseindia.com",
    "groww.in",
    "api.moneycontrol.com",
})

ALLOWED_LLM_HOSTS: frozenset[str] = frozenset({
    "openrouter.ai",
    "generativelanguage.googleapis.com",
})

ALLOWED_RAW_DATA_HOSTS: frozenset[str] = frozenset({
    "raw.githubusercontent.com",
})

OFFICIAL_EXCHANGE_HOSTS: frozenset[str] = frozenset({
    "www.nseindia.com",
    "www.bseindia.com",
    "api.bseindia.com",
})

_REDIRECT_STATUS_CODES = frozenset({301, 302, 303, 307, 308})
_CGNAT_NETWORK = ipaddress.ip_network("100.64.0.0/10")


class NetworkGuardError(ValueError):
    """Raised when an outbound URL, DNS resolution, redirect, or response violates SSRF policy."""


def _is_ip_literal(host: str) -> bool:
    """Return True if host is an IPv4, IPv6, or legacy integer/hex/octal IP literal."""
    candidate = host.split("%", 1)[0]
    try:
        ipaddress.ip_address(candidate)
        return True
    except ValueError:
        pass
    try:
        socket.inet_aton(candidate)
        return True
    except OSError:
        return False


def validate_url(url: str, allowed_hosts: AbstractSet[str] = ALLOWED_COLLECTOR_HOSTS) -> str:
    """Validate URL scheme, authority, port, host allowlist, and reject IP literals/userinfo."""
    if not isinstance(url, str):
        raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: invalid URL type")
    raw_url = url.strip()
    if not raw_url:
        raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: empty URL")
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F or ch.isspace() for ch in raw_url):
        raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: invalid whitespace or control character in URL")

    try:
        parts = urlsplit(raw_url)
        port = parts.port
    except ValueError as exc:
        raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: malformed URL") from exc

    if parts.scheme.lower() != "https":
        raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: HTTPS scheme required")

    if not parts.netloc:
        raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: missing host")

    if "\\" in parts.netloc or "[" in parts.netloc or "]" in parts.netloc:
        raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: invalid authority syntax")

    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: userinfo not permitted")

    if parts.netloc.endswith(":") or port not in (None, 443):
        raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: non-default port not permitted")

    host = (parts.hostname or "").lower()
    if not host or host.endswith(".") or "%" in host:
        raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: invalid hostname")

    if _is_ip_literal(host):
        raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: IP-literal hosts not permitted")

    normalized_allowed = {h.lower() for h in allowed_hosts}
    if host not in normalized_allowed:
        raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: host not in allowlist")

    return raw_url


def _assert_public_ip(addr: ipaddress.IPv4Address | ipaddress.IPv6Address) -> None:
    """Reject any non-global, private, loopback, link-local, CGNAT, reserved, multicast, or unspecified IP."""
    if (
        not addr.is_global
        or addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_reserved
        or addr.is_multicast
        or addr.is_unspecified
    ):
        raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: non-public IP address rejected")

    if addr.version == 4 and addr in _CGNAT_NETWORK:
        raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: CGNAT IP address rejected")

    if addr.version == 6:
        mapped = getattr(addr, "ipv4_mapped", None)
        if mapped is not None:
            _assert_public_ip(mapped)
        sixtofour = getattr(addr, "sixtofour", None)
        if sixtofour is not None:
            _assert_public_ip(sixtofour)
        teredo = getattr(addr, "teredo", None)
        if teredo is not None:
            _assert_public_ip(teredo[0])
            _assert_public_ip(teredo[1])


def resolve_and_validate_host(host: str, port: int = 443) -> frozenset[str]:
    """Resolve host via getaddrinfo and ensure every returned IP (and ipv4_mapped) is strictly public."""
    if not isinstance(host, str) or not host.strip():
        raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: empty host")

    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: DNS resolution failed") from exc

    if not infos:
        raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: DNS returned no records")

    validated_ips: list[str] = []
    for entry in infos:
        sockaddr = entry[4] if len(entry) >= 5 else None
        if not sockaddr or not isinstance(sockaddr[0], str):
            raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: invalid DNS sockaddr")
        ip_str = sockaddr[0]
        if "%" in ip_str:
            raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: scoped IP address rejected")
        try:
            addr = ipaddress.ip_address(ip_str)
        except ValueError as exc:
            raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: unparseable IP address") from exc
        _assert_public_ip(addr)
        validated_ips.append(str(addr))

    return frozenset(validated_ips)


class _PinnedHTTPSAdapter(requests.adapters.HTTPAdapter):
    """Use a numeric pool destination while authenticating the original DNS name."""

    def __init__(self, address: str):
        self.address = address
        super().__init__()

    def get_connection_with_tls_context(self, request, verify, proxies=None, cert=None):
        host_params, tls = self.build_connection_pool_key_attributes(request, verify, cert)
        hostname = urlsplit(request.url).hostname
        tls.update(server_hostname=hostname, assert_hostname=hostname)
        request.headers["Host"] = hostname
        host_params["host"] = self.address
        return self.poolmanager.connection_from_host(**host_params, pool_kwargs=tls)


def _request_to_validated_ip(method, url, addresses, session, fetch, kwargs):
    # Injectable transports are used by offline collectors and fixtures. All real
    # requests entry points use a dedicated pool for this hop (including POST).
    if fetch not in (requests.api.get, requests.api.post) and getattr(
        fetch, "__func__", None
    ) not in (requests.Session.get, requests.Session.post):
        return fetch(url, **kwargs)
    with requests.Session() as pinned:
        pinned.trust_env = False
        if session is not None:
            pinned.headers.update(session.headers)
            pinned.cookies.update(session.cookies)
            pinned.auth, pinned.cert, pinned.verify = session.auth, session.cert, session.verify
            pinned.params = copy(session.params)
        address = min(addresses, key=lambda ip: (ipaddress.ip_address(ip).version, ip))
        pinned.mount("https://", _PinnedHTTPSAdapter(address))
        response = pinned.request(method, url, **kwargs)
        if session is not None:
            session.cookies.update(pinned.cookies)
        return response


def _safe_close(resp: Any) -> None:
    close_fn = getattr(resp, "close", None)
    if callable(close_fn):
        try:
            close_fn()
        except Exception:
            pass


def _build_call_kwargs(
    fetch_fn: Any,
    *,
    headers: Optional[Dict[str, str]],
    timeout: Any,
    extra_kwargs: Dict[str, Any],
    want_stream: bool,
) -> Dict[str, Any]:
    """Build safe kwargs for fetch_fn, honoring legacy test doubles that lack **kwargs."""
    call_kwargs = dict(extra_kwargs)
    call_kwargs.pop("allow_redirects", None)
    call_kwargs.pop("stream", None)
    if headers is not None:
        call_kwargs["headers"] = headers
    if timeout is not None:
        call_kwargs["timeout"] = timeout

    accepts_redirects = True
    accepts_stream = True
    target_fn = fetch_fn
    if isinstance(fetch_fn, NonCallableMock) and callable(getattr(fetch_fn, "side_effect", None)):
        target_fn = fetch_fn.side_effect
    try:
        sig = inspect.signature(target_fn)
        params = sig.parameters
        has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
        accepts_redirects = has_var_kw or "allow_redirects" in params
        accepts_stream = has_var_kw or "stream" in params
    except (ValueError, TypeError):
        pass

    if accepts_redirects:
        call_kwargs["allow_redirects"] = False
    if want_stream and accepts_stream:
        call_kwargs["stream"] = True
    return call_kwargs


def _verify_post_connect_dns(host: str, port: int, initial_ips: frozenset[str], resp: Any) -> None:
    """Re-resolve host immediately after connect and verify peer IP to mitigate DNS rebinding."""
    try:
        after_ips = resolve_and_validate_host(host, port=port)
    except NetworkGuardError:
        _safe_close(resp)
        raise

    if not set(after_ips).issubset(set(initial_ips)):
        _safe_close(resp)
        raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: DNS rebinding detected")

    if not isinstance(resp, NonCallableMock):
        raw_obj = getattr(resp, "raw", None)
        conn_obj = getattr(raw_obj, "_connection", None)
        sock_obj = getattr(conn_obj, "sock", None)
        getpeer = getattr(sock_obj, "getpeername", None)
        if callable(getpeer):
            try:
                peer = getpeer()
            except Exception:
                peer = None
            if isinstance(peer, tuple) and peer and isinstance(peer[0], str):
                peer_ip_raw = peer[0].split("%", 1)[0]
                try:
                    peer_addr = ipaddress.ip_address(peer_ip_raw)
                    _assert_public_ip(peer_addr)
                except (ValueError, NetworkGuardError) as exc:
                    _safe_close(resp)
                    raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: unsafe peer IP") from exc
                if str(peer_addr) not in initial_ips:
                    _safe_close(resp)
                    raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: peer IP mismatch")


def _should_stream_iter_content(resp: Any) -> bool:
    iter_fn = getattr(resp, "iter_content", None)
    if not callable(iter_fn):
        return False
    if not isinstance(resp, NonCallableMock):
        return True
    has_configured_rv = getattr(iter_fn, "_mock_return_value", sentinel.DEFAULT) is not sentinel.DEFAULT
    has_configured_se = getattr(iter_fn, "_mock_side_effect", None) is not None
    return has_configured_rv or has_configured_se


def _enforce_response_size(resp: Any, max_bytes: int) -> None:
    """Enforce Content-Length and streamed/in-memory body cap up to max_bytes."""
    resp_headers = getattr(resp, "headers", None)
    if resp_headers is not None and not isinstance(resp_headers, NonCallableMock) and hasattr(resp_headers, "get"):
        raw_cl = resp_headers.get("Content-Length")
        if raw_cl is None:
            raw_cl = resp_headers.get("content-length")
        if isinstance(raw_cl, (int, str)) and not isinstance(raw_cl, bool):
            try:
                cl_val = int(str(raw_cl).strip())
            except ValueError as exc:
                _safe_close(resp)
                raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: invalid Content-Length") from exc
            if cl_val < 0 or cl_val > max_bytes:
                _safe_close(resp)
                raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: response exceeds max_bytes")

    if _should_stream_iter_content(resp):
        chunks: list[bytes] = []
        total = 0
        try:
            for chunk in resp.iter_content(chunk_size=65536):
                if not chunk:
                    continue
                chunk_bytes = chunk.encode("utf-8", errors="replace") if isinstance(chunk, str) else bytes(chunk)
                total += len(chunk_bytes)
                if total > max_bytes:
                    _safe_close(resp)
                    raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: response exceeds max_bytes")
                chunks.append(chunk_bytes)
        finally:
            _safe_close(resp)
        body = b"".join(chunks)
        if not isinstance(resp, NonCallableMock) and hasattr(resp, "_content"):
            resp._content = body
            if hasattr(resp, "_content_consumed"):
                resp._content_consumed = True
        return

    raw_content = getattr(resp, "content", None)
    if isinstance(raw_content, (bytes, bytearray)):
        if len(raw_content) > max_bytes:
            _safe_close(resp)
            raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: response exceeds max_bytes")
        return

    raw_text = getattr(resp, "text", None)
    if isinstance(raw_text, str):
        if len(raw_text.encode("utf-8", errors="replace")) > max_bytes:
            _safe_close(resp)
            raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: response exceeds max_bytes")


def guarded_get(
    url: str,
    *,
    headers: Optional[Dict[str, str]] = None,
    timeout: Any = 15,
    max_redirects: int = 3,
    max_bytes: int = 10 * 1024 * 1024,
    allowed_hosts: AbstractSet[str] = ALLOWED_COLLECTOR_HOSTS,
    session: Any = None,
    getter: Any = None,
    **kwargs: Any,
) -> Any:
    """Perform an SSRF-hardened HTTP GET with per-hop validation, DNS rebinding check, and byte cap."""
    fetch_fn = getter or (session.get if session is not None else requests.get)
    current_url = url

    for hop in range(max_redirects + 1):
        validated_url = validate_url(current_url, allowed_hosts=allowed_hosts)
        parts = urlsplit(validated_url)
        host = (parts.hostname or "").lower()
        port = parts.port or 443
        initial_ips = resolve_and_validate_host(host, port=port)

        call_kwargs = _build_call_kwargs(
            fetch_fn,
            headers=headers,
            timeout=timeout,
            extra_kwargs=kwargs,
            want_stream=True,
        )
        resp = _request_to_validated_ip("GET", validated_url, initial_ips, session, fetch_fn, call_kwargs)
        _verify_post_connect_dns(host, port, initial_ips, resp)

        status_code = getattr(resp, "status_code", None)
        if isinstance(status_code, int) and status_code in _REDIRECT_STATUS_CODES:
            _safe_close(resp)
            if hop >= max_redirects:
                raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: redirect limit exceeded")
            resp_headers = getattr(resp, "headers", None)
            loc = None
            if resp_headers is not None and not isinstance(resp_headers, NonCallableMock) and hasattr(resp_headers, "get"):
                loc = resp_headers.get("Location") or resp_headers.get("location")
            if not isinstance(loc, str) or not loc.strip():
                raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: redirect missing Location")
            current_url = urljoin(validated_url, loc.strip())
            continue

        _enforce_response_size(resp, max_bytes)
        return resp

    raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: redirect limit exceeded")


def guarded_post(
    url: str,
    *,
    headers: Optional[Dict[str, str]] = None,
    timeout: Any = 30,
    max_bytes: int = 10 * 1024 * 1024,
    allowed_hosts: AbstractSet[str] = ALLOWED_LLM_HOSTS,
    session: Any = None,
    poster: Any = None,
    **kwargs: Any,
) -> Any:
    """Perform an SSRF-hardened HTTP POST (no redirects) with DNS rebinding and byte-cap checks."""
    post_fn = poster or (session.post if session is not None else requests.post)
    validated_url = validate_url(url, allowed_hosts=allowed_hosts)
    parts = urlsplit(validated_url)
    host = (parts.hostname or "").lower()
    port = parts.port or 443
    initial_ips = resolve_and_validate_host(host, port=port)

    call_kwargs = _build_call_kwargs(
        post_fn,
        headers=headers,
        timeout=timeout,
        extra_kwargs=kwargs,
        want_stream=True,
    )
    resp = _request_to_validated_ip("POST", validated_url, initial_ips, session, post_fn, call_kwargs)
    _verify_post_connect_dns(host, port, initial_ips, resp)

    status_code = getattr(resp, "status_code", None)
    if isinstance(status_code, int) and status_code in _REDIRECT_STATUS_CODES:
        _safe_close(resp)
        raise NetworkGuardError(f"{SAFE_UI_NET_ERROR}: POST redirects not permitted")

    _enforce_response_size(resp, max_bytes)
    return resp
