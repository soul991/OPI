"""Tests for immutable evidence storage, manifest revisions, and reader resolution (A03)."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

import opi.actuals as actuals
import opi.log as opi_log
from opi.actuals import (
    ActualsEvidenceError,
    execute_two_tier_outcome_chain,
    latest_manifest,
    persist_pending_actuals_evidence,
    record_actual_from_tier2_arbitrated,
    record_actual_from_tier2b,
    write_immutable,
    write_manifest_revision,
)
from opi.log import LOG_COLUMNS, update_actual_outcome
from scripts.forward_mae import compute_forward_cohort_mae
from scripts.forward_report import generate_markdown_results_table
from scripts.promote_forward_rows import validate_evidence


def _write_synthetic_log(path: Path, *, company: str, listing_date: str, issue_price: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=LOG_COLUMNS)
        writer.writeheader()
        writer.writerow(
            {
                "scored_at": "2026-10-20T09:00:00+05:30",
                "company": company,
                "open_date": "2026-10-22",
                "close_date": "2026-10-24",
                "listing_date": listing_date,
                "features_snapshot_json": json.dumps({"issue_price": issue_price}),
                "pred_gain_pct": "12.50",
                "pred_prob_gt10": "0.70",
                "gmp_pct_at_scoring": "10.0",
                "actual_gain_pct": "",
                "status": "FORWARD",
                "notes": "",
            }
        )


def test_write_immutable_creates_hashed_file_and_normalizes_ext(tmp_path: Path):
    payload_a = b"<html><body>alpha</body></html>"
    sha_a = hashlib.sha256(payload_a).hexdigest()

    p1 = write_immutable(tmp_path, "2026-11-01_acme", "html", payload_a)
    p2 = write_immutable(tmp_path, "2026-11-01_acme", ".txt", b"plain")
    p3 = write_immutable(tmp_path, "2026-11-01_acme_noext", "", b"raw")

    assert p1 == tmp_path / f"2026-11-01_acme.{sha_a[:16]}.html"
    assert p1.read_bytes() == payload_a
    assert p2.name == f"2026-11-01_acme.{hashlib.sha256(b'plain').hexdigest()[:16]}.txt"
    assert p3.name == f"2026-11-01_acme_noext.{hashlib.sha256(b'raw').hexdigest()[:16]}"


def test_write_immutable_identical_bytes_is_noop(tmp_path: Path):
    payload = b"identical-payload-bytes"
    p1 = write_immutable(tmp_path, "snap", ".txt", payload)
    stat_before = p1.stat()

    p2 = write_immutable(tmp_path, "snap", "txt", payload)
    stat_after = p2.stat()

    assert p2 == p1
    assert stat_after.st_ino == stat_before.st_ino
    assert stat_after.st_mtime_ns == stat_before.st_mtime_ns
    assert len(list(tmp_path.iterdir())) == 1


def test_write_immutable_changed_bytes_creates_new_file_preserving_original(tmp_path: Path):
    v1 = b"first fetch bytes"
    v2 = b"second fetch bytes"

    p1 = write_immutable(tmp_path, "2026-11-01_acme", ".txt", v1)
    p2 = write_immutable(tmp_path, "2026-11-01_acme", ".txt", v2)

    assert p1 != p2
    assert p1.read_bytes() == v1
    assert p2.read_bytes() == v2
    assert len(list(tmp_path.iterdir())) == 2


def test_write_immutable_hash_collision_raises_without_overwriting(tmp_path: Path):
    payload = b"expected-payload"
    digest16 = hashlib.sha256(payload).hexdigest()[:16]
    existing = tmp_path / f"collide.{digest16}.txt"
    existing.write_bytes(b"preexisting-corrupt-bytes")

    with pytest.raises(ActualsEvidenceError):
        write_immutable(tmp_path, "collide", ".txt", payload)

    assert existing.read_bytes() == b"preexisting-corrupt-bytes"


def test_write_manifest_revision_chain_and_latest_manifest(tmp_path: Path):
    stem = "2026-11-01_acme"
    snap1 = write_immutable(tmp_path, stem, ".txt", b"snap-1")
    sha1 = hashlib.sha256(b"snap-1").hexdigest()

    rev1_path = write_manifest_revision(
        tmp_path,
        stem,
        {
            "company": "Acme Ltd",
            "listing_date": "2026-11-01",
            "snapshot_file": snap1.name,
            "snapshot_sha256": sha1,
            "official_opening_price": 120.0,
            "_manifest_path": "/should/not/persist",
            "legacy": True,
        },
    )

    assert re.match(rf"^{re.escape(stem)}\.manifest\.\d{{8}}T\d{{12}}Z\.json$", rev1_path.name)
    assert not (tmp_path / f"{stem}.manifest.json").exists()
    assert not (tmp_path / "latest.json").exists()

    rev1_disk = json.loads(rev1_path.read_text(encoding="utf-8"))
    assert rev1_disk["supersedes"] is None
    assert rev1_disk["snapshot_file"] == snap1.name
    assert rev1_disk["snapshot_sha256"] == sha1
    assert "written_at" in rev1_disk
    assert "_manifest_path" not in rev1_disk
    assert "legacy" not in rev1_disk

    snap2 = write_immutable(tmp_path, stem, ".txt", b"snap-2")
    sha2 = hashlib.sha256(b"snap-2").hexdigest()
    rev2_path = write_manifest_revision(
        tmp_path,
        stem,
        {
            "company": "Acme Ltd",
            "listing_date": "2026-11-01",
            "snapshot_file": snap2.name,
            "snapshot_sha256": sha2,
            "official_opening_price": 122.0,
        },
    )

    rev2_disk = json.loads(rev2_path.read_text(encoding="utf-8"))
    assert rev2_disk["supersedes"] == rev1_path.name
    assert rev1_path.exists()
    assert json.loads(rev1_path.read_text(encoding="utf-8"))["official_opening_price"] == 120.0

    resolved = latest_manifest(tmp_path, stem)
    assert resolved is not None
    assert resolved["legacy"] is False
    assert resolved["_manifest_path"] == str(rev2_path)
    assert resolved["official_opening_price"] == 122.0


def test_write_manifest_revision_bumps_microsecond_on_timestamp_collision(tmp_path: Path, monkeypatch):
    fixed_dt = datetime(2026, 11, 1, 10, 0, 0, 123456, tzinfo=timezone.utc)

    class _FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed_dt

    monkeypatch.setattr(actuals, "datetime", _FrozenDateTime)

    stem = "2026-11-01_frozen"
    p1 = write_manifest_revision(
        tmp_path,
        stem,
        {"company": "Frozen Ltd", "snapshot_file": "a.txt", "snapshot_sha256": "11"},
    )
    p2 = write_manifest_revision(
        tmp_path,
        stem,
        {"company": "Frozen Ltd", "snapshot_file": "b.txt", "snapshot_sha256": "22"},
    )

    assert p1.name == f"{stem}.manifest.20261101T100000123456Z.json"
    assert p2.name == f"{stem}.manifest.20261101T100000123457Z.json"
    assert json.loads(p2.read_text(encoding="utf-8"))["supersedes"] == p1.name


def test_latest_manifest_legacy_fallback_tier2b_and_stem_boundary(tmp_path: Path):
    # Boundary isolation: acme must not match acme-india
    (tmp_path / "2026-11-01_acme-india_tier1.json").write_text(
        json.dumps(
            {
                "company": "Acme India",
                "listing_date": "2026-11-01",
                "verification_status": "VERIFIED_IN_SNAPSHOT",
                "snapshot_sha256": "deadbeef",
                "official_opening_price": 999.0,
            }
        ),
        encoding="utf-8",
    )
    assert latest_manifest(tmp_path, "2026-11-01_acme") is None

    # Exact legacy .manifest.json fallback + superseding revision leaves legacy untouched
    legacy_pending = tmp_path / "2026-11-02_pending.manifest.json"
    legacy_pending_bytes = json.dumps({"company": "Pending Co", "status": "PENDING_REVIEW", "sources": []}).encode("utf-8")
    legacy_pending.write_bytes(legacy_pending_bytes)

    res_legacy = latest_manifest(tmp_path, "2026-11-02_pending")
    assert res_legacy is not None
    assert res_legacy["legacy"] is True
    assert res_legacy["_manifest_path"] == str(legacy_pending)

    rev_after_legacy = write_manifest_revision(
        tmp_path,
        "2026-11-02_pending",
        {"company": "Pending Co", "status": "PENDING_REVIEW", "sources": [], "snapshot_file": None, "snapshot_sha256": None},
    )
    assert json.loads(rev_after_legacy.read_text(encoding="utf-8"))["supersedes"] == legacy_pending.name
    assert legacy_pending.read_bytes() == legacy_pending_bytes

    res_rev = latest_manifest(tmp_path, "2026-11-02_pending")
    assert res_rev is not None
    assert res_rev["legacy"] is False
    assert res_rev["_manifest_path"] == str(rev_after_legacy)

    # Suffixed revisioned: exclude tier2b_independent_second_source even when newer
    stem_t2b = "2026-11-03_beta"
    primary_p = write_manifest_revision(
        tmp_path,
        f"{stem_t2b}_chittorgarh_tier2b",
        {
            "company": "Beta Ltd",
            "listing_date": "2026-11-03",
            "source_role": "tier2b_primary",
            "official_opening_price": 210.0,
            "snapshot_file": "a.txt",
            "snapshot_sha256": "aaa",
            "verification_status": "VERIFIED_TIER2B_DUAL_SOURCE",
        },
    )
    write_manifest_revision(
        tmp_path,
        f"{stem_t2b}_groww_tier2b",
        {
            "company": "Beta Ltd",
            "listing_date": "2026-11-03",
            "source_role": "tier2b_independent_second_source",
            "parsed_listing_price": 210.0,
            "snapshot_file": "b.txt",
            "snapshot_sha256": "bbb",
        },
    )
    res_t2b = latest_manifest(tmp_path, stem_t2b)
    assert res_t2b is not None
    assert res_t2b["legacy"] is False
    assert res_t2b["_manifest_path"] == str(primary_p)

    # Suffixed legacy: prefer verification_status + snapshot_sha256 and exclude tier2b_independent_second_source
    stem_leg = "2026-11-04_gamma"
    (tmp_path / f"{stem_leg}_groww_tier2b.json").write_text(
        json.dumps(
            {
                "company": "Gamma Ltd",
                "listing_date": "2026-11-04",
                "source_role": "tier2b_independent_second_source",
                "parsed_listing_price": 300.0,
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / f"{stem_leg}_unverified.json").write_text(
        json.dumps(
            {
                "company": "Gamma Ltd",
                "listing_date": "2026-11-04",
                "official_opening_price": 299.0,
            }
        ),
        encoding="utf-8",
    )
    verified_leg = tmp_path / f"{stem_leg}_chittorgarh_tier2b.json"
    verified_leg.write_text(
        json.dumps(
            {
                "company": "Gamma Ltd",
                "listing_date": "2026-11-04",
                "source_role": "tier2b_primary",
                "verification_status": "VERIFIED_TIER2B_DUAL_SOURCE",
                "snapshot_sha256": "ccc",
                "official_opening_price": 301.0,
            }
        ),
        encoding="utf-8",
    )
    res_leg_suff = latest_manifest(tmp_path, stem_leg)
    assert res_leg_suff is not None
    assert res_leg_suff["legacy"] is True
    assert res_leg_suff["_manifest_path"] == str(verified_leg)


def test_persist_pending_actuals_evidence_immutable_on_changed_bytes(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(actuals, "ROOT_DIR", tmp_path)
    pending_dir = tmp_path / "data" / "evidence" / "actuals" / "pending"

    r1 = persist_pending_actuals_evidence(
        company="Delta Polymers Ltd",
        listing_date=date(2026, 11, 5),
        status="PENDING_REVIEW",
        reason="diverged v1",
        sources=[
            {
                "publisher": "Chittorgarh",
                "exchange": "NSE",
                "quantity": "open",
                "value": 150.0,
                "url": "https://www.chittorgarh.com/delta",
                "raw_bytes": b"<html><body>NSE Open 150.00</body></html>",
            }
        ],
        pending_dir=pending_dir,
    )
    m1_path = Path(r1["manifest_path"])
    m1_bytes = m1_path.read_bytes()
    raw1_path = tmp_path / r1["manifest"]["sources"][0]["file"]
    raw1_bytes = raw1_path.read_bytes()

    # Identical bytes + status writes zero new files
    files_before = sorted(p.name for p in pending_dir.iterdir())
    mtimes_before = {p.name: p.stat().st_mtime_ns for p in pending_dir.iterdir()}
    r_same = persist_pending_actuals_evidence(
        company="Delta Polymers Ltd",
        listing_date=date(2026, 11, 5),
        status="PENDING_REVIEW",
        reason="diverged v1",
        sources=[
            {
                "publisher": "Chittorgarh",
                "exchange": "NSE",
                "quantity": "open",
                "value": 150.0,
                "url": "https://www.chittorgarh.com/delta",
                "raw_bytes": b"<html><body>NSE Open 150.00</body></html>",
            }
        ],
        pending_dir=pending_dir,
    )
    assert sorted(p.name for p in pending_dir.iterdir()) == files_before
    assert {p.name: p.stat().st_mtime_ns for p in pending_dir.iterdir()} == mtimes_before
    assert r_same["manifest_path"] == str(m1_path)

    # Changed bytes creates a second hashed raw file and superseding manifest revision
    r2 = persist_pending_actuals_evidence(
        company="Delta Polymers Ltd",
        listing_date=date(2026, 11, 5),
        status="PENDING_REVIEW",
        reason="diverged v2",
        sources=[
            {
                "publisher": "Chittorgarh",
                "exchange": "NSE",
                "quantity": "open",
                "value": 155.0,
                "url": "https://www.chittorgarh.com/delta",
                "raw_bytes": b"<html><body>NSE Open 155.00</body></html>",
            }
        ],
        pending_dir=pending_dir,
    )
    m2_path = Path(r2["manifest_path"])
    raw2_path = tmp_path / r2["manifest"]["sources"][0]["file"]

    assert m2_path != m1_path
    assert raw2_path != raw1_path
    assert m1_path.read_bytes() == m1_bytes
    assert raw1_path.read_bytes() == raw1_bytes
    assert r2["manifest"]["supersedes"] == m1_path.name


def test_record_actual_from_tier2b_immutable_on_changed_bytes(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(actuals, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(opi_log, "ROOT_DIR", tmp_path)

    log1 = tmp_path / "predictions" / "log1.csv"
    log2 = tmp_path / "predictions" / "log2.csv"
    _write_synthetic_log(log1, company="Epsilon Tech Ltd", listing_date="2026-10-28", issue_price=100.0)
    _write_synthetic_log(log2, company="Epsilon Tech Ltd", listing_date="2026-10-28", issue_price=100.0)

    res1 = record_actual_from_tier2b(
        company="Epsilon Tech Ltd",
        listing_date=date(2026, 10, 28),
        issue_price=Decimal("100.00"),
        overview_url="https://www.chittorgarh.com/ipo/epsilon-ipo/101/",
        log_path=log1,
        mock_source_a_text="<p>Epsilon Tech Ltd</p><p>2026-10-28</p><table><tr><td>NSE</td></tr><tr><td>Open</td><td>₹150.00</td></tr></table>",
        mock_source_b_text="On 2026-10-28, Epsilon Tech Ltd shares listed at Rs 150.00 on NSE",
        mock_source_a_url="https://www.chittorgarh.com/ipo/epsilon-ipo/101/",
        mock_source_b_url="https://groww.in/blog/epsilon-ipo-listing-news",
        nse_symbol="EPSILON",
    )
    assert res1["status"] == "RECORDED"

    ev_dir = tmp_path / "data" / "evidence" / "actuals"
    txt_a1 = ev_dir / res1["evidence_files"][0]
    man_a1 = ev_dir / res1["evidence_files"][1]
    txt_b1 = ev_dir / res1["evidence_files"][2]
    man_b1 = ev_dir / res1["evidence_files"][3]
    snap_bytes = {p: p.read_bytes() for p in (txt_a1, man_a1, txt_b1, man_b1)}

    res2 = record_actual_from_tier2b(
        company="Epsilon Tech Ltd",
        listing_date=date(2026, 10, 28),
        issue_price=Decimal("100.00"),
        overview_url="https://www.chittorgarh.com/ipo/epsilon-ipo/101/",
        log_path=log2,
        mock_source_a_text="<p>Epsilon Tech Ltd</p><p>2026-10-28</p><table><tr><td>NSE</td></tr><tr><td>Open</td><td>₹152.00</td></tr></table>",
        mock_source_b_text="On 2026-10-28, Epsilon Tech Ltd shares listed at Rs 152.00 on NSE updated",
        mock_source_a_url="https://www.chittorgarh.com/ipo/epsilon-ipo/101/",
        mock_source_b_url="https://groww.in/blog/epsilon-ipo-listing-news",
        nse_symbol="EPSILON",
    )
    assert res2["status"] == "RECORDED"
    assert res2["evidence_files"][0] != res1["evidence_files"][0]
    assert res2["evidence_files"][1] != res1["evidence_files"][1]
    assert res2["evidence_files"][2] != res1["evidence_files"][2]
    assert res2["evidence_files"][3] != res1["evidence_files"][3]
    for p, original in snap_bytes.items():
        assert p.read_bytes() == original

    m2_a = json.loads((ev_dir / res2["evidence_files"][1]).read_text(encoding="utf-8"))
    assert m2_a["supersedes"] == man_a1.name
    assert m2_a["snapshot_file"] == res2["evidence_files"][0]


def test_record_actual_from_tier2_arbitrated_immutable_on_changed_bytes(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(actuals, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(opi_log, "ROOT_DIR", tmp_path)

    log1 = tmp_path / "predictions" / "arb1.csv"
    log2 = tmp_path / "predictions" / "arb2.csv"
    _write_synthetic_log(log1, company="Zeta Infra Ltd", listing_date="2026-10-29", issue_price=200.0)
    _write_synthetic_log(log2, company="Zeta Infra Ltd", listing_date="2026-10-29", issue_price=200.0)

    def _sources(price: float, suffix: str):
        return [
            {
                "publisher": "Chittorgarh",
                "exchange": "NSE",
                "quantity": "open",
                "value": price,
                "source_url": "https://www.chittorgarh.com/ipo/zeta/1/",
                "raw_bytes": f"Chittorgarh open {price} {suffix}".encode("utf-8"),
                "hypothetical_gain_pct": 10.0,
            },
            {
                "publisher": "Groww",
                "exchange": "NSE",
                "quantity": "open",
                "value": price + 0.5,
                "source_url": "https://groww.in/blog/zeta-listing",
                "raw_bytes": f"Groww open {price + 0.5} {suffix}".encode("utf-8"),
                "hypothetical_gain_pct": 10.25,
            },
            {
                "publisher": "Yahoo Finance",
                "exchange": "NSE",
                "quantity": "open",
                "value": 999.0,
                "source_url": "https://finance.yahoo.com/quote/ZETA.NS",
                "raw_bytes": f"Yahoo open 999 {suffix}".encode("utf-8"),
                "hypothetical_gain_pct": 399.5,
            },
        ]

    r1 = record_actual_from_tier2_arbitrated(
        company="Zeta Infra Ltd",
        listing_date=date(2026, 10, 29),
        issue_price=Decimal("200.00"),
        nse_symbol="ZETA",
        bse_code=None,
        overview_url="https://www.chittorgarh.com/ipo/zeta/1/",
        log_path=log1,
        initial_sources=[],
        mock_additional_sources=_sources(220.0, "v1"),
    )
    assert r1["status"] == "RECORDED"

    ev_dir = tmp_path / "data" / "evidence" / "actuals"
    snap1 = tmp_path / r1["manifest"]["snapshot_path"]
    man1_dict = latest_manifest(ev_dir, "2026-10-29_zeta-infra-ltd_arbitrated")
    assert man1_dict is not None
    man1 = Path(man1_dict["_manifest_path"])
    snap1_bytes = snap1.read_bytes()
    man1_bytes = man1.read_bytes()

    r2 = record_actual_from_tier2_arbitrated(
        company="Zeta Infra Ltd",
        listing_date=date(2026, 10, 29),
        issue_price=Decimal("200.00"),
        nse_symbol="ZETA",
        bse_code=None,
        overview_url="https://www.chittorgarh.com/ipo/zeta/1/",
        log_path=log2,
        initial_sources=[],
        mock_additional_sources=_sources(222.0, "v2"),
    )
    assert r2["status"] == "RECORDED"

    snap2 = tmp_path / r2["manifest"]["snapshot_path"]
    man2_dict = latest_manifest(ev_dir, "2026-10-29_zeta-infra-ltd_arbitrated")
    assert man2_dict is not None
    man2 = Path(man2_dict["_manifest_path"])

    assert snap2 != snap1
    assert man2 != man1
    assert snap1.read_bytes() == snap1_bytes
    assert man1.read_bytes() == man1_bytes
    assert man2_dict["supersedes"] == man1.name
    assert man2_dict["snapshot_file"] == snap2.name


def test_execute_chain_tier1_official_snapshot_immutable(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(actuals, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(opi_log, "ROOT_DIR", tmp_path)

    log1 = tmp_path / "predictions" / "t1_a.csv"
    log2 = tmp_path / "predictions" / "t1_b.csv"
    _write_synthetic_log(log1, company="Theta Energy Ltd", listing_date="2026-10-30", issue_price=100.0)
    _write_synthetic_log(log2, company="Theta Energy Ltd", listing_date="2026-10-30", issue_price=100.0)

    payloads = iter([
        b'{"priceInfo": {"open": 115.0}}',
        b'{"priceInfo": {"open": 118.0}}',
    ])

    class _FakeResp:
        def __init__(self, content: bytes):
            self.status_code = 200
            self.content = content
            self._data = json.loads(content.decode("utf-8"))

        def json(self):
            return self._data

    monkeypatch.setattr(actuals.requests, "get", lambda *a, **kw: _FakeResp(next(payloads)))
    monkeypatch.setattr(
        actuals,
        "record_actual_from_evidence_file",
        lambda **kw: {"status": "RECORDED", "evidence_file": str(kw["evidence_file"])},
    )

    out1 = execute_two_tier_outcome_chain(
        company="Theta Energy Ltd",
        log_path=log1,
        current_dt=datetime(2026, 11, 1, 12, 0, 0),
        mock_nse_symbol="THETA",
    )
    out2 = execute_two_tier_outcome_chain(
        company="Theta Energy Ltd",
        log_path=log2,
        current_dt=datetime(2026, 11, 1, 12, 0, 0),
        mock_nse_symbol="THETA",
    )

    p1 = Path(out1["data"]["evidence_file"])
    p2 = Path(out2["data"]["evidence_file"])
    assert p1 != p2
    assert p1.exists() and p2.exists()
    assert json.loads(p1.read_text(encoding="utf-8"))["priceInfo"]["open"] == 115.0
    assert json.loads(p2.read_text(encoding="utf-8"))["priceInfo"]["open"] == 118.0


def test_readers_support_revisioned_and_legacy_manifests(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(actuals, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(opi_log, "ROOT_DIR", tmp_path)

    ev_dir = tmp_path / "data" / "evidence" / "actuals"
    ev_dir.mkdir(parents=True, exist_ok=True)
    log_file = tmp_path / "predictions" / "prediction_log.csv"
    _write_synthetic_log(log_file, company="Iota Foods Ltd", listing_date="2026-10-31", issue_price=100.0)

    snap = write_immutable(ev_dir, "2026-10-31_iota-foods-ltd_chittorgarh_tier2b", ".txt", b"Iota open 130.00")
    snap_sha = hashlib.sha256(snap.read_bytes()).hexdigest()
    write_manifest_revision(
        ev_dir,
        "2026-10-31_iota-foods-ltd_chittorgarh_tier2b",
        {
            "company": "Iota Foods Ltd",
            "listing_date": "2026-10-31",
            "source_role": "tier2b_primary",
            "source_url": "https://www.chittorgarh.com/ipo/iota/1/",
            "final_url": "https://www.chittorgarh.com/ipo/iota/1/",
            "snapshot_file": snap.name,
            "snapshot_path": snap.relative_to(tmp_path).as_posix(),
            "snapshot_sha256": snap_sha,
            "outcome_source": "tier2b",
            "issue_price_in_prediction": 100.0,
            "official_opening_price": 130.0,
            "computed_listing_gain_pct": 30.0,
            "verification_status": "VERIFIED_TIER2B_DUAL_SOURCE",
        },
    )

    # Tampered snapshot hash fails even when resolved via latest_manifest
    tampered_snap = write_immutable(
        ev_dir, "2026-10-31_iota-foods-ltd_chittorgarh_tier2b", ".txt", b"tampered"
    )
    ok_bad, _ = update_actual_outcome(
        company="Iota Foods Ltd",
        listing_date="2026-10-31",
        actual_listing_price=130.0,
        issue_price=100.0,
        source_url="https://www.chittorgarh.com/ipo/iota/1/",
        source_snapshot_path=tampered_snap.relative_to(tmp_path).as_posix(),
        log_path=log_file,
        outcome_source="tier2b",
    )
    assert ok_bad is False

    ok, msg = update_actual_outcome(
        company="Iota Foods Ltd",
        listing_date="2026-10-31",
        actual_listing_price=130.0,
        issue_price=100.0,
        source_url="https://www.chittorgarh.com/ipo/iota/1/",
        source_snapshot_path=snap.relative_to(tmp_path).as_posix(),
        log_path=log_file,
        outcome_source="tier2b",
    )
    assert ok, msg

    # forward_mae picks up VERIFIED_TIER2B_DUAL_SOURCE revisioned manifest instead of skipping "tier2b"
    corr_csv = tmp_path / "predictions" / "outcome_corrections.csv"
    corr_csv.write_text("company,listing_date,tier,reason,evidence_path\n", encoding="utf-8")
    mae_res = compute_forward_cohort_mae(log_path=log_file, corrections_path=corr_csv, evidence_dir=ev_dir)
    assert len(mae_res["rows"]) == 1
    row0 = mae_res["rows"][0]
    assert row0["outcome_source"] == "tier2b"
    assert row0["recorded_listing_open"] == 130.0
    assert "tier2b.manifest." in row0["evidence_file"]

    # forward_report reads hashed .txt snapshot + revisioned manifest
    import scripts.forward_report as forward_report

    monkeypatch.setattr(forward_report, "ROOT_DIR", tmp_path)
    md_table = generate_markdown_results_table(log_path=log_file)
    assert "₹130.00" in md_table
    assert snap_sha[:12] in md_table

    # forward_mae also resolves legacy unrevisioned _chittorgarh_tier2b.json (formerly skipped by filename)
    legacy_dir = tmp_path / "legacy_ev"
    legacy_dir.mkdir(parents=True, exist_ok=True)
    legacy_snap = legacy_dir / "2026-10-31_iota-foods-ltd_chittorgarh_tier2b.txt"
    legacy_snap.write_text("legacy snap", encoding="utf-8")
    (legacy_dir / "2026-10-31_iota-foods-ltd_chittorgarh_tier2b.json").write_text(
        json.dumps(
            {
                "company": "Iota Foods Ltd",
                "listing_date": "2026-10-31",
                "source_role": "tier2b_primary",
                "outcome_source": "tier2b",
                "official_opening_price": 131.5,
                "snapshot_sha256": "abc123",
                "verification_status": "VERIFIED_TIER2B_DUAL_SOURCE",
            }
        ),
        encoding="utf-8",
    )
    mae_legacy = compute_forward_cohort_mae(log_path=log_file, corrections_path=corr_csv, evidence_dir=legacy_dir)
    assert len(mae_legacy["rows"]) == 1
    assert mae_legacy["rows"][0]["recorded_listing_open"] == 131.5
    assert mae_legacy["rows"][0]["outcome_source"] == "tier2b"


def test_record_actual_from_exchange_uses_immutable_and_revisioned_manifest(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(actuals, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(opi_log, "ROOT_DIR", tmp_path)

    log_file = tmp_path / "predictions" / "prediction_log.csv"
    _write_synthetic_log(log_file, company="Kappa Labs Ltd", listing_date="2026-10-30", issue_price=100.0)

    html = b"<html><body><h1>Kappa Labs Ltd</h1><p>2026-10-30</p><p>Open 122.50</p></body></html>"
    res = actuals.record_actual_from_exchange(
        company="Kappa Labs Ltd",
        source_url="https://www.nseindia.com/get-quote/equity/KAPPA",
        listing_price=122.5,
        page_date="2026-10-30",
        company_quote="Kappa Labs Ltd",
        price_quote="Open 122.50",
        log_path=log_file,
        evidence_file=None if False else (lambda p: (p.write_bytes(html), p)[1])(tmp_path / "kappa.html"),
    )

    ev_dir = tmp_path / "data" / "evidence" / "actuals"
    snap_path = tmp_path / res["snapshot_path"]
    assert snap_path.exists()
    assert snap_path.read_bytes() == html
    assert hashlib.sha256(html).hexdigest()[:16] in snap_path.name

    man = latest_manifest(ev_dir, "2026-10-30_kappa-labs-ltd")
    assert man is not None
    assert man["legacy"] is False
    assert ".manifest." in Path(man["_manifest_path"]).name
    assert man["snapshot_sha256"] == hashlib.sha256(html).hexdigest()
    assert man["verification_status"] == "VERIFIED_IN_SNAPSHOT"


def test_record_actual_from_tier2_uses_immutable_and_revisioned_manifest(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(actuals, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(opi_log, "ROOT_DIR", tmp_path)

    log_file = tmp_path / "predictions" / "prediction_log.csv"
    _write_synthetic_log(log_file, company="Lambda Bio Ltd", listing_date="2026-10-30", issue_price=100.0)

    mock_hist = pd.DataFrame(
        [{"Open": 140.0, "High": 145.0, "Low": 135.0, "Close": 142.0, "Volume": 1000}],
        index=[pd.Timestamp("2026-10-30 00:00:00+05:30")],
    )
    mock_sec_html = "<html><body><div class='nse'>NSE</div><table><tr><td>Open</td><td>140.50</td></tr></table></body></html>"

    res = actuals.record_actual_from_tier2(
        company="Lambda Bio Ltd",
        listing_date=date(2026, 10, 30),
        issue_price=Decimal("100.0"),
        nse_symbol="LAMBDA",
        bse_code=None,
        overview_url="https://www.chittorgarh.com/ipo/lambda/1/",
        quote_url=None,
        log_path=log_file,
        mock_yfinance_history=mock_hist,
        mock_second_source_text=mock_sec_html,
    )
    assert res["status"] == "RECORDED"

    ev_dir = tmp_path / "data" / "evidence" / "actuals"
    man = latest_manifest(ev_dir, "2026-10-30_lambda-bio-ltd")
    assert man is not None
    assert man["legacy"] is False
    assert ".manifest." in Path(man["_manifest_path"]).name
    snap_path = tmp_path / man["snapshot_path"]
    assert snap_path.exists()
    assert hashlib.sha256(snap_path.read_bytes()).hexdigest()[:16] in snap_path.name
    assert man["snapshot_sha256"] == hashlib.sha256(snap_path.read_bytes()).hexdigest()
    assert man["verification_status"] == "VERIFIED_TIER2_CROSS_CHECKED"


def test_execute_chain_tier1_live_raw_json_end_to_end(tmp_path: Path, monkeypatch):
    """Tier 1 live raw JSON from exchange API verifies against exact stored JSON bytes without fake HTML."""
    monkeypatch.setattr(actuals, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(opi_log, "ROOT_DIR", tmp_path)

    log_file = tmp_path / "predictions" / "prediction_log.csv"
    _write_synthetic_log(log_file, company="Theta Energy Ltd", listing_date="2026-10-30", issue_price=100.0)

    raw_json = b'{"info":{"companyName":"Theta Energy Ltd"},"metadata":{"listingDate":"30-Oct-2026"},"priceInfo":{"open":115.0,"close":118.0}}'

    class _FakeResp:
        status_code = 200
        content = raw_json

        def json(self):
            return json.loads(raw_json.decode("utf-8"))

    monkeypatch.setattr(actuals.requests, "get", lambda *a, **kw: _FakeResp())

    out = execute_two_tier_outcome_chain(
        company="Theta Energy Ltd",
        log_path=log_file,
        current_dt=datetime(2026, 11, 1, 12, 0, 0),
        mock_nse_symbol="THETA",
    )

    assert out["status"] == "RECORDED"
    assert out["tier"] == "tier1"
    data = out["data"]
    assert data["computed_listing_gain_pct"] == 15.0
    snap_path = tmp_path / data["snapshot_path"]
    assert snap_path.suffix == ".json"
    assert snap_path.read_bytes() == raw_json
    assert data["snapshot_sha256"] == hashlib.sha256(raw_json).hexdigest()

    ev_dir = tmp_path / "data" / "evidence" / "actuals"
    man = latest_manifest(ev_dir, "2026-10-30_theta-energy-ltd")
    assert man is not None
    assert man["legacy"] is False
    assert man["verification_status"] == "VERIFIED_IN_SNAPSHOT"

    df = pd.read_csv(log_file)
    assert float(df.loc[0, "actual_gain_pct"]) == 15.0


def test_tier1_raw_json_rejects_mismatched_open_price_or_missing_metadata(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(actuals, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(opi_log, "ROOT_DIR", tmp_path)

    log_file = tmp_path / "predictions" / "prediction_log.csv"
    _write_synthetic_log(log_file, company="Theta Energy Ltd", listing_date="2026-10-30", issue_price=100.0)

    # JSON has open=115.0 and close=120.0; trying to pass listing_price=120.0 must be rejected
    bad_json = tmp_path / "bad_open.json"
    bad_json.write_bytes(
        b'{"info":{"companyName":"Theta Energy Ltd"},"metadata":{"listingDate":"30-Oct-2026"},"priceInfo":{"open":115.0,"close":120.0}}'
    )
    with pytest.raises(ActualsEvidenceError, match="JSON payload has open"):
        actuals.record_actual_from_evidence_file(
            company="Theta Energy Ltd",
            source_url="https://www.nseindia.com/api/quote-equity?symbol=THETA",
            evidence_file=bad_json,
            listing_price=120.0,
            page_date="2026-10-30",
            company_quote="Theta Energy Ltd",
            price_quote="Open 120.00",
            log_path=log_file,
        )

    # JSON missing listing date must also be rejected
    no_date_json = tmp_path / "no_date.json"
    no_date_json.write_bytes(b'{"info":{"companyName":"Theta Energy Ltd"},"priceInfo":{"open":115.0}}')
    with pytest.raises(ActualsEvidenceError, match="listing date was not found"):
        actuals.record_actual_from_evidence_file(
            company="Theta Energy Ltd",
            source_url="https://www.nseindia.com/api/quote-equity?symbol=THETA",
            evidence_file=no_date_json,
            listing_price=115.0,
            page_date="2026-10-30",
            company_quote="Theta Energy Ltd",
            price_quote="Open 115.00",
            log_path=log_file,
        )


def test_crlf_lf_roundtrip_manifest_revision_restores_hash_and_passes_validate_evidence(tmp_path: Path):
    """D-151: A superseding manifest revision resolves CRLF->LF commit-time normalization without editing legacy files."""
    actuals_dir = tmp_path / "data" / "evidence" / "actuals"
    actuals_dir.mkdir(parents=True, exist_ok=True)

    company = "Synthetic Roundtrip Limited"
    listing_date = "2026-11-28"
    stem = f"{listing_date}_synthetic-roundtrip-limited"

    crlf_bytes = (
        b"<html>\r\n"
        b"<body>\r\n"
        b"<h1>Synthetic Roundtrip Limited</h1>\r\n"
        b"<p>2026-11-28</p>\r\n"
        b"<p>Open 150.00</p>\r\n"
        b"</body>\r\n"
        b"</html>\r\n"
    )
    crlf_sha = hashlib.sha256(crlf_bytes).hexdigest()

    lf_bytes = crlf_bytes.replace(b"\r\n", b"\n")
    lf_sha = hashlib.sha256(lf_bytes).hexdigest()
    assert lf_sha != crlf_sha

    roundtrip_crlf_bytes = lf_bytes.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    assert hashlib.sha256(roundtrip_crlf_bytes).hexdigest() == crlf_sha

    snap_path = actuals_dir / f"{stem}_{crlf_sha[:12]}.html"
    snap_path.write_bytes(lf_bytes)

    legacy_manifest_path = actuals_dir / f"{stem}_{crlf_sha[:12]}.json"
    legacy_payload = {
        "company": company,
        "listing_date": listing_date,
        "snapshot_path": f"data/evidence/actuals/{snap_path.name}",
        "snapshot_sha256": crlf_sha,
        "official_opening_price": 150.0,
        "verification_status": "VERIFIED_IN_SNAPSHOT",
    }
    legacy_text = json.dumps(legacy_payload, indent=2) + "\n"
    legacy_manifest_path.write_text(legacy_text, encoding="utf-8")

    row = {"company": company, "listing_date": listing_date}
    ok_before, reason_before = validate_evidence(row, root_dir=tmp_path)
    assert ok_before is False
    assert "SHA-256 mismatch" in reason_before

    reason = "line-ending normalization at commit time; CRLF->LF round trip reproduces the original recorded hash"
    rev_path = write_manifest_revision(
        actuals_dir,
        stem,
        {
            "company": company,
            "listing_date": listing_date,
            "snapshot_file": snap_path.name,
            "snapshot_path": f"data/evidence/actuals/{snap_path.name}",
            "snapshot_sha256": lf_sha,
            "original_recorded_sha256": crlf_sha,
            "official_opening_price": 150.0,
            "verification_status": "VERIFIED_IN_SNAPSHOT",
            "reason": reason,
        },
    )

    assert snap_path.read_bytes() == lf_bytes
    assert legacy_manifest_path.read_text(encoding="utf-8") == legacy_text

    rev_disk = json.loads(rev_path.read_text(encoding="utf-8"))
    assert rev_disk["supersedes"] == legacy_manifest_path.name
    assert rev_disk["snapshot_file"] == snap_path.name
    assert rev_disk["snapshot_sha256"] == lf_sha
    assert rev_disk["original_recorded_sha256"] == crlf_sha
    assert rev_disk["reason"] == reason
    assert rev_disk["verification_status"] == "VERIFIED_IN_SNAPSHOT"
    written_dt = datetime.fromisoformat(rev_disk["written_at"])
    assert written_dt.tzinfo is not None

    ok_after, reason_after = validate_evidence(row, root_dir=tmp_path)
    assert ok_after is True, reason_after


def test_hd_fire_protect_d151_manifest_revision_passes_validate_evidence():
    """D-151: Real HD Fire Protect Limited (2026-10-21) master row validates via the superseding manifest revision."""
    repo_root = Path(__file__).resolve().parents[1]
    master_df = pd.read_csv(repo_root / "data" / "ipo_master.csv", dtype=str, keep_default_na=False)
    hd_rows = master_df[
        (master_df["company"] == "HD Fire Protect Limited")
        & (master_df["listing_date"] == "2026-10-21")
    ]
    assert len(hd_rows) == 1

    ok, reason = validate_evidence(hd_rows.iloc[0], root_dir=repo_root)
    assert ok is True, reason

    actuals_dir = repo_root / "data" / "evidence" / "actuals"
    manifest = latest_manifest(actuals_dir, "2026-10-21_hd-fire-protect-limited")
    assert manifest is not None
    assert manifest["legacy"] is False
    assert manifest["verification_status"] == "VERIFIED_IN_SNAPSHOT"
    assert manifest["supersedes"] == "2026-10-21_hd-fire-protect-limited_1995cac2f37d.json"
    assert manifest["snapshot_file"] == "2026-10-21_hd-fire-protect-limited_1995cac2f37d.html"

    snap_bytes = (actuals_dir / manifest["snapshot_file"]).read_bytes()
    actual_lf_sha = hashlib.sha256(snap_bytes).hexdigest()
    assert manifest["snapshot_sha256"] == actual_lf_sha

    restored_crlf_sha = hashlib.sha256(
        snap_bytes.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    ).hexdigest()
    assert manifest["original_recorded_sha256"] == restored_crlf_sha

    legacy_manifest = json.loads((actuals_dir / manifest["supersedes"]).read_text(encoding="utf-8"))
    assert legacy_manifest["snapshot_sha256"] == manifest["original_recorded_sha256"]
