"""Endpoints de progreso (Fase 6, docs/CONTRACT_PHASE6.md §10.2).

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
from app.services.progress import achievements, views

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
