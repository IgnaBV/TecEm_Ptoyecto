"""Endpoints /api/v1/missions (Fase 6, docs/CONTRACT_PHASE6.md §10.1).

Sin logica: las dependencias autorizan y todo lo demas vive en app/services/missions.
Las rutas fijas (/active, /attempts/...) se declaran antes que /{mission_id}.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps_auth import CsrfAuth, CurrentAuth, OptionalAuth
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.schemas.missions import (
    ActiveAttemptResponse,
    AttemptView,
    HintRequest,
    HintResponse,
    MissionCatalogResponse,
    MissionDetailOut,
    MissionExecuteRequest,
    MissionExecuteResponse,
    ValidationResponse,
)
from app.services.ai.registry import AIModelRegistry, get_ai_registry
from app.services.missions import lifecycle, presenter
from app.services.missions.lifecycle import MissionError

router = APIRouter(prefix="/missions", tags=["missions"])

DbDep = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
RegistryDep = Annotated[AIModelRegistry, Depends(get_ai_registry)]


def _policy_active(registry: AIModelRegistry) -> bool:
    """True si el predictor adaptativo esta cargado (la bonificacion depende de el)."""
    return registry.adaptive.available


def _http_error(exc: MissionError) -> HTTPException:
    detail: dict[str, str] = {"code": exc.code, "message": exc.message, **exc.extra}
    return HTTPException(status_code=exc.status_code, detail=detail)


@router.get(
    "",
    response_model=MissionCatalogResponse,
    summary="Catálogo de misiones por capítulos (con estado si hay sesión)",
)
def list_missions(auth: OptionalAuth, db: DbDep) -> MissionCatalogResponse:
    return presenter.catalog(db, auth.user.id if auth else None)


@router.get(
    "/active",
    response_model=ActiveAttemptResponse,
    responses={401: {"description": "Sin sesión iniciada"}},
    summary="Intento activo del estudiante o null",
)
def get_active_attempt(
    auth: CurrentAuth, db: DbDep, settings: SettingsDep, registry: RegistryDep
) -> ActiveAttemptResponse:
    return presenter.active(db, auth.user.id, settings, policy_active=_policy_active(registry))


@router.get(
    "/attempts/{attempt_id}",
    response_model=AttemptView,
    responses={401: {"description": "Sin sesión iniciada"}, 404: {"description": "Intento inexistente o ajeno"}},
    summary="Estado de un intento propio",
)
def get_attempt(
    attempt_id: str, auth: CurrentAuth, db: DbDep, settings: SettingsDep, registry: RegistryDep
) -> AttemptView:
    try:
        attempt = lifecycle.get_attempt(db, auth.user.id, attempt_id, settings)
    except MissionError as exc:
        raise _http_error(exc) from exc
    return presenter.attempt_view(
        db, auth.user.id, attempt, settings, policy_active=_policy_active(registry)
    )


@router.post(
    "/attempts/{attempt_id}/execute",
    response_model=MissionExecuteResponse,
    responses={409: {"description": "attempt_not_active"}},
    summary="Ejecuta una orden en el entorno de la misión (no completa la misión)",
)
def execute_attempt_command(
    attempt_id: str,
    payload: MissionExecuteRequest,
    auth: CsrfAuth,
    db: DbDep,
    settings: SettingsDep,
) -> MissionExecuteResponse:
    try:
        outcome = lifecycle.execute(db, auth.user.id, attempt_id, payload.command, settings)
    except MissionError as exc:
        raise _http_error(exc) from exc
    return presenter.execute_response(outcome)


@router.post(
    "/attempts/{attempt_id}/validate",
    response_model=ValidationResponse,
    responses={409: {"description": "attempt_not_active"}},
    summary="Comprueba los objetivos y completa la misión si se cumplen",
)
def validate_attempt(
    attempt_id: str,
    auth: CsrfAuth,
    db: DbDep,
    settings: SettingsDep,
    registry: Annotated[AIModelRegistry, Depends(get_ai_registry)],
) -> ValidationResponse:
    predictor = registry.adaptive.predictor if registry.adaptive.available else None
    try:
        outcome = lifecycle.validate(
            db, auth.user.id, attempt_id, settings, adaptive_predictor=predictor
        )
    except MissionError as exc:
        raise _http_error(exc) from exc
    return presenter.validation_response(db, auth.user.id, outcome)


@router.post(
    "/attempts/{attempt_id}/hint",
    response_model=HintResponse,
    responses={
        409: {
            "description": (
                "attempt_not_active, o assistance_confirmation_required si el estudiante es "
                "elegible para la bonificacion por autonomia y no acepta la ayuda"
            )
        }
    },
    summary="Revela la siguiente pista del intento (1 a 3)",
)
def reveal_hint(
    attempt_id: str,
    auth: CsrfAuth,
    db: DbDep,
    settings: SettingsDep,
    payload: HintRequest | None = None,
) -> HintResponse:
    accept = payload.accept_assistance if payload is not None else False
    try:
        outcome = lifecycle.hint(
            db, auth.user.id, attempt_id, settings, accept_assistance=accept
        )
    except MissionError as exc:
        raise _http_error(exc) from exc
    return presenter.hint_response(outcome)


@router.post(
    "/attempts/{attempt_id}/restart",
    response_model=AttemptView,
    responses={409: {"description": "attempt_not_active"}},
    summary="Reconstruye el entorno de la misión; los contadores se conservan",
)
def restart_attempt(
    attempt_id: str, auth: CsrfAuth, db: DbDep, settings: SettingsDep, registry: RegistryDep
) -> AttemptView:
    try:
        attempt = lifecycle.restart(db, auth.user.id, attempt_id, settings)
    except MissionError as exc:
        raise _http_error(exc) from exc
    return presenter.attempt_view(
        db, auth.user.id, attempt, settings, policy_active=_policy_active(registry)
    )


@router.post(
    "/attempts/{attempt_id}/abandon",
    response_model=AttemptView,
    summary="Abandona el intento activo (idempotente, sin XP)",
)
def abandon_attempt(
    attempt_id: str, auth: CsrfAuth, db: DbDep, settings: SettingsDep, registry: RegistryDep
) -> AttemptView:
    try:
        attempt = lifecycle.abandon(db, auth.user.id, attempt_id, settings)
    except MissionError as exc:
        raise _http_error(exc) from exc
    return presenter.attempt_view(
        db, auth.user.id, attempt, settings, policy_active=_policy_active(registry)
    )


@router.get(
    "/{mission_id}",
    response_model=MissionDetailOut,
    responses={404: {"description": "La misión no existe o no está disponible"}},
    summary="Detalle de una misión (sin condiciones, contenidos ni pistas)",
)
def get_mission_detail(mission_id: str, auth: OptionalAuth, db: DbDep) -> MissionDetailOut:
    try:
        return presenter.detail(db, mission_id, auth.user.id if auth else None)
    except MissionError as exc:
        raise _http_error(exc) from exc


@router.post(
    "/{mission_id}/start",
    status_code=status.HTTP_201_CREATED,
    response_model=AttemptView,
    responses={
        403: {"description": "mission_locked"},
        404: {"description": "mission_not_found"},
        409: {"description": "active_attempt_exists"},
        429: {"description": "mission_rate_limited"},
    },
    summary="Inicia la misión (201) o devuelve el intento activo de la misma misión (200)",
)
def start_mission(
    mission_id: str,
    response: Response,
    auth: CsrfAuth,
    db: DbDep,
    settings: SettingsDep,
    registry: RegistryDep,
) -> AttemptView:
    try:
        attempt, created = lifecycle.start(db, auth.user.id, mission_id, settings)
    except MissionError as exc:
        raise _http_error(exc) from exc
    if not created:
        response.status_code = status.HTTP_200_OK
    return presenter.attempt_view(
        db, auth.user.id, attempt, settings, policy_active=_policy_active(registry)
    )
