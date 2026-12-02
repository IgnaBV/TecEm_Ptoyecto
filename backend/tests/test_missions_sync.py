"""Sincronizacion del catalogo con las tablas missions y achievements (docs/CONTRACT_PHASE6.md §2).

Cada prueba usa su propia base SQLite temporal, migrada con ensure_schema.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.database import migrations
from app.database.session import _build_engine
from app.models.mission import Mission
from app.models.progress import Achievement
from app.services.missions.catalog import MISSIONS
from app.services.missions.sync import SyncResult, sync_catalog
from app.services.progress.achievements_catalog import ACHIEVEMENTS


@pytest.fixture
def db_factory(tmp_path: Path) -> Iterator[Callable[[], Session]]:
    engine: Engine = _build_engine(f"sqlite:///{(tmp_path / 'sync.db').as_posix()}")
    migrations.ensure_schema(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    yield factory
    engine.dispose()


def _counts(db: Session) -> tuple[int, int]:
    missions = db.scalar(select(func.count()).select_from(Mission)) or 0
    achievements = db.scalar(select(func.count()).select_from(Achievement)) or 0
    return missions, achievements


def test_first_sync_inserts_every_mission_and_achievement(db_factory) -> None:  # type: ignore[no-untyped-def]
    with db_factory() as db:
        result = sync_catalog(db)
        assert isinstance(result, SyncResult)
        assert result.inserted == len(MISSIONS) + len(ACHIEVEMENTS)
        assert result.updated == 0 and result.retired == 0
        assert _counts(db) == (12, 6)


def test_second_sync_changes_nothing(db_factory) -> None:  # type: ignore[no-untyped-def]
    with db_factory() as db:
        sync_catalog(db)
        first = db.get(Mission, "m01-primera-terminal")
        assert first is not None
        stamp = first.updated_at

    with db_factory() as db:
        result = sync_catalog(db)
        assert result == SyncResult(inserted=0, updated=0, retired=0)
        assert _counts(db) == (12, 6)
        again = db.get(Mission, "m01-primera-terminal")
        assert again is not None and again.updated_at == stamp


def test_changed_title_is_updated_from_code(db_factory) -> None:  # type: ignore[no-untyped-def]
    with db_factory() as db:
        sync_catalog(db)
        mission = db.get(Mission, "m02-explorador")
        assert mission is not None
        mission.title = "Título antiguo"
        db.commit()

    with db_factory() as db:
        result = sync_catalog(db)
        assert result.updated == 1 and result.inserted == 0 and result.retired == 0
        mission = db.get(Mission, "m02-explorador")
        assert mission is not None and mission.title == "Explorador de archivos"
        assert mission.catalog_version == 1


def test_mission_removed_from_code_is_retired_and_never_deleted(db_factory) -> None:  # type: ignore[no-untyped-def]
    with db_factory() as db:
        sync_catalog(db)
        db.add(
            Mission(
                id="m99-retirada",
                chapter=1,
                position=99,
                title="Misión retirada",
                summary="Ya no está en el código.",
                difficulty=1,
                xp_reward=10,
                available=True,
                catalog_version=1,
                updated_at=db.get(Mission, "m01-primera-terminal").updated_at,
            )
        )
        db.commit()

    with db_factory() as db:
        result = sync_catalog(db)
        assert result.retired == 1
        retired = db.get(Mission, "m99-retirada")
        assert retired is not None and retired.available is False
        assert _counts(db)[0] == 13  # la fila retirada se conserva

    with db_factory() as db:
        assert sync_catalog(db).retired == 0


def test_achievement_removed_from_code_is_marked_unavailable(db_factory) -> None:  # type: ignore[no-untyped-def]
    with db_factory() as db:
        sync_catalog(db)
        db.add(
            Achievement(
                id="logro-retirado",
                title="Retirado",
                description="Ya no existe.",
                position=99,
                available=True,
                updated_at=db.get(Mission, "m01-primera-terminal").updated_at,
            )
        )
        db.commit()

    with db_factory() as db:
        result = sync_catalog(db)
        assert result.retired == 1
        achievement = db.get(Achievement, "logro-retirado")
        assert achievement is not None and achievement.available is False


def test_init_db_runs_the_sync_on_startup(client) -> None:  # type: ignore[no-untyped-def]
    """La app de pruebas (TestClient con lifespan) deja el catalogo sincronizado."""
    from app.database import session as db_session

    with db_session.SessionLocal() as db:
        missions, achievements = _counts(db)
        assert missions >= 12 and achievements >= 6
        assert db.get(Mission, "m12-desafio-final") is not None
