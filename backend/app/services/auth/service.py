"""Casos de uso de autenticacion: registro, inicio de sesion, cierre y perfil (§4, §5).

Los errores de dominio son ``AuthError`` (ver errors.py). Nunca se registra
la contrasena, el token, el hash ni el csrf_token.
"""

from __future__ import annotations

import hashlib
import logging

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.auth_session import AuthSession
from app.models.user import User
from app.services.auth import clock, sessions
from app.services.auth.errors import (
    AccountDisabledError,
    EmailTakenError,
    InvalidCredentialsError,
    UsernameTakenError,
)
from app.services.auth.passwords import (
    hash_password,
    needs_rehash,
    verify_against_dummy,
    verify_password,
)
from app.services.auth.sessions import IssuedSession

logger = logging.getLogger(__name__)


def _ensure_available(db: Session, username: str, email: str) -> None:
    if db.scalar(select(User.id).where(User.username == username)) is not None:
        raise UsernameTakenError()
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise EmailTakenError()


def register(
    db: Session,
    *,
    username: str,
    email: str,
    display_name: str,
    password: str,
    settings: Settings,
) -> tuple[User, IssuedSession]:
    """Crea una cuenta STUDENT/ACTIVE y deja la sesion iniciada."""
    _ensure_available(db, username, email)
    now = clock.now()
    user = User(
        username=username,
        email=email,
        display_name=display_name,
        password_hash=hash_password(password),
        role="STUDENT",
        status="ACTIVE",
        created_at=now,
        updated_at=now,
        last_login_at=now,
    )
    try:
        db.add(user)
        db.flush()
        issued = sessions.create_session(db, user, settings)
        db.commit()
    except IntegrityError:
        db.rollback()
        _ensure_available(db, username, email)  # relanza el 409 si la colision fue de usuario o correo
        raise
    return user, issued


def _log_failed_login(email: str) -> None:
    short = hashlib.sha256(email.encode("utf-8")).hexdigest()[:12]
    logger.info("Inicio de sesión fallido (correo %s)", short)


def login(db: Session, *, email: str, password: str, settings: Settings) -> tuple[User, IssuedSession]:
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        verify_against_dummy(password)  # mismo coste que con una cuenta existente
        _log_failed_login(email)
        raise InvalidCredentialsError()
    if not verify_password(user.password_hash, password):
        _log_failed_login(email)
        raise InvalidCredentialsError()
    if user.status != "ACTIVE":
        raise AccountDisabledError()
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    user.last_login_at = clock.now()
    issued = sessions.create_session(db, user, settings)
    db.commit()
    return user, issued


def logout(db: Session, record: AuthSession) -> None:
    sessions.revoke(db, record)


def update_profile(db: Session, user: User, display_name: str) -> User:
    user.display_name = display_name
    user.updated_at = clock.now()
    db.commit()
    return user
