"""Tests for Phase 29 Part 5 (A12 / D-158): Fail-closed model artifact SHA-256 integrity verification."""

from __future__ import annotations

import ast
import hashlib
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import joblib
import pandas as pd
import pytest

from opi.log import _score_and_record_shadow_models, append_prediction_log
from opi.retrain import evaluate_shadow_promotions
from opi.score import (
    ModelIntegrityError,
    load_champion_model,
    verified_joblib_load,
    verify_model_artifact,
)

ROOT_DIR = Path(__file__).resolve().parents[1]


def _write_dummy_joblib(path: Path, payload: dict | None = None) -> tuple[Path, str]:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = payload if payload is not None else {"dummy": True}
    joblib.dump(data, path)
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    return path, sha


def _seed_promotion_csvs(mv_path: Path, pl_path: Path, n_pairs: int = 25) -> None:
    mv_rows = []
    pl_rows = []
    for i in range(n_pairs):
        co = f"Company_{i}"
        ld = f"2026-11-{i + 1:02d}"
        sa = "2026-10-31T10:00:00+05:30"
        mv_rows.append(
            {
                "scored_at": sa,
                "company": co,
                "listing_date": ld,
                "model_version": "v4.0.0-champion",
                "role": "champion",
                "pred_gain_pct": 25.0,
                "pred_prob_gt10": 0.60,
                "backfilled": False,
            }
        )
        mv_rows.append(
            {
                "scored_at": sa,
                "company": co,
                "listing_date": ld,
                "model_version": "v4.1.0-202611",
                "role": "shadow",
                "pred_gain_pct": 21.0,
                "pred_prob_gt10": 0.90,
                "backfilled": False,
            }
        )
        pl_rows.append(
            {
                "scored_at": sa,
                "company": co,
                "listing_date": ld,
                "status": "FORWARD",
                "actual_gain_pct": 20.0,
                "pred_gain_pct": 25.0,
                "pred_prob_gt10": 0.60,
                "notes": "",
            }
        )
    pd.DataFrame(mv_rows).to_csv(mv_path, index=False)
    pd.DataFrame(pl_rows).to_csv(pl_path, index=False)


def test_real_registry_artifacts_verify_read_only():
    """Verify real model/registry.json active entries pass verify_model_artifact (read-only)."""
    reg_path = ROOT_DIR / "model" / "registry.json"
    registry = json.loads(reg_path.read_text(encoding="utf-8"))

    for model_id in ("v4.0.0-champion", "v4.2.0-202611"):
        meta = registry["models"][model_id]
        art_path = ROOT_DIR / meta["artifact_path"]
        assert art_path.is_file(), f"Expected artifact for {model_id} at {art_path}"
        digest = verify_model_artifact(art_path, meta["sha256"], label=model_id)
        assert digest == meta["sha256"].lower()

    retired = registry["models"]["v4.1.0-202611"]
    assert retired["role"] == "retired"
    assert not (ROOT_DIR / retired["artifact_path"]).exists()


def test_verify_model_artifact_and_verified_joblib_load_validation(tmp_path: Path, monkeypatch):
    """verify_model_artifact and verified_joblib_load enforce format, existence, and digest."""
    art_path, valid_sha = _write_dummy_joblib(tmp_path / "good.joblib", {"ok": 123})

    # Case-insensitive hex succeeds
    assert verify_model_artifact(art_path, valid_sha.upper(), label="good") == valid_sha
    assert verified_joblib_load(art_path, valid_sha.upper(), label="good") == {"ok": 123}

    def forbid_load(*args, **kwargs):
        raise AssertionError("joblib.load must NOT be called when verification fails")

    monkeypatch.setattr(joblib, "load", forbid_load)

    for bad_sha in (None, "", "   ", "abc123", "z" * 64, "0" * 63, "0" * 65, 12345):
        with pytest.raises(ModelIntegrityError):
            verify_model_artifact(art_path, bad_sha, label="bad-sha")  # type: ignore[arg-type]
        with pytest.raises(ModelIntegrityError):
            verified_joblib_load(art_path, bad_sha, label="bad-sha")  # type: ignore[arg-type]

    # Missing file and directory path fail closed
    with pytest.raises(ModelIntegrityError):
        verified_joblib_load(tmp_path / "missing.joblib", valid_sha, label="missing")
    with pytest.raises(ModelIntegrityError):
        verified_joblib_load(tmp_path, valid_sha, label="dir-not-file")

    # Corrupted bytes fail closed before joblib.load
    art_path.write_bytes(b"corrupted-bytes")
    with pytest.raises(ModelIntegrityError):
        verified_joblib_load(art_path, valid_sha, label="corrupted")


