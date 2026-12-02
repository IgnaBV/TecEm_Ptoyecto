"""Consultas de la API de progreso (docs/CONTRACT_PHASE6.md §10.2). Solo lectura, siempre del usuario."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.models.mission import Mission, MissionAttempt
from app.models.progress import XpTransaction
from app.services.lab.limits import utc_now
from app.services.progress import achievements, adaptive_features, performance, rewards
from app.services.progress.levels import LevelInfo, level_for


@dataclass(frozen=True)
class Overview:
    xp_total: int
    level: LevelInfo
    missions_completed: int
    missions_total: int
    missions_pending: int
    achievements_earned: int
    achievements_total: int
    active_attempt_id: str | None
    performance: performance.PerformanceSummary


@dataclass(frozen=True)
class HistoryRow:
    metrics: performance.AttemptMetrics
    mission_title: str


@dataclass(frozen=True)
class XpRow:
    amount: int
    reason: str
    mission_id: str
    mission_title: str
    attempt_id: str | None
    created_at: datetime


def _available_mission_ids(db: Session) -> list[str]:
    """Misiones disponibles en orden de catalogo."""
    return list(
        db.scalars(
            select(Mission.id).where(Mission.available.is_(True)).order_by(Mission.position)
        ).all()
    )


def _completed_available(db: Session, user_id: int, available: list[str]) -> set[str]:
    done = set(
        db.scalars(
            select(MissionAttempt.mission_id)
            .where(MissionAttempt.user_id == user_id, MissionAttempt.status == "completed")
            .distinct()
        ).all()
    )
    return done & set(available)


def _active_attempt_id(db: Session, user_id: int) -> str | None:
    return db.scalar(
        select(MissionAttempt.id).where(
            MissionAttempt.user_id == user_id, MissionAttempt.status == "active"
        )
    )


def next_mission_id(db: Session, user_id: int) -> str | None:
    """Primera mision disponible sin completar; si ya no quedan, la ultima del catalogo."""
    available = _available_mission_ids(db)
    if not available:
        return None
    done = _completed_available(db, user_id, available)
    pending = [mission_id for mission_id in available if mission_id not in done]
    return pending[0] if pending else available[-1]


def overview(db: Session, user_id: int) -> Overview:
    xp = rewards.xp_total(db, user_id)
    available = _available_mission_ids(db)
    completed = _completed_available(db, user_id, available)
    catalog = achievements.list_for_user(db, user_id)
    return Overview(
        xp_total=xp,
        level=level_for(xp),
        missions_completed=len(completed),
        missions_total=len(available),
        missions_pending=len(available) - len(completed),
        achievements_earned=sum(1 for item in catalog if item.earned),
        achievements_total=len(catalog),
        active_attempt_id=_active_attempt_id(db, user_id),
        performance=performance.summary(db, user_id),
    )


def history(db: Session, user_id: int, *, limit: int, offset: int) -> tuple[int, list[HistoryRow]]:
    total = db.scalar(
        select(func.count()).select_from(MissionAttempt).where(MissionAttempt.user_id == user_id)
    ) or 0
    rows = db.execute(
        select(MissionAttempt, Mission.title)
        .join(Mission, Mission.id == MissionAttempt.mission_id)
        .where(MissionAttempt.user_id == user_id)
        .order_by(MissionAttempt.started_at.desc(), MissionAttempt.attempt_number.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    help_by_attempt = performance.help_counts_for(db, [attempt.id for attempt, _ in rows])
    items = [
        HistoryRow(
            metrics=performance.attempt_metrics(attempt, help_by_attempt.get(attempt.id, {})),
            mission_title=title,
        )
        for attempt, title in rows
    ]
    return int(total), items


def xp_entries(db: Session, user_id: int, *, limit: int, offset: int) -> tuple[int, int, list[XpRow]]:
    total_xp = rewards.xp_total(db, user_id)
    total = db.scalar(
        select(func.count()).select_from(XpTransaction).where(XpTransaction.user_id == user_id)
    ) or 0
    rows = db.execute(
        select(XpTransaction, Mission.title)
        .join(Mission, Mission.id == XpTransaction.mission_id)
        .where(XpTransaction.user_id == user_id)
        .order_by(XpTransaction.created_at.desc(), XpTransaction.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    items = [
        XpRow(
            amount=entry.amount,
            reason=entry.reason,
            mission_id=entry.mission_id,
            mission_title=title,
            attempt_id=entry.attempt_id,
            created_at=entry.created_at,
        )
        for entry, title in rows
    ]
    return total_xp, int(total), items


def performance_view(
    db: Session, user_id: int
) -> tuple[performance.PerformanceSummary, adaptive_features.FeatureReport]:
    summary = performance.summary(db, user_id)
    report = adaptive_features.compute_features(
        db,
        user_id,
        before=utc_now(),
        next_mission_id=next_mission_id(db, user_id),
    )
    return summary, report


def select_completed_for(user_id: int, mission_id: str) -> Select[tuple[str]]:
    """Consulta: id de un intento completado de ``mission_id`` (para saber si ya se hizo)."""
    return (
        select(MissionAttempt.id)
        .where(
            MissionAttempt.user_id == user_id,
            MissionAttempt.mission_id == mission_id,
            MissionAttempt.status == "completed",
        )
        .limit(1)
    )
