"""Construccion de los esquemas de misiones a partir de los servicios (docs/CONTRACT_PHASE6.md §10.1).

Sin reglas de negocio: solo lee el catalogo, la base y los resultados de lifecycle.py, y
los convierte en esquemas. Las pistas no reveladas y las condiciones nunca salen de aqui.
"""

from __future__ import annotations

from dataclasses import asdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.adaptive import AdaptiveReward
from app.models.lab import LabSession
from app.models.mission import Mission, MissionAttempt
from app.schemas.missions import (
    ActiveAttemptResponse,
    AchievementUnlockedOut,
    AttemptStatsOut,
    AutonomyOut,
    AttemptView,
    ChapterOut,
    CatalogProgressOut,
    AdaptiveBonusOut,
    CompletionSummaryOut,
    HintResponse,
    HintRevealedOut,
    MissionCatalogResponse,
    MissionDetailOut,
    MissionExecuteResponse,
    MissionSummaryOut,
    NextMissionOut,
    ObjectiveSpecOut,
    ObjectiveStateOut,
    PrerequisiteOut,
    ValidationResponse,
)
from app.schemas.progress import LevelInfoOut
from app.services.lab.limits import as_utc
from app.services.missions import lifecycle
from app.services.missions.catalog import CHAPTER_TITLES, MISSIONS, MissionSpec, get_mission
from app.services.missions.evaluator import ObjectiveResult
from app.services.progress import adaptive_bonus, autonomy, performance


def difficulty_label(difficulty: int) -> str:
    if difficulty <= 1:
        return "Básica"
    if difficulty <= 3:
        return "Intermedia"
    return "Avanzada"


def _sentences(text: str) -> list[str]:
    """Divide los objetivos de aprendizaje del catalogo en frases (una por elemento de lista)."""
    parts = [part.strip() for part in text.split(". ") if part.strip()]
    return [part if part.endswith(".") else f"{part}." for part in parts]


def _available_ids(db: Session) -> set[str]:
    return set(db.scalars(select(Mission.id).where(Mission.available.is_(True))).all())


def _available_specs(db: Session) -> list[MissionSpec]:
    available = _available_ids(db)
    return sorted((spec for spec in MISSIONS if spec.id in available), key=lambda s: s.position)


def _status_map(db: Session, user_id: int | None) -> dict[str, str] | None:
    """Estado de cada mision para el estudiante; None para invitados."""
    if user_id is None:
        return None
    return lifecycle.mission_states(db, user_id)


def _summary(
    spec: MissionSpec, statuses: dict[str, str] | None
) -> MissionSummaryOut:
    prerequisites = [
        PrerequisiteOut(
            id=prerequisite_id,
            title=_title_of(prerequisite_id),
            completed=None if statuses is None else statuses.get(prerequisite_id) == "completed",
        )
        for prerequisite_id in spec.prerequisites
    ]
    return MissionSummaryOut(
        id=spec.id,
        chapter=spec.chapter,
        position=spec.position,
        title=spec.title,
        summary=spec.summary,
        difficulty=spec.difficulty,
        difficulty_label=difficulty_label(spec.difficulty),
        xp_reward=spec.xp_reward,
        commands=list(spec.commands),
        status=None if statuses is None else statuses.get(spec.id),  # type: ignore[arg-type]
        prerequisites=prerequisites,
        objectives_total=len(spec.objectives),
    )


def _title_of(mission_id: str) -> str:
    spec = get_mission(mission_id)
    return spec.title if spec is not None else mission_id


def catalog(db: Session, user_id: int | None) -> MissionCatalogResponse:
    statuses = _status_map(db, user_id)
    specs = _available_specs(db)
    chapters: dict[int, list[MissionSummaryOut]] = {}
    for spec in specs:
        chapters.setdefault(spec.chapter, []).append(_summary(spec, statuses))
    progress = None
    if statuses is not None:
        progress = CatalogProgressOut(
            completed=sum(1 for state in statuses.values() if state == "completed"),
            total=len(statuses),
        )
    return MissionCatalogResponse(
        chapters=[
            ChapterOut(
                chapter=chapter,
                title=CHAPTER_TITLES.get(chapter, f"Capítulo {chapter}"),
                missions=missions,
            )
            for chapter, missions in sorted(chapters.items())
        ],
        authenticated=user_id is not None,
        progress=progress,
    )


