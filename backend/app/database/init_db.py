"""Inicializacion del esquema de base de datos."""

import app.models  # noqa: F401  (registra los modelos en Base.metadata)
from app.database.session import Base, engine


def init_db() -> None:
    """Crea las tablas registradas (aun sin modelos de dominio en Fase 1)."""
    Base.metadata.create_all(bind=engine)
