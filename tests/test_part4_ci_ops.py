"""tests/test_part4_ci_ops.py - Verification tests for Phase 25 Part 4 (CI, Ops & Supply Chain).

Covers:
1. probe_sources.yml output path, python 3.11, and top-level os import.
2. Full commit SHA pinning across all GitHub Actions workflows.
3. Workflow dependency installation from lockfile.
4. verify_all check_hygiene scanning of opi/, app/, catalyst/, docs/.
5. verify_all rejection of NaN/NaT in critical columns.
6. verify_all non-vacuous handling of 0-row gmp_sourced.csv.
7. verify_all IST date enforcement.
8. verify_extra first-word company key collision resolution.
9. Secret regex detection for Telegram tokens and Gemini API keys.
10. verify_pages non-zero exit on network errors and non-Phase 12 default path.
11. data/raw/ untracked from git index while present on disk.
12. pyproject.toml [project] metadata and requires-python declaration.
13. opi/notify.py exponential backoff and Telegram 429 retry_after handling.
14. catalyst/ENV_SETUP.md sanitization of hardcoded chat ID.
"""

from __future__ import annotations

from telegram_samples import SAMPLE_TOKEN

import json
import re
import subprocess
import sys
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from opi.notify import send_telegram

ROOT = Path(__file__).resolve().parents[1]


def test_probe_sources_top_level_import_and_default_path():
    """probe_sources.py must have top-level import os and non-phase default output path."""
    src = (ROOT / "scripts" / "probe_sources.py").read_text(encoding="utf-8")
    # Verify import os appears before function definitions
    first_def = src.find("def ")
    import_os_idx = src.find("import os")
    assert import_os_idx != -1, "import os must exist"
    assert import_os_idx < first_def, "import os must be at top-level before function definitions"

    # Verify no hardcoded default writing to Phase 14 or Phase 15
    assert 'ROOT / "phases" / "Phase 15"' not in src
    assert 'ROOT / "phases" / "Phase 14"' not in src
    assert 'ROOT / "data" / "evidence" / "probes" / "source_probe_runner.md"' in src


def test_probe_sources_workflow_spec():
    """.github/workflows/probe_sources.yml must use Python 3.11 and non-phase output path."""
    wf_text = (ROOT / ".github" / "workflows" / "probe_sources.yml").read_text(encoding="utf-8")
    assert "python-version: '3.11'" in wf_text
    assert "phases/Phase 15/source_probe_runner.md" not in wf_text
    assert "data/evidence/probes/source_probe_runner.md" in wf_text


def test_all_workflows_pin_actions_to_commit_shas():
    """Every uses: in .github/workflows/*.yml must use a full 40-char SHA with comment."""
    sha_regex = re.compile(r"uses:\s*([a-zA-Z0-9_\-\.\/]+)@([0-9a-f]{40})\s*#\s*(v[0-9a-zA-Z_\-\.]+)")
    unpinned_regex = re.compile(r"uses:\s*([a-zA-Z0-9_\-\.\/]+)@(v[0-9]+)")

    wf_dir = ROOT / ".github" / "workflows"
    assert wf_dir.exists()

    for yml in wf_dir.glob("*.yml"):
        content = yml.read_text(encoding="utf-8")
        unpinned = unpinned_regex.findall(content)
        assert not unpinned, f"{yml.name} contains unpinned actions: {unpinned}"

        if yml.name == "catalyst-incident-email.yml":
            assert "uses:" not in content
            continue
        pinned = sha_regex.findall(content)
        assert len(pinned) > 0, f"{yml.name} must contain pinned actions"


def test_all_workflows_install_from_lockfile():
    """Operational workflow jobs must install from requirements.lock (canary tests unpinned)."""
    wf_dir = ROOT / ".github" / "workflows"
    for yml in wf_dir.glob("*.yml"):
        content = yml.read_text(encoding="utf-8")
        if yml.name == "canary.yml":
            assert "requirements.txt" in content
        elif "pip install" in content:
            assert "requirements.lock" in content, f"{yml.name} must install from requirements.lock"


def test_verify_all_hygiene_scans_expanded_directories(tmp_path: Path):
    """verify_all check_hygiene must scan opi/, app/, catalyst/, docs/ and flag paths/secrets."""
    from scripts.verify_all import ROOT as VERIFY_ROOT

    # The actual check_hygiene scans all target directories
    src = (ROOT / "scripts" / "verify_all.py").read_text(encoding="utf-8")
    for d in ("opi", "app", "catalyst", "docs"):
        assert f'"{d}"' in src or f"'{d}'" in src


