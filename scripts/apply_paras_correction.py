#!/usr/bin/env python3
"""[DEPRECATED] scripts/apply_paras_correction.py - Historical Paras Healthcare correction script.

Deprecated in Phase 29 (D-150): wrote mutable un-revisioned evidence files.
Refuses execution on import/call. Use opi.outcomes / opi.actuals immutable helpers instead.
"""

from __future__ import annotations

from typing import Any

DEPRECATION_MESSAGE = "deprecated, writes mutable evidence"


def run_paras_correction(dry_run: bool = False) -> dict[str, Any]:
    """Deprecated entrypoint; refuses to run because it wrote mutable evidence."""
    raise RuntimeError(DEPRECATION_MESSAGE)


def main() -> int:
    """Deprecated CLI entrypoint; refuses to run because it wrote mutable evidence."""
    raise RuntimeError(DEPRECATION_MESSAGE)


if __name__ == "__main__":
    raise SystemExit(main())
