"""Estado de los modelos (GET /api/v1/ai/status)."""

from app.schemas.ai import AIModelsStatus, AIModelStatus, AIStatusResponse
from app.services.ai.registry import AIModelRegistry, ModelState


def _to_schema(state: ModelState) -> AIModelStatus:
    return AIModelStatus(
        available=state.available,
        status=state.status,
        version=state.version,
        algorithm=state.algorithm,
        trained_at=state.trained_at,
        error=state.error,
    )


def get_ai_status(registry: AIModelRegistry) -> AIStatusResponse:
    return AIStatusResponse(
        models=AIModelsStatus(
            educational=_to_schema(registry.educational),
            adaptive=_to_schema(registry.adaptive),
        )
    )
