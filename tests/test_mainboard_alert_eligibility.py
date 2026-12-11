"""Keep trust-unit offerings out of Mainboard discovery and alerts."""
from __future__ import annotations

from opi.discover import parse_discovery_html
from opi.stage_announce import run_announce_stage
from opi.stage_preview import run_preview_stage


def test_both_discovery_layouts_exclude_trusts_and_keep_cosmetics(monkeypatch):
    monkeypatch.setattr("opi.gmp.discover_gmp_url", lambda *_a, **_kw: None)
    titles = (
        ("NDR InvIT Trust", "Mainboard", "/ipo/ndr-invit-trust/11/"),
        ("Example Property Trust", "REIT", "/ipo/property-reit/22/"),
        ("Ordinary Cosmetics Limited", "Mainboard", "/ipo/ordinary-cosmetics/33/"),
    )
    rows = "".join(
        f"<tr><td><a href='{url}'>{company}</a></td><td>2026-12-22</td>"
        f"<td>2026-12-24</td><td>2026-12-28</td><td>100</td><td>500</td><td>{kind}</td></tr>"
        for company, kind, url in titles
    )
    summary_rows = "".join(
        f"<tr><td><a href='{url}'>{company}</a></td><td>22 - 24 Dec</td></tr>"
        for company, _, url in titles
    )
    for html in (
        f"<table><tr><th>Issuer</th></tr>{rows}</table>",
        f"<table><tr><th>Issuer</th></tr>{summary_rows}</table>",
    ):
        candidates = parse_discovery_html(
            html, as_of_date="2026-12-11", master_lookup={}, confirm_overview=False
        )
        assert [c["company"] for c in candidates] == ["Ordinary Cosmetics Limited"]


def test_direct_trust_candidates_never_claim_or_send_alerts(tmp_path, monkeypatch):
    def unexpected(*_args, **_kwargs):
        raise AssertionError("A trust offer reached delivery or claimed a ledger entry")

    monkeypatch.setattr("opi.stage_preview.get_today_ist", lambda: "2026-12-22")
    for module in ("opi.stage_announce", "opi.stage_preview"):
        monkeypatch.setattr(f"{module}.send_telegram", unexpected)
        monkeypatch.setattr(f"{module}.claim_alert", unexpected)
    candidates = [
        {
            "company": "NDR InvIT Trust",
            "type": "Mainboard",  # A provider's label cannot override known issuer class.
            "status": "BIDDING_OPEN",
            "close_date": "2026-12-22",
            "listing_date": "2026-12-28",
        },
        {
            "company": "Example Property Trust",
            "type": "REIT",
            "status": "BIDDING_OPEN",
            "close_date": "2026-12-22",
            "listing_date": "2026-12-28",
        },
    ]
    ledger = tmp_path / "alerts_sent.csv"
    assert run_announce_stage(candidates=candidates, alerts_csv=ledger) == []
    assert run_preview_stage(candidates=candidates, alerts_csv=ledger,
                             preview_csv=tmp_path / "preview_log.csv") == []
    assert not ledger.exists()
