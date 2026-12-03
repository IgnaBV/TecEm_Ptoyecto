"""Registro de ayuda pedida durante un intento de mision (docs/CONTRACT_PHASE6.md §2.3 y §9).

Solo las peticiones del tutor se registran aqui; las pistas ('hint') las registra el
ciclo de vida. Pedir ayuda no penaliza nada.
"""

from __future__ import annotations

from typing import Literal

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.lab import LabSession
from app.models.mission import MissionAttempt, MissionHelpEvent
from app.services.lab.limits import utc_now
from app.services.progress.performance import ASSISTED_KINDS

AssistKind = Literal["hint", "tutor_contextual", "tutor_solution"]
ClaimOutcome = Literal["recorded", "duplicate", "inactive"]

HelpKind = Literal[
    "tutor_message",
    "tutor_topic",
    "tutor_explain_error",
    "tutor_contextual",
    "tutor_solution",
]


def record_help(db: Session, lab_session: LabSession, kind: HelpKind) -> bool:
    """Registra la ayuda solo si el entorno es de mision y su intento sigue activo.

    Devuelve True si se inserto el evento (y se hizo commit). En cualquier otro caso no
    hace nada y devuelve False.
    """
    if lab_session.kind != "mission":
        return False
    attempt_id = db.scalar(
        select(MissionAttempt.id).where(
            MissionAttempt.lab_session_id == lab_session.id,
            MissionAttempt.status == "active",
        )
    )
    if attempt_id is None:
        return False
    db.add(
        MissionHelpEvent(
            attempt_id=attempt_id,
            kind=kind,
            hint_level=None,
            created_at=utc_now(),
        )
    )
    db.commit()
    return True


def claim_assistance(
    db: Session,
    attempt_id: str,
    kind: str,
    *,
    objective_key: str | None = None,
    assist_level: int | None = None,
    hint_level: int | None = None,
) -> ClaimOutcome:
    """Registra una ayuda que revela la solucion (ASSISTED_KINDS). Unica via para hacerlo.

    En una sola transaccion (docs/CONTRACT_PHASE6_1.md §6):
    1. actualiza ``last_activity_at`` solo si el intento sigue activo; si no, hace rollback
       y devuelve ``inactive``;
    2. inserta el evento en un savepoint; una violacion de unicidad devuelve ``duplicate``;
    3. hace commit y devuelve ``recorded``.

    La orientacion penalizable debe calcularse antes, pero solo entregarse si el resultado
    es ``recorded`` o ``duplicate``.
    """
    if kind not in ASSISTED_KINDS:
        raise ValueError(f"tipo de ayuda no penalizable o desconocido: {kind!r}")
    now = utc_now()
    result = db.execute(
        update(MissionAttempt)
        .where(MissionAttempt.id == attempt_id, MissionAttempt.status == "active")
        .values(last_activity_at=now)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        return "inactive"
    outcome: ClaimOutcome = "recorded"
    try:
        with db.begin_nested():
            db.add(
                MissionHelpEvent(
                    attempt_id=attempt_id,
                    kind=kind,
                    hint_level=hint_level,
                    objective_key=objective_key,
                    assist_level=assist_level,
                    created_at=now,
                )
            )
            db.flush()
    except IntegrityError:
        outcome = "duplicate"
    db.commit()
    return outcome


def contextual_levels(db: Session, attempt_id: str) -> dict[str, int]:
    """Nivel maximo dado por objetivo (solo ``tutor_contextual``) en el intento."""
    rows = db.execute(
        select(MissionHelpEvent.objective_key, func.max(MissionHelpEvent.assist_level))
        .where(
            MissionHelpEvent.attempt_id == attempt_id,
            MissionHelpEvent.kind == "tutor_contextual",
            MissionHelpEvent.objective_key.is_not(None),
        )
        .group_by(MissionHelpEvent.objective_key)
    ).all()
    return {str(key): int(level) for key, level in rows if level is not None}


def catalog_hints_revealed(db: Session, attempt_id: str) -> int:
    """Pistas del catalogo reveladas en el intento (eventos ``hint`` con nivel)."""
    count = db.scalar(
        select(func.count(MissionHelpEvent.id)).where(
            MissionHelpEvent.attempt_id == attempt_id,
            MissionHelpEvent.kind == "hint",
            MissionHelpEvent.hint_level.is_not(None),
        )
    )
    return int(count or 0)
