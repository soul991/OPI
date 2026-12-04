"""Regression contracts for the 2026-12 audit remediation."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_evaluation_policy_requires_independent_evidence():
    policy = ROOT / "docs/evaluation_policy.md"
    assert policy.is_file()
    text = policy.read_text()
    assert "DRAFT" not in text and "Pending owner approval" not in text
    for fact in ("after 4 December 2026", "74 of 149", "before listing", "12 verified", "13-row", "30 verified"):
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


def test_operational_workflows_fail_closed_on_missing_champion():
    for name in ("daily", "notify"):
        workflow = (ROOT / f".github/workflows/{name}.yml").read_text()
        assert "python model/train.py" not in workflow
        assert "load_champion_model()" in workflow
    source = (ROOT / "model/train.py").read_text()
    assert 'holdout.to_csv(' not in source


def test_notify_commits_outcome_and_evidence_together():
    workflow = (ROOT / ".github/workflows/notify.yml").read_text()
    for path in ("predictions/prediction_log.csv", "predictions/run_log.csv"):
        assert f"git add -- {path}" in workflow
    assert "steps.run_notify_stage.outcome == 'failure'" in workflow
