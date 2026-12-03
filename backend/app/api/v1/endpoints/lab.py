"""Endpoints /api/v1/lab: laboratorio con terminal Linux SIMULADA (Fase 4).

Sin logica: las dependencias autorizan la sesion (cabecera X-Lab-Token) y todo
lo demas vive en app/services/lab. Nunca se ejecuta nada en el sistema real.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from fastapi.exceptions import RequestValidationError
from sqlalchemy.orm import Session

from app.api.deps_auth import OptionalAuth, verify_csrf
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.models.lab import LabSession
from app.schemas.lab import (
    LabCommandsResponse,
    LabErrorResponse,
    LabExecuteRequest,
    LabExecuteResponse,
    LabFilesystemResponse,
    LabHistoryResponse,
    LabResetRequest,
    LabSessionCreated,
    LabSessionState,
)
from app.services.lab import facade
from app.services.lab.limits import LabLimits
from app.services.lab.personal_service import (
    AlreadyClaimedError,
    PersonalLabExistsError,
    PersonalLabNotFoundError,
)
from app.services.lab.session_service import (
    LabCapacityError,
    LabNotAuthenticatedError,
    LabSessionError,
    LabSessionNotFoundError,
    LabTokenInvalidError,
    LabTokenMissingError,
    get_authorized_session,
)

router = APIRouter(prefix="/lab", tags=["lab"])


class MissionEnvironmentError(LabSessionError):
    """El entorno pertenece a un intento de mision: el laboratorio libre no lo puede usar (Fase 6 §1)."""

    code = "mission_environment"
    message = "Este entorno pertenece a una misión: usa los controles de la misión."


_STATUS_BY_ERROR: dict[type[LabSessionError], int] = {
    LabTokenMissingError: status.HTTP_401_UNAUTHORIZED,
    LabNotAuthenticatedError: status.HTTP_401_UNAUTHORIZED,
    LabTokenInvalidError: status.HTTP_403_FORBIDDEN,
    LabSessionNotFoundError: status.HTTP_404_NOT_FOUND,
    PersonalLabNotFoundError: status.HTTP_404_NOT_FOUND,
    PersonalLabExistsError: status.HTTP_409_CONFLICT,
    AlreadyClaimedError: status.HTTP_409_CONFLICT,
    LabCapacityError: status.HTTP_503_SERVICE_UNAVAILABLE,
    MissionEnvironmentError: status.HTTP_409_CONFLICT,
}

_AUTH_RESPONSES: dict[int | str, dict[str, object]] = {
    status.HTTP_401_UNAUTHORIZED: {
        "model": LabErrorResponse,
        "description": "Falta X-Lab-Token (invitado) o la cookie de sesión (personal)",
    },
    status.HTTP_403_FORBIDDEN: {
        "model": LabErrorResponse,
        "description": "Token no válido, o falta/no coincide X-CSRF-Token en un laboratorio personal",
    },
    status.HTTP_404_NOT_FOUND: {"model": LabErrorResponse, "description": "Sesión inexistente"},
}

_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def _http_error(exc: LabSessionError) -> HTTPException:
    code = _STATUS_BY_ERROR.get(type(exc), status.HTTP_500_INTERNAL_SERVER_ERROR)
    return HTTPException(status_code=code, detail={"code": exc.code, "message": exc.message})


def _reject_mission_environment(lab_session: LabSession) -> None:
    """Los entornos de mision solo se gobiernan desde los endpoints de la mision."""
    if lab_session.kind in ("mission", "challenge"):
        raise _http_error(MissionEnvironmentError())


def get_lab_limits(settings: Annotated[Settings, Depends(get_settings)]) -> LabLimits:
    return LabLimits.from_settings(settings)


DbDep = Annotated[Session, Depends(get_db)]
LimitsDep = Annotated[LabLimits, Depends(get_lab_limits)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_authorized_lab_session(
    request: Request,
    session_id: str,
    db: DbDep,
    limits: LimitsDep,
    settings: SettingsDep,
    auth: OptionalAuth,
    x_lab_token: Annotated[str | None, Header(alias="X-Lab-Token")] = None,
) -> LabSession:
    try:
        lab_session = get_authorized_session(
            db, session_id, x_lab_token, limits, user_id=auth.user.id if auth else None
        )
    except LabSessionError as exc:
        raise _http_error(exc) from exc
    # Laboratorio personal: las peticiones que cambian estado exigen CSRF (§5.2 y §6).
    if lab_session.user_id is not None and request.method not in _SAFE_METHODS:
        assert auth is not None  # garantizado por get_authorized_session
        verify_csrf(request, auth, settings)
    return lab_session


AuthorizedSession = Annotated[LabSession, Depends(get_authorized_lab_session)]


@router.post(
    "/sessions",
    status_code=status.HTTP_201_CREATED,
    response_model=LabSessionCreated,
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": LabErrorResponse}},
    summary="Crea una sesión anónima del laboratorio (el token solo se devuelve aquí)",
)
def create_lab_session(db: DbDep, limits: LimitsDep) -> LabSessionCreated:
    try:
        return facade.create_session(db, limits)
    except LabSessionError as exc:
        raise _http_error(exc) from exc


@router.get(
    "/sessions/{session_id}",
    response_model=LabSessionState,
    responses=_AUTH_RESPONSES,
    summary="Estado de la sesión del laboratorio",
)
def get_lab_session(lab_session: AuthorizedSession, db: DbDep, limits: LimitsDep) -> LabSessionState:
    return facade.session_state(db, lab_session, limits)


@router.post(
    "/sessions/{session_id}/execute",
    response_model=LabExecuteResponse,
    responses=_AUTH_RESPONSES,
    summary="Ejecuta una orden en la terminal simulada (200 aunque la orden falle)",
)
def execute_lab_command(
    payload: LabExecuteRequest, lab_session: AuthorizedSession, db: DbDep, limits: LimitsDep
) -> LabExecuteResponse:
    _reject_mission_environment(lab_session)
    if len(payload.command) > limits.max_command_length:
        raise RequestValidationError(
            [
                {
                    "type": "string_too_long",
                    "loc": ("body", "command"),
                    "msg": f"String should have at most {limits.max_command_length} characters",
                    "input": payload.command,
                    "ctx": {"max_length": limits.max_command_length},
                }
            ]
        )
    try:
        return facade.execute(db, lab_session, payload.command, limits)
    except LabSessionError as exc:
        raise _http_error(exc) from exc


@router.get(
    "/sessions/{session_id}/filesystem",
    response_model=LabFilesystemResponse,
    responses=_AUTH_RESPONSES,
    summary="Árbol del sistema de archivos virtual (sin contenido de archivos)",
)
def get_lab_filesystem(
    lab_session: AuthorizedSession, db: DbDep, limits: LimitsDep
) -> LabFilesystemResponse:
    return facade.filesystem(db, lab_session, limits)


@router.get(
    "/sessions/{session_id}/history",
    response_model=LabHistoryResponse,
    responses=_AUTH_RESPONSES,
    summary="Historial de ejecuciones (del más reciente al más antiguo)",
)
def get_lab_history(
    lab_session: AuthorizedSession,
    db: DbDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> LabHistoryResponse:
    return facade.history(db, lab_session, limit=limit, offset=offset)


@router.post(
    "/sessions/{session_id}/reset",
    response_model=LabSessionState,
    responses=_AUTH_RESPONSES,
    summary="Reinicia el laboratorio de la sesión (exige confirm=true)",
)
def reset_lab_session(
    payload: LabResetRequest, lab_session: AuthorizedSession, db: DbDep, limits: LimitsDep
) -> LabSessionState:
    _reject_mission_environment(lab_session)
    try:
        return facade.reset(db, lab_session, limits)
    except LabSessionError as exc:
        raise _http_error(exc) from exc


@router.get(
    "/commands",
    response_model=LabCommandsResponse,
    summary="Comandos disponibles en el simulador (no requiere sesión)",
)
def list_lab_commands() -> LabCommandsResponse:
    return facade.commands()