def detail(db: Session, mission_id: str, user_id: int | None) -> MissionDetailOut:
    spec = get_mission(mission_id)
    if spec is None or mission_id not in _available_ids(db):
        raise lifecycle.MissionNotFoundError()
    statuses = _status_map(db, user_id)
    summary = _summary(spec, statuses)
    return MissionDetailOut(
        **summary.model_dump(),
        description=spec.description,
        learning_goals=_sentences(spec.learning_goals),
        objectives=[ObjectiveSpecOut(key=o.key, description=o.description) for o in spec.objectives],
        hints_total=lifecycle.HINT_LEVELS_TOTAL,
    )


def _stats(db: Session, attempt: MissionAttempt) -> AttemptStatsOut:
    help_counts = performance.help_counts_for(db, [attempt.id]).get(attempt.id, {})
    requests, hints = performance.help_split(help_counts)
    return AttemptStatsOut(
        commands_total=attempt.commands_total,
        commands_success=attempt.commands_success,
        commands_failed=attempt.commands_failed,
        syntax_errors=attempt.syntax_errors,
        invalid_operations=attempt.invalid_operations,
        restarts=attempt.restarts,
        validation_requests=attempt.validation_requests,
        help_requests=requests,
        hints_used=hints,
    )


def _autonomy(db: Session, attempt: MissionAttempt, *, policy_active: bool) -> AutonomyOut:
    """Estado de la bonificacion por autonomia (docs/CONTRACT_PHASE6_1.md §3.4)."""
    view = autonomy.autonomy_view(db, attempt, policy_active=policy_active)
    return AutonomyOut(
        state=view.state,
        eligible=view.eligible,
        assisted=view.assisted,
        errors=view.errors,
        error_budget=view.error_budget,
        commands_evaluated=view.commands_evaluated,
        bonus_pct=view.bonus_pct,
        policy_active=view.policy_active,
    )


def _objective_states(results: list[ObjectiveResult]) -> list[ObjectiveStateOut]:
    return [
        ObjectiveStateOut(key=item.key, description=item.description, completed=item.completed)
        for item in results
    ]


def attempt_view(
    db: Session,
    user_id: int,
    attempt: MissionAttempt,
    settings: Settings,
    *,
    policy_active: bool,
) -> AttemptView:
    spec = get_mission(attempt.mission_id)
    if spec is None:
        raise lifecycle.MissionNotFoundError()
    statuses = _status_map(db, user_id)
    results = lifecycle.current_objectives(db, attempt, settings)
    lab_session = db.get(LabSession, attempt.lab_session_id) if attempt.lab_session_id else None
    environment_id = (
        lab_session.id if lab_session is not None and lab_session.archived_at is None else None
    )
    levels = lifecycle.revealed_hint_levels(db, attempt.id)
    return AttemptView(
        attempt_id=attempt.id,
        mission=_summary(spec, statuses),
        status=attempt.status,  # type: ignore[arg-type]
        attempt_number=attempt.attempt_number,
        is_replay=attempt.is_replay,
        environment_id=environment_id,
        started_at=as_utc(attempt.started_at),
        ended_at=as_utc(attempt.ended_at) if attempt.ended_at is not None else None,
        elapsed_seconds=performance.elapsed_seconds(attempt),
        objectives=_objective_states(results),
        objectives_completed=sum(1 for item in results if item.completed),
        objectives_total=len(results),
        hints_revealed=[
            HintRevealedOut(level=level, text=spec.hints[level - 1]) for level in levels
        ],
        hints_total=lifecycle.HINT_LEVELS_TOTAL,
        stats=_stats(db, attempt),
        autonomy=_autonomy(db, attempt, policy_active=policy_active),
    )


