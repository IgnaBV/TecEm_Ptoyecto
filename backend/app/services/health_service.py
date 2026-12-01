"""Logica del chequeo de salud."""

from datetime import UTC, datetime

from app.core.config import Settings
from app.database import session as db_session
from app.schemas.health import DatabaseHealth, HealthResponse


def get_health(settings: Settings) -> HealthResponse:
    """Construye el estado de salud de la API y de la base de datos."""
    db_ok = db_session.check_database_connection()
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        app=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.ENVIRONMENT,
        database=DatabaseHealth(
            status="ok" if db_ok else "error",
            engine=db_session.get_database_engine_name(),
        ),
        timestamp=datetime.now(UTC).replace(microsecond=0),
    )
