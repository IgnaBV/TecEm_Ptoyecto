"""Laboratorio personal de un usuario autenticado (docs/CONTRACT_PHASE5_1.md §2.3, §6 y §7.1).

Un unico laboratorio personal activo por usuario (indice parcial en BD). Los archivados se
conservan y nunca se borran.
"""

from __future__ import annotations

import secrets
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.lab import LabSession
from app.services.lab import session_service
from app.services.lab.session_service import (
    LabSessionError,
    LabSessionNotFoundError,
    LabTokenInvalidError,
    LabTokenMissingError,
    hash_token,
    is_expired,
    session_lock,
    token_matches,
)
from app.services.lab.limits import LabLimits


class PersonalLabNotFoundError(LabSessionError):
    code = "personal_lab_not_found"
    message = "Todavía no tienes un laboratorio personal."


class PersonalLabExistsError(LabSessionError):
    code = "personal_lab_exists"
    message = "Ya tienes un laboratorio personal activo. Elige cuál quieres usar."


class AlreadyClaimedError(LabSessionError):
    code = "already_claimed"
    message = "Este laboratorio ya está vinculado a tu cuenta."


def active_personal_lab(db: Session, user_id: int) -> LabSession | None:
    """Laboratorio personal activo. Los entornos de mision (kind 'mission') no cuentan."""
    return db.scalar(
        select(LabSession).where(
            LabSession.user_id == user_id,
            LabSession.kind == "lab",
            LabSession.archived_at.is_(None),
        )
    )


def ensure_personal_lab(db: Session, limits: LabLimits, user_id: int) -> tuple[LabSession, bool]:
    """Devuelve ``(laboratorio, creado)``. Idempotente: si ya existe, no crea nada."""
    existing = active_personal_lab(db, user_id)
    if existing is not None:
        return existing, False
    try:
        return session_service.create_personal_session(db, limits, user_id), True
    except IntegrityError:
        # Dos peticiones simultaneas: la segunda ya encuentra el laboratorio creado por la primera.
        db.rollback()
        existing = active_personal_lab(db, user_id)
        if existing is None:
            raise
        return existing, False


def claim_session(
    db: Session,
    *,
    user_id: int,
    session_id: str,
    token: str | None,
    replace_active: bool,
    limits: LabLimits,
    now: datetime,
) -> LabSession:
    """Vincula un laboratorio anonimo a la cuenta (§7.1), en una sola transaccion."""
    with session_lock(session_id):
        try:
            lab_session = session_service.find_session(db, session_id)
            # Un entorno de mision nunca se vincula: se trata como inexistente (Fase 6 §1).
            if lab_session is None or lab_session.archived_at is not None:
                raise LabSessionNotFoundError()
            if lab_session.kind == "mission":
                raise LabSessionNotFoundError()
            if lab_session.user_id == user_id:
                raise AlreadyClaimedError()
            if lab_session.user_id is not None:
                raise LabSessionNotFoundError()
            if not token:
                raise LabTokenMissingError()
            if is_expired(lab_session, limits):
                raise LabSessionNotFoundError()
            if not token_matches(token, lab_session.token_hash):
                raise LabTokenInvalidError()

            active = active_personal_lab(db, user_id)
            if active is not None:
                if not replace_active:
                    raise PersonalLabExistsError()
                active.archived_at = now
                db.flush()  # libera el indice unico parcial antes de asignar el nuevo

            lab_session.user_id = user_id
            lab_session.claimed_at = now
            lab_session.token_hash = hash_token(secrets.token_urlsafe(32))  # invalida el token anonimo
            db.commit()
        except IntegrityError:
            db.rollback()
            raise PersonalLabExistsError() from None
        except Exception:
            db.rollback()
            raise
    return lab_session
