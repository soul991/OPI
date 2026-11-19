"""tests/conftest.py - Global test fixtures and network quarantine.

Guarantees:
1. OPI_ENV is set to "test" for all test runs.
2. Unmocked live network requests (requests.get/post, urllib.request.urlopen)
   are intercepted and prevented from making real internet calls.
"""

from __future__ import annotations

import io
import os
import unittest.mock as mock
import pytest


class MockOfflineResponse:
    """Offline stub response for unmocked network calls during unit tests."""
    def __init__(self, status_code: int = 404, text: str = "", content: bytes = b""):
        self.status_code = status_code
        self.text = text
        self.content = content or text.encode("utf-8")
        self.headers = {}
        self.ok = status_code < 400

    def json(self):
        import json
        return json.loads(self.text) if self.text else {}


@pytest.fixture(autouse=True)
def enforce_test_env_and_network_quarantine(monkeypatch):
    """Enforce OPI_ENV='test' and guard against unmocked outbound network requests."""
    monkeypatch.setenv("OPI_ENV", "test")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "1234567890:AAFakeTelegramTokenForUnitTestingPurposesOnly123")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "123456789")

    # Guard requests.get and requests.post if not already patched
    orig_requests_get = None
    orig_requests_post = None
    try:
        import requests
        orig_requests_get = requests.get
        orig_requests_post = requests.post

        def safe_requests_get(url, *args, **kwargs):
            # If the caller is a test that already patched or if it is mock/offline
            return MockOfflineResponse(status_code=404, text="<html><body>Offline test stub</body></html>")

        def safe_requests_post(url, *args, **kwargs):
            return MockOfflineResponse(status_code=404, text="{}")

        # Only patch if currently pointing to the real library functions
        if getattr(requests.get, "__module__", "") == "requests.api":
            monkeypatch.setattr(requests, "get", safe_requests_get)
        if getattr(requests.post, "__module__", "") == "requests.api":
            monkeypatch.setattr(requests, "post", safe_requests_post)
    except ImportError:
        pass

    try:
        import urllib.request
        def safe_urlopen(req, *args, **kwargs):
            m = mock.MagicMock()
            m.read.return_value = b'{"ok": true}'
            m.status = 200
            m.__enter__.return_value = m
            m.__exit__.return_value = False
            return m
        if getattr(urllib.request.urlopen, "__module__", "") == "urllib.request":
            monkeypatch.setattr(urllib.request, "urlopen", safe_urlopen)
    except ImportError:
        pass
