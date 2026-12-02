"""Strict evidence validation tests for scripts/promote_forward_rows.py (Phase 27 A02 / Part 5)."""

import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest

from opi.actuals import write_immutable, write_manifest_revision
from scripts.promote_forward_rows import (
    ALLOWED_VERIFICATION_STATUSES,
    MASTER_COLUMNS,
    check_forward_row_eligibility,
    find_verified_evidence,
    promote_forward_rows,
    validate_evidence,
)


def _make_row(
    company: str = "Acme Tech Limited",
    listing_date: str = "2026-11-25",
    actual_gain_pct: str = "20.0",
    issue_price: float = 100.0,
    issue_size_cr: float = 500.0,
    notes: str = "Closed 2026-11-22; actuals recorded",
    extra_cols: dict | None = None,
    extra_features: dict | None = None,
) -> pd.Series:
    feats = {
        "sector": "IT & Technology",
        "exchange": "NSE",
        "issue_price": issue_price,
        "issue_size_cr": issue_size_cr,
        "fresh_issue_pct": 50.0,
        "ofs_pct": 50.0,
        "lot_size": 50,
        "sub_qib": 10.0,
        "sub_nii": 5.0,
        "sub_retail": 3.0,
        "sub_total": 6.0,
        "gmp_pct": 15.0,
        "source_urls": "https://www.chittorgarh.com/ipo/acme-tech-ipo/1/",
    }
    if extra_features:
        feats.update(extra_features)
    data = {
        "scored_at": "2026-11-22T19:00:00+05:30",
        "company": company,
        "open_date": "2026-11-20",
        "close_date": "2026-11-22",
        "listing_date": listing_date,
        "features_snapshot_json": json.dumps(feats),
        "pred_gain_pct": "18.0",
        "pred_prob_gt10": "0.80",
        "gmp_pct_at_scoring": "15.0",
        "actual_gain_pct": actual_gain_pct,
        "status": "FORWARD",
        "notes": notes,
    }
    if extra_cols:
        data.update(extra_cols)
    return pd.Series(data)


def _write_revisioned_evidence(
    root: Path,
    *,
    stem: str,
    company: str = "Acme Tech Limited",
    listing_date: str = "2026-11-25",
    verification_status: str | None = "VERIFIED_IN_SNAPSHOT",
    official_opening_price: float | None = 120.0,
    snap_bytes: bytes = b"<html><body>Acme Tech Limited 2026-11-25 Open 120.00</body></html>",
    override_sha: str | None = None,
    override_snapshot_path: str | None = None,
    override_snapshot_file: str | None = None,
    write_snapshot: bool = True,
) -> tuple[Path | None, Path]:
    actuals_dir = root / "data" / "evidence" / "actuals"
    actuals_dir.mkdir(parents=True, exist_ok=True)
    snap_path: Path | None = None
    if write_snapshot:
        snap_path = write_immutable(actuals_dir, stem, ".html", snap_bytes)
    snap_sha = hashlib.sha256(snap_bytes).hexdigest() if override_sha is None else override_sha

    manifest_payload: dict = {
        "company": company,
        "listing_date": listing_date,
    }
    if verification_status is not None:
        manifest_payload["verification_status"] = verification_status
    if official_opening_price is not None:
        manifest_payload["official_opening_price"] = official_opening_price
    if override_snapshot_path is not None:
        manifest_payload["snapshot_path"] = override_snapshot_path
    elif snap_path is not None:
        manifest_payload["snapshot_path"] = f"data/evidence/actuals/{snap_path.name}"
    if override_snapshot_file is not None:
        manifest_payload["snapshot_file"] = override_snapshot_file
    elif snap_path is not None:
        manifest_payload["snapshot_file"] = snap_path.name
    manifest_payload["snapshot_sha256"] = snap_sha

    manifest_path = write_manifest_revision(actuals_dir, stem, manifest_payload)
    # write_manifest_revision falls back if snapshot_sha256 was None; allow explicit override
    if override_sha == "":
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        raw["snapshot_sha256"] = ""
        manifest_path.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
    return snap_path, manifest_path


