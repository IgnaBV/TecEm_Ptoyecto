"""Registro de ayuda pedida durante un intento de mision (docs/CONTRACT_PHASE6.md §2.3 y §9).

Solo las peticiones del tutor se registran aqui; las pistas ('hint') las registra el
ciclo de vida. Pedir ayuda no penaliza nada.
"""

from __future__ import annotations

from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.lab import LabSession
from app.models.mission import MissionAttempt, MissionHelpEvent
from app.services.lab.limits import utc_now

HelpKind = Literal["tutor_message", "tutor_topic", "tutor_explain_error"]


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
