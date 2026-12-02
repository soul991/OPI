"""Governance regression tests: zero auto-promotion and governed learning loop."""

import json
import os
import re
from pathlib import Path
import pandas as pd
import pytest

from scripts.promote_forward_rows import check_forward_row_eligibility, promote_forward_rows

ROOT = Path(__file__).resolve().parents[1]


def test_zero_automatic_model_promotion_in_codebase():
    """Verify that no script or workflow automatically promotes or overwrites champion artifacts."""
    suspicious_patterns = [
        re.compile(r"cp\s+.*challenger.*model/ipo_model", re.IGNORECASE),
        re.compile(r"shutil\.copy.*challenger.*ipo_model", re.IGNORECASE),
        re.compile(r"auto_promote\s*=\s*True", re.IGNORECASE),
    ]

    files_to_scan = list((ROOT / "scripts").glob("*.py")) + \
                    list((ROOT / ".github" / "workflows").glob("*.yml")) + \
                    list((ROOT / "opi").glob("*.py"))

    for filepath in files_to_scan:
        content = filepath.read_text(encoding="utf-8", errors="ignore")
        for pat in suspicious_patterns:
            assert not pat.search(content), f"Suspicious auto-promotion pattern found in {filepath}: {pat.pattern}"


def test_promote_forward_rows_dry_run_preserves_data(tmp_path):
    """Verify that promote_forward_rows(apply=False) is strictly read-only."""
    master_path = tmp_path / "ipo_master.csv"
    prom_path = tmp_path / "promotions.csv"
    log_path = tmp_path / "log.csv"

    real_master = ROOT / "data" / "ipo_master.csv"
    master_text = real_master.read_text(encoding="utf-8") if real_master.exists() else "company,listing_date\nTest Co,2026-10-01\n"
    master_path.write_text(master_text, encoding="utf-8")
    prom_path.write_text("promoted_at,company\n", encoding="utf-8")
    log_path.write_text("company,status,listing_date,actual_gain_pct\nTest Co,FORWARD,2026-10-01,15.0\n", encoding="utf-8")

    master_before = master_path.read_text(encoding="utf-8")
    prom_before = prom_path.read_text(encoding="utf-8")

    promote_forward_rows(apply=False, master_path=master_path, promotions_path=prom_path, log_path=log_path)

    master_after = master_path.read_text(encoding="utf-8")
    prom_after = prom_path.read_text(encoding="utf-8")

    assert master_before == master_after, "Dry run must NOT mutate data/ipo_master.csv"
    assert prom_before == prom_after, "Dry run must NOT mutate data/promotions.csv"


def test_promote_forward_rows_rejects_pending_actuals():
    """Verify that forward rows without verified actual listing gains are rejected."""
    master_df = pd.DataFrame([{"company": "Existing Co", "listing_date": "2026-10-01"}])
    pending_row = pd.Series({
        "company": "Pending Listing Tech Limited",
        "listing_date": "2026-10-28",
        "status": "FORWARD",
        "actual_gain_pct": None,
        "features_snapshot_json": '{"issue_size_cr": 500.0}'
    })
    ok, reason, _ = check_forward_row_eligibility(pending_row, master_df)
    assert ok is False
    assert "pending" in reason.lower() or "not yet recorded" in reason.lower()


