"""Definiciones compartidas del motor adaptativo (Fase 3 y Fase 3.1, versión 2.0.0).

Catálogo de algoritmos, variantes de features, métricas y recorte de predicciones.
Lo usan ``train.py``, ``evaluate.py`` e ``inference.py``; no lee ni escribe datos.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import (
    mean_absolute_error,
    median_absolute_error,
    r2_score,
    root_mean_squared_error,
)

from machine_learning.adaptive_model.preprocessing import EXCLUDED_COLUMNS, FEATURE_COLUMNS, TARGET_COLUMN

SEED = 42
MODEL_NAME = "rootquest_adaptive_attempts_regressor"
MODEL_VERSION = "2.0.0"  # versión que entrena train.py por defecto (Fase 3.1)
TARGET_MIN, TARGET_MAX = 1, 10
GROUP_COLUMN = "student_id"
PROFILE_COLUMN = "profile"  # SOLO para análisis por segmentos; nunca es feature.

# ---------------------------------------------------------------------------
# Variantes de features
# ---------------------------------------------------------------------------
RANKING_FEATURE = "ranking_percentile"
VARIANTS: dict[str, list[str]] = {
    "A": list(FEATURE_COLUMNS),
    "B": [c for c in FEATURE_COLUMNS if c != RANKING_FEATURE],
}
VARIANT_DESCRIPTIONS = {
    "A": "8 features (incluye ranking_percentile)",
    "B": "7 features (sin ranking_percentile)",
}
RANKING_EXCLUSION_REASON = (
    "Variante B elegida: ranking_percentile no mejora el MAE en CV de forma clara "
    "(regla: mejora media >= 1 desviación estándar entre folds y >= 2 %). Excluirla evita el "
    "ciclo de retroalimentación ranking -> recompensas -> ranking -> predicción."
)

# ---------------------------------------------------------------------------
# Algoritmos
# ---------------------------------------------------------------------------
ALGORITHMS: dict[str, str] = {
    "dummy_median": "DummyRegressor (mediana)",
    "dummy_mean": "DummyRegressor (media)",
    "linear_regression": "LinearRegression",
    "gradient_boosting_regressor": "GradientBoostingRegressor",
}

# Grid de GBR: 2 x 2 x 2 x 2 x 3 = 48 combinaciones.
GBR_GRID: dict[str, list[Any]] = {
    "n_estimators": [100, 300],
    "learning_rate": [0.03, 0.1],
    "max_depth": [2, 3],
    "min_samples_leaf": [5, 20],
    "loss": ["squared_error", "absolute_error", "huber"],
}
# Grid mínimo para tests rápidos.
QUICK_GBR_GRID: dict[str, list[Any]] = {
    "n_estimators": [50],
    "learning_rate": [0.1],
    "max_depth": [2],
    "min_samples_leaf": [20],
    "loss": ["squared_error"],
}


# ---------------------------------------------------------------------------
# Versión 2.0.0 (Fase 3.1)
# ---------------------------------------------------------------------------
V2_FEATURES: list[str] = list(VARIANTS["B"])  # 7 features; ranking_percentile sigue EXCLUIDA
BASELINES_V2: tuple[str, ...] = ("dummy_median", "dummy_mean", "linear_regression")
GBR_LOSSES_V2: tuple[str, ...] = ("squared_error", "huber")
# Grid por loss y esquema de pesos: 2 x 2 x 2 x 2 = 16 combinaciones (subsample fijo 0.8).
GBR_GRID_V2: dict[str, list[Any]] = {
    "n_estimators": [200, 500],
    "learning_rate": [0.03, 0.1],
    "max_depth": [2, 3],
    "min_samples_leaf": [10, 40],
    "subsample": [0.8],
}
QUICK_GBR_GRID_V2: dict[str, list[Any]] = {
    "n_estimators": [40],
    "learning_rate": [0.1],
    "max_depth": [2],
    "min_samples_leaf": [20],
    "subsample": [0.8],
}
# Ponderación de casos difíciles: SOLO en fit (sample_weight). La evaluación nunca se pondera.
WEIGHT_SCHEMES: dict[str, str] = {
    "uniform": "w = 1 para todas las filas",
    "hard_x1.5": "w = 1 si y <= 5; w = 1.5 si y >= 6",
    "hard_x2": "w = 1 si y <= 5; w = 2 si y >= 6",
    "hard_x3": "w = 1 si y <= 5; w = 3 si y >= 6",
    "sqrt_y": "w = sqrt(y) (proporcional suavizado: 1 -> 1, 4 -> 2, 9 -> 3)",
}
HARD_THRESHOLD = 6


def sample_weights(y: Any, scheme: str) -> np.ndarray | None:
    """Pesos por fila para ``fit``. ``None`` = uniforme (sin sample_weight)."""
    y = np.asarray(y, dtype=float)
    if scheme == "uniform":
        return None
    if scheme.startswith("hard_x"):
        factor = float(scheme.removeprefix("hard_x"))
        return np.where(y >= HARD_THRESHOLD, factor, 1.0)
    if scheme == "sqrt_y":
        return np.sqrt(y)
    raise ValueError(f"esquema de pesos desconocido: {scheme}")


def build_model(algorithm_id: str, params: dict[str, Any] | None = None, seed: int = SEED):
    """Crea un estimador sin ajustar a partir de su ``algorithm_id``."""
    params = dict(params or {})
    if algorithm_id == "dummy_median":
        return DummyRegressor(strategy="median")
    if algorithm_id == "dummy_mean":
        return DummyRegressor(strategy="mean")
    if algorithm_id == "linear_regression":
        return LinearRegression(**params)
    if algorithm_id == "gradient_boosting_regressor":
        return GradientBoostingRegressor(random_state=seed, **params)
    raise ValueError(f"algorithm_id desconocido: {algorithm_id}")


def assert_safe_features(features: list[str]) -> None:
    """Ninguna feature puede ser un id, el perfil latente o el objetivo."""
    forbidden = (set(EXCLUDED_COLUMNS) | {TARGET_COLUMN, PROFILE_COLUMN}) & set(features)
    if forbidden:
        raise ValueError(f"Columnas prohibidas como features: {sorted(forbidden)}")
    unknown = set(features) - set(FEATURE_COLUMNS)
    if unknown:
        raise ValueError(f"Features desconocidas: {sorted(unknown)}")


# ---------------------------------------------------------------------------
# Métricas
# ---------------------------------------------------------------------------
def clip_predictions(pred: np.ndarray) -> np.ndarray:
    return np.clip(np.asarray(pred, dtype=float), TARGET_MIN, TARGET_MAX)


def regression_metrics(y_true: Any, y_pred: Any) -> dict[str, float]:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    return {
        "mae": float(mean_absolute_error(y_true, y_pred)),
        "rmse": float(root_mean_squared_error(y_true, y_pred)),
        "r2": float(r2_score(y_true, y_pred)),
        "medae": float(median_absolute_error(y_true, y_pred)),
        "bias": float(np.mean(y_pred - y_true)),
    }


def raw_and_clipped_metrics(y_true: Any, raw_pred: Any) -> dict[str, Any]:
    raw_pred = np.asarray(raw_pred, dtype=float)
    clipped = clip_predictions(raw_pred)
    return {
        "raw": regression_metrics(y_true, raw_pred),
        "clipped": regression_metrics(y_true, clipped),
        "n_predictions_clipped": int(np.sum(clipped != raw_pred)),
        "raw_prediction_range": [float(raw_pred.min()), float(raw_pred.max())],
    }
