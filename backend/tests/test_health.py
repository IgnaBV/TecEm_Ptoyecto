from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import BACKEND_DIR
from app.database import session as db_session


def test_uses_temporary_database(client: TestClient, temp_database: Path) -> None:
    assert Path(db_session.engine.url.database or "") == temp_database
    assert temp_database.exists()
    assert BACKEND_DIR not in temp_database.parents


def test_health_ok(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"status", "app", "version", "environment", "database", "timestamp"}
    assert body["status"] == "ok"
    assert body["app"] == "RootQuest"
    assert body["version"] == "0.1.0"
    assert body["environment"] == "test"
    assert body["database"] == {"status": "ok", "engine": "sqlite"}
    assert body["timestamp"].endswith("Z")


def test_health_degraded_when_database_fails(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(db_session, "check_database_connection", lambda: False)
    response = client.get("/api/v1/health")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["database"] == {"status": "error", "engine": "sqlite"}


def test_cors_header_for_frontend_origin(client: TestClient) -> None:
    origin = "http://localhost:5173"
    response = client.get("/api/v1/health", headers={"Origin": origin})
    assert response.headers.get("access-control-allow-origin") == origin

    preflight = client.options(
        "/api/v1/health",
        headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == origin


def test_unknown_route_returns_404(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
