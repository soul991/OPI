"""Regression contracts for the 2026-12 audit remediation."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_evaluation_policy_requires_independent_evidence():
    policy = ROOT / "docs/evaluation_policy.md"
    assert policy.is_file()
    text = policy.read_text()
    for fact in ("DRAFT", "74 of 149", "before listing", "12 verified", "13-row", "30 verified"):
        assert fact in text


def test_readme_labels_verified_forward_headline():
    readme = (ROOT / "README.md").read_text()
    assert "Verified forward headline" in readme and "predictions/accuracy_summary.md" in readme
    assert "Historical comparison" in readme


def test_champion_cutoff_in_replay_description():
    import json
    registry = json.loads((ROOT / "model/registry.json").read_text())
    cutoff = registry["models"][registry["active_champion"]]["training_window"].split(" to ")[1]
    readme = (ROOT / "README.md").read_text()
    assert f"training window ending {cutoff}" in readme
    assert "overlaps the training window" in readme
