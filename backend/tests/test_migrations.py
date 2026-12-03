"""Pruebas de migraciones (docs/CONTRACT_PHASE5_1.md §3).

Todas trabajan sobre copias temporales. La base de desarrollo backend/data/rootquest.db
solo se copia (nunca se abre ni se modifica) y la prueba se omite si no existe.
"""

import hashlib
import shutil
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import IntegrityError

from app.core.config import BACKEND_DIR
from app.database import migrations
from app.database.migrations import SchemaMismatchError
from app.database.session import _build_engine

REAL_DATABASE = BACKEND_DIR / "data" / "rootquest.db"
NOW = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

# Columnas de la linea base (las que existen en 0001_baseline; no incluye las de 0002).
SNAPSHOT_COLUMNS = {
    "lab_sessions": (
        "id, token_hash, cwd_node_id, user_id, created_at, last_activity_at, history_seq"
    ),
    "lab_nodes": (
        "id, session_id, parent_id, name, node_type, content, size, created_at, modified_at"
    ),
    "lab_command_executions": (
        "id, session_id, seq, raw_input, command, args, cwd_before, cwd_after, stdout, "
        "stderr, exit_code, status, filesystem_changed, duration_ms, created_at"
    ),
}


@pytest.fixture
def make_engine() -> Iterator[Callable[[Path], Engine]]:
    """Crea motores SQLite (con claves foraneas activas) y los cierra al terminar."""
    created: list[Engine] = []

    def _make(path: Path) -> Engine:
        engine = _build_engine(f"sqlite:///{path.as_posix()}")
        created.append(engine)
        return engine

    yield _make
    for engine in created:
        engine.dispose()


def _snapshot(engine: Engine) -> dict[str, tuple[int, list[tuple]]]:
    """Numero de filas y contenido ordenado de las tablas del laboratorio."""
    result: dict[str, tuple[int, list[tuple]]] = {}
    with engine.connect() as connection:
        for table, columns in SNAPSHOT_COLUMNS.items():
            rows = [tuple(row) for row in connection.exec_driver_sql(f"SELECT {columns} FROM {table}")]
            result[table] = (len(rows), sorted(rows, key=repr))
    return result


def _assert_foreign_keys_clean(engine: Engine) -> None:
    with engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall() == []


def _insert_session(connection: Connection, session_id: str, user_id: int | None = None) -> None:
    connection.exec_driver_sql(
        "INSERT INTO lab_sessions (id, token_hash, cwd_node_id, user_id, created_at, "
        "last_activity_at, history_seq) VALUES (?, ?, NULL, ?, ?, ?, 0)",
        (session_id, "f" * 64, user_id, NOW, NOW),
    )


def _insert_lab_data(connection: Connection) -> None:
    """Un laboratorio anonimo con raiz, un directorio, un archivo y una ejecucion."""
    _insert_session(connection, "sess-1")
    rows = [
        ("node-root", "sess-1", None, "/", "directory", None, 0),
        ("node-docs", "sess-1", "node-root", "documentos", "directory", None, 0),
        ("node-notes", "sess-1", "node-docs", "notas.txt", "file", "hola mundo", 10),
    ]
    for node_id, session_id, parent_id, name, node_type, content, size in rows:
        connection.exec_driver_sql(
            "INSERT INTO lab_nodes (id, session_id, parent_id, name, node_type, content, size, "
            "created_at, modified_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (node_id, session_id, parent_id, name, node_type, content, size, NOW, NOW),
        )
    connection.exec_driver_sql(
        "UPDATE lab_sessions SET cwd_node_id = 'node-docs' WHERE id = 'sess-1'"
    )
    connection.exec_driver_sql(
        "INSERT INTO lab_command_executions (id, session_id, seq, raw_input, command, args, "
        "cwd_before, cwd_after, stdout, stderr, exit_code, status, filesystem_changed, "
        "duration_ms, created_at) VALUES ('exec-1', 'sess-1', 1, 'ls', 'ls', '[]', '/', "
        "'/', 'documentos\n', '', 0, 'success', 0, 1.5, ?)",
        (NOW,),
    )


