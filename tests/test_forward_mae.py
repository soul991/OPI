"""Tests for forward cohort MAE calculation and dashboard integration."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pandas as pd
import pytest

import scripts.forward_mae as forward_mae
from scripts.forward_mae import (
    compute_forward_cohort_mae,
    generate_forward_cohort_markdown_table,
    get_forward_cohort_data,
)
from opi.report import render_dashboard_html

ROOT_DIR = Path(__file__).resolve().parents[1]
DASHBOARD_PATH = ROOT_DIR / "dashboard" / "index.html"


def _write_synthetic_forward_log(
    log_path: Path,
    *,
    company: str,
    listing_date: str,
    issue_price: float,
    pred_gain_pct: float,
    actual_gain_pct: float,
    notes: str = "",
) -> None:
    """Write a single-row FORWARD prediction log CSV fixture."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(
        [
            {
                "scored_at": f"{listing_date}T10:00:00+05:30",
                "company": company,
                "open_date": listing_date,
                "close_date": listing_date,
                "listing_date": listing_date,
                "features_snapshot_json": json.dumps({"issue_price": issue_price}),
                "pred_gain_pct": pred_gain_pct,
                "pred_prob_gt10": 0.5,
                "gmp_pct_at_scoring": 0.0,
                "actual_gain_pct": actual_gain_pct,
                "status": "FORWARD",
                "notes": notes,
            }
        ]
    )
    df.to_csv(log_path, index=False)


def test_forward_cohort_mae_pinned_at_n_12():
    """Verify forward MAE calculation matches exact pre-registered cohort value at n=12."""
    res = compute_forward_cohort_mae()
    assert res["n"] >= 12, f"Expected at least 12 evaluated forward IPOs, got {res['n']}"
    first_12_errors = [r["abs_err"] for r in res["rows"][:12]]
    first_12_mae = round(sum(first_12_errors) / 12, 4)
    assert first_12_mae == 5.6675, f"Expected cumulative forward MAE 5.6675 at n=12, got {first_12_mae}"
    if res["n"] == 12:
        assert res["mae"] == 5.6675


def test_dashboard_html_contains_forward_mae_value(tmp_path: Path):
    """Verify dashboard/index.html includes the exact cumulative MAE value from forward_mae.py."""
    res = compute_forward_cohort_mae()
    mae_str = f"{res['mae']:.4f} pp"

    out_file = render_dashboard_html(output_dir=tmp_path)
    assert out_file.exists()
    content = out_file.read_text(encoding="utf-8")

    assert mae_str in content, f"Expected dashboard HTML to contain '{mae_str}'"
    assert "Cumulative MAE" in content


