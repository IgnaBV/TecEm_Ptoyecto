"""API de autenticacion: registro, login, logout, me, perfil, CSRF, caducidad y limites (§4-§7, §9)."""

from __future__ import annotations

import hashlib
import itertools
import logging
import uuid
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import get_settings
from app.database import session as db_session
from app.main import create_app
from app.models.auth_session import AuthSession
from app.models.user import User
from app.services.auth import clock, sessions
from app.services.auth.rate_limit import reset_rate_limits

API = "/api/v1"
COOKIE = "rq_session"
PASSWORD = "frase de paso segura 2026"
ORIGIN = "http://localhost:5173"
EVIL_ORIGIN = "https://evil.example"
USER_KEYS = {"id", "username", "email", "display_name", "role", "status", "created_at", "last_login_at"}


@pytest.fixture(autouse=True)
def _fresh_rate_limits() -> Iterator[None]:
    reset_rate_limits()
    yield
    reset_rate_limits()


def identity(prefix: str = "ana") -> dict[str, str]:
    tag = uuid.uuid4().hex[:10]
    return {
        "display_name": "Ana López",
        "username": f"{prefix}{tag}",
        "email": f"{prefix}{tag}@example.com",
        "password": PASSWORD,
    }


def register(client: TestClient, data: dict[str, str] | None = None) -> tuple[dict[str, str], dict[str, Any]]:
    data = data or identity()
    response = client.post(f"{API}/auth/register", json=data)
    assert response.status_code == 201, response.text
    return data, response.json()


def error_code(response: Any) -> str:
    return response.json()["detail"]["code"]


def _user_row(email: str) -> User:
    with db_session.SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        return user


# ---------------------------------------------------------------------------
# Registro
# ---------------------------------------------------------------------------
def test_register_creates_student_and_starts_session(client: TestClient) -> None:
    data = identity()
    response = client.post(f"{API}/auth/register", json=data)
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"user", "csrf_token"}
    assert set(body["user"]) == USER_KEYS
    assert body["user"]["username"] == data["username"]
    assert body["user"]["role"] == "STUDENT" and body["user"]["status"] == "ACTIVE"
    assert len(body["csrf_token"]) >= 40
    assert "password" not in response.text and "$argon2" not in response.text

    cookie = response.headers["set-cookie"].lower()
    assert cookie.startswith("rq_session=")
    for attribute in ("httponly", "path=/api", "samesite=lax", "max-age=604800"):
        assert attribute in cookie
    assert "secure" not in cookie  # ENVIRONMENT=test: Secure solo en produccion


def test_register_stores_only_sha256_of_the_session_token(client: TestClient) -> None:
    _, body = register(client)
    token = client.cookies.get(COOKIE)
    assert token
    with db_session.SessionLocal() as db:
        digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
        record = db.scalar(select(AuthSession).where(AuthSession.token_hash == digest))
        assert record is not None
        assert record.csrf_token == body["csrf_token"]
        assert db.scalar(select(AuthSession).where(AuthSession.token_hash == token)) is None


def test_register_rejects_role_and_status_fields(client: TestClient) -> None:
    data = identity()
    for extra in ({"role": "ADMIN"}, {"status": "ACTIVE"}):
        response = client.post(f"{API}/auth/register", json={**data, **extra})
        assert response.status_code == 422
    assert client.post(f"{API}/auth/register", json=data).status_code == 201


def test_duplicates_are_detected_ignoring_case(client: TestClient) -> None:
    data, _ = register(client)
    other = client.post(
        f"{API}/auth/register", json={**identity(), "username": data["username"].upper()}
    )
    assert other.status_code == 409 and error_code(other) == "username_taken"

    other = client.post(
        f"{API}/auth/register", json={**identity(), "email": data["email"].upper()}
    )
    assert other.status_code == 409 and error_code(other) == "email_taken"


@pytest.mark.parametrize(
    "password", ["a" * 11, "a" * 129], ids=["demasiado-corta", "demasiado-larga"]
)
def test_password_length_is_enforced(client: TestClient, password: str) -> None:
    response = client.post(f"{API}/auth/register", json={**identity(), "password": password})
    assert response.status_code == 422


def test_password_cannot_equal_username_or_email(client: TestClient) -> None:
    data = identity()
    response = client.post(f"{API}/auth/register", json={**data, "password": data["username"]})
    assert response.status_code == 422


def test_register_rejects_foreign_origin(client: TestClient) -> None:
    response = client.post(
        f"{API}/auth/register", json=identity(), headers={"Origin": EVIL_ORIGIN}
    )
    assert response.status_code == 403 and error_code(response) == "csrf_failed"


def test_register_is_rate_limited_per_hour(client: TestClient) -> None:
    for _ in range(10):
        register(client)
    response = client.post(f"{API}/auth/register", json=identity())
    assert response.status_code == 429 and error_code(response) == "auth_rate_limited"