def test_allowed_verification_statuses_match_actuals():
    assert ALLOWED_VERIFICATION_STATUSES == frozenset({
        "VERIFIED_IN_SNAPSHOT",
        "VERIFIED_TIER2_CROSS_CHECKED",
        "VERIFIED_TIER2B_DUAL_SOURCE",
        "VERIFIED_TIER2_ARBITRATED",
    })


def test_validate_evidence_accepts_one_positional_arg():
    """validate_evidence(row) must be callable with 1 positional argument."""
    row = _make_row(company="Nonexistent Unit Test IPO", listing_date="2099-01-01")
    ok, reason = validate_evidence(row)
    assert ok is False
    assert "Missing verified evidence snapshot and manifest on disk" in reason


@pytest.mark.parametrize("status", sorted(ALLOWED_VERIFICATION_STATUSES))
def test_validate_evidence_accepts_all_allowed_statuses(tmp_path: Path, status: str):
    company = "Acme Tech Limited"
    listing_date = "2026-11-25"
    _write_revisioned_evidence(
        tmp_path,
        stem=f"{listing_date}_acme-tech-limited",
        company=company,
        listing_date=listing_date,
        verification_status=status,
        official_opening_price=120.5,
    )
    row = _make_row(company=company, listing_date=listing_date)
    ok, reason = validate_evidence(row, root_dir=tmp_path)
    assert ok is True, f"Expected status {status} to pass, got: {reason}"


def test_validate_evidence_rejects_bad_status(tmp_path: Path):
    company = "Acme Tech Limited"
    listing_date = "2026-11-25"
    _write_revisioned_evidence(
        tmp_path,
        stem=f"{listing_date}_acme-tech-limited",
        company=company,
        listing_date=listing_date,
        verification_status="PENDING_REVIEW",
    )
    row = _make_row(company=company, listing_date=listing_date)
    ok, reason = validate_evidence(row, root_dir=tmp_path)
    assert ok is False
    assert "verification_status" in reason


def test_validate_evidence_rejects_company_slug_mismatch(tmp_path: Path):
    listing_date = "2026-11-25"
    _write_revisioned_evidence(
        tmp_path,
        stem=f"{listing_date}_acme-tech-limited",
        company="Different Company Limited",
        listing_date=listing_date,
    )
    row = _make_row(company="Acme Tech Limited", listing_date=listing_date)
    ok, reason = validate_evidence(row, root_dir=tmp_path)
    assert ok is False
    assert "company" in reason.lower() or "slug" in reason.lower()


def test_validate_evidence_rejects_listing_date_mismatch(tmp_path: Path):
    company = "Acme Tech Limited"
    _write_revisioned_evidence(
        tmp_path,
        stem="2026-11-25_acme-tech-limited",
        company=company,
        listing_date="2026-11-26",
    )
    row = _make_row(company=company, listing_date="2026-11-25")
    ok, reason = validate_evidence(row, root_dir=tmp_path)
    assert ok is False
    assert "listing_date" in reason.lower() or "date" in reason.lower()


def test_validate_evidence_rejects_missing_snapshot_file(tmp_path: Path):
    company = "Acme Tech Limited"
    listing_date = "2026-11-25"
    _write_revisioned_evidence(
        tmp_path,
        stem=f"{listing_date}_acme-tech-limited",
        company=company,
        listing_date=listing_date,
        override_snapshot_path=f"data/evidence/actuals/{listing_date}_acme-tech-limited_missing.html",
        override_snapshot_file=f"{listing_date}_acme-tech-limited_missing.html",
        write_snapshot=False,
    )
    row = _make_row(company=company, listing_date=listing_date)
    ok, reason = validate_evidence(row, root_dir=tmp_path)
    assert ok is False
    assert "snapshot" in reason.lower()


