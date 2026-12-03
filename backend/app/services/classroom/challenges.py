"""Constructor de retos personalizados y sus versiones (Fase 8.2, docs/CONTRACT_PHASE8_X.md §4).

- Crear un reto genera la version 1 en borrador.
- Guardar cambios edita la ultima version si aun no se publico; si ya estaba publicada, crea
  una version nueva. Asi una version publicada NUNCA cambia y los intentos ya iniciados
  conservan sus condiciones.
- Publicar fija ``published_version`` = ultima version.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.classroom import Challenge, ChallengeVersion
from app.models.user import User
from app.services.classroom import classes, generator
from app.services.classroom.generator import GeneratedChallenge
from app.services.classroom.errors import (
    ChallengeClosedError,
    ChallengeNotFoundError,
    InvalidSpecError,
)
from app.services.classroom.spec import ChallengeSpec, SpecError, parse_spec, to_json
from app.services.lab.limits import as_utc, utc_now


@dataclass(frozen=True)
class Schedule:
    opens_at: datetime | None
    due_at: datetime | None
    max_attempts: int | None
    time_limit_minutes: int | None


def validate_schedule(schedule: Schedule) -> None:
    if schedule.opens_at and schedule.due_at and as_utc(schedule.due_at) <= as_utc(schedule.opens_at):
        raise InvalidSpecError("La fecha límite debe ser posterior a la de publicación.")
    if schedule.max_attempts is not None and not 1 <= schedule.max_attempts <= 50:
        raise InvalidSpecError("Los intentos permitidos deben estar entre 1 y 50.")
    if schedule.time_limit_minutes is not None and not 5 <= schedule.time_limit_minutes <= 480:
        raise InvalidSpecError("El tiempo disponible debe estar entre 5 y 480 minutos.")


def _parse(raw: Any) -> ChallengeSpec:
    try:
        return parse_spec(raw)
    except SpecError as exc:
        raise InvalidSpecError(str(exc)) from exc


def _new_version(challenge_id: str, version: int, spec: ChallengeSpec, schedule: Schedule) -> ChallengeVersion:
    return ChallengeVersion(
        challenge_id=challenge_id,
        version=version,
        title=spec.title,
        difficulty=spec.difficulty,
        base_points=spec.base_points,
        spec=to_json(spec),
        opens_at=schedule.opens_at,
        due_at=schedule.due_at,
        max_attempts=schedule.max_attempts,
        time_limit_minutes=schedule.time_limit_minutes,
        published_at=None,
        created_at=utc_now(),
    )


def generate(
    db: Session, teacher: User, class_id: str, theme: str, difficulty: int, length: str, seed: int | None
) -> GeneratedChallenge:
    """Genera un reto de ejemplo para el constructor. No guarda nada (docs/CONTRACT_PHASE8_4.md §2)."""
    classes.teacher_access(db, teacher, class_id)
    try:
        return generator.generate_challenge(theme, difficulty, length, seed)
    except SpecError as exc:
        raise InvalidSpecError(str(exc)) from exc


def create(db: Session, teacher: User, class_id: str, raw: Any, schedule: Schedule) -> Challenge:
    classes.teacher_access(db, teacher, class_id)
    spec = _parse(raw)
    validate_schedule(schedule)
    now = utc_now()
    challenge = Challenge(
        id=str(uuid.uuid4()),
        class_id=class_id,
        created_by=teacher.id,
        status="draft",
        published_version=None,
        latest_version=1,
        created_at=now,
        updated_at=now,
    )
    db.add(challenge)
    db.flush()
    db.add(_new_version(challenge.id, 1, spec, schedule))
    db.commit()
    return challenge


def get_version(db: Session, challenge_id: str, version: int) -> ChallengeVersion:
    row = db.scalar(
        select(ChallengeVersion).where(
            ChallengeVersion.challenge_id == challenge_id, ChallengeVersion.version == version
        )
    )
    if row is None:
        raise ChallengeNotFoundError()
    return row


def teacher_challenge(db: Session, teacher: User, class_id: str, challenge_id: str) -> Challenge:
    classes.teacher_access(db, teacher, class_id)
    challenge = db.get(Challenge, challenge_id)
    if challenge is None or challenge.class_id != class_id:
        raise ChallengeNotFoundError()
    return challenge


def update(db: Session, teacher: User, class_id: str, challenge_id: str, raw: Any, schedule: Schedule) -> Challenge:
    challenge = teacher_challenge(db, teacher, class_id, challenge_id)
    spec = _parse(raw)
    validate_schedule(schedule)
    latest = get_version(db, challenge.id, challenge.latest_version)
    if latest.published_at is None:
        # Borrador: se edita en el sitio.
        latest.title = spec.title
        latest.difficulty = spec.difficulty
        latest.base_points = spec.base_points
        latest.spec = to_json(spec)
        latest.opens_at = schedule.opens_at
        latest.due_at = schedule.due_at
        latest.max_attempts = schedule.max_attempts
        latest.time_limit_minutes = schedule.time_limit_minutes
    else:
        challenge.latest_version += 1
        db.add(_new_version(challenge.id, challenge.latest_version, spec, schedule))
    challenge.updated_at = utc_now()
    db.commit()
    return challenge


def publish(db: Session, teacher: User, class_id: str, challenge_id: str) -> Challenge:
    challenge = teacher_challenge(db, teacher, class_id, challenge_id)
    latest = get_version(db, challenge.id, challenge.latest_version)
    now = utc_now()
    if latest.published_at is None:
        latest.published_at = now
    challenge.published_version = latest.version
    challenge.status = "published"
    challenge.updated_at = now
    db.commit()
    return challenge


def archive(db: Session, teacher: User, class_id: str, challenge_id: str) -> Challenge:
    challenge = teacher_challenge(db, teacher, class_id, challenge_id)
    challenge.status = "archived"
    challenge.updated_at = utc_now()
    db.commit()
    return challenge


def list_for_class(db: Session, class_id: str, *, include_unpublished: bool) -> list[tuple[Challenge, ChallengeVersion]]:
    """Retos de la clase con la version que corresponde a quien mira.

    Docente: la ultima version (borrador o publicada). Estudiante: solo publicados y su
    version publicada.
    """
    query = select(Challenge).where(Challenge.class_id == class_id).order_by(Challenge.created_at)
    if not include_unpublished:
        query = query.where(Challenge.status == "published")
    result: list[tuple[Challenge, ChallengeVersion]] = []
    for challenge in db.scalars(query):
        number = challenge.latest_version if include_unpublished else challenge.published_version
        if number is None:
            continue
        result.append((challenge, get_version(db, challenge.id, number)))
    return result


def student_version(db: Session, user: User, class_id: str, challenge_id: str) -> tuple[Challenge, ChallengeVersion]:
    """Reto publicado visible para un miembro de la clase."""
    classes.access(db, user, class_id)
    challenge = db.get(Challenge, challenge_id)
    if (
        challenge is None
        or challenge.class_id != class_id
        or challenge.status != "published"
        or challenge.published_version is None
    ):
        raise ChallengeNotFoundError()
    return challenge, get_version(db, challenge.id, challenge.published_version)


def availability(version: ChallengeVersion, now: datetime | None = None) -> str:
    """'open', 'upcoming' (aun no abre) o 'closed' (paso la fecha limite)."""
    now = now or utc_now()
    if version.opens_at is not None and as_utc(version.opens_at) > now:
        return "upcoming"
    if version.due_at is not None and as_utc(version.due_at) <= now:
        return "closed"
    return "open"


def require_open(version: ChallengeVersion) -> None:
    state = availability(version)
    if state == "upcoming":
        raise ChallengeClosedError("Este reto todavía no está abierto.")
    if state == "closed":
        raise ChallengeClosedError("La fecha límite de este reto ya pasó.")
