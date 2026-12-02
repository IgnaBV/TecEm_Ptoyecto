"""Endpoints /api/v1/ai: estado, prediccion y metricas de los modelos (Fase 3).

El router solo orquesta: la logica vive en app/services/ai y los esquemas en
app/schemas/ai.py. Ninguna peticion entrena modelos.
"""

from typing import Annotated, NoReturn

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.schemas.ai import (
    AdaptiveInsightsResponse,
    AdaptivePredictRequest,
    AdaptivePredictResponse,
    AIDatasetsResponse,
    AIMetricsResponse,
    AIStatusResponse,
    EducationalPredictRequest,
    EducationalPredictResponse,
)
from app.services.ai.errors import (
    AIServiceError,
    InferenceError,
    ModelUnavailableError,
    PredictionInputError,
)
from app.database.session import get_db
from app.services.ai.insights_service import adaptive_insights, datasets_summary
from app.services.ai.inference_service import predict_adaptive, predict_educational
from app.services.ai.metrics_service import get_ai_metrics
from app.services.ai.registry import AIModelRegistry, get_ai_registry
from app.services.ai.status_service import get_ai_status

router = APIRouter(prefix="/ai", tags=["ai"])

RegistryDep = Annotated[AIModelRegistry, Depends(get_ai_registry)]

_ERROR_RESPONSES: dict[int | str, dict[str, object]] = {
    status.HTTP_422_UNPROCESSABLE_CONTENT: {"description": "Entrada no valida"},
    status.HTTP_500_INTERNAL_SERVER_ERROR: {"description": "Error interno de inferencia"},
    status.HTTP_503_SERVICE_UNAVAILABLE: {"description": "Modelo no disponible"},
}

_STATUS_BY_ERROR: dict[type[AIServiceError], int] = {
    ModelUnavailableError: status.HTTP_503_SERVICE_UNAVAILABLE,
    PredictionInputError: status.HTTP_422_UNPROCESSABLE_CONTENT,
    InferenceError: status.HTTP_500_INTERNAL_SERVER_ERROR,
}


def _raise_http(exc: AIServiceError) -> NoReturn:
    code = _STATUS_BY_ERROR.get(type(exc), status.HTTP_500_INTERNAL_SERVER_ERROR)
    raise HTTPException(status_code=code, detail=exc.detail) from exc


@router.get("/status", response_model=AIStatusResponse, summary="Estado de los modelos de IA")
def ai_status(registry: RegistryDep) -> AIStatusResponse:
    return get_ai_status(registry)


@router.post(
    "/educational/predict",
    response_model=EducationalPredictResponse,
    responses=_ERROR_RESPONSES,
    summary="Recomienda un comando Linux a partir de una frase (sin ejecutarlo)",
)
def educational_predict(
    payload: EducationalPredictRequest, registry: RegistryDep
) -> EducationalPredictResponse:
    try:
        return predict_educational(registry, payload)
    except AIServiceError as exc:
        _raise_http(exc)


@router.post(
    "/adaptive/predict",
    response_model=AdaptivePredictResponse,
    responses=_ERROR_RESPONSES,
    summary="Predice los intentos para la siguiente mision (datos sinteticos)",
)
def adaptive_predict(
    payload: AdaptivePredictRequest, registry: RegistryDep
) -> AdaptivePredictResponse:
    try:
        return predict_adaptive(registry, payload)
    except AIServiceError as exc:
        _raise_http(exc)


@router.get("/metrics", response_model=AIMetricsResponse, summary="Reportes de entrenamiento")
def ai_metrics(settings: Annotated[Settings, Depends(get_settings)]) -> AIMetricsResponse:
    return get_ai_metrics(settings.ml_reports_path)


@router.get(
    "/datasets",
    response_model=AIDatasetsResponse,
    summary="Resumen de los datasets de ambos modelos (Fase 8)",
)
def ai_datasets(settings: Annotated[Settings, Depends(get_settings)]) -> AIDatasetsResponse:
    return AIDatasetsResponse(**datasets_summary(settings.ml_reports_path))


@router.get(
    "/adaptive/insights",
    response_model=AdaptiveInsightsResponse,
    summary="Importancia de features, distribución de entrenamiento y compatibilidad de datos reales",
)
def ai_adaptive_insights(
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
) -> AdaptiveInsightsResponse:
    return AdaptiveInsightsResponse(**adaptive_insights(db, settings.ml_reports_path))
