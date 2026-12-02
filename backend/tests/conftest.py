"""Fixtures: usa una base SQLite temporal, nunca la de desarrollo."""

import os
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

_TMP_DIR = Path(tempfile.mkdtemp(prefix="rootquest-tests-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_TMP_DIR / 'test.db').as_posix()}"
os.environ["ENVIRONMENT"] = "test"
# Aislamiento de IA: por defecto los tests NO cargan los artefactos ni reportes
# reales (directorios vacios). Los tests de integracion real los apuntan explicitamente.
(_TMP_DIR / "ml_models").mkdir()
(_TMP_DIR / "ml_reports").mkdir()
os.environ["ML_MODELS_DIR"] = str(_TMP_DIR / "ml_models")
os.environ["ML_REPORTS_DIR"] = str(_TMP_DIR / "ml_reports")

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.database import session as db_session  # noqa: E402
from app.main import create_app  # noqa: E402

get_settings.cache_clear()


@pytest.fixture(scope="session")
def temp_database() -> Iterator[Path]:
    yield _TMP_DIR / "test.db"


@pytest.fixture(scope="session", autouse=True)
def _cleanup_temp_database() -> Iterator[None]:
    yield
    db_session.engine.dispose()
    shutil.rmtree(_TMP_DIR, ignore_errors=True)


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as test_client:
        yield test_client


# ---------------------------------------------------------------------------
# Laboratorio (Fase 4)
# ---------------------------------------------------------------------------
@pytest.fixture
def make_shell() -> Iterator[object]:
    """Fabrica de terminales del laboratorio sobre el motor (sin HTTP)."""
    from tests.lab_support import LabShell

    shells: list[LabShell] = []

    def factory(**limit_overrides: int) -> LabShell:
        shell = LabShell(**limit_overrides)
        shells.append(shell)
        return shell

    yield factory
    for shell in shells:
        shell.close()


@pytest.fixture
def shell(make_shell):  # type: ignore[no-untyped-def]
    return make_shell()
