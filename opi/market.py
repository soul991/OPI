#!/usr/bin/env python3
"""opi.market - Evidence-backed market macro fetcher (D-048).

Fetches official exchange index (^NSEI) and volatility (^INDIAVIX) data via yfinance,
persisting raw payloads under data/evidence/market/<date>_nifty.raw with SHA-256 digests
and parsed market evidence in data/evidence/market/<date>_nifty.json.
Never estimates or mocks data; prints NOT_AVAILABLE if the source is unreachable.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional

from opi.actuals import latest_manifest, write_immutable, write_manifest_revision

ROOT_DIR = Path(__file__).resolve().parents[1]
MARKET_EVIDENCE_DIR = ROOT_DIR / "data" / "evidence" / "market"


def fetch_market_history(
    start_date: str,
    end_date: str,
    save: bool = True,
    overwrite: bool = False,
    market_dir: Optional[Path] = None,
) -> Dict[str, Dict[str, Any]]:
    """Fetch daily ^NSEI and ^INDIAVIX history for a date range and save evidence files.

    Args:
        start_date: YYYY-MM-DD
        end_date: YYYY-MM-DD
        save: Whether to persist .raw and .json evidence
        overwrite: If False, never overwrite existing evidence files (D-085)
        market_dir: Optional directory override for saving (defaults to data/evidence/market)

    Returns:
        Dict mapping date string (YYYY-MM-DD) to parsed dictionary.
    """
    try:
        import yfinance as yf
    except ImportError:
        print("NOT_AVAILABLE: yfinance is not installed", file=sys.stderr)
        return {}

    target_dir = market_dir or MARKET_EVIDENCE_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    # Extend start date backward slightly to ensure previous trading day's close is fetched
    start_dt = dt.datetime.strptime(start_date, "%Y-%m-%d").date()
    end_dt = dt.datetime.strptime(end_date, "%Y-%m-%d").date()
    fetch_start = (start_dt - dt.timedelta(days=7)).strftime("%Y-%m-%d")
    fetch_end = (end_dt + dt.timedelta(days=2)).strftime("%Y-%m-%d")

    try:
        nifty_ticker = yf.Ticker("^NSEI")
        nifty_hist = nifty_ticker.history(start=fetch_start, end=fetch_end)
    except Exception as exc:
        print(f"NOT_AVAILABLE: failed to fetch ^NSEI: {exc}", file=sys.stderr)
        return {}

    vix_hist = None
    try:
        vix_ticker = yf.Ticker("^INDIAVIX")
        vix_hist = vix_ticker.history(start=fetch_start, end=fetch_end)
    except Exception as exc:
        print(f"WARNING: failed to fetch ^INDIAVIX: {exc}", file=sys.stderr)

    if nifty_hist.empty or len(nifty_hist) < 2:
        print("NOT_AVAILABLE: insufficient ^NSEI data returned", file=sys.stderr)
        return {}

    import pandas as pd
    import math

    results: Dict[str, Dict[str, Any]] = {}
    now_iso = dt.datetime.now(dt.timezone.utc).isoformat()
    IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
    now_ist = dt.datetime.now(IST)
    today_ist = now_ist.date()

    for i in range(1, len(nifty_hist)):
        row_dt = nifty_hist.index[i].date()
        date_str = row_dt.strftime("%Y-%m-%d")

        # Filter within requested range
        if row_dt < start_dt or row_dt > end_dt:
            continue

        # Prevent storing intraday quotes: only store close for completed days after 15:30 IST
        if row_dt > today_ist:
            continue
        if row_dt == today_ist and (now_ist.hour < 15 or (now_ist.hour == 15 and now_ist.minute < 30)):
            # Market session in progress; do not store intraday quote as completed daily close
            continue

        close_raw = nifty_hist["Close"].iloc[i]
        prev_close_raw = nifty_hist["Close"].iloc[i - 1]

        if pd.isna(close_raw) or pd.isna(prev_close_raw):
            continue

        close_val = float(close_raw)
        prev_close_val = float(prev_close_raw)

        if math.isnan(close_val) or math.isnan(prev_close_val) or prev_close_val <= 0:
            continue

        day_ret_pct = round(((close_val - prev_close_val) / prev_close_val) * 100.0, 2)
        if math.isnan(day_ret_pct):
            continue

        vix_val = None
        if vix_hist is not None and not vix_hist.empty:
            vix_matches = vix_hist[vix_hist.index.date == row_dt]
            if not vix_matches.empty:
                v_raw = vix_matches["Close"].iloc[0]
                if not pd.isna(v_raw) and not math.isnan(float(v_raw)):
                    vix_val = round(float(v_raw), 2)

        # Raw payload representing the full quote record
        raw_payload = {
            "symbol": "^NSEI",
            "date": date_str,
            "open": float(nifty_hist["Open"].iloc[i]),
            "high": float(nifty_hist["High"].iloc[i]),
            "low": float(nifty_hist["Low"].iloc[i]),
            "close": close_val,
            "prev_close": prev_close_val,
            "volume": int(nifty_hist["Volume"].iloc[i]) if "Volume" in nifty_hist else 0,
            "day_return_pct": day_ret_pct,
            "vix_close": vix_val,
            "source": "^NSEI / ^INDIAVIX via yfinance (public exchange data)",
            "fetched_at": now_iso,
        }

        raw_bytes = json.dumps(raw_payload, indent=2, sort_keys=True).encode("utf-8")
        sha256_hash = hashlib.sha256(raw_bytes).hexdigest()
        stem = f"{date_str}_nifty"
        raw_filename = f"{stem}.{sha256_hash[:16]}.raw"

        parsed_data = {
            "as_of_date": date_str,
            "nifty_close": close_val,
            "nifty_prev_close": prev_close_val,
            "nifty_day_return_pct": day_ret_pct,
            "india_vix": vix_val,
            "source": "^NSEI via yfinance (public exchange data)",
            "accessed_at": now_iso,
            "sha256": sha256_hash,
            "raw_file": raw_filename,
            "snapshot_file": raw_filename,
            "snapshot_sha256": sha256_hash,
        }

        if save:
            existing = latest_manifest(target_dir, stem)
            if existing is None or overwrite:
                raw_path = write_immutable(target_dir, stem, ".raw", raw_bytes)
                parsed_data["raw_file"] = raw_path.name
                parsed_data["snapshot_file"] = raw_path.name
                write_manifest_revision(target_dir, stem, parsed_data)

        results[date_str] = parsed_data

    return results


def ensure_market_evidence_for_listed_dates(
    log_path: Optional[Path] = None,
    save: bool = True,
    overwrite: bool = False,
    market_dir: Optional[Path] = None,
    run_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Ensure every listed IPO with recorded outcome has evidenced Nifty data (D-085).

    Reads prediction_log.csv, identifies listing dates with recorded actual outcomes,
    checks if data/evidence/market/<date>_nifty.{raw,json} exists.
    If missing, fetches market data via yfinance and writes evidence.
    Never overwrites existing files unless overwrite=True.
    Logs MARKET_EVIDENCE RECORDED or SKIPPED_<reason> to run_log.csv.
    """
    import pandas as pd

    target_log = log_path or (ROOT_DIR / "predictions" / "prediction_log.csv")
    if not target_log.exists():
        return {"status": "SKIPPED_NO_LOG", "recorded": [], "missing": []}

    try:
        df = pd.read_csv(target_log, dtype=str)
    except Exception as e:
        return {"status": "SKIPPED_ERROR", "error": str(e), "recorded": [], "missing": []}

    if "status" not in df.columns or "actual_gain_pct" not in df.columns:
        return {"status": "SKIPPED_INVALID_COLUMNS", "recorded": [], "missing": []}

    from opi.discover import get_today_ist
    try:
        today_ist = dt.datetime.strptime(get_today_ist(), "%Y-%m-%d").date()
    except Exception:
        today_ist = dt.date.today()

    fwd = df[df["status"].str.strip().str.upper() == "FORWARD"]

    needed_dates = []
    for _, r in fwd.iterrows():
        ld_str = str(r.get("listing_date", "")).strip()[:10]
        try:
            ld = dt.datetime.strptime(ld_str, "%Y-%m-%d").date()
            if ld <= today_ist:
                needed_dates.append(ld_str)
        except Exception:
            continue
    needed_dates = sorted(set(needed_dates))

    target_dir = market_dir or MARKET_EVIDENCE_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    recorded: List[str] = []
    skipped: List[str] = []

    for d in needed_dates:
        stem = f"{d}_nifty"
        existing = latest_manifest(target_dir, stem)
        if not overwrite and existing is not None:
            raw_name = existing.get("snapshot_file") or existing.get("raw_file") or f"{d}_nifty.raw"
            if (target_dir / str(raw_name)).is_file():
                continue

        # Missing evidence for this listed date; attempt fetch
        try:
            fetched = fetch_market_history(
                start_date=d,
                end_date=d,
                save=save,
                overwrite=overwrite,
                market_dir=target_dir,
            )
            if d in fetched:
                recorded.append(d)
                if run_id:
                    from opi.log import append_run_log
                    append_run_log(run_id, "MARKET_EVIDENCE", d, "RECORDED", f"Recorded Nifty evidence for {d}")
            else:
                skipped.append(d)
                if run_id:
                    from opi.log import append_run_log
                    append_run_log(run_id, "MARKET_EVIDENCE", d, "SKIPPED_UNAVAILABLE", f"Market data unavailable for {d}")
        except Exception as exc:
            skipped.append(d)
            if run_id:
                from opi.log import append_run_log
                append_run_log(run_id, "MARKET_EVIDENCE", d, "SKIPPED_FETCH_FAILED", str(exc))

    return {
        "status": "OK",
        "needed_dates": needed_dates,
        "recorded": recorded,
        "skipped": skipped,
    }


