"""tests/test_catalyst.py - Unit test suite for Zoho Catalyst trigger function (WS-G, D-121).

Tests:
1. determine_stage with explicit arguments and time-of-day IST clock fallbacks.
2. dispatch_github_workflow HTTP 204 success and request payload structure.
3. dispatch_github_workflow retries with exponential backoff on HTTP 500.
4. dispatch_github_workflow final failure triggering direct fallback Telegram alert.
5. sanitize_text secret masking for PATs, bot tokens, and sensitive error strings.
6. handler execution with mocked Catalyst Cron details and Context objects.
7. handler execution with mocked Catalyst Basic I/O objects.
"""
from datetime import datetime, timezone, timedelta
import json
import os
from unittest.mock import MagicMock, patch
import urllib.error

import pytest

from catalyst.opi_trigger.main import (
    determine_stage,
    dispatch_github_workflow,
    get_secret,
    handler,
    sanitize_text,
    send_telegram_fallback,
    IST,
)


def test_determine_stage_explicit():
    assert determine_stage("announce") == "announce"
    assert determine_stage("ANNOUNCE") == "announce"
    assert determine_stage("preview") == "preview"
    assert determine_stage("listing") == "listing"
    # Invalid explicit string falls back to clock
    t = datetime(2026, 11, 14, 11, 45, tzinfo=IST)
    assert determine_stage("invalid_stage", now=t) == "preview"


def test_determine_stage_by_ist_clock():
    # 09:00 IST -> announce
    t_0900 = datetime(2026, 11, 14, 9, 0, tzinfo=IST)
    assert determine_stage(now=t_0900) == "announce"

    # 20:00 IST -> announce
    t_2000 = datetime(2026, 11, 14, 20, 0, tzinfo=IST)
    assert determine_stage(now=t_2000) == "announce"

    # 11:45 IST -> preview
    t_1145 = datetime(2026, 11, 14, 11, 45, tzinfo=IST)
    assert determine_stage(now=t_1145) == "preview"

    # 11:30 IST -> listing
    t_1130 = datetime(2026, 11, 14, 11, 30, tzinfo=IST)
    assert determine_stage(now=t_1130) == "listing"

    # 16:30 IST -> listing
    t_1630 = datetime(2026, 11, 14, 16, 30, tzinfo=IST)
    assert determine_stage(now=t_1630) == "listing"


def test_sanitize_text_redacts_tokens():
    raw_token = "1234567890:AAGM8X-6T_FakeDummyTokenForTesting12345"
    pat = "ghp_FakeTokenForUnitTestingPurposesOnly12345"
    text = f"Error connecting with token {raw_token} and PAT {pat} to server"
    sanitized = sanitize_text(text, [raw_token, pat])
    assert raw_token not in sanitized
    assert pat not in sanitized
    assert "[REDACTED" in sanitized


def test_catalyst_sanitize_url_token_without_explicit_token():
    """H-5: Verify regex matches tokens inside URLs like /bot<token>/ without explicit list."""
    url = "https://api.telegram.org/bot987654321:AAFakeTestToken1234567890abcdefghijkl/sendMessage?chat_id=123"
    sanitized = sanitize_text(url)
    assert "987654321:AAFakeTestToken1234567890abcdefghijkl" not in sanitized
    assert "bot[REDACTED_TOKEN]/sendMessage" in sanitized


def _make_mock_response(status=204):
    resp = MagicMock()
    resp.status = status
    resp.code = status
    resp.__enter__.return_value = resp
    return resp


def test_dispatch_github_workflow_success_204():
    mock_resp = _make_mock_response(204)

    with patch("urllib.request.urlopen", return_value=mock_resp) as mock_urlopen:
        res = dispatch_github_workflow(stage="preview", dry_run=True, dispatch_token="dummy_token")
        assert res["success"] is True
        assert res["status"] == 204
        assert res["attempts"] == 1
        assert res["stage"] == "preview"

        mock_urlopen.assert_called_once()
        req = mock_urlopen.call_args[0][0]
        assert req.get_method() == "POST"
        assert req.headers["Authorization"] == "Bearer dummy_token"
        assert req.headers["Accept"] == "application/vnd.github+json"
        body = json.loads(req.data.decode("utf-8"))
        assert body["ref"] == "main"
        assert body["inputs"]["stage"] == "preview"
        assert body["inputs"]["dry_run"] == "true"


