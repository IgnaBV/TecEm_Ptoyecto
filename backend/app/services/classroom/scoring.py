"""Puntos, ranking y analitica por clase (Fase 8.3, docs/CONTRACT_PHASE8_X.md §7 y §8).

- Los puntos de clase viven en ``class_point_transactions`` y NUNCA tocan la XP global,
  los niveles ni el ranking general.
- Cada reto puntua una sola vez por estudiante (primera vez que lo completa): las claves
  de operacion son unicas en base de datos.
- Bonificacion por autonomia: porcentaje que fija el docente si no se usaron pistas ni tutor.
- Bonificacion adaptativa (experimental, opcional por clase): reutiliza la politica de la
  Fase 7 con el Gradient Boosting y la posicion DENTRO de la clase. La puntuacion base
  nunca depende del modelo.
"""

from __future__ import annotations

import logging
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.classroom import (
    Challenge,
    ChallengeAttempt,
    ChallengeVersion,
    ClassMembership,
    ClassPointTransaction,
    Classroom,
)
from app.models.user import User
from app.services.lab.limits import as_utc, utc_now
from app.services.progress import adaptive_bonus
from app.services.ranking.leaderboard import RankingSnapshot

logger = logging.getLogger(__name__)

COMPLETION = "challenge_completion"
AUTONOMY = "autonomy_bonus"
ADAPTIVE = "adaptive_bonus"


@dataclass(frozen=True)
class Award:
    base_points: int
    autonomy_points: int
    adaptive_points: int
    first_completion: bool
    adaptive_status: str | None = None
    predicted_attempts: float | None = None

    @property
    def total(self) -> int:
        return self.base_points + self.autonomy_points + self.adaptive_points


def _key(attempt: ChallengeAttempt, reason: str) -> str:
    return f"{reason}:{attempt.class_id}:{attempt.user_id}:{attempt.challenge_id}"


def award_of(db: Session, attempt: ChallengeAttempt) -> Award | None:
    rows = list(db.scalars(select(ClassPointTransaction).where(ClassPointTransaction.attempt_id == attempt.id)))
    if not rows:
        return None
    by_reason = {row.reason: row for row in rows}
    adaptive = by_reason.get(ADAPTIVE)
    return Award(
        base_points=by_reason[COMPLETION].points if COMPLETION in by_reason else 0,
        autonomy_points=by_reason[AUTONOMY].points if AUTONOMY in by_reason else 0,
        adaptive_points=adaptive.points if adaptive else 0,
        first_completion=True,
        adaptive_status=(adaptive.details or {}).get("status") if adaptive else None,
        predicted_attempts=(adaptive.details or {}).get("predicted_attempts") if adaptive else None,
    )


# ---------------------------------------------------------------------------
# Caracteristicas del estudiante DENTRO de la clase (para el modelo adaptativo)
# ---------------------------------------------------------------------------
def class_features(db: Session, class_id: str, user_id: int, difficulty: int, before_attempt: str) -> dict[str, Any]:
    """Mismas 7 features que el modelo, calculadas solo con los retos de esta clase."""
    attempts = list(
        db.scalars(
            select(ChallengeAttempt).where(
                ChallengeAttempt.class_id == class_id,
                ChallengeAttempt.user_id == user_id,
                ChallengeAttempt.is_preview.is_(False),
                ChallengeAttempt.id != before_attempt,
            ).order_by(ChallengeAttempt.started_at)
        )
    )
    completed = [a for a in attempts if a.status == "completed"]
    challenges_done = {a.challenge_id for a in completed}
    total_cmd = sum(a.commands_total for a in attempts)
    ok_cmd = sum(a.commands_success for a in attempts)
    per_challenge = Counter(a.challenge_id for a in attempts)
    avg_attempts = (
        sum(per_challenge[c] for c in challenges_done) / len(challenges_done) if challenges_done else 1.0
    )
    times = [
        (as_utc(a.ended_at) - as_utc(a.started_at)).total_seconds() for a in completed if a.ended_at is not None
    ]
    streak = 0
    for a in reversed(completed):
        if per_challenge[a.challenge_id] == 1:
            streak += 1
        else:
            break
    published = db.scalar(
        select(func.count()).select_from(Challenge).where(
            Challenge.class_id == class_id, Challenge.status == "published"
        )
    ) or 1
    return {
        "missions_completed": len(challenges_done),
        "accuracy": round(ok_cmd / total_cmd, 4) if total_cmd else 0.0,
        "average_attempts": round(avg_attempts, 4),
        "average_time_seconds": round(sum(times) / len(times), 2) if times else 0.0,
        "current_streak": streak,
        "difficulty": difficulty,
        "progress_rate": round(min(1.0, len(challenges_done) / published), 4),
    }


