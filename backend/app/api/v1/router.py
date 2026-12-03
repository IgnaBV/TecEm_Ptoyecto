"""Router agregador de la API v1."""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    ai,
    auth,
    classroom,
    health,
    lab,
    lab_personal,
    missions,
    progress,
    ranking,
    tutor,
    users,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(ai.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(lab.router)
api_router.include_router(lab_personal.router)
api_router.include_router(tutor.router)
api_router.include_router(missions.router)
api_router.include_router(progress.router)
api_router.include_router(ranking.router)
api_router.include_router(classroom.router)
