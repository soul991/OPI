"""Synthetic tmp_path unit tests for scripts/apply_master_price_corrections.py (D-152)."""

from __future__ import annotations

import csv
from decimal import Decimal, ROUND_DOWN, localcontext
import hashlib
import json
from pathlib import Path
import re

import pytest

from scripts.apply_master_price_corrections import (
    MASTER_CORRECTIONS_COLUMNS,
    apply_master_price_corrections,
    compute_label_good,
    compute_listing_gain_pct,
    main as cli_main,
)
from scripts.promote_forward_rows import MASTER_COLUMNS


def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def _make_master_row(
    company: str,
    listing_date: str,
    issue_price: str,
    listing_price: str,
    listing_gain_pct: str,
    label_good: str,
) -> dict[str, str]:
    row = {col: "" for col in MASTER_COLUMNS}
    row.update({
        "company": company,
        "sector": "IT & Technology",
        "exchange": "BOTH",
        "open_date": "2026-10-13",
        "close_date": "2026-10-15",
        "listing_date": listing_date,
        "issue_price": issue_price,
        "issue_size_cr": "500.0",
        "fresh_issue_pct": "50.0",
        "ofs_pct": "50.0",
        "lot_size": "50",
        "sub_qib": "10.0",
        "sub_nii": "10.0",
        "sub_retail": "5.0",
        "sub_total": "8.0",
        "pe_ratio": "25.0",
        "peer_median_pe": "30.0",
        "roe": "15.0",
        "roce": "18.0",
        "debt_equity": "0.2",
        "revenue_growth_pct": "12.0",
        "pat_margin_pct": "10.0",
        "gmp_pct": "5.0",
        "nifty_30d_return": "1.0",
        "india_vix": "14.0",
        "recent_ipo_avg_gain": "10.0",
        "listing_price": listing_price,
        "listing_gain_pct": listing_gain_pct,
        "label_good": label_good,
        "source_urls": "https://example.com",
        "notes": "Synthetic test row",
        "year": listing_date[:4],
        "gmp_status": "OBSERVED",
    })
    return row


def _write_master_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=MASTER_COLUMNS, lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
        writer.writeheader()
        writer.writerows(rows)


def _write_manifest_and_snapshot(
    root_dir: Path,
    company: str,
    listing_date: str,
    official_opening_price: float | int | str,
    verification_status: str | None = "VERIFIED_IN_SNAPSHOT",
    corrupt_snapshot_sha: bool = False,
) -> tuple[Path, str]:
    actuals_dir = root_dir / "data" / "evidence" / "actuals"
    actuals_dir.mkdir(parents=True, exist_ok=True)
    slug = _slugify(company)
    stem = f"{listing_date}_{slug}"
    snap_bytes = f"<html><body>{company} Open {official_opening_price}</body></html>".encode("utf-8")
    snap_sha = hashlib.sha256(snap_bytes).hexdigest()
    snap_name = f"{stem}_{snap_sha[:12]}.html"
    snap_path = actuals_dir / snap_name
    snap_path.write_bytes(snap_bytes)

    manifest_dict: dict[str, object] = {
        "company": company,
        "listing_date": listing_date,
        "snapshot_file": snap_name,
        "snapshot_path": f"data/evidence/actuals/{snap_name}",
        "snapshot_sha256": ("0" * 64) if corrupt_snapshot_sha else snap_sha,
        "official_opening_price": official_opening_price,
    }
    if verification_status is not None:
        manifest_dict["verification_status"] = verification_status

    manifest_path = actuals_dir / f"{stem}.manifest.20261202T000000000000Z.json"
    manifest_bytes = json.dumps(manifest_dict, indent=2).encode("utf-8")
    manifest_path.write_bytes(manifest_bytes)
    manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()
    return manifest_path, manifest_sha


