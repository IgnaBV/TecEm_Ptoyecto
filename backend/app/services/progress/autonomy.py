"""Autonomia por mision (docs/CONTRACT_PHASE6_1.md §2 y §3).

Fuente unica de verdad de la elegibilidad a la bonificacion por autonomia (+5 %). Todo se
deriva de los eventos y contadores existentes; no hay tablas nuevas.

- La elegibilidad es POR MISION: cualquier ayuda que revele la solucion (ASSISTED_KINDS) en
  un intento no repetido la retira para siempre. Abandonar, reiniciar o expirar no la
  recupera, porque los intentos nunca se borran.
- El criterio de errores es un presupuesto fijo: ``max(2, objetivos)``. Las ordenes correctas
  no suman nada y las consultas legitimas no penalizan.
- La progresion de ayuda (``next_assist_level``) es por intento y por objetivo; esa parte
  la usa el tutor a traves de help_events.

Ninguna funcion hace commit.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.adaptive import AdaptiveReward
from app.models.mission import MissionAttempt, MissionHelpEvent
from app.services.progress.performance import ASSISTED_KINDS

BONUS_PCT = 0.05
MIN_ERROR_BUDGET = 2
MAX_ASSIST_LEVEL = 3

AutonomyState = Literal[
    "available",
    "in_progress",
    "too_many_errors",
    "assisted",
    "unavailable",
    "earned",
    "not_earned",
    "replay",
]


# ---------------------------------------------------------------------------
# Progresion de ayuda por objetivo (§2)
# ---------------------------------------------------------------------------
def next_assist_level(last_level: int | None, catalog_hints: int) -> int:
    """Siguiente nivel: ``min(3, max(ultimo_nivel + 1, pistas_de_catalogo, 1))``.

    ``last_level`` es el ultimo nivel dado al objetivo (None si aun no se dio ninguno).
    """
    last = 0 if last_level is None else last_level
    return min(MAX_ASSIST_LEVEL, max(last + 1, catalog_hints, 1))


# ---------------------------------------------------------------------------
# Elegibilidad por mision (§3.1)
# ---------------------------------------------------------------------------
def mission_assisted(db: Session, user_id: int, mission_id: str) -> bool:
    """True si hay ayuda que revela la solucion en algun intento no repetido de la mision."""
    count = db.scalar(
        select(func.count(MissionHelpEvent.id))
        .join(MissionAttempt, MissionAttempt.id == MissionHelpEvent.attempt_id)
        .where(
            MissionAttempt.user_id == user_id,
            MissionAttempt.mission_id == mission_id,
            MissionAttempt.is_replay.is_(False),
            MissionHelpEvent.kind.in_(ASSISTED_KINDS),
        )
    )
    return int(count or 0) > 0


def _sum_non_replay(db: Session, user_id: int, mission_id: str, column: Any) -> int:
    total = db.scalar(
        select(func.coalesce(func.sum(column), 0)).where(
            MissionAttempt.user_id == user_id,
            MissionAttempt.mission_id == mission_id,
            MissionAttempt.is_replay.is_(False),
        )
    )
    return int(total or 0)


def mission_errors(db: Session, user_id: int, mission_id: str) -> int:
    """Suma de ``commands_failed`` de los intentos no repetidos de la mision."""
    return _sum_non_replay(db, user_id, mission_id, MissionAttempt.commands_failed)


def mission_commands(db: Session, user_id: int, mission_id: str) -> int:
    """Suma de ``commands_total`` de los intentos no repetidos (descriptiva)."""
    return _sum_non_replay(db, user_id, mission_id, MissionAttempt.commands_total)


def error_budget(objectives_total: int) -> int:
    """Errores permitidos: ``max(2, objetivos)``."""
    return max(MIN_ERROR_BUDGET, objectives_total)


def autonomy_component(assisted: bool, errors: int, budget: int, commands: int) -> float:
    """+5 % solo si: sin ayuda sobre la mision, errores dentro del presupuesto y alguna orden."""
    if assisted or errors > budget or commands <= 0:
        return 0.0
    return BONUS_PCT


@dataclass(frozen=True)
class AutonomyFacts:
    """Hechos a nivel de mision que determinan la bonificacion por autonomia."""

    assisted: bool
    errors: int
    error_budget: int
    commands: int

    @property
    def eligible(self) -> bool:
        return not self.assisted

    def pct(self) -> float:
        return autonomy_component(self.assisted, self.errors, self.error_budget, self.commands)


def facts_for(db: Session, attempt: MissionAttempt) -> AutonomyFacts:
    """Hechos de la mision del intento (todos sus intentos no repetidos del estudiante)."""
    return AutonomyFacts(
        assisted=mission_assisted(db, attempt.user_id, attempt.mission_id),
        errors=mission_errors(db, attempt.user_id, attempt.mission_id),
        error_budget=error_budget(attempt.objectives_total),
        commands=mission_commands(db, attempt.user_id, attempt.mission_id),
    )


# ---------------------------------------------------------------------------
# Estado para la interfaz (§3.4)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class AutonomyView:
    """Datos de ``AutonomyOut`` (el esquema de la API los convierte)."""

    state: AutonomyState
    eligible: bool
    assisted: bool
    errors: int
    error_budget: int
    commands_evaluated: int
    bonus_pct: float
    policy_active: bool


def reward_autonomy_pct(db: Session, attempt_id: str) -> float:
    """Componente de autonomia que se entrego en el intento (0 si no hubo).

    Las filas de la politica 1.0 no tienen ``autonomy``: su ``performance_pct`` tenia el
    mismo significado de bonificacion por autonomia, asi que se lee de ahi.
    """
    row = db.scalar(select(AdaptiveReward).where(AdaptiveReward.attempt_id == attempt_id))
    if row is None:
        return 0.0
    components = row.components or {}
    autonomy = components.get("autonomy")
    if isinstance(autonomy, dict):
        return float(autonomy.get("pct", 0.0))
    return float(components.get("performance_pct", 0.0))


def autonomy_view(db: Session, attempt: MissionAttempt, *, policy_active: bool) -> AutonomyView:
    """Estado de la autonomia del intento. Orden de resolucion: §3.4 de la v2."""
    facts = facts_for(db, attempt)
    if attempt.is_replay:
        state: AutonomyState = "replay"
    elif attempt.status == "completed":
        state = "earned" if reward_autonomy_pct(db, attempt.id) > 0 else "not_earned"
    elif not policy_active:
        state = "unavailable"
    elif facts.assisted:
        state = "assisted"
    elif facts.errors > facts.error_budget:
        state = "too_many_errors"
    elif facts.commands == 0:
        state = "available"
    else:
        state = "in_progress"
    return AutonomyView(
        state=state,
        eligible=facts.eligible,
        assisted=facts.assisted,
        errors=facts.errors,
        error_budget=facts.error_budget,
        commands_evaluated=facts.commands,
        bonus_pct=BONUS_PCT,
        policy_active=policy_active,
    )