# ---------------------------------------------------------------------------
# Login, me y logout
# ---------------------------------------------------------------------------
def test_login_logout_and_me_flow(client: TestClient) -> None:
    data, _ = register(client)
    client.cookies.clear()

    anonymous = client.get(f"{API}/auth/me")
    assert anonymous.status_code == 401 and error_code(anonymous) == "not_authenticated"

    wrong = client.post(f"{API}/auth/login", json={"email": data["email"], "password": "incorrecta-larga"})
    unknown = client.post(
        f"{API}/auth/login", json={"email": "nadie@example.com", "password": "incorrecta-larga"}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert error_code(wrong) == "invalid_credentials"

    login = client.post(
        f"{API}/auth/login", json={"email": data["email"].upper(), "password": PASSWORD}
    )
    assert login.status_code == 200
    csrf = login.json()["csrf_token"]
    me = client.get(f"{API}/auth/me")
    assert me.status_code == 200
    assert me.json()["csrf_token"] == csrf
    assert me.json()["user"]["username"] == data["username"]

    no_csrf = client.post(f"{API}/auth/logout")
    assert no_csrf.status_code == 403 and error_code(no_csrf) == "csrf_failed"
    assert client.get(f"{API}/auth/me").status_code == 200

    logout = client.post(f"{API}/auth/logout", headers={"X-CSRF-Token": csrf})
    assert logout.status_code == 204
    assert "max-age=0" in logout.headers["set-cookie"].lower()
    assert client.get(f"{API}/auth/me").status_code == 401

    # Sin sesion, logout tambien responde 204.
    assert client.post(f"{API}/auth/logout").status_code == 204


def test_failed_login_logs_only_a_short_hash_of_the_email(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    data, _ = register(client)
    client.cookies.clear()
    caplog.set_level(logging.INFO, logger="app.services.auth.service")
    wrong = "contraseña-muy-mala-123"
    client.post(f"{API}/auth/login", json={"email": data["email"], "password": wrong})

    assert "fallido" in caplog.text
    assert data["email"] not in caplog.text
    assert wrong not in caplog.text
    assert hashlib.sha256(data["email"].encode("utf-8")).hexdigest()[:12] in caplog.text


def test_login_is_rate_limited_per_minute(client: TestClient) -> None:
    data, _ = register(client)
    client.cookies.clear()
    codes = [
        client.post(f"{API}/auth/login", json={"email": data["email"], "password": "incorrecta-larga"}).status_code
        for _ in range(6)
    ]
    assert codes[:5] == [401] * 5
    assert codes[5] == 429


def test_disabled_account_cannot_login_and_active_session_stops_working(client: TestClient) -> None:
    data, _ = register(client)
    client.cookies.clear()
    login = client.post(f"{API}/auth/login", json={"email": data["email"], "password": PASSWORD})
    assert login.status_code == 200
    assert client.get(f"{API}/auth/me").status_code == 200

    with db_session.SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == data["email"]))
        assert user is not None
        user.status = "DISABLED"
        db.commit()

    me = client.get(f"{API}/auth/me")
    assert me.status_code == 401 and error_code(me) == "not_authenticated"

    client.cookies.clear()
    blocked = client.post(f"{API}/auth/login", json={"email": data["email"], "password": PASSWORD})
    assert blocked.status_code == 403 and error_code(blocked) == "account_disabled"
    wrong = client.post(f"{API}/auth/login", json={"email": data["email"], "password": "incorrecta-larga"})
    assert wrong.status_code == 401 and error_code(wrong) == "invalid_credentials"


