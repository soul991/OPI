"""tests/conftest.py - Global test fixtures and network quarantine.

Guarantees:
1. OPI_ENV is set to "test" for all test runs.
2. Unmocked live network requests (requests.get/post/request, urllib.request.urlopen)
   are intercepted and raise RuntimeError with a clear message naming the URL.
3. Socket connections (socket.create_connection) and subprocess calls to curl and gh
   are intercepted and raise RuntimeError.
"""

from __future__ import annotations

from telegram_samples import SAMPLE_TOKEN

import os
import socket
import subprocess
from pathlib import Path
import pytest


def _is_blocked_cmd(cmd) -> str | None:
    if isinstance(cmd, (list, tuple)) and cmd:
        prog = Path(str(cmd[0])).name.lower()
        if prog in ("curl", "gh"):
            return prog
    elif isinstance(cmd, str):
        tokens = cmd.strip().split()
        if tokens and Path(tokens[0]).name.lower() in ("curl", "gh"):
            return Path(tokens[0]).name.lower()
    return None


@pytest.fixture(autouse=True)
def enforce_test_env_and_network_quarantine(monkeypatch):
    """Enforce OPI_ENV='test' and guard against unmocked outbound network requests."""
    monkeypatch.setenv("OPI_ENV", "test")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", SAMPLE_TOKEN)
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "123456789")

    # 1. Guard requests
    try:
        import requests

        def safe_requests_get(url, *args, **kwargs):
            raise RuntimeError(f"Unmocked outbound network call intercepted: requests.get({url})")

        def safe_requests_post(url, *args, **kwargs):
            raise RuntimeError(f"Unmocked outbound network call intercepted: requests.post({url})")

        def safe_requests_request(method, url, *args, **kwargs):
            raise RuntimeError(f"Unmocked outbound network call intercepted: requests.request({method}, {url})")

        monkeypatch.setattr(requests, "get", safe_requests_get)
        monkeypatch.setattr(requests, "post", safe_requests_post)
        monkeypatch.setattr(requests, "request", safe_requests_request)
    except ImportError:
        pass

    # 2. Guard urllib.request
    try:
        import urllib.request

        def safe_urlopen(req, *args, **kwargs):
            target = req.full_url if hasattr(req, "full_url") else str(req)
            raise RuntimeError(f"Unmocked outbound network call intercepted: urllib.request.urlopen({target})")

        monkeypatch.setattr(urllib.request, "urlopen", safe_urlopen)
    except ImportError:
        pass

    # 3. Guard socket.create_connection & socket.getaddrinfo
    def safe_create_connection(address, *args, **kwargs):
        raise RuntimeError(f"Unmocked socket connection intercepted: socket.create_connection({address})")

    monkeypatch.setattr(socket, "create_connection", safe_create_connection)

    from opi.net_guard import ALLOWED_COLLECTOR_HOSTS, ALLOWED_LLM_HOSTS

    allowed_dns_hosts = ALLOWED_COLLECTOR_HOSTS | ALLOWED_LLM_HOSTS

    def safe_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        norm_host = host.lower().strip() if isinstance(host, str) else ""
        if norm_host in allowed_dns_hosts:
            try:
                resolved_port = int(port) if port not in (None, "") else 0
            except (TypeError, ValueError):
                resolved_port = 0
            return [
                (
                    socket.AF_INET,
                    socket.SOCK_STREAM,
                    socket.IPPROTO_TCP,
                    "",
                    ("93.184.216.34", resolved_port),
                )
            ]
        raise RuntimeError(
            f"NETWORK QUARANTINE VIOLATION: Unmocked socket.getaddrinfo({host!r}, {port!r})"
        )

    monkeypatch.setattr(socket, "getaddrinfo", safe_getaddrinfo)

    # 4. Guard subprocess calls to curl and gh
    orig_run = subprocess.run
    orig_popen = subprocess.Popen
    orig_call = subprocess.call
    orig_check_call = subprocess.check_call
    orig_check_output = subprocess.check_output

    def safe_subprocess_run(cmd, *args, **kwargs):
        prog = _is_blocked_cmd(cmd)
        if prog:
            raise RuntimeError(f"Subprocess call to '{prog}' blocked in tests: {cmd}")
        return orig_run(cmd, *args, **kwargs)

    def safe_subprocess_popen(cmd, *args, **kwargs):
        prog = _is_blocked_cmd(cmd)
        if prog:
            raise RuntimeError(f"Subprocess call to '{prog}' blocked in tests: {cmd}")
        return orig_popen(cmd, *args, **kwargs)

    def safe_subprocess_call(cmd, *args, **kwargs):
        prog = _is_blocked_cmd(cmd)
        if prog:
            raise RuntimeError(f"Subprocess call to '{prog}' blocked in tests: {cmd}")
        return orig_call(cmd, *args, **kwargs)

    def safe_subprocess_check_call(cmd, *args, **kwargs):
        prog = _is_blocked_cmd(cmd)
        if prog:
            raise RuntimeError(f"Subprocess call to '{prog}' blocked in tests: {cmd}")
        return orig_check_call(cmd, *args, **kwargs)

    def safe_subprocess_check_output(cmd, *args, **kwargs):
        prog = _is_blocked_cmd(cmd)
        if prog:
            raise RuntimeError(f"Subprocess call to '{prog}' blocked in tests: {cmd}")
        return orig_check_output(cmd, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", safe_subprocess_run)
    monkeypatch.setattr(subprocess, "Popen", safe_subprocess_popen)
    monkeypatch.setattr(subprocess, "call", safe_subprocess_call)
    monkeypatch.setattr(subprocess, "check_call", safe_subprocess_check_call)
    monkeypatch.setattr(subprocess, "check_output", safe_subprocess_check_output)


@pytest.fixture
def listing_evidence(tmp_path, monkeypatch):
    """Create an actual locally verifiable opening in an isolated evidence root."""
    import hashlib
    import re
    from opi import stage_listing
    from opi.actuals import write_immutable, write_manifest_revision

    monkeypatch.setattr(stage_listing, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(stage_listing, "RUN_LOG_PATH", tmp_path / "run_log.csv")

    def write(company, listing_date, opening):
        directory = tmp_path / "data/evidence/actuals"
        directory.mkdir(parents=True, exist_ok=True)
        stem = listing_date + "_" + re.sub("[^a-z0-9]+", "-", company.lower()).strip("-")
        raw = f"{company} {listing_date} NSE opening price {opening}".encode()
        snapshot = write_immutable(directory, stem, ".txt", raw)
        write_manifest_revision(directory, stem, {
            "company": company, "listing_date": listing_date, "official_opening_price": opening,
            "verification_status": "VERIFIED_IN_SNAPSHOT", "exchange_used": "NSE",
            "snapshot_file": snapshot.name, "snapshot_sha256": hashlib.sha256(raw).hexdigest(),
        })
        return snapshot

    return write


@pytest.fixture
def synthetic_verified_cohort(monkeypatch):
    """Isolate downstream model tests from real IPO dates and evidence files."""
    import csv
    from opi import retrain
    from opi.discover import normalize_company_name

    def verified(*args, prediction_log=None):
        if prediction_log is None:
            return {}
        with prediction_log.open(newline="") as stream:
            return {(retrain._parse_iso_date(r["listing_date"]), normalize_company_name(r["company"])):
                    float(r["actual_gain_pct"]) for r in csv.DictReader(stream)
                    if r["status"] == "FORWARD" and r["actual_gain_pct"]}

    monkeypatch.setattr(retrain, "require_verified_cohort", verified)
    monkeypatch.setattr("scripts.retrain_challenger.require_verified_cohort", verified)


@pytest.fixture
def ist_today():
    """Snapshot the same Indian business date used by the app and daily runner."""
    from datetime import date
    from opi.discover import get_today_ist

    return date.fromisoformat(get_today_ist())


@pytest.fixture
def fixed_utc_now(monkeypatch):
    """Freeze timestamp-based freshness checks across the UTC/IST date boundary."""
    import datetime as dt

    instant = dt.datetime(2026, 12, 4, 19, tzinfo=dt.timezone.utc)

    class FixedDateTime(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            if tz is None:
                return instant.astimezone().replace(tzinfo=None)
            return instant.astimezone(tz)

    monkeypatch.setattr(dt, "datetime", FixedDateTime)
    return instant
