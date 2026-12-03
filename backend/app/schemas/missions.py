"""Esquemas de la API de misiones (docs/CONTRACT_PHASE6.md §10.1).

Las entradas son ``extra='forbid'`` y estrictas. ``MissionDetail`` nunca incluye condiciones,
contenido de archivos, pistas no reveladas ni soluciones.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.lab import LabExecuteResponse
from app.schemas.progress import LevelInfoOut

MissionStatus = Literal["locked", "available", "in_progress", "completed"]
AttemptStatus = Literal["active", "completed", "abandoned", "expired"]
RewardStatus = Literal["granted", "already_rewarded"]


class PrerequisiteOut(BaseModel):
    id: str
    title: str
    completed: bool | None = Field(description="null para invitados")


class MissionSummaryOut(BaseModel):
    id: str
    chapter: int
    position: int
    title: str
    summary: str
    difficulty: int
    difficulty_label: str
    xp_reward: int
    commands: list[str]
    status: MissionStatus | None = Field(description="null para invitados")
    prerequisites: list[PrerequisiteOut]
    objectives_total: int


class ObjectiveSpecOut(BaseModel):
    key: str
    description: str


class MissionDetailOut(MissionSummaryOut):
    description: str
    learning_goals: list[str]
    objectives: list[ObjectiveSpecOut]
    hints_total: int


class ChapterOut(BaseModel):
    chapter: int
    title: str
    missions: list[MissionSummaryOut]


class CatalogProgressOut(BaseModel):
    completed: int
    total: int


class MissionCatalogResponse(BaseModel):
    chapters: list[ChapterOut]
    authenticated: bool
    progress: CatalogProgressOut | None


class ObjectiveStateOut(BaseModel):
    key: str
    description: str
    completed: bool


class HintRevealedOut(BaseModel):
    level: int
    text: str


class AttemptStatsOut(BaseModel):
    commands_total: int
    commands_success: int
    commands_failed: int
    syntax_errors: int
    invalid_operations: int
    restarts: int
    validation_requests: int
    help_requests: int
    hints_used: int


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


class AutonomyOut(BaseModel):
    """Bonificacion por autonomia de la mision (docs/CONTRACT_PHASE6_1.md §3.4).

    Lo calcula el backend (app/services/progress/autonomy.py). Nunca se presenta la
    bonificacion como garantizada: el estado indica si se puede obtener o no.
    """

    state: AutonomyState
    eligible: bool = Field(description="False si hubo ayuda que revela la solucion en la mision")
    assisted: bool
    errors: int = Field(description="Errores de las ordenes en los intentos no repetidos")
    error_budget: int
    commands_evaluated: int
    bonus_pct: float
    policy_active: bool = Field(description="True si el predictor adaptativo esta cargado")


class AttemptView(BaseModel):
    attempt_id: str
    mission: MissionSummaryOut
    status: AttemptStatus
    attempt_number: int
    is_replay: bool
    environment_id: str | None = Field(description="null si el entorno ya está archivado")
    started_at: datetime
    ended_at: datetime | None
    elapsed_seconds: float
    objectives: list[ObjectiveStateOut]
    objectives_completed: int
    objectives_total: int
    hints_revealed: list[HintRevealedOut]
    hints_total: int
    stats: AttemptStatsOut
    autonomy: AutonomyOut


class ActiveAttemptResponse(BaseModel):
    attempt: AttemptView | None


class MissionExecuteRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        json_schema_extra={"examples": [{"command": "mkdir proyectos"}]},
    )

    command: str = Field(description="Orden a ejecutar (máx. LAB_MAX_COMMAND_LENGTH).")


class MissionExecuteResponse(BaseModel):
    execution: LabExecuteResponse
    objectives: list[ObjectiveStateOut]
    objectives_completed: int
    objectives_total: int
    all_objectives_met: bool


class NextMissionOut(BaseModel):
    id: str
    title: str
    status: MissionStatus


class AchievementUnlockedOut(BaseModel):
    id: str
    title: str
    description: str


class AdaptiveBonusOut(BaseModel):
    """Bonificacion adaptativa de la Fase 7 (docs/CONTRACT_PHASE7.md §5)."""

    status: Literal["applied", "no_bonus", "model_unavailable", "prediction_failed"]
    bonus_xp: int
    predicted_attempts: float | None
    source: str
    difficulty_pct: float
    catch_up_pct: float
    performance_pct: float
    total_pct: float
    ranking_position: int | None
    ranking_total: int | None
    model_version: str | None
    policy_version: str


class CompletionSummaryOut(BaseModel):
    xp_awarded: int
    reward_status: RewardStatus
    base_xp: int = 0
    bonus_xp: int = 0
    adaptive_bonus: AdaptiveBonusOut | None = None
    xp_total: int
    level: LevelInfoOut
    level_up: bool
    previous_level: int
    achievements_unlocked: list[AchievementUnlockedOut]
    elapsed_seconds: float
    stats: AttemptStatsOut
    next_mission: NextMissionOut | None


class ValidationResponse(BaseModel):
    completed: bool
    already_completed: bool
    objectives: list[ObjectiveStateOut]
    objectives_completed: int
    objectives_total: int
    summary: CompletionSummaryOut | None


class HintRequest(BaseModel):
    """Cuerpo opcional de la pista. Sin cuerpo equivale a ``accept_assistance = false``."""

    model_config = ConfigDict(extra="forbid", strict=True)

    accept_assistance: bool = Field(
        default=False,
        description="True si el estudiante acepta la ayuda sobre la mision tras la confirmacion",
    )


class HintResponse(BaseModel):
    hints_revealed: list[HintRevealedOut]
    hints_total: int
