"""Motor SQLAlchemy, fabrica de sesiones y utilidades de conexion."""

from collections.abc import Generator
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import URL, Engine, make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import BACKEND_DIR, get_settings


class Base(DeclarativeBase):
    """Base declarativa para los modelos ORM."""


def resolve_database_url(raw_url: str) -> URL:
    """Resuelve rutas SQLite relativas respecto a backend/ y crea su directorio."""
    url = make_url(raw_url)
    if url.get_backend_name() != "sqlite":
        return url
    database = url.database
    if not database or database == ":memory:" or database.startswith("file:"):
        return url
    db_path = Path(database)
    if not db_path.is_absolute():
        db_path = (BACKEND_DIR / db_path).resolve()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return url.set(database=str(db_path))


def _build_engine(raw_url: str) -> Engine:
    url = resolve_database_url(raw_url)
    connect_args: dict[str, object] = {}
    is_sqlite = url.get_backend_name() == "sqlite"
    if is_sqlite:
        connect_args["check_same_thread"] = False
    new_engine = create_engine(url, connect_args=connect_args, pool_pre_ping=True)
    if is_sqlite:
        event.listen(new_engine, "connect", _enable_sqlite_foreign_keys)
    return new_engine


def _enable_sqlite_foreign_keys(dbapi_connection: Any, _connection_record: Any) -> None:
    """Fase 4: SQLite no aplica las claves foraneas salvo que se active por conexion.

    El laboratorio depende de ``ON DELETE CASCADE`` (sesion -> nodos/historial y
    directorio -> hijos), asi que se ejecuta ``PRAGMA foreign_keys=ON`` en cada
    conexion nueva del pool.
    """
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


engine: Engine = _build_engine(get_settings().DATABASE_URL)
SessionLocal: sessionmaker[Session] = sessionmaker(
    bind=engine, autoflush=False, expire_on_commit=False
)


def get_db() -> Generator[Session, None, None]:
    """Dependencia FastAPI que entrega una sesion y la cierra al terminar."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_database_engine_name() -> str:
    """Nombre del dialecto de base de datos (p. ej. 'sqlite')."""
    return engine.dialect.name


def check_database_connection() -> bool:
    """Ejecuta SELECT 1; devuelve True si la base de datos responde."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        return False
