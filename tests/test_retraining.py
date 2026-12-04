"""Tests for Phase 8 Workstream D: Retraining governance & script delegation, and Phase 20 Autopilot Retraining (D-107)."""

from datetime import date
import json
from pathlib import Path
import subprocess
import sys
import pytest

from opi.retrain import train_monthly_shadow_model, get_next_minor_version

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "model" / "registry.json"
MASTER_DATA = ROOT / "data" / "ipo_master.csv"


def test_retrain_challenger_preserves_champion():
    """Verify that retrain_challenger.py runs cleanly and NEVER alters champion artifacts."""
    script_path = ROOT / "scripts" / "retrain_challenger.py"
    assert script_path.exists(), "scripts/retrain_challenger.py must exist"
    assert REGISTRY_PATH.exists(), "model/registry.json must exist"

    reg_before = REGISTRY_PATH.read_text(encoding="utf-8")

    # Run challenger comparison in fast mode (--no-rolling) for test suite
    res = subprocess.run(
        [sys.executable, str(script_path), "--data", str(MASTER_DATA), "--no-rolling"],
        capture_output=True,
        text=True,
        cwd=ROOT
    )
    assert res.returncode == 0, f"retrain_challenger.py failed with code {res.returncode}:\n{res.stderr}"
    from opi.evaluation_policy import COHORT_SIZE, independent_predictions
    n = len(independent_predictions())
    if n < COHORT_SIZE:
        assert f"Independent cohort: {n}/{COHORT_SIZE} verified" in res.stdout
    else:
        assert "Governance Policy Checklist" in res.stdout

    reg_after = REGISTRY_PATH.read_text(encoding="utf-8")
    assert reg_before == reg_after, "retrain_challenger.py illegally modified model/registry.json!"


