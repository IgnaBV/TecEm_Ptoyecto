"""Entornos de mision (kind='mission') en el laboratorio (docs/CONTRACT_PHASE6.md §1).

Un entorno de mision es una fila de lab_sessions con dueno: solo lo ve su dueno por cookie,
no se vincula, no se ejecuta ni se reinicia desde el laboratorio libre, y no cuenta como
laboratorio personal.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.config import get_settings
from app.database import session as db_session
from app.main import create_app
from app.models.lab import LabNode, LabSession
from app.services.auth.rate_limit import reset_rate_limits
from app.services.lab import session_service
from app.services.lab.limits import LabLimits
from app.services.lab.vfs import VirtualFileSystem
from tests.lab_support import execute, new_session

API = "/api/v1"
LAB = f"{API}/lab"
PASSWORD = "frase de paso segura 2026"


@pytest.fixture(autouse=True)
def _fresh_rate_limits() -> Iterator[None]:
    reset_rate_limits()
    yield
    reset_rate_limits()


@pytest.fixture
def other() -> Iterator[TestClient]:
    """Segundo cliente (cookies propias) para otro usuario."""
    with TestClient(create_app()) as second:
        yield second


def register(client: TestClient) -> dict[str, Any]:
    tag = uuid.uuid4().hex[:10]
    response = client.post(
        f"{API}/auth/register",
        json={
            "display_name": "Alumno de misiones",
            "username": f"mision{tag}",
            "email": f"mision{tag}@example.com",
            "password": PASSWORD,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def csrf(auth: dict[str, Any]) -> dict[str, str]:
    return {"X-CSRF-Token": auth["csrf_token"]}


def error_code(response: Any) -> str:
    return response.json()["detail"]["code"]


def _mission_env(user_id: int) -> str:
    """Crea un entorno de mision con el servicio (sin intento de mision asociado)."""
    limits = LabLimits.from_settings(get_settings())
    with db_session.SessionLocal() as db:
        lab_session = session_service.create_environment(
            db, limits, user_id=user_id, kind="mission"
        )
        db.commit()
        return lab_session.id


def _kind(session_id: str) -> str | None:
    with db_session.SessionLocal() as db:
        row = db.get(LabSession, session_id)
        return None if row is None else row.kind


def _node_names(session_id: str) -> set[str]:
    with db_session.SessionLocal() as db:
        return set(db.scalars(select(LabNode.name).where(LabNode.session_id == session_id)).all())


# ---------------------------------------------------------------------------
# Servicio
# ---------------------------------------------------------------------------
def test_create_environment_sets_kind_and_home_cwd_without_committing(client: TestClient) -> None:
    user_id = register(client)["user"]["id"]
    limits = LabLimits.from_settings(get_settings())
    with db_session.SessionLocal() as db:
        lab_session = session_service.create_environment(
            db, limits, user_id=user_id, kind="mission"
        )
        session_id = lab_session.id
        assert lab_session.kind == "mission"
        assert lab_session.user_id == user_id
        assert lab_session.cwd_node_id is not None
        db.rollback()  # sin commit no queda nada: la decision es del llamador

    assert _kind(session_id) is None


def test_create_environment_accepts_a_custom_builder(client: TestClient) -> None:
    user_id = register(client)["user"]["id"]
    limits = LabLimits.from_settings(get_settings())

    def builder(db, session_id, lab_limits):  # type: ignore[no-untyped-def]
        vfs = session_service.build_initial_filesystem(db, session_id, lab_limits)
        vfs.create_file(vfs.home, "extra.txt", "hola")
        return vfs

    with db_session.SessionLocal() as db:
        lab_session = session_service.create_environment(
            db, limits, user_id=user_id, kind="mission", builder=builder
        )
        session_id = lab_session.id
        db.commit()

    assert "extra.txt" in _node_names(session_id)
    assert {"home", "estudiante", "readme.txt"} <= _node_names(session_id)


def test_reset_session_accepts_a_builder(client: TestClient) -> None:
    user_id = register(client)["user"]["id"]
    limits = LabLimits.from_settings(get_settings())
    session_id = _mission_env(user_id)
    with db_session.SessionLocal() as db:
        lab_session = db.get(LabSession, session_id)
        assert lab_session is not None
        vfs = VirtualFileSystem.load(db, session_id, limits)
        vfs.create_file(vfs.home, "antiguo.txt", "se borra")
        db.commit()
    assert "antiguo.txt" in _node_names(session_id)

    def builder(db, sid, lab_limits):  # type: ignore[no-untyped-def]
        vfs = session_service.build_initial_filesystem(db, sid, lab_limits)
        vfs.create_directory(vfs.home, "reiniciado")
        return vfs

    with db_session.SessionLocal() as db:
        refreshed = session_service.reset_session(db, session_id, limits, builder=builder)
        assert refreshed.cwd_node_id is not None
    names = _node_names(session_id)
    assert "reiniciado" in names and "antiguo.txt" not in names


# ---------------------------------------------------------------------------
# Lecturas del dueno y aislamiento
# ---------------------------------------------------------------------------
def test_owner_reads_a_mission_environment_and_it_reports_mission(client: TestClient) -> None:
    auth = register(client)
    env_id = _mission_env(auth["user"]["id"])

    state = client.get(f"{LAB}/sessions/{env_id}")
    assert state.status_code == 200, state.text
    body = state.json()
    assert body["environment"] == "mission" and body["personal"] is False
    assert body["node_count"] == 6 and body["history_count"] == 0

    filesystem = client.get(f"{LAB}/sessions/{env_id}/filesystem")
    assert filesystem.status_code == 200
    history = client.get(f"{LAB}/sessions/{env_id}/history")
    assert history.status_code == 200 and history.json()["total"] == 0


def test_mission_environment_is_404_for_other_users(client: TestClient, other: TestClient) -> None:
    owner = register(client)
    env_id = _mission_env(owner["user"]["id"])
    intruder = register(other)

    for suffix in ("", "/filesystem", "/history"):
        response = other.get(f"{LAB}/sessions/{env_id}{suffix}")
        assert response.status_code == 404, suffix
        assert error_code(response) == "lab_session_not_found"

    denied = other.post(
        f"{LAB}/sessions/{env_id}/execute", json={"command": "pwd"}, headers=csrf(intruder)
    )
    assert denied.status_code == 404


def test_mission_environment_needs_the_owner_cookie_and_ignores_lab_tokens(
    client: TestClient,
) -> None:
    auth = register(client)
    env_id = _mission_env(auth["user"]["id"])
    _, guest_headers = new_session(client)

    # Un cliente sin cookie: 401, tenga o no un X-Lab-Token.
    with TestClient(create_app()) as anonymous:
        missing = anonymous.get(f"{LAB}/sessions/{env_id}")
        assert missing.status_code == 401 and error_code(missing) == "not_authenticated"
        with_token = anonymous.get(f"{LAB}/sessions/{env_id}", headers=guest_headers)
        assert with_token.status_code == 401 and error_code(with_token) == "not_authenticated"

    # El dueno con cookie: el X-Lab-Token se ignora y el entorno sigue accesible.
    assert client.get(f"{LAB}/sessions/{env_id}", headers=guest_headers).status_code == 200


def test_claim_of_a_mission_environment_is_404(client: TestClient) -> None:
    auth = register(client)
    env_id = _mission_env(auth["user"]["id"])
    guest_id, guest_headers = new_session(client)

    response = client.post(
        f"{LAB}/sessions/{env_id}/claim", headers={**csrf(auth), **guest_headers}
    )
    assert response.status_code == 404 and error_code(response) == "lab_session_not_found"
    assert _kind(env_id) == "mission"
    guest = client.get(f"{LAB}/sessions/{guest_id}", headers=guest_headers).json()
    assert guest["environment"] == "guest" and guest["personal"] is False


# ---------------------------------------------------------------------------
# Bloqueo del laboratorio libre
# ---------------------------------------------------------------------------
def test_execute_and_reset_on_a_mission_environment_are_409(client: TestClient) -> None:
    auth = register(client)
    env_id = _mission_env(auth["user"]["id"])
    before = _node_names(env_id)

    executed = client.post(
        f"{LAB}/sessions/{env_id}/execute", json={"command": "mkdir proyectos"}, headers=csrf(auth)
    )
    assert executed.status_code == 409, executed.text
    assert executed.json()["detail"] == {
        "code": "mission_environment",
        "message": "Este entorno pertenece a una misión: usa los controles de la misión.",
    }

    reset = client.post(f"{LAB}/sessions/{env_id}/reset", json={"confirm": True}, headers=csrf(auth))
    assert reset.status_code == 409 and error_code(reset) == "mission_environment"

    assert _node_names(env_id) == before
    assert client.get(f"{LAB}/sessions/{env_id}/history").json()["total"] == 0


def test_writes_on_a_mission_environment_still_require_csrf(client: TestClient) -> None:
    auth = register(client)
    env_id = _mission_env(auth["user"]["id"])

    response = client.post(f"{LAB}/sessions/{env_id}/execute", json={"command": "pwd"})
    assert response.status_code == 403 and error_code(response) == "csrf_failed"

    reset = client.post(f"{LAB}/sessions/{env_id}/reset", json={"confirm": True})
    assert reset.status_code == 403 and error_code(reset) == "csrf_failed"


# ---------------------------------------------------------------------------
# Convivencia con el laboratorio personal
# ---------------------------------------------------------------------------
def test_lab_me_ignores_mission_environments_and_both_coexist(client: TestClient) -> None:
    auth = register(client)
    env_id = _mission_env(auth["user"]["id"])

    missing = client.get(f"{LAB}/me")
    assert missing.status_code == 404 and error_code(missing) == "personal_lab_not_found"

    created = client.post(f"{LAB}/me", headers=csrf(auth))
    assert created.status_code == 201, created.text
    personal = created.json()
    assert personal["personal"] is True and personal["environment"] == "personal"
    assert personal["session_id"] != env_id

    assert client.get(f"{LAB}/me").json()["session_id"] == personal["session_id"]

    mission_state = client.get(f"{LAB}/sessions/{env_id}").json()
    assert mission_state["environment"] == "mission" and mission_state["personal"] is False


def test_a_mission_environment_does_not_block_claiming_a_guest_lab(client: TestClient) -> None:
    auth = register(client)
    _mission_env(auth["user"]["id"])
    guest_id, guest_headers = new_session(client)
    execute(client, guest_id, guest_headers, "mkdir proyectos")

    claimed = client.post(f"{LAB}/sessions/{guest_id}/claim", headers={**csrf(auth), **guest_headers})
    assert claimed.status_code == 200, claimed.text
    body = claimed.json()
    assert body["environment"] == "personal" and body["personal"] is True


def test_guest_and_personal_environments_are_reported(client: TestClient) -> None:
    guest_id, guest_headers = new_session(client)
    guest = client.get(f"{LAB}/sessions/{guest_id}", headers=guest_headers).json()
    assert guest["environment"] == "guest" and guest["personal"] is False

    auth = register(client)
    created = client.post(f"{LAB}/me", headers=csrf(auth)).json()
    assert created["environment"] == "personal" and created["personal"] is True


def test_mission_environment_is_never_purged_even_when_inactive(client: TestClient) -> None:
    auth = register(client)
    env_id = _mission_env(auth["user"]["id"])
    limits = LabLimits.from_settings(get_settings())
    with db_session.SessionLocal() as db:
        row = db.get(LabSession, env_id)
        assert row is not None
        row.last_activity_at = row.created_at.replace(year=2000)
        db.commit()
        session_service.purge_expired_sessions(db, limits)
        db.commit()
        survivors = db.scalar(
            select(func.count()).select_from(LabSession).where(LabSession.id == env_id)
        )
    assert survivors == 1
