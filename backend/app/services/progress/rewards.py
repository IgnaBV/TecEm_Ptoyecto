"""Recompensas de XP por misiones (docs/CONTRACT_PHASE6.md §4 y §5).

La cantidad sale solo de ``missions.xp_reward``. La unicidad de ``operation_key``
garantiza que la recompensa base se entregue una sola vez por estudiante y mision.
Ninguna funcion de este modulo hace commit: lo hace el llamador.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.mission import Mission, MissionAttempt
from app.models.progress import XpTransaction

REASON_MISSION_COMPLETION = "mission_completion"


@dataclass(frozen=True)
class RewardResult:
    """Resultado de intentar entregar la recompensa de una mision."""

    xp_awarded: int  # 0 si ya se habia recompensado
    reward_status: Literal["granted", "already_rewarded"]
    base_xp: int  # xp_reward de la mision
    bonus_xp: int = 0  # la bonificacion de la Fase 7 se registra aparte (adaptive_bonus.py)


def mission_completion_key(user_id: int, mission_id: str) -> str:
    """Clave de operacion: una recompensa base por estudiante y mision."""
    return f"{REASON_MISSION_COMPLETION}:{user_id}:{mission_id}"


def grant_mission_completion(db: Session, attempt: MissionAttempt, now: datetime) -> RewardResult:
    """Inserta la recompensa base del intento dentro de un savepoint (sin commit)."""
    mission = db.get(Mission, attempt.mission_id)
    if mission is None:
        raise ValueError(f"la mision {attempt.mission_id!r} no existe en el catalogo")
    base_xp = mission.xp_reward
    try:
        with db.begin_nested():
            db.add(
                XpTransaction(
                    user_id=attempt.user_id,
                    mission_id=attempt.mission_id,
                    attempt_id=attempt.id,
                    amount=base_xp,
                    reason=REASON_MISSION_COMPLETION,
                    operation_key=mission_completion_key(attempt.user_id, attempt.mission_id),
                    created_at=now,
                )
            )
            db.flush()
    except IntegrityError:
        return RewardResult(xp_awarded=0, reward_status="already_rewarded", base_xp=base_xp)
    return RewardResult(xp_awarded=base_xp, reward_status="granted", base_xp=base_xp)


def xp_total(db: Session, user_id: int) -> int:
    """XP total del estudiante: suma del libro (0 si no tiene nada)."""
    total = db.scalar(
        select(func.coalesce(func.sum(XpTransaction.amount), 0)).where(
            XpTransaction.user_id == user_id
        )
    )
    return int(total or 0)


def xp_for_attempt(db: Session, attempt_id: str, *, reason: str | None = None) -> int:
    """XP entregado por un intento concreto (0 si no hubo recompensa).

    Con ``reason`` solo suma ese motivo (p. ej. ``adaptive_bonus``, Fase 7).
    """
    query = select(func.coalesce(func.sum(XpTransaction.amount), 0)).where(
        XpTransaction.attempt_id == attempt_id
    )
    if reason is not None:
        query = query.where(XpTransaction.reason == reason)
    return int(db.scalar(query) or 0)