def _build_synthetic_challenger_fixture(tmp_path: Path) -> dict:
    """Create isolated synthetic master, holdout, and registry fixtures in tmp_path."""
    import pandas as pd

    sectors = [
        "IT & Technology",
        "Industrial & Manufacturing",
        "Healthcare & Pharma",
        "Financial Services",
        "Consumer & Retail",
    ]
    exchanges = ["BOTH", "NSE", "BSE"]

    def _row(idx: int, company: str, listing_date_str: str, gain_override: float | None = None) -> dict:
        ld_ts = pd.Timestamp(listing_date_str)
        issue_price = 100.0 + (idx % 10) * 45.0
        sub_qib = round(1.5 + (idx % 11) * 7.5, 2)
        sub_nii = round(1.2 + (idx % 9) * 5.0, 2)
        sub_retail = round(0.9 + (idx % 8) * 2.5, 2)
        sub_total = round(0.5 * sub_qib + 0.15 * sub_nii + 0.35 * sub_retail, 2)
        gmp_pct = round(-8.0 + (idx % 14) * 4.5, 2)
        gain = (
            gain_override
            if gain_override is not None
            else round(0.75 * gmp_pct + 0.15 * sub_total + ((idx % 7) - 3) * 4.5, 2)
        )
        return {
            "company": company,
            "sector": sectors[idx % len(sectors)],
            "exchange": exchanges[idx % len(exchanges)],
            "open_date": (ld_ts - pd.Timedelta(days=6)).strftime("%Y-%m-%d"),
            "close_date": (ld_ts - pd.Timedelta(days=4)).strftime("%Y-%m-%d"),
            "listing_date": ld_ts.strftime("%Y-%m-%d"),
            "issue_price": issue_price,
            "issue_size_cr": 200.0 + (idx % 14) * 150.0,
            "fresh_issue_pct": 60.0 if idx % 2 == 0 else 100.0,
            "ofs_pct": 40.0 if idx % 2 == 0 else 0.0,
            "lot_size": 25 + (idx % 5) * 15,
            "sub_qib": sub_qib,
            "sub_nii": sub_nii,
            "sub_retail": sub_retail,
            "sub_total": sub_total,
            "pe_ratio": round(15.0 + (idx % 10) * 4.0, 2),
            "peer_median_pe": round(18.0 + (idx % 8) * 3.5, 2),
            "roe": round(12.0 + (idx % 6) * 2.5, 2),
            "roce": round(14.0 + (idx % 6) * 2.5, 2),
            "debt_equity": round(0.1 + (idx % 5) * 0.25, 2),
            "revenue_growth_pct": round(10.0 + (idx % 7) * 5.0, 2),
            "pat_margin_pct": round(6.0 + (idx % 5) * 3.0, 2),
            "gmp_pct": gmp_pct,
            "nifty_30d_return": round(-2.0 + (idx % 9) * 0.8, 2),
            "india_vix": round(12.0 + (idx % 6) * 1.4, 2),
            "recent_ipo_avg_gain": round(8.0 + (idx % 8) * 2.0, 2),
            "listing_price": round(issue_price * (1.0 + gain / 100.0), 2),
            "listing_gain_pct": gain,
            "label_good": int(gain > 10.0),
            "source_urls": "https://example.com/synthetic-ipo",
            "notes": "synthetic test row",
            "year": int(ld_ts.year),
            "gmp_status": "OBSERVED",
        }

    rows = []
    holdout_rows = []
    idx = 0
    train_start = pd.Timestamp("2023-06-01")
    for k in range(70):
        d = (train_start + pd.Timedelta(days=k * 10)).strftime("%Y-%m-%d")
        if k == 69:
            d = "2025-05-28"
        rows.append(_row(idx, f"TrainCo {k:02d} Limited", d))
        idx += 1

    post_dates = pd.date_range("2025-06-05", periods=37, freq="10D").strftime("%Y-%m-%d").tolist()
    for k, d in enumerate(post_dates):
        rows.append(_row(idx, f"PostCo {k:02d} Limited", d))
        idx += 1

    holdout_dates = pd.date_range("2025-06-10", periods=15, freq="21D").strftime("%Y-%m-%d").tolist()
    for k, d in enumerate(holdout_dates):
        m_row = _row(idx, f"HoldoutCo {k:02d} Limited", d, gain_override=999.0)
        rows.append(m_row)
        holdout_rows.append(m_row)
        idx += 1

    master_path = tmp_path / "synthetic_ipo_master.csv"
    holdout_path = tmp_path / "synthetic_ipo_holdout_test.csv"
    pd.DataFrame(rows).to_csv(master_path, index=False)
    pd.DataFrame(holdout_rows).drop(columns=["year", "gmp_status"]).to_csv(holdout_path, index=False)

    reg = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    champ = reg["active_champion"]
    reg["models"][champ]["training_window"] = "2010-01-04 to 2025-05-28"
    reg["models"][champ]["conformal_half_width_80"] = 23.13
    reg_path = tmp_path / "registry.json"
    reg_path.write_text(json.dumps(reg, indent=2), encoding="utf-8")

    return {
        "master_path": master_path,
        "holdout_path": holdout_path,
        "registry_path": reg_path,
        "n_eval": len(post_dates),
        "n_holdout": len(holdout_rows),
    }


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_retrain_challenger_returns_governance_metrics(tmp_path: Path):
    """Verify that run_challenger_comparison returns all leak-free policy checklist metrics."""
    from scripts.retrain_challenger import run_challenger_comparison

    fx = _build_synthetic_challenger_fixture(tmp_path)
    res = run_challenger_comparison(
        fx["master_path"],
        rolling=False,
        holdout_path=fx["holdout_path"],
        registry_path=fx["registry_path"],
    )
    required_keys = [
        "mae_champ", "mae_challenger", "point_diff", "ci_95",
        "ece_champ", "ece_challenger", "brier_champ", "brier_challenger",
        "auc_champ", "auc_challenger", "champ_cov", "chall_cov",
        "eligible_for_review", "n_eval", "champ_half_width", "chall_half_width",
        "holdout_excluded_count", "champ_train_end", "chall_train_end", "status",
    ]
    for k in required_keys:
        assert k in res, f"Missing key '{k}' in challenger evaluation output dictionary"
        assert res[k] is not None, f"Key '{k}' in challenger output must not be None"
    assert res["holdout_excluded_count"] == fx["n_holdout"] == 15
    assert res["n_eval"] == fx["n_eval"] == 37
    assert res["champ_train_end"] == "2025-05-28"
    assert isinstance(res["chall_half_width"], float)
    assert res["chall_half_width"] != res["champ_half_width"]


