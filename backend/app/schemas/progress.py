"""Esquemas de progreso (docs/CONTRACT_PHASE6.md §10.2). Solo lectura: todo es GET."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class LevelInfoOut(BaseModel):
    level: int
    title: str
    xp_total: int
    current_level_min_xp: int
    next_level_xp: int | None
    next_level_title: str | None
    xp_to_next: int | None
    progress: float
    is_max: bool


class PerformanceSummaryOut(BaseModel):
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


class ProgressOverview(BaseModel):
    xp_total: int
    level: LevelInfoOut
    missions_completed: int
    missions_total: int
    missions_pending: int
    achievements_earned: int
    achievements_total: int
    active_attempt_id: str | None
    performance: PerformanceSummaryOut


class AttemptHistoryItem(BaseModel):
    """Intento del historial. No expone operation_key ni features_snapshot."""

    attempt_id: str
    mission_id: str
    mission_title: str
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


class AttemptHistoryResponse(BaseModel):
    total: int
    items: list[AttemptHistoryItem]


class AchievementItem(BaseModel):
    id: str
    title: str
    description: str
    earned: bool
    earned_at: datetime | None


class AchievementsResponse(BaseModel):
    items: list[AchievementItem]


class XpItem(BaseModel):
    amount: int
    reason: str
    mission_id: str
    mission_title: str
    attempt_id: str | None
    created_at: datetime


class XpResponse(BaseModel):
    xp_total: int
    total: int
    items: list[XpItem]


class FeatureReportOut(BaseModel):
    ready: bool
    reason: str | None
    model_version: str | None
    features: dict[str, float | int | None]
    compatibility: dict[str, str]
    computed_at: datetime
    history_window_end: datetime


class PerformanceResponse(BaseModel):
    summary: PerformanceSummaryOut
    adaptive_features: FeatureReportOut