def active(db: Session, user_id: int, settings: Settings, *, policy_active: bool) -> ActiveAttemptResponse:
    attempt = lifecycle.get_active(db, user_id, settings)
    if attempt is None:
        return ActiveAttemptResponse(attempt=None)
    return ActiveAttemptResponse(
        attempt=attempt_view(db, user_id, attempt, settings, policy_active=policy_active)
    )


def execute_response(outcome: lifecycle.ExecuteOutcome) -> MissionExecuteResponse:
    completed = sum(1 for item in outcome.objectives if item.completed)
    total = len(outcome.objectives)
    return MissionExecuteResponse(
        execution=outcome.execution,
        objectives=_objective_states(outcome.objectives),
        objectives_completed=completed,
        objectives_total=total,
        all_objectives_met=total > 0 and completed == total,
    )


def validation_response(
    db: Session, user_id: int, outcome: lifecycle.ValidateOutcome
) -> ValidationResponse:
    total = len(outcome.objectives)
    completed = sum(1 for item in outcome.objectives if item.completed)
    summary = None
    if outcome.summary is not None:
        data = outcome.summary
        next_mission = None
        if data.next_mission_id is not None:
            next_spec = get_mission(data.next_mission_id)
            next_status = lifecycle.mission_states(db, user_id).get(data.next_mission_id)
            if next_spec is not None and next_status is not None:
                next_mission = NextMissionOut(
                    id=next_spec.id,
                    title=next_spec.title,
                    status=next_status,  # type: ignore[arg-type]
                )
        summary = CompletionSummaryOut(
            xp_awarded=data.xp_awarded,
            reward_status=data.reward_status,  # type: ignore[arg-type]
            base_xp=data.base_xp,
            bonus_xp=data.bonus_xp,
            adaptive_bonus=adaptive_bonus_out(db, outcome.attempt.id),
            xp_total=data.xp_total,
            level=LevelInfoOut(**asdict(data.level)),
            level_up=data.level_up,
            previous_level=data.previous_level,
            achievements_unlocked=[
                AchievementUnlockedOut(id=spec.id, title=spec.title, description=spec.description)
                for spec in data.achievements_unlocked
            ],
            elapsed_seconds=performance.elapsed_seconds(outcome.attempt),
            stats=_stats(db, outcome.attempt),
            next_mission=next_mission,
        )
    return ValidationResponse(
        completed=outcome.completed,
        already_completed=outcome.already_completed,
        objectives=_objective_states(outcome.objectives),
        objectives_completed=completed,
        objectives_total=total,
        summary=summary,
    )


def hint_response(outcome: lifecycle.HintOutcome) -> HintResponse:
    return HintResponse(
        hints_revealed=[HintRevealedOut(level=level, text=text) for level, text in outcome.revealed],
        hints_total=outcome.total,
    )


def adaptive_bonus_out(db: Session, attempt_id: str) -> AdaptiveBonusOut | None:
    """Decision de bonificacion registrada para el intento (None si no la hubo)."""
    row = db.scalar(select(AdaptiveReward).where(AdaptiveReward.attempt_id == attempt_id))
    if row is None:
        return None
    components = row.components or {}
    return AdaptiveBonusOut(
        status=row.status,  # type: ignore[arg-type]
        bonus_xp=row.bonus_xp,
        predicted_attempts=row.predicted_attempts,
        source=str(components.get("source", "none")),
        difficulty_pct=float(components.get("difficulty_pct", 0.0)),
        catch_up_pct=float(components.get("catch_up_pct", 0.0)),
        performance_pct=float(components.get("performance_pct", 0.0)),
        total_pct=float(components.get("total_pct", 0.0)),
        ranking_position=row.ranking_position,
        ranking_total=row.ranking_total,
        model_version=row.model_version,
        policy_version=row.policy_version,
    )
