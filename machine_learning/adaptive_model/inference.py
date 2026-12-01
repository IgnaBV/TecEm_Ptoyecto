"""Inferencia del motor adaptativo (contrato de la Fase 3, ``docs/CONTRACT_PHASE3.md`` §3).

El backend solo usa ``AdaptivePredictor``: nunca carga el joblib por su cuenta ni reentrena.
El modelo se entrenó con DATOS SINTÉTICOS y su salida (intentos estimados) no implica
ninguna recompensa.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from numbers import Real
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from machine_learning.common.artifacts import ArtifactError, load_artifact
from machine_learning.common.paths import ADAPTIVE_METADATA_FILE, ADAPTIVE_MODEL_FILE

REQUIRED_METADATA_KEYS = (
    "name", "version", "algorithm", "algorithm_id", "hyperparameters", "features", "target",
    "all_input_features", "excluded_features", "target_range", "prediction_clipping",
    "trained_on_synthetic_data", "artifact",
)


class AdaptivePredictor:
    """Predice ``next_mission_attempts`` recortado a [1, 10] a partir de las features del estudiante."""

    def __init__(self, model: Any, metadata: dict[str, Any]) -> None:
        self._validate_metadata(model, metadata)
        self.model = model
        self.metadata = metadata
        self.version: str = str(metadata["version"])
        self.feature_names: list[str] = list(metadata["features"])
        self.algorithm_id: str = str(metadata["algorithm_id"])
        self.clip_min = float(metadata["prediction_clipping"]["min"])
        self.clip_max = float(metadata["prediction_clipping"]["max"])

    @staticmethod
    def _validate_metadata(model: Any, metadata: Any) -> None:
        if not isinstance(metadata, dict) or any(k not in metadata for k in REQUIRED_METADATA_KEYS):
            raise ArtifactError("model_incompatible")
        feats = metadata["features"]
        clip = metadata["prediction_clipping"]
        if (
            not isinstance(feats, list) or not feats or not all(isinstance(f, str) for f in feats)
            or not set(feats) <= set(metadata["all_input_features"])
            or not isinstance(clip, dict) or not {"min", "max"} <= set(clip)
            or metadata["trained_on_synthetic_data"] is not True
            or not hasattr(model, "predict")
        ):
            raise ArtifactError("model_incompatible")
        fitted = getattr(model, "feature_names_in_", None)
        if fitted is not None and list(fitted) != feats:
            raise ArtifactError("model_incompatible")

    @classmethod
    def from_files(
        cls, model_path: Path = ADAPTIVE_MODEL_FILE, metadata_path: Path = ADAPTIVE_METADATA_FILE
    ) -> AdaptivePredictor:
        model, metadata = load_artifact(Path(model_path), Path(metadata_path))
        return cls(model, metadata)

    def _validated_row(self, features: Mapping[str, Any]) -> tuple[pd.DataFrame, list[str]]:
        if not isinstance(features, Mapping):
            raise ValueError("Las features deben ser un diccionario nombre -> valor numérico.")
        missing = [f for f in self.feature_names if f not in features]
        if missing:
            raise ValueError(f"Faltan features requeridas: {', '.join(missing)}")
        values = []
        for name in self.feature_names:
            value = features[name]
            if isinstance(value, bool) or not isinstance(value, Real):
                raise ValueError(f"La feature '{name}' debe ser numérica.")
            value = float(value)
            if not math.isfinite(value):
                raise ValueError(f"La feature '{name}' debe ser un número finito (no NaN ni infinito).")
            values.append(value)
        ignored = sorted(k for k in features if k not in self.feature_names)
        return pd.DataFrame([values], columns=self.feature_names), ignored

    def predict(self, features: Mapping[str, float]) -> dict[str, Any]:
        row, ignored = self._validated_row(features)
        raw = float(np.asarray(self.model.predict(row), dtype=float)[0])
        if not math.isfinite(raw):  # pragma: no cover - defensivo
            raise ValueError("El modelo produjo una predicción no finita.")
        clipped_value = min(max(raw, self.clip_min), self.clip_max)
        return {
            "predicted_attempts": clipped_value,
            "raw_prediction": raw,
            "clipped": clipped_value != raw,
            "model": self.algorithm_id,
            "model_version": self.version,
            "features_used": list(self.feature_names),
            "ignored_features": ignored,
            "trained_on_synthetic_data": True,
        }
