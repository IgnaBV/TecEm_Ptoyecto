"""Dependencias de autenticacion: sesion por cookie, CSRF y cookies (docs/CONTRACT_PHASE5_1.md §5).

- ``get_current_auth``: ``AuthContext`` o ``None``.
- ``require_user``: 401 ``not_authenticated`` si no hay sesion valida.
- ``require_csrf``: 403 ``csrf_failed`` si falta o no coincide ``X-CSRF-Token``, o si
  llega un ``Origin`` que no esta en ``CORS_ORIGINS``.
"""

from __future__ import annotations

import hmac
from typing import Annotated, NamedTuple

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.models.auth_session import AuthSession
from app.models.user import User
from app.services.auth import sessions
from app.services.auth.errors import AuthError, CsrfFailedError, NotAuthenticatedError

CSRF_HEADER = "X-CSRF-Token"
AUTH_COOKIE_PATH = "/api"

DbDep = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


class AuthContext(NamedTuple):
    user: User
    session: AuthSession


def auth_error(exc: AuthError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})


def get_current_auth(request: Request, db: DbDep, settings: SettingsDep) -> AuthContext | None:
    found = sessions.find_active(db, request.cookies.get(settings.AUTH_COOKIE_NAME))
    return AuthContext(*found) if found is not None else None


OptionalAuth = Annotated[AuthContext | None, Depends(get_current_auth)]


def require_user(auth: OptionalAuth) -> AuthContext:
    if auth is None:
        raise auth_error(NotAuthenticatedError())
    return auth


CurrentAuth = Annotated[AuthContext, Depends(require_user)]


def verify_origin(request: Request, settings: Settings) -> None:
    origin = request.headers.get("origin")
    if origin is not None and origin not in settings.CORS_ORIGINS:
        raise auth_error(CsrfFailedError())


def verify_csrf(request: Request, auth: AuthContext, settings: Settings) -> None:
    verify_origin(request, settings)
    token = request.headers.get(CSRF_HEADER)
    if token is None or not hmac.compare_digest(
        token.encode("utf-8"), auth.session.csrf_token.encode("utf-8")
    ):
        raise auth_error(CsrfFailedError())


def require_csrf(request: Request, auth: CurrentAuth, settings: SettingsDep) -> AuthContext:
    verify_csrf(request, auth, settings)
    return auth


CsrfAuth = Annotated[AuthContext, Depends(require_csrf)]


def set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        key=settings.AUTH_COOKIE_NAME,
        value=token,
        max_age=settings.AUTH_SESSION_TTL_HOURS * 3600,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite=settings.AUTH_COOKIE_SAMESITE,
        path=AUTH_COOKIE_PATH,
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.AUTH_COOKIE_NAME,
        path=AUTH_COOKIE_PATH,
        secure=settings.auth_cookie_secure,
        httponly=True,
        samesite=settings.AUTH_COOKIE_SAMESITE,
    )