def test_validate_evidence_rejects_empty_snapshot_file(tmp_path: Path):
    company = "Acme Tech Limited"
    listing_date = "2026-11-25"
    actuals_dir = tmp_path / "data" / "evidence" / "actuals"
    snap_path = write_immutable(actuals_dir, f"{listing_date}_acme-tech-limited", ".html", b"")
    write_manifest_revision(
        actuals_dir,
        f"{listing_date}_acme-tech-limited",
        {
            "company": company,
            "listing_date": listing_date,
            "verification_status": "VERIFIED_IN_SNAPSHOT",
            "official_opening_price": 120.0,
            "snapshot_file": snap_path.name,
            "snapshot_path": f"data/evidence/actuals/{snap_path.name}",
            "snapshot_sha256": hashlib.sha256(b"").hexdigest(),
        },
    )
    row = _make_row(company=company, listing_date=listing_date)
    ok, reason = validate_evidence(row, root_dir=tmp_path)
    assert ok is False
    assert "empty" in reason.lower()


def test_validate_evidence_rejects_snapshot_path_traversal(tmp_path: Path):
    company = "Acme Tech Limited"
    listing_date = "2026-11-25"
    outside_file = tmp_path / "secret.txt"
    outside_bytes = b"outside data"
    outside_file.write_bytes(outside_bytes)
    _write_revisioned_evidence(
        tmp_path,
        stem=f"{listing_date}_acme-tech-limited",
        company=company,
        listing_date=listing_date,
        override_snapshot_path="../../../secret.txt",
        override_snapshot_file="secret.txt",
        override_sha=hashlib.sha256(outside_bytes).hexdigest(),
        write_snapshot=False,
    )
    row = _make_row(company=company, listing_date=listing_date)
    ok, reason = validate_evidence(row, root_dir=tmp_path)
    assert ok is False
    assert "escape" in reason.lower() or "outside" in reason.lower() or "directory" in reason.lower()


def test_validate_evidence_rejects_sha256_mismatch(tmp_path: Path):
    company = "Acme Tech Limited"
    listing_date = "2026-11-25"
    _write_revisioned_evidence(
        tmp_path,
        stem=f"{listing_date}_acme-tech-limited",
        company=company,
        listing_date=listing_date,
        override_sha="0" * 64,
    )
    row = _make_row(company=company, listing_date=listing_date)
    ok, reason = validate_evidence(row, root_dir=tmp_path)
    assert ok is False
    assert "sha" in reason.lower() or "hash" in reason.lower()
    assert find_verified_evidence(company, listing_date, root_dir=tmp_path) is None


@pytest.mark.parametrize(
    "notes,extra_cols",
    [
        ("not verified", None),
        ("Verified", None),
        ("outcome_source=tier1; snapshot=data/evidence/actuals/fake.html", None),
        ("No note", {"official_opening_price": "120.0"}),
    ],
)
def test_check_eligibility_rejects_note_and_row_price_bypasses_without_manifest(
    tmp_path: Path, notes: str, extra_cols: dict | None
):
    master_df = pd.DataFrame(columns=MASTER_COLUMNS)
    row = _make_row(notes=notes, extra_cols=extra_cols)
    ok, reason, _ = check_forward_row_eligibility(row, master_df, root_dir=tmp_path)
    assert ok is False
    assert "Missing verified evidence snapshot and manifest on disk" in reason


def test_validate_and_promote_rejects_missing_official_opening_price_no_backcalc(tmp_path: Path):
    """Missing official_opening_price must be rejected and NEVER back-calculated from gain or features."""
    company = "No Open Price IPO"
    listing_date = "2026-11-25"
    _write_revisioned_evidence(
        tmp_path,
        stem=f"{listing_date}_no-open-price-ipo",
        company=company,
        listing_date=listing_date,
        official_opening_price=None,
    )
    row = _make_row(
        company=company,
        listing_date=listing_date,
        actual_gain_pct="25.0",
        issue_price=100.0,
        extra_cols={"official_opening_price": "125.0"},
        extra_features={"listing_price": 125.0},
    )
    ok, reason = validate_evidence(row, root_dir=tmp_path)
    assert ok is False
    assert "official_opening_price" in reason

    log_file = tmp_path / "predictions" / "prediction_log.csv"
    log_file.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([row.to_dict()]).to_csv(log_file, index=False)

    master_file = tmp_path / "data" / "ipo_master.csv"
    pd.DataFrame(columns=MASTER_COLUMNS).to_csv(master_file, index=False)
    prom_file = tmp_path / "data" / "promotions.csv"

    promoted = promote_forward_rows(
        apply=True,
        log_path=log_file,
        master_path=master_file,
        promotions_path=prom_file,
    )
    assert promoted == []
    assert len(pd.read_csv(master_file)) == 0
    assert not prom_file.exists()


