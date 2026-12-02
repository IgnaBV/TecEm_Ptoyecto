"""Inicializacion del esquema de base de datos (migraciones Alembic) y del catalogo de misiones."""

from app.core.config import get_settings
from app.database.migrations import assert_at_head, ensure_schema
from app.database.session import SessionLocal, engine
from app.services.missions.sync import sync_catalog


def init_db() -> None:
    """Migra la base al arrancar (DB_AUTO_MIGRATE=true) o solo verifica que esta en head.

    Despues sincroniza el catalogo de misiones y logros (idempotente, Fase 6 §2).
    """
    if get_settings().DB_AUTO_MIGRATE:
        ensure_schema(engine)
    else:
        assert_at_head(engine)
    with SessionLocal() as db:
        sync_catalog(db)
