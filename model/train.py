#!/usr/bin/env python3
"""Legacy features and calibrator retained for registered artifact compatibility."""

import numpy as np
import pandas as pd

ALL_NUM = [
    "issue_price", "issue_size_cr", "fresh_issue_pct", "ofs_pct", "lot_size",
    "sub_qib", "sub_nii", "sub_retail", "sub_total", "pe_ratio", "peer_median_pe",
    "roe", "roce", "debt_equity", "revenue_growth_pct", "pat_margin_pct",
    "gmp_pct", "nifty_30d_return", "india_vix", "recent_ipo_avg_gain"
]
CAT = ["sector", "exchange"]

# Active numerical features with sufficient non-null variance
NUM = [c for c in ALL_NUM if c not in ["roe", "roce", "revenue_growth_pct", "pat_margin_pct"]]
FEATURES = NUM + CAT

def prep(df, cat_levels=None):
    """Transform raw dataframe into model feature matrix."""
    X = pd.DataFrame(index=df.index)
    for c in NUM:
        X[c] = pd.to_numeric(df[c], errors="coerce") if c in df else np.nan
        
    levels = cat_levels or {c: sorted(df[c].dropna().astype(str).unique()) for c in CAT}
    for c in CAT:
        if c in df:
            X[c] = pd.Categorical(df[c].astype(str), categories=levels[c]).codes
        else:
            X[c] = -1
            
    # Engineered domain features
    X["pe_vs_peer"] = X["pe_ratio"] / X["peer_median_pe"].replace(0, np.nan)
    X["sub_retail_vs_qib"] = X["sub_retail"] / X["sub_qib"].replace(0, np.nan)
    X["sub_hni_vs_retail"] = X["sub_nii"] / X["sub_retail"].replace(0, np.nan)
    X["log_issue_size"] = np.log1p(X["issue_size_cr"].clip(lower=0))
    X["is_high_vix"] = (X["india_vix"] > 18.0).astype(float)
    X["gmp_vs_recent_avg"] = X["gmp_pct"] - X["recent_ipo_avg_gain"]
    
    # Enhanced log-demand and non-linear interactions
    X["log_sub_total"] = np.log1p(X["sub_total"].clip(lower=0))
    X["log_sub_qib"] = np.log1p(X["sub_qib"].clip(lower=0))
    X["log_sub_nii"] = np.log1p(X["sub_nii"].clip(lower=0))
    X["log_sub_retail"] = np.log1p(X["sub_retail"].clip(lower=0))
    X["qib_demand_share"] = X["sub_qib"] / (X["sub_total"].replace(0, np.nan))
    X["gmp_x_sub"] = X["gmp_pct"] * np.log1p(X["sub_total"].clip(lower=0))
    return X, levels

class PlattCalibrator:
    """Wraps a base classifier + Platt sigmoid (LogisticRegression) for calibrated probabilities."""
    def __init__(self, base_clf, platt_model):
        self.base_clf = base_clf
        self.platt = platt_model
        if hasattr(base_clf, "classes_"):
            self.classes_ = base_clf.classes_
        else:
            self.classes_ = np.array([0, 1])

    def predict_proba(self, X):
        raw_p = self.base_clf.predict_proba(X)[:, 1]
        raw_p_clipped = np.clip(raw_p, 1e-8, 1 - 1e-8)
        logits = np.log(raw_p_clipped / (1 - raw_p_clipped))
        cal_p = self.platt.predict_proba(logits.reshape(-1, 1))[:, 1]
        return np.column_stack([1 - cal_p, cal_p])

    def predict(self, X):
        return (self.predict_proba(X)[:, 1] > 0.5).astype(int)

def main(path="data/ipo_master.csv"):
    raise SystemExit("Legacy training is disabled to protect the frozen holdout.")


if __name__ == "__main__":
    main()
