"""Utilidades de los tests de progreso (Fase 6): usuarios, intentos y fechas fijas."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.database import session as db_session
from app.database.init_db import init_db
from app.models.mission import MissionAttempt, MissionHelpEvent
from app.models.user import User

PASSWORD = "frase de paso segura 2026"
T0 = datetime(2026, 1, 10, 9, 0, tzinfo=UTC)


def at(hours: float = 0.0, minutes: float = 0.0) -> datetime:
    """Instante fijo a partir de T0."""
    return T0 + timedelta(hours=hours, minutes=minutes)


def ensure_db() -> None:
    init_db()


def open_db() -> Session:
    ensure_db()
    return db_session.SessionLocal()


def make_user(db: Session) -> User:
    """Usuario nuevo sin sesiones web (para pruebas de servicio)."""
    tag = uuid.uuid4().hex[:10]
    now = at()
    user = User(
        username=f"prog{tag}",
        email=f"prog{tag}@example.com",
        display_name="Estudiante de progreso",
        password_hash="no-login",
        role="STUDENT",
        status="ACTIVE",
        created_at=now,
        updated_at=now,
        last_login_at=None,
    )
    db.add(user)
    db.flush()
    return user


def make_attempt(
    db: Session,
    user_id: int,
    mission_id: str,
    *,
    status: str = "completed",
    attempt_number: int = 1,
    started_at: datetime | None = None,
    ended_at: datetime | None = None,
    last_activity_at: datetime | None = None,
    commands_total: int = 0,
    commands_success: int = 0,
    is_replay: bool = False,
    objectives_total: int = 1,
    lab_session_id: str | None = None,
) -> MissionAttempt:
    """Inserta un intento (sin commit). Los fallos se derivan de total y exitos."""
    started = started_at or at()
    if status != "active" and ended_at is None:
        ended_at = started + timedelta(minutes=5)
    attempt = MissionAttempt(
        id=str(uuid.uuid4()),
        user_id=user_id,
        mission_id=mission_id,
        lab_session_id=lab_session_id,
        status=status,
        attempt_number=attempt_number,
        is_replay=is_replay,
        started_at=started,
        last_activity_at=last_activity_at or ended_at or started,
        ended_at=ended_at if status != "active" else None,
        restarts=0,
        validation_requests=0,
        commands_total=commands_total,
        commands_success=commands_success,
        commands_failed=commands_total - commands_success,
        syntax_errors=0,
        invalid_operations=0,
        objectives_total=objectives_total,
        objectives_completed=objectives_total if status == "completed" else 0,
        features_snapshot=None,
    )
    db.add(attempt)
    db.flush()
    return attempt


def add_help(db: Session, attempt_id: str, kind: str, hint_level: int | None = None) -> None:
    db.add(
        MissionHelpEvent(
            attempt_id=attempt_id,
            kind=kind,
            hint_level=hint_level,
            created_at=at(),
        )
    )
    db.flush()
