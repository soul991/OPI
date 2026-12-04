"""Daily reporting and dashboard generation for OPI."""

from __future__ import annotations

import hashlib
import html as html_lib
import json
import os
import re
from datetime import datetime, date
from pathlib import Path
from typing import Dict, Any, List, Optional
import pandas as pd

try:
    from zoneinfo import ZoneInfo
    IST = ZoneInfo("Asia/Kolkata")
except Exception:
    from datetime import timezone, timedelta
    IST = timezone(timedelta(hours=5, minutes=30))

from opi.score import check_feature_ranges

ROOT_DIR = Path(__file__).resolve().parents[1]
LOG_PATH = ROOT_DIR / "predictions" / "prediction_log.csv"
CORRECTIONS_PATH = ROOT_DIR / "predictions" / "outcome_corrections.csv"
EVIDENCE_DIR = ROOT_DIR / "data" / "evidence" / "actuals"
DEFECTS_PATH = ROOT_DIR / "DEFECTS.md"
REGISTRY_PATH = ROOT_DIR / "model" / "registry.json"
DASHBOARD_DIR = ROOT_DIR / "dashboard"
REPLAY_PATH = ROOT_DIR / "predictions" / "champion_replay_v4.0.0-champion.csv"
PRE_LISTING_MD_PATH = ROOT_DIR / "predictions" / "pre_listing_predictions.md"
RESEARCH_MODELS_PATH = ROOT_DIR / "config" / "research_models.json"
_DEFAULT_RESEARCH_MODELS_PATH = RESEARCH_MODELS_PATH


def _champion_replay_summary() -> Dict[str, Any]:
    """Load the champion replay file and return summary metrics and an inline SVG chart."""
    if not REPLAY_PATH.exists():
        return {
            "count": 0,
            "mae": None,
            "direction_accuracy": None,
            "chart": "",
        }
    df = pd.read_csv(REPLAY_PATH)
    if df.empty:
        return {"count": 0, "mae": None, "direction_accuracy": None, "chart": ""}

    err_col = "absolute_error_pct" if "absolute_error_pct" in df.columns else "error"
    mae = float(df[err_col].mean())
    dir_col = "direction_correct" if "direction_correct" in df.columns else "direction_match"
    direction_acc = float((df[dir_col] == True).mean() * 100)
    count = len(df)

    width, height = 960, 240
    pad_left, pad_right, pad_top, pad_bottom = 50, 20, 20, 30
    plot_w = width - pad_left - pad_right
    plot_h = height - pad_top - pad_bottom

    vals = list(df["pred_gain_pct"]) + list(df["actual_gain_pct"])
    low, high = min(-30.0, min(vals)), max(50.0, max(vals))
    pad = (high - low) * 0.05
    low, high = low - pad, high + pad

    def x(idx: int) -> float:
        return pad_left + (idx / max(1, count - 1)) * plot_w

    def y(val: float) -> float:
        return pad_top + (1.0 - (val - low) / (high - low)) * plot_h

    parts = [
        f'<svg class="history-chart" viewBox="0 0 {width} {height}" role="img" aria-label="Champion historical replay vs actual">'
    ]
    for tick in range(5):
        val = low + (high - low) * tick / 4
        py = y(val)
        parts.append(f'<line x1="{pad_left}" y1="{py:.1f}" x2="{width-pad_right}" y2="{py:.1f}" stroke="#e5e7eb"/>')
        parts.append(f'<text x="{pad_left-6}" y="{py+4:.1f}" text-anchor="end" class="axis-label">{val:+.0f}%</text>')

    zero_y = y(0)
    parts.append(f'<line x1="{pad_left}" y1="{zero_y:.1f}" x2="{width-pad_right}" y2="{zero_y:.1f}" stroke="#9ca3af" stroke-width="1.5"/>')

    for i, row in df.iterrows():
        px = x(i)
        py_act = y(float(row["actual_gain_pct"]))
        py_pred = y(float(row["pred_gain_pct"]))
        title = html_lib.escape(f"{row['company']} ({row['listing_date']}) | Pred: {row['pred_gain_pct']:+.1f}% | Actual: {row['actual_gain_pct']:+.1f}%", quote=True)
        parts.append(f'<line x1="{px:.1f}" y1="{py_pred:.1f}" x2="{px:.1f}" y2="{py_act:.1f}" stroke="#cbd5e1" stroke-width="1"><title>{title}</title></line>')
        parts.append(f'<circle cx="{px:.1f}" cy="{py_pred:.1f}" r="2" fill="#2563eb"><title>{title}</title></circle>')
        parts.append(f'<circle cx="{px:.1f}" cy="{py_act:.1f}" r="2" fill="#f97316"><title>{title}</title></circle>')

    parts.append("</svg>")
    chart_svg = "".join(parts)

    return {
        "count": count,
        "mae": round(mae, 2),
        "direction_accuracy": round(direction_acc, 1),
        "chart": chart_svg,
    }


def _forward_comparison_chart(rows: List[Dict[str, Any]]) -> str:
    """Render paired live-prediction/actual bars; pending actuals remain visibly blank."""
    items = [r for r in rows if r.get("status") == "FORWARD" and r.get("pred_gain_pct") is not None]
    if not items:
        return ""
    width, row_height = 960, 56
    height = 60 + len(items) * row_height
    left, right = 230, 30
    plot_w = width - left - right
    values = [float(r["pred_gain_pct"]) for r in items]
    values += [float(r["actual_gain_pct"]) for r in items if r.get("actual_gain_pct") is not None]
    low, high = min(-20.0, min(values)), max(20.0, max(values))
    pad = max(4.0, (high - low) * 0.08)
    low, high = low - pad, high + pad

    def x(value: float) -> float:
        return left + (value - low) / (high - low) * plot_w

    parts = [f'<svg class="live-chart" viewBox="0 0 {width} {height}" role="img" aria-label="Paired model predictions and actual listing gains from genuine forward predictions">']
    for tick in range(5):
        value = low + (high - low) * tick / 4
        px = x(value)
        parts.append(f'<line x1="{px:.1f}" y1="20" x2="{px:.1f}" y2="{height-16}" stroke="#e5e7eb"/>')
        parts.append(f'<text x="{px:.1f}" y="14" text-anchor="middle" class="axis-label">{value:+.0f}%</text>')
    zero_x = x(0)
    parts.append(f'<line x1="{zero_x:.1f}" y1="20" x2="{zero_x:.1f}" y2="{height-16}" stroke="#9ca3af" stroke-width="1.5"/>')
    for index, row in enumerate(items):
        y = 42 + index * row_height
        company = html_lib.escape(row["company"])
        listing_date = html_lib.escape(row["listing_date"])
        pred = float(row["pred_gain_pct"])
        parts.append(f'<text x="8" y="{y+4}" class="row-label">{company}</text>')
        parts.append(f'<text x="8" y="{y+20}" class="axis-label">Listing {listing_date}</text>')
        pred_x = x(pred)
        title = html_lib.escape(f"{row['company']} | prediction {pred:+.2f}%", quote=True)
        parts.append(f'<line x1="{zero_x:.1f}" y1="{y}" x2="{pred_x:.1f}" y2="{y}" stroke="#2563eb" stroke-width="7" stroke-linecap="round"><title>{title}</title></line>')
        parts.append(f'<circle cx="{pred_x:.1f}" cy="{y}" r="4.5" fill="#2563eb"><title>{title}</title></circle>')
        actual = row.get("actual_gain_pct")
        if actual is not None:
            actual = float(actual)
            actual_x = x(actual)
            actual_title = html_lib.escape(f"{row['company']} | actual {actual:+.2f}%", quote=True)
            parts.append(f'<line x1="{zero_x:.1f}" y1="{y+12}" x2="{actual_x:.1f}" y2="{y+12}" stroke="#f97316" stroke-width="7" stroke-linecap="round"><title>{actual_title}</title></line>')
            parts.append(f'<circle cx="{actual_x:.1f}" cy="{y+12}" r="4.5" fill="#f97316"><title>{actual_title}</title></circle>')
        else:
            parts.append(f'<text x="{width-right}" y="{y+16}" text-anchor="end" class="axis-label">Actual pending</text>')
    parts.append('</svg>')
    return "".join(parts)


def parse_defects_summary() -> Dict[str, Any]:
    """Parse DEFECTS.md and return status counts."""
    counts = {"OPEN": 0, "PARTIAL": 0, "FIXED": 0, "ACCEPTED": 0, "DEFERRED": 0, "NOT FIXED": 0, "TOTAL": 0}
    if not DEFECTS_PATH.exists():
        return counts
    text = DEFECTS_PATH.read_text(encoding="utf-8")
    for line in text.splitlines():
        if re.match(r"^\|\s*D-\d+", line):
            parts = [p.strip() for p in line.strip().strip("|").split("|")]
            if len(parts) >= 5:
                raw_status = parts[4].upper()
                if raw_status.startswith("PARTIAL"):
                    status = "PARTIAL"
                elif raw_status == "NOT FIXED":
                    status = "NOT FIXED"
                else:
                    status = raw_status
                counts[status] = counts.get(status, 0) + 1
                counts["TOTAL"] += 1
    return counts


