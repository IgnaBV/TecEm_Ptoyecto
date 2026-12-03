"""Esquemas de la API de docentes, clases y retos (docs/CONTRACT_PHASE8_X.md §9).

Ninguna respuesta expone correos ni ids internos de usuario: se identifica a los
estudiantes por ``username`` y ``display_name``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.lab import LabExecuteResponse

ClassRoleOut = Literal["teacher", "student"]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# Docentes y administracion
# ---------------------------------------------------------------------------
class TeacherRequestIn(_In):
    message: str = Field(default="", max_length=500)


class TeacherRequestOut(BaseModel):
    id: int
    status: Literal["pending", "approved", "rejected"]
    message: str
    created_at: datetime
    decided_at: datetime | None
    username: str | None = None
    display_name: str | None = None


class MyTeacherStatusOut(BaseModel):
    role: str
    is_teacher: bool
    request: TeacherRequestOut | None


class TeacherRequestListOut(BaseModel):
    items: list[TeacherRequestOut]


# ---------------------------------------------------------------------------
# Clases
# ---------------------------------------------------------------------------
class ClassCreateIn(_In):
    name: str = Field(min_length=3, max_length=80)
    description: str = Field(default="", max_length=500)


class ClassUpdateIn(_In):
    name: str | None = Field(default=None, min_length=3, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    invite_enabled: bool | None = None
    adaptive_enabled: bool | None = None
    status: Literal["active", "archived"] | None = None


class JoinClassIn(_In):
    code: str = Field(min_length=4, max_length=20)


class ClassSummaryOut(BaseModel):
    id: str
    name: str
    description: str
    role: ClassRoleOut
    teacher_name: str
    members: int
    challenges: int
    status: str
    invite_code: str | None = None


class ClassListOut(BaseModel):
    is_teacher: bool
    items: list[ClassSummaryOut]


class ChallengeCardOut(BaseModel):
    id: str
    title: str
    description: str
    difficulty: int
    base_points: int
    status: Literal["draft", "published", "archived"]
    version: int
    published_version: int | None
    availability: Literal["open", "upcoming", "closed"]
    opens_at: datetime | None
    due_at: datetime | None
    max_attempts: int | None
    time_limit_minutes: int | None
    objectives: int
    commands: list[str]
    tutor: str
    # Solo estudiante:
    my_state: Literal["not_started", "active", "completed", "failed"] | None = None
    attempts_used: int | None = None
    my_points: int | None = None
    active_attempt_id: str | None = None
    has_unpublished_changes: bool | None = None


class ClassDetailOut(BaseModel):
    id: str
    name: str
    description: str
    role: ClassRoleOut
    teacher_name: str
    status: str
    members: int
    invite_code: str | None
    invite_enabled: bool | None
    adaptive_enabled: bool
    my_points: int | None
    my_position: int | None
    challenges: list[ChallengeCardOut]


class ClassRankingEntryOut(BaseModel):
    position: int
    username: str
    display_name: str
    points: int
    challenges_completed: int
    is_me: bool


class ClassRankingOut(BaseModel):
    total: int
    items: list[ClassRankingEntryOut]


class ChallengeStatsOut(BaseModel):
    challenge_id: str
    title: str
    status: str
    attempts: int
    completions: int
    students_completed: int
    avg_attempts_to_complete: float | None
    avg_time_seconds: float | None
    hardest_objectives: list[dict[str, Any]]


class StudentStatsOut(BaseModel):
    username: str
    display_name: str
    points: int
    position: int
    challenges_completed: int
    attempts: int
    commands_total: int
    success_rate: float | None
    hints_used: int
    tutor_requests: int
    last_activity_at: datetime | None
    needs_support: bool


class LabeledCount(BaseModel):
    label: str
    value: int


class ClassAnalyticsOut(BaseModel):
    members: int
    active_students: int
    challenges_published: int
    completion_rate: float | None
    success_rate: float | None
    avg_attempts_per_challenge: float | None
    avg_time_seconds: float | None
    hints_used: int
    tutor_requests: int
    top_failed_commands: list[LabeledCount]
    score_distribution: list[LabeledCount]
    points_timeline: list[LabeledCount]
    challenges: list[ChallengeStatsOut]
    students: list[StudentStatsOut]


# ---------------------------------------------------------------------------
# Retos
# ---------------------------------------------------------------------------
class ScheduleIn(_In):
    opens_at: datetime | None = None
    due_at: datetime | None = None
    max_attempts: int | None = Field(default=None, ge=1, le=50)
    time_limit_minutes: int | None = Field(default=None, ge=5, le=480)


class ChallengeWriteIn(_In):
    # La especificacion se valida en el servicio (mensajes legibles para el docente).
    spec: dict[str, Any]
    schedule: ScheduleIn = Field(default_factory=ScheduleIn)


class ConditionOut(BaseModel):
    kind: str
    label: str
    path: str | None = None
    node_type: str | None = None
    content: str | None = None
    command: str | None = None
    target: str | None = None
    arg_style: str | None = None


class ObjectiveOut(BaseModel):
    key: str
    description: str
    conditions: list[ConditionOut] | None = None


class VersionOut(BaseModel):
    version: int
    title: str
    published_at: datetime | None
    created_at: datetime


class ChallengeDetailOut(BaseModel):
    id: str
    class_id: str
    status: str
    version: int
    published_version: int | None
    role: ClassRoleOut
    title: str
    description: str
    instructions: str
    learning_goals: str
    difficulty: int
    base_points: int
    commands: list[str]
    tutor: str
    autonomy_bonus_pct: int
    hints_total: int
    objectives: list[ObjectiveOut]
    availability: str
    opens_at: datetime | None
    due_at: datetime | None
    max_attempts: int | None
    time_limit_minutes: int | None
    # Solo docente: especificacion editable completa y versiones.
    spec: dict[str, Any] | None = None
    versions: list[VersionOut] | None = None


class StartChallengeIn(_In):
    preview: bool = False


class ObjectiveStateOut(BaseModel):
    key: str
    description: str
    completed: bool


class ChallengeAttemptOut(BaseModel):
    attempt_id: str
    class_id: str
    challenge_id: str
    version: int
    title: str
    instructions: str
    description: str
    status: Literal["active", "completed", "abandoned", "expired"]
    is_preview: bool
    attempt_number: int
    lab_session_id: str | None
    started_at: datetime
    expires_at: datetime | None
    objectives: list[ObjectiveStateOut]
    objectives_completed: int
    objectives_total: int
    hints: list[str]
    hints_total: int
    tutor: str
    autonomy_bonus_pct: int
    commands: list[str]
    commands_total: int
    commands_success: int
    commands_failed: int
    points_awarded: int


class ChallengeExecuteIn(_In):
    command: str = Field(max_length=2000)


class ChallengeExecuteOut(BaseModel):
    execution: LabExecuteResponse
    objectives: list[ObjectiveStateOut]
    objectives_completed: int
    objectives_total: int


class AwardOut(BaseModel):
    base_points: int
    autonomy_points: int
    adaptive_points: int
    total: int
    first_completion: bool
    adaptive_status: str | None
    predicted_attempts: float | None


class ChallengeValidateOut(BaseModel):
    completed: bool
    attempt: ChallengeAttemptOut
    award: AwardOut | None


class GenerateChallengeIn(_In):
    # Las reglas (tema, dificultad 1-5, duración, semilla) se validan en el servicio.
    theme: str
    difficulty: int
    length: str
    seed: int | None = None


class GeneratedChallengeOut(BaseModel):
    spec: dict[str, Any]
    reference_solution: list[str]
    seed: int


class GeneratorThemeOut(BaseModel):
    id: str
    label: str
    description: str


class GeneratorLengthOut(BaseModel):
    id: str
    label: str
    objectives: str


class BuilderMetaOut(BaseModel):
    condition_kinds: list[str]
    commands: list[str]
    tutor_modes: list[str]
    limits: dict[str, int]
    home: str
    generator_themes: list[GeneratorThemeOut]
    generator_lengths: list[GeneratorLengthOut]