def test_forward_mae_script_runs_directly_without_pythonpath():
    """Direct execution of scripts/forward_mae.py succeeds without PYTHONPATH=. and pins first 13 chronological MAE=5.2962."""
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    proc = subprocess.run(
        [sys.executable, str(ROOT_DIR / "scripts" / "forward_mae.py")],
        cwd=str(ROOT_DIR),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"stderr:\n{proc.stderr}\nstdout:\n{proc.stdout}"
    m_n = re.search(r"Sample Size \(n\)\s*:\s*(\d+)", proc.stdout)
    assert m_n is not None, f"Missing Sample Size (n) in stdout:\n{proc.stdout}"
    n_reported = int(m_n.group(1))
    assert n_reported >= 13

    m_mae = re.search(r"Cumulative MAE\s*:\s*([0-9.]+)\s+pp", proc.stdout)
    assert m_mae is not None, f"Missing Cumulative MAE in stdout:\n{proc.stdout}"

    parsed_rows = re.findall(
        r"^\s*-\s+(.+?)\s+\((\d{4}-\d{2}-\d{2}[^)]*)\):\s+Pred=.*?,\s+Actual=.*?,\s+Abs Err=([0-9.]+)\s+pp$",
        proc.stdout,
        re.MULTILINE,
    )
    assert len(parsed_rows) == n_reported
    assert round(sum(float(err) for _, _, err in parsed_rows) / n_reported, 4) == float(m_mae.group(1))

    first_13 = sorted(parsed_rows, key=lambda item: item[1][:10])[:13]
    assert len(first_13) == 13
    first_13_mae = round(sum(float(err) for _, _, err in first_13) / 13, 4)
    assert first_13_mae == 5.2962
    if n_reported == 13:
        assert "Sample Size (n) : 13" in proc.stdout
        assert "5.2962" in proc.stdout
    assert "unverified" in proc.stdout


def test_forward_cohort_mae_parity_with_provenance_resolution(tmp_path: Path, monkeypatch):
    """Provenance resolution preserves exact first-13 chronological mae=5.2962 while flagging legacy Paras unverified."""
    real_res = compute_forward_cohort_mae()
    assert real_res["n"] >= 13
    real_first_13 = sorted(real_res["rows"], key=lambda r: str(r["listing_date"])[:10])[:13]
    assert len(real_first_13) == 13
    assert round(sum(r["abs_err"] for r in real_first_13) / 13, 4) == 5.2962
    if real_res["n"] == 13:
        assert real_res["mae"] == 5.2962

    # Compute without manifests on disk to verify exact math parity
    empty_ev = tmp_path / "empty_ev"
    empty_ev.mkdir()
    corr_src = pd.read_csv(ROOT_DIR / "predictions" / "outcome_corrections.csv")
    corr_src["evidence_path"] = str(tmp_path / "nonexistent_manifest.json")
    corr_no_ev = tmp_path / "outcome_corrections.csv"
    corr_src.to_csv(corr_no_ev, index=False)

    monkeypatch.setattr(forward_mae, "ROOT_DIR", tmp_path)
    no_ev_res = compute_forward_cohort_mae(
        log_path=ROOT_DIR / "predictions" / "prediction_log.csv",
        corrections_path=corr_no_ev,
        evidence_dir=empty_ev,
    )
    assert no_ev_res["n"] == real_res["n"] >= 13
    assert no_ev_res["mae"] == real_res["mae"]
    no_ev_first_13 = sorted(no_ev_res["rows"], key=lambda r: str(r["listing_date"])[:10])[:13]
    assert len(no_ev_first_13) == 13
    assert round(sum(r["abs_err"] for r in no_ev_first_13) / 13, 4) == 5.2962
    assert [r["abs_err"] for r in real_res["rows"]] == [r["abs_err"] for r in no_ev_res["rows"]]

    paras = next(r for r in real_res["rows"] if r["company"] == "Paras Healthcare Limited")
    assert paras["evidence_file"] == "2026-10-28_paras-healthcare-limited_chittorgarh_tier2b.json"
    assert paras["outcome_source"] == "tier2b"
    assert paras["recorded_listing_open"] == 720.0
    assert paras["evidence_verified"] is False
    assert paras["provenance_status"] == "unverified"

    verified_others = [r for r in real_res["rows"] if r["company"] != "Paras Healthcare Limited"]
    assert len(verified_others) >= 12
    first_13_others = [r for r in real_first_13 if r["company"] != "Paras Healthcare Limited"]
    assert len(first_13_others) == 12
    assert all(r["evidence_verified"] is True and r["provenance_status"] == "verified" for r in first_13_others)
    assert all(r["evidence_verified"] is True and r["provenance_status"] == "verified" for r in verified_others)

    md_table = generate_forward_cohort_markdown_table(real_res["rows"])
    paras_line = next(line for line in md_table.splitlines() if "Paras Healthcare Limited" in line)
    assert "`unverified`" in paras_line
    assert "`verified`" not in paras_line


def test_verified_tier2b_row_resolves_via_latest_manifest(tmp_path: Path):
    """Verified revisioned tier2b manifest resolves evidence_file, tier2b source, open price, and verified status."""
    log_path = tmp_path / "prediction_log.csv"
    corr_path = tmp_path / "outcome_corrections.csv"
    ev_dir = tmp_path / "actuals"
    ev_dir.mkdir()

    _write_synthetic_forward_log(
        log_path,
        company="Omega Biotech Ltd",
        listing_date="2026-11-10",
        issue_price=100.0,
        pred_gain_pct=25.0,
        actual_gain_pct=30.0,
        notes="outcome_source=tier2b",
    )
    corr_path.write_text("company,listing_date,field,old_value,new_value,reason,evidence_path,tier\n", encoding="utf-8")

    # Even if an older exact legacy manifest exists, outcome_source=tier2b resolves _chittorgarh_tier2b
    (ev_dir / "2026-11-10_omega-biotech-ltd.json").write_text(
        json.dumps({"company": "Omega Biotech Ltd", "listing_date": "2026-11-10", "official_opening_price": 125.0}),
        encoding="utf-8",
    )
    manifest_name = "2026-11-10_omega-biotech-ltd_chittorgarh_tier2b.manifest.20261110T100000Z.json"
    (ev_dir / manifest_name).write_text(
        json.dumps(
            {
                "company": "Omega Biotech Ltd",
                "listing_date": "2026-11-10",
                "source_role": "tier2b_primary",
                "official_opening_price": 130.0,
                "snapshot_sha256": "a" * 64,
                "verification_status": "VERIFIED_TIER2B_DUAL_SOURCE",
            }
        ),
        encoding="utf-8",
    )

    rows = get_forward_cohort_data(log_path=log_path, corrections_path=corr_path, evidence_dir=ev_dir)
    assert len(rows) == 1
    row = rows[0]
    assert row["evidence_file"] == manifest_name
    assert row["outcome_source"] == "tier2b"
    assert row["recorded_listing_open"] == 130.0
    assert row["evidence_verified"] is True
    assert row["provenance_status"] == "verified"


@pytest.mark.parametrize(
    "extra_fields",
    [
        {},  # missing both verification_status and snapshot_sha256
        {"verification_status": "VERIFIED_TIER2B_DUAL_SOURCE"},  # missing snapshot_sha256
        {"snapshot_sha256": "b" * 64},  # missing verification_status
        {"verification_status": "VERIFIED_TIER2B_DUAL_SOURCE", "snapshot_sha256": ""},
    ],
)
def test_legacy_tier2b_manifest_lacking_verification_is_flagged_unverified(tmp_path: Path, extra_fields: dict):
    """Legacy tier2b manifests missing verification_status or snapshot_sha256 resolve open price but stay unverified."""
    log_path = tmp_path / "prediction_log.csv"
    corr_path = tmp_path / "outcome_corrections.csv"
    ev_dir = tmp_path / "actuals"
    ev_dir.mkdir()

    _write_synthetic_forward_log(
        log_path,
        company="Legacy Tier2b Co",
        listing_date="2026-11-12",
        issue_price=200.0,
        pred_gain_pct=10.0,
        actual_gain_pct=11.0,
    )
    corr_path.write_text("company,listing_date,field,old_value,new_value,reason,evidence_path,tier\n", encoding="utf-8")

    payload = {
        "source_role": "tier2b_primary",
        "parsed_open_price": 222.0,
        **extra_fields,
    }
    manifest_name = "2026-11-12_legacy-tier2b-co_chittorgarh_tier2b.json"
    (ev_dir / manifest_name).write_text(json.dumps(payload), encoding="utf-8")

    rows = get_forward_cohort_data(log_path=log_path, corrections_path=corr_path, evidence_dir=ev_dir)
    assert len(rows) == 1
    row = rows[0]
    assert row["evidence_file"] == manifest_name
    assert row["outcome_source"] == "tier2b"
    assert row["recorded_listing_open"] == 222.0
    assert row["evidence_verified"] is False
    assert row["provenance_status"] == "unverified"

    md_table = generate_forward_cohort_markdown_table(rows)
    assert "`unverified`" in md_table
    assert "`verified`" not in md_table


def test_paras_correction_reads_manifest_price_without_reason_numbers_synthetic(tmp_path: Path, monkeypatch):
    """Isolated synthetic Paras fixture resolves 720.0 from corrected manifest even when reason has no numbers."""
    log_path = tmp_path / "predictions" / "prediction_log.csv"
    corr_path = tmp_path / "predictions" / "outcome_corrections.csv"
    ev_dir = tmp_path / "data" / "evidence" / "actuals"
    ev_dir.mkdir(parents=True)

    _write_synthetic_forward_log(
        log_path,
        company="Paras Healthcare Limited",
        listing_date="2026-10-28",
        issue_price=693.0,
        pred_gain_pct=-2.56,
        actual_gain_pct=4.04,
        notes="outcome_source=tier2",
    )
    # Verified wrong-day tier2 manifest on disk (721.0)
    (ev_dir / "2026-10-28_paras-healthcare-limited_fe823e2ba992.json").write_text(
        json.dumps(
            {
                "company": "Paras Healthcare Limited",
                "listing_date": "2026-10-28",
                "outcome_source": "tier2",
                "official_opening_price": 721.0,
                "snapshot_sha256": "fe823e2ba992",
                "verification_status": "VERIFIED_TIER2_CROSS_CHECKED",
            }
        ),
        encoding="utf-8",
    )
    # Legacy tier2b correction manifest (720.0, unverified)
    (ev_dir / "2026-10-28_paras-healthcare-limited_chittorgarh_tier2b.json").write_text(
        json.dumps(
            {
                "company": "Paras Healthcare Limited",
                "listing_date": "2026-10-28",
                "source_role": "tier2b_primary",
                "parsed_open_price": 720.0,
            }
        ),
        encoding="utf-8",
    )
    pd.DataFrame(
        [
            {
                "company": "  paras healthcare limited ",
                "listing_date": "2026-10-28T00:00:00",
                "field": "actual_gain_pct",
                "old_value": 4.04,
                "new_value": 3.90,
                "reason": "Corrected via independent dual-source verification without numeric price text",
                "evidence_path": "data/evidence/actuals/2026-10-28_paras-healthcare-limited_chittorgarh_tier2b.json",
                "tier": "tier2b",
            }
        ]
    ).to_csv(corr_path, index=False)

    monkeypatch.setattr(forward_mae, "ROOT_DIR", tmp_path)
    res = compute_forward_cohort_mae(log_path=log_path, corrections_path=corr_path, evidence_dir=ev_dir)
    assert res["n"] == 1
    row = res["rows"][0]
    assert row["actual_gain_pct"] == 3.90
    assert row["recorded_listing_open"] == 720.0
    assert row["outcome_source"] == "tier2b"
    assert row["evidence_file"] == "2026-10-28_paras-healthcare-limited_chittorgarh_tier2b.json"
    assert row["evidence_verified"] is False
    assert row["provenance_status"] == "unverified"


def test_paras_correction_reads_manifest_price_without_reason_numbers_real_cohort(tmp_path: Path):
    """Real cohort fixture resolves 720.0 from Paras corrected manifest even when reason has no numbers."""
    corr_df = pd.read_csv(ROOT_DIR / "predictions" / "outcome_corrections.csv")
    corr_df["reason"] = "Independent dual-source correction with no numeric price in reason text"
    corr_no_nums = tmp_path / "outcome_corrections_no_nums.csv"
    corr_df.to_csv(corr_no_nums, index=False)

    res = compute_forward_cohort_mae(
        log_path=ROOT_DIR / "predictions" / "prediction_log.csv",
        corrections_path=corr_no_nums,
        evidence_dir=ROOT_DIR / "data" / "evidence" / "actuals",
    )
    assert res["n"] >= 13
    first_13 = sorted(res["rows"], key=lambda r: str(r["listing_date"])[:10])[:13]
    assert len(first_13) == 13
    assert round(sum(r["abs_err"] for r in first_13) / 13, 4) == 5.2962
    if res["n"] == 13:
        assert res["mae"] == 5.2962
    paras = next(r for r in res["rows"] if r["company"] == "Paras Healthcare Limited")
    assert paras["actual_gain_pct"] == 3.90
    assert paras["recorded_listing_open"] == 720.0
    assert paras["outcome_source"] == "tier2b"
    assert paras["evidence_file"] == "2026-10-28_paras-healthcare-limited_chittorgarh_tier2b.json"
    assert paras["evidence_verified"] is False
    assert paras["provenance_status"] == "unverified"


def test_correction_reason_regex_fallback_only_when_manifest_lacks_open_price(tmp_path: Path, monkeypatch):
    """Manifest opening price beats conflicting reason text; reason regex runs only if manifest has no price."""
    log_path = tmp_path / "predictions" / "prediction_log.csv"
    corr_path = tmp_path / "predictions" / "outcome_corrections.csv"
    ev_dir = tmp_path / "data" / "evidence" / "actuals"
    ev_dir.mkdir(parents=True)

    _write_synthetic_forward_log(
        log_path,
        company="Alpha Verified Co",
        listing_date="2026-11-15",
        issue_price=100.0,
        pred_gain_pct=15.0,
        actual_gain_pct=10.0,
    )
    # Append second row with no opening price in manifest (testing reason regex fallback)
    df = pd.read_csv(log_path)
    df.loc[len(df)] = {
        "scored_at": "2026-11-16T10:00:00+05:30",
        "company": "Beta Fallback Co",
        "open_date": "2026-11-16",
        "close_date": "2026-11-16",
        "listing_date": "2026-11-16",
        "features_snapshot_json": json.dumps({"issue_price": 100.0}),
        "pred_gain_pct": 20.0,
        "pred_prob_gt10": 0.5,
        "gmp_pct_at_scoring": 0.0,
        "actual_gain_pct": 12.0,
        "status": "FORWARD",
        "notes": "",
    }
    df.to_csv(log_path, index=False)

    # Alpha has two corrections (latest supersedes oldest) and manifest has 118.50 while reason says 999.00
    (ev_dir / "2026-11-15_alpha-verified-co_chittorgarh_tier2b.manifest.20261116T100000Z.json").write_text(
        json.dumps(
            {
                "company": "Alpha Verified Co",
                "listing_date": "2026-11-15",
                "source_role": "tier2b_primary",
                "outcome_source": "tier2b",
                "official_opening_price": 118.5,
                "snapshot_sha256": "c" * 64,
                "verification_status": "VERIFIED_TIER2B_DUAL_SOURCE",
            }
        ),
        encoding="utf-8",
    )
    # Beta manifest exists without any opening price field
    (ev_dir / "2026-11-16_beta-fallback-co_chittorgarh_tier2b.json").write_text(
        json.dumps({"company": "Beta Fallback Co", "listing_date": "2026-11-16", "source_role": "tier2b_primary"}),
        encoding="utf-8",
    )

    pd.DataFrame(
        [
            {
                "company": "Alpha Verified Co",
                "listing_date": "2026-11-15",
                "field": "actual_gain_pct",
                "old_value": 10.0,
                "new_value": 14.0,
                "reason": "Old correction (114.00, +14.00%)",
                "evidence_path": "data/evidence/actuals/old.json",
                "tier": "tier2",
            },
            {
                "company": "Alpha Verified Co",
                "listing_date": "2026-11-15",
                "field": "actual_gain_pct",
                "old_value": 14.0,
                "new_value": 18.5,
                "reason": "Superseded text (999.00, +18.50%)",
                "evidence_path": "data/evidence/actuals/2026-11-15_alpha-verified-co_chittorgarh_tier2b.json",
                "tier": "tier2b",
            },
            {
                "company": "Beta Fallback Co",
                "listing_date": "2026-11-16",
                "field": "actual_gain_pct",
                "old_value": 12.0,
                "new_value": 16.25,
                "reason": "Corrected via audit (116.25, +16.25%)",
                "evidence_path": "data/evidence/actuals/2026-11-16_beta-fallback-co_chittorgarh_tier2b.json",
                "tier": "tier2b",
            },
        ]
    ).to_csv(corr_path, index=False)

    monkeypatch.setattr(forward_mae, "ROOT_DIR", tmp_path)
    rows = get_forward_cohort_data(log_path=log_path, corrections_path=corr_path, evidence_dir=ev_dir)
    assert len(rows) == 2

    alpha = rows[0]
    assert alpha["actual_gain_pct"] == 18.5
    assert alpha["recorded_listing_open"] == 118.5
    assert alpha["outcome_source"] == "tier2b"
    assert alpha["evidence_file"] == "2026-11-15_alpha-verified-co_chittorgarh_tier2b.manifest.20261116T100000Z.json"
    assert alpha["evidence_verified"] is True
    assert alpha["provenance_status"] == "verified"

    beta = rows[1]
    assert beta["actual_gain_pct"] == 16.25
    assert beta["recorded_listing_open"] == 116.25
    assert beta["evidence_verified"] is False
    assert beta["provenance_status"] == "unverified"
