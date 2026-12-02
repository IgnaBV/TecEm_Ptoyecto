"""Migraciones de la base de datos con Alembic (docs/CONTRACT_PHASE5_1.md §3).

``ensure_schema`` sustituye a ``create_all``. Casos:
1. Base vacia: ``upgrade head``.
2. Base versionada (con ``alembic_version``): si hay revisiones pendientes, copia de
   seguridad y ``upgrade head``.
3. Base heredada (solo las tablas del laboratorio, sin ``alembic_version``): se verifica
   la estructura contra la linea base; si no coincide, ``SchemaMismatchError`` y no se
   toca nada. Si coincide: copia, ``stamp 0001_baseline`` y ``upgrade head``.
4. Cualquier otro caso: error claro y no se toca nada.

Nunca se borran datos. Las copias usan la API de copia de SQLite (``Connection.backup``).
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import Connection, Engine

from app.core.config import BACKEND_DIR
from app.database.session import engine as default_engine

BASELINE_REVISION = "0001_baseline"
LAB_TABLES = frozenset({"lab_sessions", "lab_nodes", "lab_command_executions"})
VERSION_TABLE = "alembic_version"


class SchemaMismatchError(RuntimeError):
    """La base no tiene la estructura esperada. Lleva la lista de diferencias."""

    def __init__(self, differences: list[str]) -> None:
        self.differences = differences
        super().__init__("; ".join(differences) if differences else "esquema no valido")


def alembic_config(engine: Engine) -> Config:
    """Configuracion de Alembic que trabaja sobre ``engine``."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    config.attributes["engine"] = engine
    return config


def head_revision() -> str:
    """Revision mas reciente de los ficheros de ``backend/alembic/versions``."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    head = ScriptDirectory.from_config(config).get_current_head()
    if head is None:
        raise RuntimeError("No hay revisiones de Alembic")
    return head


def current_revision(engine: Engine) -> str | None:
    with engine.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


def _user_tables(engine: Engine) -> set[str]:
    names = inspect(engine).get_table_names()
    return {name for name in names if not name.startswith("sqlite_")}


def detect_state(engine: Engine) -> str:
    """Devuelve 'empty', 'versioned' o 'legacy'; lanza SchemaMismatchError en otro caso."""
    tables = _user_tables(engine)
    if VERSION_TABLE in tables:
        return "versioned"
    if not tables:
        return "empty"
    if tables == LAB_TABLES:
        return "legacy"
    raise SchemaMismatchError(
        [f"tablas inesperadas sin {VERSION_TABLE}: {', '.join(sorted(tables))}"]
    )


def _describe(connection: Connection) -> dict[str, dict[str, Any]]:
    """Forma normalizada de las tablas del laboratorio, leida con el inspector."""
    insp = inspect(connection)
    described: dict[str, dict[str, Any]] = {}
    for table in sorted(LAB_TABLES):
        if not insp.has_table(table):
            described[table] = {"ausente": True}
            continue
        described[table] = {
            "columnas": [
                (col["name"], str(col["type"]), bool(col["nullable"]))
                for col in insp.get_columns(table)
            ],
            "pk": tuple(insp.get_pk_constraint(table)["constrained_columns"]),
            "fk": sorted(
                (
                    fk["name"] or "",
                    tuple(fk["constrained_columns"]),
                    fk["referred_table"],
                    tuple(fk["referred_columns"]),
                    (fk.get("options") or {}).get("ondelete") or "",
                )
                for fk in insp.get_foreign_keys(table)
            ),
            "unique": sorted(
                (uq["name"] or "", tuple(uq["column_names"]))
                for uq in insp.get_unique_constraints(table)
            ),
            "check": sorted(
                (ck["name"] or "", " ".join(ck["sqltext"].split()))
                for ck in insp.get_check_constraints(table)
            ),
            "indices": sorted(
                (idx["name"], tuple(idx["column_names"]), bool(idx["unique"]))
                for idx in insp.get_indexes(table)
            ),
        }
    return described


@lru_cache(maxsize=1)
def _expected_baseline() -> dict[str, dict[str, Any]]:
    """Estructura que crea exactamente la revision 0001_baseline, obtenida al aplicarla."""
    scratch = create_engine("sqlite://")
    try:
        command.upgrade(alembic_config(scratch), BASELINE_REVISION)
        with scratch.connect() as connection:
            return _describe(connection)
    finally:
        scratch.dispose()


def verify_baseline(engine: Engine) -> None:
    """Comprueba que las tablas del laboratorio coinciden con la linea base.

    Lanza SchemaMismatchError con todas las diferencias. No modifica nada.
    """
    with engine.connect() as connection:
        actual = _describe(connection)
    expected = _expected_baseline()
    differences: list[str] = []
    for table in sorted(LAB_TABLES):
        if actual[table] == expected[table]:
            continue
        if actual[table].get("ausente"):
            differences.append(f"{table}: la tabla no existe")
            continue
        for key, expected_value in expected[table].items():
            actual_value = actual[table].get(key)
            if actual_value != expected_value:
                differences.append(
                    f"{table}.{key}: esperado {expected_value!r}, encontrado {actual_value!r}"
                )
    if differences:
        raise SchemaMismatchError(differences)


def backup_database(engine: Engine, label: str) -> Path | None:
    """Copia coherente de la base SQLite en ``<carpeta de la base>/backups``.

    ``label`` es la revision a la que se va a migrar (nombre: ...-pre-<label>.db).
    Devuelve la ruta de la copia, o None si la base no es un fichero (':memory:').
    """
    url = engine.url
    if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:":
        return None
    if url.database.startswith("file:"):
        return None
    db_file = Path(url.database).resolve()
    if not db_file.is_file():
        return None
    backup_dir = db_file.parent / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = backup_dir / f"{db_file.stem}-{stamp}-pre-{label}.db"
    counter = 2
    while target.exists():
        target = backup_dir / f"{db_file.stem}-{stamp}-{counter}-pre-{label}.db"
        counter += 1
    source = sqlite3.connect(str(db_file))
    destination = sqlite3.connect(str(target))
    try:
        source.backup(destination)
    finally:
        destination.close()
        source.close()
    return target


def ensure_schema(engine: Engine | None = None) -> None:
    """Deja la base en la revision head, verificando antes cualquier base heredada."""
    engine = engine or default_engine
    config = alembic_config(engine)
    head = head_revision()
    state = detect_state(engine)

    if state == "empty":
        command.upgrade(config, "head")
    elif state == "versioned":
        if current_revision(engine) != head:
            backup_database(engine, head)
            command.upgrade(config, "head")
    else:  # legacy
        verify_baseline(engine)
        backup_database(engine, BASELINE_REVISION)
        command.stamp(config, BASELINE_REVISION)
        command.upgrade(config, "head")


def assert_at_head(engine: Engine | None = None) -> None:
    """Con DB_AUTO_MIGRATE=false: falla con un mensaje claro si la base no esta en head."""
    engine = engine or default_engine
    head = head_revision()
    current = current_revision(engine)
    if current != head:
        raise SchemaMismatchError(
            [
                f"la base esta en la revision {current!r}, se esperaba {head!r}. "
                "Ejecuta scripts/migrate.ps1 upgrade o activa DB_AUTO_MIGRATE"
            ]
        )


def downgrade_schema(engine: Engine, revision: str) -> None:
    """Baja el esquema hasta ``revision`` (uso de pruebas y del CLI)."""
    command.downgrade(alembic_config(engine), revision)
