"""Predictores FALSOS con la interfaz de docs/CONTRACT_PHASE3.md §3 y utilidades."""

from __future__ import annotations

import math
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any

from fastapi.testclient import TestClient

from app.main import create_app
from app.services.ai.registry import AIModelRegistry, ModelState, get_ai_registry

ALL_FEATURES = [
    "ranking_percentile", "missions_completed", "accuracy", "average_attempts",
    "average_time_seconds", "current_streak", "difficulty", "progress_rate",
]

VALID_ADAPTIVE = {
    "ranking_percentile": 0.35,
    "missions_completed": 12,
    "accuracy": 0.78,
    "average_attempts": 2.4,
    "average_time_seconds": 420.0,
    "current_streak": 3,
    "difficulty": 3,
    "progress_rate": 0.3,
}


class FakeEducationalPredictor:
    version = "9.9.9-fake"
    metadata = {"algorithm": "Fake TF-IDF + LR", "trained_at": "2026-12-01T00:00:00Z"}

    def __init__(self, fail: Exception | None = None) -> None:
        self.fail = fail
        self.calls: list[str] = []

    @classmethod
    def from_files(cls, model_path: Any = None, metadata_path: Any = None) -> FakeEducationalPredictor:
        return cls()

    def predict(self, text: str) -> dict[str, Any]:
        self.calls.append(text)
        if self.fail is not None:
            raise self.fail
        candidates = [
            {"intent": "crear_directorio", "command": "mkdir", "probability": 0.87},
            {"intent": "crear_archivo", "command": "touch", "probability": 0.08},
            {"intent": "listar", "command": "ls", "probability": 0.02},
        ]
        base = {
            "text": text, "accepted": False, "intent": None, "command": None,
            "explanation": None, "syntax": None, "example": None,
        }
        if not text.strip():
            return {**base, "abstention_reason": "empty_input", "confidence": None,
                    "message": "Escribe que quieres hacer.", "candidates": []}
        if "carpeta" in text.lower():
            return {
                "text": text, "accepted": True, "abstention_reason": None,
                "intent": "crear_directorio", "command": "mkdir", "confidence": 0.87,
                "explanation": "Crea un directorio.", "syntax": "mkdir nombre_directorio",
                "example": "mkdir proyectos", "message": "Prueba con mkdir.",
                "candidates": candidates,
            }
        return {**base, "abstention_reason": "low_confidence", "confidence": 0.31,
                "message": "No estoy seguro.", "candidates": candidates}


class FakeAdaptivePredictor:
    version = "1.0.0-fake"
    metadata = {"algorithm": "Fake GBR", "trained_at": "2026-12-01T00:00:00Z"}

    def __init__(self, uses_ranking: bool = False, fail: Exception | None = None) -> None:
        self.feature_names = [f for f in ALL_FEATURES if uses_ranking or f != "ranking_percentile"]
        self.fail = fail
        self.calls: list[dict[str, float]] = []

    def predict(self, features: Mapping[str, float]) -> dict[str, Any]:
        self.calls.append(dict(features))
        if self.fail is not None:
            raise self.fail
        missing = [f for f in self.feature_names if f not in features]
        if missing:
            raise ValueError(f"faltan features: {missing}")
        if not all(math.isfinite(float(features[f])) for f in self.feature_names):
            raise ValueError("valores no finitos")
        raw = 1.0 + float(features["difficulty"]) * 0.7
        return {
            "predicted_attempts": min(max(raw, 1.0), 10.0),
            "raw_prediction": raw,
            "clipped": not 1.0 <= raw <= 10.0,
            "model": "gradient_boosting_regressor",
            "model_version": self.version,
            "features_used": list(self.feature_names),
            "ignored_features": sorted(set(features) - set(self.feature_names)),
            "trained_on_synthetic_data": True,
        }


def make_registry(
    educational: Any | None = None, adaptive: Any | None = None,
    educational_error: str = "model_not_found", adaptive_error: str = "model_not_found",
) -> AIModelRegistry:
    return AIModelRegistry(
        educational=ModelState.loaded("educational", educational) if educational
        else ModelState.failed("educational", educational_error),
        adaptive=ModelState.loaded("adaptive", adaptive) if adaptive
        else ModelState.failed("adaptive", adaptive_error),
    )


@contextmanager
def client_with_registry(registry: AIModelRegistry) -> Iterator[TestClient]:
    app = create_app()
    app.dependency_overrides[get_ai_registry] = lambda: registry
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client