def _make_legacy(make_engine: Callable[[Path], Engine], path: Path) -> Engine:
    """Base como la dejaba create_all en la Fase 4: la linea base, sin alembic_version."""
    engine = make_engine(path)
    command.upgrade(migrations.alembic_config(engine), migrations.BASELINE_REVISION)
    with engine.begin() as connection:
        connection.exec_driver_sql("DROP TABLE alembic_version")
        _insert_lab_data(connection)
    return engine


def _backups(path: Path) -> list[Path]:
    backup_dir = path.parent / "backups"
    return sorted(backup_dir.glob("*.db")) if backup_dir.exists() else []


def test_empty_database_is_migrated_to_head(tmp_path: Path, make_engine) -> None:
    engine = make_engine(tmp_path / "empty.db")

    migrations.ensure_schema(engine)

    assert migrations.current_revision(engine) == migrations.head_revision()
    tables = set(migrations._user_tables(engine))
    assert {"users", "auth_sessions", "lab_sessions", "lab_nodes"} <= tables
    assert _backups(tmp_path / "empty.db") == []  # base vacia: nada que copiar
    _assert_foreign_keys_clean(engine)


def test_legacy_database_with_data_keeps_every_row(tmp_path: Path, make_engine) -> None:
    db_path = tmp_path / "legacy.db"
    engine = _make_legacy(make_engine, db_path)
    before = _snapshot(engine)
    assert before["lab_sessions"][0] == 1 and before["lab_nodes"][0] == 3

    migrations.ensure_schema(engine)

    assert _snapshot(engine) == before
    assert migrations.current_revision(engine) == migrations.head_revision()
    _assert_foreign_keys_clean(engine)
    # La copia previa tiene exactamente los datos originales.
    backups = _backups(db_path)
    assert len(backups) == 1 and "pre-0001_baseline" in backups[0].name
    backup_engine = make_engine(backups[0])
    assert _snapshot(backup_engine) == before


def test_real_database_copy_is_migrated_without_loss(tmp_path: Path, make_engine) -> None:
    if not REAL_DATABASE.exists():
        pytest.skip("backend/data/rootquest.db no existe en este equipo")
    original_digest = hashlib.sha256(REAL_DATABASE.read_bytes()).hexdigest()
    copy_path = tmp_path / "rootquest.db"
    shutil.copyfile(REAL_DATABASE, copy_path)
    engine = make_engine(copy_path)
    before = _snapshot(engine)

    migrations.ensure_schema(engine)

    assert _snapshot(engine) == before
    assert migrations.current_revision(engine) == migrations.head_revision()
    _assert_foreign_keys_clean(engine)
    assert hashlib.sha256(REAL_DATABASE.read_bytes()).hexdigest() == original_digest