def test_validate_evidence_rejects_paras_style_legacy_manifest_missing_status_and_hash(tmp_path: Path):
    """Paras-style corrected legacy manifest lacking verification_status and snapshot_sha256 must fail,
    even if a superseded Tier 2 manifest exists for the same company/date.
    """
    actuals_dir = tmp_path / "data" / "evidence" / "actuals"
    actuals_dir.mkdir(parents=True, exist_ok=True)
    company = "Paras Healthcare Limited"
    listing_date = "2026-10-28"
    slug = "paras-healthcare-limited"

    # Superseded Tier 2 manifest that would pass on its own
    superseded_bytes = b"yfinance open 721.0"
    superseded_snap = actuals_dir / f"{listing_date}_{slug}_fe823e2ba992.txt"
    superseded_snap.write_bytes(superseded_bytes)
    superseded_manifest = actuals_dir / f"{listing_date}_{slug}_fe823e2ba992.json"
    superseded_manifest.write_text(
        json.dumps({
            "company": company,
            "listing_date": listing_date,
            "verification_status": "VERIFIED_TIER2_CROSS_CHECKED",
            "official_opening_price": 721.0,
            "snapshot_path": f"data/evidence/actuals/{superseded_snap.name}",
            "snapshot_sha256": hashlib.sha256(superseded_bytes).hexdigest(),
        }),
        encoding="utf-8",
    )

    # Corrected Tier 2b legacy manifest (Paras-style: no verification_status, no snapshot_sha256, no official_opening_price)
    paras_manifest = actuals_dir / f"{listing_date}_{slug}_chittorgarh_tier2b.json"
    paras_manifest.write_text(
        json.dumps({
            "company": company,
            "listing_date": listing_date,
            "source_role": "tier2b_primary",
            "content_sha256": "162b4ffeefb522ef241c9565c78cd4c0ff1c8f0a045fbbc85fe6ac3468c62c45",
            "parsed_open_price": 720.0,
        }),
        encoding="utf-8",
    )

    corr_file = tmp_path / "predictions" / "outcome_corrections.csv"
    corr_file.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{
        "company": company,
        "listing_date": listing_date,
        "field": "actual_gain_pct",
        "old_value": "4.04",
        "new_value": "3.90",
        "reason": "Corrected via Tier 2b",
        "evidence_path": f"data/evidence/actuals/{paras_manifest.name}",
        "tier": "tier2b",
        "corrected_at": "2026-10-30T20:22:13+00:00",
    }]).to_csv(corr_file, index=False)

    row = _make_row(company=company, listing_date=listing_date, actual_gain_pct="4.04", issue_price=693.0)
    ok, reason = validate_evidence(row, root_dir=tmp_path)
    assert ok is False
    assert "verification_status" in reason


def test_validate_evidence_accepts_valid_legacy_manifest(tmp_path: Path):
    """A legacy manifest (legacy: True) passes ONLY when status, slug, date, hash, snapshot, and open price all validate."""
    actuals_dir = tmp_path / "data" / "evidence" / "actuals"
    actuals_dir.mkdir(parents=True, exist_ok=True)
    company = "Legacy Valid IPO"
    listing_date = "2026-11-10"
    slug = "legacy-valid-ipo"

    snap_bytes = b"<html><body>Legacy Valid IPO 2026-11-10 Open 250.50</body></html>"
    snap_path = actuals_dir / f"{listing_date}_{slug}_deadbeef1234.html"
    snap_path.write_bytes(snap_bytes)

    manifest_path = actuals_dir / f"{listing_date}_{slug}_deadbeef1234.json"
    manifest_path.write_text(
        json.dumps({
            "company": company,
            "listing_date": listing_date,
            "verification_status": "VERIFIED_IN_SNAPSHOT",
            "official_opening_price": 250.5,
            "snapshot_path": f"data/evidence/actuals/{snap_path.name}",
            "snapshot_sha256": hashlib.sha256(snap_bytes).hexdigest(),
        }),
        encoding="utf-8",
    )

    row = _make_row(company=company, listing_date=listing_date, actual_gain_pct="25.25", issue_price=200.0)
    ok, reason = validate_evidence(row, root_dir=tmp_path)
    assert ok is True, f"Expected valid legacy manifest to pass, got: {reason}"


