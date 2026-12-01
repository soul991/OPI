#!/usr/bin/env python3
"""[DEPRECATED in Phase 10 / refused in Phase 29 - see scripts/score_ipo.py]

Deprecated historical October 15-19, 2026 IPO scoring script (D-150).
Refuses execution because it wrote mutable market evidence. Replaced by scripts/score_ipo.py.
"""

from __future__ import annotations

from typing import Any

DEPRECATION_MESSAGE = "deprecated, writes mutable evidence"


def save_market_evidence(as_of_date: str = "2026-10-19") -> tuple[float, float, float]:
    """Deprecated entrypoint; refuses to run because it wrote mutable evidence."""
    raise RuntimeError(DEPRECATION_MESSAGE)


def fetch_and_snapshot(url: str, category: str, listing_date: str, company: str) -> str:
    """Deprecated entrypoint; refuses to run because it wrote mutable evidence."""
    raise RuntimeError(DEPRECATION_MESSAGE)


def run_candidate_scoring() -> list[dict[str, Any]]:
    """Deprecated entrypoint; refuses to run because it wrote mutable evidence."""
    raise RuntimeError(DEPRECATION_MESSAGE)


def main() -> int:
    """Deprecated CLI entrypoint; refuses to run because it wrote mutable evidence."""
    raise RuntimeError(DEPRECATION_MESSAGE)


if __name__ == "__main__":
    raise SystemExit(main())
