"""Migracion 0005_mission_assistance (docs/CONTRACT_PHASE6_1.md §4 y §7).

Todas las pruebas usan bases SQLite temporales. Nunca se abre backend/data/*.db.
"""

from collections.abc import Callable, Iterator
from datetime import datetime, timezone
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import Engine
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError

from app.database import migrations
from app.database.session import _build_engine

NOW = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
PREVIOUS = "0004_ranking_adaptive"
HEAD = "0007_classes_challenges"


@pytest.fixture
def make_engine() -> Iterator[Callable[[Path], Engine]]:
    created: list[Engine] = []

    def _make(path: Path) -> Engine:
        engine = _build_engine(f"sqlite:///{path.as_posix()}")
        created.append(engine)
        return engine

    yield _make
    for engine in created:
        engine.dispose()


def _seed_help_data(connection: Connection) -> None:
    """Usuario, misión, intento y una pista (antes de 0005)."""
    connection.exec_driver_sql(
        "INSERT INTO users (id, username, email, display_name, password_hash, role, status, "
        "created_at, updated_at) VALUES (1, 'ana', 'ana@example.com', 'Ana', 'x', 'STUDENT', "
        "'ACTIVE', ?, ?)",
        (NOW, NOW),
    )
    connection.exec_driver_sql(
        "INSERT INTO missions (id, chapter, position, title, summary, difficulty, xp_reward, "
        "available, catalog_version, updated_at) VALUES ('m1', 1, 1, 'M', 'S', 1, 100, 1, 1, ?)",
        (NOW,),
    )
    connection.exec_driver_sql(
        "INSERT INTO mission_attempts (id, user_id, mission_id, status, attempt_number, is_replay, "
        "started_at, last_activity_at, objectives_total) VALUES ('a1', 1, 'm1', 'active', 1, 0, ?, ?, 1)",
        (NOW, NOW),
    )
    connection.exec_driver_sql(
        "INSERT INTO mission_help_events (attempt_id, kind, hint_level, created_at) "
        "VALUES ('a1', 'hint', 1, ?)",
        (NOW,),
    )


def _insert_event(connection: Connection, kind: str) -> None:
    connection.exec_driver_sql(
        "INSERT INTO mission_help_events (attempt_id, kind, hint_level, created_at) "
        "VALUES ('a1', ?, NULL, ?)",
        (kind, NOW),
    )


def _kinds(engine: Engine) -> list[str]:
    with engine.connect() as connection:
        rows = connection.exec_driver_sql(
            "SELECT kind FROM mission_help_events ORDER BY id"
        ).fetchall()
    return [row[0] for row in rows]


def _at_previous(make_engine: Callable[[Path], Engine], path: Path) -> Engine:
    engine = make_engine(path)
    command.upgrade(migrations.alembic_config(engine), PREVIOUS)
    with engine.begin() as connection:
        _seed_help_data(connection)
    return engine


def test_upgrade_accepts_the_tutor_kinds_and_keeps_existing_rows(tmp_path: Path, make_engine) -> None:
    engine = _at_previous(make_engine, tmp_path / "up.db")

    migrations.ensure_schema(engine)

    assert migrations.current_revision(engine) == HEAD == migrations.head_revision()
    with engine.begin() as connection:
        _insert_event(connection, "tutor_contextual")
        _insert_event(connection, "tutor_solution")
        with pytest.raises(IntegrityError):
            with connection.begin_nested():
                _insert_event(connection, "tutor_cualquiera")
    assert _kinds(engine) == ["hint", "tutor_contextual", "tutor_solution"]


def test_downgrade_refuses_when_tutor_help_events_exist(tmp_path: Path, make_engine) -> None:
    engine = _at_previous(make_engine, tmp_path / "refuse.db")
    migrations.ensure_schema(engine)
    with engine.begin() as connection:
        _insert_event(connection, "tutor_solution")

    with pytest.raises(RuntimeError, match="tutor"):
        migrations.downgrade_schema(engine, PREVIOUS)

    assert migrations.current_revision(engine) == HEAD
    assert _kinds(engine) == ["hint", "tutor_solution"]


def test_downgrade_without_tutor_events_restores_the_previous_check(tmp_path: Path, make_engine) -> None:
    engine = _at_previous(make_engine, tmp_path / "down.db")
    migrations.ensure_schema(engine)

    migrations.downgrade_schema(engine, PREVIOUS)

    assert migrations.current_revision(engine) == PREVIOUS
    with engine.begin() as connection:
        with pytest.raises(IntegrityError):
            with connection.begin_nested():
                _insert_event(connection, "tutor_contextual")
    assert _kinds(engine) == ["hint"]

    migrations.ensure_schema(engine)  # vuelve a head sin perder nada
    assert migrations.current_revision(engine) == HEAD
    assert _kinds(engine) == ["hint"]
