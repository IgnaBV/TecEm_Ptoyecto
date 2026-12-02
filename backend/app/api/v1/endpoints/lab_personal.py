"""Endpoints del laboratorio personal (docs/CONTRACT_PHASE5_1.md §7 y §7.1).

Sin logica: la autorizacion vive en las dependencias y el resto en
app/services/lab/personal_service.py.
"""

from typing import Annotated

from fastapi import APIRouter, Header, Response, status
from pydantic import BaseModel, ConfigDict

from app.api.deps_auth import CsrfAuth, CurrentAuth
from app.api.v1.endpoints.lab import DbDep, LimitsDep, _http_error
from app.schemas.lab import LabErrorResponse, LabSessionState
from app.services.lab import facade, personal_service
from app.services.lab.limits import utc_now
from app.services.lab.personal_service import PersonalLabNotFoundError
from app.services.lab.session_service import LabSessionError

router = APIRouter(prefix="/lab", tags=["lab"])


class LabClaimRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    replace_active: bool = False


@router.get(
    "/me",
    response_model=LabSessionState,
    responses={
        401: {"model": LabErrorResponse, "description": "No hay sesión iniciada"},
        404: {"model": LabErrorResponse, "description": "Todavía no hay laboratorio personal"},
    },
    summary="Laboratorio personal activo del usuario autenticado",
)
def get_my_lab(auth: CurrentAuth, db: DbDep, limits: LimitsDep) -> LabSessionState:
    lab_session = personal_service.active_personal_lab(db, auth.user.id)
    if lab_session is None:
        raise _http_error(PersonalLabNotFoundError())
    return facade.session_state(db, lab_session, limits)


@router.post(
    "/me",
    status_code=status.HTTP_201_CREATED,
    response_model=LabSessionState,
    responses={
        200: {"description": "Ya existía un laboratorio personal activo (idempotente)"},
        401: {"model": LabErrorResponse, "description": "No hay sesión iniciada"},
        403: {"description": "Falta o no coincide X-CSRF-Token (csrf_failed)"},
    },
    summary="Crea el laboratorio personal o devuelve el existente",
)
def ensure_my_lab(
    response: Response, auth: CsrfAuth, db: DbDep, limits: LimitsDep
) -> LabSessionState:
    lab_session, created = personal_service.ensure_personal_lab(db, limits, auth.user.id)
    if not created:
        response.status_code = status.HTTP_200_OK
    return facade.session_state(db, lab_session, limits)


@router.post(
    "/sessions/{session_id}/claim",
    response_model=LabSessionState,
    responses={
        401: {"model": LabErrorResponse, "description": "Falta la cookie o X-Lab-Token"},
        403: {"model": LabErrorResponse, "description": "Token anónimo no válido o CSRF incorrecto"},
        404: {"model": LabErrorResponse, "description": "Sesión inexistente, archivada o de otro usuario"},
        409: {"model": LabErrorResponse, "description": "personal_lab_exists o already_claimed"},
    },
    summary="Vincula un laboratorio anónimo a la cuenta (replace_active archiva el anterior)",
)
def claim_lab_session(
    session_id: str,
    auth: CsrfAuth,
    db: DbDep,
    limits: LimitsDep,
    x_lab_token: Annotated[str | None, Header(alias="X-Lab-Token")] = None,
    payload: LabClaimRequest | None = None,
) -> LabSessionState:
    try:
        lab_session = personal_service.claim_session(
            db,
            user_id=auth.user.id,
            session_id=session_id,
            token=x_lab_token,
            replace_active=payload.replace_active if payload else False,
            limits=limits,
            now=utc_now(),
        )
    except LabSessionError as exc:
        raise _http_error(exc) from exc
    return facade.session_state(db, lab_session, limits)

