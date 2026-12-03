"""Intentos de retos personalizados (Fase 8.2, docs/CONTRACT_PHASE8_X.md §5).

Mismo enfoque que las misiones oficiales: cada intento tiene su PROPIO entorno virtual
(``lab_sessions.kind = 'challenge'``), las ordenes se ejecutan en el simulador y los
objetivos se evaluan en modo lectura con el motor declarativo. El docente puede abrir un
intento de prueba (``is_preview``) sobre la ultima version, que nunca puntua.
"""

from __future__ import annotations

import posixpath
import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.classroom import Challenge, ChallengeAttempt, ChallengeVersion, Classroom
from app.models.lab import LabSession
from app.models.user import User
from app.schemas.lab import LabExecuteResponse
from app.services.classroom import challenges, classes, scoring
from app.services.classroom.errors import (
    ActiveChallengeAttemptError,
    AttemptsExhaustedError,
    ChallengeAttemptNotActiveError,
    ChallengeAttemptNotFoundError,
)
from app.services.classroom.spec import ChallengeSpec, parse_spec
from app.services.lab import facade
from app.services.lab.limits import LabLimits, as_utc, utc_now
from app.services.lab.session_service import EnvironmentBuilder, create_environment, session_lock
from app.services.lab.vfs import VirtualFileSystem
from app.services.missions.catalog import HOME
from app.services.missions.evaluator import load_snapshot, objective_met
from app.services.missions.lifecycle import (
    EMPTY_STATUS,
    INVALID_STATUS,
    SYNTAX_STATUSES,
    check_command_length,
)

_BASE_PATHS = frozenset({"/home", HOME})


@dataclass(frozen=True)
class ObjectiveState:
    key: str
    description: str
    completed: bool


@dataclass(frozen=True)
class AttemptView:
    attempt: ChallengeAttempt
    version: ChallengeVersion
    spec: ChallengeSpec
    objectives: list[ObjectiveState]
    hints: list[str]


@dataclass(frozen=True)
class ExecuteResult:
    execution: LabExecuteResponse
    objectives: list[ObjectiveState]


@dataclass(frozen=True)
class ValidateResult:
    completed: bool
    view: AttemptView
    award: scoring.Award | None


def spec_of(version: ChallengeVersion) -> ChallengeSpec:
    return parse_spec(version.spec)


def build_filesystem(spec: ChallengeSpec) -> EnvironmentBuilder:
    """Entorno inicial del reto: raiz, /home, /home/estudiante y los nodos del docente."""

    def builder(db: Session, session_id: str, limits: LabLimits) -> VirtualFileSystem:
        vfs = VirtualFileSystem.create_root(db, session_id, limits)
        home = vfs.create_directory(vfs.root, "home")
        vfs.create_directory(home, "estudiante")
        for entry in spec.initial_fs:
            if entry.path in _BASE_PATHS:
                continue
            parent_path, name = posixpath.split(entry.path)
            parent = vfs.resolve(parent_path, vfs.root)
            if entry.type == "directory":
                vfs.create_directory(parent, name)
            else:
                vfs.create_file(parent, name, entry.content or "", enforce_size=False)
        return vfs

    return builder


def _limits(settings: Settings) -> LabLimits:
    return LabLimits.from_settings(settings)


def _evaluate(db: Session, lab_session: LabSession, spec: ChallengeSpec, limits: LabLimits) -> list[ObjectiveState]:
    with session_lock(lab_session.id):
        snap = load_snapshot(db, lab_session, limits)
        return [
            ObjectiveState(objective.key, objective.description, objective_met(objective, snap))
            for objective in spec.objectives
        ]


def _archive(db: Session, lab_session_id: str | None) -> None:
    if lab_session_id is None:
        return
    lab_session = db.get(LabSession, lab_session_id)
    if lab_session is not None and lab_session.archived_at is None:
        lab_session.archived_at = utc_now()


