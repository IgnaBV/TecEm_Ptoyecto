"""Clasificacion de estudiantes (docs/CONTRACT_PHASE7.md §2).

Orden: XP total (desc), misiones completadas (desc), quien llego antes a esa XP
(``reached_at`` asc) e id (asc). La posicion es de competicion ("1, 2, 2, 4"): dos
estudiantes con la misma XP y las mismas misiones comparten puesto.

Solo participan cuentas ``STUDENT`` activas. Nunca se expone el correo: solo el
nombre visible y el nombre de usuario, que ya son publicos dentro de la plataforma.

``standing`` va de 0 (ultimo) a 1 (primero); con un solo estudiante vale 1. Es la
posicion relativa que usa la politica de bonificaciones para ayudar a quien va detras.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.mission import Mission, MissionAttempt
from app.models.progress import UserAchievement, XpTransaction
from app.models.user import User
from app.services.progress.levels import level_for


@dataclass(frozen=True)
class RankingEntry:
    position: int
    user_id: int
    username: str
    display_name: str
    xp_total: int
    level: int
    level_title: str
    missions_completed: int
    achievements: int
    reached_at: datetime | None
    standing: float


@dataclass(frozen=True)
class Leaderboard:
    entries: list[RankingEntry]

    @property
    def total(self) -> int:
        return len(self.entries)

    def for_user(self, user_id: int) -> RankingEntry | None:
        return next((entry for entry in self.entries if entry.user_id == user_id), None)


def _standing(position: int, total: int) -> float:
    if total <= 1:
        return 1.0
    return round((total - position) / (total - 1), 4)


def build_leaderboard(db: Session) -> Leaderboard:
    """Clasificacion completa calculada con tres consultas agregadas."""
    users = db.execute(
        select(User.id, User.username, User.display_name).where(
            User.role == "STUDENT", User.status == "ACTIVE"
        )
    ).all()
    xp_rows = {
        row.user_id: (int(row.xp or 0), row.reached_at)
        for row in db.execute(
            select(
                XpTransaction.user_id,
                func.sum(XpTransaction.amount).label("xp"),
                func.max(XpTransaction.created_at).label("reached_at"),
            ).group_by(XpTransaction.user_id)
        )
    }
    available = select(Mission.id).where(Mission.available.is_(True))
    missions_rows = dict(
        db.execute(
            select(MissionAttempt.user_id, func.count(func.distinct(MissionAttempt.mission_id)))
            .where(MissionAttempt.status == "completed", MissionAttempt.mission_id.in_(available))
            .group_by(MissionAttempt.user_id)
        ).all()
    )
    achievements_rows = dict(
        db.execute(
            select(UserAchievement.user_id, func.count(UserAchievement.id)).group_by(
                UserAchievement.user_id
            )
        ).all()
    )

    raw = []
    for user in users:
        xp, reached_at = xp_rows.get(user.id, (0, None))
        raw.append((user, xp, reached_at, int(missions_rows.get(user.id, 0))))

    # reached_at None (sin XP) va al final de su grupo; el id desempata de forma estable.
    raw.sort(
        key=lambda item: (
            -item[1],
            -item[3],
            item[2] is None,
            item[2].timestamp() if item[2] is not None else 0.0,
            item[0].id,
        )
    )

    total = len(raw)
    entries: list[RankingEntry] = []
    previous_key: tuple[int, int] | None = None
    position = 0
    for index, (user, xp, reached_at, missions) in enumerate(raw, start=1):
        key = (xp, missions)
        if key != previous_key:
            position = index
            previous_key = key
        level = level_for(xp)
        entries.append(
            RankingEntry(
                position=position,
                user_id=user.id,
                username=user.username,
                display_name=user.display_name,
                xp_total=xp,
                level=level.level,
                level_title=level.title,
                missions_completed=missions,
                achievements=int(achievements_rows.get(user.id, 0)),
                reached_at=reached_at,
                standing=_standing(position, total),
            )
        )
    return Leaderboard(entries=entries)


@dataclass(frozen=True)
class RankingSnapshot:
    """Posicion de un estudiante en un instante (para la politica de bonificaciones)."""

    position: int
    total: int
    standing: float


def snapshot_for(db: Session, user_id: int) -> RankingSnapshot | None:
    entry = build_leaderboard(db)
    me = entry.for_user(user_id)
    if me is None:
        return None
    return RankingSnapshot(position=me.position, total=entry.total, standing=me.standing)
