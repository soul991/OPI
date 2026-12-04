"""Data provenance policy and post-legacy evidence ratchet tests (Phase 34 Part 6)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

import pandas as pd
import pytest

from scripts.promote_forward_rows import validate_evidence

ROOT_DIR = Path(__file__).resolve().parents[1]

# Sole grandfathered post-legacy row lacking A02 manifest metadata (keyed by (company, listing_date), never row index).
GRANDFATHERED_LEGACY_ROWS: frozenset[Tuple[str, str]] = frozenset(
    {("Paras Healthcare Limited", "2026-10-28")}
)


def verify_post_legacy_provenance(
    master_df: Optional[pd.DataFrame] = None,
    *,
    root_dir: Optional[Path] = None,
    evidence_dir: Optional[Path] = None,
    legacy_row_count: int = 731,
    grandfathered_rows: Iterable[Tuple[str, str]] = GRANDFATHERED_LEGACY_ROWS,
) -> List[Tuple[int, str, str, str]]:
    """Enforce validate_evidence on every master row from index 731 onward except grandfathered legacy keys.

    Returns a list of verified (row_index, company, listing_date, reason) tuples and raises
    AssertionError on any unexpected validation failure.
    """
    effective_root = Path(root_dir) if root_dir is not None else ROOT_DIR
    if root_dir is None and evidence_dir is not None:
        ev_path = Path(evidence_dir)
        if ev_path.name == "actuals" and ev_path.parent.name == "evidence" and ev_path.parents[1].name == "data":
            effective_root = ev_path.parents[2]

    if master_df is None:
        master_df = pd.read_csv(effective_root / "data" / "ipo_master.csv")

    if len(master_df) <= legacy_row_count:
        raise AssertionError(
            f"Expected more than {legacy_row_count} master rows for post-legacy provenance check, got {len(master_df)}"
        )

    allowed_exceptions = {(str(c).strip(), str(d).strip()[:10]) for c, d in grandfathered_rows}
    verified: List[Tuple[int, str, str, str]] = []
    failures: List[str] = []

    post_legacy = master_df.iloc[legacy_row_count:]
    for idx, row in post_legacy.iterrows():
        company = str(row.get("company", "")).strip()
        listing_date = str(row.get("listing_date", "")).strip()[:10]
        key = (company, listing_date)
        if key in allowed_exceptions:
            continue

        row_dict = row.to_dict()
        ok, reason = validate_evidence(row_dict, root_dir=effective_root)
        if ok:
            verified.append((int(idx), company, listing_date, reason))
        else:
            failures.append(f"row={idx} ({company}, {listing_date}): {reason}")

    if failures:
        raise AssertionError(
            "Post-legacy provenance ratchet failed for non-grandfathered rows:\n  - "
            + "\n  - ".join(failures)
        )
    return verified


def _write_verified_stub_manifest(
    root: Path,
    *,
    company: str,
    listing_date: str,
    slug: str,
    issue_price: float,
    opening_price: float,
) -> None:
    actuals_dir = root / "data" / "evidence" / "actuals"
    actuals_dir.mkdir(parents=True, exist_ok=True)
    snap_name = f"{listing_date}_{slug}_stub.html"
    snap_path = actuals_dir / snap_name
    snap_bytes = f"<html><body>{company} Open {opening_price}</body></html>".encode("utf-8")
    snap_path.write_bytes(snap_bytes)
    snap_sha = hashlib.sha256(snap_bytes).hexdigest()

    manifest = {
        "company": company,
        "listing_date": listing_date,
        "snapshot_file": snap_name,
        "snapshot_path": f"data/evidence/actuals/{snap_name}",
        "snapshot_sha256": snap_sha,
        "issue_price_in_prediction": issue_price,
        "official_opening_price": opening_price,
        "verification_status": "VERIFIED_IN_SNAPSHOT",
        "written_at": "2026-12-02T00:00:00+00:00",
    }
    manifest_path = actuals_dir / f"{listing_date}_{slug}.manifest.20261202T000000000000Z.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def _build_synthetic_master(post_rows: List[dict]) -> pd.DataFrame:
    legacy_rows = [
        {"company": f"Legacy Co {i}", "listing_date": "2026-10-08", "issue_price": 100.0, "listing_price": 110.0}
        for i in range(731)
    ]
    return pd.DataFrame(legacy_rows + post_rows)


def test_post_730_master_rows_pass_validate_evidence_ratchet():
    """All rows from index 731 onward pass validate_evidence except grandfathered Paras Healthcare Limited."""
    df = pd.read_csv(ROOT_DIR / "data" / "ipo_master.csv")
    verified = verify_post_legacy_provenance(df, root_dir=ROOT_DIR)
    # 731..743 = 13 rows minus 1 grandfathered Paras row = at least 12 verified rows (safe as master grows).
    assert len(verified) >= 12
    verified_keys = {(c, d) for _, c, d, _ in verified}
    assert ("HD Fire Protect Limited", "2026-10-21") in verified_keys
    assert ("Bombay Coated & Special Steels", "2026-11-05") in verified_keys
    assert ("Paras Healthcare Limited", "2026-10-28") not in verified_keys


def test_provenance_ratchet_fails_when_unverified_row_appended(tmp_path: Path):
    """Appending a new post-730 row lacking a verified manifest must trip the provenance ratchet."""
    _write_verified_stub_manifest(
        tmp_path,
        company="Verified Alpha Ltd",
        listing_date="2026-10-21",
        slug="verified-alpha-ltd",
        issue_price=100.0,
        opening_price=120.0,
    )
    _write_verified_stub_manifest(
        tmp_path,
        company="Verified Beta Ltd",
        listing_date="2026-11-05",
        slug="verified-beta-ltd",
        issue_price=200.0,
        opening_price=220.0,
    )

    valid_post = [
        {"company": "Verified Alpha Ltd", "listing_date": "2026-10-21", "issue_price": 100.0, "listing_price": 120.0},
        {"company": "Paras Healthcare Limited", "listing_date": "2026-10-28", "issue_price": 693.0, "listing_price": 720.03},
        {"company": "Verified Beta Ltd", "listing_date": "2026-11-05", "issue_price": 200.0, "listing_price": 220.0},
    ]
    df_valid = _build_synthetic_master(valid_post)
    verified = verify_post_legacy_provenance(df_valid, root_dir=tmp_path)
    assert len(verified) == 2

    # Keying is by (company, listing_date), NOT row index: moving Paras to another index stays grandfathered,
    # while appending row 745 (or any unverified non-Paras row) raises AssertionError.
    reordered_post = [
        {"company": "Verified Alpha Ltd", "listing_date": "2026-10-21", "issue_price": 100.0, "listing_price": 120.0},
        {"company": "Verified Beta Ltd", "listing_date": "2026-11-05", "issue_price": 200.0, "listing_price": 220.0},
        {"company": "Paras Healthcare Limited", "listing_date": "2026-10-28", "issue_price": 693.0, "listing_price": 720.03},
    ]
    assert len(verify_post_legacy_provenance(_build_synthetic_master(reordered_post), root_dir=tmp_path)) == 2

    unverified_post = valid_post + [
        {"company": "Unverified Appended IPO", "listing_date": "2026-12-03", "issue_price": 150.0, "listing_price": 165.0}
    ]
    df_bad = _build_synthetic_master(unverified_post)
    with pytest.raises(AssertionError, match="Unverified Appended IPO"):
        verify_post_legacy_provenance(df_bad, root_dir=tmp_path)


def test_phase35_legacy_corrections_have_independent_snapshots():
    import csv
    root = ROOT_DIR / "data"
    with (root / "master_corrections.csv").open() as f:
        ledger = list(csv.DictReader(f))
    with (root / "ipo_master.csv").open() as f:
        master = list(csv.DictReader(f))
    for company, expected in [
        ("Hdfc Asset Management Company", {"sub_qib": "192.26", "sub_nii": "195.15", "sub_total": "82.99"}),
        ("Vidya Wires", {"listing_price": "52.0", "listing_gain_pct": "0.0"}),
    ]:
        changes = [r for r in ledger if r["company"] == company]
        assert {r["column"]: r["new_value"] for r in changes} == expected
        for r in changes:
            row = master[int(r["row_index"])]
            assert (row["company"], row["listing_date"], row[r["column"]]) == (company, r["listing_date"], r["new_value"])
            manifest = root / "evidence" / r["manifest_filename"]
            assert hashlib.sha256(manifest.read_bytes()).hexdigest() == r["manifest_sha256"]
            sources = json.loads(manifest.read_text())["sources"]
            assert len(sources) >= 2
            for source in sources:
                assert hashlib.sha256((manifest.parent / source["file"]).read_bytes()).hexdigest() == source["sha256"]
