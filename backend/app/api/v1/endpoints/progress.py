"""Endpoints de progreso (Fase 6, docs/CONTRACT_PHASE6.md §10.2; Fases 7 y 8 al final).

Prefijo /progress. Todo exige sesion (401 sin ella) y es solo lectura. Cada consulta
se filtra por el usuario de la cookie: nunca se acepta un user_id de la peticion.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps_auth import CurrentAuth
from app.database.session import get_db
from app.schemas.progress import (
    AchievementItem,
    AchievementsResponse,
    AttemptHistoryItem,
    AttemptHistoryResponse,
    FeatureReportOut,
    LevelInfoOut,
    PerformanceResponse,
    PerformanceSummaryOut,
    ProgressOverview,
    XpItem,
    XpResponse,
)
from app.models.mission import Mission
from app.schemas.missions import AdaptiveBonusOut
from app.schemas.ranking import (
    AdaptiveHistoryItem,
    AdaptiveOverviewResponse,
    AnalyticsResponse,
    CommandBreakdownOut,
    MissionAnalyticsItem,
    NextMissionRefOut,
    RankingSnapshotOut,
    StatusCountsOut,
    XpTimelinePoint,
)
from app.services.ai.registry import AIModelRegistry, get_ai_registry
from app.services.lab.limits import utc_now
from app.services.missions.presenter import adaptive_bonus_out
from app.services.progress import achievements, adaptive_bonus, analytics, views
from app.services.ranking.leaderboard import snapshot_for

router = APIRouter(prefix="/progress", tags=["progress"])

_UNAUTHORIZED = {401: {"description": "Sin sesión iniciada"}}
DbDep = Annotated[Session, Depends(get_db)]
LimitQuery = Annotated[int, Query(ge=1, le=100)]
OffsetQuery = Annotated[int, Query(ge=0)]


@router.get(
    "/me",
    response_model=ProgressOverview,
    responses=_UNAUTHORIZED,
    summary="Resumen de progreso: XP, nivel, misiones, logros y rendimiento",
)
def get_progress_overview(auth: CurrentAuth, db: DbDep) -> ProgressOverview:
    data = views.overview(db, auth.user.id)
    return ProgressOverview(
        xp_total=data.xp_total,
        level=LevelInfoOut(**asdict(data.level)),
        missions_completed=data.missions_completed,
        missions_total=data.missions_total,
        missions_pending=data.missions_pending,
        achievements_earned=data.achievements_earned,
        achievements_total=data.achievements_total,
        active_attempt_id=data.active_attempt_id,
        performance=PerformanceSummaryOut(**asdict(data.performance)),
    )


@router.get(
    "/me/history",
    response_model=AttemptHistoryResponse,
    responses=_UNAUTHORIZED,
    summary="Intentos de misión, del más reciente al más antiguo",
)
def get_progress_history(
    auth: CurrentAuth,
    db: DbDep,
    limit: LimitQuery = 20,
    offset: OffsetQuery = 0,
) -> AttemptHistoryResponse:
    total, rows = views.history(db, auth.user.id, limit=limit, offset=offset)
    return AttemptHistoryResponse(
        total=total,
        items=[
            AttemptHistoryItem(**asdict(row.metrics), mission_title=row.mission_title)
            for row in rows
        ],
    )


@router.get(
    "/me/achievements",
    response_model=AchievementsResponse,
    responses=_UNAUTHORIZED,
    summary="Catálogo de logros con el estado del estudiante",
)
def get_progress_achievements(auth: CurrentAuth, db: DbDep) -> AchievementsResponse:
    return AchievementsResponse(
        items=[
            AchievementItem(
                id=item.id,
                title=item.title,
                description=item.description,
                earned=item.earned,
                earned_at=item.earned_at,
            )
            for item in achievements.list_for_user(db, auth.user.id)
        ]
    )


@router.get(
    "/me/xp",
    response_model=XpResponse,
    responses=_UNAUTHORIZED,
    summary="Libro de experiencia: movimientos de XP, del más reciente al más antiguo",
)
def get_progress_xp(
    auth: CurrentAuth,
    db: DbDep,
    limit: LimitQuery = 20,
    offset: OffsetQuery = 0,
) -> XpResponse:
    xp_total, total, rows = views.xp_entries(db, auth.user.id, limit=limit, offset=offset)
    return XpResponse(
        xp_total=xp_total,
        total=total,
        items=[XpItem(**asdict(row)) for row in rows],
    )


@router.get(
    "/me/performance",
    response_model=PerformanceResponse,
    responses=_UNAUTHORIZED,
    summary="Rendimiento básico y características del modelo adaptativo (sin ejecutarlo)",
)
def get_progress_performance(auth: CurrentAuth, db: DbDep) -> PerformanceResponse:
    summary, report = views.performance_view(db, auth.user.id)
    return PerformanceResponse(
        summary=PerformanceSummaryOut(**asdict(summary)),
        adaptive_features=FeatureReportOut(**report.to_dict()),
    )


def _breakdown_out(breakdown: adaptive_bonus.BonusBreakdown) -> AdaptiveBonusOut:
    ranking = breakdown.ranking
    return AdaptiveBonusOut(
        status=breakdown.status,  # type: ignore[arg-type]
        bonus_xp=breakdown.bonus_xp,
        predicted_attempts=breakdown.predicted_attempts,
        source=breakdown.source,
        difficulty_pct=breakdown.difficulty_pct,
        catch_up_pct=breakdown.catch_up_pct,
        performance_pct=breakdown.performance_pct,
        total_pct=breakdown.total_pct,
        ranking_position=ranking.position if ranking else None,
        ranking_total=ranking.total if ranking else None,
        model_version=breakdown.model_version,
        policy_version=adaptive_bonus.POLICY_VERSION,
    )


@router.get(
    "/me/adaptive",
    response_model=AdaptiveOverviewResponse,
    responses=_UNAUTHORIZED,
    summary="Gamificación adaptativa: posición, bonificación estimada e historial (Fase 7)",
)
def get_progress_adaptive(
    auth: CurrentAuth,
    db: DbDep,
    registry: Annotated[AIModelRegistry, Depends(get_ai_registry)],
) -> AdaptiveOverviewResponse:
    user_id = auth.user.id
    predictor = registry.adaptive.predictor if registry.adaptive.available else None
    ranking = snapshot_for(db, user_id)
    next_id = views.next_mission_id(db, user_id)
    next_ref = None
    preview = None
    if next_id is not None:
        mission = db.get(Mission, next_id)
        if mission is not None:
            next_ref = NextMissionRefOut(
                id=mission.id,
                title=mission.title,
                difficulty=mission.difficulty,
                xp_reward=mission.xp_reward,
            )
            completed = db.scalar(
                views.select_completed_for(user_id, next_id)
            )
            if not completed:
                breakdown = adaptive_bonus.preview(
                    db, user_id, next_id, ranking=ranking, predictor=predictor, before=utc_now()
                )
                preview = _breakdown_out(breakdown) if breakdown is not None else None
    rows = adaptive_bonus.history(db, user_id)
    history = []
    for row, title in rows:
        out = adaptive_bonus_out(db, row.attempt_id)
        if out is not None:
            history.append(
                AdaptiveHistoryItem(
                    mission_id=row.mission_id,
                    mission_title=title,
                    base_xp=row.base_xp,
                    bonus=out,
                    created_at=row.created_at,
                )
            )
    return AdaptiveOverviewResponse(
        model_available=predictor is not None,
        model_version=registry.adaptive.version,
        policy_version=adaptive_bonus.POLICY_VERSION,
        ranking=(
            RankingSnapshotOut(position=ranking.position, total=ranking.total, standing=ranking.standing)
            if ranking
            else None
        ),
        next_mission=next_ref,
        preview=preview,
        total_bonus_xp=sum(row.bonus_xp for row, _ in rows),
        history=history,
    )


@router.get(
    "/me/analytics",
    response_model=AnalyticsResponse,
    responses=_UNAUTHORIZED,
    summary="Series y agregados para el dashboard del estudiante (Fase 8)",
)
def get_progress_analytics(auth: CurrentAuth, db: DbDep) -> AnalyticsResponse:
    data = analytics.build(db, auth.user.id)
    return AnalyticsResponse(
        xp_timeline=[XpTimelinePoint(**asdict(point)) for point in data.timeline],
        missions=[MissionAnalyticsItem(**asdict(item)) for item in data.missions],
        status_counts=StatusCountsOut(**data.status_counts),
        commands=CommandBreakdownOut(**data.commands),
        xp_by_reason=data.xp_by_reason,
    )
