#!/usr/bin/env python3
"""[LEGACY / DEPRECATED] model/evaluate_holdout.py

DEPRECATION NOTICE:
This script is a historical holdout evaluation entrypoint preserved for audit provenance.
The active production retraining and challenger evaluation pipeline is `opi/retrain.py`,
and prospective model comparison is governed by `opi/score.py` and `scripts/promote_forward_rows.py`.
Do not use this script for active model evaluation.

Historical documentation:
Evaluate the trained IPO model strictly on the out-of-sample holdout dataset.
Compares the model's predictions with the actual listing gains, issue prices, and GMP.
Outputs a detailed CSV report: data/holdout_comparison_report.csv
"""
import sys


def main(holdout_path="data/ipo_holdout_test.csv", model_path="model/ipo_model.joblib"):
    """Refuse deprecated unverified holdout evaluation entrypoint."""
    raise RuntimeError("deprecated, unverified joblib.load")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "data/ipo_holdout_test.csv")