def test_refactored_scripts_run_cleanly():
    """Verify that scripts/log_prediction.py, update_actuals.py, and forward_report.py execute cleanly."""
    scripts = [
        "scripts/log_prediction.py",
        "scripts/update_actuals.py",
        "scripts/forward_report.py",
    ]
    for rel_path in scripts:
        p = ROOT / rel_path
        assert p.exists(), f"{rel_path} must exist"
        res = subprocess.run(
            [sys.executable, str(p), "--help"],
            capture_output=True,
            text=True,
            cwd=ROOT
        )
        assert res.returncode == 0, f"{rel_path} --help failed:\n{res.stderr}"
        assert "usage:" in res.stdout.lower()


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_retrain_challenger_generates_markdown_report(tmp_path):
    """D-083 / D-140: Verify retrain_challenger.py writes leak-free comparison markdown report."""
    from scripts.retrain_challenger import run_challenger_comparison
    fx = _build_synthetic_challenger_fixture(tmp_path)
    report_file = tmp_path / "challenger_report.md"

    run_challenger_comparison(
        fx["master_path"],
        rolling=False,
        report_path=report_file,
        holdout_path=fx["holdout_path"],
        registry_path=fx["registry_path"],
    )
    assert report_file.exists(), "Markdown comparison report must be generated"
    content = report_file.read_text(encoding="utf-8")
    assert "# Monthly Challenger Model Evaluation Report" in content
    assert "Point MAE" in content
    assert "Governance Decision" in content
    assert "Champion Artifact" in content
    assert f"n={fx['n_eval']}" in content
    assert "Holdout Rows Excluded" in content
    assert f"`{fx['n_holdout']}`" in content
    assert "Challenger 80% Conformal Half-Width" in content


def _split_workflow_jobs(content: str) -> tuple[str, str]:
    """Extract monthly-shadow-audit and model-promotion job blocks from monthly_retrain.yml."""
    audit_marker = "\n  monthly-shadow-audit:\n"
    promo_marker = "\n  model-promotion:\n"
    assert audit_marker in content, "monthly_retrain.yml must define job 'monthly-shadow-audit'"
    assert promo_marker in content, "monthly_retrain.yml must define job 'model-promotion'"
    audit_idx = content.index(audit_marker)
    promo_idx = content.index(promo_marker)
    assert audit_idx < promo_idx, "monthly-shadow-audit must appear before model-promotion"
    return content[audit_idx:promo_idx], content[promo_idx:]