def get_nifty_market_move(date_str: str, market_dir: Optional[Path] = None) -> Optional[float]:
    """Retrieve evidenced Nifty day return percentage for a specific date.

    Resolves revisioned market manifests via latest_manifest (with read-only legacy fallback).
    Returns None if no evidence file exists or if day return cannot be computed.
    """
    target_dir = market_dir or MARKET_EVIDENCE_DIR
    data = latest_manifest(target_dir, f"{date_str}_nifty")
    if data is None and target_dir.is_dir():
        for cand in sorted(target_dir.glob(f"{date_str}*.json"), reverse=True):
            try:
                loaded = json.loads(cand.read_text(encoding="utf-8"))
                if isinstance(loaded, dict) and (
                    "nifty_day_return_pct" in loaded
                    or ("nifty_close" in loaded and "nifty_prev_close" in loaded)
                ):
                    data = loaded
                    break
            except Exception:
                continue

    if not isinstance(data, dict):
        return None

    try:
        if "nifty_day_return_pct" in data and data["nifty_day_return_pct"] is not None:
            return float(data["nifty_day_return_pct"])
        if "nifty_close" in data and "nifty_prev_close" in data:
            c = float(data["nifty_close"])
            p = float(data["nifty_prev_close"])
            return round(((c - p) / p) * 100.0, 2)
    except Exception:
        return None

    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch and record evidenced market data (D-048)")
    parser.add_argument("--start", default="2026-10-21", help="Start date (YYYY-MM-DD)")
    parser.add_argument("--end", default="2026-10-23", help="End date (YYYY-MM-DD)")
    args = parser.parse_args()

    results = fetch_market_history(args.start, args.end, save=True)
    if not results:
        print("NOT_AVAILABLE")
        return 1

    print(f"Successfully recorded market evidence for {len(results)} dates:")
    for d, data in sorted(results.items()):
        print(f"  {d}: close={data['nifty_close']:.2f}, prev={data['nifty_prev_close']:.2f}, move={data['nifty_day_return_pct']:+.2f}%, vix={data.get('india_vix')}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