def test_promote_forward_rows_preserves_zero_fresh_issue_pct(tmp_path):
    """Phase 22 / Part 4: promote_forward_rows must preserve 0.0 and not erase it to NaN."""
    import hashlib
    from opi.actuals import write_immutable, write_manifest_revision
    from scripts.promote_forward_rows import MASTER_COLUMNS

    test_master = tmp_path / "data" / "ipo_master.csv"
    test_master.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(columns=MASTER_COLUMNS).to_csv(test_master, index=False)

    test_prom = tmp_path / "data" / "promotions.csv"
    test_log = tmp_path / "predictions" / "prediction_log.csv"
    test_log.parent.mkdir(parents=True, exist_ok=True)

    actuals_dir = tmp_path / "data" / "evidence" / "actuals"
    snap_bytes = b"<html><body>Zero Fresh Issue Corp 2026-10-25 Open 334.40</body></html>"
    stem = "2026-10-25_zero-fresh-issue-corp"
    snap_path = write_immutable(actuals_dir, stem, ".html", snap_bytes)
    write_manifest_revision(
        actuals_dir,
        stem,
        {
            "company": "Zero Fresh Issue Corp",
            "listing_date": "2026-10-25",
            "verification_status": "VERIFIED_IN_SNAPSHOT",
            "official_opening_price": 334.4,
            "snapshot_file": snap_path.name,
            "snapshot_path": f"data/evidence/actuals/{snap_path.name}",
            "snapshot_sha256": hashlib.sha256(snap_bytes).hexdigest(),
        },
    )

    features_json = json.dumps({
        "sector": "Industrial",
        "exchange": "NSE",
        "issue_price": 271.0,
        "issue_size_cr": 800.0,
        "fresh_issue_pct": 0.0,
        "ofs_pct": 100.0,
        "lot_size": 55,
        "gmp_pct": 15.0,
        "source_urls": "https://example.com/rrdhp"
    })

    log_df = pd.DataFrame([{
        "company": "Zero Fresh Issue Corp",
        "open_date": "2026-10-15",
        "close_date": "2026-10-17",
        "listing_date": "2026-10-25",
        "scored_at": "2026-10-17 19:30:00",
        "status": "FORWARD",
        "actual_gain_pct": 23.39,
        "features_snapshot_json": features_json,
        "notes": "Closed 2026-10-17; actuals recorded"
    }])
    log_df.to_csv(test_log, index=False)

    promoted = promote_forward_rows(
        apply=True,
        log_path=test_log,
        master_path=test_master,
        promotions_path=test_prom,
    )
    assert len(promoted) == 1

    promoted_df = pd.read_csv(test_master, dtype=str, keep_default_na=False)
    assert len(promoted_df) == 1
    row = promoted_df.iloc[0]
    assert row["company"] == "Zero Fresh Issue Corp"
    assert row["listing_price"] == "334.4"
    assert row["fresh_issue_pct"] == "0.0", f"fresh_issue_pct was erased to {row['fresh_issue_pct']!r}"
    assert row["ofs_pct"] == "100.0", f"ofs_pct was erased to {row['ofs_pct']!r}"
    # Verify as numeric as well
    num_df = pd.read_csv(test_master)
    assert float(num_df.iloc[0]["fresh_issue_pct"]) == 0.0
    assert float(num_df.iloc[0]["ofs_pct"]) == 100.0


def test_d156_governance_decision_and_policy_alignment():
    """D-156 / A08: Governance record, retraining policy, AUTOPILOT, and README align with Option 2."""
    decision_doc = ROOT / "docs" / "audits" / "governance_decision_D-156.md"
    assert decision_doc.exists(), "docs/audits/governance_decision_D-156.md must exist"
    dec_text = decision_doc.read_text(encoding="utf-8")
    for token in ("D-156", "Option 2", "model-promotion", "OPI_PROMOTION_APPROVED", "workflow_dispatch"):
        assert token in dec_text, f"governance_decision_D-156.md missing '{token}'"

    policy_text = (ROOT / "docs" / "retraining_policy.md").read_text(encoding="utf-8")
    assert "commits and pushes directly to `main` without opening pull requests" not in policy_text
    assert "model-promotion" in policy_text
    assert "OPI_PROMOTION_APPROVED=1" in policy_text
    assert "workflow_dispatch" in policy_text
    assert "gh pr create" in policy_text or "Pull Request" in policy_text

    autopilot_text = (ROOT / "docs" / "AUTOPILOT.md").read_text(encoding="utf-8")
    assert "Direct-pushes updates to `main`" not in autopilot_text
    assert "00:17 UTC" in autopilot_text
    assert "model-promotion" in autopilot_text
    assert "Pull Request" in autopilot_text

    readme_text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "promote_forward_rows.py --audit" not in readme_text
    assert "model-promotion" in readme_text