def _expire_if_needed(db: Session, attempt: ChallengeAttempt, version: ChallengeVersion, settings: Settings) -> bool:
    """Caduca por inactividad (TTL de misiones) o por el tiempo disponible del reto."""
    if attempt.status != "active":
        return False
    now = utc_now()
    stale = as_utc(attempt.last_activity_at) < now - timedelta(hours=settings.MISSION_ATTEMPT_TTL_HOURS)
    over_time = (
        version.time_limit_minutes is not None
        and as_utc(attempt.started_at) + timedelta(minutes=version.time_limit_minutes) <= now
    )
    if not (stale or over_time):
        return False
    result = db.execute(
        update(ChallengeAttempt)
        .where(ChallengeAttempt.id == attempt.id, ChallengeAttempt.status == "active")
        .values(status="expired", ended_at=now)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount == 1:
        _archive(db, attempt.lab_session_id)
        db.commit()
        db.refresh(attempt)
        return True
    return False


def _view(db: Session, attempt: ChallengeAttempt, settings: Settings, *, evaluate: bool = True) -> AttemptView:
    version = challenges.get_version(db, attempt.challenge_id, attempt.version)
    spec = spec_of(version)
    done = set(attempt.objectives_done or [])
    objectives = [ObjectiveState(o.key, o.description, o.key in done) for o in spec.objectives]
    if evaluate and attempt.status == "active" and attempt.lab_session_id:
        lab_session = db.get(LabSession, attempt.lab_session_id)
        if lab_session is not None and lab_session.archived_at is None:
            objectives = _evaluate(db, lab_session, spec, _limits(settings))
    return AttemptView(
        attempt=attempt,
        version=version,
        spec=spec,
        objectives=objectives,
        hints=list(spec.hints[: attempt.hints_used]),
    )


def get_attempt(db: Session, user: User, attempt_id: str, settings: Settings) -> ChallengeAttempt:
    attempt = db.get(ChallengeAttempt, attempt_id)
    if attempt is None or attempt.user_id != user.id:
        raise ChallengeAttemptNotFoundError()
    version = challenges.get_version(db, attempt.challenge_id, attempt.version)
    _expire_if_needed(db, attempt, version, settings)
    return attempt


def view(db: Session, user: User, attempt_id: str, settings: Settings) -> AttemptView:
    return _view(db, get_attempt(db, user, attempt_id, settings), settings)


def _active(db: Session, user_id: int, challenge_id: str) -> ChallengeAttempt | None:
    return db.scalar(
        select(ChallengeAttempt).where(
            ChallengeAttempt.user_id == user_id,
            ChallengeAttempt.challenge_id == challenge_id,
            ChallengeAttempt.status == "active",
        )
    )


def start(
    db: Session, user: User, class_id: str, challenge_id: str, settings: Settings, *, preview: bool = False
) -> tuple[AttemptView, bool]:
    """Inicia (o reanuda) un intento. ``preview`` = prueba del docente sobre la ultima version."""
    if preview:
        challenge = challenges.teacher_challenge(db, user, class_id, challenge_id)
        version = challenges.get_version(db, challenge.id, challenge.latest_version)
    else:
        found = classes.access(db, user, class_id)
        if found.role != "student":
            # El docente prueba sus retos en modo vista previa.
            challenge = challenges.teacher_challenge(db, user, class_id, challenge_id)
            version = challenges.get_version(db, challenge.id, challenge.latest_version)
            preview = True
        else:
            challenge, version = challenges.student_version(db, user, class_id, challenge_id)

    active = _active(db, user.id, challenge.id)
    if active is not None:
        active_version = challenges.get_version(db, active.challenge_id, active.version)
        if not _expire_if_needed(db, active, active_version, settings):
            if active.is_preview == preview and (not preview or active.version == version.version):
                return _view(db, active, settings), False
            # Un intento de otra version o modo: se cierra para empezar limpio.
            active.status = "abandoned"
            active.ended_at = utc_now()
            _archive(db, active.lab_session_id)
            db.commit()

    if not preview:
        challenges.require_open(version)
        used = db.scalar(
            select(func.count()).select_from(ChallengeAttempt).where(
                ChallengeAttempt.user_id == user.id,
                ChallengeAttempt.challenge_id == challenge.id,
                ChallengeAttempt.is_preview.is_(False),
            )
        ) or 0
        if version.max_attempts is not None and used >= version.max_attempts:
            raise AttemptsExhaustedError()

    spec = spec_of(version)
    number = (
        db.scalar(
            select(func.max(ChallengeAttempt.attempt_number)).where(
                ChallengeAttempt.user_id == user.id, ChallengeAttempt.challenge_id == challenge.id
            )
        )
        or 0
    ) + 1
    now = utc_now()
    try:
        lab_session = create_environment(
            db, _limits(settings), user_id=user.id, kind="challenge", builder=build_filesystem(spec)
        )
        attempt = ChallengeAttempt(
            id=str(uuid.uuid4()),
            class_id=class_id,
            challenge_id=challenge.id,
            version=version.version,
            user_id=user.id,
            lab_session_id=lab_session.id,
            status="active",
            is_preview=preview,
            attempt_number=number,
            started_at=now,
            last_activity_at=now,
            objectives_total=len(spec.objectives),
            objectives_done=[],
            failed_commands={},
        )
        db.add(attempt)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        winner = _active(db, user.id, challenge.id)
        if winner is not None:
            return _view(db, winner, settings), False
        raise ActiveChallengeAttemptError() from exc
    return _view(db, attempt, settings), True


def _require_active(db: Session, attempt: ChallengeAttempt) -> LabSession:
    if attempt.status != "active" or attempt.lab_session_id is None:
        raise ChallengeAttemptNotActiveError()
    lab_session = db.get(LabSession, attempt.lab_session_id)
    if lab_session is None or lab_session.archived_at is not None:
        raise ChallengeAttemptNotActiveError()
    return lab_session


def execute(db: Session, user: User, attempt_id: str, command: str, settings: Settings) -> ExecuteResult:
    limits = _limits(settings)
    attempt = get_attempt(db, user, attempt_id, settings)
    lab_session = _require_active(db, attempt)
    check_command_length(command, limits)
    version = challenges.get_version(db, attempt.challenge_id, attempt.version)
    spec = spec_of(version)

    execution = facade.execute(db, lab_session, command, limits)
    results = _evaluate(db, lab_session, spec, limits)
    if execution.status != EMPTY_STATUS:
        failed = dict(attempt.failed_commands or {})
        if not execution.success:
            name = execution.parsed.name if execution.parsed else (command.split() or ["?"])[0][:24]
            failed[name] = int(failed.get(name, 0)) + 1
        result = db.execute(
            update(ChallengeAttempt)
            .where(ChallengeAttempt.id == attempt.id, ChallengeAttempt.status == "active")
            .values(
                commands_total=ChallengeAttempt.commands_total + 1,
                commands_success=ChallengeAttempt.commands_success + (1 if execution.success else 0),
                commands_failed=ChallengeAttempt.commands_failed + (0 if execution.success else 1),
                syntax_errors=ChallengeAttempt.syntax_errors + (1 if execution.status in SYNTAX_STATUSES else 0),
                invalid_operations=ChallengeAttempt.invalid_operations
                + (1 if execution.status == INVALID_STATUS else 0),
                objectives_completed=sum(1 for item in results if item.completed),
                objectives_done=[item.key for item in results if item.completed],
                failed_commands=failed,
                last_activity_at=utc_now(),
            )
            .execution_options(synchronize_session=False)
        )
        db.commit()
        if result.rowcount != 1:
            raise ChallengeAttemptNotActiveError()
    return ExecuteResult(execution=execution, objectives=results)


def hint(db: Session, user: User, attempt_id: str, settings: Settings) -> AttemptView:
    """Revela la siguiente pista. Afecta solo a la bonificacion opcional por autonomia."""
    attempt = get_attempt(db, user, attempt_id, settings)
    _require_active(db, attempt)
    version = challenges.get_version(db, attempt.challenge_id, attempt.version)
    total = len(spec_of(version).hints)
    if attempt.hints_used < total:
        db.execute(
            update(ChallengeAttempt)
            .where(
                ChallengeAttempt.id == attempt.id,
                ChallengeAttempt.status == "active",
                ChallengeAttempt.hints_used < total,
            )
            .values(hints_used=ChallengeAttempt.hints_used + 1, last_activity_at=utc_now())
            .execution_options(synchronize_session=False)
        )
        db.commit()
        db.refresh(attempt)
    return _view(db, attempt, settings)


def validate(
    db: Session, user: User, attempt_id: str, settings: Settings, *, predictor: Any | None = None
) -> ValidateResult:
    """Completa el intento si se cumplen todos los objetivos y entrega los puntos de clase."""
    attempt = get_attempt(db, user, attempt_id, settings)
    if attempt.status == "completed":
        return ValidateResult(True, _view(db, attempt, settings, evaluate=False), scoring.award_of(db, attempt))
    lab_session = _require_active(db, attempt)
    version = challenges.get_version(db, attempt.challenge_id, attempt.version)
    spec = spec_of(version)
    results = _evaluate(db, lab_session, spec, _limits(settings))
    done = [item.key for item in results if item.completed]
    if len(done) < len(results):
        attempt.objectives_done = done
        attempt.objectives_completed = len(done)
        attempt.last_activity_at = utc_now()
        db.commit()
        return ValidateResult(False, _view(db, attempt, settings, evaluate=False), None)

    now = utc_now()
    updated = db.execute(
        update(ChallengeAttempt)
        .where(ChallengeAttempt.id == attempt.id, ChallengeAttempt.status == "active")
        .values(
            status="completed",
            ended_at=now,
            last_activity_at=now,
            objectives_done=done,
            objectives_completed=len(done),
        )
        .execution_options(synchronize_session=False)
    )
    if updated.rowcount != 1:
        db.rollback()
        raise ChallengeAttemptNotActiveError()
    _archive(db, attempt.lab_session_id)
    db.commit()
    db.refresh(attempt)

    award: scoring.Award | None = None
    if not attempt.is_preview:
        classroom = db.get(Classroom, attempt.class_id)
        assert classroom is not None
        award = scoring.award(db, attempt, version, classroom, predictor)
        db.refresh(attempt)
    return ValidateResult(True, _view(db, attempt, settings, evaluate=False), award)


def abandon(db: Session, user: User, attempt_id: str, settings: Settings) -> AttemptView:
    attempt = get_attempt(db, user, attempt_id, settings)
    if attempt.status != "active":
        raise ChallengeAttemptNotActiveError()
    attempt.status = "abandoned"
    attempt.ended_at = utc_now()
    _archive(db, attempt.lab_session_id)
    db.commit()
    return _view(db, attempt, settings, evaluate=False)


# ---------------------------------------------------------------------------
# Integracion con el tutor (docs/CONTRACT_PHASE8_X.md §6)
# ---------------------------------------------------------------------------
def active_for_session(db: Session, lab_session: LabSession) -> tuple[ChallengeAttempt, ChallengeSpec] | None:
    if lab_session.kind != "challenge":
        return None
    attempt = db.scalar(
        select(ChallengeAttempt).where(
            ChallengeAttempt.lab_session_id == lab_session.id, ChallengeAttempt.status == "active"
        )
    )
    if attempt is None:
        return None
    version = db.scalar(
        select(ChallengeVersion).where(
            ChallengeVersion.challenge_id == attempt.challenge_id,
            ChallengeVersion.version == attempt.version,
        )
    )
    if version is None:
        return None
    return attempt, spec_of(version)


def tutor_mode(db: Session, lab_session: LabSession) -> str:
    """Modo del tutor que fijo el docente. Sin intento activo, el tutor queda desactivado."""
    found = active_for_session(db, lab_session)
    return found[1].tutor if found else "off"


def record_tutor_use(db: Session, lab_session: LabSession) -> None:
    found = active_for_session(db, lab_session)
    if found is None:
        return
    db.execute(
        update(ChallengeAttempt)
        .where(ChallengeAttempt.id == found[0].id, ChallengeAttempt.status == "active")
        .values(tutor_requests=ChallengeAttempt.tutor_requests + 1, last_activity_at=utc_now())
        .execution_options(synchronize_session=False)
    )
    db.commit()


def attempts_used(db: Session, user_id: int, challenge: Challenge) -> int:
    return db.scalar(
        select(func.count()).select_from(ChallengeAttempt).where(
            ChallengeAttempt.user_id == user_id,
            ChallengeAttempt.challenge_id == challenge.id,
            ChallengeAttempt.is_preview.is_(False),
        )
    ) or 0
