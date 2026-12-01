"""Unit and regression tests for scripts/verify_all.py::check_hashes()."""

from __future__ import annotations

from pathlib import Path

import scripts.verify_all as va


def _write_valid_fixture(root: Path) -> None:
    (root / "requirements.lock").write_text(
        "# comment line\n"
        "numpy==2.4.4 \\\n"
        "    --hash=sha256:" + ("a" * 64) + " \\\n"
        "    --hash=sha256:" + ("b" * 64) + "\n"
        "    # via pandas\n"
        "pytest==9.1.1 --hash=sha256:" + ("c" * 64) + "\n",
        encoding="utf-8",
    )
    wf_dir = root / ".github" / "workflows"
    wf_dir.mkdir(parents=True)
    (wf_dir / "daily.yml").write_text(
        "jobs:\n"
        "  run:\n"
        "    steps:\n"
        "      - run: |\n"
        "          python -m pip install --upgrade pip\n"
        "          pip install --require-hashes -r requirements.lock\n",
        encoding="utf-8",
    )
    (wf_dir / "canary.yml").write_text(
        "jobs:\n"
        "  canary:\n"
        "    steps:\n"
        "      - run: pip install --upgrade -r requirements.txt\n",
        encoding="utf-8",
    )


def _run_check_hashes(monkeypatch, root: Path) -> list[tuple[str, str, str]]:
    results: list[tuple[str, str, str]] = []
    monkeypatch.setattr(va, "ROOT", root)
    monkeypatch.setattr(va, "R", results)
    va.check_hashes()
    return results


def test_check_hashes_passes_on_real_repo(monkeypatch):
    repo_root = Path(__file__).resolve().parents[1]
    results = _run_check_hashes(monkeypatch, repo_root)
    assert len(results) == 2
    assert all(status == "PASS" for status, _, _ in results), f"Unexpected failures: {results}"


def test_check_hashes_passes_on_valid_multiline_fixture(tmp_path: Path, monkeypatch):
    _write_valid_fixture(tmp_path)
    results = _run_check_hashes(monkeypatch, tmp_path)
    assert all(status == "PASS" for status, _, _ in results), f"Unexpected failures: {results}"


def test_check_hashes_catches_missing_hash_in_requirements_lock(tmp_path: Path, monkeypatch):
    _write_valid_fixture(tmp_path)
    (tmp_path / "requirements.lock").write_text(
        "numpy==2.4.4 \\\n"
        "    --hash=sha256:" + ("a" * 64) + "\n"
        "pandas==3.0.2\n"
        "pytest==9.1.1  # --hash=sha256:" + ("c" * 64) + "\n",
        encoding="utf-8",
    )
    results = _run_check_hashes(monkeypatch, tmp_path)
    lock_check = [r for r in results if "requirements.lock" in r[1]][0]
    assert lock_check[0] == "FAIL"
    assert "pandas==3.0.2" in lock_check[2]
    assert "pytest==9.1.1" in lock_check[2]
    assert "numpy==2.4.4" not in lock_check[2]


def test_check_hashes_catches_missing_require_hashes_in_non_canary_workflow(tmp_path: Path, monkeypatch):
    _write_valid_fixture(tmp_path)
    (tmp_path / ".github" / "workflows" / "notify.yml").write_text(
        "jobs:\n"
        "  notify:\n"
        "    steps:\n"
        "      - run: |\n"
        "          pip install \\\n"
        "            -r requirements.lock\n",
        encoding="utf-8",
    )
    results = _run_check_hashes(monkeypatch, tmp_path)
    wf_check = [r for r in results if "workflows enforce --require-hashes" in r[1]][0]
    assert wf_check[0] == "FAIL"
    assert "notify.yml" in wf_check[2]


def test_check_hashes_does_not_exempt_non_exact_canary_filename(tmp_path: Path, monkeypatch):
    _write_valid_fixture(tmp_path)
    (tmp_path / ".github" / "workflows" / "canary_extra.yml").write_text(
        "jobs:\n"
        "  test:\n"
        "    steps:\n"
        "      - run: pip install -r requirements.txt\n",
        encoding="utf-8",
    )
    results = _run_check_hashes(monkeypatch, tmp_path)
    wf_check = [r for r in results if "workflows enforce --require-hashes" in r[1]][0]
    assert wf_check[0] == "FAIL"
    assert "canary_extra.yml" in wf_check[2]