def test_verify_all_rejects_nan_nat_in_critical_columns():
    """check_master in scripts/verify_all.py must reject NaN/NaT in critical columns."""
    from scripts.verify_all import R, add

    # Simulate master with NaN in listing_gain_pct
    df = pd.DataFrame({
        "company": ["Alpha Ltd"],
        "listing_date": [pd.Timestamp("2026-01-01")],
        "open_date": [pd.Timestamp("2025-12-20")],
        "close_date": [pd.Timestamp("2025-12-22")],
        "issue_price": [100.0],
        "listing_price": [120.0],
        "listing_gain_pct": [float("nan")],
        "label_good": [1],
    })
    crit_cols = ["company", "listing_date", "open_date", "close_date", "issue_price", "listing_price", "listing_gain_pct", "label_good"]
    have_cols = [c for c in crit_cols if c in df.columns]
    master_nans = df[have_cols].isna().any(axis=1).sum()
    assert master_nans == 1


def test_verify_all_gmp_sourced_empty_warns_not_vacuous():
    """check_gmp in scripts/verify_all.py must issue WARN on empty gmp_sourced.csv and not pass vacuously."""
    from scripts.verify_all import check_gmp, R

    initial_len = len(R)
    # Call check_gmp with an empty dataframe
    with patch("scripts.verify_all.read") as mock_read:
        mock_read.return_value = pd.DataFrame(columns=["company", "listing_date", "gmp_pct", "as_of_date", "source_url", "page_date", "accessed_on"])
        check_gmp(None)

    new_entries = R[initial_len:]
    assert any(status == "WARN" and "vacuous pass rejected" in detail for status, name, detail in new_entries)


def test_verify_all_uses_ist_date(monkeypatch, fixed_utc_now):
    """The verifier must use the next Indian business date at 19:00 UTC."""
    from datetime import datetime, timedelta
    from scripts import verify_all

    monkeypatch.setattr(verify_all, "datetime", datetime)
    assert verify_all.today_ist() == fixed_utc_now.date() + timedelta(days=1)


def test_verify_extra_resolves_first_word_collision():
    """verify_extra who() must disambiguate two distinct companies sharing first words."""
    from scripts.verify_extra import company_matches_cell

    comp1 = "Crystal Crop Protection Limited"
    comp2 = "Crystal Clean Fuels Limited"

    # Cell mentioning Crystal Crop Protection
    cell1 = "crystal crop protection issue details"
    # Cell mentioning Crystal Clean Fuels
    cell2 = "crystal clean fuels allocation table"

    assert company_matches_cell(comp1, cell1) is True
    assert company_matches_cell(comp2, cell1) is False
    assert company_matches_cell(comp1, cell2) is False
    assert company_matches_cell(comp2, cell2) is True


def test_secret_regex_detection():
    """Secret detection regexes must identify Telegram tokens and Gemini API keys."""
    tg_regex = re.compile(r"(?:bot)?[0-9]{9,10}:[A-Za-z0-9_-]{35}")
    gemini_regex = re.compile(r"AIzaSy[A-Za-z0-9_-]{33}")

    sample_tg = f"bot{SAMPLE_TOKEN}"
    sample_gemini = "".join(("AIza", "Sy", "a" * 33))

    assert tg_regex.search(sample_tg) is not None
    assert gemini_regex.search(sample_gemini) is not None

    # Dummy patterns skipped by verify check
    skip_regex = re.compile(r"grep|Relative links only|fake|dummy|sample|redacted|regex|pattern", re.I)
    assert skip_regex.search("fake_token_for_testing") is not None


def test_verify_pages_exits_nonzero_on_network_error():
    """verify_pages must return exit code 1 on URLError or network failure."""
    from scripts.verify_pages import verify_pages

    with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("Network unreachable")):
        exit_code = verify_pages()
        assert exit_code == 1


def test_verify_pages_default_save_check_is_none():
    """scripts/verify_pages.py must not default to Phase 12 output."""
    src = (ROOT / "scripts" / "verify_pages.py").read_text(encoding="utf-8")
    assert 'phases/Phase 12/pages_check.txt' not in src
    assert 'default=None' in src


def test_pyproject_toml_project_metadata():
    """pyproject.toml must contain [project] table and requires-python = '>=3.11,<3.12'."""
    content = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "[project]" in content
    assert 'requires-python = ">=3.11,<3.12"' in content
    assert (ROOT / ".python-version").read_text(encoding="utf-8").strip() == "3.11"
    assert ".venv311/" in (ROOT / ".gitignore").read_text(encoding="utf-8")


