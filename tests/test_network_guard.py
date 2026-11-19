"""tests/test_network_guard.py - Verification tests for Phase 26 Part 5 test network guard."""

import socket
import subprocess
import urllib.request
import pytest
import requests


def test_unmocked_requests_get_raises_runtime_error():
    """Part 5: Unmocked requests.get must raise RuntimeError naming the target URL."""
    target_url = "https://unmocked-api.example.com/test-endpoint"
    with pytest.raises(RuntimeError) as exc_info:
        requests.get(target_url)
    err_msg = str(exc_info.value)
    assert "Unmocked outbound network call intercepted" in err_msg
    assert target_url in err_msg


def test_unmocked_requests_post_raises_runtime_error():
    """Part 5: Unmocked requests.post must raise RuntimeError naming the target URL."""
    target_url = "https://unmocked-api.example.com/submit-data"
    with pytest.raises(RuntimeError) as exc_info:
        requests.post(target_url, json={"data": 123})
    err_msg = str(exc_info.value)
    assert "Unmocked outbound network call intercepted" in err_msg
    assert target_url in err_msg


def test_unmocked_urllib_urlopen_raises_runtime_error():
    """Part 5: Unmocked urllib.request.urlopen must raise RuntimeError naming the target URL."""
    target_url = "https://unmocked-service.example.org/feed"
    with pytest.raises(RuntimeError) as exc_info:
        urllib.request.urlopen(target_url)
    err_msg = str(exc_info.value)
    assert "Unmocked outbound network call intercepted" in err_msg
    assert target_url in err_msg


def test_unmocked_socket_create_connection_raises_runtime_error():
    """Part 5: socket.create_connection must raise RuntimeError naming the address."""
    addr = ("unmocked-host.example.com", 443)
    with pytest.raises(RuntimeError) as exc_info:
        socket.create_connection(addr)
    err_msg = str(exc_info.value)
    assert "Unmocked socket connection intercepted" in err_msg
    assert "unmocked-host.example.com" in err_msg


def test_subprocess_curl_blocked_in_tests():
    """Part 5: subprocess calls to curl must raise RuntimeError."""
    with pytest.raises(RuntimeError) as exc_info:
        subprocess.run(["curl", "-s", "https://example.com"])
    err_msg = str(exc_info.value)
    assert "Subprocess call to 'curl' blocked in tests" in err_msg


def test_subprocess_gh_blocked_in_tests():
    """Part 5: subprocess calls to gh must raise RuntimeError."""
    with pytest.raises(RuntimeError) as exc_info:
        subprocess.run(["gh", "workflow", "list"])
    err_msg = str(exc_info.value)
    assert "Subprocess call to 'gh' blocked in tests" in err_msg
