"""Tests del entrenamiento del motor adaptativo (Fase 3).

Usan el grid mínimo (``QUICK_GBR_GRID``) para ser rápidos. No fijan métricas mínimas:
solo comprueban la cordura (MAE CV del elegido ≤ Dummy) y la integridad del proceso.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from machine_learning.adaptive_model import train as tr
from machine_learning.adaptive_model.models import (
    QUICK_GBR_GRID,
    RANKING_FEATURE,
    VARIANTS,
    assert_safe_features,
)
from machine_learning.adaptive_model.preprocessing import EXCLUDED_COLUMNS, FEATURE_COLUMNS, TARGET_COLUMN

QUIET = {"log": lambda *a, **k: None, "perm_repeats_cv": 2, "perm_repeats_test": 2}


@pytest.fixture(scope="module")
def data() -> tuple[pd.DataFrame, pd.DataFrame]:
    return tr.load_split()


@pytest.fixture(scope="module")
def quick_result(data):
    train_df, test_df = data
    return tr.run_training(train_df, test_df, gbr_grid=QUICK_GBR_GRID, **QUIET)


def _all_finite(obj) -> bool:
    if isinstance(obj, dict):
        return all(_all_finite(v) for v in obj.values())
    if isinstance(obj, (list, tuple)):
        return all(_all_finite(v) for v in obj)
    if isinstance(obj, float):
        return math.isfinite(obj)
    return True


# ---------------------------------------------------------------------------
# Reproducibilidad
# ---------------------------------------------------------------------------
def test_training_is_reproducible(data, quick_result) -> None:
    train_df, test_df = data
    again = tr.run_training(train_df, test_df, gbr_grid=QUICK_GBR_GRID, **QUIET)
    X = test_df[quick_result.features]
    np.testing.assert_array_equal(quick_result.model.predict(X), again.model.predict(X))
    for v in VARIANTS:
        a = quick_result.report["cv"]["variants"][v]["gradient_boosting_regressor"]["cv"]["per_fold"]
        b = again.report["cv"]["variants"][v]["gradient_boosting_regressor"]["cv"]["per_fold"]
        assert a == b


def test_gbr_cv_is_reproducible(data) -> None:
    train_df, _ = data
    splits = tr.make_cv_splits(train_df)
    X, y = train_df[VARIANTS["B"]], train_df[TARGET_COLUMN]
    params = {k: v[0] for k, v in QUICK_GBR_GRID.items()}
    (cv1, oof1), (cv2, oof2) = (tr.cross_validate_model("gradient_boosting_regressor", params, X, y, splits)
                                for _ in range(2))
    np.testing.assert_array_equal(oof1, oof2)
    assert cv1 == cv2
    assert not np.isnan(oof1).any()  # cada fila se predice exactamente una vez fuera de fold


# ---------------------------------------------------------------------------
# Validación cruzada
# ---------------------------------------------------------------------------
def test_cv_folds_have_no_shared_students(data, quick_result) -> None:
    train_df, _ = data
    assert len(quick_result.splits) == tr.N_SPLITS
    seen_val = []
    for fit_idx, val_idx in quick_result.splits:
        fit_s = set(train_df["student_id"].iloc[fit_idx])
        val_s = set(train_df["student_id"].iloc[val_idx])
        assert fit_s.isdisjoint(val_s)
        seen_val.extend(val_idx)
    assert sorted(seen_val) == list(range(len(train_df)))
    assert all(f["shared_students"] == 0 for f in quick_result.report["cv"]["splits"])


def test_all_models_and_variants_use_the_same_splits(data, monkeypatch) -> None:
    train_df, test_df = data
    recorded = []
    original = tr.cross_validate_model

    def spy(algorithm_id, params, X, y, splits, seed=tr.SEED):
        recorded.append((algorithm_id, tuple(X.columns), splits))
        return original(algorithm_id, params, X, y, splits, seed)

    monkeypatch.setattr(tr, "cross_validate_model", spy)
    result = tr.run_training(train_df, test_df, gbr_grid=QUICK_GBR_GRID, **QUIET)
    algos = {a for a, _, _ in recorded}
    variants = {cols for _, cols, _ in recorded}
    assert algos == {"dummy_median", "linear_regression", "gradient_boosting_regressor"}
    assert len(variants) == 2
    for _, _, splits in recorded:
        assert splits is result.splits  # el mismo objeto, calculado una sola vez
    expected = tr.make_cv_splits(train_df)
    for (a_tr, a_va), (b_tr, b_va) in zip(result.splits, expected):
        np.testing.assert_array_equal(a_tr, b_tr)
        np.testing.assert_array_equal(a_va, b_va)


# ---------------------------------------------------------------------------
# Features
# ---------------------------------------------------------------------------
def test_variant_features_are_safe() -> None:
    forbidden = set(EXCLUDED_COLUMNS) | {TARGET_COLUMN, "profile", "student_id", "session_id"}
    assert VARIANTS["A"] == FEATURE_COLUMNS
    assert RANKING_FEATURE not in VARIANTS["B"]
    assert set(VARIANTS["B"]) == set(FEATURE_COLUMNS) - {RANKING_FEATURE}
    for feats in VARIANTS.values():
        assert not forbidden & set(feats)
    with pytest.raises(ValueError):
        assert_safe_features([*VARIANTS["B"], "profile"])
    with pytest.raises(ValueError):
        assert_safe_features([*VARIANTS["B"], TARGET_COLUMN])


def test_trained_model_features_are_safe(quick_result) -> None:
    meta = quick_result.metadata
    forbidden = set(EXCLUDED_COLUMNS) | {TARGET_COLUMN, "profile"}
    assert not forbidden & set(meta["features"])
    assert meta["features"] == VARIANTS[quick_result.report["selection"]["chosen_variant"]]
    if quick_result.report["selection"]["chosen_variant"] == "B":
        assert RANKING_FEATURE in meta["excluded_features"]
    assert {"student_id", "session_id", "profile"} <= set(meta["excluded_features"])
    assert list(quick_result.model.feature_names_in_) == meta["features"]


# ---------------------------------------------------------------------------
# Regla A/B
# ---------------------------------------------------------------------------
def _fake_variant(maes: list[float]) -> dict:
    per_fold = [{"mae": m} for m in maes]
    entry = {"params": {}, "cv": {"per_fold": per_fold, "mean": {"mae": float(np.mean(maes))}}}
    return {a: entry for a in ("dummy_median", "linear_regression", "gradient_boosting_regressor")}


@pytest.mark.parametrize(
    ("maes_a", "maes_b", "expected"),
    [
        ([0.80, 0.82, 0.79, 0.81, 0.80], [1.00, 1.01, 0.99, 1.02, 1.00], "A"),  # mejora clara y estable
        ([0.99, 1.00, 0.99, 1.01, 1.00], [1.00, 1.00, 1.00, 1.00, 1.00], "B"),  # < 2 %
        ([0.80, 1.20, 0.80, 1.15, 0.85], [1.00, 1.00, 1.00, 1.00, 1.00], "B"),  # mejora < 1 desv.
        ([1.05, 1.05, 1.05, 1.05, 1.05], [1.00, 1.00, 1.00, 1.00, 1.00], "B"),  # A peor
    ],
)
def test_ranking_decision_rule(maes_a, maes_b, expected) -> None:
    decision = tr.decide_ranking_variant({"A": _fake_variant(maes_a), "B": _fake_variant(maes_b)})
    assert decision["chosen_variant"] == expected
    assert len(decision["paired_best_models"]["diff_A_minus_B_per_fold"]) == 5


# ---------------------------------------------------------------------------
# Reporte y metadatos
# ---------------------------------------------------------------------------
def test_report_is_generated_with_real_metrics(quick_result, tmp_path: Path) -> None:
    base = tmp_path / "adaptive_training_report"
    tr.save_outputs(quick_result, tmp_path / "m.joblib", tmp_path / "m.json", base)
    report = json.loads(base.with_suffix(".json").read_text(encoding="utf-8"))
    s = report["summary"]
    for key in ("chosen_model", "cv_mae", "test_raw", "test_clipped", "baseline", "ranking_percentile_decision"):
        assert key in s
    for block in (s["cv_mae"], s["test_raw"], s["test_clipped"], s["baseline"]["cv_mae"]):
        assert _all_finite(block)
    assert s["cv_mae"]["mean"] > 0 and s["test_raw"]["mae"] > 0
    assert _all_finite(report["test"]) and _all_finite(report["cv"])
    for name in ("1-2", "3-5", "6-10"):
        assert report["test"]["segments"]["by_target_bin"][name]["n"] > 0
    assert sum(v["n"] for v in report["test"]["segments"]["by_profile"].values()) == report["test"]["n_rows"]
    md = base.with_suffix(".md").read_text(encoding="utf-8")
    assert "DATOS SINTÉTICOS" in md and "ranking_percentile" in md


def test_chosen_model_not_worse_than_dummy_in_cv(quick_result) -> None:
    s = quick_result.report["summary"]
    assert s["sanity_chosen_cv_mae_le_dummy"], "El modelo elegido es peor que el Dummy en CV"
    assert s["cv_mae"]["mean"] <= s["baseline"]["cv_mae"]["mean"]


def test_metadata_has_contract_keys(quick_result) -> None:
    meta = quick_result.metadata
    required = {
        "name", "version", "algorithm", "algorithm_id", "hyperparameters", "features", "target", "trained_at",
        "seed", "dependencies", "datasets", "metrics", "data_provenance", "limitations", "all_input_features",
        "excluded_features", "target_range", "target_censoring", "prediction_clipping",
        "ranking_percentile_decision", "trained_on_synthetic_data",
    }
    assert required <= set(meta)
    assert meta["version"] == "1.0.0"
    assert meta["prediction_clipping"] == {"min": 1, "max": 10}
    assert meta["target_range"] == [1, 10]
    assert meta["trained_on_synthetic_data"] is True
    assert meta["all_input_features"] == FEATURE_COLUMNS
    assert set(meta["datasets"]) == {"student_performance.csv", "processed/train.csv", "processed/test.csv"}
    assert len(meta["limitations"]) >= 5