def test_mismatched_legacy_database_is_refused_untouched(tmp_path: Path, make_engine) -> None:
    db_path = tmp_path / "drifted.db"
    engine = _make_legacy(make_engine, db_path)
    with engine.begin() as connection:
        connection.exec_driver_sql("DROP INDEX ix_lab_nodes_session_parent")
    before = _snapshot(engine)

    with pytest.raises(SchemaMismatchError) as error:
        migrations.ensure_schema(engine)

    assert any(d.startswith("lab_nodes.indices") for d in error.value.differences)
    with engine.connect() as connection:
        tables = {row[0] for row in connection.exec_driver_sql(
            "SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert "alembic_version" not in tables
    assert "users" not in tables
    assert _backups(db_path) == []
    assert _snapshot(engine) == before


def test_unknown_tables_without_version_are_refused(tmp_path: Path, make_engine) -> None:
    engine = _make_legacy(make_engine, tmp_path / "foreign.db")
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE ajena (id INTEGER PRIMARY KEY)")

    with pytest.raises(SchemaMismatchError):
        migrations.ensure_schema(engine)

    with engine.connect() as connection:
        tables = {row[0] for row in connection.exec_driver_sql(
            "SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert "ajena" in tables and "alembic_version" not in tables


def test_verify_baseline_accepts_the_legacy_structure(tmp_path: Path, make_engine) -> None:
    engine = _make_legacy(make_engine, tmp_path / "ok.db")

    migrations.verify_baseline(engine)  # no lanza


def test_downgrade_to_baseline_and_back_to_head(tmp_path: Path, make_engine) -> None:
    engine = make_engine(tmp_path / "round.db")
    migrations.ensure_schema(engine)
    with engine.begin() as connection:
        _insert_lab_data(connection)
    before = _snapshot(engine)

    migrations.downgrade_schema(engine, migrations.BASELINE_REVISION)

    assert migrations.current_revision(engine) == migrations.BASELINE_REVISION
    assert "users" not in migrations._user_tables(engine)
    assert _snapshot(engine) == before
    migrations.verify_baseline(engine)  # vuelve exactamente a la linea base

    migrations.ensure_schema(engine)

    assert migrations.current_revision(engine) == migrations.head_revision()
    assert "users" in migrations._user_tables(engine)
    assert _snapshot(engine) == before
    _assert_foreign_keys_clean(engine)


def test_deleting_a_user_keeps_the_lab_and_nulls_its_owner(tmp_path: Path, make_engine) -> None:
    engine = make_engine(tmp_path / "owner.db")
    migrations.ensure_schema(engine)
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "INSERT INTO users (id, username, email, display_name, password_hash, role, status, "
            "created_at, updated_at) VALUES (1, 'ana', 'ana@example.com', 'Ana', 'x', "
            "'STUDENT', 'ACTIVE', ?, ?)",
            (NOW, NOW),
        )
        _insert_session(connection, "owned", user_id=1)
        connection.exec_driver_sql(
            "INSERT INTO lab_nodes (id, session_id, parent_id, name, node_type, content, size, "
            "created_at, modified_at) VALUES ('owned-root', 'owned', NULL, '/', 'directory', "
            "NULL, 0, ?, ?)",
            (NOW, NOW),
        )
    nodes_before = _snapshot(engine)["lab_nodes"]

    with engine.begin() as connection:
        connection.exec_driver_sql("DELETE FROM users WHERE id = 1")

    with engine.connect() as connection:
        owner = connection.exec_driver_sql(
            "SELECT user_id FROM lab_sessions WHERE id = 'owned'").scalar_one()
    assert owner is None
    assert _snapshot(engine)["lab_nodes"] == nodes_before


def test_only_one_active_personal_lab_per_user(tmp_path: Path, make_engine) -> None:
    engine = make_engine(tmp_path / "unique.db")
    migrations.ensure_schema(engine)
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "INSERT INTO users (id, username, email, display_name, password_hash, role, status, "
            "created_at, updated_at) VALUES (1, 'ana', 'ana@example.com', 'Ana', 'x', "
            "'STUDENT', 'ACTIVE', ?, ?)",
            (NOW, NOW),
        )
        _insert_session(connection, "first", user_id=1)
        # Los anonimos no cuentan para el indice parcial.
        _insert_session(connection, "anon-a")
        _insert_session(connection, "anon-b")

    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            _insert_session(connection, "second", user_id=1)

    # Un laboratorio archivado no ocupa la plaza activa.
    with engine.begin() as connection:
        connection.execute(text("UPDATE lab_sessions SET archived_at = :now WHERE id = 'first'"),
                           {"now": NOW})
        _insert_session(connection, "second", user_id=1)
    _assert_foreign_keys_clean(engine)


def test_auto_migrate_disabled_requires_head(tmp_path: Path, make_engine) -> None:
    engine = _make_legacy(make_engine, tmp_path / "strict.db")

    with pytest.raises(SchemaMismatchError):
        migrations.assert_at_head(engine)

    migrations.ensure_schema(engine)
    migrations.assert_at_head(engine)  # ya esta en head


def test_in_memory_database_has_no_backup() -> None:
    engine = create_engine("sqlite://")
    try:
        assert migrations.backup_database(engine, "x") is None
    finally:
        engine.dispose()


# ---------------------------------------------------------------------------
# Fase 6: migracion 0003_missions (docs/CONTRACT_PHASE6.md §1 y §2.6)
# ---------------------------------------------------------------------------
PHASE6_TABLES = {
    "adaptive_rewards",
    "missions",
    "mission_attempts",
    "mission_help_events",
    "xp_transactions",
    "achievements",
    "user_achievements",
    "lab_sessions",
}


def _insert_user(connection: Connection, user_id: int = 1) -> None:
    connection.exec_driver_sql(
        "INSERT INTO users (id, username, email, display_name, password_hash, role, status, "
        "created_at, updated_at) VALUES (?, ?, ?, 'Ana', 'x', 'STUDENT', 'ACTIVE', ?, ?)",
        (user_id, f"ana{user_id}", f"ana{user_id}@example.com", NOW, NOW),
    )


def _insert_env(connection: Connection, env_id: str, kind: str, user_id: int) -> None:
    connection.exec_driver_sql(
        "INSERT INTO lab_sessions (id, kind, token_hash, cwd_node_id, user_id, created_at, "
        "last_activity_at, history_seq) VALUES (?, ?, ?, NULL, ?, ?, ?, 0)",
        (env_id, kind, "f" * 64, user_id, NOW, NOW),
    )


def _lab_columns(engine: Engine) -> set[str]:
    with engine.connect() as connection:
        rows = connection.exec_driver_sql("PRAGMA table_info(lab_sessions)").fetchall()
    return {row[1] for row in rows}


def _kinds(engine: Engine) -> list[str]:
    with engine.connect() as connection:
        rows = connection.exec_driver_sql("SELECT kind FROM lab_sessions ORDER BY id").fetchall()
    return [row[0] for row in rows]


def test_upgrade_from_0002_keeps_lab_rows_and_marks_them_as_lab(tmp_path: Path, make_engine) -> None:
    db_path = tmp_path / "from0002.db"
    engine = make_engine(db_path)
    command.upgrade(migrations.alembic_config(engine), "0002_users_auth")
    with engine.begin() as connection:
        _insert_lab_data(connection)
    before = _snapshot(engine)
    assert "kind" not in _lab_columns(engine)

    migrations.ensure_schema(engine)

    assert _snapshot(engine) == before
    assert migrations.current_revision(engine) == migrations.head_revision() == "0007_classes_challenges"
    assert "kind" in _lab_columns(engine)
    assert _kinds(engine) == ["lab"]
    assert any("pre-0007_classes_challenges" in backup.name for backup in _backups(db_path))
    _assert_foreign_keys_clean(engine)


def test_kind_is_restricted_to_lab_or_mission(tmp_path: Path, make_engine) -> None:
    engine = make_engine(tmp_path / "kind.db")
    migrations.ensure_schema(engine)

    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "INSERT INTO lab_sessions (id, kind, token_hash, cwd_node_id, user_id, created_at, "
                "last_activity_at, history_seq) VALUES ('bad', 'otro', ?, NULL, NULL, ?, ?, 0)",
                ("f" * 64, NOW, NOW),
            )


def test_mission_environments_do_not_take_the_personal_lab_slot(tmp_path: Path, make_engine) -> None:
    engine = make_engine(tmp_path / "slot.db")
    migrations.ensure_schema(engine)
    with engine.begin() as connection:
        _insert_user(connection)
        _insert_env(connection, "env-1", "mission", 1)
        _insert_env(connection, "env-2", "mission", 1)
        # Un laboratorio personal activo sigue siendo posible junto a los entornos de mision.
        _insert_session(connection, "personal", user_id=1)

    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            _insert_session(connection, "second-personal", user_id=1)


def test_downgrade_to_0002_refuses_when_mission_environments_exist(tmp_path: Path, make_engine) -> None:
    engine = make_engine(tmp_path / "refuse.db")
    migrations.ensure_schema(engine)
    with engine.begin() as connection:
        _insert_user(connection)
        _insert_env(connection, "env-1", "mission", 1)

    with pytest.raises(RuntimeError, match="entorno"):
        migrations.downgrade_schema(engine, "0002_users_auth")

    # La bajada encadenada es una sola transaccion (alembic/env.py): cuando 0003 se niega se
    # deshacen tambien los pasos ya aplicados y la base sigue en head, sin perder nada.
    assert migrations.current_revision(engine) == migrations.head_revision()
    assert "kind" in _lab_columns(engine)
    assert "missions" in migrations._user_tables(engine)


def test_downgrade_to_0002_removes_phase6_tables_and_keeps_lab_rows(tmp_path: Path, make_engine) -> None:
    engine = make_engine(tmp_path / "down0002.db")
    migrations.ensure_schema(engine)
    with engine.begin() as connection:
        _insert_lab_data(connection)
    before = _snapshot(engine)

    migrations.downgrade_schema(engine, "0002_users_auth")

    assert migrations.current_revision(engine) == "0002_users_auth"
    assert not ({"missions", "mission_attempts", "mission_help_events", "xp_transactions",
                 "achievements", "user_achievements", "adaptive_rewards"}
                & migrations._user_tables(engine))
    assert "kind" not in _lab_columns(engine)
    assert _snapshot(engine) == before
    _assert_foreign_keys_clean(engine)

    migrations.ensure_schema(engine)  # vuelve a head sin perder nada
    assert migrations.current_revision(engine) == migrations.head_revision()
    assert _snapshot(engine) == before
    assert _kinds(engine) == ["lab"]


def test_orm_metadata_matches_the_migrated_schema_for_phase6(tmp_path: Path, make_engine) -> None:
    """El ORM y las migraciones crean las mismas tablas, columnas, claves, indices y restricciones."""
    import app.models  # noqa: F401  (registra todos los modelos en Base.metadata)
    from app.database.session import Base

    migrated = make_engine(tmp_path / "migrated.db")
    migrations.ensure_schema(migrated)
    orm = make_engine(tmp_path / "orm.db")
    Base.metadata.create_all(orm)

    assert _describe_phase6(migrated) == _describe_phase6(orm)


def _describe_phase6(engine: Engine) -> dict[str, dict[str, object]]:
    """Forma de cada tabla de la fase 6 (sin los nombres de las claves foraneas)."""
    from sqlalchemy import inspect

    described: dict[str, dict[str, object]] = {}
    with engine.connect() as connection:
        insp = inspect(connection)
        for table in sorted(PHASE6_TABLES):
            described[table] = {
                "columns": sorted(
                    (col["name"], str(col["type"]), bool(col["nullable"]))
                    for col in insp.get_columns(table)
                ),
                "pk": tuple(insp.get_pk_constraint(table)["constrained_columns"]),
                "unique": sorted(
                    (uq["name"] or "", tuple(uq["column_names"]))
                    for uq in insp.get_unique_constraints(table)
                ),
                "indexes": sorted(
                    (idx["name"] or "", tuple(idx["column_names"]), bool(idx["unique"]))
                    for idx in insp.get_indexes(table)
                ),
                "checks": sorted(
                    (ck["name"] or "", " ".join(ck["sqltext"].split()))
                    for ck in insp.get_check_constraints(table)
                ),
                "fks": sorted(
                    (
                        tuple(fk["constrained_columns"]),
                        fk["referred_table"],
                        tuple(fk["referred_columns"]),
                        (fk.get("options") or {}).get("ondelete") or "",
                    )
                    for fk in insp.get_foreign_keys(table)
                ),
            }
    return described



# ---------------------------------------------------------------------------
# Fase 7: migracion 0004_ranking_adaptive (docs/CONTRACT_PHASE7.md §3)
# ---------------------------------------------------------------------------
def _insert_mission_and_attempt(connection: Connection) -> None:
    connection.exec_driver_sql(
        "INSERT INTO missions (id, chapter, position, title, summary, difficulty, xp_reward, "
        "available, catalog_version, updated_at) VALUES ('m1', 1, 1, 'M', 'S', 1, 100, 1, 1, ?)",
        (NOW,),
    )
    connection.exec_driver_sql(
        "INSERT INTO mission_attempts (id, user_id, mission_id, status, attempt_number, is_replay, "
        "started_at, last_activity_at, objectives_total) VALUES ('a1', 1, 'm1', 'completed', 1, 0, ?, ?, 1)",
        (NOW, NOW),
    )


def _insert_xp(connection: Connection, reason: str, key: str) -> None:
    connection.exec_driver_sql(
        "INSERT INTO xp_transactions (user_id, mission_id, attempt_id, amount, reason, operation_key, "
        "created_at) VALUES (1, 'm1', 'a1', 10, ?, ?, ?)",
        (reason, key, NOW),
    )


def test_upgrade_from_0003_keeps_xp_and_allows_adaptive_bonus(tmp_path: Path, make_engine) -> None:
    engine = make_engine(tmp_path / "from0003.db")
    command.upgrade(migrations.alembic_config(engine), "0003_missions")
    with engine.begin() as connection:
        _insert_user(connection)
        _insert_mission_and_attempt(connection)
        _insert_xp(connection, "mission_completion", "mission_completion:1:m1")
        with pytest.raises(IntegrityError):
            with connection.begin_nested():
                _insert_xp(connection, "adaptive_bonus", "adaptive_bonus:1:m1")

    migrations.ensure_schema(engine)

    assert migrations.current_revision(engine) == migrations.head_revision() == "0007_classes_challenges"
    with engine.begin() as connection:
        _insert_xp(connection, "adaptive_bonus", "adaptive_bonus:1:m1")
        rows = connection.exec_driver_sql(
            "SELECT reason, amount FROM xp_transactions ORDER BY id"
        ).fetchall()
        with pytest.raises(IntegrityError):
            with connection.begin_nested():
                _insert_xp(connection, "otro_motivo", "x:1:m1")
    assert [tuple(row) for row in rows] == [("mission_completion", 10), ("adaptive_bonus", 10)]
    assert "adaptive_rewards" in migrations._user_tables(engine)
    _assert_foreign_keys_clean(engine)


def test_downgrade_to_0003_refuses_when_bonuses_exist(tmp_path: Path, make_engine) -> None:
    engine = make_engine(tmp_path / "refuse0004.db")
    migrations.ensure_schema(engine)
    with engine.begin() as connection:
        _insert_user(connection)
        _insert_mission_and_attempt(connection)
        _insert_xp(connection, "adaptive_bonus", "adaptive_bonus:1:m1")

    with pytest.raises(RuntimeError, match="bonificacion"):
        migrations.downgrade_schema(engine, "0003_missions")
    # Atomica: los pasos 0007..0005 aplicados antes de la negativa se deshacen.
    assert migrations.current_revision(engine) == migrations.head_revision()


def test_downgrade_to_0003_without_bonuses_and_back(tmp_path: Path, make_engine) -> None:
    engine = make_engine(tmp_path / "down0003.db")
    migrations.ensure_schema(engine)
    with engine.begin() as connection:
        _insert_user(connection)
        _insert_mission_and_attempt(connection)
        _insert_xp(connection, "mission_completion", "mission_completion:1:m1")

    migrations.downgrade_schema(engine, "0003_missions")
    assert migrations.current_revision(engine) == "0003_missions"
    assert "adaptive_rewards" not in migrations._user_tables(engine)

    migrations.ensure_schema(engine)
    assert migrations.current_revision(engine) == migrations.head_revision()
    with engine.connect() as connection:
        count = connection.exec_driver_sql("SELECT COUNT(*) FROM xp_transactions").scalar_one()
    assert count == 1