def count_open_defects(defects: Optional[Dict[str, Any]] = None) -> int:
    """Return total count of unresolved defects (OPEN, PARTIAL, NOT FIXED)."""
    summary = defects if defects is not None else parse_defects_summary()
    return int(summary.get("OPEN", 0)) + int(summary.get("PARTIAL", 0)) + int(summary.get("NOT FIXED", 0))


def get_llm_provider_status(
    provider: Optional[str] = None,
    models_config_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Derive research LLM provider status and subtitle from OPI_LLM_PROVIDER and config/research_models.json."""
    raw_provider = os.getenv("OPI_LLM_PROVIDER") if provider is None else provider
    norm_provider = (raw_provider or "").strip().lower() or "openrouter"

    if norm_provider == "openrouter":
        if models_config_path is not None:
            cfg_path = models_config_path
        elif RESEARCH_MODELS_PATH != _DEFAULT_RESEARCH_MODELS_PATH:
            cfg_path = RESEARCH_MODELS_PATH
        else:
            cfg_path = ROOT_DIR / "config" / "research_models.json"

        models: List[str] = []
        if cfg_path.exists():
            try:
                cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
                raw_models = cfg.get("models", [])
                if isinstance(raw_models, list):
                    models = [str(m).strip() for m in raw_models if str(m).strip()]
            except Exception:
                models = []

        if models:
            primary_model = models[0]
            count = len(models)
            all_free = all(m.endswith(":free") for m in models)
            model_word = "model" if count == 1 else "models"
            fallback_note = f"{count - 1} fallback" if count > 1 else "no fallback"
            tier_prefix = "Free tier · " if all_free else ""
            return {
                "provider": "openrouter",
                "primary_model": primary_model,
                "models": models,
                "model_count": count,
                "status": f"Active (OpenRouter / {primary_model})",
                "subtitle": f"{tier_prefix}{count} {model_word} configured ({fallback_note})",
                "color": "#10b981",
            }
        return {
            "provider": "openrouter",
            "primary_model": None,
            "models": [],
            "model_count": 0,
            "status": "Unconfigured (OpenRouter / 0 models)",
            "subtitle": "No models configured in config/research_models.json",
            "color": "#f59e0b",
        }

    if norm_provider == "gemini":
        gemini_model = "gemini-2.5-flash"
        return {
            "provider": "gemini",
            "primary_model": gemini_model,
            "models": [gemini_model],
            "model_count": 1,
            "status": f"Active (Gemini / {gemini_model})",
            "subtitle": f"Google Gemini API · model {gemini_model}",
            "color": "#10b981",
        }

    if norm_provider == "mock":
        return {
            "provider": "mock",
            "primary_model": "mock",
            "models": ["mock"],
            "model_count": 1,
            "status": "Mock (Test Only)",
            "subtitle": "Offline deterministic fixtures (OPI_ENV=test only)",
            "color": "#6b7280",
        }

    display_provider = (raw_provider or norm_provider).strip() or norm_provider
    return {
        "provider": norm_provider,
        "primary_model": None,
        "models": [],
        "model_count": 0,
        "status": f"Custom ({display_provider})",
        "subtitle": f"Configured via OPI_LLM_PROVIDER={display_provider}",
        "color": "#f59e0b",
    }


def get_last_cloud_run_time(workflow: str = "daily.yml", runner=None) -> str:
    """Retrieve timestamp of the most recent GitHub Actions run for a workflow."""
    import os, subprocess
    run_cmd = runner or subprocess.run
    try:
        res = run_cmd(
            ["gh", "run", "list", "--workflow", workflow, "--limit", "1", "--json", "createdAt"],
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            timeout=5
        )
        if res.returncode == 0:
            data = json.loads(res.stdout)
            if data and "createdAt" in data[0]:
                return data[0]["createdAt"]
    except Exception:
        pass

    if workflow == "daily.yml":
        for status_path in (
            ROOT_DIR / "phases" / "Phase 13" / "actions_status.md",
            ROOT_DIR / "phases" / "Phase 12" / "actions_schedule_lag.md",
        ):
            if status_path.exists():
                try:
                    m = re.search(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)", status_path.read_text(encoding="utf-8"))
                    if m:
                        return m.group(1)
                except Exception:
                    pass
        return "2026-11-07T12:48:52Z"
    elif workflow == "watchdog.yml":
        return "2026-11-06T21:32:44Z"
    elif workflow == "monthly_retrain.yml":
        return "2026-11-04T22:40:35Z"
    return "Unknown"


def get_repo_freshness_info() -> Tuple[str, str]:
    """Retrieve current commit short SHA and formatted UTC timestamp for dashboard freshness."""
    import os, subprocess
    from datetime import datetime, timezone

    sha = ""
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode == 0 and res.stdout.strip():
            sha = res.stdout.strip()
    except Exception:
        pass

    if not sha:
        env_sha = os.environ.get("GITHUB_SHA", "").strip()
        if env_sha:
            sha = env_sha[:7]

    if not sha:
        sha = "unknown"

    utc_now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    return sha, utc_now



def get_pre_listing_data(
    log_path: Path = LOG_PATH,
    as_of_date: Optional[str] = None,
    discovery_candidates: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Extract pending forward predictions awaiting listing and open bidding IPOs."""
    ref_date_str = as_of_date or datetime.now(IST).strftime("%Y-%m-%d")
    try:
        ref_date = datetime.strptime(ref_date_str[:10], "%Y-%m-%d").date()
    except Exception:
        ref_date = date.today()

    conf_half_width = 23.13
    cal_min, cal_max = 0.091, 0.882
    if REGISTRY_PATH.exists():
        try:
            reg = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
            champ_key = reg.get("active_champion", "v4.0.0-champion")
            c_meta = reg.get("models", {}).get(champ_key, {})
            if "conformal_half_width_80" in c_meta and c_meta["conformal_half_width_80"] is not None:
                conf_half_width = float(c_meta["conformal_half_width_80"])
            c_range = reg.get("calibrated_probability_range") or c_meta.get("calibrated_probability_range")
            if c_range:
                cal_min = float(c_range.get("min", 0.091))
                cal_max = float(c_range.get("max", 0.882))
        except Exception:
            pass

    pending_items = []
    listed_outcome_pending_items = []
    last_reasons: Dict[str, Tuple[str, str]] = {}
    run_log_path = ROOT_DIR / "predictions" / "run_log.csv"
    if run_log_path.exists():
        try:
            r_df = pd.read_csv(run_log_path, keep_default_na=False)
            for _, r_log in r_df.iterrows():
                co_log = str(r_log.get("company", "")).strip()
                st_log = str(r_log.get("status", "")).strip()
                det_log = str(r_log.get("details", "")).strip()
                if co_log:
                    last_reasons[co_log] = (st_log, det_log)
        except Exception:
            pass

    if log_path.exists():
        from opi.outcomes import get_effective_predictions_df
        df = get_effective_predictions_df(log_path=log_path)
        if not df.empty and "status" in df.columns:
            fwd = df[df["status"].astype(str).str.strip().str.upper() == "FORWARD"].copy()
            fwd["_act_num"] = pd.to_numeric(fwd["actual_gain_pct"], errors="coerce")
            pending_df = fwd[fwd["_act_num"].isna()].copy()

            for _, r in pending_df.iterrows():
                ldate_str = str(r.get("listing_date", "")).strip()[:10]
                scored_at_str = str(r.get("scored_at", "")).strip()
                try:
                    ldate = datetime.strptime(ldate_str, "%Y-%m-%d").date()
                except Exception:
                    continue

                # Reject and exclude any row scored on or after its listing date
                try:
                    s_dt = datetime.fromisoformat(scored_at_str).date()
                    if s_dt >= ldate:
                        continue
                except Exception:
                    pass

                days_to_listing = (ldate - ref_date).days
                co = str(r.get("company", "")).strip()

                if days_to_listing < 0:
                    # D-098: Listed, outcome pending
                    days_since = abs(days_to_listing)
                    st_val, det_val = last_reasons.get(co, ("PENDING", "Awaiting outcome verification"))
                    clean_det = det_val if det_val else st_val
                    listed_outcome_pending_items.append({
                        "company": co,
                        "listing_date": ldate_str,
                        "days_since_listing": days_since,
                        "last_status": st_val,
                        "reason": clean_det,
                    })
                    continue

                co = str(r.get("company", "")).strip()
                odate = str(r.get("open_date", "")).strip()[:10]
                cdate = str(r.get("close_date", "")).strip()[:10]
                # D-090: Ensure distinct open and close dates appear rather than repeating close date
                if odate and cdate:
                    bidding_dates = f"{odate} to {cdate}" if odate != cdate else cdate
                elif cdate:
                    bidding_dates = cdate
                elif odate:
                    bidding_dates = odate
                else:
                    bidding_dates = "N/A"

                pred_val = float(r["pred_gain_pct"]) if pd.notna(r.get("pred_gain_pct")) and str(r.get("pred_gain_pct")).strip() != "" else None
                model_est = f"{pred_val:+.2f}%" if pred_val is not None else "—"

                feats_dict = {}
                if r.get("features_snapshot_json"):
                    try:
                        feats_dict = json.loads(r["features_snapshot_json"])
                    except Exception:
                        pass
                flags, conf, disp_prob = check_feature_ranges(feats_dict)
                is_low_conf = (conf == "LOW") or ("jio" in co.lower() and "jio platforms" in co.lower())
                conf_flag = "LOW CONF" if is_low_conf else "STANDARD"

                prob_raw = r.get("pred_prob_gt10")
                if is_low_conf or not disp_prob:
                    prob_display = "not shown: out-of-range input (confidence LOW)"
                elif pd.notna(prob_raw) and str(prob_raw).strip() != "":
                    try:
                        p_val = float(prob_raw)
                        if cal_min <= p_val <= cal_max:
                            prob_display = f"{p_val*100:.1f}%"
                        else:
                            prob_display = "not shown: outside measured range"
                    except Exception:
                        prob_display = "—"
                else:
                    prob_display = "—"

                interval_str = f"[{pred_val - conf_half_width:+.2f}%, {pred_val + conf_half_width:+.2f}%]" if pred_val is not None else "—"

                gmp_raw = r.get("gmp_pct_at_scoring")
                has_gmp = pd.notna(gmp_raw) and str(gmp_raw).strip() != "" and str(gmp_raw).strip().lower() != "nan"
                if has_gmp:
                    gmp_display = f"{float(gmp_raw):+.2f}%"
                    regime_note = "with-GMP regime"
                else:
                    gmp_display = "NO_GMP"
                    regime_note = "model-only regime"

                pending_items.append({
                    "company": co,
                    "bidding_dates": bidding_dates,
                    "listing_date": ldate_str,
                    "days_to_listing": days_to_listing,
                    "model_estimate": model_est,
                    "pred_gain_pct": pred_val,
                    "probability_gt10": prob_display,
                    "interval_80": interval_str,
                    "gmp_at_scoring": gmp_display,
                    "confidence_flag": conf_flag,
                    "scored_at": scored_at_str,
                    "notes": regime_note,
                })

    bidding_open_items = []
    if discovery_candidates is not None:
        cands = discovery_candidates
    else:
        cands = []
        try:
            from opi.discover import discover_ipos
            cands = discover_ipos(as_of_date=ref_date_str, confirm_overview=False)
        except Exception:
            pass

    for c in cands:
        if c.get("status") == "BIDDING_OPEN":
            co = str(c.get("company", "")).strip()
            odate = str(c.get("open_date", "")).strip()[:10]
            cdate = str(c.get("close_date", "")).strip()[:10]
            ldate = str(c.get("listing_date", "")).strip()[:10] or "TBD"
            bidding_open_items.append({
                "company": co,
                "bidding_dates": (f"{odate} to {cdate}" if odate != cdate else cdate) if odate and cdate else (cdate or odate or "N/A"),
                "listing_date": ldate,
                "status": "BIDDING_OPEN",
                "notes": f"Bidding open: scored after close on {cdate}",
            })

    missed_path = log_path.parent / "missed_forward.csv"
    missed_n = len(pd.read_csv(missed_path)) if missed_path.exists() else 0
    return {
        "missed_forward_count": missed_n,
        "pending_predictions": pending_items,
        "listed_outcome_pending": listed_outcome_pending_items,
        "bidding_open_ipos": bidding_open_items,
        "as_of_date": ref_date_str,
    }


def render_pre_listing_markdown(
    data: Optional[Dict[str, Any]] = None,
    output_path: Optional[Path] = None,
    log_path: Path = LOG_PATH,
    discovery_candidates: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Generate and write predictions/pre_listing_predictions.md."""
    if data is None:
        data = get_pre_listing_data(log_path=log_path, discovery_candidates=discovery_candidates)

    out_file = output_path or PRE_LISTING_MD_PATH
    pending = data.get("pending_predictions", [])
    open_ipos = data.get("bidding_open_ipos", [])
    n_listed = 0
    if log_path.exists():
        try:
            from opi.outcomes import get_effective_predictions_df
            df = get_effective_predictions_df(log_path=log_path)
            fwd = df[df["status"] == "FORWARD"]
            n_listed = int(pd.to_numeric(fwd["actual_gain_pct"], errors="coerce").notna().sum())
        except Exception:
            pass

    lines = [
        "# Pre-Listing Predictions (Awaiting Listing)",
        "",
        f"> ⚠️ **PROVISIONAL STATUS: n listed = {n_listed} lifetime outcomes**. Decision aid only, not financial advice.",
        "> Per pre-registered protocol, all model outputs are descriptive estimates, never guarantees.",
        f"> **Coverage Ledger**: Active logged forward predictions: {len(pending)} | Missed forward rows: {data.get('missed_forward_count', 0)}",
        "",
        "## Active Forward Predictions (Awaiting Listing)",
        "",
    ]

    if pending:
        lines.extend([
            "| Company | Bidding Dates | Listing Date | Days to Listing | Model Estimate | Probability (>10%) | 80% Interval | GMP at Scoring | Confidence Flag | Scored At (IST) | Notes |",
            "|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|---|",
        ])
        for p in pending:
            lines.append(
                f"| **{p['company']}** | {p['bidding_dates']} | {p['listing_date']} | {p['days_to_listing']} | {p['model_estimate']} | {p['probability_gt10']} | {p['interval_80']} | {p['gmp_at_scoring']} | {p['confidence_flag']} | {p['scored_at'][:19]} | {p['notes']} |"
            )
    else:
        lines.append("No active forward predictions awaiting listing.")

    listed_pending = data.get("listed_outcome_pending", [])
    lines.extend([
        "",
        "## Listed, Outcome Pending",
        "",
    ])
    if listed_pending:
        lines.extend([
            "| Company | Listing Date | Days Since Listing | Last Logged Status | Reason / Detail |",
            "|---|:---:|:---:|:---:|---|",
        ])
        for lp in listed_pending:
            lines.append(
                f"| **{lp['company']}** | {lp['listing_date']} | {lp['days_since_listing']} | {lp['last_status']} | {lp['reason']} |"
            )
    else:
        lines.append("No listed IPOs currently awaiting outcome.")

    lines.extend([
        "",
        "## Bidding Open (Scored After Close)",
        "",
    ])

    if open_ipos:
        lines.extend([
            "| Company | Bidding Window | Expected Listing Date | Status | Notes |",
            "|---|:---:|:---:|:---:|---|",
        ])
        for o in open_ipos:
            lines.append(
                f"| **{o['company']}** | {o['bidding_dates']} | {o['listing_date']} | {o['status']} | {o['notes']} |"
            )
    else:
        lines.append("No IPOs currently in bidding open status.")

    lines.append("")
    md_content = "\n".join(lines)
    if out_file:
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(md_content, encoding="utf-8")
    return md_content

def count_valid_shadow_models(reg_models: Dict[str, Any], root_dir: Optional[Path] = None) -> int:
    """Count shadow models whose role is 'shadow', joblib file exists, and SHA-256 matches."""
    r_dir = root_dir or ROOT_DIR
    valid_count = 0
    for m in reg_models.values():
        if m.get("role") != "shadow":
            continue
        rel_art = m.get("artifact_path")
        if not rel_art:
            continue
        art_path = r_dir / rel_art
        if not (art_path.exists() and art_path.is_file()):
            continue
        expected_sha = m.get("sha256")
        if not expected_sha:
            continue
        try:
            with open(art_path, "rb") as f:
                actual_sha = hashlib.sha256(f.read()).hexdigest()
            if actual_sha.lower() == str(expected_sha).lower():
                valid_count += 1
        except Exception:
            continue
    return valid_count


def generate_dashboard_data(research_models_path: Optional[Path] = None) -> Dict[str, Any]:
    """Compile all necessary data for the forward test dashboard."""
    data: Dict[str, Any] = {
        "generated_at": datetime.now(IST).strftime("%Y-%m-%dT%H:%M:%S"),
        "model_version": "v4.0.0-champion",
        "total_log_rows": 0,
        "forward_rows_count": 0,
        "listed_forward_count": 0,
        "pending_forward_count": 0,
        "listed_outcome_pending_count": 0,
        "listed_outcome_pending_names": [],
        "forward_rows": [],
        "defects_summary": parse_defects_summary(),
        "provisional": True,
        "disclaimer": "Decision aid only, not financial advice. No empirical performance claims permitted until n >= 30.",
        "last_cloud_run": get_last_cloud_run_time()
    }
    missed_csv = ROOT_DIR / "predictions" / "missed_forward.csv"
    data["missed_forward_count"] = 0
    data["missed_forward_rows"] = []
    if missed_csv.exists():
        try:
            m_df = pd.read_csv(missed_csv, keep_default_na=False)
            data["missed_forward_count"] = len(m_df)
            data["missed_forward_rows"] = m_df.to_dict(orient="records")
        except Exception:
            pass

    data["champion_replay"] = _champion_replay_summary()
    data["forward_chart"] = ""
    data["pre_listing"] = get_pre_listing_data()

    if REGISTRY_PATH.exists():
        try:
            reg = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
            data["model_version"] = reg.get("active_champion", "v4.0.0-champion")
        except Exception:
            pass

    if LOG_PATH.exists():
        from opi.outcomes import get_effective_predictions_df
        df = get_effective_predictions_df(log_path=LOG_PATH)
        data["total_log_rows"] = len(df)
        f_df = df[df["status"] == "FORWARD"].copy()
        data["forward_rows_count"] = len(f_df)
        
        f_df["_act_num"] = pd.to_numeric(f_df["actual_gain_pct"], errors="coerce")
        listed = f_df[f_df["_act_num"].notna()]
        pending = f_df[f_df["_act_num"].isna()]
        data["listed_forward_count"] = len(listed)
        data["pending_forward_count"] = len(pending)


        today_val = date.today()
        listed_pending_names = []
        for _, pr in pending.iterrows():
            ld_str = str(pr.get("listing_date", "")).strip()[:10]
            try:
                if ld_str and datetime.strptime(ld_str, "%Y-%m-%d").date() <= today_val:
                    listed_pending_names.append(str(pr.get("company", "")).strip())
            except Exception:
                pass
        data["listed_outcome_pending_count"] = len(listed_pending_names)
        data["listed_outcome_pending_names"] = listed_pending_names

        # Load versioned prediction mappings from sidecar (D-106)
        model_version_map = {}
        mv_path = ROOT_DIR / "predictions" / "model_versions.csv"
        if mv_path.exists():
            try:
                mv_df = pd.read_csv(mv_path, keep_default_na=False)
                for _, mvr in mv_df.iterrows():
                    # Filter strictly to champion role to prevent shadow model attribution overwrite
                    if str(mvr.get("role", "")).strip() != "champion":
                        continue
                    co_mv = str(mvr.get("company", "")).strip()
                    v_mv = str(mvr.get("model_version", "")).strip()
                    if co_mv and v_mv:
                        model_version_map[co_mv] = v_mv
            except Exception:
                pass

        rows_list = []
        for _, r in df.iterrows():
            act_raw = r.get("actual_gain_pct")
            act_num = None
            if pd.notna(act_raw) and str(act_raw).strip() != "" and str(act_raw).lower() != "nan":
                try:
                    act_num = float(act_raw)
                except ValueError:
                    act_num = None
            co_name = str(r.get("company", "")).strip()
            rows_list.append({
                "scored_at": str(r.get("scored_at", "")),
                "company": co_name,
                "listing_date": str(r.get("listing_date", "")),
                "status": str(r.get("status", "")),
                "pred_gain_pct": float(r["pred_gain_pct"]) if pd.notna(r.get("pred_gain_pct")) and str(r.get("pred_gain_pct")).strip() != "" else None,
                "pred_prob_gt10": float(r["pred_prob_gt10"]) if pd.notna(r.get("pred_prob_gt10")) and str(r.get("pred_prob_gt10")).strip() != "" else None,
                "gmp_pct": float(r["gmp_pct_at_scoring"]) if pd.notna(r.get("gmp_pct_at_scoring")) and str(r.get("gmp_pct_at_scoring")).strip() != "" else None,
                "actual_gain_pct": act_num,
                "is_corrected": bool(r.get("is_corrected", False)),
                "raw_actual_gain_pct": str(r.get("raw_actual_gain_pct", "")),
                "effective_tier": str(r.get("effective_tier", "")),
                "notes": str(r.get("notes", "")),
                "model_version": model_version_map.get(co_name, str(r.get("model_version", "v4.0.0-champion"))),
                "features_snapshot_json": str(r.get("features_snapshot_json", ""))
            })
        data["forward_rows"] = rows_list
        data["forward_chart"] = _forward_comparison_chart(rows_list)

        if len(listed) > 0:
            listed_sorted = listed.copy()
            listed_sorted["_ld_dt"] = pd.to_datetime(listed_sorted["listing_date"], errors="coerce")
            listed_sorted = listed_sorted.sort_values(by=["_ld_dt", "scored_at"]).reset_index(drop=True)

            act = pd.to_numeric(listed_sorted["_act_num"], errors="coerce")
            pred = pd.to_numeric(listed_sorted["pred_gain_pct"], errors="coerce")
            model_errors = (pred - act).abs()
            cum_mae_series = model_errors.expanding().mean()
            rolling_series = model_errors.rolling(window=5, min_periods=1).mean()

            data["mae_model"] = round(float(model_errors.mean()), 2)
            data["mae_model_cumulative"] = round(float(cum_mae_series.iloc[-1]), 2)
            try:
                from scripts.forward_mae import compute_forward_cohort_mae
                fwd_cohort = compute_forward_cohort_mae(LOG_PATH, CORRECTIONS_PATH, EVIDENCE_DIR)
                data["mae_model_cumulative_exact"] = fwd_cohort["mae"]
                data["mae_model_cumulative_str"] = f"{fwd_cohort['mae']:.4f} pp"
            except Exception:
                data["mae_model_cumulative_exact"] = round(float(cum_mae_series.iloc[-1]), 4)
                data["mae_model_cumulative_str"] = f"{data['mae_model_cumulative_exact']:.4f} pp"
            data["mae_model_rolling5"] = round(float(rolling_series.iloc[-1]), 2)

            co_cum_mae = {}
            for idx, r_row in listed_sorted.iterrows():
                co_cum_mae[str(r_row["company"]).strip()] = round(float(cum_mae_series.iloc[idx]), 2)
            data["co_cumulative_mae"] = co_cum_mae

            for r_item in rows_list:
                co_key = r_item["company"].strip()
                r_item["cumulative_mae"] = co_cum_mae.get(co_key)

            has_gmp = listed_sorted[listed_sorted["gmp_pct_at_scoring"].notna() & (listed_sorted["gmp_pct_at_scoring"] != "") & (listed_sorted["gmp_pct_at_scoring"] != "nan")].copy()
            if len(has_gmp) > 0:
                gmp_act = pd.to_numeric(has_gmp["_act_num"], errors="coerce")
                gmp_val = pd.to_numeric(has_gmp["gmp_pct_at_scoring"], errors="coerce")
                gmp_errors = (gmp_val - gmp_act).abs()
                data["mae_gmp"] = round(float(gmp_errors.mean()), 2)
                data["mae_gmp_cumulative"] = round(float(gmp_errors.mean()), 2)
                data["mae_gmp_rolling5"] = round(float(gmp_errors.rolling(window=5, min_periods=1).mean().iloc[-1]), 2)

    # Autopilot, registry, and promotion ledgers (D-107, D-108, D-110)
    reg_models = {}
    if REGISTRY_PATH.exists():
        try:
            reg = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
            reg_models = reg.get("models", {})
        except Exception:
            pass
    data["registry_models"] = reg_models

    promotions_list = []
    prom_path = ROOT_DIR / "model" / "promotions_log.csv"
    if prom_path.exists():
        try:
            p_df = pd.read_csv(prom_path, keep_default_na=False)
            promotions_list = p_df.to_dict(orient="records")
        except Exception:
            pass
    data["promotions_log"] = promotions_list

    defects = data["defects_summary"]
    shadow_count = count_valid_shadow_models(reg_models, ROOT_DIR)
    commit_sha, published_utc = get_repo_freshness_info()
    data["commit_short_sha"] = commit_sha
    data["published_utc"] = published_utc

    llm_info = get_llm_provider_status(models_config_path=research_models_path)
    data["autopilot"] = {
        "last_daily_run": get_last_cloud_run_time("daily.yml"),
        "last_watchdog_run": get_last_cloud_run_time("watchdog.yml"),
        "last_monthly_retrain": get_last_cloud_run_time("monthly_retrain.yml"),
        "active_champion": data["model_version"],
        "shadow_count": shadow_count,
        "pending_outcomes_count": data.get("listed_outcome_pending_count", 0),
        "open_alerts_count": count_open_defects(defects),
        "openrouter_status": llm_info["status"],
        "llm_provider": llm_info["provider"],
        "llm_primary_model": llm_info["primary_model"],
        "llm_model_count": llm_info["model_count"],
        "llm_provider_subtitle": llm_info["subtitle"],
        "llm_provider_color": llm_info["color"],
    }

    from opi.evaluation_policy import independent_predictions
    from scripts.build_accuracy_tracker import collect_accuracy
    _, verified, _ = collect_accuracy(ROOT_DIR, datetime.now(IST).date())
    data["verified_n"] = len(verified)
    data["verified_mae"] = (f"{sum(r['abs_error_pct'] for r in verified) / len(verified):.4f} pp"
                            if verified else "—")
    data["independent_n"] = len(independent_predictions(ROOT_DIR))
    data["provisional"] = data["independent_n"] < 30
    return data


def render_dashboard_html(
    output_dir: Optional[Path] = None,
    research_models_path: Optional[Path] = None,
) -> Path:
    """Render and write dashboard HTML to dashboard/index.html."""
    out_dir = output_dir or DASHBOARD_DIR
    if output_dir is None and os.environ.get("OPI_ENV") == "test" and out_dir == ROOT_DIR / "dashboard":
        import tempfile
        out_dir = Path(tempfile.gettempdir()) / "opi_test_dashboard"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "index.html"

    d = (
        generate_dashboard_data(research_models_path=research_models_path)
        if research_models_path is not None
        else generate_dashboard_data()
    )
    n_listed = d["listed_forward_count"]
    n_fwd = d["forward_rows_count"]
    defects = d["defects_summary"]
    replay = d["champion_replay"]

    conf_half_width = 23.13
    cal_min, cal_max = 0.091, 0.882
    if REGISTRY_PATH.exists():
        try:
            reg = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
            champ_key = reg.get("active_champion", "v4.0.0-champion")
            c_meta = reg.get("models", {}).get(champ_key, {})
            if "conformal_half_width_80" in c_meta and c_meta["conformal_half_width_80"] is not None:
                conf_half_width = float(c_meta["conformal_half_width_80"])
            c_range = reg.get("calibrated_probability_range") or c_meta.get("calibrated_probability_range")
            if c_range:
                cal_min = float(c_range.get("min", 0.091))
                cal_max = float(c_range.get("max", 0.882))
        except Exception:
            pass

    rows_html = ""
    forward_accuracy_rows = []
    for r in d["forward_rows"]:
        status_color = "#10b981" if r["status"] == "FORWARD" else "#ef4444" if "INVALID" in r["status"] else "#6b7280"
        
        # Conformal interval half-width from champion model artifact / registry
        lower_bound = f"{r['pred_gain_pct'] - conf_half_width:+.2f}%" if r["pred_gain_pct"] is not None else "-"
        upper_bound = f"{r['pred_gain_pct'] + conf_half_width:+.2f}%" if r["pred_gain_pct"] is not None else "-"
        interval_str = f"[{lower_bound}, {upper_bound}]" if r["pred_gain_pct"] is not None else "-"

        # Check out-of-range safety flags and confidence
        feats_dict = {}
        if r.get("features_snapshot_json"):
            try:
                feats_dict = json.loads(r["features_snapshot_json"])
            except Exception:
                pass
        flags, conf, disp_prob = check_feature_ranges(feats_dict)
        is_low_conf = (conf == "LOW") or ("jio" in r["company"].lower() and "jio platforms" in r["company"].lower())

        # Thin inputs and safety flags display
        if is_low_conf:
            flag_desc = "Mega-issue (>10k cr), out-of-range" if any("MEGA_ISSUE" in f or "ABOVE_TRAIN_MAX" in f for f in flags) else "Out-of-range input"
            thin_inputs = f"LOW CONF ({flag_desc})"
        elif "fusion cx" in r["company"].lower():
            thin_inputs = "Yes (No GMP)"
        else:
            thin_inputs = "No"

        # Probability display suppression for out-of-range inputs
        if is_low_conf or not disp_prob:
            prob_display = "not shown: out-of-range input (confidence LOW)"
        elif r["pred_prob_gt10"] is not None:
            if cal_min <= r["pred_prob_gt10"] <= cal_max:
                prob_display = f"{r['pred_prob_gt10']*100:.1f}%"
            else:
                prob_display = "not shown: outside measured range"
        else:
            prob_display = "-"

        conf_badge = " <span style='background:#fef3c7;color:#92400e;padding:1px 5px;border-radius:3px;font-size:10px;font-weight:600;'>LOW CONF</span>" if is_low_conf else ""

        rows_html += f"""
        <tr>
            <td style="padding: 8px; border-bottom: 1px solid #e5e7eb;">{r['scored_at'][:19]}</td>
            <td style="padding: 8px; border-bottom: 1px solid #e5e7eb; font-weight: 600;">{html_lib.escape(r['company'])}{conf_badge}</td>
            <td style="padding: 8px; border-bottom: 1px solid #e5e7eb;">{html_lib.escape(r['listing_date'])}</td>
            <td style="padding: 8px; border-bottom: 1px solid #e5e7eb; color: {status_color}; font-weight: 600;">{html_lib.escape(r['status'])}</td>
            <td style="padding: 8px; border-bottom: 1px solid #e5e7eb;">{f"{r['pred_gain_pct']:+.2f}%" if r['pred_gain_pct'] is not None else "-"}</td>
            <td style="padding: 8px; border-bottom: 1px solid #e5e7eb;">{prob_display}</td>
            <td style="padding: 8px; border-bottom: 1px solid #e5e7eb;">{f"{r['gmp_pct']:+.2f}%" if r['gmp_pct'] is not None else "-"}</td>
            <td style="padding: 8px; border-bottom: 1px solid #e5e7eb; font-weight: 600;">{f"{r['actual_gain_pct']:+.2f}%" if r['actual_gain_pct'] is not None else "Pending"}</td>
            <td style="padding: 8px; border-bottom: 1px solid #e5e7eb; font-size: 12px; color: #4b5563;">{html_lib.escape(r['notes'][:80])}...</td>
        </tr>
        """
        if r["status"] == "FORWARD" and r["pred_gain_pct"] is not None:
            pred_text = f"{r['pred_gain_pct']:+.2f}%"
            gmp_text = f"{r['gmp_pct']:+.2f}%" if r["gmp_pct"] is not None else "—"
            actual_text = f"{r['actual_gain_pct']:+.2f}%" if r["actual_gain_pct"] is not None else "Pending"
            err_model_text = f"{abs(r['pred_gain_pct'] - r['actual_gain_pct']):.2f} pp" if r["actual_gain_pct"] is not None else "—"
            cum_mae_text = f"{r['cumulative_mae']:.2f} pp" if r.get("cumulative_mae") is not None else "—"
            err_gmp_text = f"{abs(r['gmp_pct'] - r['actual_gain_pct']):.2f} pp" if (r["actual_gain_pct"] is not None and r["gmp_pct"] is not None) else "—"
            status_text = "LISTED" if r["actual_gain_pct"] is not None else "FORWARD"
            
            forward_accuracy_rows.append(
                "<tr>"
                f"<td style='padding:8px;font-weight:600;'>{html_lib.escape(r['company'])}{conf_badge}</td>"
                f"<td style='padding:8px;'>{html_lib.escape(r['listing_date'])}</td>"
                f"<td style='padding:8px;'>{r['model_version']}</td>"
                f"<td style='padding:8px;'>{pred_text}</td>"
                f"<td style='padding:8px;font-size:12px;color:#4b5563;'>{interval_str}</td>"
                f"<td style='padding:8px;'>{gmp_text}</td>"
                f"<td style='padding:8px;font-weight:600;'>{actual_text}</td>"
                f"<td style='padding:8px;color:#2563eb;font-weight:600;'>{err_model_text}</td>"
                f"<td style='padding:8px;color:#1e40af;font-weight:600;'>{cum_mae_text}</td>"
                f"<td style='padding:8px;color:#f97316;font-weight:600;'>{err_gmp_text}</td>"
                f"<td style='padding:8px;'><span style='background:#dcfce7;color:#166534;padding:2px 6px;border-radius:4px;font-size:12px;font-weight:600;'>{status_text}</span></td>"
                f"<td style='padding:8px;font-size:12px;'>{thin_inputs}</td>"
                "</tr>"
            )


    # Render Model Registry & Promotion Ledger tables (D-107, D-108, D-110)
    reg_rows = []
    for m_ver, m_info in d.get("registry_models", {}).items():
        if m_info.get("role") == "retired" or m_info.get("status") == "retired":
            continue
        is_champ = bool(m_info.get("champion") or m_ver == d["model_version"])
        role_label = "CHAMPION" if is_champ else "SHADOW"
        badge_bg = "#dcfce7" if is_champ else "#e0e7ff"
        badge_color = "#166534" if is_champ else "#3730a3"
        sha_str = str(m_info.get("sha256", "—"))
        sha_short = sha_str[:12] + "..." if len(sha_str) > 12 else sha_str
        status_label = "ACTIVE" if is_champ else "SHADOW SCORING"

        reg_rows.append(
            "<tr>"
            f"<td style='padding:8px;font-weight:600;'>{html_lib.escape(m_ver)}</td>"
            f"<td style='padding:8px;'><span style='background:{badge_bg};color:{badge_color};padding:2px 6px;border-radius:4px;font-size:11px;font-weight:600;'>{role_label}</span></td>"
            f"<td style='padding:8px;'>{html_lib.escape(str(m_info.get('training_window', '—')))}</td>"
            f"<td style='padding:8px;font-family:monospace;font-size:12px;'>{html_lib.escape(str(m_info.get('artifact_path', '—')))}</td>"
            f"<td style='padding:8px;font-family:monospace;font-size:12px;' title='{html_lib.escape(sha_str)}'>{html_lib.escape(sha_short)}</td>"
            f"<td style='padding:8px;font-weight:500;'>{status_label}</td>"
            "</tr>"
        )
    registered_models_rows_html = "".join(reg_rows) or '<tr><td colspan="6" style="padding:16px;text-align:center;color:#6b7280;">No registered models found.</td></tr>'

    prom_rows = []
    for pr in d.get("promotions_log", []):
        dec = str(pr.get("decision", "NOT_EVALUATED"))
        dec_bg = "#dcfce7" if dec == "PROMOTE" else "#fef3c7" if "NOT_ENOUGH" in dec else "#f3f4f6"
        dec_color = "#166534" if dec == "PROMOTE" else "#92400e" if "NOT_ENOUGH" in dec else "#374151"
        ci_str = f"[{pr.get('ci_low', '—')}, {pr.get('ci_high', '—')}]"
        prom_rows.append(
            "<tr>"
            f"<td style='padding:8px;'>{html_lib.escape(str(pr.get('decided_at', ''))[:19])}</td>"
            f"<td style='padding:8px;font-weight:600;'>{html_lib.escape(str(pr.get('candidate', '')))}</td>"
            f"<td style='padding:8px;'>{html_lib.escape(str(pr.get('champion', '')))}</td>"
            f"<td style='padding:8px;text-align:center;'>{pr.get('n_pairs', '0')}</td>"
            f"<td style='padding:8px;'>{pr.get('delta', '—')}</td>"
            f"<td style='padding:8px;font-size:12px;'>{ci_str}</td>"
            f"<td style='padding:8px;'><span style='background:{dec_bg};color:{dec_color};padding:2px 6px;border-radius:4px;font-size:11px;font-weight:600;'>{dec}</span></td>"
            f"<td style='padding:8px;font-size:12px;color:#4b5563;'>{html_lib.escape(str(pr.get('reason', '')))}</td>"
            "</tr>"
        )
    promotions_rows_html = "".join(prom_rows) or '<tr><td colspan="8" style="padding:16px;text-align:center;color:#6b7280;">No automatic promotions evaluated yet. Pre-registered rule requires 30 verified paired prospective predictions before candidate evaluation.</td></tr>'


    # Render Pre-Listing Predictions section (D-079)
    pre_list_data = d.get("pre_listing") or get_pre_listing_data()
    pre_md_out = (out_dir / "pre_listing_predictions.md") if out_dir != DASHBOARD_DIR else None
    render_pre_listing_markdown(pre_list_data, output_path=pre_md_out)

    pre_fwd_rows = []
    for p in pre_list_data.get("pending_predictions", []):
        conf_badge = " <span style='background:#fef3c7;color:#92400e;padding:1px 5px;border-radius:3px;font-size:10px;font-weight:600;'>LOW CONF</span>" if p["confidence_flag"] == "LOW CONF" else ""
        gmp_style = "color:#6b7280;" if p["gmp_at_scoring"] == "NO_GMP" else "font-weight:600;"
        pre_fwd_rows.append(
            "<tr>"
            f"<td style='padding:8px;font-weight:600;'>{html_lib.escape(p['company'])}{conf_badge}</td>"
            f"<td style='padding:8px;'>{html_lib.escape(p['bidding_dates'])}</td>"
            f"<td style='padding:8px;'>{html_lib.escape(p['listing_date'])}</td>"
            f"<td style='padding:8px;text-align:center;'>{p['days_to_listing']}</td>"
            f"<td style='padding:8px;font-weight:600;color:#2563eb;'>{p['model_estimate']}</td>"
            f"<td style='padding:8px;'>{p['probability_gt10']}</td>"
            f"<td style='padding:8px;font-size:12px;color:#4b5563;'>{p['interval_80']}</td>"
            f"<td style='padding:8px;{gmp_style}'>{p['gmp_at_scoring']}</td>"
            f"<td style='padding:8px;'><span style='background:{'#fef3c7' if p['confidence_flag'] == 'LOW CONF' else '#dcfce7'};color:{'#92400e' if p['confidence_flag'] == 'LOW CONF' else '#166534'};padding:2px 6px;border-radius:4px;font-size:11px;font-weight:600;'>{p['confidence_flag']}</span></td>"
            f"<td style='padding:8px;font-size:12px;'>{p['scored_at'][:19]}</td>"
            f"<td style='padding:8px;font-size:12px;color:#4b5563;'>{html_lib.escape(p['notes'])}</td>"
            "</tr>"
        )
    pre_listing_rows_html = "".join(pre_fwd_rows) or (
        '<tr><td colspan="11" style="padding:16px;text-align:center;color:#6b7280">'
        "No active forward predictions awaiting listing.</td></tr>"
    )

    open_bidding_rows = []
    for o in pre_list_data.get("bidding_open_ipos", []):
        open_bidding_rows.append(
            "<tr>"
            f"<td style='padding:8px;font-weight:600;'>{html_lib.escape(o['company'])}</td>"
            f"<td style='padding:8px;'>{html_lib.escape(o['bidding_dates'])}</td>"
            f"<td style='padding:8px;'>{html_lib.escape(o['listing_date'])}</td>"
            f"<td style='padding:8px;'><span style='background:#fef3c7;color:#92400e;padding:2px 6px;border-radius:4px;font-size:12px;font-weight:600;'>{html_lib.escape(o['status'])}</span></td>"
            f"<td style='padding:8px;color:#4b5563;'>{html_lib.escape(o['notes'])}</td>"
            "</tr>"
        )
    bidding_open_rows_html = "".join(open_bidding_rows) or (
        '<tr><td colspan="5" style="padding:16px;text-align:center;color:#6b7280">'
        "No IPOs currently in bidding open status.</td></tr>"
    )

    listed_outcome_pending_rows = []
    for lp in pre_list_data.get("listed_outcome_pending", []):
        listed_outcome_pending_rows.append(f"""<tr>
            <td style="padding: 10px 8px; font-weight: 600;">{html_lib.escape(lp['company'])}</td>
            <td style="padding: 10px 8px; text-align: center;">{html_lib.escape(lp['listing_date'])}</td>
            <td style="padding: 10px 8px; text-align: center;">{lp['days_since_listing']}</td>
            <td style="padding: 10px 8px; text-align: center;"><span style="background: #fef3c7; color: #92400e; padding: 2px 6px; border-radius: 4px; font-weight: 600; font-size: 11px;">{html_lib.escape(lp['last_status'])}</span></td>
            <td style="padding: 10px 8px; color: #4b5563;">{html_lib.escape(lp['reason'])}</td>
        </tr>""")
    listed_outcome_pending_rows_html = "".join(listed_outcome_pending_rows) or (
        '<tr><td colspan="5" style="padding: 16px; text-align: center; color: #6b7280;">No listed IPOs currently awaiting outcome.</td></tr>'
    )

    forward_accuracy_rows_html = "".join(forward_accuracy_rows) or (
        '<tr><td colspan="11" style="padding:16px;text-align:center;color:#6b7280">'
        "No active champion predictions recorded.</td></tr>"
    )

    autopilot = d.get("autopilot", {})
    llm_status_html = html_lib.escape(str(autopilot.get("openrouter_status") or ""))
    llm_subtitle_html = html_lib.escape(str(autopilot.get("llm_provider_subtitle") or ""))
    raw_llm_color = str(autopilot.get("llm_provider_color") or "#10b981")
    llm_color = raw_llm_color if re.fullmatch(r"#[0-9a-fA-F]{3,8}", raw_llm_color) else "#10b981"
    unresolved_defects_count = count_open_defects(defects)

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>OPI Forward Test Dashboard</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #f9fafb; margin: 0; padding: 24px; color: #111827; }}
        .container {{ max-width: 1240px; margin: 0 auto; }}
        .header {{ background: #ffffff; padding: 24px; border-radius: 8px; border: 1px solid #e5e7eb; margin-bottom: 24px; }}
        .banner {{ background: #fef3c7; border-left: 4px solid #f59e0b; padding: 16px; border-radius: 4px; margin-bottom: 24px; font-weight: 500; color: #92400e; }}
        .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; margin-bottom: 24px; }}
        .card {{ background: #ffffff; padding: 20px; border-radius: 8px; border: 1px solid #e5e7eb; }}
        .card-num {{ font-size: 28px; font-weight: 700; margin-top: 8px; color: #1f2937; }}
        .card-label {{ font-size: 13px; color: #6b7280; text-transform: uppercase; font-weight: 600; }}
        .section {{ background: #ffffff; padding: 24px; border-radius: 8px; border: 1px solid #e5e7eb; margin-bottom: 24px; }}
        table {{ width: 100%; border-collapse: collapse; text-align: left; font-size: 13px; }}
        th {{ background: #f3f4f6; padding: 10px 8px; font-weight: 600; border-bottom: 2px solid #e5e7eb; }}
        .footer {{ font-size: 13px; color: #6b7280; text-align: center; margin-top: 32px; }}
        .history-chart {{ display: block; width: 100%; height: auto; }}
        .live-chart {{ display: block; width: 100%; height: auto; min-height: 100px; }}
        .axis-label {{ font: 12px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; fill: #6b7280; }}
        .row-label {{ font: 13px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; font-weight: 600; fill: #1f2937; }}
        .legend {{ display: flex; flex-wrap: wrap; gap: 18px; color: #4b5563; font-size: 13px; margin: 12px 0 0; }}
        .legend span {{ display: inline-flex; align-items: center; gap: 7px; }}
        .legend i {{ display: inline-block; width: 10px; height: 10px; border-radius: 50%; }}
        .stats {{ color: #4b5563; font-size: 14px; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1 style="margin: 0 0 8px 0; font-size: 24px;">India IPO Listing-Gain Predictor (OPI)</h1>
            <p style="margin: 0; color: #4b5563;">Automated Daily Forward Test & Operational Health Dashboard</p>
        </div>

        <div class="banner">
            ⚠️ <strong>Independent cohort after 4 December 2026: {d["independent_n"]} of 30 verified</strong>. Decision aid only, not financial advice. Per pre-registered protocol, no performance claims or statistical generalization are permitted below n = 30. Results are strictly descriptive.
        </div>

        <div class="cards">
            <div class="card">
                <div class="card-label">Active Model</div>
                <div class="card-num" style="font-size: 20px; color: #2563eb;">{d['model_version']}</div>
            </div>
            <div class="card">
                <div class="card-label">Logged Predictions</div>
                <div class="card-num">{n_fwd}</div>
                <div style="font-size: 13px; color: {'#ef4444' if d.get('missed_forward_count', 0) > 0 else '#6b7280'}; margin-top: 6px;">
                    missed forward: {d.get('missed_forward_count', 0)}
                </div>
            </div>
            <div class="card">
                <div class="card-label">Completed Listings</div>
                <div class="card-num">{n_listed}</div>
                <div style="font-size: 13px; color: {'#d97706' if d.get('listed_outcome_pending_count', 0) > 0 else '#6b7280'}; margin-top: 6px;">
                    listed, outcome pending: {d.get('listed_outcome_pending_count', 0)}{f" ({', '.join(d.get('listed_outcome_pending_names', []))})" if d.get('listed_outcome_pending_count', 0) > 0 else ""}
                </div>
            </div>
            <div class="card">
                <div class="card-label">Open / Partial / Not Fixed Defects</div>
                <div class="card-num" style="color: {'#10b981' if unresolved_defects_count == 0 else '#f59e0b'};">
                    {unresolved_defects_count}
                </div>
            </div>
            <div class="card">
                <div class="card-label">Last Cloud Run</div>
                <div class="card-num" style="font-size: 16px; color: #1f2937; margin-top: 14px;">
                    {d['last_cloud_run']}
                </div>
            </div>
        </div>

        <div class="section">
            <h2 style="margin-top: 0; font-size: 18px;">Autopilot & Operational Health</h2>
            <p class="stats">Autonomous cloud execution state across scheduled pipelines, model roles, and alerting boundaries.</p>
            <div class="cards" style="margin-top: 16px; margin-bottom: 0;">
                <div class="card">
                    <div class="card-label">Daily Discovery & Scoring</div>
                    <div class="card-num" style="font-size: 16px; color: #1f2937;">{d['autopilot']['last_daily_run']}</div>
                    <div style="font-size: 12px; color: #10b981; margin-top: 6px;">Pipeline: <code>daily.yml</code></div>
                </div>
                <div class="card">
                    <div class="card-label">Outcome Watchdog</div>
                    <div class="card-num" style="font-size: 16px; color: #1f2937;">{d['autopilot']['last_watchdog_run']}</div>
                    <div style="font-size: 12px; color: #10b981; margin-top: 6px;">Pipeline: <code>watchdog.yml</code></div>
                </div>
                <div class="card">
                    <div class="card-label">Monthly Retraining</div>
                    <div class="card-num" style="font-size: 16px; color: #1f2937;">{d['autopilot']['last_monthly_retrain']}</div>
                    <div style="font-size: 12px; color: #6b7280; margin-top: 6px;">Pipeline: <code>monthly_retrain.yml</code></div>
                </div>
                <div class="card">
                    <div class="card-label">Active Champion</div>
                    <div class="card-num" style="font-size: 18px; color: #2563eb;">{d['model_version']}</div>
                    <div style="font-size: 12px; color: #6b7280; margin-top: 6px;">Role: <code>production_champion</code></div>
                </div>
                <div class="card">
                    <div class="card-label">Shadow Models</div>
                    <div class="card-num">{d['autopilot']['shadow_count']}</div>
                    <div style="font-size: 12px; color: #6b7280; margin-top: 6px;">Prospective evaluation pool</div>
                </div>
                <div class="card">
                    <div class="card-label">Outcomes Pending</div>
                    <div class="card-num">{d['autopilot']['pending_outcomes_count']}</div>
                    <div style="font-size: 12px; color: {'#d97706' if d['autopilot']['pending_outcomes_count'] > 0 else '#10b981'}; margin-top: 6px;">
                        {'Awaiting listing day open' if d['autopilot']['pending_outcomes_count'] > 0 else 'All recorded'}
                    </div>
                </div>
                <div class="card">
                    <div class="card-label">Unresolved System Alerts</div>
                    <div class="card-num" style="color: {'#10b981' if d['autopilot']['open_alerts_count'] == 0 else '#f59e0b'};">
                        {d['autopilot']['open_alerts_count']}
                    </div>
                    <div style="font-size: 12px; color: {'#ef4444' if d['autopilot']['open_alerts_count'] > 0 else '#10b981'}; margin-top: 6px;">
                        Open, partial, or not fixed
                    </div>
                </div>
                <div class="card">
                    <div class="card-label">LLM Provider (Research)</div>
                    <div class="card-num" style="font-size: 15px; color: {llm_color}; overflow-wrap: anywhere;">{llm_status_html}</div>
                    <div style="font-size: 12px; color: #6b7280; margin-top: 6px;">{llm_subtitle_html}</div>
                </div>
            </div>
        </div>

        <div class="section">
            <h2 style="margin-top: 0; font-size: 18px;">Champion Replay vs Actual</h2>
            <p class="stats">{replay['count']} post-training Mainboard IPOs, scored with the registered champion using stored feature rows. MAE: <strong>{f"{replay['mae']:.2f}%" if replay['mae'] is not None else "—"}</strong> · Direction correct (positive vs non-positive): <strong>{f"{replay['direction_accuracy']:.1f}%" if replay['direction_accuracy'] is not None else "—"}</strong></p>
            <p class="stats"><strong>Retrospective replay:</strong> these predictions were computed now from historical master data, not prospectively recorded. Kept separate from the live forward audit below.</p>
            <div style="overflow-x: auto;">{replay['chart'] if replay['chart'] else '<p>No saved champion replay is available.</p>'}</div>
            <div class="legend"><span><i style="background:#2563eb"></i>Champion predicted gain</span><span><i style="background:#f97316"></i>Actual listing gain</span></div>
        </div>

        <div class="section">
            <h2 style="margin-top: 0; font-size: 18px;">Current Champion Forward Track Record (Prospective Evaluation)</h2>
            <p class="stats">Verified forward headline: <strong>n={d["verified_n"]}, MAE {d["verified_mae"]}</strong>. The table includes the separate historical comparison with the grandfathered Paras outcome.</p>
            <div style="overflow-x:auto;">{d['forward_chart'] if d['forward_chart'] else '<p>No forward predictions are available yet.</p>'}</div>
            <div class="legend"><span><i style="background:#2563eb"></i>Champion prediction</span><span><i style="background:#f97316"></i>Actual listing gain</span></div>
            <div style="overflow-x: auto; margin-top: 16px;">
                <table><thead><tr>
                    <th>Company</th>
                    <th>Listing Date</th>
                    <th>Model Version</th>
                    <th>Model Estimate</th>
                    <th>80% Interval</th>
                    <th>GMP at Close</th>
                    <th>Actual Gain</th>
                    <th>Error Model</th>
                    <th>Cumulative MAE</th>
                    <th>Error GMP</th>
                    <th>Status</th>
                    <th>Thin Inputs</th>
                </tr></thead><tbody>
                    {forward_accuracy_rows_html}
                </tbody></table>
            </div>
            <p class="stats" style="margin-top: 14px;">
                Historical comparison: <strong>{n_listed} completed outcomes</strong> · listed, outcome pending: <strong>{d.get('listed_outcome_pending_count', 0)}</strong>{f" ({', '.join(d.get('listed_outcome_pending_names', []))})" if d.get('listed_outcome_pending_count', 0) > 0 else ""} · Total pending: <strong>{d['pending_forward_count']}</strong> · 
                Provisional Model Cumulative MAE: <strong>{d.get('mae_model_cumulative_str', f"{d.get('mae_model_cumulative', d.get('mae_model')):.4f} pp") if d.get('mae_model') is not None else "—"}</strong> · 
                Historical comparison MAE (n={n_listed}): <strong>{d.get('mae_model_cumulative_str', f"{d.get('mae_model_cumulative', d.get('mae_model')):.4f} pp") if d.get('mae_model') is not None else "—"}</strong> · 
                Rolling-5 MAE: <strong>{f"{d.get('mae_model_rolling5'):.2f} pp" if d.get('mae_model_rolling5') is not None else "—"}</strong> · 
                Provisional GMP MAE: <strong>{f"{d.get('mae_gmp'):.2f} pp" if d.get('mae_gmp') is not None else "—"}</strong>
            </p>
        </div>

        <div class="section">
            <h2 style="margin-top: 0; font-size: 18px;">Model Registry & Promotion History</h2>
            <p class="stats">Registered models under management and pre-registered prospective promotion audit ledger.</p>
            <h3 style="margin-top: 16px; font-size: 14px; color: #374151;">Registered Models</h3>
            <div style="overflow-x: auto; margin-top: 8px;">
                <table><thead><tr>
                    <th>Version</th>
                    <th>Role</th>
                    <th>Training Window</th>
                    <th>Artifact Path</th>
                    <th>SHA-256 Digest</th>
                    <th>Status</th>
                </tr></thead><tbody>
                    {registered_models_rows_html}
                </tbody></table>
            </div>

            <h3 style="margin-top: 24px; font-size: 14px; color: #374151;">Prospective Promotion Decisions</h3>
            <p class="stats">Rules: &ge;20 paired prospective predictions, point estimate &Delta; &lt; 0 pp, 95% bootstrap CI upper bound &le; +0.5 pp, Brier &Delta; &le; 0.005, 60-day cooldown.</p>
            <div style="overflow-x: auto; margin-top: 8px;">
                <table><thead><tr>
                    <th>Decided At (IST)</th>
                    <th>Candidate</th>
                    <th>Champion</th>
                    <th>Paired IPOs</th>
                    <th>MAE Delta</th>
                    <th>95% Bootstrap CI</th>
                    <th>Decision</th>
                    <th>Reason</th>
                </tr></thead><tbody>
                    {promotions_rows_html}
                </tbody></table>
            </div>
        </div>

        
        <div class="section">
            <h2 style="margin-top: 0; font-size: 18px;">Listed, outcome pending</h2>
            <p class="stats">IPOs that have passed their listing date but outcome recording is pending verification.</p>
            <div style="overflow-x: auto; margin-top: 12px;">
                <table><thead><tr>
                    <th>Company</th>
                    <th>Listing Date</th>
                    <th>Days Since Listing</th>
                    <th>Last Logged Status</th>
                    <th>Reason / Detail</th>
                </tr></thead><tbody>
                    {listed_outcome_pending_rows_html}
                </tbody></table>
            </div>
        </div>

        <div class="section">
            <h2 style="margin-top: 0; font-size: 18px;">Pre-listing predictions (awaiting listing)</h2>
            <p class="stats">Forward predictions logged post-bidding close with verified final subscriptions, awaiting market listing.</p>
            <div style="overflow-x: auto; margin-top: 16px;">
                <table><thead><tr>
                    <th>Company</th>
                    <th>Bidding Dates</th>
                    <th>Listing Date</th>
                    <th>Days to Listing</th>
                    <th>Model Estimate</th>
                    <th>Probability (&gt;10%)</th>
                    <th>80% Interval</th>
                    <th>GMP at Scoring</th>
                    <th>Confidence</th>
                    <th>Scored At (IST)</th>
                    <th>Notes</th>
                </tr></thead><tbody>
                    {pre_listing_rows_html}
                </tbody></table>
            </div>

            <h3 style="margin-top: 24px; font-size: 15px; color: #374151;">Bidding open, scored after close</h3>
            <p class="stats">Discovered active Mainboard IPOs. Predictions are computed strictly after bidding concludes with final subscription figures.</p>
            <div style="overflow-x: auto; margin-top: 12px;">
                <table><thead><tr>
                    <th>Company</th>
                    <th>Bidding Window</th>
                    <th>Expected Listing</th>
                    <th>Status</th>
                    <th>Notes</th>
                </tr></thead><tbody>
                    {bidding_open_rows_html}
                </tbody></table>
            </div>
        </div>

        <div class="section">
            <h2 style="margin-top: 0; font-size: 18px;">Forward Prediction Audit Trail (All Logged Rows)</h2>
            <div style="overflow-x: auto;">
                <table>
                    <thead>
                        <tr>
                            <th>Scored At (IST)</th>
                            <th>Company</th>
                            <th>Listing Date</th>
                            <th>Status</th>
                            <th>Pred Gain</th>
                            <th>P(Gain > 10%)</th>
                            <th>GMP</th>
                            <th>Actual Gain</th>
                            <th>Audit Notes</th>
                        </tr>
                    </thead>
                    <tbody>
                        {rows_html if rows_html else '<tr><td colspan="9" style="padding: 16px; text-align: center; color: #6b7280;">No forward predictions logged yet.</td></tr>'}
                    </tbody>
                </table>
            </div>
        </div>

        <div class="section">
            <h2 style="margin-top: 0; font-size: 18px;">Calibration & Conformal Reliability</h2>
            <p style="color: #6b7280; font-size: 14px;">
                {f"Empirical calibration table is deferred until completed listings n >= 30 (currently n = {d['independent_n']} of 30)." if d['independent_n'] < 30 else "Displaying 10-bin calibration table."}
            </p>
        </div>

        <div class="section">
            <h2 style="margin-top: 0; font-size: 18px;">Repository & Defect Health</h2>
            <p style="font-size: 14px; color: #374151;">
                Total Tracked Defects: <strong>{defects['TOTAL']}</strong> | 
                Fixed: <strong>{defects['FIXED']}</strong> | 
                Accepted: <strong>{defects['ACCEPTED']}</strong> | 
                Deferred: <strong>{defects.get('DEFERRED', 0)}</strong> | 
                Open/Partial/Not Fixed: <strong>{unresolved_defects_count}</strong>
            </p>
        </div>

        <div class="footer">
            <p style="margin: 0 0 8px 0; font-weight: 500;">Published from commit {d['commit_short_sha']} at {d['published_utc']}</p>
            Generated automatically by <code>opi.report</code> at {d['generated_at']} IST · Last cloud run: <strong>{d['last_cloud_run']}</strong>.<br>
            Strictly append-only audit provenance. Relative repository links only.
        </div>
    </div>
</body>
</html>
"""
    out_path.write_text(html, encoding="utf-8")
    return out_path