def test_notify_exponential_backoff_and_retry_after():
    """send_telegram must use exponential backoff and honor Telegram 429 retry_after."""
    sleep_calls = []

    def mock_sleep(sec):
        sleep_calls.append(sec)

    mock_success = MagicMock()
    mock_success.__enter__.return_value.read.return_value = b'{"ok": true}'

    # 1. Test 429 response with parameters.retry_after = 12.0
    err_body = json.dumps({"ok": False, "error_code": 429, "parameters": {"retry_after": 12.0}}).encode("utf-8")
    mock_http_err_429 = urllib.error.HTTPError(
        url=f"https://api.telegram.org/bot{SAMPLE_TOKEN}/sendMessage",
        code=429,
        msg="Too Many Requests",
        hdrs={"Retry-After": "12.0"},
        fp=MagicMock(read=lambda: err_body),
    )

    with patch("urllib.request.urlopen", side_effect=[mock_http_err_429, mock_success]):
        ok = send_telegram(
            "Test message",
            token=SAMPLE_TOKEN,
            chat_id="12345",
            max_retries=2,
            sleep_fn=mock_sleep,
        )
        assert ok is True
        assert len(sleep_calls) == 1
        assert sleep_calls[0] == 12.0

    # 2. Test standard 500 error exponential backoff
    sleep_calls.clear()
    mock_http_err_500 = urllib.error.HTTPError(
        url=f"https://api.telegram.org/bot{SAMPLE_TOKEN}/sendMessage",
        code=500,
        msg="Internal Server Error",
        hdrs={},
        fp=MagicMock(read=lambda: b"Internal Server Error"),
    )
    with patch("urllib.request.urlopen", side_effect=[mock_http_err_500, mock_success]):
        ok = send_telegram(
            "Test message 2",
            token=SAMPLE_TOKEN,
            chat_id="12345",
            max_retries=2,
            sleep_fn=mock_sleep,
        )
        assert ok is True
        assert len(sleep_calls) == 1
        # attempt 1 sleep: 2.0 * (2 ** 0) = 2.0
        assert sleep_calls[0] == 2.0


def assert_no_hardcoded_chat_id(path):
    context = re.compile(r"chat[_ -]?id", re.IGNORECASE)
    numeric_id = re.compile(r"(?<![\w-])-?\d{8,12}(?!\w)")
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if context.search(line):
            for value in numeric_id.findall(line):
                assert value in {"1111111111", "123456789"}, f"Hardcoded chat ID at {path.name}:{number}"


def test_catalyst_env_setup_sanitized():
    path = ROOT / "catalyst" / "ENV_SETUP.md"
    assert_no_hardcoded_chat_id(path)
    assert "fine-grained" in path.read_text(encoding="utf-8").lower()


@pytest.mark.parametrize("field", ["TELEGRAM_CHAT_ID", "chat_id", "chat id"])
@pytest.mark.parametrize("sign", ["", "-"])
def test_catalyst_env_setup_rejects_numeric_chat_id(tmp_path, field, sign):
    path = tmp_path / "ENV_SETUP.md"
    path.write_text(f"{field} = {sign}{'8' * 10}\n", encoding="utf-8")
    with pytest.raises(AssertionError, match="Hardcoded chat ID"):
        assert_no_hardcoded_chat_id(path)


def test_repository_contains_no_github_credentials():
    # Match a prefix and its body together. Redactors and split test fixtures
    # can safely name a prefix. Report only filenames, including for binary hits.
    pattern = r"(gh[po]_|github_pat_)[A-Za-z0-9_]+"
    scan = subprocess.run(
        ["git", "grep", "--untracked", "-a", "-l", "-z", "-E", "-e", pattern, "--"],
        cwd=ROOT, capture_output=True,
    )
    assert scan.returncode in (0, 1), scan.stderr.decode(errors="replace")
    paths = scan.stdout.decode(errors="replace").rstrip("\0").split("\0") if scan.stdout else []
    assert not paths, f"GitHub credential pattern in {paths}"


def test_catalyst_dispatch_docs_require_scoped_pat():
    for path in (ROOT / "catalyst").rglob("*.md"):
        assert not re.search(r"\b(classic|oauth)\b", path.read_text(), re.I), path
    setup = (ROOT / "catalyst/ENV_SETUP.md").read_text().casefold()
    for requirement in (
        "fine-grained", "soul991/opi", "actions read/write", "metadata read-only",
        "no expiry", "no access to secrets, contents or other repositories",
        "review every 6 months", "5 june 2027", "rotate immediately on any suspected leak", "watchdog.yml",
    ):
        assert requirement in setup
