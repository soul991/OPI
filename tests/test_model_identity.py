from datetime import datetime, timedelta, timezone

import pytest

from opi.model_identity import new_model_identity, prediction_model_name


def test_identity_is_deterministic_and_uses_utc_date():
    when = datetime(2026, 12, 12, 1, 0, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    identity = new_model_identity("v4.4.0", when, "a" * 32)
    assert identity == {
        "model_version": "v4.4.0",
        "model_name": "OPI-v4.4.0-2026-12-11-" + "a" * 32,
        "trained_at_utc": "2026-12-11T19:30:00Z",
        "build_id": "a" * 32,
    }
    assert identity != new_model_identity("v4.4.0", when, "b" * 32)


@pytest.mark.parametrize("version,stamp,build", [
    ("=evil", datetime.now(timezone.utc), "a" * 32),
    ("v4", datetime.now(), "a" * 32),
    ("v4", datetime.now(timezone.utc), "not-a-build"),
])
def test_invalid_identity_rejected(version, stamp, build):
    with pytest.raises(ValueError):
        new_model_identity(version, stamp, build)


def test_fallback_never_uses_active_model_or_assumes_created_date():
    models = {"v1": {"model_version": "v1", "created_at": "2020-01-01T00:00:00Z"},
              "v2": {"model_version": "v2", "model_name": "OPI-v2-2026-01-01-" + "a" * 32}}
    assert prediction_model_name("v1", models) == "OPI v1 (training date unknown; legacy metadata)"
    assert prediction_model_name("v2", models) == models["v2"]["model_name"]
    assert prediction_model_name("", models) == "OPI unknown model (no recorded model version)"
    assert prediction_model_name("=1+1", models).startswith("OPI ")
    assert "unknown" in prediction_model_name("v3", models)
    assert "unknown" in prediction_model_name("v1", {"v1": models["v2"]})


def test_display_does_not_duplicate_build_id_from_canonical_version():
    build_id = "b" * 32
    identity = new_model_identity("v4.4.0-" + build_id, datetime(2026, 12, 11, tzinfo=timezone.utc), build_id)
    assert identity["model_version"] == "v4.4.0-" + build_id
    assert identity["model_name"] == "OPI-v4.4.0-2026-12-11-" + build_id
