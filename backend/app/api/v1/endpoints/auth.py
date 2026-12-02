"""Endpoints /api/v1/auth: registro, inicio y cierre de sesion, y `me` (docs/CONTRACT_PHASE5_1.md §7).

Sin logica: validacion en los esquemas, reglas en app/services/auth.
"""

from fastapi import APIRouter, Request, Response, status

from app.api.deps_auth import (
    CurrentAuth,
    DbDep,
    OptionalAuth,
    SettingsDep,
    auth_error,
    clear_session_cookie,
    set_session_cookie,
    verify_csrf,
    verify_origin,
)
from app.core.config import Settings
from app.models.user import User
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest
from app.schemas.user import to_user_public
from app.services.auth import rate_limit, service
from app.services.auth.errors import AuthError, RateLimitedError
from app.services.auth.sessions import IssuedSession

router = APIRouter(prefix="/auth", tags=["auth"])


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _session_response(
    response: Response, user: User, issued: IssuedSession, settings: Settings
) -> AuthResponse:
    set_session_cookie(response, issued.token, settings)
    return AuthResponse(user=to_user_public(user), csrf_token=issued.csrf_token)


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=AuthResponse,
    responses={
        409: {"description": "Usuario o correo ya registrados (username_taken / email_taken)"},
        429: {"description": "Demasiados registros desde esta IP (auth_rate_limited)"},
    },
    summary="Crea una cuenta de estudiante y deja la sesión iniciada",
)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
) -> AuthResponse:
    verify_origin(request, settings)
    if not rate_limit.allow_register(_client_ip(request), settings):
        raise auth_error(RateLimitedError())
    try:
        user, issued = service.register(
            db,
            username=payload.username,
            email=payload.email,
            display_name=payload.display_name,
            password=payload.password,
            settings=settings,
        )
    except AuthError as exc:
        raise auth_error(exc) from exc
    return _session_response(response, user, issued, settings)


@router.post(
    "/login",
    response_model=AuthResponse,
    responses={
        401: {"description": "Credenciales incorrectas (invalid_credentials)"},
        403: {"description": "Cuenta desactivada (account_disabled)"},
        429: {"description": "Demasiados intentos (auth_rate_limited)"},
    },
    summary="Inicia sesión con correo y contraseña",
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
) -> AuthResponse:
    verify_origin(request, settings)
    if not rate_limit.allow_login(_client_ip(request), payload.email, settings):
        raise auth_error(RateLimitedError())
    try:
        user, issued = service.login(
            db, email=payload.email, password=payload.password, settings=settings
        )
    except AuthError as exc:
        raise auth_error(exc) from exc
    return _session_response(response, user, issued, settings)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={403: {"description": "Falta o no coincide X-CSRF-Token (csrf_failed)"}},
    summary="Cierra la sesión actual y borra la cookie (sin sesión también responde 204)",
)
def logout(request: Request, db: DbDep, settings: SettingsDep, auth: OptionalAuth) -> Response:
    if auth is not None:
        verify_csrf(request, auth, settings)
        service.logout(db, auth.session)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_session_cookie(response, settings)
    return response


@router.get(
    "/me",
    response_model=AuthResponse,
    responses={401: {"description": "No hay sesión iniciada (not_authenticated)"}},
    summary="Usuario de la sesión actual y su token CSRF",
)
def me(auth: CurrentAuth) -> AuthResponse:
    return AuthResponse(user=to_user_public(auth.user), csrf_token=auth.session.csrf_token)
