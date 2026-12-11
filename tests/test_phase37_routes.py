import pytest
from opi.notify import STAGE_IDENTITIES, stage_route
from opi.notify_run import main


def test_split_routes_and_partial_configuration(monkeypatch):
    for stage, identity in STAGE_IDENTITIES.items():
        monkeypatch.setenv(f"OPI_{identity}_TOKEN", f"mock-{stage}")
        monkeypatch.setenv(f"OPI_{identity}_CHAT_ID", f"mock-chat-{stage}")
        assert stage_route(stage, False) == {}
    monkeypatch.setenv("OPI_TELEGRAM_ROUTING", "separate")
    for stage in STAGE_IDENTITIES:
        assert stage_route(stage, False) == {"token": f"mock-{stage}", "chat_id": f"mock-chat-{stage}"}
    monkeypatch.setenv("OPI_REVIEW_TOKEN", "mock-listing")
    with pytest.raises(ValueError):
        stage_route("announce", False)
    monkeypatch.delenv("OPI_REVIEW_TOKEN")
    assert main(["--stage", "announce"]) == 1
    assert stage_route("listing", True) == {}


def test_listing_dry_run_leaves_pending_outcome_untouched(tmp_path, monkeypatch):
    from opi.stage_listing import run_listing_stage
    from unittest.mock import Mock

    prediction = tmp_path / "predictions.csv"
    content = "company,status,close_date,listing_date,actual_gain_pct\nPending,FORWARD,2026-12-08,2026-12-09,\n"
    prediction.write_text(content)
    acquire = Mock(side_effect=AssertionError("dry run attempted outcome acquisition"))
    monkeypatch.setattr("opi.stage_listing.execute_two_tier_outcome_chain", acquire)
    assert run_listing_stage(today_ist="2026-12-09", dry_run=True, prediction_log_path=prediction,
                             run_log_path=tmp_path / "log.csv", preview_log_path=tmp_path / "preview.csv",
                             alerts_csv=tmp_path / "alerts.csv") == []
    acquire.assert_not_called()
    assert list(tmp_path.iterdir()) == [prediction]
    assert prediction.read_text() == content


def test_three_stages_share_dedupe_through_scheduler_entrypoint(tmp_path, monkeypatch, listing_evidence):
    import csv
    import json
    from functools import partial
    from io import BytesIO
    import pandas as pd
    from opi import notify_run, stage_announce, stage_preview, stage_listing

    monkeypatch.setenv("OPI_TELEGRAM_ROUTING", "separate")
    for name, identity in STAGE_IDENTITIES.items():
        monkeypatch.setenv(f"OPI_{identity}_TOKEN", f"mock-{name}")
        monkeypatch.setenv(f"OPI_{identity}_CHAT_ID", f"private-{name}")

    company = "Example & Co."
    close_date, listing_date = "2026-12-03", "2026-12-08"
    candidate = dict(company=company, status="BIDDING_OPEN", type="Mainboard", close_date=close_date,
                     listing_date=listing_date, issue_price=100, lot_size=50)
    ledger, previews, predictions = (tmp_path / f for f in ("ledger.csv", "previews.csv", "predictions.csv"))
    listing_evidence(company, listing_date, 110)
    pd.DataFrame([dict(company=company, status="FORWARD", close_date=close_date, listing_date=listing_date,
                       features_snapshot_json=json.dumps(dict(issue_price=100, lot_size=50)),
                       actual_gain_pct=10, pred_gain_pct=8)]).to_csv(predictions, index=False)
    monkeypatch.setattr("opi.stage_preview.get_today_ist", lambda: close_date)
    monkeypatch.setattr("scripts.score_ipo.get_market_data", lambda **kwargs: (2., 14., 10.))
    monkeypatch.setattr(notify_run, "run_announce_stage", partial(stage_announce.run_announce_stage,
                        candidates=[candidate], alerts_csv=ledger))
    monkeypatch.setattr(notify_run, "run_preview_stage", partial(stage_preview.run_preview_stage,
                        candidates=[candidate], alerts_csv=ledger, preview_csv=previews))
    monkeypatch.setattr(notify_run, "run_listing_stage", partial(stage_listing.run_listing_stage,
                        today_ist=listing_date, alerts_csv=ledger, prediction_log_path=predictions,
                        preview_log_path=previews, run_log_path=tmp_path / "run.csv"))
    captured = []

    def send(req, timeout):
        stage = req.full_url.split("botmock-")[1].split("/")[0]
        if req.full_url.endswith("/getMe"):
            from opi.notify import BOT_IDENTITIES
            handle, name = BOT_IDENTITIES[stage]
            return BytesIO(json.dumps({"ok": True, "result": {"is_bot": True, "username": handle, "first_name": name}}).encode())
        if req.full_url.endswith("/getChat"):
            return BytesIO(json.dumps({"ok": True, "result": {"id": f"private-{stage}", "type": "private"}}).encode())
        captured.append((req.full_url, json.loads(req.data)))
        return BytesIO(b'{"ok":true}')

    monkeypatch.setattr("urllib.request.urlopen", send)
    assert notify_run.main(["--preflight"]) == 0
    for stage in STAGE_IDENTITIES:
        assert notify_run.main(["--stage", stage, "--dry-run"]) == 0
    assert not captured and not ledger.exists() and not previews.exists()
    for _ in range(2):
        for stage in STAGE_IDENTITIES:
            assert notify_run.main(["--stage", stage]) == 0
    assert len(captured) == 3
    for (url, payload), stage in zip(captured, STAGE_IDENTITIES):
        assert url.endswith(f"/botmock-{stage}/sendMessage")
        assert payload["chat_id"] == f"private-{stage}"
        assert company in payload["text"] and "parse_mode" not in payload
    assert "Error: 2.00 pp" in captured[-1][1]["text"]
    with ledger.open() as stream:
        assert [r["stage"] for r in csv.DictReader(stream)] == list(STAGE_IDENTITIES)


def test_live_workflow_rerun_stops_before_stage(monkeypatch):
    from opi import notify_run

    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "2")
    monkeypatch.setattr(notify_run, "run_announce_stage", lambda **kw: pytest.fail("unexpected send"))
    assert notify_run.main(["--stage", "announce"]) == 1