def test_monthly_retrain_workflow_opens_pr():
    """D-083 / D-156: Scheduled audit is strictly read-only; promotion runs only via workflow_dispatch + model-promotion env PR."""
    wf_path = ROOT / ".github" / "workflows" / "monthly_retrain.yml"
    assert wf_path.exists(), ".github/workflows/monthly_retrain.yml must exist"
    content = wf_path.read_text(encoding="utf-8")

    # Direct push to main is strictly forbidden anywhere in monthly_retrain.yml
    assert "git push origin main" not in content, "monthly_retrain.yml must NEVER push directly to main"

    audit_job, promo_job = _split_workflow_jobs(content)

    # Job 1: monthly-shadow-audit (runs on schedule & workflow_dispatch, strictly READ-ONLY)
    assert "contents: read" in audit_job, "monthly-shadow-audit must use read-only contents permission"
    assert "contents: write" not in audit_job, "monthly-shadow-audit must NOT request contents: write"
    assert "python scripts/promote_forward_rows.py" in audit_job
    assert "--apply" not in audit_job, "monthly-shadow-audit must NEVER pass --apply"
    assert "python -m opi.retrain" in audit_job
    assert "--execute" not in audit_job, "monthly-shadow-audit must NEVER pass --execute"
    assert "OPI_PROMOTION_APPROVED" not in audit_job, "monthly-shadow-audit must NEVER set OPI_PROMOTION_APPROVED"
    assert "git push" not in audit_job, "monthly-shadow-audit must NEVER git push"
    assert "gh pr create" not in audit_job, "monthly-shadow-audit must NEVER open PRs"
    assert "python scripts/retrain_challenger.py --no-rolling --report" in audit_job
    assert "actions/upload-artifact@" in audit_job, "monthly-shadow-audit must upload audit & comparison artifacts"

    # Job 2: model-promotion (workflow_dispatch only, environment: model-promotion, opens PR)
    assert "if: github.event_name == 'workflow_dispatch'" in promo_job
    assert "environment: model-promotion" in promo_job
    assert "contents: write" in promo_job
    assert "pull-requests: write" in promo_job
    assert "python scripts/promote_forward_rows.py --apply" in promo_job
    assert "OPI_PROMOTION_APPROVED=1 python -m opi.retrain --execute" in promo_job
    assert "python scripts/retrain_challenger.py --no-rolling --report docs/monthly_challenger_comparison.md" in promo_job
    assert "gh pr create" in promo_job, "model-promotion must open a Pull Request via gh pr create"
    assert "--base main" in promo_job, "gh pr create must target main"


