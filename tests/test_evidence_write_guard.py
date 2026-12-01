"""Tests for Phase 29 Part 2: deprecated script refusal, CRLF/.gitattributes guard, and static write guard."""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

import pytest

from opi.actuals import write_immutable
from scripts.verify_all import find_unguarded_evidence_writes

ROOT_DIR = Path(__file__).resolve().parents[1]


def test_deprecated_scripts_refuse_execution():
    import scripts.apply_paras_correction as paras_mod
    import scripts.score_oct19_ipos as oct19_mod

    with pytest.raises(RuntimeError, match="deprecated, writes mutable evidence"):
        paras_mod.run_paras_correction(dry_run=True)

    with pytest.raises(RuntimeError, match="deprecated, writes mutable evidence"):
        paras_mod.main()

    with pytest.raises(RuntimeError, match="deprecated, writes mutable evidence"):
        oct19_mod.save_market_evidence()

    with pytest.raises(RuntimeError, match="deprecated, writes mutable evidence"):
        oct19_mod.fetch_and_snapshot("https://www.chittorgarh.com/", "subscription", "2026-10-23", "Test")

    with pytest.raises(RuntimeError, match="deprecated, writes mutable evidence"):
        oct19_mod.run_candidate_scoring()

    with pytest.raises(RuntimeError, match="deprecated, writes mutable evidence"):
        oct19_mod.main()


def test_gitattributes_marks_evidence_binary_and_no_text():
    gitattributes = ROOT_DIR / ".gitattributes"
    assert gitattributes.is_file(), ".gitattributes must exist at repository root"
    content = gitattributes.read_text(encoding="utf-8")
    assert "data/evidence/**" in content
    assert "-text" in content or "binary" in content

    for sample in (
        "data/evidence/actuals/sample.html",
        "data/evidence/actuals/sample.txt",
        "data/evidence/actuals/sample.json",
        "data/evidence/market/2026-11-01_nifty.raw",
        "data/evidence/research/run_1/field.html",
    ):
        res = subprocess.run(
            ["git", "check-attr", "text", sample],
            cwd=ROOT_DIR,
            capture_output=True,
            text=True,
            check=True,
        )
        assert "text: unset" in res.stdout, f"Expected text: unset for {sample}, got: {res.stdout!r}"


def test_write_immutable_preserves_crlf_bytes_and_sha256(tmp_path: Path):
    crlf_payload = b"<html>\r\n<body>\r\n  <p>Open 334.40</p>\r\n</body>\r\n</html>\r\n"
    lf_payload = crlf_payload.replace(b"\r\n", b"\n")
    expected_sha = hashlib.sha256(crlf_payload).hexdigest()
    assert expected_sha != hashlib.sha256(lf_payload).hexdigest()

    written = write_immutable(tmp_path, "2026-10-21_crlf-test", ".html", crlf_payload)
    disk_bytes = written.read_bytes()
    assert disk_bytes == crlf_payload
    assert b"\r\n" in disk_bytes
    assert hashlib.sha256(disk_bytes).hexdigest() == expected_sha


def test_repo_has_zero_unguarded_evidence_writes():
    violations = find_unguarded_evidence_writes(ROOT_DIR)
    assert violations == [], f"Found unguarded evidence writes: {violations}"


@pytest.mark.parametrize(
    "snippet",
    [
        'def bad(p):\n    d = p / "data" / "evidence" / "market"\n    (d / "x.raw").write_bytes(b"abc")\n',
        'def bad(p):\n    d = p / "data" / "evidence" / "actuals"\n    (d / "x.json").write_text("{}", encoding="utf-8")\n',
        'def bad(p):\n    d = p / "data" / "evidence" / "actuals"\n    with (d / "x.txt").open("xb") as fh:\n        fh.write(b"abc")\n',
        'def bad(p):\n    ev = p / "data" / "evidence" / "gmp"\n    with open(ev / "x.html", "wb") as fh:\n        fh.write(b"abc")\n',
    ],
)
def test_static_guard_catches_unguarded_evidence_writers(tmp_path: Path, snippet: str):
    (tmp_path / "opi").mkdir()
    (tmp_path / "scripts").mkdir()
    (tmp_path / "opi" / "bad_writer.py").write_text(snippet, encoding="utf-8")

    violations = find_unguarded_evidence_writes(tmp_path)
    assert len(violations) == 1, f"Expected 1 violation for snippet, got {violations}"


def test_static_guard_allows_non_evidence_and_reads(tmp_path: Path):
    (tmp_path / "opi").mkdir()
    (tmp_path / "scripts").mkdir()
    (tmp_path / "opi" / "actuals.py").write_text(
        'def write_immutable(d, stem, ext, data):\n'
        '    with (d / f"{stem}{ext}").open("xb") as fh:\n'
        '        fh.write(data)\n'
        'def write_manifest_revision(d, stem, m):\n'
        '    with (d / f"{stem}.json").open("xb") as fh:\n'
        '        fh.write(b"{}")\n'
        'def read_evidence(d):\n'
        '    with open(d / "x.json", "r", encoding="utf-8") as fh:\n'
        '        return fh.read()\n',
        encoding="utf-8",
    )
    (tmp_path / "scripts" / "ok_report.py").write_text(
        'def write_report(root):\n'
        '    (root / "docs" / "out.md").write_text("hi", encoding="utf-8")\n',
        encoding="utf-8",
    )
    assert find_unguarded_evidence_writes(tmp_path) == []
