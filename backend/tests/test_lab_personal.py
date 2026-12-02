"""Laboratorio personal: /lab/me, claim, aislamiento, CSRF y persistencia (docs/CONTRACT_PHASE5_1.md §6, §7, §9)."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.database import session as db_session
from app.main import create_app
from app.models.lab import LabNode, LabSession
from app.services.auth.rate_limit import reset_rate_limits
from app.services.lab.limits import utc_now
from tests.lab_support import execute, new_session

API = "/api/v1"
COOKIE = "rq_session"
PASSWORD = "frase de paso segura 2026"


@pytest.fixture(autouse=True)
def _fresh_rate_limits() -> Iterator[None]:
    reset_rate_limits()
    yield
    reset_rate_limits()


@pytest.fixture
def other() -> Iterator[TestClient]:
    """Segundo cliente (sin cookies compartidas con `client`), para otro usuario."""
    with TestClient(create_app()) as second:
        yield second


def register(client: TestClient) -> dict[str, Any]:
    tag = uuid.uuid4().hex[:10]
    response = client.post(
        f"{API}/auth/register",
        json={
            "display_name": "Alumno de pruebas",
            "username": f"alumno{tag}",
            "email": f"alumno{tag}@example.com",
            "password": PASSWORD,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def csrf(headers_source: dict[str, Any]) -> dict[str, str]:
    return {"X-CSRF-Token": headers_source["csrf_token"]}


def error_code(response: Any) -> str:
    return response.json()["detail"]["code"]


def _row(session_id: str) -> LabSession | None:
    with db_session.SessionLocal() as db:
        return db.get(LabSession, session_id)


def _node_count(session_id: str) -> int:
    with db_session.SessionLocal() as db:
        return db.scalar(
            select(func.count()).select_from(LabNode).where(LabNode.session_id == session_id)
        ) or 0


def _personal_lab(client: TestClient, auth: dict[str, Any]) -> str:
    response = client.post(f"{API}/lab/me", headers=csrf(auth))
    assert response.status_code == 201, response.text
    assert response.json()["personal"] is True
    return response.json()["session_id"]


# ---------------------------------------------------------------------------
# GET y POST /lab/me
# ---------------------------------------------------------------------------
def test_get_my_lab_requires_a_session_and_a_personal_lab(client: TestClient) -> None:
    anonymous = client.get(f"{API}/lab/me")
    assert anonymous.status_code == 401 and error_code(anonymous) == "not_authenticated"

    register(client)
    missing = client.get(f"{API}/lab/me")
    assert missing.status_code == 404 and error_code(missing) == "personal_lab_not_found"


def test_post_my_lab_requires_csrf_and_is_idempotent(client: TestClient) -> None:
    auth = register(client)
    no_csrf = client.post(f"{API}/lab/me")
    assert no_csrf.status_code == 403 and error_code(no_csrf) == "csrf_failed"

    created = client.post(f"{API}/lab/me", headers=csrf(auth))
    assert created.status_code == 201
    body = created.json()
    assert body["personal"] is True
    assert body["node_count"] == 6 and body["history_count"] == 0

    again = client.post(f"{API}/lab/me", headers=csrf(auth))
    assert again.status_code == 200
    assert again.json()["session_id"] == body["session_id"]

    current = client.get(f"{API}/lab/me")
    assert current.status_code == 200 and current.json()["session_id"] == body["session_id"]
    assert client.get(f"{API}/lab/sessions/{body['session_id']}").json()["personal"] is True


# ---------------------------------------------------------------------------
# Claim (§7.1)
# ---------------------------------------------------------------------------
def test_claim_links_the_guest_lab_and_invalidates_its_token(client: TestClient, other: TestClient) -> None:
    guest_id, guest_headers = new_session(client)
    execute(client, guest_id, guest_headers, "mkdir proyectos")
    auth = register(client)

    no_token = client.post(f"{API}/lab/sessions/{guest_id}/claim", headers=csrf(auth))
    assert no_token.status_code == 401 and error_code(no_token) == "lab_token_missing"

    wrong = client.post(
        f"{API}/lab/sessions/{guest_id}/claim",
        headers={**csrf(auth), "X-Lab-Token": "token-que-no-es"},
    )
    assert wrong.status_code == 403 and error_code(wrong) == "lab_token_invalid"

    no_csrf = client.post(f"{API}/lab/sessions/{guest_id}/claim", headers=guest_headers)
    assert no_csrf.status_code == 403 and error_code(no_csrf) == "csrf_failed"

    claimed = client.post(
        f"{API}/lab/sessions/{guest_id}/claim", headers={**csrf(auth), **guest_headers}
    )
    assert claimed.status_code == 200, claimed.text
    body = claimed.json()
    assert body["session_id"] == guest_id and body["personal"] is True
    assert body["node_count"] == 7 and body["history_count"] == 1
    assert client.get(f"{API}/lab/me").json()["session_id"] == guest_id

    # El token anonimo ya no da acceso: sin cookie -> 401, nunca acceso.
    old_token_only = other.get(f"{API}/lab/sessions/{guest_id}", headers=guest_headers)
    assert old_token_only.status_code == 401 and error_code(old_token_only) == "not_authenticated"
    # Con la cookie del dueno, X-Lab-Token se ignora y el laboratorio sigue accesible.
    assert client.get(f"{API}/lab/sessions/{guest_id}", headers=guest_headers).status_code == 200

    again = client.post(
        f"{API}/lab/sessions/{guest_id}/claim", headers={**csrf(auth), **guest_headers}
    )
    assert again.status_code == 409 and error_code(again) == "already_claimed"


def test_second_lab_conflicts_unless_replace_active_archives_the_first(client: TestClient) -> None:
    auth = register(client)
    first_id = _personal_lab(client, auth)

    guest_id, guest_headers = new_session(client)
    conflict = client.post(
        f"{API}/lab/sessions/{guest_id}/claim", headers={**csrf(auth), **guest_headers}
    )
    assert conflict.status_code == 409 and error_code(conflict) == "personal_lab_exists"
    # Nada se ha tocado: el laboratorio personal sigue activo y el invitado sigue siendo anonimo.
    assert client.get(f"{API}/lab/me").json()["session_id"] == first_id
    guest_state = client.get(f"{API}/lab/sessions/{guest_id}", headers=guest_headers)
    assert guest_state.status_code == 200 and guest_state.json()["personal"] is False
    assert _row(guest_id).user_id is None

    replaced = client.post(
        f"{API}/lab/sessions/{guest_id}/claim",
        headers={**csrf(auth), **guest_headers},
        json={"replace_active": True},
    )
    assert replaced.status_code == 200, replaced.text
    assert client.get(f"{API}/lab/me").json()["session_id"] == guest_id

    archived = _row(first_id)
    assert archived is not None and archived.archived_at is not None
    assert _node_count(first_id) == 7  # 6 nodos del entorno inicial + la raiz: archivado, no borrado
    gone = client.get(f"{API}/lab/sessions/{first_id}")
    assert gone.status_code == 404 and error_code(gone) == "lab_session_not_found"


def test_claim_of_a_lab_owned_by_another_user_is_404(client: TestClient, other: TestClient) -> None:
    owner = register(client)
    owner_lab = _personal_lab(client, owner)
    intruder = register(other)
    response = other.post(
        f"{API}/lab/sessions/{owner_lab}/claim",
        headers={**csrf(intruder), "X-Lab-Token": "cualquiera"},
    )
    assert response.status_code == 404 and error_code(response) == "lab_session_not_found"


# ---------------------------------------------------------------------------
# Aislamiento entre usuarios
# ---------------------------------------------------------------------------
def test_other_users_get_404_on_lab_history_filesystem_and_tutor(
    client: TestClient, other: TestClient
) -> None:
    owner = register(client)
    lab_id = _personal_lab(client, owner)
    execute_response = client.post(
        f"{API}/lab/sessions/{lab_id}/execute", json={"command": "mkdir secreto"}, headers=csrf(owner)
    )
    assert execute_response.status_code == 200

    intruder = register(other)
    intruder_headers = csrf(intruder)
    assert other.get(f"{API}/lab/sessions/{lab_id}").status_code == 404
    assert other.get(f"{API}/lab/sessions/{lab_id}/filesystem").status_code == 404
    assert other.get(f"{API}/lab/sessions/{lab_id}/history").status_code == 404
    assert (
        other.post(
            f"{API}/lab/sessions/{lab_id}/execute", json={"command": "pwd"}, headers=intruder_headers
        ).status_code
        == 404
    )
    assert (
        other.post(
            f"{API}/lab/sessions/{lab_id}/tutor/message",
            json={"topic": "commands"},
            headers=intruder_headers,
        ).status_code
        == 404
    )
    assert (
        other.post(
            f"{API}/lab/sessions/{lab_id}/tutor/explain-error", json={}, headers=intruder_headers
        ).status_code
        == 404
    )

    # Sin ninguna cookie: 401, no 404 (el laboratorio personal exige sesion).
    anonymous = TestClient(other.app)
    assert anonymous.get(f"{API}/lab/sessions/{lab_id}").status_code == 401


def test_tutor_works_on_a_personal_lab_with_cookie_and_csrf(client: TestClient) -> None:
    auth = register(client)
    lab_id = _personal_lab(client, auth)
    response = client.post(
        f"{API}/lab/sessions/{lab_id}/tutor/message", json={"topic": "commands"}, headers=csrf(auth)
    )
    assert response.status_code == 200, response.text
    assert client.get(f"{API}/lab/sessions/{lab_id}/tutor/suggestions").status_code == 200


# ---------------------------------------------------------------------------
# CSRF en las rutas que cambian estado
# ---------------------------------------------------------------------------
def test_state_changing_routes_require_csrf_on_personal_labs(client: TestClient) -> None:
    auth = register(client)
    lab_id = _personal_lab(client, auth)
    base = f"{API}/lab/sessions/{lab_id}"

    assert client.post(f"{base}/execute", json={"command": "pwd"}).status_code == 403
    assert client.post(f"{base}/execute", json={"command": "pwd"}, headers=csrf(auth)).status_code == 200

    assert client.post(f"{base}/reset", json={"confirm": True}).status_code == 403
    assert client.post(f"{base}/reset", json={"confirm": True}, headers=csrf(auth)).status_code == 200

    assert client.post(f"{base}/tutor/message", json={"topic": "commands"}).status_code == 403
    assert (
        client.post(f"{base}/tutor/message", json={"topic": "commands"}, headers=csrf(auth)).status_code
        == 200
    )

    assert client.post(f"{base}/tutor/explain-error", json={}).status_code == 403
    assert client.post(f"{base}/tutor/explain-error", json={}, headers=csrf(auth)).status_code == 200

    # Las lecturas no exigen CSRF.
    assert client.get(f"{base}/filesystem").status_code == 200


def test_csrf_is_also_checked_against_origin_on_personal_labs(client: TestClient) -> None:
    auth = register(client)
    lab_id = _personal_lab(client, auth)
    response = client.post(
        f"{API}/lab/sessions/{lab_id}/execute",
        json={"command": "pwd"},
        headers={**csrf(auth), "Origin": "https://evil.example"},
    )
    assert response.status_code == 403 and error_code(response) == "csrf_failed"


# ---------------------------------------------------------------------------
# Invitado intacto y X-Lab-Token en laboratorios personales
# ---------------------------------------------------------------------------
def test_guest_lab_is_unchanged_and_reports_personal_false(client: TestClient) -> None:
    guest_id, guest_headers = new_session(client)
    state = client.get(f"{API}/lab/sessions/{guest_id}", headers=guest_headers)
    assert state.status_code == 200 and state.json()["personal"] is False

    missing = client.get(f"{API}/lab/sessions/{guest_id}")
    assert missing.status_code == 401 and error_code(missing) == "lab_token_missing"

    wrong = client.get(f"{API}/lab/sessions/{guest_id}", headers={"X-Lab-Token": "nope"})
    assert wrong.status_code == 403 and error_code(wrong) == "lab_token_invalid"


def test_guest_token_never_opens_a_personal_lab(client: TestClient, other: TestClient) -> None:
    auth = register(client)
    lab_id = _personal_lab(client, auth)
    _, guest_headers = new_session(other)
    response = other.get(f"{API}/lab/sessions/{lab_id}", headers=guest_headers)
    assert response.status_code == 401 and error_code(response) == "not_authenticated"


# ---------------------------------------------------------------------------
# Persistencia: reinicio y caducidad
# ---------------------------------------------------------------------------
def test_personal_lab_survives_a_restart_and_is_not_purged_by_ttl(client: TestClient) -> None:
    auth = register(client)
    lab_id = _personal_lab(client, auth)
    assert (
        client.post(
            f"{API}/lab/sessions/{lab_id}/execute", json={"command": "mkdir proyectos"}, headers=csrf(auth)
        ).status_code
        == 200
    )

    with db_session.SessionLocal() as db:
        lab = db.get(LabSession, lab_id)
        assert lab is not None
        lab.last_activity_at = utc_now() - timedelta(days=400)  # muy por encima del TTL anonimo
        db.commit()
    new_session(client)  # crear un anonimo dispara la purga de caducados

    assert _row(lab_id) is not None

    token = client.cookies.get(COOKIE)
    with TestClient(create_app()) as restarted:
        state = restarted.get(f"{API}/lab/me", headers={"Cookie": f"{COOKIE}={token}"})
    assert state.status_code == 200
    body = state.json()
    assert body["session_id"] == lab_id and body["personal"] is True
    assert body["node_count"] == 7
