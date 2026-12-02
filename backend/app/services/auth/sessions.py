"""Sesiones de autenticacion (docs/CONTRACT_PHASE5_1.md §5.1 y §5.3).

La cookie lleva un token aleatorio; en la base solo queda su SHA-256. El
``csrf_token`` se guarda en claro porque se devuelve en ``/auth/me``.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.auth_session import AuthSession
from app.models.user import User
from app.services.auth import clock
from app.services.auth.clock import as_utc

# last_used_at se escribe como mucho cada 5 minutos.
LAST_USED_UPDATE_INTERVAL = timedelta(minutes=5)


@dataclass(frozen=True)
class IssuedSession:
    token: str
    csrf_token: str
    record: AuthSession


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(db: Session, user: User, settings: Settings) -> IssuedSession:
    """Crea una sesion (sin confirmar) y revoca la mas antigua si se supera el limite."""
    now = clock.now()
    token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    record = AuthSession(
        id=str(uuid.uuid4()),
        user_id=user.id,
        token_hash=hash_token(token),
        csrf_token=csrf_token,
        created_at=now,
        last_used_at=now,
        expires_at=now + timedelta(hours=settings.AUTH_SESSION_TTL_HOURS),
    )
    db.add(record)
    db.flush()
    _revoke_excess(db, user.id, settings.AUTH_MAX_SESSIONS_PER_USER, now)
    return IssuedSession(token=token, csrf_token=csrf_token, record=record)


def _revoke_excess(db: Session, user_id: int, max_sessions: int, now: datetime) -> None:
    rows = db.scalars(
        select(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .order_by(AuthSession.created_at, AuthSession.id)
    ).all()
    live = [row for row in rows if as_utc(row.expires_at) > now]
    for row in live[: max(0, len(live) - max_sessions)]:
        row.revoked_at = now


def find_active(db: Session, token: str | None) -> tuple[User, AuthSession] | None:
    """Usuario y sesion si la cookie es valida: no revocada, no caducada y cuenta ACTIVE."""
    if not token:
        return None
    now = clock.now()
    record = db.scalar(select(AuthSession).where(AuthSession.token_hash == hash_token(token)))
    if record is None or record.revoked_at is not None or as_utc(record.expires_at) <= now:
        return None
    user = db.get(User, record.user_id)
    if user is None or user.status != "ACTIVE":
        return None
    if now - as_utc(record.last_used_at) >= LAST_USED_UPDATE_INTERVAL:
        record.last_used_at = now
        db.commit()
    return user, record


def revoke(db: Session, record: AuthSession) -> None:
    record.revoked_at = clock.now()
    db.commit()
