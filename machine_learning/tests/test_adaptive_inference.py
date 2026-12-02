"""Tests de ``AdaptivePredictor`` (contrato de la Fase 3, sin cambios en la 3.1) y de la persistencia (v2)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from machine_learning.adaptive_model import train as tr
from machine_learning.adaptive_model.inference import AdaptivePredictor
from machine_learning.adaptive_model.models import MODEL_VERSION, QUICK_GBR_GRID_V2, build_model, clip_predictions
from machine_learning.adaptive_model.preprocessing import FEATURE_COLUMNS, TARGET_COLUMN
from machine_learning.common.artifacts import ArtifactError, save_artifact

CONTRACT_KEYS = {
    "predicted_attempts", "raw_prediction", "clipped", "model", "model_version",
    "features_used", "ignored_features", "trained_on_synthetic_data",
}
QUIET = {"log": lambda *a, **k: None, "perm_repeats_cv": 2, "perm_repeats_test": 2}


@pytest.fixture(scope="module")
def data() -> tuple[pd.DataFrame, pd.DataFrame]:
    return tr.load_split()


@pytest.fixture(scope="module")
def quick_result(data):
    return tr.run_training(*data, gbr_grid=QUICK_GBR_GRID_V2, **QUIET)


@pytest.fixture(scope="module")
def gbr_artifact(data, quick_result, tmp_path_factory) -> tuple[Path, Path, object]:
    """Artefacto con un GBR real (independiente de qué modelo gane con el grid mínimo)."""
    train_df, _ = data
    feats = quick_result.metadata["features"]
    params = {k: v[0] for k, v in QUICK_GBR_GRID_V2.items()}
    model = build_model("gradient_boosting_regressor", params).fit(train_df[feats], train_df[TARGET_COLUMN])
    meta = dict(quick_result.metadata, algorithm="GradientBoostingRegressor",
                algorithm_id="gradient_boosting_regressor", hyperparameters=params)
    d = tmp_path_factory.mktemp("gbr")
    save_artifact(model, d / "m.joblib", meta, d / "m.json")
    return d / "m.joblib", d / "m.json", model


@pytest.fixture()
def predictor(gbr_artifact) -> AdaptivePredictor:
    model_path, meta_path, _ = gbr_artifact
    return AdaptivePredictor.from_files(model_path, meta_path)


def _row(df: pd.DataFrame, i: int = 0) -> dict[str, float]:
    return {c: float(df[c].iloc[i]) for c in FEATURE_COLUMNS}


# ---------------------------------------------------------------------------
# Persistencia
# ---------------------------------------------------------------------------
def test_predictions_identical_after_save_and_load(data, quick_result, tmp_path: Path) -> None:
    _, test_df = data
    tr.save_outputs(quick_result, tmp_path / "m.joblib", tmp_path / "m.json", tmp_path / "rep")
    loaded = AdaptivePredictor.from_files(tmp_path / "m.joblib", tmp_path / "m.json")
    X = test_df[quick_result.features]
    np.testing.assert_array_equal(quick_result.model.predict(X), loaded.model.predict(X))
    for i in range(10):
        out = loaded.predict(_row(test_df, i))
        assert out["raw_prediction"] == float(quick_result.model.predict(X.iloc[[i]])[0])


def test_gbr_predictions_identical_after_save_and_load(data, gbr_artifact, predictor) -> None:
    _, test_df = data
    _, _, model = gbr_artifact
    X = test_df[predictor.feature_names]
    np.testing.assert_array_equal(model.predict(X), predictor.model.predict(X))
    assert predictor.metadata["algorithm_id"] == "gradient_boosting_regressor"


# ---------------------------------------------------------------------------
# Forma y validez de la predicción
# ---------------------------------------------------------------------------
def test_predict_returns_contract_shape(data, predictor) -> None:
    _, test_df = data
    out = predictor.predict(_row(test_df))
    assert set(out) == CONTRACT_KEYS
    assert out["model"] == "gradient_boosting_regressor"
    assert out["model_version"] == predictor.version == MODEL_VERSION
    assert out["features_used"] == predictor.feature_names == predictor.metadata["features"]
    assert out["trained_on_synthetic_data"] is True


def test_predictions_are_finite_in_range_and_coherent(data, predictor) -> None:
    _, test_df = data
    for i in range(len(test_df)):
        out = predictor.predict(_row(test_df, i))
        assert math.isfinite(out["predicted_attempts"]) and math.isfinite(out["raw_prediction"])
        assert 1 <= out["predicted_attempts"] <= 10
        assert out["predicted_attempts"] == float(clip_predictions([out["raw_prediction"]])[0])
        assert out["clipped"] == (out["raw_prediction"] != out["predicted_attempts"])


def test_extreme_raw_prediction_is_clipped(data, quick_result, tmp_path: Path) -> None:
    """Un modelo lineal con entradas extremas (pero finitas) sale de [1, 10]: se recorta."""
    train_df, _ = data
    feats = quick_result.metadata["features"]
    lr = build_model("linear_regression").fit(train_df[feats], train_df[TARGET_COLUMN])
    meta = dict(quick_result.metadata, algorithm="LinearRegression", algorithm_id="linear_regression",
                hyperparameters={})
    save_artifact(lr, tmp_path / "lr.joblib", meta, tmp_path / "lr.json")
    pred = AdaptivePredictor.from_files(tmp_path / "lr.joblib", tmp_path / "lr.json")
    base = _row(train_df)
    seen = set()
    for value in (1e4, -1e4):
        out = pred.predict(dict(base, average_attempts=value))
        assert out["clipped"] is True
        assert out["predicted_attempts"] in (1.0, 10.0)
        assert out["raw_prediction"] != out["predicted_attempts"]
        seen.add(out["predicted_attempts"])
    assert seen == {1.0, 10.0}


# ---------------------------------------------------------------------------
# Errores de entrada
# ---------------------------------------------------------------------------
def test_missing_feature_raises(data, predictor) -> None:
    _, test_df = data
    row = _row(test_df)
    del row["accuracy"]
    with pytest.raises(ValueError, match="accuracy"):
        predictor.predict(row)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf"), np.nan])
def test_non_finite_value_raises(data, predictor, bad) -> None:
    _, test_df = data
    with pytest.raises(ValueError, match="finito"):
        predictor.predict(dict(_row(test_df), difficulty=bad))


@pytest.mark.parametrize("bad", ["3", None, True])
def test_non_numeric_value_raises(data, predictor, bad) -> None:
    _, test_df = data
    with pytest.raises(ValueError):
        predictor.predict(dict(_row(test_df), accuracy=bad))


def test_extra_keys_are_ignored_and_reported(data, predictor) -> None:
    _, test_df = data
    row = dict(_row(test_df), foo=123, zzz=float("nan"))
    out = predictor.predict(row)
    expected_ignored = sorted(set(row) - set(predictor.feature_names))
    assert out["ignored_features"] == expected_ignored
    assert "foo" in out["ignored_features"]
    if "ranking_percentile" not in predictor.feature_names:
        assert "ranking_percentile" in out["ignored_features"]
    # las claves ignoradas no afectan a la predicción
    assert out["raw_prediction"] == predictor.predict(_row(test_df))["raw_prediction"]


# ---------------------------------------------------------------------------
# Artefactos alterados o incompatibles
# ---------------------------------------------------------------------------
def _copy_artifact(gbr_artifact, tmp_path: Path) -> tuple[Path, Path]:
    model_path, meta_path, _ = gbr_artifact
    m, j = tmp_path / "m.joblib", tmp_path / "m.json"
    m.write_bytes(model_path.read_bytes())
    j.write_text(meta_path.read_text(encoding="utf-8"), encoding="utf-8")
    return m, j


def test_tampered_model_raises(gbr_artifact, tmp_path: Path) -> None:
    m, j = _copy_artifact(gbr_artifact, tmp_path)
    m.write_bytes(m.read_bytes() + b"x")
    with pytest.raises(ArtifactError, match="model_hash_mismatch"):
        AdaptivePredictor.from_files(m, j)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda meta: meta.pop("features"),
        lambda meta: meta.pop("algorithm_id"),
        lambda meta: meta.pop("prediction_clipping"),
        lambda meta: meta.__setitem__("features", ["missions_completed"]),  # no coincide con el modelo
        lambda meta: meta.__setitem__("features", ["profile", "student_id"]),
        lambda meta: meta.__setitem__("trained_on_synthetic_data", False),
    ],
)
def test_incompatible_metadata_raises(gbr_artifact, tmp_path: Path, mutate) -> None:
    m, j = _copy_artifact(gbr_artifact, tmp_path)
    meta = json.loads(j.read_text(encoding="utf-8"))
    mutate(meta)
    j.write_text(json.dumps(meta), encoding="utf-8")  # el hash del joblib sigue siendo válido
    with pytest.raises(ArtifactError, match="model_incompatible"):
        AdaptivePredictor.from_files(m, j)


def test_missing_files_raise(tmp_path: Path) -> None:
    with pytest.raises(ArtifactError):
        AdaptivePredictor.from_files(tmp_path / "none.joblib", tmp_path / "none.json")


# ---------------------------------------------------------------------------
# Versiones archivadas (v1 y v2): carga con hash y contrato sin cambios
# ---------------------------------------------------------------------------
from machine_learning.common.model_versions import model_paths  # noqa: E402
from machine_learning.common.paths import ADAPTIVE_V1_DATA_DIR  # noqa: E402


def _archived(version: str) -> tuple[Path, Path]:
    mp, md = model_paths("adaptive", version)
    if not (mp.is_file() and md.is_file()):
        pytest.skip(f"artefacto adaptativo {version} no disponible (ignorado por Git)")
    return mp, md


@pytest.mark.parametrize("version", ["1.0.0", "2.0.0"])
def test_archived_versions_load_with_hash_and_keep_contract(version: str, data) -> None:
    mp, md = _archived(version)
    pred = AdaptivePredictor.from_files(mp, md)
    assert pred.version == version
    assert "ranking_percentile" not in pred.feature_names
    for df in (data[1], pd.read_csv(ADAPTIVE_V1_DATA_DIR / "processed" / "test.csv")):
        for i in range(0, len(df), 7):
            out = pred.predict(_row(df, i))  # _row incluye ranking_percentile: se acepta e ignora
            assert set(out) == CONTRACT_KEYS
            assert 1 <= out["predicted_attempts"] <= 10 and math.isfinite(out["raw_prediction"])
            assert "ranking_percentile" in out["ignored_features"]
            assert out["model_version"] == version


def test_v2_artifact_metadata(data) -> None:
    mp, md = _archived("2.0.0")
    pred = AdaptivePredictor.from_files(mp, md)
    meta = pred.metadata
    assert meta["is_synthetic"] is True and meta["trained_on_synthetic_data"] is True
    assert meta["sample_weighting"]["applied"].startswith("solo en fit")
    assert len(meta["artifact"]["sha256"]) == 64


def test_v2_tampered_copy_is_rejected(tmp_path: Path) -> None:
    mp, md = _archived("2.0.0")
    m, j = tmp_path / "m.joblib", tmp_path / "m.json"
    m.write_bytes(mp.read_bytes() + b"x")
    j.write_text(md.read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(ArtifactError, match="model_hash_mismatch"):
        AdaptivePredictor.from_files(m, j)
