"""Tests for URL-keyed evidence caching, sidecar manifests, and verified lookups (A06)."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

import opi.discover as discover_mod
import opi.ingest as ingest_mod
from opi.actuals import latest_manifest, write_immutable, write_manifest_revision
from opi.ingest import (
    PARSER_VERSION,
    fetch_and_save_evidence,
    fetch_and_save_evidence_with_manifest,
    ingest_ipo_data,
    normalize_url,
    slugify,
    url_cache_hash,
)
from opi.schema import IPOCandidateSchema


class _FakeResp:
    """Minimal response double matching tests/test_ingest.py (optionally with .url)."""

    def __init__(self, text: str, status_code: int = 200, url: str | None = None):
        self.text = text
        self.status_code = status_code
        if url is not None:
            self.url = url


def _overview_html(price: int = 272, listing_text: str = "Thursday, December 3, 2026") -> str:
    return f"""
    <html><body>
      <table>
        <tr><td>Listing Date</td><td>{listing_text}</td></tr>
        <tr><td>Price Band</td><td>₹{price - 10} to ₹{price}</td></tr>
        <tr><td>Lot Size</td><td>55 Shares</td></tr>
        <tr><td>Sale Type</td><td>Fresh capital only</td></tr>
        <tr><td>Listing At</td><td>BSE, NSE</td></tr>
        <tr><td>Total Issue Size</td><td>₹ 455.49 Cr</td></tr>
        <tr><td>Fresh Issue</td><td>₹ 455.49 Cr</td></tr>
      </table>
    </body></html>
    """


def _sub_html(total: float = 12.5) -> str:
    return f"""
    <html><body>
      <table>
        <tr><th>Category</th><th>Subscription (x)</th></tr>
        <tr><td>QIB</td><td>15.0</td></tr>
        <tr><td>Non Institutional</td><td>10.0</td></tr>
        <tr><td>Retail</td><td>8.0</td></tr>
        <tr><td>Total**</td><td>{total}</td></tr>
      </table>
    </body></html>
    """


def _gmp_html(close_date_str: str, gmp_pct: float = 15.0) -> str:
    d_tok = dt.datetime.strptime(close_date_str, "%Y-%m-%d").strftime("%d-%b")
    return f"""
    <html><body>
      <table>
        <tr><th>GMP Date</th><th>GMP</th><th>Est</th></tr>
        <tr><td>{d_tok} 17:30Sub: 12.50xC</td><td>₹30 ({gmp_pct}%)</td><td>₹302</td></tr>
      </table>
    </body></html>
    """


def test_normalize_url_canonicalizes_scheme_host_fragment_query_and_trailing_slash():
    u1 = "HTTPS://WWW.Chittorgarh.COM/ipo/acme-ipo/123/?z=2&empty=&a=1&z=1#overview"
    u2 = "https://www.chittorgarh.com/ipo/acme-ipo/123?a=1&empty=&z=1&z=2"
    assert normalize_url(u1) == "https://www.chittorgarh.com/ipo/acme-ipo/123?a=1&empty=&z=1&z=2"
    assert normalize_url(u1) == normalize_url(u2)
    assert url_cache_hash(u1) == url_cache_hash(u2)

    # Path case is preserved while host/scheme are lowercased and trailing slash is stripped
    assert normalize_url("HTTP://Example.COM/IPO/TestCase/") == "http://example.com/IPO/TestCase"
    # Root slash normalizes consistently with bare origin
    assert normalize_url("https://Example.COM/") == normalize_url("https://example.com")


def test_different_normalized_urls_get_distinct_cache_entries_and_manifests(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest_mod, "ROOT_DIR", tmp_path)

    url_a = "https://www.chittorgarh.com/ipo/acme-ipo/101/?v=1"
    url_b = "https://www.chittorgarh.com/ipo/acme-ipo/102/?v=2"
    html_a = _overview_html(price=110)
    html_b = _overview_html(price=220)

    def fake_get(url, headers=None, timeout=15, **kwargs):
        if "101" in url:
            return _FakeResp(html_a, 200, url="https://www.chittorgarh.com/ipo/acme-ipo/101/?v=1&r=canon")
        # Return response WITHOUT .url attribute to exercise FakeResp fallback
        return _FakeResp(html_b, 200)

    monkeypatch.setattr(ingest_mod.requests, "get", fake_get)

    path_a, sha_a, got_a, entry_a = fetch_and_save_evidence_with_manifest(
        url_a, "research", "2026-12-03", "Acme Corp"
    )
    path_b, sha_b, got_b, entry_b = fetch_and_save_evidence_with_manifest(
        url_b, "research", "2026-12-03", "Acme Corp"
    )

    assert got_a == html_a
    assert got_b == html_b
    assert path_a != path_b

    uh_a = url_cache_hash(url_a)
    uh_b = url_cache_hash(url_b)
    assert uh_a != uh_b
    assert path_a.name == f"2026-12-03_acme-corp_{uh_a}.{sha_a[:16]}.html"
    assert path_b.name == f"2026-12-03_acme-corp_{uh_b}.{sha_b[:16]}.html"

    research_dir = tmp_path / "data" / "evidence" / "research"
    man_a = latest_manifest(research_dir, f"2026-12-03_acme-corp_{uh_a}")
    man_b = latest_manifest(research_dir, f"2026-12-03_acme-corp_{uh_b}")
    assert man_a is not None and man_b is not None

    assert man_a["requested_url"] == url_a
    assert man_a["normalized_url"] == normalize_url(url_a)
    assert man_a["final_url"] == "https://www.chittorgarh.com/ipo/acme-ipo/101/?v=1&r=canon"
    assert man_a["content_sha256"] == sha_a
    assert man_a["snapshot_sha256"] == sha_a
    assert man_a["snapshot_file"] == path_a.name
    assert man_a["parser_version"] == PARSER_VERSION
    assert man_a["category"] == "research"
    assert man_a["company"] == "Acme Corp"
    assert man_a["listing_date"] == "2026-12-03"
    # Valid UTC ISO-8601 timestamp
    parsed_ts = dt.datetime.fromisoformat(man_a["accessed_at"])
    assert parsed_ts.tzinfo is not None

    # FakeResp without .url falls back cleanly to requested url
    assert man_b["final_url"] == url_b
    assert entry_a["final_url"] == man_a["final_url"]
    assert entry_b["final_url"] == url_b

    # MagicMock response where .url is an unconfigured MagicMock also falls back cleanly to requested url
    url_c = "https://www.chittorgarh.com/ipo/acme-ipo/103/"
    monkeypatch.setattr(
        ingest_mod.requests,
        "get",
        lambda req_url, **kwargs: MagicMock(status_code=200, text=html_a),
    )
    _, _, _, entry_c = fetch_and_save_evidence_with_manifest(url_c, "research", "2026-12-03", "Acme Corp")
    assert entry_c["final_url"] == url_c


def test_default_offline_cache_false_always_refetches_and_never_reuses_stale(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest_mod, "ROOT_DIR", tmp_path)

    url = "https://www.chittorgarh.com/ipo/refetch-corp/202/"
    research_dir = tmp_path / "data" / "evidence" / "research"
    research_dir.mkdir(parents=True, exist_ok=True)

    # Plant legacy slug-only file with stale data that MUST NOT be reused
    legacy_path = research_dir / "2026-12-03_refetch-corp.html"
    legacy_path.write_text(_overview_html(price=999), encoding="utf-8")

    payloads = [_overview_html(price=150), _overview_html(price=175)]
    calls: list[str] = []

    def fake_get(req_url, headers=None, timeout=15, **kwargs):
        idx = len(calls)
        calls.append(req_url)
        return _FakeResp(payloads[idx], 200, url=req_url)

    monkeypatch.setattr(ingest_mod.requests, "get", fake_get)

    p1, sha1, h1 = fetch_and_save_evidence(url, "research", "2026-12-03", "Refetch Corp")
    p2, sha2, h2 = fetch_and_save_evidence(url, "research", "2026-12-03", "Refetch Corp")

    assert len(calls) == 2
    assert h1 == payloads[0]
    assert h2 == payloads[1]
    assert p1 != p2
    assert sha1 != sha2
    # Immutable snapshots: v1 bytes preserved alongside v2
    assert p1.read_text(encoding="utf-8") == payloads[0]
    assert p2.read_text(encoding="utf-8") == payloads[1]

    # Manifest revision chain created with supersedes pointer
    stem = f"2026-12-03_refetch-corp_{url_cache_hash(url)}"
    latest = latest_manifest(research_dir, stem)
    assert latest is not None
    assert latest["content_sha256"] == sha2
    assert latest["supersedes"] is not None
    assert latest["supersedes"].startswith(f"{stem}.manifest.")


def test_offline_cache_true_reuses_only_when_manifest_url_and_sha256_match(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest_mod, "ROOT_DIR", tmp_path)

    url = "https://www.chittorgarh.com/ipo/cache-corp/303/?b=2&a=1"
    equiv_url = "HTTPS://WWW.Chittorgarh.COM/ipo/cache-corp/303?a=1&b=2#frag"
    research_dir = tmp_path / "data" / "evidence" / "research"
    research_dir.mkdir(parents=True, exist_ok=True)

    # 1. Legacy slug-only file alone MUST NOT be reused even with offline_cache=True
    (research_dir / "2026-12-03_cache-corp.html").write_text(_overview_html(price=999), encoding="utf-8")

    responses = [_overview_html(price=300), _overview_html(price=310), _overview_html(price=320), _overview_html(price=330)]
    calls: list[str] = []

    def fake_get(req_url, headers=None, timeout=15, **kwargs):
        calls.append(req_url)
        return _FakeResp(responses[len(calls) - 1], 200, url=req_url)

    monkeypatch.setattr(ingest_mod.requests, "get", fake_get)

    # First call (cache miss because only legacy file exists) fetches live
    p1, sha1, h1 = fetch_and_save_evidence(url, "research", "2026-12-03", "Cache Corp", offline_cache=True)
    assert len(calls) == 1
    assert h1 == responses[0]

    # 2. Equivalent normalized URL with offline_cache=True reuses cached snapshot (0 new HTTP calls)
    p2, sha2, h2 = fetch_and_save_evidence(equiv_url, "research", "2026-12-03", "Cache Corp", offline_cache=True)
    assert len(calls) == 1
    assert p2 == p1
    assert sha2 == sha1
    assert h2 == responses[0]

    # 3. Tamper HTML bytes on disk -> SHA-256 mismatch -> MUST reject cache and refetch
    p1.write_text(_overview_html(price=888), encoding="utf-8")
    p3, sha3, h3 = fetch_and_save_evidence(url, "research", "2026-12-03", "Cache Corp", offline_cache=True)
    assert len(calls) == 2
    assert h3 == responses[1]
    assert sha3 != sha1

    # 4. Tamper manifest requested_url -> URL mismatch -> MUST reject cache and refetch
    stem = f"2026-12-03_cache-corp_{url_cache_hash(url)}"
    latest = latest_manifest(research_dir, stem)
    assert latest is not None
    man_path = Path(latest["_manifest_path"])
    bad_man = json.loads(man_path.read_text(encoding="utf-8"))
    bad_man["requested_url"] = "https://www.chittorgarh.com/ipo/other-company/999/"
    man_path.write_text(json.dumps(bad_man), encoding="utf-8")

    _, _, h4 = fetch_and_save_evidence(url, "research", "2026-12-03", "Cache Corp", offline_cache=True)
    assert len(calls) == 3
    assert h4 == responses[2]

    # 5. Missing referenced HTML file -> MUST reject cache and refetch
    latest2 = latest_manifest(research_dir, stem)
    (research_dir / latest2["snapshot_file"]).unlink()
    _, _, h5 = fetch_and_save_evidence(url, "research", "2026-12-03", "Cache Corp", offline_cache=True)
    assert len(calls) == 4
    assert h5 == responses[3]


def test_ingest_ipo_data_evidence_manifests_with_and_without_gmp(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest_mod, "ROOT_DIR", tmp_path)

    overview_url = "https://www.chittorgarh.com/ipo/alpha-ipo/401/"
    sub_url = "https://www.chittorgarh.com/ipo_subscription/alpha-ipo/401/"
    gmp_url = "https://www.investorgain.com/gmp/alpha-ipo/401/"
    close_date = "2026-11-30"

    def fake_get(req_url, headers=None, timeout=15, **kwargs):
        if "ipo_subscription" in req_url:
            return _FakeResp(_sub_html(14.2), 200, url=req_url)
        if "investorgain" in req_url:
            return _FakeResp(_gmp_html(close_date, 22.5), 200, url=req_url)
        return _FakeResp(_overview_html(price=272), 200, url="https://www.chittorgarh.com/ipo/alpha-ipo/401/?canon=1")

    monkeypatch.setattr(ingest_mod.requests, "get", fake_get)

    parsed_with_gmp = ingest_ipo_data(
        company="Alpha IPO Ltd",
        listing_date="2026-12-03",
        close_date=close_date,
        overview_url=overview_url,
        subscription_url=sub_url,
        gmp_url=gmp_url,
        save_evidence=True,
    )
    manifests = parsed_with_gmp["evidence_manifests"]
    assert set(manifests.keys()) == {"overview", "subscription", "gmp"}
    for key in ("overview", "subscription", "gmp"):
        assert set(manifests[key].keys()) == {
            "requested_url",
            "final_url",
            "accessed_at",
            "content_sha256",
            "parser_version",
        }
        assert manifests[key]["parser_version"] == PARSER_VERSION
    assert manifests["overview"]["requested_url"] == overview_url
    assert manifests["overview"]["final_url"] == "https://www.chittorgarh.com/ipo/alpha-ipo/401/?canon=1"

    # Without GMP (None or empty string), "gmp" key MUST be omitted
    for empty_gmp in (None, ""):
        parsed_no_gmp = ingest_ipo_data(
            company="Alpha IPO Ltd",
            listing_date="2026-12-03",
            close_date=close_date,
            overview_url=overview_url,
            subscription_url=sub_url,
            gmp_url=empty_gmp,
            save_evidence=True,
        )
        assert set(parsed_no_gmp["evidence_manifests"].keys()) == {"overview", "subscription"}
        assert "gmp" not in parsed_no_gmp["evidence_manifests"]


def test_score_ipo_records_nested_evidence_manifests_and_resolves_verified_agent_sources(tmp_path, monkeypatch, ist_today):
    import scripts.score_ipo as score_mod

    monkeypatch.setenv("OPI_ENV", "test")
    monkeypatch.setenv("OPI_LLM_PROVIDER", "mock")
    monkeypatch.setattr(ingest_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(score_mod, "ROOT_DIR", tmp_path)

    pred_log = tmp_path / "prediction_log.csv"
    run_log = tmp_path / "run_log.csv"
    mv_log = tmp_path / "model_versions.csv"
    monkeypatch.setattr("opi.log.LOG_PATH", pred_log)
    monkeypatch.setattr("opi.log.RUN_LOG_PATH", run_log)
    monkeypatch.setattr("opi.log.MODEL_VERSIONS_PATH", mv_log)
    monkeypatch.setattr(score_mod, "render_dashboard_html", lambda: None)
    monkeypatch.setattr(score_mod, "is_company_in_master", lambda *a, **kw: (False, None))
    monkeypatch.setattr(score_mod, "get_market_data", lambda *a, **kw: (1.5, 14.0, 10.0))

    close_date = (ist_today - dt.timedelta(days=2)).isoformat()
    listing_date = (ist_today + dt.timedelta(days=5)).isoformat()
    overview_url = "https://www.chittorgarh.com/ipo/manifest-test-ipo/501/"
    sub_url = "https://www.chittorgarh.com/ipo_subscription/manifest-test-ipo/501/"

    # Plant poisoned legacy slug-only file that MUST NOT be used when manifest+URL-hash snapshot exists
    research_dir = tmp_path / "data" / "evidence" / "research"
    research_dir.mkdir(parents=True, exist_ok=True)
    (research_dir / f"{listing_date}_{slugify('Manifest Test Limited')}.html").write_text(
        "<html><body>POISONED_LEGACY_CONTENT</body></html>", encoding="utf-8"
    )

    from opi import offer_terms
    ov_html = _overview_html(price=200, listing_text=listing_date).replace(
        "<table>", f"<h1>Manifest Test Limited IPO</h1><table><tr><td>Close Date</td><td>{close_date}</td></tr>")
    def capture_terms(name, url, page):
        early = offer_terms.cutoff(close_date) - dt.timedelta(days=1)
        with patch("opi.actuals.datetime") as clock:
            clock.now.return_value = early.astimezone(dt.timezone.utc)
            with patch("opi.offer_terms.datetime", wraps=dt.datetime) as collection_clock:
                collection_clock.now.return_value = early
                offer_terms._save(name, close_date, url, page, early)

    capture_terms("Manifest Test Limited", overview_url, ov_html)
    sb_html = _sub_html(8.5)

    def fake_get(req_url, headers=None, timeout=15, **kwargs):
        if "ipo_subscription" in req_url:
            return _FakeResp(sb_html, 200, url=req_url)
        return _FakeResp(ov_html, 200, url="https://www.chittorgarh.com/ipo/manifest-test-ipo/501/?final=1")

    monkeypatch.setattr(ingest_mod.requests, "get", fake_get)

    captured_fixtures: list[dict | None] = []
    mock_schema = MagicMock(spec=IPOCandidateSchema)
    mock_schema.notes = "Research run via mock (model: mock)"
    mock_schema.grounding_metrics.return_value = {
        "total_fields": 10,
        "populated_fields": 2,
        "verified_fields": 2,
        "failed_grounding": 0,
        "fetch_failed": 0,
        "grounding_rate_pct": 100.0,
    }
    mock_schema.to_model_features.return_value = {}
    mock_schema.model_dump.return_value = {}

    def fake_agent(company_name, provider_name, html_fixtures=None, **kwargs):
        captured_fixtures.append(html_fixtures)
        return mock_schema

    with patch("opi.gmp.discover_gmp_url", return_value=None), \
         patch("opi.research_agent.execute_research_run", side_effect=fake_agent):
        score_mod.score_and_log_ipo(
            company="Manifest Test Limited",
            listing_date=listing_date,
            close_date=close_date,
            overview_url=overview_url,
            sub_url=sub_url,
            dry_run=False,
            log_path=pred_log,
            run_log_path=run_log,
        )

    # Research agent received verified URL-hashed HTML, NOT the poisoned legacy file
    assert len(captured_fixtures) == 1
    assert captured_fixtures[0] is not None
    assert captured_fixtures[0][overview_url] == ov_html
    assert captured_fixtures[0][sub_url] == sb_html
    assert "POISONED_LEGACY_CONTENT" not in captured_fixtures[0][overview_url]

    # Prediction log feature snapshot records nested evidence_manifests (no gmp, no flat keys)
    df = pd.read_csv(pred_log)
    assert len(df) == 1
    snap = json.loads(df.iloc[0]["features_snapshot_json"])
    assert "evidence_manifests" in snap
    em = snap["evidence_manifests"]
    assert set(em.keys()) == {"overview", "subscription", "lot_size", "issue_size_cr"}
    assert em["lot_size"]["content_sha256"] == em["overview"]["content_sha256"]
    assert em["issue_size_cr"]["accessed_at"] < em["overview"]["accessed_at"]
    assert "gmp" not in em
    for flat_key in (
        "overview_content_sha256",
        "overview_final_url",
        "overview_accessed_at",
        "subscription_content_sha256",
        "gmp_content_sha256",
    ):
        assert flat_key not in snap

    assert em["overview"]["requested_url"] == overview_url
    assert em["overview"]["final_url"] == "https://www.chittorgarh.com/ipo/manifest-test-ipo/501/?final=1"
    assert em["overview"]["content_sha256"] == hashlib.sha256(ov_html.encode("utf-8")).hexdigest()
    assert em["overview"]["parser_version"] == PARSER_VERSION
    assert dt.datetime.fromisoformat(em["overview"]["accessed_at"]).tzinfo is not None

    assert em["subscription"]["requested_url"] == sub_url
    assert em["subscription"]["content_sha256"] == hashlib.sha256(sb_html.encode("utf-8")).hexdigest()

    # Gracefully handles mocked ingest_ipo_data lacking evidence_manifests,
    # and falls back to legacy {listing_date}_{slug}.html ONLY when manifest is absent
    captured_fixtures.clear()
    legacy_only_company = "Legacy Fallback Limited"
    (research_dir / f"{listing_date}_{slugify(legacy_only_company)}.html").write_text(
        "<html><body>LEGACY_FALLBACK_HTML</body></html>", encoding="utf-8"
    )
    mock_parsed = {
        "issue_price": 150.0,
        "issue_size_cr": 300.0,
        "fresh_issue_pct": 100.0,
        "ofs_pct": 0.0,
        "lot_size": 50,
        "sub_qib": 4.0,
        "sub_nii": 3.0,
        "sub_retail": 2.0,
        "sub_total": 3.0,
        "gmp_pct": None,
        "gmp_as_of_date": close_date,
    }
    with patch("scripts.score_ipo.ingest_ipo_data", return_value=mock_parsed), \
         patch("opi.gmp.discover_gmp_url", return_value=None), \
         patch("opi.research_agent.execute_research_run", side_effect=fake_agent):
        score_mod.score_and_log_ipo(
            company=legacy_only_company,
            listing_date=listing_date,
            close_date=close_date,
            overview_url="https://mock.com/legacy-overview",
            sub_url="https://mock.com/legacy-sub",
            dry_run=False,
            log_path=pred_log,
            run_log_path=run_log,
        )

    assert captured_fixtures[0] == {"https://mock.com/legacy-overview": "<html><body>LEGACY_FALLBACK_HTML</body></html>"}
    df2 = pd.read_csv(pred_log)
    snap2 = json.loads(df2.iloc[1]["features_snapshot_json"])
    assert "evidence_manifests" not in snap2

    # When gmp_url IS provided, evidence_manifests includes "overview", "subscription", and "gmp"
    gmp_company = "Gmp Included Limited"
    gmp_url = "https://www.investorgain.com/gmp/gmp-included-ipo/601/"
    gmp_ov_url = "https://www.chittorgarh.com/ipo/gmp-included-ipo/601/"
    gmp_sub_url = "https://www.chittorgarh.com/ipo_subscription/gmp-included-ipo/601/"
    gmp_page_html = _gmp_html(close_date, 18.0)
    ov_html = ov_html.replace("Manifest Test Limited", gmp_company)
    capture_terms(gmp_company, gmp_ov_url, ov_html)

    def fake_get_with_gmp(req_url, headers=None, timeout=15, **kwargs):
        if "ipo_subscription" in req_url:
            return _FakeResp(sb_html, 200, url=req_url)
        if "investorgain" in req_url:
            return _FakeResp(gmp_page_html, 200, url=req_url)
        return _FakeResp(ov_html, 200, url=req_url)

    monkeypatch.setattr(ingest_mod.requests, "get", fake_get_with_gmp)
    captured_fixtures.clear()
    with patch("opi.research_agent.execute_research_run", side_effect=fake_agent):
        score_mod.score_and_log_ipo(
            company=gmp_company,
            listing_date=listing_date,
            close_date=close_date,
            overview_url=gmp_ov_url,
            sub_url=gmp_sub_url,
            gmp_url=gmp_url,
            dry_run=False,
            log_path=pred_log,
            run_log_path=run_log,
        )
    df3 = pd.read_csv(pred_log)
    snap3 = json.loads(df3.iloc[2]["features_snapshot_json"])
    assert set(snap3["evidence_manifests"]) == {"overview", "subscription", "gmp", "lot_size", "issue_size_cr"}
    assert snap3["evidence_manifests"]["gmp"]["requested_url"] == gmp_url

    # When manifest exists but snapshot is tampered, MUST NOT fall back to legacy slug-only file
    tampered_company = "Tampered Manifest Limited"
    tampered_ov_url = "https://mock.com/tampered-overview"
    tampered_sub_url = "https://mock.com/tampered-sub"
    tampered_stem = f"{listing_date}_{slugify(tampered_company)}_{url_cache_hash(tampered_ov_url)}"
    bad_bytes = b"<html><body>tampered</body></html>"
    tampered_snap = write_immutable(research_dir, tampered_stem, ".html", bad_bytes)
    write_manifest_revision(
        research_dir,
        tampered_stem,
        {
            "requested_url": tampered_ov_url,
            "normalized_url": normalize_url(tampered_ov_url),
            "final_url": tampered_ov_url,
            "accessed_at": "2026-11-30T10:00:00+00:00",
            "content_sha256": "0" * 64,
            "parser_version": PARSER_VERSION,
            "snapshot_file": tampered_snap.name,
            "snapshot_sha256": "0" * 64,
        },
    )
    (research_dir / f"{listing_date}_{slugify(tampered_company)}.html").write_text(
        "<html><body>SHOULD_NOT_FALLBACK</body></html>", encoding="utf-8"
    )
    captured_fixtures.clear()
    with patch("scripts.score_ipo.ingest_ipo_data", return_value=mock_parsed), \
         patch("opi.gmp.discover_gmp_url", return_value=None), \
         patch("opi.research_agent.execute_research_run", side_effect=fake_agent):
        score_mod.score_and_log_ipo(
            company=tampered_company,
            listing_date=listing_date,
            close_date=close_date,
            overview_url=tampered_ov_url,
            sub_url=tampered_sub_url,
            dry_run=False,
            log_path=pred_log,
            run_log_path=run_log,
        )
    assert captured_fixtures[0] is None


def test_discover_confirm_listing_date_rejects_unmanifested_and_reads_via_manifest(tmp_path, monkeypatch):
    research_dir = tmp_path / "data" / "evidence" / "research"
    research_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(discover_mod, "ROOT_DIR", tmp_path)

    overview_url = "https://www.chittorgarh.com/ipo/crystal-crop-protection-ipo/3180/"
    equiv_url = "HTTPS://WWW.Chittorgarh.COM/ipo/crystal-crop-protection-ipo/3180#top"
    uhash = url_cache_hash(overview_url)

    # 1. Slug-only unmanifested HTML MUST be rejected
    (research_dir / "2026-11-14_crystal-crop-protection.html").write_text(
        _overview_html(listing_text="Thursday, November 26, 2026"),
        encoding="utf-8",
    )
    assert discover_mod.confirm_listing_date_from_overview(overview_url) is None

    # 2. Unmanifested URL-hashed HTML MUST also be rejected
    stem = f"2026-11-14_crystal-crop-protection_{uhash}"
    html_bytes = _overview_html(listing_text="Thursday, November 26, 2026").encode("utf-8")
    snap_path = write_immutable(research_dir, stem, ".html", html_bytes)
    assert discover_mod.confirm_listing_date_from_overview(overview_url) is None

    # 3. Manifest with mismatched requested_url MUST be rejected
    sha_hex = hashlib.sha256(html_bytes).hexdigest()
    bad_man_path = write_manifest_revision(
        research_dir,
        stem,
        {
            "requested_url": "https://www.chittorgarh.com/ipo/wrong-company/9999/",
            "normalized_url": normalize_url("https://www.chittorgarh.com/ipo/wrong-company/9999/"),
            "final_url": overview_url,
            "accessed_at": "2026-11-14T10:00:00+00:00",
            "content_sha256": sha_hex,
            "parser_version": PARSER_VERSION,
            "snapshot_file": snap_path.name,
            "snapshot_sha256": sha_hex,
        },
    )
    assert discover_mod.confirm_listing_date_from_overview(overview_url) is None

    # 4. Valid manifest revision with matching URL and SHA-256 succeeds (even via normalized variant)
    good_man_path = write_manifest_revision(
        research_dir,
        stem,
        {
            "requested_url": overview_url,
            "normalized_url": normalize_url(overview_url),
            "final_url": overview_url,
            "accessed_at": "2026-11-14T10:05:00+00:00",
            "content_sha256": sha_hex,
            "parser_version": PARSER_VERSION,
            "snapshot_file": snap_path.name,
            "snapshot_sha256": sha_hex,
        },
    )
    assert good_man_path != bad_man_path
    assert discover_mod.confirm_listing_date_from_overview(equiv_url) == dt.date(2026, 11, 26)

    # 5. Distinct URL for same slug uses its own manifest and never collides
    other_url = "https://www.chittorgarh.com/ipo/crystal-crop-protection-ipo/9998/"
    other_uhash = url_cache_hash(other_url)
    other_stem = f"2026-11-14_crystal-crop-protection_{other_uhash}"
    other_bytes = _overview_html(listing_text="Wednesday, December 09, 2026").encode("utf-8")
    other_snap = write_immutable(research_dir, other_stem, ".html", other_bytes)
    other_sha = hashlib.sha256(other_bytes).hexdigest()
    # Legacy *_{url_hash12}.json manifest format also resolves cleanly
    (research_dir / f"{other_stem}.json").write_text(
        json.dumps(
            {
                "requested_url": other_url,
                "content_sha256": other_sha,
                "snapshot_file": other_snap.name,
            }
        ),
        encoding="utf-8",
    )
    assert discover_mod.confirm_listing_date_from_overview(other_url) == dt.date(2026, 12, 9)
    assert discover_mod.confirm_listing_date_from_overview(equiv_url) == dt.date(2026, 11, 26)

    # 6. Tampering snapshot HTML bytes invalidates SHA-256 check -> MUST return None
    snap_path.write_text(_overview_html(listing_text="Friday, December 04, 2026"), encoding="utf-8")
    assert discover_mod.confirm_listing_date_from_overview(overview_url) is None
