"""
Unified Telegram alert runner entrypoint for OPI (Phase 21).
Dispatches announce, preview, or listing stage alerts with deduplication
and dry-run support.
"""

import argparse
import logging
import os
import sys
from typing import List, Dict, Any

from opi.stage_announce import run_announce_stage
from opi.stage_preview import run_preview_stage
from opi.stage_listing import run_listing_stage
from opi.notify import sanitize_text, verify_split_destinations

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("opi.notify_run")


def parse_args(args: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="OPI Stage Notification Dispatcher")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--preflight", action="store_true", help="Verify all three enrolled destinations without sending")
    target.add_argument(
        "--stage",
        type=str,
        choices=["announce", "preview", "listing"],
        help="Stage to execute: announce (09:00/20:00 IST), preview (11:45 IST), or listing (11:30/16:30 IST)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print notification text to console and test scoring without sending Telegram messages",
    )
    return parser.parse_args(args)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    stage = args.stage or "preflight"
    logger.info(f"Starting OPI Notify Stage: {stage} (dry_run={args.dry_run})")

    try:
        if args.preflight:
            verify_split_destinations()
            return 0
        if not args.dry_run and int(os.environ.get("GITHUB_RUN_ATTEMPT", "1")) > 1:
            raise ValueError("Live rerun blocked. Reconcile delivery and persisted claims before a fresh dispatch.")
        if not args.dry_run and os.environ.get("OPI_TELEGRAM_ROUTING") == "separate":
            verify_split_destinations(stage)
        elif not args.dry_run:
            if (os.environ.get("OPI_TELEGRAM_ROUTING") or "legacy") != "legacy":
                raise ValueError("Unknown Telegram routing mode")
            for setting in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
                if not os.environ.get(setting, "").strip():
                    raise ValueError(f"Missing {setting}")
        if stage == "announce":
            sent = run_announce_stage(dry_run=args.dry_run)
            logger.info(f"Stage announce finished. Alerts dispatched: {len(sent)}")
        elif stage == "preview":
            sent = run_preview_stage(dry_run=args.dry_run)
            logger.info(f"Stage preview finished. Alerts dispatched: {len(sent)}")
        elif stage == "listing":
            sent = run_listing_stage(dry_run=args.dry_run)
            logger.info(f"Stage listing finished. Alerts dispatched: {len(sent)}")
        else:
            logger.error(f"Unknown stage: {stage}")
            return 1

        return 0
    except Exception as exc:
        clean_exc = sanitize_text(str(exc))
        logger.error(f"Error during stage {stage}: {clean_exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
