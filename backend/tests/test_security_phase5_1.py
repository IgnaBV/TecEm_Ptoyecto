"""Pruebas de seguridad de la Fase 5.1 (docs/CONTRACT_PHASE5_1.md §5, §6 y §9).

Matrices de IDOR y CSRF, fijación de sesión, cookies en producción, higiene de
registros y redacción de los 422.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select

from app.api import deps_auth
from app.core.config import Settings, get_settings
from app.database import session as db_session
from app.main import create_app
from app.models.user import User
from app.services.auth import clock
from app.services.auth.rate_limit import reset_rate_limits

API = "/api/v1"
COOKIE = "rq_session"
PASSWORD = "frase de paso segura 2026"
EVIL_ORIGIN = "https://evil.example"
SHORT_PASSWORD = "pw-9Zq!x"  # 8 caracteres: el modelo lo rechaza con un 422


@pytest.fixture(autouse=True)
def _fresh_rate_limits() -> Iterator[None]:
    reset_rate_limits()
    yield
    reset_rate_limits()


def _identity(prefix: str = "seg") -> dict[str, str]:
    tag = uuid.uuid4().hex[:10]
    return {
        "display_name": "Alumno de seguridad",
        "username": f"{prefix}{tag}",
        "email": f"{prefix}{tag}@example.com",
        "password": PASSWORD,
    }


def _register(client: TestClient, data: dict[str, str] | None = None) -> dict[str, Any]:
    response = client.post(f"{API}/auth/register", json=data or _identity())
    assert response.status_code == 201, response.text
    return response.json()


def _csrf(auth: dict[str, Any]) -> dict[str, str]:
    return {"X-CSRF-Token": auth["csrf_token"]}


def _set_cookie_value(response: Any) -> str | None:
    """Valor de la cookie de sesión que emite la respuesta, si la hay."""
    for header in response.headers.get_list("set-cookie"):
        if header.startswith(f"{COOKIE}="):
            return header.split(";", 1)[0].split("=", 1)[1]
    return None


def _code(response: Any) -> str:
    return response.json()["detail"]["code"]


def _anonymous_client() -> TestClient:
    """Cliente sin cookies ni contexto de arranque (no hace falta el lifespan)."""
    return TestClient(create_app())


@pytest.fixture
def victim(client: TestClient) -> dict[str, Any]:
    """Usuario A con su laboratorio personal."""
    auth = _register(client)
    lab = client.post(f"{API}/lab/me", headers=_csrf(auth))
    assert lab.status_code == 201, lab.text
    return {"client": client, "auth": auth, "lab_id": lab.json()["session_id"]}


@pytest.fixture
def intruder() -> Iterator[dict[str, Any]]:
    """Usuario B, con su propia sesión y un cliente aparte."""
    with TestClient(create_app()) as second:
        auth = _register(second)
        yield {"client": second, "auth": auth}


# Rutas con cookie sobre el laboratorio de otro usuario: (método, plantilla, cuerpo).
LAB_ROUTES: list[tuple[str, str, dict[str, Any] | None]] = [
    ("GET", "/lab/sessions/{lab}", None),
    ("POST", "/lab/sessions/{lab}/execute", {"command": "pwd"}),
    ("GET", "/lab/sessions/{lab}/filesystem", None),
    ("GET", "/lab/sessions/{lab}/history", None),
    ("POST", "/lab/sessions/{lab}/reset", {"confirm": True}),
    ("POST", "/lab/sessions/{lab}/claim", {"replace_active": False}),
    ("POST", "/lab/sessions/{lab}/tutor/message", {"message": "que hago aqui"}),
    ("POST", "/lab/sessions/{lab}/tutor/explain-error", {}),
    ("GET", "/lab/sessions/{lab}/tutor/suggestions", None),
]
LAB_ROUTE_IDS = [f"{method} {path}" for method, path, _ in LAB_ROUTES]

# Rutas que cambian estado con cookie: exigen CSRF (contrato §5.2).
CSRF_ROUTES: list[tuple[str, str, dict[str, Any] | None]] = [
    ("POST", "/auth/logout", None),
    ("PATCH", "/users/me", {"display_name": "Nombre nuevo"}),
    ("POST", "/lab/me", None),
    ("POST", "/lab/sessions/{lab}/claim", {"replace_active": False}),
    ("POST", "/lab/sessions/{lab}/execute", {"command": "pwd"}),
    ("POST", "/lab/sessions/{lab}/reset", {"confirm": True}),
    ("POST", "/lab/sessions/{lab}/tutor/message", {"message": "hola"}),
    ("POST", "/lab/sessions/{lab}/tutor/explain-error", {}),
]
CSRF_ROUTE_IDS = [f"{method} {path}" for method, path, _ in CSRF_ROUTES]


# ---------------------------------------------------------------------------
# IDOR: el laboratorio personal solo lo ve su dueño
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(("method", "template", "body"), LAB_ROUTES, ids=LAB_ROUTE_IDS)
def test_other_user_gets_404_on_every_personal_lab_route(
    victim: dict[str, Any], intruder: dict[str, Any], method: str, template: str, body: Any
) -> None:
    path = API + template.format(lab=victim["lab_id"])
    response = intruder["client"].request(method, path, json=body, headers=_csrf(intruder["auth"]))
    assert response.status_code == 404, response.text
    assert _code(response) == "lab_session_not_found"


@pytest.mark.parametrize(("method", "template", "body"), LAB_ROUTES, ids=LAB_ROUTE_IDS)
def test_no_cookie_gets_401_on_every_personal_lab_route(
    victim: dict[str, Any], method: str, template: str, body: Any
) -> None:
    path = API + template.format(lab=victim["lab_id"])
    response = _anonymous_client().request(method, path, json=body)
    assert response.status_code == 401, response.text
    assert _code(response) == "not_authenticated"


@pytest.mark.parametrize(("method", "template", "body"), LAB_ROUTES, ids=LAB_ROUTE_IDS)
def test_owner_still_reaches_every_route(
    victim: dict[str, Any], method: str, template: str, body: Any
) -> None:
    """Control positivo: la matriz de IDOR no bloquea al propietario."""
    path = API + template.format(lab=victim["lab_id"])
    response = victim["client"].request(method, path, json=body, headers=_csrf(victim["auth"]))
    assert response.status_code not in {401, 403, 404}, response.text


def test_guest_token_of_a_claimed_lab_gives_no_access(
    victim: dict[str, Any], intruder: dict[str, Any]
) -> None:
    """Un token de invitado, incluso el del propio laboratorio, nunca abre uno personal."""
    created = _anonymous_client().post(f"{API}/lab/sessions").json()
    lab_id, guest_token = created["session_id"], created["token"]

    claim = victim["client"].post(
        f"{API}/lab/sessions/{lab_id}/claim",
        headers={**_csrf(victim["auth"]), "X-Lab-Token": guest_token},
        json={"replace_active": True},
    )
    assert claim.status_code == 200, claim.text

    token_header = {"X-Lab-Token": guest_token}
    # Sin cookie: el token se ignora y se exige sesión.
    no_cookie = _anonymous_client().get(f"{API}/lab/sessions/{lab_id}", headers=token_header)
    assert no_cookie.status_code == 401 and _code(no_cookie) == "not_authenticated"
    # Otro usuario, con su cookie y el token: 404, sin revelar que existe.
    other = intruder["client"].get(f"{API}/lab/sessions/{lab_id}", headers=token_header)
    assert other.status_code == 404
    # El dueño sigue entrando por cookie; el token no le aporta nada.
    owner = victim["client"].get(f"{API}/lab/sessions/{lab_id}", headers=token_header)
    assert owner.status_code == 200 and owner.json()["personal"] is True


def test_archived_lab_is_inaccessible_and_the_new_one_works(victim: dict[str, Any]) -> None:
    old_lab = victim["lab_id"]
    created = _anonymous_client().post(f"{API}/lab/sessions").json()
    claim = victim["client"].post(
        f"{API}/lab/sessions/{created['session_id']}/claim",
        headers={**_csrf(victim["auth"]), "X-Lab-Token": created["token"]},
        json={"replace_active": True},
    )
    assert claim.status_code == 200, claim.text

    archived = victim["client"].get(f"{API}/lab/sessions/{old_lab}", headers=_csrf(victim["auth"]))
    assert archived.status_code == 404 and _code(archived) == "lab_session_not_found"
    current = victim["client"].get(f"{API}/lab/me")
    assert current.status_code == 200
    assert current.json()["session_id"] == created["session_id"]


def test_old_guest_token_is_dead_after_claim(victim: dict[str, Any]) -> None:
    created = _anonymous_client().post(f"{API}/lab/sessions").json()
    claimed = victim["client"].post(
        f"{API}/lab/sessions/{created['session_id']}/claim",
        headers={**_csrf(victim["auth"]), "X-Lab-Token": created["token"]},
        json={"replace_active": True},
    )
    assert claimed.status_code == 200, claimed.text
    response = _anonymous_client().get(
        f"{API}/lab/sessions/{created['session_id']}", headers={"X-Lab-Token": created["token"]}
    )
    assert response.status_code == 401


# ---------------------------------------------------------------------------
# CSRF: cada ruta con cookie que cambia estado
# ---------------------------------------------------------------------------
def _csrf_request(victim: dict[str, Any], method: str, template: str, body: Any, headers: dict[str, str]) -> Any:
    path = API + template.format(lab=victim["lab_id"])
    return victim["client"].request(method, path, json=body, headers=headers)


@pytest.mark.parametrize(("method", "template", "body"), CSRF_ROUTES, ids=CSRF_ROUTE_IDS)
def test_missing_csrf_header_is_403(victim: dict[str, Any], method: str, template: str, body: Any) -> None:
    response = _csrf_request(victim, method, template, body, {})
    assert response.status_code == 403, response.text
    assert _code(response) == "csrf_failed"


@pytest.mark.parametrize(("method", "template", "body"), CSRF_ROUTES, ids=CSRF_ROUTE_IDS)
def test_wrong_csrf_token_is_403(victim: dict[str, Any], method: str, template: str, body: Any) -> None:
    response = _csrf_request(victim, method, template, body, {"X-CSRF-Token": "t" * 43})
    assert response.status_code == 403, response.text
    assert _code(response) == "csrf_failed"


@pytest.mark.parametrize(("method", "template", "body"), CSRF_ROUTES, ids=CSRF_ROUTE_IDS)
def test_valid_csrf_with_foreign_origin_is_403(
    victim: dict[str, Any], method: str, template: str, body: Any
) -> None:
    headers = {**_csrf(victim["auth"]), "Origin": EVIL_ORIGIN}
    response = _csrf_request(victim, method, template, body, headers)
    assert response.status_code == 403, response.text
    assert _code(response) == "csrf_failed"


def test_csrf_comparison_uses_hmac_compare_digest(
    victim: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[bytes, bytes]] = []
    original = deps_auth.hmac.compare_digest

    def spy(a: bytes, b: bytes) -> bool:
        calls.append((a, b))
        return original(a, b)

    monkeypatch.setattr(deps_auth.hmac, "compare_digest", spy)
    response = _csrf_request(victim, "PATCH", "/users/me", {"display_name": "Otro"}, _csrf(victim["auth"]))
    assert response.status_code == 200, response.text
    assert calls, "la comprobación de CSRF debe usar hmac.compare_digest"


def test_register_and_login_reject_a_foreign_origin() -> None:
    client = _anonymous_client()
    response = client.post(f"{API}/auth/register", json=_identity(), headers={"Origin": EVIL_ORIGIN})
    assert response.status_code == 403 and _code(response) == "csrf_failed"
    login = client.post(
        f"{API}/auth/login",
        json={"email": "nadie@example.com", "password": PASSWORD},
        headers={"Origin": EVIL_ORIGIN},
    )
    assert login.status_code == 403 and _code(login) == "csrf_failed"


# ---------------------------------------------------------------------------
# Fijación de sesión y revocación
# ---------------------------------------------------------------------------
def test_register_ignores_a_planted_cookie_and_issues_a_new_token() -> None:
    planted = "token-plantado-por-un-atacante-0000000000000000"
    client = _anonymous_client()
    response = client.post(
        f"{API}/auth/register",
        json=_identity(),
        headers={"Cookie": f"{COOKIE}={planted}"},
    )
    assert response.status_code == 201, response.text
    issued = _set_cookie_value(response)
    assert issued and issued != planted
    stranger = _anonymous_client().get(f"{API}/auth/me", headers={"Cookie": f"{COOKIE}={planted}"})
    assert stranger.status_code == 401


def test_login_issues_a_new_session_token_and_csrf(client: TestClient) -> None:
    data = _identity()
    registered = _register(client, data)
    before = client.cookies.get(COOKIE)
    login = client.post(f"{API}/auth/login", json={"email": data["email"], "password": data["password"]})
    assert login.status_code == 200, login.text
    after = client.cookies.get(COOKIE)
    assert after and after != before
    assert login.json()["csrf_token"] != registered["csrf_token"]


def test_logout_revokes_the_token_on_the_server(client: TestClient) -> None:
    auth = _register(client)
    token = client.cookies.get(COOKIE)
    assert token
    assert client.post(f"{API}/auth/logout", headers=_csrf(auth)).status_code == 204
    replay = _anonymous_client().get(f"{API}/auth/me", headers={"Cookie": f"{COOKIE}={token}"})
    assert replay.status_code == 401 and _code(replay) == "not_authenticated"


def test_expired_session_is_rejected(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _register(client)
    later = clock.now() + timedelta(hours=get_settings().AUTH_SESSION_TTL_HOURS + 1)
    monkeypatch.setattr(clock, "now", lambda: later)
    assert client.get(f"{API}/auth/me").status_code == 401


def test_disabled_account_rejects_its_existing_session(client: TestClient) -> None:
    data = _identity()
    _register(client, data)
    with db_session.SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == data["email"]))
        assert user is not None
        user.status = "DISABLED"
        db.commit()
    assert client.get(f"{API}/auth/me").status_code == 401
    assert client.get(f"{API}/lab/me").status_code == 401


def test_session_cookie_flags_follow_the_environment(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    dev = client.post(f"{API}/auth/register", json=_identity())
    dev_cookie = next(c for c in dev.headers.get_list("set-cookie") if c.startswith(f"{COOKIE}="))
    assert "secure" not in dev_cookie.lower()

    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    prod = _anonymous_client().post(f"{API}/auth/register", json=_identity())
    cookie = next(c for c in prod.headers.get_list("set-cookie") if c.startswith(f"{COOKIE}="))
    lower = cookie.lower()
    assert "httponly" in lower
    assert "secure" in lower
    assert "samesite=lax" in lower
    assert "path=/api" in lower
    assert f"max-age={settings.AUTH_SESSION_TTL_HOURS * 3600}" in lower


def test_cors_wildcard_is_rejected_because_credentials_are_sent() -> None:
    with pytest.raises(ValidationError):
        Settings(CORS_ORIGINS="*")


# ---------------------------------------------------------------------------
# Higiene de registros y de respuestas
# ---------------------------------------------------------------------------
def test_auth_flow_never_logs_secrets(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    client = _anonymous_client()
    data = _identity()
    auth = _register(client, data)
    token = client.cookies.get(COOKIE)
    assert token
    with db_session.SessionLocal() as db:
        stored_hash = db.scalar(select(User.password_hash).where(User.email == data["email"]))
    assert stored_hash

    wrong_password = "contraseña incorrecta 1"
    bad = client.post(f"{API}/auth/login", json={"email": data["email"], "password": wrong_password})
    assert bad.status_code == 401
    unknown = client.post(f"{API}/auth/login", json={"email": "nadie@example.com", "password": PASSWORD})
    assert unknown.status_code == 401
    ok = client.post(f"{API}/auth/login", json={"email": data["email"], "password": data["password"]})
    assert ok.status_code == 200
    token_after_login = client.cookies.get(COOKIE)
    assert client.post(f"{API}/auth/logout", headers=_csrf(ok.json())).status_code == 204

    logged = caplog.text
    secrets = {
        "password": data["password"],
        "wrong password": wrong_password,
        "session token": token,
        "session token after login": token_after_login,
        "csrf token": auth["csrf_token"],
        "password hash": stored_hash,
        "email": data["email"],
    }
    for label, secret in secrets.items():
        assert secret and secret not in logged, f"aparece en los registros: {label}"
    assert "$argon2" not in logged


def test_responses_never_expose_hashes_or_tokens(client: TestClient) -> None:
    register = client.post(f"{API}/auth/register", json=_identity())
    assert register.status_code == 201
    body = register.json()
    assert set(body) == {"user", "csrf_token"}
    token = client.cookies.get(COOKIE)
    assert token
    for text in (register.text, client.get(f"{API}/auth/me").text, client.get(f"{API}/users/me").text):
        assert "password_hash" not in text
        assert token not in text
    patched = client.patch(f"{API}/users/me", json={"display_name": "Nombre"}, headers=_csrf(body))
    assert patched.status_code == 200
    assert "password" not in patched.text and token not in patched.text


# ---------------------------------------------------------------------------
# 422: el valor de las contraseñas y de los tokens nunca vuelve en la respuesta
# ---------------------------------------------------------------------------
def test_422_on_register_redacts_password_inside_the_input_dict(client: TestClient) -> None:
    data = {**_identity(), "password": SHORT_PASSWORD}
    response = client.post(f"{API}/auth/register", json=data)
    assert response.status_code == 422
    assert SHORT_PASSWORD not in response.text
    errors = response.json()["detail"]
    assert errors and all({"type", "loc", "msg"} <= set(e) for e in errors)
    # El resto del cuerpo se conserva; solo cambia el valor sensible.
    model_error = next(e for e in errors if e["loc"] == ["body"])
    assert model_error["input"]["password"] == "[redacted]"
    assert model_error["input"]["username"] == data["username"]


def test_422_on_login_redacts_a_non_string_password(client: TestClient) -> None:
    response = client.post(f"{API}/auth/login", json={"email": "a@example.com", "password": 9876543210123})
    assert response.status_code == 422
    assert "9876543210123" not in response.text
    error = response.json()["detail"][0]
    assert error["loc"] == ["body", "password"]
    assert error["input"] == "[redacted]"


def test_422_on_patch_redacts_password_and_csrf_extra_fields(victim: dict[str, Any]) -> None:
    response = victim["client"].patch(
        f"{API}/users/me",
        json={"display_name": "Nombre", "password": "SECRETO-EXTRA-123456", "csrf_token": "CSRF-EXTRA-VALUE-99"},
        headers=_csrf(victim["auth"]),
    )
    assert response.status_code == 422
    assert "SECRETO-EXTRA-123456" not in response.text
    assert "CSRF-EXTRA-VALUE-99" not in response.text
    inputs = {e["loc"][-1]: e["input"] for e in response.json()["detail"]}
    assert inputs["password"] == "[redacted]"
    assert inputs["csrf_token"] == "[redacted]"


def test_422_keeps_its_shape_for_ordinary_fields(client: TestClient) -> None:
    response = client.post(f"{API}/auth/register", json={**_identity(), "username": "x"})
    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert {"type", "loc", "msg", "input"} <= set(error)
    assert error["input"] == "x"