def test_dry_run_writes_nothing(tmp_path: Path) -> None:
    """(a) Default dry-run mode computes planned updates and writes nothing to disk."""
    master_path = tmp_path / "data" / "ipo_master.csv"
    corrections_path = tmp_path / "data" / "master_corrections.csv"
    rows = [
        _make_master_row("Legacy Pre Cutoff Ltd", "2026-10-08", "100.0", "120.0", "20.0", "1"),
        _make_master_row("Alpha Tech Ltd", "2026-10-21", "271.0", "334.39", "23.39", "1"),
    ]
    _write_master_csv(master_path, rows)
    _write_manifest_and_snapshot(tmp_path, "Alpha Tech Ltd", "2026-10-21", 334.4)

    before_bytes = master_path.read_bytes()
    report = apply_master_price_corrections(
        apply=False,
        master_path=master_path,
        corrections_path=corrections_path,
        root_dir=tmp_path,
    )

    assert len(report["candidates"]) == 1
    assert report["candidates"][0]["status"] == "CORRECT"
    assert report["applied"] == []
    assert master_path.read_bytes() == before_bytes
    assert not corrections_path.exists()


def test_apply_corrects_float32_noise_and_leaves_unchanged_and_legacy(tmp_path: Path) -> None:
    """(b) --apply updates only 0 < |diff| <= 0.50, normalizes float32 noise <= 0.005, preserves legacy/unchanged."""
    master_path = tmp_path / "data" / "ipo_master.csv"
    corrections_path = tmp_path / "data" / "master_corrections.csv"
    rows = [
        _make_master_row("Legacy Pre Cutoff Ltd", "2026-10-08", "100.0", "120.05", "20.05", "1"),
        _make_master_row("Float32 Drift Ltd", "2026-11-03", "330.0", "355.11", "7.61", "0"),
        _make_master_row("Exact Match Ltd", "2026-10-23", "586.0", "586.0", "0.0", "0"),
        _make_master_row("Boundary Half Rupee Ltd", "2026-10-24", "100000.0", "105000.5", "5.0", "0"),
    ]
    _write_master_csv(master_path, rows)
    m_f32, sha_f32 = _write_manifest_and_snapshot(tmp_path, "Float32 Drift Ltd", "2026-11-03", 355.1000061035156)
    _write_manifest_and_snapshot(tmp_path, "Exact Match Ltd", "2026-10-23", 586.0)
    m_half, sha_half = _write_manifest_and_snapshot(tmp_path, "Boundary Half Rupee Ltd", "2026-10-24", 105000.0)

    report = apply_master_price_corrections(
        apply=True,
        master_path=master_path,
        corrections_path=corrections_path,
        root_dir=tmp_path,
    )

    assert report["in_scope_count"] == 3
    assert len(report["applied"]) == 2
    assert len(report["unchanged"]) == 1

    updated_rows = list(csv.DictReader(master_path.open(encoding="utf-8")))
    assert updated_rows[0]["listing_price"] == "120.05"  # pre-cutoff untouched
    assert updated_rows[1]["listing_price"] == "355.1"   # float32 normalized cleanly
    assert updated_rows[1]["listing_gain_pct"] == "7.61"
    assert updated_rows[2]["listing_price"] == "586.0"   # unchanged
    assert updated_rows[3]["listing_price"] == "105000.0" # exact 0.50 diff applied

    corr_rows = list(csv.DictReader(corrections_path.open(encoding="utf-8")))
    assert len(corr_rows) == 2
    assert corr_rows[0]["manifest_filename"] == m_f32.name
    assert corr_rows[0]["manifest_sha256"] == sha_f32
    assert corr_rows[1]["manifest_filename"] == m_half.name
    assert corr_rows[1]["manifest_sha256"] == sha_half


def test_quantize_diff_exceeding_0005_not_normalized_and_excluded(tmp_path: Path) -> None:
    """(c) Manifest opening price differing > 0.005 from quantize('0.01') is excluded without normalizing."""
    master_path = tmp_path / "data" / "ipo_master.csv"
    corrections_path = tmp_path / "data" / "master_corrections.csv"
    rows = [
        _make_master_row("Subpaisa Outlier Ltd", "2026-11-03", "330.0", "355.11", "7.61", "0"),
    ]
    _write_master_csv(master_path, rows)
    _write_manifest_and_snapshot(tmp_path, "Subpaisa Outlier Ltd", "2026-11-03", "355.109")

    before_bytes = master_path.read_bytes()
    with localcontext() as ctx:
        # With ROUND_DOWN, 355.109 quantizes to 355.10 -> |355.109 - 355.10| = 0.009 > 0.005.
        ctx.rounding = ROUND_DOWN
        report = apply_master_price_corrections(
            apply=True,
            master_path=master_path,
            corrections_path=corrections_path,
            root_dir=tmp_path,
        )

    assert len(report["excluded"]) == 1
    assert "excluded without normalizing" in report["excluded"][0]["reason"]
    assert report["applied"] == []
    assert master_path.read_bytes() == before_bytes
    assert not corrections_path.exists()


