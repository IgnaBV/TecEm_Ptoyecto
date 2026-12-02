"""Analitica del estudiante para el dashboard (Fase 8, docs/CONTRACT_PHASE8.md §2).

Solo lectura y siempre filtrada por el usuario de la cookie. Todo sale de tablas que
ya existen (intentos, ayudas y libro de XP): no se guarda ningun agregado.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.mission import Mission, MissionAttempt
from app.models.progress import XpTransaction
from app.services.lab.limits import as_utc
from app.services.progress import performance


@dataclass(frozen=True)
class TimelinePoint:
    day: date
    xp: int
    bonus_xp: int
    cumulative: int


@dataclass(frozen=True)
class MissionStats:
    mission_id: str
    title: str
    chapter: int
    difficulty: int
    attempts: int
    completed: bool
    best_seconds: float | None
    commands_total: int
    commands_failed: int
    hints_used: int
    xp_earned: int


@dataclass(frozen=True)
class Analytics:
    timeline: list[TimelinePoint]
    missions: list[MissionStats]
    status_counts: dict[str, int]
    commands: dict[str, int]
    xp_by_reason: dict[str, int]


def build(db: Session, user_id: int) -> Analytics:
    entries = db.scalars(
        select(XpTransaction)
        .where(XpTransaction.user_id == user_id)
        .order_by(XpTransaction.created_at, XpTransaction.id)
    ).all()
    per_day: dict[date, list[int]] = defaultdict(lambda: [0, 0])
    xp_by_reason: dict[str, int] = defaultdict(int)
    xp_by_mission: dict[str, int] = defaultdict(int)
    for entry in entries:
        day = as_utc(entry.created_at).date()
        per_day[day][0] += entry.amount
        if entry.reason == "adaptive_bonus":
            per_day[day][1] += entry.amount
        xp_by_reason[entry.reason] += entry.amount
        xp_by_mission[entry.mission_id] += entry.amount
    timeline: list[TimelinePoint] = []
    cumulative = 0
    for day in sorted(per_day):
        xp, bonus = per_day[day]
        cumulative += xp
        timeline.append(TimelinePoint(day=day, xp=xp, bonus_xp=bonus, cumulative=cumulative))

    attempts = db.scalars(select(MissionAttempt).where(MissionAttempt.user_id == user_id)).all()
    help_counts = performance.help_counts_for(db, [attempt.id for attempt in attempts])
    by_mission: dict[str, list[MissionAttempt]] = defaultdict(list)
    status_counts = {"active": 0, "completed": 0, "abandoned": 0, "expired": 0}
    commands = {"success": 0, "failed": 0, "syntax_errors": 0, "invalid_operations": 0}
    for attempt in attempts:
        by_mission[attempt.mission_id].append(attempt)
        status_counts[attempt.status] = status_counts.get(attempt.status, 0) + 1
        commands["success"] += attempt.commands_success
        commands["failed"] += attempt.commands_failed
        commands["syntax_errors"] += attempt.syntax_errors
        commands["invalid_operations"] += attempt.invalid_operations

    missions: list[MissionStats] = []
    for mission in db.scalars(
        select(Mission).where(Mission.available.is_(True)).order_by(Mission.position)
    ).all():
        rows = by_mission.get(mission.id, [])
        completed_rows = [row for row in rows if row.status == "completed"]
        best = min((performance.elapsed_seconds(row) for row in completed_rows), default=None)
        hints = sum(performance.help_split(help_counts.get(row.id, {}))[1] for row in rows)
        missions.append(
            MissionStats(
                mission_id=mission.id,
                title=mission.title,
                chapter=mission.chapter,
                difficulty=mission.difficulty,
                attempts=len(rows),
                completed=bool(completed_rows),
                best_seconds=round(best, 2) if best is not None else None,
                commands_total=sum(row.commands_total for row in rows),
                commands_failed=sum(row.commands_failed for row in rows),
                hints_used=hints,
                xp_earned=xp_by_mission.get(mission.id, 0),
            )
        )
    return Analytics(
        timeline=timeline,
        missions=missions,
        status_counts=status_counts,
        commands=commands,
        xp_by_reason={"mission_completion": 0, "adaptive_bonus": 0, **dict(xp_by_reason)},
    )
