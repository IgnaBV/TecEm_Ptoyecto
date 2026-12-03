"""Conversion de los modelos del modulo de clases a las respuestas de la API."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.classroom import (
    Challenge,
    ChallengeAttempt,
    ChallengeVersion,
    ClassPointTransaction,
    Classroom,
    TeacherRequest,
)
from app.models.user import User
from app.schemas.classroom import (
    AwardOut,
    ChallengeAttemptOut,
    ChallengeCardOut,
    ChallengeDetailOut,
    ClassAnalyticsOut,
    ClassDetailOut,
    ClassRankingEntryOut,
    ClassRankingOut,
    ConditionOut,
    LabeledCount,
    ObjectiveOut,
    ObjectiveStateOut,
    TeacherRequestOut,
    VersionOut,
    ChallengeStatsOut,
    StudentStatsOut,
)
from app.services.classroom import challenges, scoring
from app.services.classroom.attempts import AttemptView, ObjectiveState
from app.services.classroom.classes import ClassAccess
from app.services.classroom.spec import describe_condition
from app.services.lab.limits import as_utc


def teacher_request_out(request: TeacherRequest, user: User | None = None) -> TeacherRequestOut:
    return TeacherRequestOut(
        id=request.id,
        status=request.status,  # type: ignore[arg-type]
        message=request.message,
        created_at=as_utc(request.created_at),
        decided_at=as_utc(request.decided_at) if request.decided_at else None,
        username=user.username if user else None,
        display_name=user.display_name if user else None,
    )


def _card(db: Session, challenge: Challenge, version: ChallengeVersion, user: User, role: str) -> ChallengeCardOut:
    spec = version.spec
    card = ChallengeCardOut(
        id=challenge.id,
        title=version.title,
        description=spec.get("description", ""),
        difficulty=version.difficulty,
        base_points=version.base_points,
        status=challenge.status,  # type: ignore[arg-type]
        version=version.version,
        published_version=challenge.published_version,
        availability=challenges.availability(version),  # type: ignore[arg-type]
        opens_at=as_utc(version.opens_at) if version.opens_at else None,
        due_at=as_utc(version.due_at) if version.due_at else None,
        max_attempts=version.max_attempts,
        time_limit_minutes=version.time_limit_minutes,
        objectives=len(spec.get("objectives", [])),
        commands=list(spec.get("commands", [])),
        tutor=(spec.get("assistance") or {}).get("tutor", "conceptual"),
    )
    if role == "teacher":
        card.has_unpublished_changes = challenge.published_version != challenge.latest_version
        return card
    rows = list(
        db.scalars(
            select(ChallengeAttempt).where(
                ChallengeAttempt.user_id == user.id,
                ChallengeAttempt.challenge_id == challenge.id,
                ChallengeAttempt.is_preview.is_(False),
            )
        )
    )
    points = db.scalar(
        select(func.coalesce(func.sum(ClassPointTransaction.points), 0)).where(
            ClassPointTransaction.user_id == user.id, ClassPointTransaction.challenge_id == challenge.id
        )
    )
    active = next((a for a in rows if a.status == "active"), None)
    if any(a.status == "completed" for a in rows):
        state = "completed"
    elif active is not None:
        state = "active"
    elif rows and version.max_attempts is not None and len(rows) >= version.max_attempts:
        state = "failed"
    else:
        state = "not_started"
    card.my_state = state  # type: ignore[assignment]
    card.attempts_used = len(rows)
    card.my_points = int(points or 0)
    card.active_attempt_id = active.id if active else None
    return card


def class_detail(db: Session, user: User, found: ClassAccess) -> ClassDetailOut:
    classroom: Classroom = found.classroom
    teacher = db.get(User, classroom.teacher_id)
    board = scoring.leaderboard(db, classroom.id)
    me = next((row for row in board if row.user_id == user.id), None)
    items = challenges.list_for_class(db, classroom.id, include_unpublished=found.role == "teacher")
    return ClassDetailOut(
        id=classroom.id,
        name=classroom.name,
        description=classroom.description,
        role=found.role,
        teacher_name=teacher.display_name if teacher else "",
        status=classroom.status,
        members=len(board),
        invite_code=classroom.invite_code if found.role == "teacher" else None,
        invite_enabled=classroom.invite_enabled if found.role == "teacher" else None,
        adaptive_enabled=classroom.adaptive_enabled,
        my_points=me.points if me else None,
        my_position=me.position if me else None,
        challenges=[_card(db, c, v, user, found.role) for c, v in items],
    )


def ranking(db: Session, class_id: str, me_id: int) -> ClassRankingOut:
    board = scoring.leaderboard(db, class_id)
    return ClassRankingOut(
        total=len(board),
        items=[
            ClassRankingEntryOut(
                position=row.position,
                username=row.username,
                display_name=row.display_name,
                points=row.points,
                challenges_completed=row.challenges_completed,
                is_me=row.user_id == me_id,
            )
            for row in board
        ],
    )


def analytics(db: Session, class_id: str) -> ClassAnalyticsOut:
    data = scoring.analytics(db, class_id)
    return ClassAnalyticsOut(
        members=data.members,
        active_students=data.active_students,
        challenges_published=data.challenges_published,
        completion_rate=data.completion_rate,
        success_rate=data.success_rate,
        avg_attempts_per_challenge=data.avg_attempts_per_challenge,
        avg_time_seconds=data.avg_time_seconds,
        hints_used=data.hints_used,
        tutor_requests=data.tutor_requests,
        top_failed_commands=[LabeledCount(label=k, value=v) for k, v in data.top_failed_commands],
        score_distribution=[LabeledCount(label=k, value=v) for k, v in data.score_distribution],
        points_timeline=[LabeledCount(label=k, value=v) for k, v in data.points_timeline],
        challenges=[ChallengeStatsOut(**vars(c)) for c in data.challenges],
        students=[
            StudentStatsOut(**{k: v for k, v in vars(s).items() if k != "user_id"}) for s in data.students
        ],
    )


def _conditions(objective: dict) -> list[ConditionOut]:
    return [ConditionOut(label=describe_condition(c), **c) for c in objective.get("conditions", [])]


def challenge_detail(
    db: Session, challenge: Challenge, version: ChallengeVersion, role: str
) -> ChallengeDetailOut:
    spec = version.spec
    teacher = role == "teacher"
    versions = None
    if teacher:
        versions = [
            VersionOut(
                version=row.version,
                title=row.title,
                published_at=as_utc(row.published_at) if row.published_at else None,
                created_at=as_utc(row.created_at),
            )
            for row in db.scalars(
                select(ChallengeVersion)
                .where(ChallengeVersion.challenge_id == challenge.id)
                .order_by(ChallengeVersion.version.desc())
            )
        ]
    assistance = spec.get("assistance") or {}
    return ChallengeDetailOut(
        id=challenge.id,
        class_id=challenge.class_id,
        status=challenge.status,
        version=version.version,
        published_version=challenge.published_version,
        role=role,  # type: ignore[arg-type]
        title=version.title,
        description=spec.get("description", ""),
        instructions=spec.get("instructions", ""),
        learning_goals=spec.get("learning_goals", ""),
        difficulty=version.difficulty,
        base_points=version.base_points,
        commands=list(spec.get("commands", [])),
        tutor=assistance.get("tutor", "conceptual"),
        autonomy_bonus_pct=int(assistance.get("autonomy_bonus_pct") or 0),
        hints_total=len(spec.get("hints", [])),
        # El estudiante ve QUE debe lograr, no las condiciones internas de evaluacion.
        objectives=[
            ObjectiveOut(
                key=o.get("key", ""),
                description=o.get("description", ""),
                conditions=_conditions(o) if teacher else None,
            )
            for o in spec.get("objectives", [])
        ],
        availability=challenges.availability(version),
        opens_at=as_utc(version.opens_at) if version.opens_at else None,
        due_at=as_utc(version.due_at) if version.due_at else None,
        max_attempts=version.max_attempts,
        time_limit_minutes=version.time_limit_minutes,
        spec=spec if teacher else None,
        versions=versions,
    )


def _objectives(items: list[ObjectiveState]) -> list[ObjectiveStateOut]:
    return [ObjectiveStateOut(key=o.key, description=o.description, completed=o.completed) for o in items]


def attempt_out(view: AttemptView) -> ChallengeAttemptOut:
    attempt = view.attempt
    version = view.version
    expires = (
        as_utc(attempt.started_at) + timedelta(minutes=version.time_limit_minutes)
        if version.time_limit_minutes and attempt.status == "active"
        else None
    )
    return ChallengeAttemptOut(
        attempt_id=attempt.id,
        class_id=attempt.class_id,
        challenge_id=attempt.challenge_id,
        version=attempt.version,
        title=view.spec.title,
        instructions=view.spec.instructions,
        description=view.spec.description,
        status=attempt.status,  # type: ignore[arg-type]
        is_preview=attempt.is_preview,
        attempt_number=attempt.attempt_number,
        lab_session_id=attempt.lab_session_id if attempt.status == "active" else None,
        started_at=as_utc(attempt.started_at),
        expires_at=expires,
        objectives=_objectives(view.objectives),
        objectives_completed=sum(1 for o in view.objectives if o.completed),
        objectives_total=len(view.objectives),
        hints=view.hints,
        hints_total=len(view.spec.hints),
        tutor=view.spec.tutor,
        autonomy_bonus_pct=view.spec.autonomy_bonus_pct,
        commands=list(view.spec.commands),
        commands_total=attempt.commands_total,
        commands_success=attempt.commands_success,
        commands_failed=attempt.commands_failed,
        points_awarded=attempt.points_awarded,
    )


def award_out(award: scoring.Award | None) -> AwardOut | None:
    if award is None:
        return None
    return AwardOut(
        base_points=award.base_points,
        autonomy_points=award.autonomy_points,
        adaptive_points=award.adaptive_points,
        total=award.total,
        first_completion=award.first_completion,
        adaptive_status=award.adaptive_status,
        predicted_attempts=award.predicted_attempts,
    )



