"""Esquemas del ranking y de la gamificacion adaptativa (docs/CONTRACT_PHASE7.md §2 y §6)."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel

from app.schemas.missions import AdaptiveBonusOut


class RankingEntryOut(BaseModel):
    """Fila publica del ranking: nunca incluye el correo ni el id interno."""

    position: int
    username: str
    display_name: str
    xp_total: int
    level: int
    level_title: str
    missions_completed: int
    achievements: int
    is_me: bool


class RankingMeOut(RankingEntryOut):
    standing: float
    xp_to_next_position: int | None


class RankingResponse(BaseModel):
    total: int
    items: list[RankingEntryOut]
    me: RankingMeOut | None
    generated_at: datetime


class RankingSnapshotOut(BaseModel):
    position: int
    total: int
    standing: float


class NextMissionRefOut(BaseModel):
    id: str
    title: str
    difficulty: int
    xp_reward: int


class AdaptiveHistoryItem(BaseModel):
    mission_id: str
    mission_title: str
    base_xp: int
    bonus: AdaptiveBonusOut
    created_at: datetime


class AdaptiveOverviewResponse(BaseModel):
    model_available: bool
    model_version: str | None
    policy_version: str
    ranking: RankingSnapshotOut | None
    next_mission: NextMissionRefOut | None
    preview: AdaptiveBonusOut | None
    total_bonus_xp: int
    history: list[AdaptiveHistoryItem]


# ---------------------------------------------------------------------------
# Analitica del estudiante (Fase 8)
# ---------------------------------------------------------------------------
class XpTimelinePoint(BaseModel):
    day: date
    xp: int
    bonus_xp: int
    cumulative: int


class MissionAnalyticsItem(BaseModel):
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


class StatusCountsOut(BaseModel):
    active: int
    completed: int
    abandoned: int
    expired: int


class CommandBreakdownOut(BaseModel):
    success: int
    failed: int
    syntax_errors: int
    invalid_operations: int


class AnalyticsResponse(BaseModel):
    xp_timeline: list[XpTimelinePoint]
    missions: list[MissionAnalyticsItem]
    status_counts: StatusCountsOut
    commands: CommandBreakdownOut
    xp_by_reason: dict[str, int]
