"""Metricas de rendimiento (docs/CONTRACT_PHASE6.md §8.1 y §10.2).

Tiempo de permanencia, no tiempo efectivo de estudio. Las tasas valen None si el
denominador es 0; nunca se inventa un 0.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.mission import MissionAttempt, MissionHelpEvent
from app.services.lab.limits import as_utc

HINT_KIND = "hint"
# Ayuda que revela como resolver la mision (docs/CONTRACT_PHASE6_1.md §1). Es la unica
# definicion: la bonificacion por autonomia (adaptive_bonus) cuenta estos tipos.
ASSISTED_KINDS = frozenset({"hint", "tutor_contextual", "tutor_solution"})


@dataclass(frozen=True)
class AttemptMetrics:
    """Metricas de un intento tal como las expone el historial."""

    attempt_id: str
    mission_id: str
    status: str
    attempt_number: int
    is_replay: bool
    started_at: datetime
    ended_at: datetime | None
    elapsed_seconds: float
    objectives_completed: int
    objectives_total: int
    commands_total: int
    commands_success: int
    commands_failed: int
    syntax_errors: int
    invalid_operations: int
    restarts: int
    validation_requests: int
    help_requests: int
    hints_used: int


@dataclass(frozen=True)
class PerformanceSummary:
    """Resumen de rendimiento de un estudiante (todos sus intentos)."""

    attempts_total: int
    attempts_completed: int
    attempts_abandoned: int
    attempts_expired: int
    replays: int
    commands_total: int
    commands_success: int
    command_success_rate: float | None
    syntax_errors: int
    invalid_operations: int
    help_requests: int
    hints_used: int
    average_completion_seconds: float | None


def elapsed_seconds(attempt: MissionAttempt) -> float:
    """Permanencia en segundos: ended_at - started_at, o last_activity_at si sigue activo.

    Nunca es negativa.
    """
    end = attempt.ended_at if attempt.ended_at is not None else attempt.last_activity_at
    delta = (as_utc(end) - as_utc(attempt.started_at)).total_seconds()
    return round(max(0.0, delta), 2)


def assisted_count(help_counts: Mapping[str, int]) -> int:
    """Ayudas que revelan la solucion (``ASSISTED_KINDS``) a partir de los conteos por tipo."""
    return sum(int(count) for kind, count in help_counts.items() if kind in ASSISTED_KINDS)


def help_split(help_counts: Mapping[str, int]) -> tuple[int, int]:
    """Devuelve ``(solicitudes_de_ayuda, pistas)`` a partir de los conteos por tipo."""
    hints = int(help_counts.get(HINT_KIND, 0))
    requests = sum(int(count) for kind, count in help_counts.items() if kind != HINT_KIND)
    return requests, hints


def attempt_metrics(attempt: MissionAttempt, help_counts: Mapping[str, int]) -> AttemptMetrics:
    """Metricas del intento. ``help_counts`` mapea cada ``kind`` de evento a su conteo."""
    requests, hints = help_split(help_counts)
    return AttemptMetrics(
        attempt_id=attempt.id,
        mission_id=attempt.mission_id,
        status=attempt.status,
        attempt_number=attempt.attempt_number,
        is_replay=attempt.is_replay,
        started_at=as_utc(attempt.started_at),
        ended_at=as_utc(attempt.ended_at) if attempt.ended_at is not None else None,
        elapsed_seconds=elapsed_seconds(attempt),
        objectives_completed=attempt.objectives_completed,
        objectives_total=attempt.objectives_total,
        commands_total=attempt.commands_total,
        commands_success=attempt.commands_success,
        commands_failed=attempt.commands_failed,
        syntax_errors=attempt.syntax_errors,
        invalid_operations=attempt.invalid_operations,
        restarts=attempt.restarts,
        validation_requests=attempt.validation_requests,
        help_requests=requests,
        hints_used=hints,
    )


def help_counts_for(db: Session, attempt_ids: Iterable[str]) -> dict[str, dict[str, int]]:
    """Conteos de ayuda por intento y por ``kind``. Los intentos sin eventos no aparecen."""
    ids = list(attempt_ids)
    if not ids:
        return {}
    rows = db.execute(
        select(MissionHelpEvent.attempt_id, MissionHelpEvent.kind, func.count())
        .where(MissionHelpEvent.attempt_id.in_(ids))
        .group_by(MissionHelpEvent.attempt_id, MissionHelpEvent.kind)
    ).all()
    result: dict[str, dict[str, int]] = {}
    for attempt_id, kind, count in rows:
        result.setdefault(attempt_id, {})[kind] = int(count)
    return result


def _rate(numerator: int, denominator: int) -> float | None:
    if denominator <= 0:
        return None
    return round(numerator / denominator, 4)


def summary(db: Session, user_id: int) -> PerformanceSummary:
    """Resumen de rendimiento del estudiante. Sin historial, contadores a 0 y tasas None."""
    attempts = db.scalars(
        select(MissionAttempt).where(MissionAttempt.user_id == user_id)
    ).all()
    help_by_attempt = help_counts_for(db, [attempt.id for attempt in attempts])

    by_status = {"completed": 0, "abandoned": 0, "expired": 0}
    completion_times: list[float] = []
    replays = commands_total = commands_success = syntax_errors = invalid = 0
    help_requests = hints = 0
    for attempt in attempts:
        if attempt.status in by_status:
            by_status[attempt.status] += 1
        if attempt.status == "completed":
            completion_times.append(elapsed_seconds(attempt))
        replays += 1 if attempt.is_replay else 0
        commands_total += attempt.commands_total
        commands_success += attempt.commands_success
        syntax_errors += attempt.syntax_errors
        invalid += attempt.invalid_operations
        requests, used = help_split(help_by_attempt.get(attempt.id, {}))
        help_requests += requests
        hints += used

    average_completion = (
        round(sum(completion_times) / len(completion_times), 2) if completion_times else None
    )
    return PerformanceSummary(
        attempts_total=len(attempts),
        attempts_completed=by_status["completed"],
        attempts_abandoned=by_status["abandoned"],
        attempts_expired=by_status["expired"],
        replays=replays,
        commands_total=commands_total,
        commands_success=commands_success,
        command_success_rate=_rate(commands_success, commands_total),
        syntax_errors=syntax_errors,
        invalid_operations=invalid,
        help_requests=help_requests,
        hints_used=hints,
        average_completion_seconds=average_completion,
    )