def test_promote_forward_rows_byte_identical_existing(tmp_path):
    """D-092: Verify that promote_forward_rows --apply leaves existing rows 100% byte-identical."""
    from scripts.promote_forward_rows import promote_forward_rows, MASTER_COLUMNS

    tmp_master = tmp_path / "ipo_master.csv"
    tmp_promotions = tmp_path / "promotions.csv"
    tmp_log = tmp_path / "prediction_log.csv"

    orig_bytes = MASTER_DATA.read_bytes()
    tmp_master.write_bytes(orig_bytes)
    orig_lines = MASTER_DATA.read_text(encoding="utf-8").splitlines(keepends=True)

    tmp_log.write_text((ROOT / "predictions" / "prediction_log.csv").read_text(encoding="utf-8"), encoding="utf-8")

    promoted = promote_forward_rows(
        apply=True,
        log_path=tmp_log,
        master_path=tmp_master,
        promotions_path=tmp_promotions
    )

    new_content = tmp_master.read_text(encoding="utf-8")
    new_lines = new_content.splitlines(keepends=True)

    assert len(new_lines) >= len(orig_lines), "Master dataset lost lines during promotion"
    for i in range(len(orig_lines)):
        assert new_lines[i] == orig_lines[i], f"Line {i+1} changed! Expected:\n{orig_lines[i]!r}\nGot:\n{new_lines[i]!r}"

    import csv
    with open(tmp_master, mode="r", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        assert header == MASTER_COLUMNS, "Header columns modified or order altered"
        assert "updated_at" not in header, "Illegal column updated_at added to master dataset"

        for row_idx, row in enumerate(reader):
            assert len(row) == len(MASTER_COLUMNS), f"Row {row_idx+2} has {len(row)} columns, expected {len(MASTER_COLUMNS)}"
            year_val = row[header.index("year")]
            if year_val:
                assert "." not in year_val, f"Year formatted as float '{year_val}' at row {row_idx+2}"


def test_monthly_retrain_workflow_branch_verification_and_alerting():
    """D-087 and D-093: Verify workflow validates branch before pushing/PR and alerts on failure."""
    wf_path = ROOT / ".github" / "workflows" / "monthly_retrain.yml"
    assert wf_path.exists(), ".github/workflows/monthly_retrain.yml must exist"
    content = wf_path.read_text(encoding="utf-8")

    assert "python -m pytest -q" in content
    assert "python scripts/verify_all.py" in content
    assert "Alert on Failure" in content or "issues: write" in content


# ==============================================================================
# Phase 20 Autopilot Retraining Tests (D-107)
# ==============================================================================

def test_get_next_minor_version():
    """D-107: Model naming vMAJOR.MINOR.0-<yyyymm> increments MINOR."""
    reg = {
        "models": {
            "v4.0.0-champion": {"model_version": "v4.0.0-champion"},
        }
    }
    next_ver = get_next_minor_version(reg, year_month="202611")
    assert next_ver == "v4.1.0-202611"

    reg["models"]["v4.1.0-202611"] = {"model_version": "v4.1.0-202611"}
    next_ver2 = get_next_minor_version(reg, year_month="202612")
    assert next_ver2 == "v4.2.0-202612"


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_monthly_retrain_trains_and_registers_shadow(tmp_path: Path):
    """D-107: Verifies shadow registration, active champion immutability, and holdout exclusion."""
    test_reg_path = tmp_path / "registry.json"
    init_registry = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {
                "model_version": "v4.0.0-champion",
                "artifact_path": "model/ipo_model_phase4.joblib",
                "champion": True,
                "role": "champion",
                "training_window": "2010-01-01 to 2021-12-31"
            }
        }
    }
    test_reg_path.write_text(json.dumps(init_registry, indent=2), encoding="utf-8")

    test_challengers_dir = tmp_path / "challengers"

    result = train_monthly_shadow_model(
        master_path=ROOT / "data" / "ipo_master.csv",
        holdout_path=ROOT / "data" / "ipo_holdout_test.csv",
        registry_path=test_reg_path,
        challengers_dir=test_challengers_dir,
        as_of_date=date(2026, 11, 1),
    )

    # 1. Output structure
    assert result["model_version"].startswith("v4.1.0-")
    assert result["active_champion"] == "v4.0.0-champion"
    assert len(result["sha256"]) == 64
    assert result["train_rows"] > 0

    # 2. Artifact created and non-empty
    saved_art = test_challengers_dir / f"{result['model_version']}.joblib"
    assert saved_art.exists()
    assert saved_art.stat().st_size > 1000

    # C-9: Verify out-of-sample PlattCalibrator and conformal calibration coverage
    import joblib
    from model.train import PlattCalibrator
    loaded_art = joblib.load(saved_art)
    assert "cal_clf" in loaded_art, "Artifact must contain cal_clf"
    assert isinstance(loaded_art["cal_clf"], PlattCalibrator), "cal_clf must be PlattCalibrator"
    assert loaded_art["conformal_cal_coverage"] >= 0.75, "Calibration coverage must satisfy 75% policy floor"
    assert loaded_art["conformal_half_width_80"] >= 15.0, "Out-of-sample conformal half-width must be realistic"

    # 3. Registry updated as shadow
    updated_reg = json.loads(test_reg_path.read_text(encoding="utf-8"))
    assert updated_reg["active_champion"] == "v4.0.0-champion", "active_champion must remain untouched during retraining"
    new_model_meta = updated_reg["models"][result["model_version"]]
    assert new_model_meta["role"] == "shadow"
    assert new_model_meta["champion"] == False
    assert new_model_meta["sha256"] == result["sha256"]
    assert new_model_meta["train_rows"] == result["train_rows"]


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_retrain_refuses_registration_when_artifact_is_git_ignored(tmp_path, monkeypatch):
    """Phase 20 final cleanup: refuse to register shadow model when artifact is git-ignored."""
    import opi.retrain
    test_reg_path = tmp_path / "registry.json"
    init_registry = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {"champion": True, "artifact_path": "model/ipo_model_phase4.joblib"}
        }
    }
    test_reg_path.write_text(json.dumps(init_registry, indent=2), encoding="utf-8")
    test_challengers_dir = tmp_path / "challengers"

    # Simulate git check-ignore returning True
    monkeypatch.setattr(opi.retrain, "check_artifact_git_ignored", lambda *args, **kwargs: True)

    with pytest.raises(RuntimeError, match="is git-ignored"):
        train_monthly_shadow_model(
            master_path=ROOT / "data" / "ipo_master.csv",
            holdout_path=ROOT / "data" / "ipo_holdout_test.csv",
            registry_path=test_reg_path,
            challengers_dir=test_challengers_dir,
            as_of_date=date(2026, 11, 1),
        )

    # Verify registry was NOT modified
    current_reg = json.loads(test_reg_path.read_text(encoding="utf-8"))
    assert list(current_reg["models"].keys()) == ["v4.0.0-champion"]


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_retrain_refuses_registration_when_artifact_is_missing(tmp_path, monkeypatch):
    """Phase 20 final cleanup: refuse to register shadow model when artifact file is missing."""
    import joblib
    test_reg_path = tmp_path / "registry.json"
    init_registry = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {"champion": True, "artifact_path": "model/ipo_model_phase4.joblib"}
        }
    }
    test_reg_path.write_text(json.dumps(init_registry, indent=2), encoding="utf-8")
    test_challengers_dir = tmp_path / "challengers"

    real_dump = joblib.dump
    def dump_and_delete(obj, path, *args, **kwargs):
        real_dump(obj, path, *args, **kwargs)
        # Delete right after dump so verification or missing check catches it
        if Path(path).exists():
            Path(path).unlink()

    monkeypatch.setattr(joblib, "dump", dump_and_delete)

    with pytest.raises(RuntimeError, match="(missing|failed)"):
        train_monthly_shadow_model(
            master_path=ROOT / "data" / "ipo_master.csv",
            holdout_path=ROOT / "data" / "ipo_holdout_test.csv",
            registry_path=test_reg_path,
            challengers_dir=test_challengers_dir,
            as_of_date=date(2026, 11, 1),
        )

    # Verify registry was NOT modified
    current_reg = json.loads(test_reg_path.read_text(encoding="utf-8"))
    assert list(current_reg["models"].keys()) == ["v4.0.0-champion"]


