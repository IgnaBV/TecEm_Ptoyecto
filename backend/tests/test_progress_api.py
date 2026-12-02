"""Endpoints /api/v1/progress (docs/CONTRACT_PHASE6.md §10.2): 401, aislamiento y formatos."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.auth.rate_limit import reset_rate_limits
from app.services.progress import achievements, rewards
from tests.progress_support import at, make_attempt, open_db

API = "/api/v1"
PROGRESS = f"{API}/progress"
PASSWORD = "frase de paso segura 2026"

ROUTES = ["/me", "/me/history", "/me/achievements", "/me/xp", "/me/performance"]


@pytest.fixture(autouse=True)
def _fresh_rate_limits() -> Iterator[None]:
    reset_rate_limits()
    yield
    reset_rate_limits()


@pytest.fixture
def other() -> Iterator[TestClient]:
    with TestClient(create_app()) as second:
        yield second


def _register(client: TestClient) -> dict[str, Any]:
    tag = uuid.uuid4().hex[:10]
    response = client.post(
        f"{API}/auth/register",
        json={
            "display_name": "Alumno de progreso",
            "username": f"progreso{tag}",
            "email": f"progreso{tag}@example.com",
            "password": PASSWORD,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _error_code(response: Any) -> str:
    return response.json()["detail"]["code"]


@pytest.mark.parametrize("route", ROUTES)
def test_requires_session(route: str) -> None:
    with TestClient(create_app()) as anonymous:
        response = anonymous.get(f"{PROGRESS}{route}")
    assert response.status_code == 401
    assert _error_code(response) == "not_authenticated"


def test_new_student_overview() -> None:
    with TestClient(create_app()) as client:
        auth = _register(client)
        body = client.get(f"{PROGRESS}/me").json()
    assert set(body) == {
        "xp_total", "level", "missions_completed", "missions_total", "missions_pending",
        "achievements_earned", "achievements_total", "active_attempt_id", "performance",
    }
    assert body["xp_total"] == 0
    assert body["level"]["level"] == 1
    assert body["level"]["next_level_title"] == "Explorador"
    assert body["level"]["is_max"] is False
    assert body["missions_total"] == 12
    assert body["missions_pending"] == 12
    assert body["achievements_total"] == 6
    assert body["active_attempt_id"] is None
    assert body["performance"]["attempts_total"] == 0
    assert body["performance"]["command_success_rate"] is None
    assert auth["user"]["id"] > 0


def test_progress_is_isolated_between_users(client: TestClient, other: TestClient) -> None:
    mine = _register(client)
    theirs = _register(other)

    with open_db() as db:
        attempt = make_attempt(db, mine["user"]["id"], "m01-primera-terminal",
                               ended_at=at(1), commands_total=2, commands_success=2)
        rewards.grant_mission_completion(db, attempt, at(1))
        achievements.evaluate_on_completion(db, attempt, at(1))
        db.commit()

    my_overview = client.get(f"{PROGRESS}/me").json()
    assert my_overview["xp_total"] == 100
    assert my_overview["missions_completed"] == 1
    assert my_overview["achievements_earned"] >= 1

    their_overview = other.get(f"{PROGRESS}/me").json()
    assert their_overview["xp_total"] == 0
    assert their_overview["missions_completed"] == 0
    assert their_overview["achievements_earned"] == 0
    assert theirs["user"]["id"] != mine["user"]["id"]

    assert other.get(f"{PROGRESS}/me/history").json() == {"total": 0, "items": []}
    assert other.get(f"{PROGRESS}/me/xp").json()["items"] == []
    assert len(client.get(f"{PROGRESS}/me/history").json()["items"]) == 1


def test_history_items_hide_internal_fields(client: TestClient) -> None:
    auth = _register(client)
    with open_db() as db:
        make_attempt(db, auth["user"]["id"], "m01-primera-terminal", ended_at=at(1),
                     commands_total=2, commands_success=2)
        db.commit()
    body = client.get(f"{PROGRESS}/me/history").json()
    assert body["total"] == 1
    item = body["items"][0]
    assert set(item) == {
        "attempt_id", "mission_id", "mission_title", "status", "attempt_number", "is_replay",
        "started_at", "ended_at", "elapsed_seconds", "objectives_completed", "objectives_total",
        "commands_total", "commands_success", "commands_failed", "syntax_errors",
        "invalid_operations", "restarts", "validation_requests", "help_requests", "hints_used",
    }
    assert item["mission_title"] == "Tu primera terminal"
    assert item["status"] == "completed"
    assert item["elapsed_seconds"] == 3600.0


def test_xp_endpoint_lists_movements(client: TestClient) -> None:
    auth = _register(client)
    with open_db() as db:
        attempt = make_attempt(db, auth["user"]["id"], "m05-construye", ended_at=at(1))
        rewards.grant_mission_completion(db, attempt, at(1))
        db.commit()
    body = client.get(f"{PROGRESS}/me/xp").json()
    assert body["xp_total"] == 150
    assert body["total"] == 1
    entry = body["items"][0]
    assert set(entry) == {"amount", "reason", "mission_id", "mission_title", "attempt_id", "created_at"}
    assert entry["amount"] == 150
    assert entry["reason"] == "mission_completion"
    assert entry["mission_id"] == "m05-construye"


def test_achievements_endpoint_format(client: TestClient) -> None:
    _register(client)
    body = client.get(f"{PROGRESS}/me/achievements").json()
    assert len(body["items"]) == 6
    assert set(body["items"][0]) == {"id", "title", "description", "earned", "earned_at"}
    assert all(item["earned"] is False and item["earned_at"] is None for item in body["items"])


def test_performance_endpoint_format(client: TestClient) -> None:
    auth = _register(client)
    with open_db() as db:
        make_attempt(db, auth["user"]["id"], "m01-primera-terminal", ended_at=at(1),
                     commands_total=2, commands_success=2)
        db.commit()
    body = client.get(f"{PROGRESS}/me/performance").json()
    assert set(body) == {"summary", "adaptive_features"}
    assert body["summary"]["command_success_rate"] == 1.0
    features = body["adaptive_features"]
    assert set(features) == {
        "ready", "reason", "model_version", "features", "compatibility",
        "computed_at", "history_window_end",
    }
    assert features["ready"] is True
    assert features["reason"] is None
    assert set(features["features"]) == {
        "missions_completed", "accuracy", "average_attempts", "average_time_seconds",
        "current_streak", "difficulty", "progress_rate",
    }
    assert "ranking_percentile" not in features["features"]
    assert features["compatibility"]["progress_rate"] == "scale_mismatch"


def test_active_attempt_is_reported(client: TestClient) -> None:
    auth = _register(client)
    with open_db() as db:
        active = make_attempt(db, auth["user"]["id"], "m01-primera-terminal", status="active")
        db.commit()
        active_id = active.id
    assert client.get(f"{PROGRESS}/me").json()["active_attempt_id"] == active_id


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1"])
def test_pagination_bounds_are_validated(client: TestClient, query: str) -> None:
    _register(client)
    assert client.get(f"{PROGRESS}/me/history?{query}").status_code == 422
    assert client.get(f"{PROGRESS}/me/xp?{query}").status_code == 422


def test_progress_routes_reject_writes(client: TestClient) -> None:
    auth = _register(client)
    response = client.post(f"{PROGRESS}/me", headers={"X-CSRF-Token": auth["csrf_token"]})
    assert response.status_code == 405
