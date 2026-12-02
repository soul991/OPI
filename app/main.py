"""OPI Interactive Analysis Console - Streamlit Application.

Usage:
    streamlit run app/main.py
"""

import json
import logging
import sys
from pathlib import Path
from typing import Optional
import pandas as pd
import numpy as np
import streamlit as st

# Setup repository root on sys.path
ROOT_DIR = Path(__file__).resolve().parents[1]
logger = logging.getLogger(__name__)


def _load_registry_data() -> dict:
    """Load model/registry.json safely, logging errors server-side on failure."""
    reg_path = ROOT_DIR / "model" / "registry.json"
    if not reg_path.exists():
        return {}
    try:
        data = json.loads(reg_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        logger.exception("Failed to read model registry metadata")
        return {}


def get_calibrated_probability_range():
    """Return (min, max) calibrated probability bounds from registry with safe fallback."""
    data = _load_registry_data()
    champ = data.get("active_champion", "v4.0.0-champion")
    models = data.get("models", {})
    model_entry = models.get(champ, {}) if isinstance(models, dict) else {}
    r = data.get("calibrated_probability_range") or (
        model_entry.get("calibrated_probability_range") if isinstance(model_entry, dict) else None
    )
    if isinstance(r, dict):
        try:
            return float(r.get("min", 0.091)), float(r.get("max", 0.882))
        except (TypeError, ValueError):
            logger.exception("Invalid calibrated_probability_range in model registry")
    return 0.091, 0.882


def get_active_champion_display() -> str:
    """Read active_champion from model/registry.json with safe fallback when unavailable."""
    data = _load_registry_data()
    champ = data.get("active_champion")
    if not isinstance(champ, str) or not champ.strip():
        return "unavailable"
    champ = champ.strip()
    models = data.get("models", {})
    model_entry = models.get(champ, {}) if isinstance(models, dict) else {}
    calibration = model_entry.get("calibration") if isinstance(model_entry, dict) else None
    if calibration == "platt_logistic":
        return f"{champ} (Platt-calibrated)"
    if isinstance(calibration, str) and calibration.strip():
        return f"{champ} ({calibration.strip()})"
    return champ


if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from opi.discover import get_today_ist
from opi.net_guard import NetworkGuardError, SAFE_UI_NET_ERROR
from opi.schema import IPOCandidateSchema, FieldProposal
from opi.research_agent import execute_research_run
import opi.score as opi_score
from opi.stage_preview import (
    PREVIEW_DEFAULTS,
    PREVIEW_MACRO_FIELDS,
    PREVIEW_NON_DEFAULTABLE_FIELDS,
    PREVIEW_REQUIRED_FIELDS,
    _is_missing,
    prepare_preview_scoring_inputs,
)
from opi.validate import (
    determine_prediction_mode,
    validate_mainboard_eligibility,
    validate_candidate_for_forward_logging
)
from opi.log import append_prediction_log


def _resolve_app_market_as_of_date(close_date_val) -> str:
    """Resolve an A01-safe as_of_date (clamped <= today IST) for macro market lookup."""
    today_str = get_today_ist()
    today_dt = pd.to_datetime(today_str).normalize().date()
    if not _is_missing(close_date_val):
        parsed_close = pd.to_datetime(str(close_date_val).strip()[:10], errors="coerce")
        if pd.notna(parsed_close):
            close_dt = parsed_close.normalize().date()
            return min(close_dt, today_dt).isoformat()
    return today_str


def prepare_app_preview_inputs(
    candidate,
    *,
    allow_defaults: bool = False,
    enrich_macro: bool = True,
) -> dict:
    """Extract grounded candidate inputs & source states, enrich missing macro via A01-safe
    get_market_data, and validate through shared opi.stage_preview.prepare_preview_scoring_inputs.
    """
    source_states: dict[str, str] = {}
    if isinstance(candidate, IPOCandidateSchema):
        features = candidate.to_model_features()
        for fname in PREVIEW_REQUIRED_FIELDS:
            prop = getattr(candidate, fname, None)
            val = features.get(fname)
            if not _is_missing(val):
                if prop is not None and (prop.grounding_status == "VERIFIED_IN_SNAPSHOT" or prop.edited_by_user):
                    source_states[fname] = "snapshot"
                else:
                    source_states[fname] = "live"
    elif isinstance(candidate, dict):
        features = dict(candidate)
        for fname in PREVIEW_REQUIRED_FIELDS:
            if not _is_missing(features.get(fname)):
                source_states[fname] = "live"
    else:
        raise TypeError(f"Unsupported candidate type for preview validation: {type(candidate).__name__}")

    market_error: Optional[str] = None
    if enrich_macro and any(_is_missing(features.get(f)) for f in PREVIEW_MACRO_FIELDS):
        safe_as_of = _resolve_app_market_as_of_date(features.get("close_date"))
        try:
            from scripts.score_ipo import MarketDataUnavailable, get_market_data
            fetched_nifty, fetched_vix, fetched_recent = get_market_data(as_of_date=safe_as_of)
            fetched_map = {
                "nifty_30d_return": fetched_nifty,
                "india_vix": fetched_vix,
                "recent_ipo_avg_gain": fetched_recent,
            }
            for macro_field, macro_val in fetched_map.items():
                if _is_missing(features.get(macro_field)) and not _is_missing(macro_val):
                    features[macro_field] = macro_val
                    source_states[macro_field] = "live"
        except MarketDataUnavailable as mdu_err:
            market_error = f"MarketDataUnavailable: {mdu_err}"
            logger.warning("Market data unavailable in app Tab 1 (as_of=%s): %s", safe_as_of, mdu_err)
        except ValueError as val_err:
            market_error = f"ValueError: {val_err}"
            logger.warning("Recent IPO / market data ValueError in app Tab 1 (as_of=%s): %s", safe_as_of, val_err)
        except Exception:
            market_error = "Market data lookup error"
            logger.exception("Unexpected macro market enrichment error in app Tab 1 (as_of=%s)", safe_as_of)

    return prepare_preview_scoring_inputs(
        features,
        source_states=source_states,
        allow_defaults=allow_defaults,
        market_error=market_error,
    )

# Streamlit Page Setup
st.set_page_config(
    page_title="OPI - India IPO Listing-Gain Analysis Console",
    page_icon="📈",
    layout="wide"
)

# Mandatory Non-Advisory Header
st.caption("🔒 **OPI Research Console** | Strictly a Quantitative Research Framework | **Decision aid, not financial advice**")


@st.cache_data
def load_historical_master() -> pd.DataFrame:
    """Load historical master IPO dataset for nearest neighbors and distribution analysis."""
    master_path = ROOT_DIR / "data" / "ipo_master.csv"
    if master_path.exists():
        try:
            df = pd.read_csv(master_path, parse_dates=["listing_date"])
            return df.dropna(subset=["listing_gain_pct"]).copy()
        except Exception:
            logger.exception("Failed to load historical master dataset")
    return pd.DataFrame()


def _is_network_guard_error(exc: BaseException) -> bool:
    """Return True if exc or its cause chain indicates a NetworkGuardError / blocked source."""
    seen: set[int] = set()
    cur: Optional[BaseException] = exc
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        if isinstance(cur, NetworkGuardError) or SAFE_UI_NET_ERROR in str(cur).lower():
            return True
        cur = cur.__cause__ or cur.__context__
    return False


def find_nearest_5_neighbors(master_df: pd.DataFrame, target_feat: dict) -> pd.DataFrame:
    """Find 5 most similar historical mainboard IPOs based on size, demand, and sector."""
    if master_df.empty:
        return pd.DataFrame()
    
    df = master_df.copy()
    target_sector = target_feat.get("sector") or "Industrial & Manufacturing"
    target_size = float(target_feat.get("issue_size_cr") or 500.0)
    target_sub = float(target_feat.get("sub_total") or 10.0)

    # Normalize metrics for distance
    size_std = df["issue_size_cr"].std() or 1.0
    sub_std = df["sub_total"].std() or 1.0

    # Sector bonus: 0 if sector matches, 1 otherwise
    same_sector = (df["sector"] != target_sector).astype(float) * 1.5

    dist = np.sqrt(
        ((df["issue_size_cr"] - target_size) / size_std) ** 2 +
        ((df["sub_total"] - target_sub) / sub_std) ** 2 +
        same_sector ** 2
    )
    df["distance"] = dist
    top5 = df.sort_values("distance").head(5)
    cols = ["company", "listing_date", "sector", "issue_size_cr", "sub_total", "gmp_pct", "listing_gain_pct"]
    return top5[[c for c in cols if c in top5.columns]]


# Title & Chat-Style Input
st.title("📊 Indian Mainboard IPO Listing-Gain Analyzer")
st.markdown(
    "Query an upcoming or recent Indian Mainboard IPO to trigger the grounded research agent, "
    "audit snapshot evidence, review parameter inputs, and inspect conformal gain ranges."
)

col_input, col_btn = st.columns([4, 1])
with col_input:
    query = st.text_input(
        "Enter Company Name (e.g. 'HD Fire Protect Limited' or 'Hyundai Motor India'):",
        value=st.session_state.get("current_query", "HD Fire Protect Limited")
    )
with col_btn:
    st.write("")
    st.write("")
    analyze_btn = st.button("🚀 Analyze IPO", key="analyze_ipo_btn", use_container_width=True)

# Only execute research run when the user explicitly clicks "Analyze IPO" (D-159)
if analyze_btn:
    cleaned_query = (query or "").strip()
    if not cleaned_query:
        st.warning("Please enter an IPO company name before clicking Analyze IPO.")
        st.stop()
    with st.spinner("Initiating grounded research agent..."):
        # Progress steps
        pbar = st.progress(20, text="Searching verified prospectus filings and aggregator tables...")
        try:
            schema = execute_research_run(cleaned_query)
            pbar.progress(60, text="Fetching permitted sources and saving evidence snapshots...")
            pbar.progress(90, text="Running code-based numeric and quote grounding verification...")
            st.session_state["candidate_schema"] = schema
            st.session_state["current_query"] = cleaned_query
            st.session_state["analysis_seq"] = st.session_state.get("analysis_seq", 0) + 1
            pbar.progress(100, text="Research run complete.")
            pbar.empty()
        except Exception as exc:
            pbar.empty()
            st.session_state.pop("candidate_schema", None)
            logger.exception("Research run failed for query=%r", cleaned_query)
            if _is_network_guard_error(exc):
                st.error(f"Research request blocked: {SAFE_UI_NET_ERROR}.")
            else:
                st.error(
                    "Unable to complete IPO research due to a configuration or runtime error. "
                    "Check server logs and try again."
                )
            st.stop()

schema = st.session_state.get("candidate_schema")
if schema is None:
    st.info(
        "No IPO candidate loaded. Enter a company name above and click 'Analyze IPO' to start grounded research."
    )
    st.stop()
else:
    metrics = schema.grounding_metrics()

    # Tabs for Organized Interface
    tab_analysis, tab_evidence, tab_neighbors, tab_track_record = st.tabs([
        "📈 Predictive Analysis",
        "🔍 Evidence & Grounding Audit",
        "🏢 Similar Historical IPOs",
        "📜 Track Record & Governance"
    ])

    # ══════════════════════════════════════════════════════════════════════════════
    #  TAB 1: PREDICTIVE ANALYSIS
    # ══════════════════════════════════════════════════════════════════════════════
    with tab_analysis:
        st.subheader(f"Analysis: {schema.company}")
        top_result_banner = st.container()
        raw_features = schema.to_model_features()

        # Timing and Prediction Mode Check
        mode, mode_reasons = determine_prediction_mode(
            close_date_str=str(raw_features.get("close_date", "")),
            listing_date_str=str(raw_features.get("listing_date", "")),
            notes=str(raw_features.get("notes", ""))
        )

        if mode == "PREVIEW":
            st.warning(f"⚠️ **INTERACTIVE PREVIEW ONLY**: {mode_reasons[0]}")
        elif mode == "INVALID":
            st.error(f"❌ **INVALID FOR FORWARD SCORING**: {mode_reasons[0]}")
        else:
            st.success(f"✅ **FORWARD ELIGIBLE**: Bidding closed. Prediction is eligible for forward audit logging.")

        # Explicit opt-in checkbox (always starts unchecked per analysis run)
        analysis_seq = st.session_state.get("analysis_seq", 0)
        score_with_defaults = st.checkbox(
            "Score with defaults anyway",
            value=False,
            key=f"score_with_defaults_{analysis_seq}",
            help=(
                "Opt in to substitute legacy PREVIEW_DEFAULTS for missing defaultable inputs "
                "(produces a NON-ACTIONABLE ESTIMATE only; issue_price, lot_size, and sub_total "
                "have no safe default and still cannot be defaulted)."
            ),
        )

        prep = prepare_app_preview_inputs(schema, allow_defaults=score_with_defaults)

        scored = None
        if not prep["can_score"]:
            missing_bullets = "\n".join(
                f"- `{field}`: {prep['missing_reasons'].get(field, 'missing/empty/TBD')}"
                for field in prep["missing_fields"]
            )
            non_def_missing = [f for f in prep["missing_fields"] if f in PREVIEW_NON_DEFAULTABLE_FIELDS]
            non_def_note = ""
            if score_with_defaults and non_def_missing:
                non_def_note = (
                    f"\n\nNon-defaultable required fields (`{', '.join(non_def_missing)}`) have no safe default "
                    "in `PREVIEW_DEFAULTS` and cannot be scored even with defaults enabled."
                )
            with top_result_banner:
                st.error(
                    f"❌ **INCOMPLETE_INPUTS**: Model scoring disabled because required model inputs are missing:\n\n"
                    f"{missing_bullets}{non_def_note}"
                )
        else:
            features = prep["features"]
            if prep["used_defaults"]:
                fb_bullets = "\n".join(
                    f"- **{field}**: `{val}` (source: `{prep['input_source_states'].get(field, 'default')}`)"
                    for field, val in prep["fallback_fields"].items()
                )
                with top_result_banner:
                    st.warning(
                        "⚠️ **NON-ACTIONABLE ESTIMATE**: One or more missing inputs were filled from legacy "
                        "`PREVIEW_DEFAULTS` after explicit opt-in. Results are ungrounded and non-actionable."
                    )
                    st.markdown(f"**Substituted Fallback Inputs:**\n{fb_bullets}")
                    src_rows = [
                        {
                            "Required Field": fname,
                            "Resolved Value": str(features.get(fname)),
                            "Source State": prep["input_source_states"].get(fname, "missing"),
                            "Substituted": "Yes (default)" if fname in prep["fallback_fields"] else "No",
                        }
                        for fname in PREVIEW_REQUIRED_FIELDS
                    ]
                    st.dataframe(pd.DataFrame(src_rows), use_container_width=True)

            # Run Authoritative Scoring strictly on validated features (no silent NaNs)
            try:
                scored = opi_score.score_ipo(features)
            except Exception:
                logger.exception("Scoring failed for candidate %r", schema.company)
                st.error("Unable to score candidate due to an internal scoring error. Check server logs.")
                scored = None

        if scored:
            pt_est = scored["predicted_gain_pct"]
            gmp_val = scored["gmp_pct"]
            p_gt10 = scored["prob_gt10"]
            c_low, c_high = scored["conformal_interval_80"]
            rule = scored["rule_applied"]

            # 1. Headline Result Cards
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("Estimated Listing Gain", f"{pt_est:+.2f}%")
            with col2:
                st.metric("80% Conformal Interval", f"[{c_low:+.1f}%, {c_high:+.1f}%]")
            cal_min, cal_max = get_calibrated_probability_range()
            conf = scored.get("confidence", "NORMAL")
            disp_prob = scored.get("display_probability", True)
            flags = scored.get("input_flags", [])
            with col3:
                if conf == "LOW" or not disp_prob:
                    st.metric("P(Listing Gain > 10%)", "not shown: out-of-range input", help=f"Safety guard: probability suppressed due to out-of-range inputs ({', '.join(flags)})")
                elif cal_min <= p_gt10 <= cal_max:
                    st.metric("P(Listing Gain > 10%)", f"{p_gt10 * 100:.1f}%", help=f"Platt-calibrated probability (measured range: {cal_min*100:.1f}% - {cal_max*100:.1f}%)")
                else:
                    st.metric("P(Listing Gain > 10%)", "not shown: outside measured range", help=f"Value outside empirically calibrated range [{cal_min*100:.1f}%, {cal_max*100:.1f}%]")
            with col4:
                gmp_display = f"{gmp_val:+.2f}%" if gmp_val is not None else "Not Available"
                st.metric("Observed Final GMP", gmp_display)

            if flags:
                if conf == "LOW":
                    st.warning(f"⚠️ **Out-of-Range Safety Alert (Confidence: LOW)**: Input flags triggered: `{', '.join(flags)}`. Model probability is suppressed. Point estimate represents extreme extrapolation.")
                else:
                    st.info(f"ℹ️ **Input Diagnostics**: Flags: `{', '.join(flags)}`.")

            st.info(f"**Applied Decision Rule**: `{rule}` (Model Version: `{scored['model_version']}`)")

            # 2. Conformal Interval Visualizer
            st.write("#### 80% Conformal Prediction Range vs Signals")
            chart_df = pd.DataFrame({
                "Signal": ["80% Lower Bound", "Model Point Estimate", "Observed GMP" if gmp_val is not None else "Model Point Estimate", "80% Upper Bound"],
                "Gain (%)": [c_low, pt_est, gmp_val if gmp_val is not None else pt_est, c_high]
            }).set_index("Signal")
            st.bar_chart(chart_df)

            # 3. Historical Distribution Context
            master_df = load_historical_master()
            if not master_df.empty:
                st.write("#### Historical Mainboard Listing Gain Distribution")
                hist_values = master_df["listing_gain_pct"].clip(lower=-40, upper=150)
                hist, bin_edges = np.histogram(hist_values, bins=25)
                bin_labels = [f"{bin_edges[i]:.0f}%" for i in range(len(bin_edges)-1)]
                hist_chart_df = pd.DataFrame({"Listing Gain Frequency": hist}, index=bin_labels)
                st.bar_chart(hist_chart_df)
                st.caption(f"Historical sample size: {len(master_df)} mainboard issues (2010–2026).")

            # 4. Forward Prediction Logging Action
            st.write("---")
            st.write("#### Action: Record to Append-Only Prediction Log")
            
            can_log, log_issues = validate_candidate_for_forward_logging(features)
            if prep["used_defaults"]:
                can_log = False
                log_issues = ["NON-ACTIONABLE ESTIMATE uses default inputs and cannot be logged as FORWARD"] + list(log_issues)
            
            col_log_btn, col_log_info = st.columns([1, 3])
            with col_log_btn:
                log_btn = st.button("📝 Log This Prediction", disabled=(not can_log), use_container_width=True)
                
            with col_log_info:
                if not can_log:
                    st.caption(f"Logging disabled: {'; '.join(log_issues)}")
                else:
                    st.caption("Eligible for permanent append-only audit logging.")

            if log_btn and can_log:
                try:
                    rec = append_prediction_log(
                        company=schema.company,
                        open_date=str(features.get("open_date", "")),
                        close_date=str(features.get("close_date", "")),
                        listing_date=str(features.get("listing_date", "")),
                        features=features,
                        pred_gain_pct=pt_est,
                        pred_prob_gt10=p_gt10,
                        gmp_pct_at_scoring=gmp_val,
                        status="FORWARD",
                        notes=schema.notes or "Console user logged forward prediction",
                        model_version=scored["model_version"]
                    )
                    st.success(f"Successfully logged FORWARD row for {schema.company} at {rec['scored_at']}!")
                except Exception:
                    logger.exception("Failed to append prediction log for %r", schema.company)
                    st.error("Unable to record prediction to the forward log. Check server logs.")


    # ══════════════════════════════════════════════════════════════════════════════
    #  TAB 2: EVIDENCE & GROUNDING AUDIT
    # ══════════════════════════════════════════════════════════════════════════════
    with tab_evidence:
        st.subheader("Data Quality & Grounding Evidence Audit")
        st.write(
            f"**Grounding Rate**: `{metrics['grounding_rate_pct']}%` "
            f"({metrics['verified_fields']} of {metrics['populated_fields']} proposed fields confirmed in code-saved snapshots)."
        )

        rows = []
        for fname in [
            "issue_price", "issue_size_cr", "fresh_issue_pct", "ofs_pct", "lot_size",
            "sub_qib", "sub_nii", "sub_retail", "sub_total", "pe_ratio", "peer_median_pe",
            "debt_equity", "sector", "exchange", "gmp_pct", "open_date", "close_date", "listing_date"
        ]:
            prop: FieldProposal = getattr(schema, fname, FieldProposal())
            gv = prop.get_grounded_value()
            rv = prop.value
            label = f"{fname} (not used by model)" if fname in ("pe_ratio", "peer_median_pe", "debt_equity") else fname
            rows.append({
                "Feature": label,
                "Grounded Value": str(gv) if gv is not None else "None",
                "Raw Value": str(rv) if rv is not None else "None",
                "Grounding Status": prop.grounding_status,
                "Source URL": prop.source_url or "N/A",
                "Snapshot Path": prop.snapshot_path or "N/A",
                "Verbatim Quote": prop.verbatim_quote or "N/A"
            })
            
        audit_df = pd.DataFrame(rows)
        st.dataframe(audit_df, use_container_width=True)

        # JSON Download
        st.download_button(
            "⬇️ Download Research Evidence (JSON)",
            data=schema.model_dump_json(indent=2),
            file_name=f"{schema.company}_evidence_{schema.run_id}.json",
            mime="application/json"
        )


    # ══════════════════════════════════════════════════════════════════════════════
    #  TAB 3: NEAREST NEIGHBORS
    # ══════════════════════════════════════════════════════════════════════════════
    with tab_neighbors:
        st.subheader(f"Top 5 Similar Historical Mainboard IPOs")
        st.markdown("Comparables identified via normalized distance on issue size, subscription demand, and sector:")
        master_df = load_historical_master()
        if not master_df.empty:
            neighbors_df = find_nearest_5_neighbors(master_df, schema.to_model_features())
            st.dataframe(neighbors_df, use_container_width=True)
        else:
            st.info("Historical master data not available.")


    # ══════════════════════════════════════════════════════════════════════════════
    #  TAB 4: TRACK RECORD & GOVERNANCE
    # ══════════════════════════════════════════════════════════════════════════════
    with tab_track_record:
        st.subheader("Live Forward Track Record & Retraining Governance")
        log_path = ROOT_DIR / "predictions" / "prediction_log.csv"
        if log_path.exists():
            try:
                log_df = pd.read_csv(log_path)
            except Exception:
                logger.exception("Failed to load forward prediction log")
                st.error("Unable to load forward prediction log. Check server logs.")
                log_df = None
            if log_df is not None:
                forward_df = log_df[log_df["status"] == "FORWARD"]
                listed_forward = forward_df.dropna(subset=["actual_gain_pct"])
                
                # Provisional Banner
                if len(listed_forward) < 30:
                    st.warning(
                        f"⚠️ **PROVISIONAL EVALUATION BANNER**: Currently {len(listed_forward)} listed issues with recorded outcomes. "
                        "Conformal and empirical calibration guarantees require n >= 30 completed forward issues. "
                        "All performance numbers are provisional."
                    )

                col_t1, col_t2, col_t3 = st.columns(3)
                with col_t1:
                    st.metric("Total Forward Predictions Logged", len(forward_df))
                with col_t2:
                    st.metric("Completed Listings (with Actuals)", len(listed_forward))
                with col_t3:
                    st.metric("Active Champion Model", get_active_champion_display())

                st.write("#### Full Prediction Audit Ledger")
                st.dataframe(
                    log_df[["scored_at", "company", "listing_date", "pred_gain_pct", "pred_prob_gt10", "gmp_pct_at_scoring", "actual_gain_pct", "status"]],
                    use_container_width=True
                )
        else:
            st.info("No forward prediction log found.")

        st.write("---")
        st.caption(
            "Governance Policy: Automatic model promotion is strictly disabled. "
            "Scheduled CI is read-only (audit and shadow evaluation only); model promotion runs only via manual "
            "`workflow_dispatch` approval in the `model-promotion` Environment, opening a PR for review "
            "with paired bootstrap 95% non-inferiority verification."
        )
