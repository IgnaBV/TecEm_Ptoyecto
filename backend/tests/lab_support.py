"""Utilidades de los tests del laboratorio (Fase 4)."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from typing import Any

from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.database import session as db_session
from app.database.init_db import init_db
from app.main import create_app
from app.models.lab import LabNode, LabSession
from app.services.lab import engine, session_service
from app.services.lab.engine import ExecutionOutcome
from app.services.lab.limits import LabLimits
from app.services.lab.vfs import VirtualFileSystem

LAB = "/api/v1/lab"


class LabShell:
    """Sesion del laboratorio manejada directamente con el motor."""

    def __init__(self, **limit_overrides: int) -> None:
        init_db()
        self.limits = replace(LabLimits(), **limit_overrides)
        self.db = db_session.SessionLocal()
        lab_session, self.token = session_service.create_session(self.db, self.limits)
        self.session_id = lab_session.id

    def run(self, command: str) -> ExecutionOutcome:
        return engine.execute(self.db, self.session_id, command, self.limits)

    def out(self, command: str) -> str:
        result = self.run(command)
        assert result.exit_code == 0, (command, result.stderr)
        return result.stdout

    def ok(self, *commands: str) -> None:
        for command in commands:
            self.out(command)

    def vfs(self) -> VirtualFileSystem:
        self.db.expire_all()
        return VirtualFileSystem.load(self.db, self.session_id, self.limits)

    def session(self) -> LabSession:
        self.db.expire_all()
        lab_session = self.db.get(LabSession, self.session_id)
        assert lab_session is not None
        return lab_session

    def node(self, path: str) -> LabNode | None:
        vfs = self.vfs()
        return vfs.lookup(path, vfs.root)

    def cwd(self) -> str:
        vfs = self.vfs()
        return session_service.current_directory(vfs, self.session())

    def close(self) -> None:
        self.db.close()


@contextmanager
def lab_client(**settings_overrides: Any) -> Iterator[TestClient]:
    """TestClient con Settings LAB_* sobrescritos (via dependency_overrides)."""
    app = create_app()
    if settings_overrides:
        custom = Settings(**settings_overrides)
        app.dependency_overrides[get_settings] = lambda: custom
    with TestClient(app) as client:
        yield client


def new_session(client: TestClient) -> tuple[str, dict[str, str]]:
    response = client.post(f"{LAB}/sessions")
    assert response.status_code == 201, response.text
    body = response.json()
    return body["session_id"], {"X-Lab-Token": body["token"]}


def execute(client: TestClient, session_id: str, headers: dict[str, str], command: str) -> dict[str, Any]:
    response = client.post(
        f"{LAB}/sessions/{session_id}/execute", json={"command": command}, headers=headers
    )
    assert response.status_code == 200, response.text
    return response.json()
