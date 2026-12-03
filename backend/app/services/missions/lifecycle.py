"""Ciclo de vida de los intentos de mision (docs/CONTRACT_PHASE6.md §4).

Operaciones: start, get_active, get_attempt, execute, validate, hint, restart y abandon.
Todo se filtra por el usuario de la cookie: un intento ajeno es 404. Ninguna operacion
confia en el cliente para XP, estado ni prerrequisitos.

Candado: ``engine.execute`` y ``reset_session`` toman ``session_lock`` por dentro (no es
reentrante), asi que nunca se llaman dentro de un bloque ``session_lock``. Solo la lectura
y evaluacion del entorno usan el candado, y los contadores se actualizan despues con
UPDATE condicionales (``WHERE status = 'active'``).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from fastapi.exceptions import RequestValidationError
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.lab import LabSession
from app.models.mission import Mission, MissionAttempt, MissionHelpEvent
from app.models.progress import XpTransaction
from app.schemas.lab import LabExecuteResponse
from app.services.lab import facade
from app.services.lab.limits import LabLimits, as_utc, utc_now
from app.services.lab.session_service import create_environment, reset_session, session_lock
from app.services.missions.catalog import MissionSpec, get_mission
from app.services.missions.environment import build_mission_filesystem
from app.services.missions.evaluator import ObjectiveResult, evaluate_objectives, load_snapshot
from app.services.missions.rate_limit import get_start_rate_limiter
from app.services.progress import achievements, adaptive_bonus, adaptive_features, autonomy, rewards
from app.services.progress import help_events
from app.services.progress.achievements_catalog import AchievementSpec
from app.services.progress.levels import LevelInfo, level_for
from app.services.ranking.leaderboard import snapshot_for

HINT_LEVELS_TOTAL = 3
HINT_KIND = "hint"
SYNTAX_STATUSES = frozenset({"syntax_error", "unsupported", "unknown_command"})
INVALID_STATUS = "invalid_operation"
EMPTY_STATUS = "empty"


# ---------------------------------------------------------------------------
# Errores (el endpoint los traduce a HTTP con code/message y, si hay, extra en detail)
# ---------------------------------------------------------------------------
class MissionError(Exception):
    status_code = 400
    code = "mission_error"
    message = "Error de misiones"

    def __init__(self, message: str | None = None, *, extra: dict[str, str] | None = None) -> None:
        super().__init__(message or self.message)
        self.message = message or self.message
        self.extra: dict[str, str] = dict(extra or {})


class MissionNotFoundError(MissionError):
    status_code = 404
    code = "mission_not_found"
    message = "La misión no existe o no está disponible."


class MissionLockedError(MissionError):
    status_code = 403
    code = "mission_locked"
    message = "Esta misión está bloqueada."


class ActiveAttemptExistsError(MissionError):
    status_code = 409
    code = "active_attempt_exists"
    message = "Ya tienes una misión en curso. Termínala o abandónala antes de empezar otra."


class AttemptNotFoundError(MissionError):
    status_code = 404
    code = "attempt_not_found"
    message = "El intento no existe."


class AttemptNotActiveError(MissionError):
    status_code = 409
    code = "attempt_not_active"
    message = "El intento ya no está activo."


class AssistanceConfirmationRequiredError(MissionError):
    status_code = 409
    code = "assistance_confirmation_required"
    message = (
        "Esta pista te orientará directamente sobre la misión. Si decides recibirla, dejarás de "
        "ser elegible para la bonificación por autonomía del 5 %. Tu XP base y las demás "
        "bonificaciones no se verán afectadas."
    )


class MissionRateLimitedError(MissionError):
    status_code = 429
    code = "mission_rate_limited"
    message = "Has iniciado demasiadas misiones en poco tiempo. Inténtalo más tarde."


# ---------------------------------------------------------------------------
# Resultados (los esquemas los construye presenter.py)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ExecuteOutcome:
    execution: LabExecuteResponse
    objectives: list[ObjectiveResult]


@dataclass(frozen=True)
class CompletionData:
    xp_awarded: int
    reward_status: str
    base_xp: int
    bonus_xp: int
    bonus: adaptive_bonus.BonusBreakdown | None
    xp_total: int
    level: LevelInfo
    level_up: bool
    previous_level: int
    achievements_unlocked: list[AchievementSpec]
    next_mission_id: str | None


@dataclass(frozen=True)
class ValidateOutcome:
    attempt: MissionAttempt
    spec: MissionSpec
    completed: bool
    already_completed: bool
    objectives: list[ObjectiveResult]
    summary: CompletionData | None


@dataclass(frozen=True)
class HintOutcome:
    revealed: list[tuple[int, str]]
    total: int


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def _limits(settings: Settings) -> LabLimits:
    return LabLimits.from_settings(settings)


def _reload(db: Session, attempt_id: str) -> MissionAttempt:
    attempt = db.get(MissionAttempt, attempt_id, populate_existing=True)
    if attempt is None:
        raise AttemptNotFoundError()
    return attempt


def _spec_or_raise(mission_id: str) -> MissionSpec:
    spec = get_mission(mission_id)
    if spec is None:
        raise MissionNotFoundError()
    return spec


def _completed_mission_ids(db: Session, user_id: int) -> set[str]:
    return set(
        db.scalars(
            select(MissionAttempt.mission_id)
            .where(MissionAttempt.user_id == user_id, MissionAttempt.status == "completed")
            .distinct()
        ).all()
    )


def _active_attempt(db: Session, user_id: int) -> MissionAttempt | None:
    return db.scalar(
        select(MissionAttempt).where(
            MissionAttempt.user_id == user_id, MissionAttempt.status == "active"
        )
    )


def _archive_environment(db: Session, lab_session_id: str | None, now: datetime) -> None:
    """Archiva el entorno de un intento que termina. Nunca se borra: queda para consulta."""
    if lab_session_id is None:
        return
    lab_session = db.get(LabSession, lab_session_id)
    if lab_session is not None and lab_session.archived_at is None:
        lab_session.archived_at = now


def _expire_if_stale(db: Session, attempt: MissionAttempt, settings: Settings, now: datetime) -> bool:
    """Pasa a ``expired`` un intento activo sin actividad mas alla del TTL. No hace commit."""
    if attempt.status != "active":
        return False
    cutoff = now - timedelta(hours=settings.MISSION_ATTEMPT_TTL_HOURS)
    if as_utc(attempt.last_activity_at) >= cutoff:
        return False
    result = db.execute(
        update(MissionAttempt)
        .where(MissionAttempt.id == attempt.id, MissionAttempt.status == "active")
        .values(status="expired", ended_at=now)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        return False
    # El UPDATE no sincroniza la sesion: se descartan los objetos en memoria para que no
    # queden con datos viejos (p. ej. ended_at en None) al consultar la base despues.
    db.expire_all()
    _archive_environment(db, attempt.lab_session_id, now)
    return True


def _require_active(attempt: MissionAttempt) -> None:
    if attempt.status != "active":
        raise AttemptNotActiveError()


def _active_environment(db: Session, attempt: MissionAttempt) -> LabSession:
    lab_session = db.get(LabSession, attempt.lab_session_id) if attempt.lab_session_id else None
    if lab_session is None or lab_session.archived_at is not None:
        raise AttemptNotActiveError()
    return lab_session


def _evaluate(db: Session, lab_session: LabSession, spec: MissionSpec, limits: LabLimits) -> list[ObjectiveResult]:
    """Lectura y evaluacion del entorno con su candado (sin escribir)."""
    with session_lock(lab_session.id):
        snap = load_snapshot(db, lab_session, limits)
        return evaluate_objectives(spec, snap)


def check_command_length(command: str, limits: LabLimits) -> None:
    """Mismo 422 que el laboratorio libre cuando el comando supera el limite."""
    if len(command) > limits.max_command_length:
        raise RequestValidationError(
            [
                {
                    "type": "string_too_long",
                    "loc": ("body", "command"),
                    "msg": f"String should have at most {limits.max_command_length} characters",
                    "input": command,
                    "ctx": {"max_length": limits.max_command_length},
                }
            ]
        )


# ---------------------------------------------------------------------------
# Estados de las misiones para un estudiante (calculados, no guardados)
# ---------------------------------------------------------------------------
def mission_states(db: Session, user_id: int) -> dict[str, str]:
    """Estado de cada mision disponible: completed, in_progress, available o locked."""
    completed = _completed_mission_ids(db, user_id)
    active = _active_attempt(db, user_id)
    in_progress = {active.mission_id} if active is not None else set()
    states: dict[str, str] = {}
    for mission_id in db.scalars(
        select(Mission.id).where(Mission.available.is_(True)).order_by(Mission.position)
    ).all():
        spec = get_mission(mission_id)
        prerequisites = spec.prerequisites if spec is not None else ()
        if mission_id in completed:
            states[mission_id] = "completed"
        elif mission_id in in_progress:
            states[mission_id] = "in_progress"
        elif all(prerequisite in completed for prerequisite in prerequisites):
            states[mission_id] = "available"
        else:
            states[mission_id] = "locked"
    return states


def _next_mission_id(db: Session, user_id: int) -> str | None:
    """Primera mision disponible que el estudiante aun no ha completado (o None)."""
    states = mission_states(db, user_id)
    return next((mission_id for mission_id, state in states.items() if state != "completed"), None)


# ---------------------------------------------------------------------------
# Consultas
# ---------------------------------------------------------------------------
def get_active(db: Session, user_id: int, settings: Settings) -> MissionAttempt | None:
    """Intento activo del estudiante. Aplica la expiracion por inactividad."""
    attempt = _active_attempt(db, user_id)
    if attempt is None:
        return None
    if _expire_if_stale(db, attempt, settings, utc_now()):
        db.commit()
        return None
    return attempt


def current_objectives(db: Session, attempt: MissionAttempt, settings: Settings) -> list[ObjectiveResult]:
    """Estado de los objetivos del intento. Un intento completado cumple todos.

    Los intentos archivados (abandonados o expirados) se evaluan sobre su entorno congelado:
    un entorno archivado no admite ejecuciones, asi que coincide con la ultima evaluacion.
    """
    spec = _spec_or_raise(attempt.mission_id)
    if attempt.status == "completed":
        return [
            ObjectiveResult(key=objective.key, description=objective.description, completed=True)
            for objective in spec.objectives
        ]
    lab_session = db.get(LabSession, attempt.lab_session_id) if attempt.lab_session_id else None
    if lab_session is None:
        return [
            ObjectiveResult(key=objective.key, description=objective.description, completed=False)
            for objective in spec.objectives
        ]
    return _evaluate(db, lab_session, spec, _limits(settings))


def get_attempt(db: Session, user_id: int, attempt_id: str, settings: Settings) -> MissionAttempt:
    """Intento del propio estudiante. Ajeno o inexistente: AttemptNotFoundError (404)."""
    attempt = db.scalar(
        select(MissionAttempt).where(
            MissionAttempt.id == attempt_id, MissionAttempt.user_id == user_id
        )
    )
    if attempt is None:
        raise AttemptNotFoundError()
    if _expire_if_stale(db, attempt, settings, utc_now()):
        db.commit()
        attempt = _reload(db, attempt_id)
    return attempt


# ---------------------------------------------------------------------------
# Inicio
# ---------------------------------------------------------------------------
def start(db: Session, user_id: int, mission_id: str, settings: Settings) -> tuple[MissionAttempt, bool]:
    """Inicia (o reanuda) un intento. Devuelve ``(intento, creado)``."""
    limits = _limits(settings)
    spec = get_mission(mission_id)
    row = db.get(Mission, mission_id)
    if spec is None or row is None or not row.available:
        raise MissionNotFoundError()

    now = utc_now()
    active = _active_attempt(db, user_id)
    if active is not None and _expire_if_stale(db, active, settings, now):
        db.commit()
        active = None

    completed = _completed_mission_ids(db, user_id)
    for prerequisite_id in spec.prerequisites:
        if prerequisite_id not in completed:
            prerequisite = _spec_or_raise(prerequisite_id)
            raise MissionLockedError(
                f"Esta misión está bloqueada: completa antes «{prerequisite.title}»."
            )

    if active is not None:
        if active.mission_id == mission_id:
            return active, False
        raise ActiveAttemptExistsError(
            extra={"active_attempt_id": active.id, "mission_id": active.mission_id}
        )

    if not get_start_rate_limiter().allow(str(user_id), settings.MISSION_START_RATE_LIMIT_PER_HOUR):
        raise MissionRateLimitedError()

    try:
        attempt_number = (
            db.scalar(
                select(func.max(MissionAttempt.attempt_number)).where(
                    MissionAttempt.user_id == user_id, MissionAttempt.mission_id == mission_id
                )
            )
            or 0
        ) + 1
        features = adaptive_features.compute_features(
            db, user_id, before=now, next_mission_id=mission_id
        ).to_dict()
        lab_session = create_environment(
            db,
            limits,
            user_id=user_id,
            kind="mission",
            builder=build_mission_filesystem(spec),
        )
        attempt = MissionAttempt(
            id=str(uuid.uuid4()),
            user_id=user_id,
            mission_id=mission_id,
            lab_session_id=lab_session.id,
            status="active",
            attempt_number=attempt_number,
            is_replay=mission_id in completed,
            started_at=now,
            last_activity_at=now,
            ended_at=None,
            objectives_total=len(spec.objectives),
            features_snapshot=features,
        )
        db.add(attempt)
        db.commit()
    except IntegrityError:
        # Carrera por el indice parcial de un unico intento activo: se devuelve el ganador.
        db.rollback()
        winner = _active_attempt(db, user_id)
        if winner is not None and winner.mission_id == mission_id:
            return winner, False
        if winner is not None:
            raise ActiveAttemptExistsError(
                extra={"active_attempt_id": winner.id, "mission_id": winner.mission_id}
            ) from None
        raise
    except Exception:
        db.rollback()
        raise
    return attempt, True


# ---------------------------------------------------------------------------
# Ejecucion
# ---------------------------------------------------------------------------
def execute(db: Session, user_id: int, attempt_id: str, command: str, settings: Settings) -> ExecuteOutcome:
    """Ejecuta una orden en el entorno del intento. No completa la mision."""
    limits = _limits(settings)
    attempt = get_attempt(db, user_id, attempt_id, settings)
    _require_active(attempt)
    check_command_length(command, limits)
    spec = _spec_or_raise(attempt.mission_id)
    lab_session = _active_environment(db, attempt)

    # engine.execute toma el candado del entorno, ejecuta y hace commit.
    execution = facade.execute(db, lab_session, command, limits)
    results = _evaluate(db, lab_session, spec, limits)

    if execution.status != EMPTY_STATUS:
        # Los 'empty' no cuentan (§2.2): no hay ejecucion que registrar.
        now = utc_now()
        result = db.execute(
            update(MissionAttempt)
            .where(MissionAttempt.id == attempt.id, MissionAttempt.status == "active")
            .values(
                commands_total=MissionAttempt.commands_total + 1,
                commands_success=MissionAttempt.commands_success + (1 if execution.success else 0),
                commands_failed=MissionAttempt.commands_failed + (0 if execution.success else 1),
                syntax_errors=MissionAttempt.syntax_errors
                + (1 if execution.status in SYNTAX_STATUSES else 0),
                invalid_operations=MissionAttempt.invalid_operations
                + (1 if execution.status == INVALID_STATUS else 0),
                objectives_completed=sum(1 for item in results if item.completed),
                last_activity_at=now,
            )
            .execution_options(synchronize_session=False)
        )
        db.commit()
        if result.rowcount != 1:
            raise AttemptNotActiveError()

    return ExecuteOutcome(execution=execution, objectives=results)


# ---------------------------------------------------------------------------
# Validacion y finalizacion
# ---------------------------------------------------------------------------
def _xp_before_attempt(db: Session, user_id: int, attempt_id: str) -> int:
    """XP que tenia el estudiante justo antes de la recompensa de ``attempt_id``."""
    entry_id = db.scalar(
        select(func.min(XpTransaction.id)).where(XpTransaction.attempt_id == attempt_id)
    )
    if entry_id is None:
        return rewards.xp_total(db, user_id)
    total = db.scalar(
        select(func.coalesce(func.sum(XpTransaction.amount), 0)).where(
            XpTransaction.user_id == user_id, XpTransaction.id < entry_id
        )
    )
    return int(total or 0)


def _completed_outcome(db: Session, user_id: int, attempt: MissionAttempt, spec: MissionSpec) -> ValidateOutcome:
    """Resumen de un intento ya completado, reconstruido desde la base de datos."""
    xp_awarded = rewards.xp_for_attempt(db, attempt.id)
    bonus_xp = rewards.xp_for_attempt(db, attempt.id, reason=adaptive_bonus.REASON_ADAPTIVE_BONUS)
    xp_total = rewards.xp_total(db, user_id)
    before, after = level_for(_xp_before_attempt(db, user_id, attempt.id)), level_for(xp_total)
    summary = CompletionData(
        xp_awarded=xp_awarded,
        reward_status="granted" if xp_awarded > 0 else "already_rewarded",
        base_xp=xp_awarded - bonus_xp,
        bonus_xp=bonus_xp,
        bonus=None,
        xp_total=xp_total,
        level=after,
        level_up=after.level > before.level,
        previous_level=before.level,
        achievements_unlocked=achievements.achievements_for_attempt(db, attempt.id),
        next_mission_id=_next_mission_id(db, user_id),
    )
    objectives = [
        ObjectiveResult(key=objective.key, description=objective.description, completed=True)
        for objective in spec.objectives
    ]
    return ValidateOutcome(
        attempt=attempt,
        spec=spec,
        completed=True,
        already_completed=True,
        objectives=objectives,
        summary=summary,
    )


def validate(
    db: Session,
    user_id: int,
    attempt_id: str,
    settings: Settings,
    *,
    adaptive_predictor: Any | None = None,
) -> ValidateOutcome:
    """Comprueba los objetivos y, si se cumplen, completa el intento de forma atomica.

    ``adaptive_predictor`` es el predictor adaptativo cargado (o None): con el se calcula
    la bonificacion de la Fase 7 en la primera compleccion de cada mision.
    """
    limits = _limits(settings)
    attempt = get_attempt(db, user_id, attempt_id, settings)
    spec = _spec_or_raise(attempt.mission_id)
    if attempt.status == "completed":
        return _completed_outcome(db, user_id, attempt, spec)
    _require_active(attempt)
    lab_session = _active_environment(db, attempt)

    results = _evaluate(db, lab_session, spec, limits)
    if not all(item.completed for item in results):
        db.execute(
            update(MissionAttempt)
            .where(MissionAttempt.id == attempt.id, MissionAttempt.status == "active")
            .values(validation_requests=MissionAttempt.validation_requests + 1)
            .execution_options(synchronize_session=False)
        )
        db.commit()
        current = _reload(db, attempt.id)
        if current.status == "completed":
            return _completed_outcome(db, user_id, current, spec)
        _require_active(current)
        return ValidateOutcome(
            attempt=current,
            spec=spec,
            completed=False,
            already_completed=False,
            objectives=results,
            summary=None,
        )

    now = utc_now()
    # Posicion en el ranking ANTES de sumar la XP de esta mision (politica de la Fase 7).
    ranking = snapshot_for(db, user_id)
    try:
        xp_before = rewards.xp_total(db, user_id)
        # El UPDATE condicional es el punto de exclusion: solo una peticion lo gana.
        result = db.execute(
            update(MissionAttempt)
            .where(MissionAttempt.id == attempt.id, MissionAttempt.status == "active")
            .values(
                status="completed",
                ended_at=now,
                last_activity_at=now,
                validation_requests=MissionAttempt.validation_requests + 1,
                objectives_completed=len(results),
            )
            .execution_options(synchronize_session=False)
        )
        if result.rowcount != 1:
            db.rollback()
            current = _reload(db, attempt.id)
            if current.status == "completed":
                return _completed_outcome(db, user_id, current, spec)
            raise AttemptNotActiveError()
        completed_attempt = _reload(db, attempt.id)
        reward = rewards.grant_mission_completion(db, completed_attempt, now)
        bonus: adaptive_bonus.BonusBreakdown | None = None
        if reward.reward_status == "granted":
            bonus = adaptive_bonus.award(
                db, completed_attempt, ranking=ranking, predictor=adaptive_predictor, now=now
            )
        unlocked = achievements.evaluate_on_completion(db, completed_attempt, now)
        _archive_environment(db, completed_attempt.lab_session_id, now)
        xp_total = rewards.xp_total(db, user_id)
        db.commit()
    except Exception:
        db.rollback()
        raise

    before, after = level_for(xp_before), level_for(xp_total)
    bonus_xp = bonus.bonus_xp if bonus is not None else 0
    summary = CompletionData(
        xp_awarded=reward.xp_awarded + bonus_xp,
        reward_status=reward.reward_status,
        base_xp=reward.xp_awarded,
        bonus_xp=bonus_xp,
        bonus=bonus,
        xp_total=xp_total,
        level=after,
        level_up=after.level > before.level,
        previous_level=before.level,
        achievements_unlocked=unlocked,
        next_mission_id=_next_mission_id(db, user_id),
    )
    return ValidateOutcome(
        attempt=_reload(db, attempt.id),
        spec=spec,
        completed=True,
        already_completed=False,
        objectives=results,
        summary=summary,
    )


# ---------------------------------------------------------------------------
# Pistas, reinicio y abandono
# ---------------------------------------------------------------------------
def revealed_hint_levels(db: Session, attempt_id: str) -> list[int]:
    levels = db.scalars(
        select(MissionHelpEvent.hint_level).where(
            MissionHelpEvent.attempt_id == attempt_id, MissionHelpEvent.kind == HINT_KIND
        )
    ).all()
    return sorted(level for level in levels if level is not None)


def hint(
    db: Session,
    user_id: int,
    attempt_id: str,
    settings: Settings,
    *,
    accept_assistance: bool = False,
) -> HintOutcome:
    """Revela la siguiente pista (1 a 3). Con las tres reveladas no crea eventos.

    Una pista es ayuda sobre la mision: si el estudiante sigue siendo elegible para la
    bonificacion por autonomia y no acepta explicitamente, responde 409
    ``assistance_confirmation_required`` sin registrar nada. Las repeticiones no cobran
    autonomia, asi que no piden confirmacion.
    """
    attempt = get_attempt(db, user_id, attempt_id, settings)
    _require_active(attempt)
    spec = _spec_or_raise(attempt.mission_id)
    levels = revealed_hint_levels(db, attempt.id)
    if len(levels) < HINT_LEVELS_TOTAL:
        if not accept_assistance and not attempt.is_replay and not autonomy.mission_assisted(
            db, attempt.user_id, attempt.mission_id
        ):
            raise AssistanceConfirmationRequiredError()
        outcome = help_events.claim_assistance(
            db, attempt.id, HINT_KIND, hint_level=len(levels) + 1
        )
        if outcome == "inactive":
            raise AttemptNotActiveError()
        levels = revealed_hint_levels(db, attempt.id)
    revealed = [(level, spec.hints[level - 1]) for level in levels]
    return HintOutcome(revealed=revealed, total=HINT_LEVELS_TOTAL)


def restart(db: Session, user_id: int, attempt_id: str, settings: Settings) -> MissionAttempt:
    """Reconstruye el entorno desde cero. Los contadores del intento se conservan."""
    limits = _limits(settings)
    attempt = get_attempt(db, user_id, attempt_id, settings)
    _require_active(attempt)
    spec = _spec_or_raise(attempt.mission_id)
    environment_id = _active_environment(db, attempt).id

    # reset_session toma el candado, borra y hace commit; despues la sesion se recarga.
    reset_session(db, environment_id, limits, builder=build_mission_filesystem(spec))
    lab_session = db.get(LabSession, environment_id, populate_existing=True)
    if lab_session is None:
        raise AttemptNotActiveError()

    results = _evaluate(db, lab_session, spec, limits)
    db.execute(
        update(MissionAttempt)
        .where(MissionAttempt.id == attempt.id, MissionAttempt.status == "active")
        .values(
            restarts=MissionAttempt.restarts + 1,
            objectives_completed=sum(1 for item in results if item.completed),
        )
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return _reload(db, attempt.id)


def abandon(db: Session, user_id: int, attempt_id: str, settings: Settings) -> MissionAttempt:
    """Abandona el intento activo. Idempotente; no da XP."""
    attempt = get_attempt(db, user_id, attempt_id, settings)
    if attempt.status == "active":
        now = utc_now()
        result = db.execute(
            update(MissionAttempt)
            .where(MissionAttempt.id == attempt.id, MissionAttempt.status == "active")
            .values(status="abandoned", ended_at=now, last_activity_at=now)
            .execution_options(synchronize_session=False)
        )
        if result.rowcount == 1:
            _archive_environment(db, attempt.lab_session_id, now)
        db.commit()
    return _reload(db, attempt.id)
