"""Logros (docs/CONTRACT_PHASE6.md §7). Reconocimientos visuales: no dan XP.

Se evaluan en la transaccion de ``validate``. Cada insercion va en un savepoint y la
unicidad ``(user_id, achievement_id)`` evita duplicados. Ninguna funcion hace commit.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.mission import Mission, MissionAttempt
from app.models.progress import Achievement, UserAchievement
from app.services.lab.limits import as_utc
from app.services.progress.achievements_catalog import ACHIEVEMENTS, AchievementSpec

CONSTANCIA_MIN_DAYS = 3


@dataclass(frozen=True)
class AchievementStatus:
    """Logro del catalogo con el estado de un estudiante."""

    id: str
    title: str
    description: str
    earned: bool
    earned_at: datetime | None


def _available_achievement_ids(db: Session) -> set[str]:
    """Ids del catalogo de codigo que estan marcados como disponibles en la base."""
    catalog_ids = {spec.id for spec in ACHIEVEMENTS}
    rows = db.scalars(select(Achievement.id).where(Achievement.available.is_(True))).all()
    return catalog_ids & set(rows)


def _completed_mission_ids(db: Session, user_id: int) -> set[str]:
    rows = db.scalars(
        select(MissionAttempt.mission_id)
        .where(MissionAttempt.user_id == user_id, MissionAttempt.status == "completed")
        .distinct()
    ).all()
    return set(rows)


def _available_mission_ids(db: Session, chapter: int | None = None) -> set[str]:
    statement = select(Mission.id).where(Mission.available.is_(True))
    if chapter is not None:
        statement = statement.where(Mission.chapter == chapter)
    return set(db.scalars(statement).all())


def _completion_dates(db: Session, user_id: int) -> set[date]:
    """Dias naturales UTC distintos en los que el estudiante completo un intento."""
    ended = db.scalars(
        select(MissionAttempt.ended_at).where(
            MissionAttempt.user_id == user_id,
            MissionAttempt.status == "completed",
            MissionAttempt.ended_at.is_not(None),
        )
    ).all()
    return {as_utc(value).date() for value in ended if value is not None}


def _all_available_done(db: Session, chapter: int | None, completed: set[str]) -> bool:
    available = _available_mission_ids(db, chapter)
    return bool(available) and available <= completed


def _condition_met(
    achievement_id: str, db: Session, attempt: MissionAttempt, completed: set[str]
) -> bool:
    if achievement_id == "primer-paso":
        return len(completed) >= 1
    if achievement_id == "explorador":
        return _all_available_done(db, 1, completed)
    if achievement_id == "organizador":
        return _all_available_done(db, 2, completed)
    if achievement_id == "sin-errores":
        return attempt.commands_total > 0 and attempt.commands_failed == 0
    if achievement_id == "constancia":
        return len(_completion_dates(db, attempt.user_id)) >= CONSTANCIA_MIN_DAYS
    if achievement_id == "maestro-terminal":
        return _all_available_done(db, None, completed)
    return False


def _grant(db: Session, attempt: MissionAttempt, achievement_id: str, now: datetime) -> bool:
    """Inserta el logro dentro de un savepoint. Devuelve False si ya lo tenia."""
    try:
        with db.begin_nested():
            db.add(
                UserAchievement(
                    user_id=attempt.user_id,
                    achievement_id=achievement_id,
                    attempt_id=attempt.id,
                    earned_at=now,
                )
            )
            db.flush()
    except IntegrityError:
        return False
    return True


def evaluate_on_completion(db: Session, attempt: MissionAttempt, now: datetime) -> list[AchievementSpec]:
    """Evalua los logros tras completar ``attempt`` y devuelve solo los nuevos.

    El llamador debe haber marcado el intento como ``completed`` antes de llamar.
    """
    db.flush()
    available = _available_achievement_ids(db)
    completed = _completed_mission_ids(db, attempt.user_id)
    unlocked: list[AchievementSpec] = []
    for spec in ACHIEVEMENTS:
        if spec.id not in available:
            continue
        if not _condition_met(spec.id, db, attempt, completed):
            continue
        if _grant(db, attempt, spec.id, now):
            unlocked.append(spec)
    return unlocked


def achievements_for_attempt(db: Session, attempt_id: str) -> list[AchievementSpec]:
    """Logros obtenidos en un intento, en orden de catalogo."""
    earned_ids = set(
        db.scalars(
            select(UserAchievement.achievement_id).where(UserAchievement.attempt_id == attempt_id)
        ).all()
    )
    return [spec for spec in sorted(ACHIEVEMENTS, key=lambda s: s.position) if spec.id in earned_ids]


def list_for_user(db: Session, user_id: int) -> list[AchievementStatus]:
    """Catalogo disponible con el estado del estudiante (earned / earned_at)."""
    earned = {
        row.achievement_id: row.earned_at
        for row in db.scalars(
            select(UserAchievement).where(UserAchievement.user_id == user_id)
        ).all()
    }
    rows = db.scalars(
        select(Achievement).where(Achievement.available.is_(True)).order_by(Achievement.position)
    ).all()
    return [
        AchievementStatus(
            id=row.id,
            title=row.title,
            description=row.description,
            earned=row.id in earned,
            earned_at=as_utc(earned[row.id]) if row.id in earned else None,
        )
        for row in rows
    ]
