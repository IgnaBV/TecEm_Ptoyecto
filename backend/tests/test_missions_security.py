"""Seguridad de las misiones (docs/CONTRACT_PHASE6.md §12): propiedad, CSRF, bloqueos y aislamiento.

Un intento o entorno ajeno devuelve 404 (no 403). Ninguna peticion del cliente puede
desbloquear una mision, cambiar el XP ni tocar el laboratorio personal.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import create_app
from app.services.auth.rate_limit import reset_rate_limits
from app.services.missions.rate_limit import get_start_rate_limiter
from tests.missions_support import (
    MISSIONS_API,
    csrf,
    error_code,
    execute,
    register,
    start,
    validate,
)

API = "/api/v1"
LAB = f"{API}/lab"


@pytest.fixture(autouse=True)
def _fresh_limits() -> Iterator[None]:
    reset_rate_limits()
    get_start_rate_limiter().reset()
    yield
    reset_rate_limits()
    get_start_rate_limiter().reset()


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture
def other() -> Iterator[TestClient]:
    with TestClient(create_app()) as second:
        yield second


def _attempt(client: TestClient, auth: dict[str, Any], mission_id: str = "m01-primera-terminal") -> dict[str, Any]:
    response = start(client, auth, mission_id)
    assert response.status_code == 201, response.text
    return response.json()


# ---------------------------------------------------------------------------
# Propiedad: lo ajeno es 404
# ---------------------------------------------------------------------------
def test_another_user_gets_404_on_every_attempt_operation(client: TestClient, other: TestClient) -> None:
    owner = register(client)
    intruder = register(other, "Intruso")
    attempt = _attempt(client, owner)
    attempt_id = attempt["attempt_id"]

    assert other.get(f"{MISSIONS_API}/attempts/{attempt_id}").status_code == 404
    assert execute(other, intruder, attempt_id, "pwd").status_code == 404
    assert validate(other, intruder, attempt_id).status_code == 404
    assert other.post(f"{MISSIONS_API}/attempts/{attempt_id}/hint", headers=csrf(intruder)).status_code == 404
    assert other.post(f"{MISSIONS_API}/attempts/{attempt_id}/restart", headers=csrf(intruder)).status_code == 404
    assert other.post(f"{MISSIONS_API}/attempts/{attempt_id}/abandon", headers=csrf(intruder)).status_code == 404
    for response in (
        other.get(f"{MISSIONS_API}/attempts/{attempt_id}"),
        execute(other, intruder, attempt_id, "pwd"),
    ):
        assert error_code(response) == "attempt_not_found"


def test_the_owner_attempt_is_untouched_by_intruders(client: TestClient, other: TestClient) -> None:
    owner = register(client)
    intruder = register(other, "Intruso")
    attempt = _attempt(client, owner)
    execute(other, intruder, attempt["attempt_id"], "pwd")
    other.post(f"{MISSIONS_API}/attempts/{attempt['attempt_id']}/abandon", headers=csrf(intruder))
    view = client.get(f"{MISSIONS_API}/attempts/{attempt['attempt_id']}").json()
    assert view["status"] == "active"
    assert view["stats"]["commands_total"] == 0


def test_active_attempt_is_private_to_its_owner(client: TestClient, other: TestClient) -> None:
    owner = register(client)
    register(other, "Otro")
    _attempt(client, owner)
    assert other.get(f"{MISSIONS_API}/active").json() == {"attempt": None}


def test_the_mission_environment_is_404_for_other_users(client: TestClient, other: TestClient) -> None:
    owner = register(client)
    register(other, "Otro")
    env_id = _attempt(client, owner)["environment_id"]
    assert other.get(f"{LAB}/sessions/{env_id}").status_code == 404
    assert other.get(f"{LAB}/sessions/{env_id}/filesystem").status_code == 404


# ---------------------------------------------------------------------------
# Autenticacion y CSRF
# ---------------------------------------------------------------------------
def test_mission_writes_need_a_session(client: TestClient) -> None:
    assert client.get(f"{MISSIONS_API}/active").status_code == 401
    assert client.post(f"{MISSIONS_API}/m01-primera-terminal/start").status_code == 401
    assert client.post(f"{MISSIONS_API}/attempts/x/execute", json={"command": "pwd"}).status_code == 401
    assert client.get(f"{MISSIONS_API}/attempts/x").status_code == 401


def test_every_write_requires_the_csrf_header(client: TestClient) -> None:
    auth = register(client)
    attempt = _attempt(client, auth)
    attempt_id = attempt["attempt_id"]
    writes = [
        client.post(f"{MISSIONS_API}/m02-explorador/start"),
        client.post(f"{MISSIONS_API}/attempts/{attempt_id}/execute", json={"command": "pwd"}),
        client.post(f"{MISSIONS_API}/attempts/{attempt_id}/validate"),
        client.post(f"{MISSIONS_API}/attempts/{attempt_id}/hint"),
        client.post(f"{MISSIONS_API}/attempts/{attempt_id}/restart"),
        client.post(f"{MISSIONS_API}/attempts/{attempt_id}/abandon"),
    ]
    for response in writes:
        assert response.status_code == 403, response.text
        assert error_code(response) == "csrf_failed"


def test_a_wrong_csrf_token_is_rejected(client: TestClient) -> None:
    auth = register(client)
    response = client.post(
        f"{MISSIONS_API}/m01-primera-terminal/start", headers={"X-CSRF-Token": "no-es-el-token"}
    )
    assert response.status_code == 403


def test_extra_fields_in_an_execute_body_are_rejected(client: TestClient) -> None:
    auth = register(client)
    attempt = _attempt(client, auth)
    for body in ({"command": "pwd", "xp": 2000}, {"command": "pwd", "status": "completed"}):
        response = client.post(
            f"{MISSIONS_API}/attempts/{attempt['attempt_id']}/execute", json=body, headers=csrf(auth)
        )
        assert response.status_code == 422, body


# ---------------------------------------------------------------------------
# Prerrequisitos y estado: no se puede saltar la cadena
# ---------------------------------------------------------------------------
def test_m02_cannot_start_without_m01_even_with_a_crafted_request(client: TestClient) -> None:
    auth = register(client)
    response = client.post(
        f"{MISSIONS_API}/m02-explorador/start",
        json={"unlocked": True, "status": "available"},
        headers=csrf(auth),
    )
    assert response.status_code == 403
    assert error_code(response) == "mission_locked"


def test_a_completed_attempt_cannot_be_executed_or_restarted(client: TestClient) -> None:
    auth = register(client)
    attempt = _attempt(client, auth)
    execute(client, auth, attempt["attempt_id"], "pwd")
    execute(client, auth, attempt["attempt_id"], "help")
    done = validate(client, auth, attempt["attempt_id"])
    assert done.json()["completed"] is True
    blocked = execute(client, auth, attempt["attempt_id"], "pwd")
    assert blocked.status_code == 409
    assert error_code(blocked) == "attempt_not_active"
    restart = client.post(f"{MISSIONS_API}/attempts/{attempt['attempt_id']}/restart", headers=csrf(auth))
    assert restart.status_code == 409


# ---------------------------------------------------------------------------
# Laboratorio libre y laboratorio personal
# ---------------------------------------------------------------------------
def test_free_lab_endpoints_refuse_a_mission_environment(client: TestClient) -> None:
    auth = register(client)
    env_id = _attempt(client, auth)["environment_id"]
    executed = client.post(
        f"{LAB}/sessions/{env_id}/execute", json={"command": "mkdir intruso"}, headers=csrf(auth)
    )
    assert executed.status_code == 409
    assert executed.json()["detail"]["code"] == "mission_environment"
    reset = client.post(f"{LAB}/sessions/{env_id}/reset", json={"confirm": True}, headers=csrf(auth))
    assert reset.status_code == 409
    assert error_code(reset) == "mission_environment"


def test_a_mission_environment_cannot_be_claimed(client: TestClient) -> None:
    auth = register(client)
    env_id = _attempt(client, auth)["environment_id"]
    response = client.post(f"{LAB}/sessions/{env_id}/claim", headers=csrf(auth))
    assert response.status_code == 404
    assert error_code(response) == "lab_session_not_found"


def test_the_mission_environment_never_sees_the_personal_lab(client: TestClient) -> None:
    auth = register(client)
    personal = client.post(f"{LAB}/me", headers=csrf(auth))
    assert personal.status_code == 201, personal.text
    personal_id = personal.json()["session_id"]
    made = client.post(
        f"{LAB}/sessions/{personal_id}/execute",
        json={"command": "mkdir zz_secreto_personal"},
        headers=csrf(auth),
    )
    assert made.status_code == 200 and made.json()["exit_code"] == 0

    env_id = _attempt(client, auth)["environment_id"]
    tree = client.get(f"{LAB}/sessions/{env_id}/filesystem").json()
    assert "zz_secreto_personal" not in tree["root"] and "zz_secreto_personal" not in str(tree)
    own = client.get(f"{LAB}/sessions/{personal_id}/filesystem").json()
    assert "zz_secreto_personal" in str(own)


def test_mission_environment_is_readable_by_its_owner(client: TestClient) -> None:
    auth = register(client)
    env_id = _attempt(client, auth)["environment_id"]
    state = client.get(f"{LAB}/sessions/{env_id}")
    assert state.status_code == 200
    assert state.json()["environment"] == "mission"
    assert state.json()["personal"] is False


# ---------------------------------------------------------------------------
# Limite de creacion de intentos
# ---------------------------------------------------------------------------
def test_starting_missions_is_rate_limited_per_user(client: TestClient) -> None:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: Settings(MISSION_START_RATE_LIMIT_PER_HOUR=2)
    with TestClient(app) as limited:
        auth = register(limited)
        for _ in range(2):
            created = start(limited, auth, "m01-primera-terminal")
            assert created.status_code == 201, created.text
            abandoned = limited.post(
                f"{MISSIONS_API}/attempts/{created.json()['attempt_id']}/abandon", headers=csrf(auth)
            )
            assert abandoned.status_code == 200
        blocked = start(limited, auth, "m01-primera-terminal")
        assert blocked.status_code == 429
        assert error_code(blocked) == "mission_rate_limited"