def test_dispatch_github_workflow_retry_and_recover():
    fail_resp = urllib.error.HTTPError(
        url="http://mock", code=500, msg="Internal Server Error", hdrs={}, fp=MagicMock(read=lambda: b"Server error")
    )
    success_resp = _make_mock_response(204)

    with patch("urllib.request.urlopen", side_effect=[fail_resp, success_resp]) as mock_urlopen, \
         patch("time.sleep") as mock_sleep:
        res = dispatch_github_workflow(stage="announce", dry_run=False, max_retries=2, dispatch_token="dummy_token")
        assert res["success"] is True
        assert res["status"] == 204
        assert res["attempts"] == 2
        mock_sleep.assert_called_once_with(1.0)
        assert mock_urlopen.call_count == 2


def test_dispatch_github_workflow_exhausted_retries_calls_fallback():
    fail_resp = urllib.error.HTTPError(
        url="http://mock", code=502, msg="Bad Gateway", hdrs={}, fp=MagicMock(read=lambda: b"Bad Gateway")
    )

    with patch("urllib.request.urlopen", side_effect=[fail_resp, fail_resp, fail_resp]), \
         patch("time.sleep"), \
         patch("catalyst.opi_trigger.main.send_telegram_fallback") as mock_fallback:
        res = dispatch_github_workflow(stage="listing", dry_run=False, max_retries=2, dispatch_token="dummy_token")
        assert res["success"] is False
        assert res["status"] == 502
        assert res["attempts"] == 3
        mock_fallback.assert_called_once()
        call_stage, call_err = mock_fallback.call_args[0][0], mock_fallback.call_args[0][1]
        assert call_stage == "listing"
        assert "HTTP 502" in call_err


def test_send_telegram_fallback():
    mock_resp = _make_mock_response(200)

    env = {
        "TELEGRAM_BOT_TOKEN": "1234567890:AAGM8X-6T_FakeDummyTokenForTesting12345",
        "TELEGRAM_CHAT_ID": "2006803662"
    }
    with patch.dict(os.environ, env, clear=True), \
         patch("urllib.request.urlopen", return_value=mock_resp) as mock_urlopen:
        ok = send_telegram_fallback("preview", "Simulated GitHub dispatch outage", status_code=503)
        assert ok is True
        mock_urlopen.assert_called_once()
        req = mock_urlopen.call_args[0][0]
        assert "api.telegram.org" in req.full_url
        body = json.loads(req.data.decode("utf-8"))
        assert body["chat_id"] == "2006803662"
        assert "preview" in body["text"]
        assert "503" in body["text"]


def test_handler_with_cron_details_mock():
    class MockCronDetails:
        def get_cron_param(self, k):
            return "preview" if k == "stage" else "true"

    cron_mock = MockCronDetails()
    context_mock = MagicMock()
    mock_resp = _make_mock_response(204)

    with patch("urllib.request.urlopen", return_value=mock_resp), \
         patch.dict(os.environ, {"GITHUB_DISPATCH_TOKEN": "dummy_token"}, clear=True):
        res = handler(cron_mock, context_mock)
        assert res["success"] is True
        assert res["stage"] == "preview"
        context_mock.close_with_success.assert_called_once()


def test_handler_with_cron_details_mock_failure():
    class MockCronDetails:
        def get_cron_param(self, k):
            return "preview" if k == "stage" else "true"

    cron_mock = MockCronDetails()
    context_mock = MagicMock()
    fail_resp = urllib.error.HTTPError(
        url="http://mock", code=500, msg="Server Error", hdrs={}, fp=MagicMock(read=lambda: b"Server error")
    )

    with patch("urllib.request.urlopen", side_effect=[fail_resp, fail_resp, fail_resp]), \
         patch("time.sleep"), \
         patch("catalyst.opi_trigger.main.send_telegram_fallback"), \
         patch.dict(os.environ, {"GITHUB_DISPATCH_TOKEN": "dummy_token"}, clear=True):
        res = handler(cron_mock, context_mock)
        assert res["success"] is False
        context_mock.close_with_failure.assert_called_once()


def test_handler_with_basicio_mock():
    class MockBasicIO:
        def __init__(self):
            self.written = []
        def get_argument(self, k):
            return "announce" if k == "stage" else None
        def write(self, s):
            self.written.append(s)

    basicio_mock = MockBasicIO()
    context_mock = MagicMock()
    mock_resp = _make_mock_response(204)

    with patch("urllib.request.urlopen", return_value=mock_resp), \
         patch.dict(os.environ, {"GITHUB_DISPATCH_TOKEN": "dummy_token"}, clear=True):
        res = handler(context_mock, basicio_mock)
        assert res["success"] is True
        assert res["stage"] == "announce"
        assert len(basicio_mock.written) == 1
        written = json.loads(basicio_mock.written[0])
        assert written["success"] is True


