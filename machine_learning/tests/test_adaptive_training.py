"""Tests del entrenamiento del motor adaptativo v2 (Fase 3.1).

Usan el grid mínimo (``QUICK_GBR_GRID_V2``) para ser rápidos. No fijan métricas mínimas
más allá de la cordura (el elegido no es peor que los Dummy en RMSE de CV).
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sklearn.dummy import DummyRegressor

from machine_learning.adaptive_model import evaluate as ev
from machine_learning.adaptive_model import train as tr
from machine_learning.adaptive_model.models import (
    MODEL_VERSION,
    QUICK_GBR_GRID_V2,
    RANKING_FEATURE,
    V2_FEATURES,
    WEIGHT_SCHEMES,
    regression_metrics,
    sample_weights,
)
from machine_learning.adaptive_model.preprocessing import EXCLUDED_COLUMNS, FEATURE_COLUMNS, TARGET_COLUMN

QUIET = {"log": lambda *a, **k: None, "perm_repeats_cv": 2, "perm_repeats_test": 2}


@pytest.fixture(scope="module")
def data() -> tuple[pd.DataFrame, pd.DataFrame]:
    return tr.load_split()


@pytest.fixture(scope="module")
def quick_result(data):
    return tr.run_training(*data, gbr_grid=QUICK_GBR_GRID_V2, **QUIET)


def _all_finite(obj) -> bool:
    if isinstance(obj, dict):
        return all(_all_finite(v) for v in obj.values())
    if isinstance(obj, (list, tuple)):
        return all(_all_finite(v) for v in obj)
    if isinstance(obj, float):
        return math.isfinite(obj)
    return True


# ---------------------------------------------------------------------------
# Reproducibilidad y particiones
# ---------------------------------------------------------------------------
def test_training_is_reproducible(data, quick_result) -> None:
    again = tr.run_training(*data, gbr_grid=QUICK_GBR_GRID_V2, **QUIET)
    X = data[1][quick_result.features]
    np.testing.assert_array_equal(quick_result.model.predict(X), again.model.predict(X))
    assert quick_result.report["cv"]["all_candidates"] == again.report["cv"]["all_candidates"]


def test_parallel_cv_equals_sequential(data) -> None:
    train_df, _ = data
    X, y = train_df[V2_FEATURES], train_df[TARGET_COLUMN]
    splits = tr.make_cv_splits(train_df)
    cands = tr.candidate_list(QUICK_GBR_GRID_V2)[:5]
    seq = tr.run_cv(cands, X, y, splits, n_jobs=1)
    par = tr.run_cv(cands, X, y, splits, n_jobs=2)
    for a, b in zip(seq, par):
        np.testing.assert_array_equal(a["oof"], b["oof"])


def test_cv_folds_have_no_shared_students(data, quick_result) -> None:
    train_df, _ = data
    assert len(quick_result.splits) == tr.N_SPLITS
    seen = []
    for fit_idx, val_idx in quick_result.splits:
        assert set(train_df["student_id"].iloc[fit_idx]).isdisjoint(train_df["student_id"].iloc[val_idx])
        seen.extend(val_idx)
    assert sorted(seen) == list(range(len(train_df)))
    assert all(f["shared_students"] == 0 for f in quick_result.report["cv"]["splits"])


def test_train_and_test_share_no_student(data) -> None:
    train_df, test_df = data
    assert set(train_df["student_id"]).isdisjoint(test_df["student_id"])


def test_candidates_cover_losses_and_weights() -> None:
    cands = tr.candidate_list(QUICK_GBR_GRID_V2)
    assert {c["algorithm_id"] for c in cands if c["kind"] == "baseline"} == {
        "dummy_median", "dummy_mean", "linear_regression"}
    gbr = [c for c in cands if c["kind"] == "gbr"]
    assert {(c["params"]["loss"], c["weights"]) for c in gbr} == {
        (loss, w) for loss in ("squared_error", "huber") for w in WEIGHT_SCHEMES}


# ---------------------------------------------------------------------------
# Pesos: solo en fit; evaluación sin ponderar
# ---------------------------------------------------------------------------
def test_sample_weight_schemes() -> None:
    y = np.array([1, 2, 5, 6, 10])
    assert sample_weights(y, "uniform") is None
    np.testing.assert_array_equal(sample_weights(y, "hard_x2"), [1, 1, 1, 2, 2])
    np.testing.assert_array_equal(sample_weights(y, "hard_x1.5"), [1, 1, 1, 1.5, 1.5])
    np.testing.assert_allclose(sample_weights(y, "sqrt_y"), np.sqrt(y))
    with pytest.raises(ValueError):
        sample_weights(y, "otro")


FIT_CALLS: list = []
PREDICT_CALLS: list = []


class SpyRegressor(DummyRegressor):
    def fit(self, X, y, sample_weight=None):
        FIT_CALLS.append(None if sample_weight is None else np.asarray(sample_weight).copy())
        return super().fit(X, y, sample_weight=sample_weight)

    def predict(self, X, *args, **kwargs):  # predict no acepta pesos
        PREDICT_CALLS.append(len(X))
        return super().predict(X)


def test_weights_only_in_fit_and_metrics_unweighted(data, monkeypatch) -> None:
    train_df, _ = data
    FIT_CALLS.clear()
    PREDICT_CALLS.clear()
    monkeypatch.setattr(tr, "build_model", lambda *a, **k: SpyRegressor(strategy="mean"))
    X, y = train_df[V2_FEATURES], train_df[TARGET_COLUMN]
    splits = tr.make_cv_splits(train_df)
    entry = {"name": "spy", "algorithm_id": "spy", "params": {}, "weights": "hard_x2", "kind": "gbr"}
    cv, oof = tr.cross_validate_candidate(entry, X, y, splits)
    assert len(FIT_CALLS) == tr.N_SPLITS and len(PREDICT_CALLS) == tr.N_SPLITS
    for (fit_idx, _), w in zip(splits, FIT_CALLS):
        np.testing.assert_array_equal(w, np.where(y.iloc[fit_idx] >= 6, 2.0, 1.0))
    # Métricas por fold = métricas NO ponderadas de las predicciones fuera de fold
    for (_, val_idx), fold in zip(splits, cv["per_fold"]):
        assert fold == regression_metrics(y.iloc[val_idx], oof[val_idx])
    # Con pesos, la media ponderada sube: la predicción constante supera a la media sin pesos
    assert oof.mean() > y.mean()

    FIT_CALLS.clear()
    tr.cross_validate_candidate(dict(entry, weights="uniform"), X, y, splits)
    assert all(w is None for w in FIT_CALLS)


# ---------------------------------------------------------------------------
# Métricas por segmento y selección
# ---------------------------------------------------------------------------
def test_segment_metrics_small_case() -> None:
    y = [1, 2, 3, 5, 6, 10]
    p = [2, 2, 3, 3, 4, 7]
    seg = ev.segment_metrics(y, p)
    assert seg["1-2"] == {"n": 2, "mae": 0.5, "rmse": pytest.approx(math.sqrt(0.5)), "bias": 0.5,
                          "share_underestimated": 0.0, "mean_true": 1.5, "mean_pred": 2.0}
    assert seg["3-5"]["n"] == 2 and seg["3-5"]["mae"] == 1.0 and seg["3-5"]["bias"] == -1.0
    assert seg["3-5"]["share_underestimated"] == 0.5
    assert seg["6-10"]["mae"] == 2.5 and seg["6-10"]["rmse"] == pytest.approx(math.sqrt(6.5))
    assert seg["6-10"]["bias"] == -2.5 and seg["6-10"]["share_underestimated"] == 1.0
    assert seg["6-10"]["mean_true"] == 8.0 and seg["6-10"]["mean_pred"] == 5.5
    empty = ev.segment_metrics([1, 1], [1, 1])["6-10"]
    assert empty["n"] == 0 and empty["mae"] is None


def _fake(name, kind, weights, rmse, mae, seg12, algo="gradient_boosting_regressor"):
    return {"name": name, "kind": kind, "weights": weights, "algorithm_id": algo, "params": {},
            "cv": {"mean": {"rmse": rmse, "mae": mae}}, "segments_oof": {"1-2": {"mae": seg12}}}


def test_selection_rule() -> None:
    results = [
        _fake("dummy_median", "baseline", "uniform", 1.0, 0.5, 0.1, "dummy_median"),  # nunca candidato
        _fake("u1", "gbr", "uniform", 1.50, 1.00, 0.80),
        _fake("u2", "gbr", "uniform", 1.55, 0.95, 0.70),
        _fake("w_ok", "gbr", "hard_x2", 1.48, 1.04, 0.95),       # MAE +4 %, 1-2 +18.75 %: elegible y mejor
        _fake("w_mae", "gbr", "hard_x3", 1.40, 1.06, 0.85),      # MAE +6 %: no elegible
        _fake("w_seg", "gbr", "sqrt_y", 1.41, 1.00, 1.01),       # 1-2 +26 %: no elegible
    ]
    sel = tr.select(results)
    assert sel["reference_best_uniform_gbr"] == "u1"
    assert sel["chosen"] == "w_ok"
    assert sel["best_rmse_ignoring_constraints"]["name"] == "w_mae"
    assert sel["constraints_changed_choice"] is True
    assert "dummy_median" not in {t["name"] for t in sel["trace"]}


def test_cv_segments_are_computed_from_oof(data, quick_result) -> None:
    train_df, _ = data
    s = quick_result.report["summary"]["cv_segments_oof"]
    assert sum(v["n"] for v in s.values()) == len(train_df)
    assert s["6-10"]["n"] == int((train_df[TARGET_COLUMN] >= 6).sum())


# ---------------------------------------------------------------------------
# Features, reporte y metadatos
# ---------------------------------------------------------------------------
def test_v2_features_are_safe(quick_result) -> None:
    meta = quick_result.metadata
    assert meta["features"] == V2_FEATURES
    assert RANKING_FEATURE not in meta["features"] and RANKING_FEATURE in meta["excluded_features"]
    assert not (set(EXCLUDED_COLUMNS) | {TARGET_COLUMN, "profile"}) & set(meta["features"])
    assert list(quick_result.model.feature_names_in_) == meta["features"]


def test_report_and_outputs(quick_result, tmp_path: Path) -> None:
    base = tmp_path / "adaptive_training_report"
    full = tr.save_outputs(quick_result, tmp_path / "m.joblib", tmp_path / "m.json", base)
    assert len(full["artifact"]["sha256"]) == 64
    report = json.loads(base.with_suffix(".json").read_text(encoding="utf-8"))
    assert report["schema"] == ev.REPORT_SCHEMA
    s = report["summary"]
    for key in ("chosen_model", "cv", "baselines_cv", "test_clipped", "test_segments", "cv_segments_oof",
                "sample_weighting", "selection_rule", "artifact"):
        assert key in s
    assert set(s["baselines_cv"]) == {"dummy_median", "dummy_mean", "linear_regression"}
    assert _all_finite(s["cv"]) and _all_finite(report["test"]["chosen"]["metrics"])
    for name in ("1-2", "3-5", "6-10"):
        assert report["test"]["chosen"]["segments"][name]["n"] > 0
    md = base.with_suffix(".md").read_text(encoding="utf-8")
    assert "DATOS SINTÉTICOS" in md and "Regla de selección" in md


def test_chosen_model_not_worse_than_dummies_in_cv(quick_result) -> None:
    s = quick_result.report["summary"]
    for name in ("dummy_median", "dummy_mean"):
        assert s["cv"]["rmse"]["mean"] <= s["baselines_cv"][name]["rmse"]["mean"]


def test_metadata_has_contract_keys(quick_result) -> None:
    meta = quick_result.metadata
    required = {
        "name", "version", "algorithm", "algorithm_id", "hyperparameters", "features", "target", "trained_at",
        "seed", "dependencies", "datasets", "metrics", "data_provenance", "limitations", "all_input_features",
        "excluded_features", "target_range", "target_censoring", "prediction_clipping", "sample_weighting",
        "selection_rule", "trained_on_synthetic_data", "is_synthetic",
    }
    assert required <= set(meta)
    assert meta["version"] == MODEL_VERSION == "2.0.0"
    assert meta["prediction_clipping"] == {"min": 1, "max": 10}
    assert meta["trained_on_synthetic_data"] is True and meta["is_synthetic"] is True
    assert meta["all_input_features"] == FEATURE_COLUMNS
    assert set(meta["datasets"]) == {"student_performance.csv", "processed/train.csv", "processed/test.csv"}
    assert meta["sample_weighting"]["scheme"] in WEIGHT_SCHEMES


def test_default_outputs_are_versioned() -> None:
    """train escribe en versions/adaptive/<version>/, nunca en la raíz."""
    from machine_learning.common.paths import REPORTS_DIR, TRAINED_MODELS_DIR

    base = ev.training_report_base("2.0.0")
    assert base.parent == REPORTS_DIR / "versions" / "adaptive" / "2.0.0"
    mp, md = tr.model_paths("adaptive", "2.0.0")
    assert mp.parent == md.parent == TRAINED_MODELS_DIR / "versions" / "adaptive" / "2.0.0"


def test_cli_refuses_to_retrain_v1() -> None:
    with pytest.raises(SystemExit):
        tr.main(["--version", "1.0.0"])
