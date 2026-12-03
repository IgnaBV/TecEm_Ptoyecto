"""Migracion 0007_classes_challenges (docs/CONTRACT_PHASE8_X.md §8)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import inspect
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from app.database import migrations
from app.database.session import _build_engine

HEAD = "0007_classes_challenges"
PREVIOUS = "0006_assistance_levels"
NEW_TABLES = {
    "teacher_requests", "classes", "class_memberships", "challenges",
    "challenge_versions", "challenge_attempts", "class_point_transactions",
}
NOW = "2026-12-01 10:00:00"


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


def _user(connection, user_id: int, role: str = "STUDENT") -> None:
    connection.exec_driver_sql(
        "INSERT INTO users (id, username, email, display_name, password_hash, role, status, "
        "created_at, updated_at) VALUES (?, ?, ?, 'U', 'h', ?, 'ACTIVE', ?, ?)",
        (user_id, f"u{user_id}", f"u{user_id}@example.com", role, NOW, NOW),
    )


def _tables(engine: Engine) -> set[str]:
    return set(inspect(engine).get_table_names())


def test_upgrade_creates_the_tables_and_widens_roles_and_kinds(tmp_path: Path, make_engine) -> None:
    engine = make_engine(tmp_path / "up.db")
    command.upgrade(migrations.alembic_config(engine), PREVIOUS)
    with engine.begin() as connection:
        _user(connection, 1)
        with pytest.raises(IntegrityError):
            with connection.begin_nested():
                _user(connection, 2, "TEACHER")

    migrations.ensure_schema(engine)
    assert migrations.current_revision(engine) == HEAD == migrations.head_revision()
    assert NEW_TABLES <= _tables(engine)
    with engine.begin() as connection:
        _user(connection, 3, "TEACHER")
        _user(connection, 4, "ADMIN")
        connection.exec_driver_sql(
            "INSERT INTO lab_sessions (id, token_hash, cwd_node_id, history_seq, created_at, last_activity_at, user_id, kind) "
            "VALUES ('env', 'x', NULL, 0, ?, ?, 1, 'challenge')",
            (NOW, NOW),
        )
        assert connection.exec_driver_sql("SELECT COUNT(*) FROM users").scalar_one() == 3


def test_downgrade_refuses_with_classes_and_leaves_everything_in_place(tmp_path: Path, make_engine) -> None:
    engine = make_engine(tmp_path / "refuse.db")
    migrations.ensure_schema(engine)
    with engine.begin() as connection:
        _user(connection, 1, "TEACHER")
        connection.exec_driver_sql(
            "INSERT INTO classes (id, teacher_id, name, description, invite_code, invite_enabled, "
            "adaptive_enabled, status, created_at, updated_at) "
            "VALUES ('c1', 1, 'Clase', '', 'ABCDEFGH', 1, 0, 'active', ?, ?)",
            (NOW, NOW),
        )
    with pytest.raises(RuntimeError, match="0007_classes_challenges"):
        migrations.downgrade_schema(engine, PREVIOUS)
    assert migrations.current_revision(engine) == HEAD
    assert NEW_TABLES <= _tables(engine)


def test_empty_downgrade_and_back(tmp_path: Path, make_engine) -> None:
    engine = make_engine(tmp_path / "round.db")
    migrations.ensure_schema(engine)
    with engine.begin() as connection:
        _user(connection, 1)
    migrations.downgrade_schema(engine, PREVIOUS)
    assert migrations.current_revision(engine) == PREVIOUS
    assert not (NEW_TABLES & _tables(engine))
    migrations.ensure_schema(engine)
    assert migrations.current_revision(engine) == HEAD
