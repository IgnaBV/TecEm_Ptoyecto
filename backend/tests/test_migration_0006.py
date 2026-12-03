"""Migracion 0006_assistance_levels (docs/CONTRACT_PHASE6_1.md §2).

Todas las pruebas usan bases SQLite temporales. Nunca se abre backend/data/*.db.
"""

from collections.abc import Callable, Iterator
from datetime import datetime, timezone
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import Engine, inspect
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError

from app.database import migrations
from app.database.session import _build_engine

NOW = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
PREVIOUS = "0005_mission_assistance"
HEAD = "0007_classes_challenges"
NEW_INDEXES = {"uq_help_contextual_level", "uq_help_solution"}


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


def _seed(connection: Connection) -> None:
    """Usuario, mision, intento y ayudas previas a 0006 (la 0005 ya admite los tipos del tutor)."""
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
        "started_at, last_activity_at, objectives_total) VALUES ('a1', 1, 'm1', 'active', 1, 0, ?, ?, 2)",
        (NOW, NOW),
    )
    connection.exec_driver_sql(
        "INSERT INTO mission_help_events (attempt_id, kind, hint_level, created_at) "
        "VALUES ('a1', 'hint', 1, ?)",
        (NOW,),
    )
    connection.exec_driver_sql(
        "INSERT INTO mission_help_events (attempt_id, kind, hint_level, created_at) "
        "VALUES ('a1', 'tutor_message', NULL, ?)",
        (NOW,),
    )


def _at_previous(make_engine: Callable[[Path], Engine], path: Path) -> Engine:
    engine = make_engine(path)
    command.upgrade(migrations.alembic_config(engine), PREVIOUS)
    with engine.begin() as connection:
        _seed(connection)
    return engine


def _event_rows(engine: Engine) -> list[tuple]:
    with engine.connect() as connection:
        rows = connection.exec_driver_sql(
            "SELECT attempt_id, kind, hint_level, created_at FROM mission_help_events ORDER BY id"
        ).fetchall()
    return [tuple(row) for row in rows]


def _columns(engine: Engine) -> set[str]:
    return {column["name"] for column in inspect(engine).get_columns("mission_help_events")}


def _index_names(engine: Engine) -> set[str]:
    return {index["name"] for index in inspect(engine).get_indexes("mission_help_events")}


def _insert_contextual(connection: Connection, objective: str, level: int, kind: str = "tutor_contextual") -> None:
    connection.exec_driver_sql(
        "INSERT INTO mission_help_events (attempt_id, kind, hint_level, objective_key, assist_level, "
        "created_at) VALUES ('a1', ?, NULL, ?, ?, ?)",
        (kind, objective, level, NOW),
    )


def test_upgrade_keeps_every_row_and_leaves_the_new_columns_empty(tmp_path: Path, make_engine) -> None:
    engine = _at_previous(make_engine, tmp_path / "up.db")
    before = _event_rows(engine)

    migrations.ensure_schema(engine)

    assert migrations.current_revision(engine) == HEAD == migrations.head_revision()
    assert _event_rows(engine) == before
    assert {"objective_key", "assist_level"} <= _columns(engine)
    with engine.connect() as connection:
        nulls = connection.exec_driver_sql(
            "SELECT COUNT(*) FROM mission_help_events WHERE objective_key IS NULL AND assist_level IS NULL"
        ).scalar_one()
    assert nulls == len(before)


def test_one_level_per_objective_and_one_solution_per_attempt(tmp_path: Path, make_engine) -> None:
    engine = _at_previous(make_engine, tmp_path / "unique.db")
    migrations.ensure_schema(engine)
    assert NEW_INDEXES <= _index_names(engine)

    with engine.begin() as connection:
        _insert_contextual(connection, "o1", 1)
        _insert_contextual(connection, "o1", 2)  # otro nivel del mismo objetivo: valido
        _insert_contextual(connection, "o2", 1)  # otro objetivo: valido
        with pytest.raises(IntegrityError):
            with connection.begin_nested():
                _insert_contextual(connection, "o1", 1)  # mismo nivel y objetivo
        connection.exec_driver_sql(
            "INSERT INTO mission_help_events (attempt_id, kind, hint_level, created_at) "
            "VALUES ('a1', 'tutor_solution', NULL, ?)",
            (NOW,),
        )
        with pytest.raises(IntegrityError):
            with connection.begin_nested():
                connection.exec_driver_sql(
                    "INSERT INTO mission_help_events (attempt_id, kind, hint_level, created_at) "
                    "VALUES ('a1', 'tutor_solution', NULL, ?)",
                    (NOW,),
                )

    contextual = [row for row in _event_rows(engine) if row[1] == "tutor_contextual"]
    assert len(contextual) == 3
    assert sum(1 for row in _event_rows(engine) if row[1] == "tutor_solution") == 1


