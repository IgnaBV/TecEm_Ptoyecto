"""Endpoints /api/v1/users/me: perfil del usuario autenticado (docs/CONTRACT_PHASE5_1.md §7)."""

from fastapi import APIRouter

from app.api.deps_auth import CsrfAuth, CurrentAuth, DbDep
from app.schemas.user import UpdateProfileRequest, UserPublic, to_user_public
from app.services.auth import service

router = APIRouter(prefix="/users", tags=["users"])


@router.get(
    "/me",
    response_model=UserPublic,
    responses={401: {"description": "No hay sesión iniciada (not_authenticated)"}},
    summary="Perfil del usuario autenticado",
)
def read_me(auth: CurrentAuth) -> UserPublic:
    return to_user_public(auth.user)


@router.patch(
    "/me",
    response_model=UserPublic,
    summary="Cambia el nombre visible (único campo editable)",
)
def update_me(payload: UpdateProfileRequest, auth: CsrfAuth, db: DbDep) -> UserPublic:
    user = service.update_profile(db, auth.user, payload.display_name)
    return to_user_public(user)