def test_dry_run_prints_rejected_reasons_and_apply_writes_only_validated_rows(tmp_path: Path, capsys):
    """Dry-run prints every rejected row with its exact reason; apply writes only validated rows."""
    good_co = "Good Evidence Corp"
    bad_co = "Tampered Hash Corp"
    note_co = "Note Only Corp"
    listing_date = "2026-11-25"

    _write_revisioned_evidence(
        tmp_path,
        stem=f"{listing_date}_good-evidence-corp",
        company=good_co,
        listing_date=listing_date,
        verification_status="VERIFIED_TIER2_CROSS_CHECKED",
        official_opening_price=123.45,
    )
    _write_revisioned_evidence(
        tmp_path,
        stem=f"{listing_date}_tampered-hash-corp",
        company=bad_co,
        listing_date=listing_date,
        verification_status="VERIFIED_IN_SNAPSHOT",
        official_opening_price=150.0,
        override_sha="f" * 64,
    )

    log_file = tmp_path / "predictions" / "prediction_log.csv"
    log_file.parent.mkdir(parents=True, exist_ok=True)
    rows = [
        _make_row(company=good_co, listing_date=listing_date, actual_gain_pct="23.45", issue_price=100.0).to_dict(),
        _make_row(company=bad_co, listing_date=listing_date, actual_gain_pct="50.00", issue_price=100.0).to_dict(),
        _make_row(company=note_co, listing_date=listing_date, actual_gain_pct="10.00", issue_price=100.0, notes="Verified").to_dict(),
    ]
    pd.DataFrame(rows).to_csv(log_file, index=False)

    master_file = tmp_path / "data" / "ipo_master.csv"
    pd.DataFrame(columns=MASTER_COLUMNS).to_csv(master_file, index=False)
    prom_file = tmp_path / "data" / "promotions.csv"

    dry_res = promote_forward_rows(
        apply=False,
        log_path=log_file,
        master_path=master_file,
        promotions_path=prom_file,
    )
    captured = capsys.readouterr().out
    assert len(dry_res) == 1
    assert dry_res[0]["log_row"]["company"] == good_co
    assert bad_co in captured
    assert "SHA-256 mismatch" in captured
    assert note_co in captured
    assert "Missing verified evidence snapshot and manifest on disk" in captured
    assert len(pd.read_csv(master_file)) == 0
    assert not prom_file.exists()

    apply_res = promote_forward_rows(
        apply=True,
        log_path=log_file,
        master_path=master_file,
        promotions_path=prom_file,
    )
    assert len(apply_res) == 1
    m_df = pd.read_csv(master_file, dtype=str, keep_default_na=False)
    assert list(m_df["company"]) == [good_co]
    # Preserve the exact verified opening price.
    assert m_df.iloc[0]["listing_price"] == "123.45"
    p_df = pd.read_csv(prom_file, dtype=str, keep_default_na=False)
    assert list(p_df["company"]) == [good_co]


def test_validate_evidence_rejects_empty_and_missing_sha256(tmp_path: Path):
    company = "Empty Hash Corp"
    listing_date = "2026-11-25"
    _write_revisioned_evidence(
        tmp_path,
        stem=f"{listing_date}_empty-hash-corp",
        company=company,
        listing_date=listing_date,
        override_sha="",
    )
    row = _make_row(company=company, listing_date=listing_date)
    ok, reason = validate_evidence(row, root_dir=tmp_path)
    assert ok is False
    assert "snapshot_sha256" in reason