def test_session_expires_after_the_ttl_with_injectable_clock(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    register(client)
    start = clock.now()
    monkeypatch.setattr(clock, "now", lambda: start + timedelta(hours=167))
    assert client.get(f"{API}/auth/me").status_code == 200

    monkeypatch.setattr(clock, "now", lambda: start + timedelta(hours=169))
    response = client.get(f"{API}/auth/me")
    assert response.status_code == 401 and error_code(response) == "not_authenticated"


def test_last_used_at_is_written_at_most_every_five_minutes(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    register(client)
    token = client.cookies.get(COOKIE)
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()

    def last_used() -> Any:
        with db_session.SessionLocal() as db:
            return db.scalar(select(AuthSession.last_used_at).where(AuthSession.token_hash == digest))

    with db_session.SessionLocal() as db:
        record = db.scalar(select(AuthSession).where(AuthSession.token_hash == digest))
        assert record is not None
        registered_at = clock.as_utc(record.last_used_at)

    monkeypatch.setattr(clock, "now", lambda: registered_at + timedelta(minutes=2))
    assert client.get(f"{API}/auth/me").status_code == 200
    assert clock.as_utc(last_used()) == registered_at  # menos de 5 minutos: no se escribe

    later = registered_at + timedelta(minutes=6)
    monkeypatch.setattr(clock, "now", lambda: later)
    assert client.get(f"{API}/auth/me").status_code == 200
    assert clock.as_utc(last_used()) == later


def test_oldest_session_is_revoked_beyond_the_per_user_limit(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    data, _ = register(client)
    first_token = client.cookies.get(COOKIE)
    limit = get_settings().AUTH_MAX_SESSIONS_PER_USER
    base = clock.now()
    ticks = itertools.count(1)  # cada sesion nueva es posterior a la anterior
    monkeypatch.setattr(clock, "now", lambda: base + timedelta(seconds=next(ticks)))

    with db_session.SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == data["email"]))
        assert user is not None
        newer = [sessions.create_session(db, user, get_settings()).token for _ in range(limit)]
        db.commit()

    client.cookies.clear()
    assert client.get(f"{API}/auth/me", headers={"Cookie": f"{COOKIE}={first_token}"}).status_code == 401
    assert client.get(f"{API}/auth/me", headers={"Cookie": f"{COOKIE}={newer[-1]}"}).status_code == 200


def test_session_survives_a_backend_restart(client: TestClient) -> None:
    _, body = register(client)
    token = client.cookies.get(COOKIE)
    with TestClient(create_app()) as restarted:
        response = restarted.get(f"{API}/auth/me", headers={"Cookie": f"{COOKIE}={token}"})
    assert response.status_code == 200
    assert response.json()["csrf_token"] == body["csrf_token"]


# ---------------------------------------------------------------------------
# Perfil y CSRF
# ---------------------------------------------------------------------------
def test_profile_read_and_update(client: TestClient) -> None:
    _, body = register(client)
    csrf = body["csrf_token"]
    me = client.get(f"{API}/users/me")
    assert me.status_code == 200 and set(me.json()) == USER_KEYS

    no_csrf = client.patch(f"{API}/users/me", json={"display_name": "Nuevo"})
    assert no_csrf.status_code == 403 and error_code(no_csrf) == "csrf_failed"
    wrong = client.patch(
        f"{API}/users/me", json={"display_name": "Nuevo"}, headers={"X-CSRF-Token": "incorrecto"}
    )
    assert wrong.status_code == 403

    ok = client.patch(
        f"{API}/users/me", json={"display_name": "  Ana   Pérez "}, headers={"X-CSRF-Token": csrf}
    )
    assert ok.status_code == 200
    assert ok.json()["display_name"] == "Ana Pérez"
    assert "password_hash" not in ok.text


def test_profile_rejects_privilege_escalation(client: TestClient) -> None:
    _, body = register(client)
    response = client.patch(
        f"{API}/users/me",
        json={"display_name": "Ana", "role": "ADMIN"},
        headers={"X-CSRF-Token": body["csrf_token"]},
    )
    assert response.status_code == 422


def test_users_me_requires_a_session(client: TestClient) -> None:
    response = client.get(f"{API}/users/me")
    assert response.status_code == 401 and error_code(response) == "not_authenticated"


def test_csrf_and_origin_are_checked_on_state_changing_routes(client: TestClient) -> None:
    data, body = register(client)
    csrf = body["csrf_token"]
    headers = {"X-CSRF-Token": csrf}

    foreign = client.patch(
        f"{API}/users/me", json={"display_name": "Ana"}, headers={**headers, "Origin": EVIL_ORIGIN}
    )
    assert foreign.status_code == 403 and error_code(foreign) == "csrf_failed"

    allowed = client.patch(
        f"{API}/users/me", json={"display_name": "Ana"}, headers={**headers, "Origin": ORIGIN}
    )
    assert allowed.status_code == 200

    client.cookies.clear()
    login_foreign = client.post(
        f"{API}/auth/login",
        json={"email": data["email"], "password": PASSWORD},
        headers={"Origin": EVIL_ORIGIN},
    )
    assert login_foreign.status_code == 403 and error_code(login_foreign) == "csrf_failed"


def test_login_rejects_an_invalid_email_format(client: TestClient) -> None:
    response = client.post(f"{API}/auth/login", json={"email": "no-es-correo", "password": PASSWORD})
    assert response.status_code == 422


def test_cors_allows_only_the_methods_and_headers_in_use(client: TestClient) -> None:
    preflight = client.options(
        f"{API}/auth/login",
        headers={
            "Origin": ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-csrf-token",
        },
    )
    assert preflight.headers["access-control-allow-origin"] == ORIGIN
    assert preflight.headers["access-control-allow-credentials"] == "true"
    methods = preflight.headers["access-control-allow-methods"]
    assert "PATCH" in methods and "DELETE" not in methods

    disallowed = client.options(
        f"{API}/auth/login",
        headers={
            "Origin": ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "x-no-permitida",
        },
    )
    assert disallowed.status_code == 400