def test_diff_exceeding_050_rejected(tmp_path: Path) -> None:
    """(d) Differences > 0.50 INR are rejected and never applied."""
    master_path = tmp_path / "data" / "ipo_master.csv"
    corrections_path = tmp_path / "data" / "master_corrections.csv"
    rows = [
        _make_master_row("Large Drift Ltd", "2026-10-25", "1000.0", "1050.51", "5.05", "0"),
    ]
    _write_master_csv(master_path, rows)
    _write_manifest_and_snapshot(tmp_path, "Large Drift Ltd", "2026-10-25", 1050.0)

    before_bytes = master_path.read_bytes()
    report = apply_master_price_corrections(
        apply=True,
        master_path=master_path,
        corrections_path=corrections_path,
        root_dir=tmp_path,
    )

    assert len(report["rejected"]) == 1
    assert "exceeds maximum tolerance" in report["rejected"][0]["reason"]
    assert report["applied"] == []
    assert master_path.read_bytes() == before_bytes


def test_row_failing_validate_evidence_excluded(tmp_path: Path) -> None:
    """(e) Rows failing validate_evidence (missing verification_status, bad SHA, or missing manifest) are excluded."""
    master_path = tmp_path / "data" / "ipo_master.csv"
    corrections_path = tmp_path / "data" / "master_corrections.csv"
    rows = [
        _make_master_row("Unverified Status Ltd", "2026-10-28", "693.0", "720.03", "3.9", "0"),
        _make_master_row("Bad Hash Ltd", "2026-10-29", "100.0", "110.02", "10.02", "1"),
        _make_master_row("Missing Manifest Ltd", "2026-10-30", "100.0", "110.02", "10.02", "1"),
    ]
    _write_master_csv(master_path, rows)
    _write_manifest_and_snapshot(tmp_path, "Unverified Status Ltd", "2026-10-28", 720.0, verification_status=None)
    _write_manifest_and_snapshot(tmp_path, "Bad Hash Ltd", "2026-10-29", 110.0, corrupt_snapshot_sha=True)

    before_bytes = master_path.read_bytes()
    report = apply_master_price_corrections(
        apply=True,
        master_path=master_path,
        corrections_path=corrections_path,
        root_dir=tmp_path,
    )

    assert len(report["excluded"]) == 3
    assert report["applied"] == []
    assert master_path.read_bytes() == before_bytes


def test_label_good_flip_or_gain_diff_gt_005_rejected(tmp_path: Path) -> None:
    """(f) Any label_good flip OR |gain_diff| > 0.05 pp rejects the row and never applies."""
    master_path = tmp_path / "data" / "ipo_master.csv"
    corrections_path = tmp_path / "data" / "master_corrections.csv"
    rows = [
        # Label flip: issue=100, old lp=110.00 (gain=10.00, label=0) -> new lp=110.02 (gain=10.02, label=1)
        _make_master_row("Label Flip Ltd", "2026-10-26", "100.0", "110.0", "10.0", "0"),
        # Gain diff > 0.05 pp without label flip: issue=200, old lp=210.00 (5.00%) -> new lp=210.12 (5.06%, diff=0.06 pp)
        _make_master_row("Gain Drift Ltd", "2026-10-27", "200.0", "210.0", "5.0", "0"),
    ]
    _write_master_csv(master_path, rows)
    _write_manifest_and_snapshot(tmp_path, "Label Flip Ltd", "2026-10-26", 110.02)
    _write_manifest_and_snapshot(tmp_path, "Gain Drift Ltd", "2026-10-27", 210.12)

    before_bytes = master_path.read_bytes()
    report = apply_master_price_corrections(
        apply=True,
        master_path=master_path,
        corrections_path=corrections_path,
        root_dir=tmp_path,
    )

    assert len(report["rejected"]) == 2
    reasons = {r["company"]: r["reason"] for r in report["rejected"]}
    assert "label_good flip" in reasons["Label Flip Ltd"]
    assert "Listing gain delta" in reasons["Gain Drift Ltd"]
    assert report["applied"] == []
    assert master_path.read_bytes() == before_bytes