@pytest.mark.parametrize("bad_price", [0, 0.0, -10.5, "abc"])
def test_validate_evidence_rejects_invalid_or_nonpositive_opening_price(tmp_path: Path, bad_price):
    company = "Bad Open Price Corp"
    listing_date = "2026-11-25"
    _write_revisioned_evidence(
        tmp_path,
        stem=f"{listing_date}_bad-open-price-corp",
        company=company,
        listing_date=listing_date,
        official_opening_price=bad_price,
    )
    row = _make_row(company=company, listing_date=listing_date)
    ok, reason = validate_evidence(row, root_dir=tmp_path)
    assert ok is False
    assert "official_opening_price" in reason


def test_validate_evidence_accepts_snapshot_file_without_snapshot_path(tmp_path: Path):
    """Manifest with only snapshot_file (no snapshot_path) resolves inside actuals_dir and passes."""
    company = "Snapshot File Only Corp"
    listing_date = "2026-11-25"
    actuals_dir = tmp_path / "data" / "evidence" / "actuals"
    snap_bytes = b"<html><body>Snapshot File Only Corp Open 142.0</body></html>"
    snap_path = write_immutable(actuals_dir, f"{listing_date}_snapshot-file-only-corp", ".html", snap_bytes)
    manifest_path = write_manifest_revision(
        actuals_dir,
        f"{listing_date}_snapshot-file-only-corp",
        {
            "company": company,
            "listing_date": listing_date,
            "verification_status": "VERIFIED_TIER2_ARBITRATED",
            "official_opening_price": 142.0,
            "snapshot_file": snap_path.name,
            "snapshot_sha256": hashlib.sha256(snap_bytes).hexdigest(),
        },
    )
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert "snapshot_path" not in data

    row = _make_row(company=company, listing_date=listing_date)
    ok, reason = validate_evidence(row, root_dir=tmp_path)
    assert ok is True, reason


def test_promote_forward_rows_honors_explicit_root_dir(tmp_path: Path):
    """Explicit root_dir parameter overrides log_path parent inference."""
    ev_root = tmp_path / "custom_root"
    company = "Explicit Root Corp"
    listing_date = "2026-11-25"
    _write_revisioned_evidence(
        ev_root,
        stem=f"{listing_date}_explicit-root-corp",
        company=company,
        listing_date=listing_date,
        verification_status="VERIFIED_TIER2B_DUAL_SOURCE",
        official_opening_price=215.25,
    )

    log_file = tmp_path / "somewhere_else" / "log.csv"
    log_file.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([_make_row(company=company, listing_date=listing_date, actual_gain_pct="115.25").to_dict()]).to_csv(log_file, index=False)

    master_file = tmp_path / "master.csv"
    pd.DataFrame(columns=MASTER_COLUMNS).to_csv(master_file, index=False)
    prom_file = tmp_path / "promotions.csv"

    res = promote_forward_rows(
        apply=True,
        log_path=log_file,
        master_path=master_file,
        promotions_path=prom_file,
        root_dir=ev_root,
    )
    assert len(res) == 1
    m_df = pd.read_csv(master_file, dtype=str, keep_default_na=False)
    assert m_df.iloc[0]["listing_price"] == "215.25"
    p_df = pd.read_csv(prom_file, dtype=str, keep_default_na=False)
    assert p_df.iloc[0]["evidence_paths"].startswith("data/evidence/actuals/")



@pytest.mark.parametrize(("issue_price", "logged_gain"), [(100, "30"), (100, "20.001"), (0, "20")])
def test_promotion_requires_gain_from_verified_open(tmp_path, issue_price, logged_gain):
    _write_revisioned_evidence(tmp_path, stem="2026-11-25_acme-tech-limited")
    row = _make_row(issue_price=issue_price, actual_gain_pct=logged_gain)
    eligible, reason, _ = check_forward_row_eligibility(row, pd.DataFrame(), root_dir=tmp_path)
    assert not eligible
    assert "price" in reason.lower()