def test_load_champion_model_fails_closed_without_fallback(tmp_path: Path, monkeypatch):
    """load_champion_model must fail closed on missing registry, missing sha256, missing file, or corrupted bytes."""
    monkeypatch.setattr("opi.score.ROOT_DIR", tmp_path)

    # Plant unregistered fallback model/ipo_model.joblib to prove it is never used
    model_dir = tmp_path / "model"
    _write_dummy_joblib(model_dir / "ipo_model.joblib", {"legacy": True})

    def forbid_load(*args, **kwargs):
        raise AssertionError("joblib.load must NOT be called on integrity failure")

    monkeypatch.setattr(joblib, "load", forbid_load)

    # 1. Missing registry.json must NOT fall back to model/ipo_model.joblib
    with pytest.raises(ModelIntegrityError):
        load_champion_model()

    # 2. Invalid JSON in registry.json
    reg_path = model_dir / "registry.json"
    reg_path.write_text("{not-valid-json", encoding="utf-8")
    with pytest.raises(ModelIntegrityError):
        load_champion_model()

    # 3. Missing sha256 on active champion (even when artifact exists on disk)
    champ_path, champ_sha = _write_dummy_joblib(model_dir / "ipo_model_phase4.joblib", {"champ": True})
    reg_path.write_text(
        json.dumps(
            {
                "active_champion": "v4.0.0-champion",
                "models": {
                    "v4.0.0-champion": {
                        "model_version": "v4.0.0-champion",
                        "artifact_path": "model/ipo_model_phase4.joblib",
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ModelIntegrityError):
        load_champion_model()

    # 4. Empty sha256 on active champion
    reg_path.write_text(
        json.dumps(
            {
                "active_champion": "v4.0.0-champion",
                "models": {
                    "v4.0.0-champion": {
                        "model_version": "v4.0.0-champion",
                        "artifact_path": "model/ipo_model_phase4.joblib",
                        "sha256": "",
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ModelIntegrityError):
        load_champion_model()

    # 5. Corrupted champion artifact bytes
    champ_path.write_bytes(b"tampered-champion-bytes")
    reg_path.write_text(
        json.dumps(
            {
                "active_champion": "v4.0.0-champion",
                "models": {
                    "v4.0.0-champion": {
                        "model_version": "v4.0.0-champion",
                        "artifact_path": "model/ipo_model_phase4.joblib",
                        "sha256": champ_sha,
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ModelIntegrityError):
        load_champion_model()

    # 6. Missing champion artifact file must NOT fall back to model/ipo_model.joblib
    champ_path.unlink()
    with pytest.raises(ModelIntegrityError):
        load_champion_model()


def test_shadow_scoring_fails_closed_on_missing_sha_and_corrupt_bytes(tmp_path: Path, monkeypatch, caplog):
    """opi/log.py must refuse joblib.load on missing sha256 or corrupted shadow artifact without crashing champion log."""
    monkeypatch.setattr("opi.log.ROOT_DIR", tmp_path)
    pred_log = tmp_path / "predictions" / "prediction_log.csv"
    versions_csv = tmp_path / "predictions" / "model_versions.csv"
    model_dir = tmp_path / "model"
    model_dir.mkdir(parents=True, exist_ok=True)

    missing_sha_art, _ = _write_dummy_joblib(model_dir / "shadow_no_sha.joblib", {"s": 1})
    corrupt_art, corrupt_orig_sha = _write_dummy_joblib(model_dir / "shadow_corrupt.joblib", {"s": 2})
    corrupt_art.write_bytes(b"corrupted-shadow-bytes")

    reg = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {"role": "champion"},
            "v4.1.0-no-sha": {
                "role": "shadow",
                "artifact_path": "model/shadow_no_sha.joblib",
            },
            "v4.2.0-corrupt": {
                "role": "shadow",
                "artifact_path": "model/shadow_corrupt.joblib",
                "sha256": corrupt_orig_sha,
            },
        },
    }
    (model_dir / "registry.json").write_text(json.dumps(reg), encoding="utf-8")

    load_calls = []

    def forbid_load(path, *args, **kwargs):
        load_calls.append(str(path))
        raise AssertionError(f"joblib.load must NOT be called for unverified shadow artifact: {path}")

    monkeypatch.setattr(joblib, "load", forbid_load)

    with caplog.at_level("ERROR"):
        row = append_prediction_log(
            company="Integrity Guard Co",
            open_date="2026-11-10",
            close_date="2026-11-12",
            listing_date="2026-11-18",
            features={"issue_price": 100.0, "sub_total": 5.0},
            pred_gain_pct=12.0,
            pred_prob_gt10=0.65,
            gmp_pct_at_scoring=10.0,
            status="FORWARD",
            model_version="v4.0.0-champion",
            _fixture_clock=lambda: "2026-11-13T10:00:00+05:30",
            log_path=pred_log,
        )

    assert row["company"] == "Integrity Guard Co"
    assert pred_log.exists()
    assert load_calls == []
    mv_df = pd.read_csv(versions_csv)
    assert list(mv_df["role"]) == ["champion"]
    assert len(mv_df) == 1
    assert any("integrity" in r.message.lower() or "ModelIntegrityError" in r.message for r in caplog.records)


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_evaluate_shadow_promotions_fails_closed_without_joblib_load(tmp_path: Path, monkeypatch):
    """evaluate_shadow_promotions must reject missing/empty/mismatched sha256 for candidate AND champion."""
    monkeypatch.setattr("opi.retrain.ROOT_DIR", tmp_path)

    def forbid_load(*args, **kwargs):
        raise AssertionError("joblib.load must NOT be called during promotion integrity rejection")

    monkeypatch.setattr(joblib, "load", forbid_load)

    mv_path = tmp_path / "model_versions.csv"
    pl_path = tmp_path / "prediction_log.csv"
    _seed_promotion_csvs(mv_path, pl_path, n_pairs=30)

    champ_art, champ_sha = _write_dummy_joblib(tmp_path / "model" / "champ.joblib", {"c": 1})
    cand_art, cand_sha = _write_dummy_joblib(tmp_path / "model" / "cand.joblib", {"s": 1})

    # Case 1: Candidate missing sha256 -> KEEP, no registry mutation, no promotions_log
    r_path = tmp_path / "registry.json"
    promo_path = tmp_path / "promotions_log.csv"
    reg_missing_cand_sha = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {
                "model_version": "v4.0.0-champion",
                "champion": True,
                "role": "champion",
                "artifact_path": str(champ_art),
                "sha256": champ_sha,
            },
            "v4.1.0-202611": {
                "model_version": "v4.1.0-202611",
                "champion": False,
                "role": "shadow",
                "training_window": "2010-01-01 to 2026-10-01",
                "artifact_path": str(cand_art),
            },
        },
    }
    r_path.write_text(json.dumps(reg_missing_cand_sha, indent=2), encoding="utf-8")
    decisions = evaluate_shadow_promotions(
        registry_path=r_path,
        model_versions_path=mv_path,
        prediction_log_path=pl_path,
        promotions_log_path=promo_path,
        current_date=date(2026, 12, 1),
        execute=True,
    )
    assert len(decisions) == 1
    assert decisions[0]["decision"] == "KEEP"
    assert "SHA256" in decisions[0]["reason"] or "integrity" in decisions[0]["reason"].lower()
    assert json.loads(r_path.read_text(encoding="utf-8"))["active_champion"] == "v4.0.0-champion"
    assert not promo_path.exists()

    # Case 2: Champion missing sha256 even though candidate is valid -> KEEP
    reg_missing_champ_sha = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {
                "model_version": "v4.0.0-champion",
                "champion": True,
                "role": "champion",
                "artifact_path": str(champ_art),
                "sha256": "",
            },
            "v4.1.0-202611": {
                "model_version": "v4.1.0-202611",
                "champion": False,
                "role": "shadow",
                "training_window": "2010-01-01 to 2026-10-01",
                "artifact_path": str(cand_art),
                "sha256": cand_sha,
            },
        },
    }
    r_path.write_text(json.dumps(reg_missing_champ_sha, indent=2), encoding="utf-8")
    decisions2 = evaluate_shadow_promotions(
        registry_path=r_path,
        model_versions_path=mv_path,
        prediction_log_path=pl_path,
        promotions_log_path=promo_path,
        current_date=date(2026, 12, 1),
        execute=True,
    )
    assert len(decisions2) == 1
    assert decisions2[0]["decision"] == "KEEP"
    assert "SHA256" in decisions2[0]["reason"] or "integrity" in decisions2[0]["reason"].lower()
    assert json.loads(r_path.read_text(encoding="utf-8"))["active_champion"] == "v4.0.0-champion"
    assert not promo_path.exists()

    # Case 3: Corrupted candidate bytes -> KEEP
    cand_art.write_bytes(b"corrupt-candidate-bytes")
    reg_corrupt_cand = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {
                "model_version": "v4.0.0-champion",
                "champion": True,
                "role": "champion",
                "artifact_path": str(champ_art),
                "sha256": champ_sha,
            },
            "v4.1.0-202611": {
                "model_version": "v4.1.0-202611",
                "champion": False,
                "role": "shadow",
                "training_window": "2010-01-01 to 2026-10-01",
                "artifact_path": str(cand_art),
                "sha256": cand_sha,
            },
        },
    }
    r_path.write_text(json.dumps(reg_corrupt_cand, indent=2), encoding="utf-8")
    decisions3 = evaluate_shadow_promotions(
        registry_path=r_path,
        model_versions_path=mv_path,
        prediction_log_path=pl_path,
        promotions_log_path=promo_path,
        current_date=date(2026, 12, 1),
        execute=True,
    )
    assert len(decisions3) == 1
    assert decisions3[0]["decision"] == "KEEP"
    assert "SHA256" in decisions3[0]["reason"] or "integrity" in decisions3[0]["reason"].lower()
    assert not promo_path.exists()


def test_no_raw_joblib_load_outside_verified_helper_in_opi():
    """All joblib.load calls inside opi/ must live solely inside opi/score.py::verified_joblib_load."""
    violations = []
    for py_file in sorted((ROOT_DIR / "opi").glob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for func in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
            for node in ast.walk(func):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "joblib"
                    and node.func.attr == "load"
                ):
                    if not (py_file.name == "score.py" and func.name == "verified_joblib_load"):
                        violations.append(f"{py_file.name}:{node.lineno} in {func.name}")
        # Also catch any top-level joblib.load outside functions
        for node in tree.body:
            for sub in ast.walk(node):
                if (
                    not isinstance(node, ast.FunctionDef)
                    and isinstance(sub, ast.Call)
                    and isinstance(sub.func, ast.Attribute)
                    and isinstance(sub.func.value, ast.Name)
                    and sub.func.value.id == "joblib"
                    and sub.func.attr == "load"
                ):
                    violations.append(f"{py_file.name}:{sub.lineno} at module level")
    assert violations == [], f"Unverified joblib.load calls found in opi/: {violations}"


def _find_joblib_load_calls(py_file: Path) -> list[tuple[int, str]]:
    """Return (lineno, scope_name) for every joblib.load-style call in a Python module."""
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    joblib_aliases = {"joblib"}
    load_aliases: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "joblib":
                    joblib_aliases.add(alias.asname or alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module == "joblib":
            for alias in node.names:
                if alias.name == "load":
                    load_aliases.add(alias.asname or alias.name)

    parent_fn: dict[int, str] = {}
    for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        for sub in ast.walk(fn):
            parent_fn[id(sub)] = fn.name

    hits: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        is_attr_load = (
            isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id in joblib_aliases
            and node.func.attr == "load"
        )
        is_direct_load = isinstance(node.func, ast.Name) and node.func.id in load_aliases
        if is_attr_load or is_direct_load:
            hits.append((node.lineno, parent_fn.get(id(node), "<module>")))
    return hits


def test_no_raw_joblib_load_outside_opi_score_across_repo():
    """Zero raw joblib.load calls may exist outside opi/score.py::verified_joblib_load across opi/, scripts/, model/, app/, catalyst/."""
    violations = []
    for folder in ("opi", "scripts", "model", "app", "catalyst"):
        base = ROOT_DIR / folder
        if not base.is_dir():
            continue
        for py_file in sorted(base.rglob("*.py")):
            if "__pycache__" in py_file.parts:
                continue
            rel = py_file.relative_to(ROOT_DIR).as_posix()
            for lineno, scope in _find_joblib_load_calls(py_file):
                if not (rel == "opi/score.py" and scope == "verified_joblib_load"):
                    violations.append(f"{rel}:{lineno} in {scope}")
    assert violations == [], f"Unverified joblib.load calls found outside opi/score.py: {violations}"


def test_legacy_joblib_scripts_refuse_execution(tmp_path: Path):
    """Deprecated legacy scripts refuse unverified joblib.load while preserving phase4_split.create_splits."""
    import model.evaluate_holdout as evaluate_holdout
    import model.predict as legacy_predict
    import scripts.phase4_split as phase4_split

    with pytest.raises(RuntimeError, match="deprecated, unverified joblib\\.load"):
        evaluate_holdout.main()

    with pytest.raises(RuntimeError, match="deprecated, unverified joblib\\.load"):
        legacy_predict.load_model()

    with pytest.raises(RuntimeError, match="deprecated, unverified joblib\\.load"):
        legacy_predict.predict_ipo(None)

    with pytest.raises(RuntimeError, match="deprecated, unverified joblib\\.load"):
        legacy_predict.main()

    with pytest.raises(RuntimeError, match="deprecated, unverified joblib\\.load"):
        phase4_split.score_phase2_model(None, None)

    for rel_script in ("model/evaluate_holdout.py", "model/predict.py"):
        res = subprocess.run(
            [sys.executable, str(ROOT_DIR / rel_script)],
            capture_output=True,
            text=True,
            cwd=ROOT_DIR,
        )
        assert res.returncode != 0
        assert "deprecated, unverified joblib.load" in res.stderr

    # Preserve create_splits used by scripts/legacy/phase4_fix_sectors.py
    master_csv = tmp_path / "master.csv"
    pd.DataFrame(
        [
            {"company": "CoA", "listing_date": "2024-01-10", "listing_gain_pct": 12.0, "gmp_pct": 10.0},
            {"company": "CoB", "listing_date": "2025-07-15", "listing_gain_pct": 5.0, "gmp_pct": 4.0},
            {"company": "CoC", "listing_date": "2026-07-20", "listing_gain_pct": -2.0, "gmp_pct": None},
        ]
    ).to_csv(master_csv, index=False)
    train_df, val_df, test_df = phase4_split.create_splits(
        master_path=str(master_csv),
        train_path=str(tmp_path / "train.csv"),
        val_path=str(tmp_path / "val.csv"),
        test_path=str(tmp_path / "test.csv"),
    )
    assert len(train_df) == 1
    assert len(val_df) == 1
    assert len(test_df) == 1


def test_log_prediction_cli_help_and_verified_load_model(tmp_path: Path, monkeypatch):
    """scripts/log_prediction.py --help works and load_model enforces registry SHA-256 verification."""
    import scripts.log_prediction as log_prediction

    help_res = subprocess.run(
        [sys.executable, str(ROOT_DIR / "scripts" / "log_prediction.py"), "--help"],
        capture_output=True,
        text=True,
        cwd=ROOT_DIR,
    )
    assert help_res.returncode == 0, f"--help failed: {help_res.stderr}"
    assert "usage:" in help_res.stdout.lower()

    # Real repo default load uses load_champion_model()
    art, path, version = log_prediction.load_model()
    assert version == "v4.0.0-champion"
    assert "cal_clf" in art
    assert Path(path).name == "ipo_model_phase4.joblib"

    # Real repo unregistered legacy artifact must be refused before joblib.load
    with pytest.raises(ModelIntegrityError):
        log_prediction.load_model("model/ipo_model.joblib")

    # Isolated tmp_path verification
    monkeypatch.setattr("opi.score.ROOT_DIR", tmp_path)
    model_dir = tmp_path / "model"
    _write_dummy_joblib(model_dir / "ipo_model.joblib", {"legacy": True})
    champ_path, champ_sha = _write_dummy_joblib(model_dir / "ipo_model_phase4.joblib", {"role": "champ"})
    shadow_path, shadow_sha = _write_dummy_joblib(
        model_dir / "challengers" / "v4.2.0-202611.joblib", {"role": "shadow"}
    )
    retired_path, retired_sha = _write_dummy_joblib(
        model_dir / "challengers" / "v4.1.0-202611.joblib", {"role": "retired"}
    )
    extra_path, _ = _write_dummy_joblib(model_dir / "extra_unregistered.joblib", {"extra": True})

    real_joblib_load = joblib.load
    load_calls = []

    def tracking_forbid_load(*args, **kwargs):
        load_calls.append(str(args[0]) if args else "")
        raise AssertionError(f"joblib.load must NOT be called on integrity failure: {args}")

    # Missing registry.json -> fail closed without fallback to ipo_model.joblib
    monkeypatch.setattr(joblib, "load", tracking_forbid_load)
    with pytest.raises(ModelIntegrityError):
        log_prediction.load_model()
    assert load_calls == []

    # Populate valid registry.json
    reg = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {
                "model_version": "v4.0.0-champion",
                "role": "champion",
                "artifact_path": "model/ipo_model_phase4.joblib",
                "sha256": champ_sha,
            },
            "v4.1.0-202611": {
                "model_version": "v4.1.0-202611",
                "role": "retired",
                "artifact_path": "model/challengers/v4.1.0-202611.joblib",
                "sha256": retired_sha,
            },
            "v4.2.0-202611": {
                "model_version": "v4.2.0-202611",
                "role": "shadow",
                "artifact_path": "model/challengers/v4.2.0-202611.joblib",
                "sha256": shadow_sha,
            },
        },
    }
    (model_dir / "registry.json").write_text(json.dumps(reg), encoding="utf-8")

    # Unregistered, empty, and retired paths must still fail closed before joblib.load
    for bad_path in ("", "   ", "model/ipo_model.joblib", str(extra_path), str(retired_path)):
        with pytest.raises(ModelIntegrityError):
            log_prediction.load_model(bad_path)
    assert load_calls == []

    # Valid registered champion and shadow load via verified_joblib_load
    monkeypatch.setattr(joblib, "load", real_joblib_load)
    c_art, c_path, c_ver = log_prediction.load_model()
    assert c_art == {"role": "champ"}
    assert Path(c_path) == champ_path.resolve()
    assert c_ver == "v4.0.0-champion"

    s_art, s_path, s_ver = log_prediction.load_model("model/challengers/v4.2.0-202611.joblib")
    assert s_art == {"role": "shadow"}
    assert Path(s_path) == shadow_path.resolve()
    assert s_ver == "v4.2.0-202611"

    # Tampered bytes fail closed before joblib.load
    shadow_path.write_bytes(b"tampered-shadow-bytes")
    monkeypatch.setattr(joblib, "load", tracking_forbid_load)
    with pytest.raises(ModelIntegrityError):
        log_prediction.load_model(str(shadow_path))
    assert load_calls == []


@pytest.mark.usefixtures("synthetic_verified_cohort")
def test_retired_models_never_loaded_by_any_active_path(tmp_path: Path, monkeypatch):
    """No active path may load a retired registry entry, even when its artifact and SHA-256 exist on disk."""
    import scripts.log_prediction as log_prediction
    from opi.log import append_prediction_log
    from opi.retrain import evaluate_shadow_promotions
    from opi.score import score_ipo

    monkeypatch.setattr("opi.score.ROOT_DIR", tmp_path)
    monkeypatch.setattr("opi.log.ROOT_DIR", tmp_path)
    monkeypatch.setattr("opi.retrain.ROOT_DIR", tmp_path)

    model_dir = tmp_path / "model"
    champ_path, champ_sha = _write_dummy_joblib(model_dir / "ipo_model_phase4.joblib", {"ok": "champ"})
    retired_path, retired_sha = _write_dummy_joblib(
        model_dir / "challengers" / "v4.1.0-202611.joblib", {"ok": "retired"}
    )

    real_joblib_load = joblib.load
    loaded_paths = []

    def tracking_load(path, *args, **kwargs):
        loaded_paths.append(Path(path).resolve())
        return real_joblib_load(path, *args, **kwargs)

    monkeypatch.setattr(joblib, "load", tracking_load)

    # 1. Even if active_champion mistakenly points to a role='retired' entry on disk, fail closed
    reg_retired_champ = {
        "active_champion": "v4.1.0-202611",
        "models": {
            "v4.1.0-202611": {
                "model_version": "v4.1.0-202611",
                "role": "retired",
                "artifact_path": "model/challengers/v4.1.0-202611.joblib",
                "sha256": retired_sha,
            }
        },
    }
    (model_dir / "registry.json").write_text(json.dumps(reg_retired_champ), encoding="utf-8")
    with pytest.raises(ModelIntegrityError, match="retired"):
        load_champion_model()
    with pytest.raises(ModelIntegrityError, match="retired"):
        score_ipo({"issue_price": 100.0, "sub_total": 5.0})
    with pytest.raises(ModelIntegrityError, match="retired"):
        log_prediction.load_model()
    assert loaded_paths == []

    # 2. Normal champion alongside retired role and retired status entries -> never loads retired
    reg_normal = {
        "active_champion": "v4.0.0-champion",
        "models": {
            "v4.0.0-champion": {
                "model_version": "v4.0.0-champion",
                "role": "champion",
                "champion": True,
                "artifact_path": "model/ipo_model_phase4.joblib",
                "sha256": champ_sha,
            },
            "v4.1.0-202611": {
                "model_version": "v4.1.0-202611",
                "role": "retired",
                "artifact_path": "model/challengers/v4.1.0-202611.joblib",
                "sha256": retired_sha,
            },
            "v4.1.1-status-retired": {
                "model_version": "v4.1.1-status-retired",
                "status": "retired",
                "artifact_path": "model/challengers/v4.1.0-202611.joblib",
                "sha256": retired_sha,
            },
        },
    }
    (model_dir / "registry.json").write_text(json.dumps(reg_normal), encoding="utf-8")

    # scripts/log_prediction explicit custom retired path fails closed
    with pytest.raises(ModelIntegrityError, match="retired"):
        log_prediction.load_model(str(retired_path))
    assert loaded_paths == []

    # opi/log._score_and_record_shadow_models skips retired entries
    pred_log = tmp_path / "predictions" / "prediction_log.csv"
    versions_csv = tmp_path / "predictions" / "model_versions.csv"
    append_prediction_log(
        company="Retired Guard Co",
        open_date="2026-11-10",
        close_date="2026-11-12",
        listing_date="2026-11-18",
        features={"issue_price": 100.0, "sub_total": 5.0},
        pred_gain_pct=12.0,
        pred_prob_gt10=0.65,
        gmp_pct_at_scoring=10.0,
        status="FORWARD",
        model_version="v4.0.0-champion",
        _fixture_clock=lambda: "2026-11-13T10:00:00+05:30",
        log_path=pred_log,
    )
    mv_df = pd.read_csv(versions_csv)
    assert list(mv_df["role"]) == ["champion"]
    assert retired_path.resolve() not in loaded_paths

    # opi/retrain.evaluate_shadow_promotions skips retired entries
    mv_eval = tmp_path / "model_versions_eval.csv"
    pl_eval = tmp_path / "prediction_log_eval.csv"
    holdout_eval = tmp_path / "holdout_eval.csv"
    holdout_eval.write_text("company,listing_date\n", encoding="utf-8")
    _seed_promotion_csvs(mv_eval, pl_eval, n_pairs=30)
    decisions = evaluate_shadow_promotions(
        registry_path=model_dir / "registry.json",
        model_versions_path=mv_eval,
        prediction_log_path=pl_eval,
        holdout_path=holdout_eval,
        promotions_log_path=tmp_path / "promotions_log.csv",
        execute=False,
    )
    assert decisions == []
    assert retired_path.resolve() not in loaded_paths
