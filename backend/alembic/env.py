"""Entorno de Alembic: usa la misma URL y los mismos ajustes SQLite que la aplicacion."""

from alembic import context
from sqlalchemy.engine import Engine

import app.models  # noqa: F401  (registra los modelos en Base.metadata)
from app.core.config import get_settings
from app.database.session import Base, _build_engine

config = context.config
target_metadata = Base.metadata


def _resolve_engine() -> Engine:
    # migrations.py puede pasar un motor concreto (pruebas y ensure_schema).
    engine = config.attributes.get("engine")
    if engine is None:
        engine = _build_engine(get_settings().DATABASE_URL)
    return engine


def run_migrations_online() -> None:
    engine = _resolve_engine()
    with engine.connect() as connection:
        is_sqlite = connection.dialect.name == "sqlite"
        if is_sqlite:
            # Las recreaciones de tabla (batch) no deben disparar ON DELETE CASCADE.
            # PRAGMA foreign_keys solo tiene efecto fuera de una transaccion.
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
        connection.commit()
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
            # SQLite si admite DDL transaccional; sin esto Alembic confirma tras cada revision.
            transactional_ddl=True if is_sqlite else None,
        )
        with context.begin_transaction():
            if is_sqlite:
                # pysqlite no abre transaccion hasta la primera sentencia DML: sin este BEGIN
                # el DDL se confirma solo y una bajada encadenada que falla a mitad (p. ej.
                # 0007 baja y 0006 se niega) dejaria la base en una revision intermedia.
                connection.exec_driver_sql("BEGIN")
            context.run_migrations()
        if is_sqlite:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            connection.commit()


run_migrations_online()