# ---------------------------------------------------------------------------
# Entrega de puntos
# ---------------------------------------------------------------------------
def award(
    db: Session,
    attempt: ChallengeAttempt,
    version: ChallengeVersion,
    classroom: Classroom,
    predictor: Any | None,
) -> Award:
    already = db.scalar(
        select(ClassPointTransaction.id).where(ClassPointTransaction.operation_key == _key(attempt, COMPLETION))
    )
    if already is not None:
        return Award(0, 0, 0, first_completion=False)

    spec = version.spec or {}
    base = version.base_points
    autonomy_pct = int((spec.get("assistance") or {}).get("autonomy_bonus_pct") or 0)
    autonomous = attempt.hints_used == 0 and attempt.tutor_requests == 0
    autonomy_points = round(base * autonomy_pct / 100) if autonomy_pct and autonomous else 0

    adaptive_points = 0
    adaptive_status: str | None = None
    predicted: float | None = None
    details: dict[str, Any] = {}
    if classroom.adaptive_enabled:
        board = leaderboard(db, classroom.id)
        me = next((row for row in board if row.user_id == attempt.user_id), None)
        ranking = RankingSnapshot(me.position, len(board), me.standing) if me else None
        features = class_features(db, classroom.id, attempt.user_id, version.difficulty, attempt.id)
        breakdown = adaptive_bonus.compute_bonus(
            base_xp=base,
            mission_difficulty=version.difficulty,
            snapshot={"ready": features["missions_completed"] >= 1, "features": features},
            ranking=ranking,
            predictor=predictor,
            include_autonomy=False,
        )
        adaptive_status = breakdown.status
        predicted = breakdown.predicted_attempts
        adaptive_points = breakdown.bonus_xp if breakdown.status == "applied" else 0
        details = {
            "status": breakdown.status,
            "source": breakdown.source,
            "predicted_attempts": breakdown.predicted_attempts,
            "difficulty_pct": breakdown.difficulty_pct,
            "catch_up_pct": breakdown.catch_up_pct,
            "policy_version": adaptive_bonus.POLICY_VERSION,
            "experimental": True,
        }

    now = utc_now()
    rows = [
        ClassPointTransaction(
            class_id=attempt.class_id, user_id=attempt.user_id, challenge_id=attempt.challenge_id,
            attempt_id=attempt.id, reason=COMPLETION, points=base,
            operation_key=_key(attempt, COMPLETION), details={"version": version.version}, created_at=now,
        )
    ]
    if autonomy_points:
        rows.append(
            ClassPointTransaction(
                class_id=attempt.class_id, user_id=attempt.user_id, challenge_id=attempt.challenge_id,
                attempt_id=attempt.id, reason=AUTONOMY, points=autonomy_points,
                operation_key=_key(attempt, AUTONOMY), details={"pct": autonomy_pct}, created_at=now,
            )
        )
    if classroom.adaptive_enabled:
        rows.append(
            ClassPointTransaction(
                class_id=attempt.class_id, user_id=attempt.user_id, challenge_id=attempt.challenge_id,
                attempt_id=attempt.id, reason=ADAPTIVE, points=adaptive_points,
                operation_key=_key(attempt, ADAPTIVE), details=details, created_at=now,
            )
        )
    try:
        with db.begin_nested():
            db.add_all(rows)
            db.flush()
        db.get(ChallengeAttempt, attempt.id).points_awarded = sum(row.points for row in rows)  # type: ignore[union-attr]
        db.commit()
    except IntegrityError:
        # Otra peticion entrego los puntos a la vez: no se duplican.
        db.rollback()
        return Award(0, 0, 0, first_completion=False)
    return Award(base, autonomy_points, adaptive_points, True, adaptive_status, predicted)


# ---------------------------------------------------------------------------
# Ranking de la clase
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ClassRankingRow:
    user_id: int
    username: str
    display_name: str
    points: int
    challenges_completed: int
    position: int
    standing: float


