"""Ranking competitivo (Fase 7, docs/CONTRACT_PHASE7.md §2).

GET /ranking exige sesion (401 sin ella) y es solo lectura. No expone correos ni ids.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps_auth import CurrentAuth
from app.database.session import get_db
from app.schemas.ranking import RankingEntryOut, RankingMeOut, RankingResponse
from app.services.lab.limits import utc_now
from app.services.ranking.leaderboard import RankingEntry, build_leaderboard

router = APIRouter(prefix="/ranking", tags=["ranking"])

DbDep = Annotated[Session, Depends(get_db)]


def _entry_out(entry: RankingEntry, me_id: int) -> RankingEntryOut:
    return RankingEntryOut(
        position=entry.position,
        username=entry.username,
        display_name=entry.display_name,
        xp_total=entry.xp_total,
        level=entry.level,
        level_title=entry.level_title,
        missions_completed=entry.missions_completed,
        achievements=entry.achievements,
        is_me=entry.user_id == me_id,
    )


@router.get(
    "",
    response_model=RankingResponse,
    responses={401: {"description": "Sin sesión iniciada"}},
    summary="Clasificación de estudiantes por XP y misiones completadas",
)
def get_ranking(
    auth: CurrentAuth,
    db: DbDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> RankingResponse:
    board = build_leaderboard(db)
    me_id = auth.user.id
    me = board.for_user(me_id)
    me_out: RankingMeOut | None = None
    if me is not None:
        ahead = [entry for entry in board.entries if entry.position < me.position]
        gap = (min(entry.xp_total for entry in ahead) - me.xp_total) if ahead else None
        # Si el de delante tiene la misma XP (desempata por misiones), basta 1 XP para pasarle.
        me_out = RankingMeOut(
            **_entry_out(me, me_id).model_dump(),
            standing=me.standing,
            xp_to_next_position=None if gap is None else max(1, gap),
        )
    page = board.entries[offset : offset + limit]
    return RankingResponse(
        total=board.total,
        items=[_entry_out(entry, me_id) for entry in page],
        me=me_out,
        generated_at=utc_now(),
    )
