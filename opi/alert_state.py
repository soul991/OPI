"""
Alert state and idempotency manager for OPI.
Tracks dispatched Telegram alerts in predictions/alerts_sent.csv to guarantee
at-most-once delivery across duplicate triggers, reruns, or retries.
"""

from datetime import datetime, timezone, timedelta
import hashlib
import os
from pathlib import Path
from typing import Optional, Set, Tuple
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_ALERTS_CSV = ROOT_DIR / "predictions" / "alerts_sent.csv"
ALERTS_COLUMNS = [
    "sent_at_ist",
    "company",
    "close_date",
    "listing_date",
    "alert_type",
    "stage",
    "message_digest",
    "run_id",
]
VALID_ALERT_TYPES = {"announce", "preview", "listing"}

# IST is UTC + 5:30
IST = timezone(timedelta(hours=5, minutes=30))


def get_current_ist_str() -> str:
    """Return current IST timestamp formatted as ISO-like string."""
    return datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")


def compute_message_digest(text: str) -> str:
    """Return truncated SHA-256 digest of message text for deduplication/audit."""
    if not text:
        return ""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def ensure_alerts_file(csv_path: Optional[Path] = None) -> Path:
    """Ensure the alerts_sent.csv file exists with proper headers."""
    target_path = Path(csv_path) if csv_path else DEFAULT_ALERTS_CSV
    if not target_path.exists():
        target_path.parent.mkdir(parents=True, exist_ok=True)
        with open(target_path, "w", encoding="utf-8") as f:
            f.write(",".join(ALERTS_COLUMNS) + "\n")
    return target_path


def load_sent_keys(csv_path: Optional[Path] = None) -> Set[Tuple[str, str, str]]:
    """Return set of normalized (normalized_company, close_date, alert_type) tuples.
    
    Fails loudly with RuntimeError if the file exists but cannot be read or parsed.
    """
    from opi.discover import normalize_company_name

    target_path = Path(csv_path) if csv_path else DEFAULT_ALERTS_CSV
    if not target_path.exists():
        return set()
    try:
        if target_path.stat().st_size == 0:
            raise ValueError("alert ledger is empty; expected CSV headers")
        df = pd.read_csv(target_path, dtype=str).fillna("")
        required = {"company", "close_date", "alert_type"}
        if not required.issubset(df.columns):
            raise ValueError("alert ledger is missing required identity columns")
        if any(not str(v).strip() for v in df["company"]):
            raise ValueError("alert ledger contains a row without an issuer")
        if any(str(v).strip().lower() not in VALID_ALERT_TYPES for v in df["alert_type"]):
            raise ValueError("alert ledger contains an invalid alert type")
        keys = set()
        for _, row in df.iterrows():
            comp_norm = normalize_company_name(row.get("company", ""))
            c_date = row.get("close_date", "").strip()
            a_type = row.get("alert_type", "").strip().lower()
            if comp_norm and a_type:
                keys.add((comp_norm, c_date, a_type))
                # Also store raw lower for exact string matches
                keys.add((row.get("company", "").strip().lower(), c_date, a_type))
        return keys
    except Exception as e:
        raise RuntimeError(f"Corrupted or unreadable alert state file {target_path}: {e}")


def already_sent(
    company: str,
    close_date: str,
    alert_type: str,
    csv_path: Optional[Path] = None,
) -> bool:
    """
    Check if an alert of the given type has already been sent for company and close date.
    Idempotency key: (normalize_company_name(company), close_date, alert_type.lower()).
    """
    if not company or not alert_type:
        return False
    from opi.discover import normalize_company_name

    keys = load_sent_keys(csv_path)
    norm_comp = normalize_company_name(company)
    c_date = str(close_date).strip()
    a_type = alert_type.strip().lower()

    return (norm_comp, c_date, a_type) in keys or (company.strip().lower(), c_date, a_type) in keys


def record_alert_sent(
    company: str,
    close_date: str,
    listing_date: str,
    alert_type: str,
    stage: str,
    text: str,
    run_id: Optional[str] = None,
    csv_path: Optional[Path] = None,
) -> None:
    """
    Record a successfully delivered alert to the idempotency store.
    """
    a_type = alert_type.strip().lower()
    if a_type not in VALID_ALERT_TYPES:
        raise ValueError(f"Invalid alert_type '{alert_type}'. Must be one of {VALID_ALERT_TYPES}")

    target_path = ensure_alerts_file(csv_path)
    sent_at = get_current_ist_str()
    digest = compute_message_digest(text)
    effective_run_id = run_id or os.environ.get("GITHUB_RUN_ID", "local")

    new_row = pd.DataFrame(
        [
            {
                "sent_at_ist": sent_at,
                "company": company.strip(),
                "close_date": str(close_date).strip(),
                "listing_date": str(listing_date).strip() if listing_date else "",
                "alert_type": a_type,
                "stage": stage.strip(),
                "message_digest": digest,
                "run_id": str(effective_run_id),
            }
        ]
    )

    # Append safely
    new_row.to_csv(target_path, mode="a", header=not target_path.exists(), index=False)


def claim_alert(company: str, stage: str, csv_path: Optional[Path] = None) -> bool:
    """Reserve a delivery before contacting Telegram. Existing claims require reconciliation."""
    from opi.discover import normalize_company_name

    target = Path(csv_path) if csv_path else DEFAULT_ALERTS_CSV
    normalized = normalize_company_name(company)
    if not normalized or stage not in VALID_ALERT_TYPES:
        raise ValueError("A delivery claim requires a known issuer and stage")
    if any(name == normalized and kind == stage for name, _, kind in load_sent_keys(target)):
        return False

    directory = target.parent / ("." + target.stem + "_claims")
    directory.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    try:
        with (directory / f"{stage}-{key}").open("x", encoding="utf-8") as stream:
            stream.write(f"{get_current_ist_str()} {company} {stage}\n")
    except FileExistsError:
        return False
    return True