def test_corrections_ledger_strictly_append_only_and_idempotent(tmp_path: Path) -> None:
    """(g) master_corrections.csv is strictly append-only and a second --apply adds 0 rows."""
    master_path = tmp_path / "data" / "ipo_master.csv"
    corrections_path = tmp_path / "data" / "master_corrections.csv"

    # Seed pre-existing correction line to prove strict append-only preservation
    corrections_path.parent.mkdir(parents=True, exist_ok=True)
    prior_line = (
        "999,Prior Audited Corp,2026-10-20,listing_price,100.01,100.0,"
        "prior.json," + ("a" * 64) + ",prior entry,2026-11-01T00:00:00+00:00\n"
    )
    corrections_path.write_text(",".join(MASTER_CORRECTIONS_COLUMNS) + "\n" + prior_line, encoding="utf-8")

    rows = [
        _make_master_row("Append Target Ltd", "2026-10-21", "271.0", "334.39", "23.39", "1"),
    ]
    _write_master_csv(master_path, rows)
    _write_manifest_and_snapshot(tmp_path, "Append Target Ltd", "2026-10-21", 334.4)

    first = apply_master_price_corrections(
        apply=True,
        master_path=master_path,
        corrections_path=corrections_path,
        root_dir=tmp_path,
    )
    assert len(first["applied"]) == 1
    after_first_text = corrections_path.read_text(encoding="utf-8")
    assert prior_line in after_first_text
    assert len(list(csv.DictReader(corrections_path.open(encoding="utf-8")))) == 2

    # Second --apply must be a complete no-op
    after_first_master_bytes = master_path.read_bytes()
    second = apply_master_price_corrections(
        apply=True,
        master_path=master_path,
        corrections_path=corrections_path,
        root_dir=tmp_path,
    )
    assert second["candidates"] == []
    assert second["applied"] == []
    assert len(second["unchanged"]) == 1
    assert master_path.read_bytes() == after_first_master_bytes
    assert corrections_path.read_text(encoding="utf-8") == after_first_text


def test_recomputed_gain_and_label_match_project_formula(tmp_path: Path) -> None:
    """(h) Recomputed listing_gain_pct and label_good match project Decimal formula when gain moves <= 0.05 pp."""
    assert compute_listing_gain_pct(Decimal("334.40"), Decimal("271.0")) == Decimal("23.39")
    assert compute_label_good(Decimal("10.00")) == 0
    assert compute_label_good(Decimal("10.01")) == 1

    master_path = tmp_path / "data" / "ipo_master.csv"
    corrections_path = tmp_path / "data" / "master_corrections.csv"
    # issue=100, old lp=105.00 (gain=5.00, label=0) -> new lp=105.04 (gain=5.04, diff=0.04 <= 0.05, label=0)
    rows = [
        _make_master_row("Minor Gain Update Ltd", "2026-10-21", "100.0", "105.0", "5.0", "0"),
    ]
    _write_master_csv(master_path, rows)
    _write_manifest_and_snapshot(tmp_path, "Minor Gain Update Ltd", "2026-10-21", 105.04)

    report = apply_master_price_corrections(
        apply=True,
        master_path=master_path,
        corrections_path=corrections_path,
        root_dir=tmp_path,
    )
    assert len(report["applied"]) == 2
    cols_changed = {rec["column"]: rec for rec in report["applied"]}
    assert cols_changed["listing_price"]["new_value"] == "105.04"
    assert cols_changed["listing_gain_pct"]["new_value"] == "5.04"

    updated_rows = list(csv.DictReader(master_path.open(encoding="utf-8")))
    assert updated_rows[0]["listing_price"] == "105.04"
    assert updated_rows[0]["listing_gain_pct"] == "5.04"
    assert updated_rows[0]["label_good"] == "0"