def test_check_artifact_git_ignored_live():
    """Phase 20 final cleanup: verify check_artifact_git_ignored accurately tests git rules."""
    from opi.retrain import check_artifact_git_ignored
    # other/dummy.joblib should be ignored (*.joblib)
    assert check_artifact_git_ignored("other/dummy.joblib") is True
    # model/challengers/*.joblib is explicitly allowed (!model/challengers/*.joblib)
    assert check_artifact_git_ignored("model/challengers/v4.2.0-202611.joblib") is False


def test_conformal_calibration_floor_policy_constant():
    """Part 3: POLICY_CONFORMAL_COVERAGE_FLOOR is 0.75 as defined in docs/retraining_policy.md."""
    from opi.retrain import POLICY_CONFORMAL_CALIBRATION_FLOOR, POLICY_CONFORMAL_COVERAGE_FLOOR
    assert POLICY_CONFORMAL_CALIBRATION_FLOOR == 0.75
    assert POLICY_CONFORMAL_COVERAGE_FLOOR == 0.75


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_train_monthly_shadow_model_coverage_floor_74_75_80(tmp_path: Path, monkeypatch):
    """Part 3: train_monthly_shadow_model rejects 74% calibration coverage and accepts 75% and 80%."""
    import numpy as np
    import opi.retrain

    test_reg_path = tmp_path / "registry.json"
    init_registry = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {
                "model_version": "v4.0.0-champion",
                "artifact_path": "model/ipo_model_phase4.joblib",
                "champion": True,
                "role": "champion",
                "training_window": "2010-01-01 to 2021-12-31"
            }
        }
    }
    test_reg_path.write_text(json.dumps(init_registry, indent=2), encoding="utf-8")
    test_challengers_dir = tmp_path / "challengers"

    # Test 74% coverage -> must raise ValueError
    def mock_mean_74(arr):
        return 0.74
    monkeypatch.setattr(np, "mean", mock_mean_74)

    with pytest.raises(ValueError, match="violates policy floor"):
        train_monthly_shadow_model(
            master_path=ROOT / "data" / "ipo_master.csv",
            holdout_path=ROOT / "data" / "ipo_holdout_test.csv",
            registry_path=test_reg_path,
            challengers_dir=test_challengers_dir,
            as_of_date=date(2026, 11, 1),
        )

    # Test 75% coverage -> must pass
    def mock_mean_75(arr):
        return 0.75
    monkeypatch.setattr(np, "mean", mock_mean_75)

    res_75 = train_monthly_shadow_model(
        master_path=ROOT / "data" / "ipo_master.csv",
        holdout_path=ROOT / "data" / "ipo_holdout_test.csv",
        registry_path=test_reg_path,
        challengers_dir=test_challengers_dir,
        as_of_date=date(2026, 11, 1),
    )
    assert res_75["conformal_cal_coverage"] == 0.75

    # Test 80% coverage -> must pass
    def mock_mean_80(arr):
        return 0.80
    monkeypatch.setattr(np, "mean", mock_mean_80)

    res_80 = train_monthly_shadow_model(
        master_path=ROOT / "data" / "ipo_master.csv",
        holdout_path=ROOT / "data" / "ipo_holdout_test.csv",
        registry_path=test_reg_path,
        challengers_dir=test_challengers_dir,
        as_of_date=date(2026, 11, 1),
    )
    assert res_80["conformal_cal_coverage"] == 0.80


