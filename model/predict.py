#!/usr/bin/env python3
"""[LEGACY / DEPRECATED] model/predict.py

DEPRECATION NOTICE:
This script is a historical CLI prediction entrypoint preserved for audit provenance.
The active production scoring pipeline is `opi/score.py` (and `scripts/score_ipo.py`),
orchestrated by `opi/run_daily.py`.
Do not use this script for active forward predictions.

Historical documentation:
Score a new IPO with calibrated probability, 80% conformal prediction interval, and regime routing.

Usage:
    python model/predict.py [new_ipo.csv]

Rules:
    - If GMP is observed: outputs expected return based on GMP, displays rule:
      "GMP observed: GMP is the primary signal, model is context"
    - If GMP is not available: outputs model estimate with regime-specific interval, displays rule:
      "no GMP: model estimate with the regime-specific interval"
"""
import sys


# Pre-registered regime conformal 80% interval half-width from out-of-sample residuals (Phase 7)
CONFORMAL_HALF_WIDTH_OBS_80 = 23.13
CONFORMAL_HALF_WIDTH_UNAVAIL_80 = 23.13  # Fallback when unavailable n < 40


def load_model(*args, **kwargs):
    """Refuse deprecated unverified model loading."""
    raise RuntimeError("deprecated, unverified joblib.load")


def predict_ipo(*args, **kwargs):
    """Refuse deprecated CLI prediction entrypoint."""
    raise RuntimeError("deprecated, unverified joblib.load")


def main(*args, **kwargs):
    """Refuse deprecated CLI prediction entrypoint."""
    raise RuntimeError("deprecated, unverified joblib.load")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "new_ipo.csv")