def leaderboard(db: Session, class_id: str) -> list[ClassRankingRow]:
    members = db.execute(
        select(User.id, User.username, User.display_name)
        .join(ClassMembership, ClassMembership.user_id == User.id)
        .where(ClassMembership.class_id == class_id, ClassMembership.status == "active")
    ).all()
    points = dict(
        db.execute(
            select(ClassPointTransaction.user_id, func.sum(ClassPointTransaction.points))
            .where(ClassPointTransaction.class_id == class_id)
            .group_by(ClassPointTransaction.user_id)
        ).all()
    )
    completed = dict(
        db.execute(
            select(ClassPointTransaction.user_id, func.count(func.distinct(ClassPointTransaction.challenge_id)))
            .where(ClassPointTransaction.class_id == class_id, ClassPointTransaction.reason == COMPLETION)
            .group_by(ClassPointTransaction.user_id)
        ).all()
    )
    reached = dict(
        db.execute(
            select(ClassPointTransaction.user_id, func.max(ClassPointTransaction.created_at))
            .where(ClassPointTransaction.class_id == class_id)
            .group_by(ClassPointTransaction.user_id)
        ).all()
    )
    far_future = utc_now() + timedelta(days=36500)
    ordered = sorted(
        members,
        key=lambda m: (
            -int(points.get(m.id) or 0),
            -int(completed.get(m.id) or 0),
            as_utc(reached[m.id]) if m.id in reached else far_future,
            m.id,
        ),
    )
    total = len(ordered)
    rows: list[ClassRankingRow] = []
    previous: tuple[int, int] | None = None
    position = 0
    for index, member in enumerate(ordered, start=1):
        score = (int(points.get(member.id) or 0), int(completed.get(member.id) or 0))
        if score != previous:
            position = index
            previous = score
        standing = 1.0 if total <= 1 else round((total - position) / (total - 1), 4)
        rows.append(
            ClassRankingRow(member.id, member.username, member.display_name, score[0], score[1], position, standing)
        )
    return rows


# ---------------------------------------------------------------------------
# Analitica del docente
# ---------------------------------------------------------------------------
@dataclass
class ChallengeStats:
    challenge_id: str
    title: str
    status: str
    attempts: int = 0
    completions: int = 0
    students_completed: int = 0
    avg_attempts_to_complete: float | None = None
    avg_time_seconds: float | None = None
    hardest_objectives: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class StudentStats:
    user_id: int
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
    last_activity_at: Any
    needs_support: bool


@dataclass
class ClassAnalytics:
    members: int
    active_students: int
    challenges_published: int
    completion_rate: float | None
    success_rate: float | None
    avg_attempts_per_challenge: float | None
    avg_time_seconds: float | None
    hints_used: int
    tutor_requests: int
    top_failed_commands: list[tuple[str, int]]
    score_distribution: list[tuple[str, int]]
    points_timeline: list[tuple[str, int]]
    challenges: list[ChallengeStats]
    students: list[StudentStats]