# ==============================================================================
# Phase 29 Part 4 (A08 / D-156): CLI Execution Gate & Dry-Run Isolation Tests
# ==============================================================================

@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_monthly_retrain_cli_dry_run_preserves_registry_and_logs(tmp_path: Path, monkeypatch, capsys):
    """D-156: Default CLI dry-run (no --execute) trains in temp, runs dry-run promotion eval, and mutates zero files."""
    import hashlib
    import pandas as pd
    import opi.retrain

    shadow_art = tmp_path / "shadow_v4.1.joblib"
    shadow_bytes = b"dummy-shadow-artifact-for-dry-run-test"
    shadow_art.write_bytes(shadow_bytes)
    shadow_sha = hashlib.sha256(shadow_bytes).hexdigest()

    test_reg = tmp_path / "registry.json"
    init_reg = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {
                "model_version": "v4.0.0-champion",
                "artifact_path": str(ROOT / "model" / "ipo_model_phase4.joblib"),
                "champion": True,
                "role": "champion",
                "sha256": json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))["models"]["v4.0.0-champion"]["sha256"],
                "training_window": "2010-01-04 to 2025-05-28",
            },
            "v4.1.0-202611": {
                "model_version": "v4.1.0-202611",
                "artifact_path": str(shadow_art),
                "champion": False,
                "role": "shadow",
                "sha256": shadow_sha,
                "training_window": "2010-01-04 to 2026-10-01",
                "conformal_half_width_80": 15.0,
            },
        },
    }
    test_reg.write_text(json.dumps(init_reg, indent=2), encoding="utf-8")
    reg_before = test_reg.read_text(encoding="utf-8")

    # Seed 25 paired prospective predictions that would PROMOTE if --execute were passed
    mv_rows, pl_rows = [], []
    for i in range(25):
        co = f"DryRunCo_{i}"
        ld = f"2026-11-{i + 1:02d}"
        sa = "2026-10-31T10:00:00+05:30"
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.0.0-champion", "role": "champion", "pred_gain_pct": 25.0, "pred_prob_gt10": 0.60, "backfilled": False})
        mv_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "model_version": "v4.1.0-202611", "role": "shadow", "pred_gain_pct": 21.0, "pred_prob_gt10": 0.90, "backfilled": False})
        pl_rows.append({"scored_at": sa, "company": co, "listing_date": ld, "status": "FORWARD", "actual_gain_pct": 20.0, "pred_gain_pct": 25.0, "pred_prob_gt10": 0.60, "notes": ""})
    test_mv = tmp_path / "model_versions.csv"
    test_pl = tmp_path / "prediction_log.csv"
    pd.DataFrame(mv_rows).to_csv(test_mv, index=False)
    pd.DataFrame(pl_rows).to_csv(test_pl, index=False)

    test_challengers = tmp_path / "challengers"
    test_promo_log = tmp_path / "promotions_log.csv"

    monkeypatch.setattr(opi.retrain, "REGISTRY_PATH", test_reg)
    monkeypatch.setattr(opi.retrain, "CHALLENGERS_DIR", test_challengers)
    monkeypatch.setattr(opi.retrain, "PROMOTIONS_LOG_PATH", test_promo_log)
    monkeypatch.setattr(opi.retrain, "MODEL_VERSIONS_PATH", test_mv)
    monkeypatch.setattr(opi.retrain, "PREDICTION_LOG_PATH", test_pl)
    monkeypatch.delenv("OPI_PROMOTION_APPROVED", raising=False)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")

    rc = opi.retrain.run_monthly_retrain_cli([])
    assert rc == 0
    out = capsys.readouterr().out
    assert "DRY RUN" in out
    assert "--execute flag not provided" in out
    assert test_reg.read_text(encoding="utf-8") == reg_before
    assert not test_challengers.exists()
    assert not test_promo_log.exists()


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_monthly_retrain_cli_execute_requires_approval_and_blocks_schedule(monkeypatch):
    """D-156: run_monthly_retrain_cli(['--execute']) refuses without OPI_PROMOTION_APPROVED=1 or on schedule."""
    import opi.retrain

    called = {"train": False, "eval": False}

    def forbid_train(*args, **kwargs):
        called["train"] = True
        raise AssertionError("train_monthly_shadow_model must NOT be called when --execute is refused")

    def forbid_eval(*args, **kwargs):
        called["eval"] = True
        raise AssertionError("evaluate_shadow_promotions must NOT be called when --execute is refused")

    monkeypatch.setattr(opi.retrain, "train_monthly_shadow_model", forbid_train)
    monkeypatch.setattr(opi.retrain, "evaluate_shadow_promotions", forbid_eval)

    # 1. Missing OPI_PROMOTION_APPROVED
    monkeypatch.delenv("OPI_PROMOTION_APPROVED", raising=False)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    with pytest.raises(RuntimeError, match="OPI_PROMOTION_APPROVED=1"):
        opi.retrain.run_monthly_retrain_cli(["--execute"])

    # 2. Non-'1' OPI_PROMOTION_APPROVED values rejected
    for bad_val in ("0", "true", "yes", ""):
        monkeypatch.setenv("OPI_PROMOTION_APPROVED", bad_val)
        with pytest.raises(RuntimeError, match="OPI_PROMOTION_APPROVED=1"):
            opi.retrain.run_monthly_retrain_cli(["--execute"])

    # 3. Schedule rejected even when OPI_PROMOTION_APPROVED=1
    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")
    monkeypatch.setenv("OPI_PROMOTION_APPROVED", "1")
    with pytest.raises(RuntimeError, match="schedule"):
        opi.retrain.run_monthly_retrain_cli(["--execute"])

    assert called == {"train": False, "eval": False}


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_monthly_retrain_cli_execute_allows_approved_non_schedule(monkeypatch):
    """D-156: run_monthly_retrain_cli(['--execute']) proceeds only on non-schedule + OPI_PROMOTION_APPROVED=1."""
    import opi.retrain

    events = []

    def mock_train(*args, **kwargs):
        events.append(("train", kwargs))
        return {
            "model_version": "v4.3.0-202612",
            "artifact_path": "model/challengers/v4.3.0-202612.joblib",
            "sha256": "a" * 64,
            "train_rows": 600,
            "training_window": "2010-01-04 to 2026-11-30",
            "conformal_half_width_80": 20.0,
            "conformal_cal_coverage": 0.80,
            "active_champion": "v4.0.0-champion",
        }

    def mock_eval(*args, **kwargs):
        events.append(("eval", kwargs))
        return []

    monkeypatch.setattr(opi.retrain, "train_monthly_shadow_model", mock_train)
    monkeypatch.setattr(opi.retrain, "evaluate_shadow_promotions", mock_eval)
    monkeypatch.setattr("opi.report.render_dashboard_html", lambda *a, **kw: None)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    monkeypatch.setenv("OPI_PROMOTION_APPROVED", "1")

    rc = opi.retrain.run_monthly_retrain_cli(["--execute"])
    assert rc == 0
    assert len(events) == 2
    assert events[0][0] == "train"
    assert events[1] == ("eval", {"execute": True})


