"""Inferencia: llama a los predictores del registro y adapta su dict al esquema.

Solo usa ``predict`` (docs/CONTRACT_PHASE3.md §3). Nunca entrena.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from app.schemas.ai import (
    AdaptivePredictRequest,
    AdaptivePredictResponse,
    EducationalPredictRequest,
    EducationalPredictResponse,
)
from app.services.ai.errors import InferenceError, ModelUnavailableError, PredictionInputError
from app.services.ai.registry import AIModelRegistry, ModelState

logger = logging.getLogger("rootquest.ai")

ResponseT = TypeVar("ResponseT", bound=BaseModel)

GENERIC_INFERENCE_ERROR = "Error interno al generar la prediccion."
MAX_DETAIL_LENGTH = 200


def _require(state: ModelState, label: str) -> Any:
    if not state.available:
        raise ModelUnavailableError(f"El modelo {label} no esta disponible en este momento.")
    return state.predictor


def _run(state: ModelState, call: Callable[[], Any], schema: type[ResponseT]) -> ResponseT:
    try:
        result = call()
    except ValueError as exc:
        message = str(exc).strip()[:MAX_DETAIL_LENGTH] or "valor no valido"
        raise PredictionInputError(f"Entrada no valida para el modelo: {message}") from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("Fallo de inferencia en el modelo %s", state.name)
        raise InferenceError(GENERIC_INFERENCE_ERROR) from exc
    try:
        return schema.model_validate(result)
    except ValidationError as exc:
        logger.error("Salida del modelo %s fuera de contrato: %s", state.name, exc)
        raise InferenceError(GENERIC_INFERENCE_ERROR) from exc


def predict_educational(
    registry: AIModelRegistry, payload: EducationalPredictRequest
) -> EducationalPredictResponse:
    predictor = _require(registry.educational, "educativo")
    return _run(registry.educational, lambda: predictor.predict(payload.text),
                EducationalPredictResponse)


def predict_adaptive(
    registry: AIModelRegistry, payload: AdaptivePredictRequest
) -> AdaptivePredictResponse:
    predictor = _require(registry.adaptive, "adaptativo")
    required = list(getattr(predictor, "feature_names", []) or [])
    if "ranking_percentile" in required and payload.ranking_percentile is None:
        raise PredictionInputError(
            "ranking_percentile es obligatorio: el modelo adaptativo cargado lo utiliza."
        )
    features = payload.model_dump(exclude_none=True)
    return _run(registry.adaptive, lambda: predictor.predict(features), AdaptivePredictResponse)