def test_lookup_strictly_by_company_and_listing_date_regardless_of_order(tmp_path: Path) -> None:
    """(i) Lookup and update match strictly by (company, listing_date) regardless of row order."""
    master_path = tmp_path / "data" / "ipo_master.csv"
    corrections_path = tmp_path / "data" / "master_corrections.csv"
    # Place post-cutoff target at index 0, pre-cutoff at index 1, another post-cutoff at index 2
    rows = [
        _make_master_row("Alpha Reordered Ltd", "2026-10-22", "289", "305.01", "5.54", "0"),
        _make_master_row("Alpha Reordered Ltd", "2025-01-10", "289", "305.01", "5.54", "0"),
        _make_master_row("Beta Reordered Ltd", "2026-10-23", "151.0", "159.24", "5.46", "0"),
    ]
    _write_master_csv(master_path, rows)
    _write_manifest_and_snapshot(tmp_path, "Alpha Reordered Ltd", "2026-10-22", 305.0)
    _write_manifest_and_snapshot(tmp_path, "Beta Reordered Ltd", "2026-10-23", 159.25)

    rc = cli_main([
        "--apply",
        "--master-path", str(master_path),
        "--corrections-path", str(corrections_path),
        "--root-dir", str(tmp_path),
    ])
    assert rc == 0

    updated_rows = list(csv.DictReader(master_path.open(encoding="utf-8")))
    assert updated_rows[0]["listing_price"] == "305.0"   # matched (Alpha, 2026-10-22) at index 0
    assert updated_rows[1]["listing_price"] == "305.01"  # same company, pre-cutoff date untouched!
    assert updated_rows[2]["listing_price"] == "159.25"  # matched (Beta, 2026-10-23) at index 2

    corr_rows = list(csv.DictReader(corrections_path.open(encoding="utf-8")))
    assert [(r["row_index"], r["company"], r["listing_date"]) for r in corr_rows] == [
        ("0", "Alpha Reordered Ltd", "2026-10-22"),
        ("2", "Beta Reordered Ltd", "2026-10-23"),
    ]


def test_custom_evidence_dir_and_validate_evidence_called(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify custom evidence_dir support and that standard layout invokes validate_evidence."""
    import scripts.apply_master_price_corrections as mod

    master_path = tmp_path / "master.csv"
    corrections_path = tmp_path / "corrections.csv"
    rows = [
        _make_master_row("Custom Ev Ltd", "2026-10-22", "289", "305.01", "5.54", "0"),
    ]
    _write_master_csv(master_path, rows)

    custom_ev_dir = tmp_path / "custom_actuals"
    custom_ev_dir.mkdir(parents=True, exist_ok=True)
    snap_bytes = b"<html><body>Custom Ev Ltd Open 305.00</body></html>"
    snap_sha = hashlib.sha256(snap_bytes).hexdigest()
    snap_name = f"2026-10-22_custom-ev-ltd_{snap_sha[:12]}.html"
    (custom_ev_dir / snap_name).write_bytes(snap_bytes)
    (custom_ev_dir / "2026-10-22_custom-ev-ltd.manifest.20261202T000000000000Z.json").write_text(
        json.dumps({
            "company": "Custom Ev Ltd",
            "listing_date": "2026-10-22",
            "snapshot_file": snap_name,
            "snapshot_sha256": snap_sha,
            "official_opening_price": 305.0,
            "verification_status": "VERIFIED_IN_SNAPSHOT",
        }),
        encoding="utf-8",
    )

    rep_custom = apply_master_price_corrections(
        apply=True,
        master_path=master_path,
        corrections_path=corrections_path,
        evidence_dir=custom_ev_dir,
    )
    assert len(rep_custom["applied"]) == 1

    # Standard data/evidence/actuals layout calls validate_evidence directly
    std_root = tmp_path / "std"
    std_master = std_root / "data" / "ipo_master.csv"
    _write_master_csv(std_master, [_make_master_row("Std Spy Ltd", "2026-10-21", "271.0", "334.39", "23.39", "1")])
    _write_manifest_and_snapshot(std_root, "Std Spy Ltd", "2026-10-21", 334.4)

    calls: list[str] = []
    orig_validate = mod.validate_evidence

    def spy_validate(row_dict, root_dir=None):
        calls.append(row_dict["company"])
        return orig_validate(row_dict, root_dir=root_dir)

    monkeypatch.setattr(mod, "validate_evidence", spy_validate)
    rep_std = apply_master_price_corrections(
        apply=False,
        master_path=std_master,
        corrections_path=std_root / "data" / "master_corrections.csv",
        evidence_dir=std_root / "data" / "evidence" / "actuals",
    )
    assert calls == ["Std Spy Ltd"]
    assert len(rep_std["candidates"]) == 1