def test_the_unique_indexes_only_apply_to_their_kind(tmp_path: Path, make_engine) -> None:
    engine = _at_previous(make_engine, tmp_path / "scope.db")
    migrations.ensure_schema(engine)

    with engine.begin() as connection:
        # Repetir objetivo y nivel con otro tipo de evento no choca con el indice parcial.
        _insert_contextual(connection, "o1", 1, kind="tutor_message")
        _insert_contextual(connection, "o1", 1, kind="tutor_message")
        # Las pistas sin objetivo siguen siendo validas (su unicidad es hint_level).
        connection.exec_driver_sql(
            "INSERT INTO mission_help_events (attempt_id, kind, hint_level, created_at) "
            "VALUES ('a1', 'hint', 2, ?)",
            (NOW,),
        )
    assert sum(1 for row in _event_rows(engine) if row[1] == "tutor_message") == 3


def test_assist_level_is_checked_between_one_and_three(tmp_path: Path, make_engine) -> None:
    engine = _at_previous(make_engine, tmp_path / "check.db")
    migrations.ensure_schema(engine)
    with engine.begin() as connection:
        for level in (1, 3):
            _insert_contextual(connection, f"ok{level}", level)
        for level in (0, 4):
            with pytest.raises(IntegrityError):
                with connection.begin_nested():
                    _insert_contextual(connection, f"bad{level}", level)
        connection.exec_driver_sql(
            "INSERT INTO mission_help_events (attempt_id, kind, hint_level, created_at) "
            "VALUES ('a1', 'hint', 3, ?)",
            (NOW,),
        )


def test_downgrade_removes_columns_and_indexes_and_keeps_rows(tmp_path: Path, make_engine) -> None:
    engine = _at_previous(make_engine, tmp_path / "down.db")
    migrations.ensure_schema(engine)
    before = _event_rows(engine)

    migrations.downgrade_schema(engine, PREVIOUS)

    assert migrations.current_revision(engine) == PREVIOUS
    assert _event_rows(engine) == before
    assert not ({"objective_key", "assist_level"} & _columns(engine))
    assert not (NEW_INDEXES & _index_names(engine))
    with engine.begin() as connection:
        with pytest.raises(IntegrityError):
            with connection.begin_nested():
                connection.exec_driver_sql(
                    "INSERT INTO mission_help_events (attempt_id, kind, hint_level, created_at) "
                    "VALUES ('a1', 'tutor_mensaje_inventado', NULL, ?)",
                    (NOW,),
                )

    migrations.ensure_schema(engine)  # vuelve a head sin perder nada
    assert migrations.current_revision(engine) == HEAD
    assert _event_rows(engine) == before
    assert NEW_INDEXES <= _index_names(engine)


def test_downgrade_refuses_with_progression_data_and_leaves_the_schema_intact(
    tmp_path: Path, make_engine
) -> None:
    engine = _at_previous(make_engine, tmp_path / "refuse.db")
    migrations.ensure_schema(engine)
    with engine.begin() as connection:
        _insert_contextual(connection, "o1", 2)
    before = _event_rows(engine)

    with pytest.raises(RuntimeError, match="0006_assistance_levels"):
        migrations.downgrade_schema(engine, PREVIOUS)

    assert migrations.current_revision(engine) == HEAD
    assert {"objective_key", "assist_level"} <= _columns(engine)
    assert NEW_INDEXES <= _index_names(engine)
    assert _event_rows(engine) == before
    with engine.connect() as connection:
        objective = connection.exec_driver_sql(
            "SELECT objective_key FROM mission_help_events WHERE kind = 'tutor_contextual'"
        ).scalar_one()
    assert objective == "o1"


def test_chained_downgrade_to_0004_is_atomic_when_tutor_help_exists(tmp_path: Path, make_engine) -> None:
    engine = _at_previous(make_engine, tmp_path / "chain.db")
    migrations.ensure_schema(engine)
    with engine.begin() as connection:
        _insert_contextual(connection, "o1", 1)

    with pytest.raises(RuntimeError):
        migrations.downgrade_schema(engine, "0004_ranking_adaptive")

    # Antes de tocar nada, 0006 se niega: la base sigue en head con sus columnas.
    assert migrations.current_revision(engine) == HEAD
    assert {"objective_key", "assist_level"} <= _columns(engine)
