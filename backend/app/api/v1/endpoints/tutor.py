"""Endpoints /api/v1/lab/sessions/{id}/tutor del tutor contextual (Fase 5).

Sin logica: las dependencias autorizan la sesion (cabecera X-Lab-Token), aplican
el limite de peticiones y traducen errores. Todo lo demas vive en
app/services/tutor. Nunca se ejecuta ninguna orden.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.exceptions import RequestValidationError

from app.core.config import Settings, get_settings
from app.schemas.tutor import (
    TutorExplainErrorRequest,
    TutorMessageRequest,
    TutorResponse,
    TutorSuggestionsResponse,
)
from app.api.v1.endpoints.lab import AuthorizedSession, DbDep, LimitsDep
from app.models.lab import LabSession
from app.services.ai.registry import AIModelRegistry, get_ai_registry
from app.services.progress.help_events import record_help
from app.services.tutor.rate_limit import TutorRateLimiter, get_rate_limiter
from app.services.tutor.service import (
    FREE_POLICY,
    MISSION_POLICY,
    TutorConfig,
    TutorExecutionNotFoundError,
    TutorPolicy,
    TutorService,
)

router = APIRouter(prefix="/lab", tags=["tutor"])

SettingsDep = Annotated[Settings, Depends(get_settings)]
RegistryDep = Annotated[AIModelRegistry, Depends(get_ai_registry)]
LimiterDep = Annotated[TutorRateLimiter, Depends(get_rate_limiter)]


def get_tutor_service(lab_session: AuthorizedSession) -> TutorService:
    """Politica elegida por el tipo de entorno autorizado (nunca por la peticion)."""
    return TutorService(policy_for(lab_session))


def policy_for(lab_session: LabSession) -> TutorPolicy:
    return MISSION_POLICY if lab_session.kind == "mission" else FREE_POLICY


ServiceDep = Annotated[TutorService, Depends(get_tutor_service)]

_RATE_LIMITED = {
    "code": "tutor_rate_limited",
    "message": "Has enviado demasiadas peticiones al tutor. Espera un minuto e inténtalo de nuevo.",
}
_EXECUTION_NOT_FOUND = {
    "code": "execution_not_found",
    "message": "No existe esa ejecución en esta sesión del laboratorio.",
}
_AUTH_RESPONSES: dict[int | str, dict[str, object]] = {
    status.HTTP_401_UNAUTHORIZED: {"description": "Falta X-Lab-Token"},
    status.HTTP_403_FORBIDDEN: {"description": "Token no válido"},
    status.HTTP_404_NOT_FOUND: {"description": "Sesión inexistente"},
}


def _enforce_rate_limit(limiter: TutorRateLimiter, session_id: str, settings: Settings) -> None:
    if not limiter.allow(session_id, settings.TUTOR_RATE_LIMIT_PER_MINUTE):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=_RATE_LIMITED)


def _message_too_long(message: str, limit: int) -> RequestValidationError:
    return RequestValidationError(
        [
            {
                "type": "string_too_long",
                "loc": ("body", "message"),
                "msg": f"String should have at most {limit} characters",
                "input": message,
                "ctx": {"max_length": limit},
            }
        ]
    )


@router.post(
    "/sessions/{session_id}/tutor/message",
    response_model=TutorResponse,
    responses=_AUTH_RESPONSES,
    summary="Pregunta al tutor (modelo educativo) o pide ayuda rápida (topic). Nunca ejecuta nada",
)
def tutor_message(
    payload: TutorMessageRequest,
    lab_session: AuthorizedSession,
    db: DbDep,
    limits: LimitsDep,
    settings: SettingsDep,
    registry: RegistryDep,
    limiter: LimiterDep,
    service: ServiceDep,
) -> TutorResponse:
    config = TutorConfig.from_settings(settings)
    if payload.message is None:
        _enforce_rate_limit(limiter, lab_session.id, settings)
        response = service.answer_topic(db, lab_session, limits, payload.topic, config)  # type: ignore[arg-type]
        record_help(db, lab_session, "tutor_topic")
        return response
    if len(payload.message) > settings.TUTOR_MAX_MESSAGE_LENGTH:
        raise _message_too_long(payload.message, settings.TUTOR_MAX_MESSAGE_LENGTH)
    _enforce_rate_limit(limiter, lab_session.id, settings)
    response = service.answer_message(db, lab_session, limits, payload.message, registry, config)
    record_help(db, lab_session, "tutor_message")
    return response


@router.post(
    "/sessions/{session_id}/tutor/explain-error",
    response_model=TutorResponse,
    responses={
        **_AUTH_RESPONSES,
        status.HTTP_404_NOT_FOUND: {"description": "Sesión o ejecución inexistente"},
    },
    summary="Explica un error del historial (o el más reciente). No usa el modelo",
)
def tutor_explain_error(
    payload: TutorExplainErrorRequest,
    lab_session: AuthorizedSession,
    db: DbDep,
    limits: LimitsDep,
    settings: SettingsDep,
    limiter: LimiterDep,
    service: ServiceDep,
) -> TutorResponse:
    _enforce_rate_limit(limiter, lab_session.id, settings)
    try:
        response = service.explain_error(
            db, lab_session, limits, payload.execution_id, TutorConfig.from_settings(settings)
        )
    except TutorExecutionNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_EXECUTION_NOT_FOUND) from exc
    record_help(db, lab_session, "tutor_explain_error")
    return response


@router.get(
    "/sessions/{session_id}/tutor/suggestions",
    response_model=TutorSuggestionsResponse,
    responses=_AUTH_RESPONSES,
    summary="Sugerencias iniciales del tutor (no cuenta para el límite de peticiones)",
)
def tutor_suggestions(
    lab_session: AuthorizedSession,
    db: DbDep,
    limits: LimitsDep,
    settings: SettingsDep,
    registry: RegistryDep,
    service: ServiceDep,
) -> TutorSuggestionsResponse:
    return service.suggestions(db, lab_session, limits, TutorConfig.from_settings(settings), registry)