def _buckets(values: list[int]) -> list[tuple[str, int]]:
    if not values:
        return []
    top = max(values) or 1
    step = max(1, -(-top // 5))
    buckets = [(f"{i * step}-{(i + 1) * step - 1}", 0) for i in range(5)]
    counts = [0] * 5
    for value in values:
        counts[min(4, value // step)] += 1
    return [(label, counts[i]) for i, (label, _) in enumerate(buckets)]


def analytics(db: Session, class_id: str) -> ClassAnalytics:
    board = leaderboard(db, class_id)
    member_ids = {row.user_id for row in board}
    attempts = [
        a for a in db.scalars(
            select(ChallengeAttempt).where(ChallengeAttempt.class_id == class_id, ChallengeAttempt.is_preview.is_(False))
        )
        if a.user_id in member_ids
    ]
    challenge_rows = list(db.scalars(select(Challenge).where(Challenge.class_id == class_id).order_by(Challenge.created_at)))
    published = [c for c in challenge_rows if c.status == "published"]
    week_ago = utc_now() - timedelta(days=7)
    active_ids = {a.user_id for a in attempts if as_utc(a.last_activity_at) >= week_ago}

    total_cmd = sum(a.commands_total for a in attempts)
    ok_cmd = sum(a.commands_success for a in attempts)
    failed: Counter[str] = Counter()
    for a in attempts:
        for name, count in (a.failed_commands or {}).items():
            failed[name] += int(count)

    done_pairs = {(a.user_id, a.challenge_id) for a in attempts if a.status == "completed"}
    possible = len(member_ids) * len(published)
    completed_attempts = [a for a in attempts if a.status == "completed" and a.ended_at is not None]
    times = [(as_utc(a.ended_at) - as_utc(a.started_at)).total_seconds() for a in completed_attempts]

    by_challenge: dict[str, list[ChallengeAttempt]] = defaultdict(list)
    for a in attempts:
        by_challenge[a.challenge_id].append(a)
    challenge_stats: list[ChallengeStats] = []
    for challenge in challenge_rows:
        rows = by_challenge.get(challenge.id, [])
        version_number = challenge.published_version or challenge.latest_version
        version = db.scalar(
            select(ChallengeVersion).where(
                ChallengeVersion.challenge_id == challenge.id, ChallengeVersion.version == version_number
            )
        )
        stats = ChallengeStats(challenge.id, version.title if version else "", challenge.status)
        stats.attempts = len(rows)
        finished = [a for a in rows if a.status == "completed"]
        stats.completions = len(finished)
        stats.students_completed = len({a.user_id for a in finished})
        if finished:
            per_user = Counter(a.user_id for a in rows)
            stats.avg_attempts_to_complete = round(
                sum(per_user[u] for u in {a.user_id for a in finished}) / stats.students_completed, 2
            )
            durations = [(as_utc(a.ended_at) - as_utc(a.started_at)).total_seconds() for a in finished if a.ended_at]
            stats.avg_time_seconds = round(sum(durations) / len(durations), 1) if durations else None
        if version is not None:
            unfinished = [a for a in rows if a.status != "completed"]
            missing: Counter[str] = Counter()
            for a in unfinished:
                done = set(a.objectives_done or [])
                for objective in version.spec.get("objectives", []):
                    if objective.get("key") not in done:
                        missing[objective.get("key")] += 1
            descriptions = {o.get("key"): o.get("description") for o in version.spec.get("objectives", [])}
            stats.hardest_objectives = [
                {"key": key, "description": descriptions.get(key, key), "pending_in": count}
                for key, count in missing.most_common(3)
            ]
        challenge_stats.append(stats)

    by_user: dict[int, list[ChallengeAttempt]] = defaultdict(list)
    for a in attempts:
        by_user[a.user_id].append(a)
    students: list[StudentStats] = []
    for row in board:
        rows = by_user.get(row.user_id, [])
        cmd = sum(a.commands_total for a in rows)
        ok = sum(a.commands_success for a in rows)
        rate = round(ok / cmd, 4) if cmd else None
        last = max((as_utc(a.last_activity_at) for a in rows), default=None)
        unfinished = sum(1 for a in rows if a.status in ("abandoned", "expired"))
        students.append(
            StudentStats(
                user_id=row.user_id,
                username=row.username,
                display_name=row.display_name,
                points=row.points,
                position=row.position,
                challenges_completed=row.challenges_completed,
                attempts=len(rows),
                commands_total=cmd,
                success_rate=rate,
                hints_used=sum(a.hints_used for a in rows),
                tutor_requests=sum(a.tutor_requests for a in rows),
                last_activity_at=last,
                needs_support=(rate is not None and rate < 0.5 and cmd >= 5) or unfinished >= 2,
            )
        )

    timeline: dict[str, int] = defaultdict(int)
    for created, points in db.execute(
        select(ClassPointTransaction.created_at, ClassPointTransaction.points)
        .where(ClassPointTransaction.class_id == class_id)
        .order_by(ClassPointTransaction.created_at)
    ).all():
        timeline[as_utc(created).date().isoformat()] += int(points)

    return ClassAnalytics(
        members=len(member_ids),
        active_students=len(active_ids),
        challenges_published=len(published),
        completion_rate=round(len(done_pairs) / possible, 4) if possible else None,
        success_rate=round(ok_cmd / total_cmd, 4) if total_cmd else None,
        avg_attempts_per_challenge=round(len(attempts) / len({(a.user_id, a.challenge_id) for a in attempts}), 2)
        if attempts else None,
        avg_time_seconds=round(sum(times) / len(times), 1) if times else None,
        hints_used=sum(a.hints_used for a in attempts),
        tutor_requests=sum(a.tutor_requests for a in attempts),
        top_failed_commands=failed.most_common(6),
        score_distribution=_buckets([row.points for row in board]),
        points_timeline=sorted(timeline.items()),
        challenges=challenge_stats,
        students=students,
    )
