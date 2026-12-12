"""Identity assigned once per trained model; never infer legacy training dates."""

import re
from datetime import datetime, timezone

_VERSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,127}\Z")
_BUILD_ID = re.compile(r"[0-9a-f]{32}\Z")


def new_model_identity(version: str, trained_at_utc: datetime, build_id: str) -> dict:
    """Create frozen identity from a unique model ID, actual fit completion, and UUID4 hex.

    The caller must allocate a fresh ID for each fitted artifact and persist the
    returned dictionary unchanged in the artifact and metadata.
    """
    if not isinstance(version, str) or not _VERSION.fullmatch(version):
        raise ValueError("Invalid model version")
    if not isinstance(build_id, str) or not _BUILD_ID.fullmatch(build_id):
        raise ValueError("build_id must be 32 lowercase hexadecimal characters")
    if not isinstance(trained_at_utc, datetime) or trained_at_utc.tzinfo is None or trained_at_utc.utcoffset() is None:
        raise ValueError("trained_at_utc must be timezone-aware")
    stamp = trained_at_utc.astimezone(timezone.utc)
    suffix = f"-{build_id}"
    display_version = version[:-len(suffix)] if version.endswith(suffix) else version
    branded = display_version if display_version.upper().startswith("OPI-") else f"OPI-{display_version}"
    return {
        "model_version": version,
        "model_name": f"{branded}-{stamp.date().isoformat()}-{build_id}",
        "trained_at_utc": stamp.isoformat().replace("+00:00", "Z"),
        "build_id": build_id,
    }


def prediction_model_name(model_version, models=None):
    """Display only an exact immutable recorded ID; never guess a legacy date.

    Registry metadata is usable only where its model_version matches the frozen
    prediction ID. Unknown or absent IDs stay explicit, never current champion.
    Prefix every value to prevent spreadsheet formula interpretation.
    """
    version = str(model_version or "").strip()
    if not version:
        return "OPI unknown model (no recorded model version)"
    entry = (models or {}).get(version, {})
    if isinstance(entry, dict) and entry.get("model_version") == version:
        name = entry.get("model_name")
        if isinstance(name, str) and name.strip():
            name = name.strip()
            return name if name.startswith("OPI-") else f"OPI {name}"
    return f"OPI {version} (training date unknown; legacy metadata)"