def test_catalyst_config_valid_stack():
    """Verify catalyst-config.json specifies a valid stack recognized by Catalyst CLI/API (python_3_11)."""
    from pathlib import Path
    config_path = Path(__file__).resolve().parents[1] / "catalyst" / "opi_trigger" / "catalyst-config.json"
    assert config_path.exists(), f"{config_path} does not exist"

    with open(config_path, "r", encoding="utf-8") as f:
        config = json.load(f)

    stack = config.get("deployment", {}).get("stack")
    valid_stacks = {
        "python3_9", "python3_10", "python3_11", "python3_12", "python3_13",
        "python_3_9", "python_3_10", "python_3_11", "python_3_12", "python_3_13",
    }
    assert stack in valid_stacks, (
        f"catalyst-config.json stack '{stack}' is invalid. "
        f"Must be one of {sorted(valid_stacks)}. Dotted versions like 'python3.10' are rejected by Catalyst CLI."
    )
    assert stack in ("python_3_11", "python3_11"), f"Expected Python 3.11 stack identifier, found '{stack}'"

    main_entry = config.get("execution", {}).get("main")
    assert main_entry == "main.py", f"Expected main entry 'main.py', found '{main_entry}'"
    main_file = config_path.parent / main_entry
    assert main_file.exists(), f"Entrypoint {main_file} does not exist"

    req_file = config_path.parent / "requirements.txt"
    assert req_file.exists(), f"Requirements file {req_file} does not exist"


def test_handler_with_job_request_mock():
    """Verify handler correctly parses params and closes context for Job functions."""
    class MockJobRequest:
        def __init__(self, params):
            self._params = params

        def get_all_job_params(self):
            return self._params

        def get_job_param(self, k):
            return self._params[k]

    job_req = MockJobRequest({"stage": "listing", "dry_run": False})
    context_mock = MagicMock()
    mock_resp = _make_mock_response(204)

    with patch("urllib.request.urlopen", return_value=mock_resp), \
         patch.dict(os.environ, {"GITHUB_DISPATCH_TOKEN": "dummy_token"}, clear=True):
        res = handler(job_req, context_mock)
        assert res["success"] is True
        assert res["stage"] == "listing"
        context_mock.close_with_success.assert_called_once()


def test_handler_with_job_request_mock_failure():
    """Verify handler fails gracefully and closes context with failure for Job functions."""
    class MockJobRequest:
        def __init__(self, params):
            self._params = params

        def get_all_job_params(self):
            return self._params

        def get_job_param(self, k):
            return self._params[k]

    job_req = MockJobRequest({"stage": "announce", "dry_run": False})
    context_mock = MagicMock()
    fail_resp = urllib.error.HTTPError(
        url="http://mock", code=500, msg="Server Error", hdrs={}, fp=MagicMock(read=lambda: b"Server error")
    )

    with patch("urllib.request.urlopen", side_effect=[fail_resp, fail_resp, fail_resp]), \
         patch("time.sleep"), \
         patch("catalyst.opi_trigger.main.send_telegram_fallback"), \
         patch.dict(os.environ, {"GITHUB_DISPATCH_TOKEN": "dummy_token"}, clear=True):
        res = handler(job_req, context_mock)
        assert res["success"] is False
        context_mock.close_with_failure.assert_called_once()


def test_catalyst_job_config_valid_stack_and_type():
    """Verify catalyst/opi_job_trigger config specifies job type and valid python_3_11 stack."""
    from pathlib import Path
    catalyst_dir = Path(__file__).resolve().parents[1] / "catalyst"
    job_dir = catalyst_dir / "opi_job_trigger"
    config_path = job_dir / "catalyst-config.json"
    assert config_path.exists(), f"{config_path} does not exist"

    with open(config_path, "r", encoding="utf-8") as f:
        config = json.load(f)

    fn_type = config.get("deployment", {}).get("type")
    assert fn_type == "job", f"Expected type 'job', found '{fn_type}'"

    stack = config.get("deployment", {}).get("stack")
    assert stack in ("python_3_11", "python3_11"), f"Expected python_3_11 stack, found '{stack}'"

    main_entry = config.get("execution", {}).get("main")
    assert main_entry == "main.py", f"Expected main entry 'main.py', found '{main_entry}'"
    assert (job_dir / main_entry).exists(), f"Entrypoint {main_entry} does not exist in {job_dir}"
    assert (job_dir / "requirements.txt").exists(), f"requirements.txt missing in {job_dir}"

    with open(catalyst_dir / "catalyst.json", "r", encoding="utf-8") as f:
        cat_json = json.load(f)
    targets = cat_json.get("functions", {}).get("targets", [])
    assert "opi_job_trigger" in targets, f"'opi_job_trigger' missing from catalyst.json targets: {targets}"


def test_job_trigger_module_import():
    """Verify catalyst.opi_job_trigger.main can be imported and handler exists."""
    from catalyst.opi_job_trigger.main import handler as job_handler
    assert callable(job_handler)



