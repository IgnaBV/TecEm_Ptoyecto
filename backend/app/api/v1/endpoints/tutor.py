"""Endpoints /api/v1/lab/sessions/{id}/tutor del tutor contextual (Fase 5).

Sin logica: las dependencias autorizan la sesion (cabecera X-Lab-Token), aplican
el limite de peticiones y traducen errores. Todo lo demas vive en
app/services/tutor. Nunca se ejecuta ninguna orden.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.exceptions import RequestValidationError
from sqlalchemy.orm import Session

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
from app.services.classroom import attempts as challenge_attempts
from app.services.missions.lifecycle import AttemptNotActiveError
from app.services.progress.help_events import HelpKind, claim_assistance, record_help
from app.services.tutor.assistance import PendingClaim
from app.services.tutor.rate_limit import TutorRateLimiter, get_rate_limiter
from app.services.tutor.service import (
    FREE_POLICY,
    MISSION_POLICY,
    TutorConfig,
    TutorExecutionNotFoundError,
    TutorOutcome,
    TutorPolicy,
    TutorService,
)

router = APIRouter(prefix="/lab", tags=["tutor"])

SettingsDep = Annotated[Settings, Depends(get_settings)]
RegistryDep = Annotated[AIModelRegistry, Depends(get_ai_registry)]
LimiterDep = Annotated[TutorRateLimiter, Depends(get_rate_limiter)]


_TUTOR_DISABLED = {
    "code": "tutor_disabled",
    "message": "El docente desactivó el tutor en este reto.",
}


def get_tutor_service(lab_session: AuthorizedSession, db: DbDep) -> TutorService:
    """Politica elegida por el tipo de entorno autorizado (nunca por la peticion).

    En un reto de clase la fija el docente (CONTRACT_PHASE8_X §7): ``off`` rechaza con
    403, ``conceptual`` usa la politica de mision y ``full`` la del laboratorio libre.
    """
    if lab_session.kind == "challenge":
        mode = challenge_attempts.tutor_mode(db, lab_session)
        if mode == "off":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=_TUTOR_DISABLED)
        return TutorService(FREE_POLICY if mode == "full" else MISSION_POLICY)
    return TutorService(policy_for(lab_session))


def policy_for(lab_session: LabSession) -> TutorPolicy:
    return MISSION_POLICY if lab_session.kind in ("mission", "challenge") else FREE_POLICY


def _record_challenge_use(db: Session, lab_session: LabSession) -> None:
    """Cuenta la consulta en el intento del reto (analitica del docente y bono de autonomia)."""
    if lab_session.kind == "challenge":
        challenge_attempts.record_tutor_use(db, lab_session)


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


def message_help_kind(response: TutorResponse) -> HelpKind | None:
    """Evento no penalizable de una respuesta de mensaje sin ayuda registrable (§6).

    Las ayudas penalizables nunca llegan aqui: se registran con ``claim_assistance``.
    """
    if response.response_type == "assistance_confirmation":
        return None
    if response.assistance in (None, "conceptual"):
        return "tutor_message"
    return None


def _register_claim(db: Session, claim: PendingClaim) -> None:
    """Registra la ayuda penalizable antes de entregarla; 409 si el intento ya no esta activo (§6)."""
    outcome = claim_assistance(
        db,
        claim.attempt_id,
        claim.kind,
        objective_key=claim.objective_key,
        assist_level=claim.assist_level,
    )
    if outcome == "inactive":
        error = AttemptNotActiveError()
        raise HTTPException(
            status_code=error.status_code,
            detail={"code": error.code, "message": error.message},
        )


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
        _record_challenge_use(db, lab_session)
        return response
    if len(payload.message) > settings.TUTOR_MAX_MESSAGE_LENGTH:
        raise _message_too_long(payload.message, settings.TUTOR_MAX_MESSAGE_LENGTH)
    _enforce_rate_limit(limiter, lab_session.id, settings)
    outcome: TutorOutcome = service.answer_message_outcome(
        db, lab_session, limits, payload.message, registry, config,
        accept_assistance=payload.accept_assistance,
    )
    _record_challenge_use(db, lab_session)
    if outcome.claim is not None:
        _register_claim(db, outcome.claim)
        return outcome.response
    kind = message_help_kind(outcome.response)
    if kind is not None:
        record_help(db, lab_session, kind)
    return outcome.response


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
        outcome = service.explain_error_outcome(
            db, lab_session, limits, payload.execution_id, TutorConfig.from_settings(settings),
            accept_assistance=payload.accept_assistance,
        )
    except TutorExecutionNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_EXECUTION_NOT_FOUND) from exc
    if outcome.claim is not None:
        _register_claim(db, outcome.claim)
    record_help(db, lab_session, "tutor_explain_error")
    _record_challenge_use(db, lab_session)
    return outcome.response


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
