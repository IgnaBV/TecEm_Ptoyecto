"""API de misiones (docs/CONTRACT_PHASE6.md §10.1): formatos, flujo y las 12 misiones de punta a punta.

Cada prueba registra su propio usuario. Las fechas que hacen falta para la constancia (tres
dias distintos de completado) se ajustan en la base: las misiones se completan hoy y los
intentos de los dias anteriores se desplazan con ``set_attempt_times``.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from app.services.auth.rate_limit import reset_rate_limits
from app.services.lab.limits import utc_now
from app.services.missions.catalog import get_mission
from app.services.missions.rate_limit import get_start_rate_limiter
from tests.missions_support import (
    ALL_MISSION_IDS,
    MISSIONS_API,
    SOLUTIONS,
    csrf,
    error_code,
    execute,
    register,
    set_attempt_times,
    solve,
    start,
    validate,
)

API = "/api/v1"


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


def _active_attempt_id(client: TestClient) -> str | None:
    body = client.get(f"{MISSIONS_API}/active").json()
    return body["attempt"]["attempt_id"] if body["attempt"] else None


def _start_ok(client: TestClient, auth: dict[str, Any], mission_id: str) -> dict[str, Any]:
    response = start(client, auth, mission_id)
    assert response.status_code == 201, response.text
    return response.json()


# ---------------------------------------------------------------------------
# Catalogo y detalle
# ---------------------------------------------------------------------------
def test_catalog_for_guests_has_no_state(client: TestClient) -> None:
    response = client.get(MISSIONS_API)
    assert response.status_code == 200
    body = response.json()
    assert body["authenticated"] is False
    assert body["progress"] is None
    assert [chapter["chapter"] for chapter in body["chapters"]] == [1, 2, 3]
    missions = [mission for chapter in body["chapters"] for mission in chapter["missions"]]
    assert len(missions) == 12
    assert all(mission["status"] is None for mission in missions)
    assert all(prereq["completed"] is None for m in missions for prereq in m["prerequisites"])


def test_catalog_for_a_student_shows_locked_available_and_progress(client: TestClient) -> None:
    register(client)
    body = client.get(MISSIONS_API).json()
    assert body["authenticated"] is True
    assert body["progress"] == {"completed": 0, "total": 12}
    states = {m["id"]: m["status"] for c in body["chapters"] for m in c["missions"]}
    assert states["m01-primera-terminal"] == "available"
    assert states["m02-explorador"] == "locked"


def test_difficulty_labels_follow_the_scale(client: TestClient) -> None:
    body = client.get(MISSIONS_API).json()
    labels = {m["id"]: m["difficulty_label"] for c in body["chapters"] for m in c["missions"]}
    assert labels["m01-primera-terminal"] == "Básica"
    assert labels["m05-construye"] == "Intermedia"
    assert labels["m10-navegacion-avanzada"] == "Avanzada"


def test_detail_never_exposes_conditions_files_or_hints(client: TestClient) -> None:
    response = client.get(f"{MISSIONS_API}/m06-primeros-archivos")
    assert response.status_code == 200
    body = response.json()
    assert set(body["objectives"][0]) == {"key", "description"}
    assert body["hints_total"] == 3
    assert "hints" not in body
    assert "conditions" not in body and "initial_fs" not in body
    text = response.text
    for hint in get_mission("m06-primeros-archivos").hints:  # type: ignore[union-attr]
        assert hint not in text
    assert "PathExists" not in text and "path_exists" not in text


def test_detail_of_unknown_or_retired_mission_is_404(client: TestClient) -> None:
    response = client.get(f"{MISSIONS_API}/m99-no-existe")
    assert response.status_code == 404
    assert error_code(response) == "mission_not_found"


def test_learning_goals_are_a_list_of_sentences(client: TestClient) -> None:
    body = client.get(f"{MISSIONS_API}/m01-primera-terminal").json()
    assert isinstance(body["learning_goals"], list)
    assert len(body["learning_goals"]) == 2
    assert all(goal.endswith(".") for goal in body["learning_goals"])


# ---------------------------------------------------------------------------
# Ciclo basico por HTTP
# ---------------------------------------------------------------------------
def test_active_is_null_and_requires_a_session(client: TestClient) -> None:
    assert client.get(f"{MISSIONS_API}/active").status_code == 401
    auth = register(client)
    assert client.get(f"{MISSIONS_API}/active").json() == {"attempt": None}
    assert auth["csrf_token"]


def test_start_returns_201_then_200_for_the_same_mission(client: TestClient) -> None:
    auth = register(client)
    first = start(client, auth, "m01-primera-terminal")
    assert first.status_code == 201
    body = first.json()
    assert body["status"] == "active"
    assert body["environment_id"]
    assert body["objectives_total"] == 2
    assert body["stats"]["commands_total"] == 0
    assert [o["completed"] for o in body["objectives"]] == [False, False]

    again = start(client, auth, "m01-primera-terminal")
    assert again.status_code == 200
    assert again.json()["attempt_id"] == body["attempt_id"]


def test_start_locked_mission_is_403_and_names_the_prerequisite(client: TestClient) -> None:
    auth = register(client)
    response = start(client, auth, "m02-explorador")
    assert response.status_code == 403
    assert error_code(response) == "mission_locked"
    assert "Tu primera terminal" in response.json()["detail"]["message"]


def test_start_with_another_active_attempt_is_409_with_ids(client: TestClient) -> None:
    auth = register(client)
    solve(client, auth, "m01-primera-terminal")
    active = _start_ok(client, auth, "m02-explorador")
    response = start(client, auth, "m01-primera-terminal")
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["code"] == "active_attempt_exists"
    assert detail["active_attempt_id"] == active["attempt_id"]
    assert detail["mission_id"] == "m02-explorador"


def test_execute_reports_the_objectives_without_completing(client: TestClient) -> None:
    auth = register(client)
    attempt = _start_ok(client, auth, "m01-primera-terminal")
    response = execute(client, auth, attempt["attempt_id"], "pwd")
    assert response.status_code == 200
    body = response.json()
    assert body["execution"]["success"] is True
    assert body["execution"]["status"] == "success"
    assert body["objectives_total"] == 2
    assert body["objectives_completed"] == 1
    assert body["all_objectives_met"] is False
    assert {o["key"] for o in body["objectives"]} == {"pwd", "help"}


def test_execute_rejects_extra_fields_and_long_commands(client: TestClient) -> None:
    auth = register(client)
    attempt = _start_ok(client, auth, "m01-primera-terminal")
    extra = client.post(
        f"{MISSIONS_API}/attempts/{attempt['attempt_id']}/execute",
        json={"command": "pwd", "xp": 9999},
        headers=csrf(auth),
    )
    assert extra.status_code == 422
    too_long = execute(client, auth, attempt["attempt_id"], "a" * 600)
    assert too_long.status_code == 422


def test_validate_incomplete_returns_completed_false(client: TestClient) -> None:
    auth = register(client)
    attempt = _start_ok(client, auth, "m01-primera-terminal")
    body = validate(client, auth, attempt["attempt_id"]).json()
    assert body["completed"] is False
    assert body["already_completed"] is False
    assert body["summary"] is None
    assert body["objectives_completed"] == 0


def test_hints_reveal_one_level_at_a_time_up_to_three(client: TestClient) -> None:
    auth = register(client)
    attempt = _start_ok(client, auth, "m01-primera-terminal")
    path = f"{MISSIONS_API}/attempts/{attempt['attempt_id']}/hint"
    # Sin aceptar la ayuda, una pista a un estudiante elegible responde 409 y no registra nada.
    refused = client.post(path, headers=csrf(auth))
    assert refused.status_code == 409
    assert refused.json()["detail"]["code"] == "assistance_confirmation_required"
    levels = []
    for _ in range(4):
        response = client.post(path, json={"accept_assistance": True}, headers=csrf(auth))
        assert response.status_code == 200
        levels = [item["level"] for item in response.json()["hints_revealed"]]
    assert levels == [1, 2, 3]
    assert response.json()["hints_total"] == 3


def test_restart_returns_the_attempt_with_the_counter(client: TestClient) -> None:
    auth = register(client)
    attempt = _start_ok(client, auth, "m01-primera-terminal")
    execute(client, auth, attempt["attempt_id"], "pwd")
    response = client.post(
        f"{MISSIONS_API}/attempts/{attempt['attempt_id']}/restart", headers=csrf(auth)
    )
    assert response.status_code == 200
    body = response.json()
    assert body["stats"]["restarts"] == 1
    assert body["stats"]["commands_total"] == 1
    assert body["status"] == "active"


def test_abandon_returns_the_attempt_and_is_idempotent(client: TestClient) -> None:
    auth = register(client)
    attempt = _start_ok(client, auth, "m01-primera-terminal")
    path = f"{MISSIONS_API}/attempts/{attempt['attempt_id']}/abandon"
    first = client.post(path, headers=csrf(auth))
    second = client.post(path, headers=csrf(auth))
    assert first.status_code == 200 and second.status_code == 200
    assert first.json()["status"] == "abandoned"
    assert second.json()["status"] == "abandoned"
    assert first.json()["environment_id"] is None
    assert client.get(f"{MISSIONS_API}/active").json() == {"attempt": None}


def test_attempt_view_reports_hints_and_stats(client: TestClient) -> None:
    auth = register(client)
    attempt = _start_ok(client, auth, "m01-primera-terminal")
    client.post(
        f"{MISSIONS_API}/attempts/{attempt['attempt_id']}/hint",
        json={"accept_assistance": True},
        headers=csrf(auth),
    )
    execute(client, auth, attempt["attempt_id"], "cd no-existe")
    view = client.get(f"{MISSIONS_API}/attempts/{attempt['attempt_id']}").json()
    assert view["hints_revealed"][0]["level"] == 1
    assert view["stats"]["hints_used"] == 1
    assert view["stats"]["commands_failed"] == 1


# ---------------------------------------------------------------------------
# Expiracion
# ---------------------------------------------------------------------------
def test_an_idle_attempt_is_expired_and_its_environment_archived(client: TestClient) -> None:
    auth = register(client)
    attempt = _start_ok(client, auth, "m01-primera-terminal")
    set_attempt_times(
        attempt["attempt_id"],
        last_activity_at=utc_now() - timedelta(hours=get_settings().MISSION_ATTEMPT_TTL_HOURS + 1),
    )
    assert client.get(f"{MISSIONS_API}/active").json() == {"attempt": None}
    view = client.get(f"{MISSIONS_API}/attempts/{attempt['attempt_id']}").json()
    assert view["status"] == "expired"
    assert view["environment_id"] is None
    blocked = execute(client, auth, attempt["attempt_id"], "pwd")
    assert blocked.status_code == 409
    assert error_code(blocked) == "attempt_not_active"


# ---------------------------------------------------------------------------
# Las 12 misiones de punta a punta
# ---------------------------------------------------------------------------
def test_all_twelve_missions_end_to_end_reach_2000_xp_and_level_six(client: TestClient) -> None:
    auth = register(client)
    summaries: dict[str, dict[str, Any]] = {}
    for index, mission_id in enumerate(ALL_MISSION_IDS):
        # Constancia: tres dias naturales distintos con intentos completados. Las dos primeras
        # misiones se desplazan a dias anteriores; la tercera se completa hoy.
        if index == 1:
            set_attempt_times(
                _completed_attempt_id(client, "m01-primera-terminal"),
                ended_at=utc_now() - timedelta(days=2),
            )
        if index == 2:
            set_attempt_times(
                _completed_attempt_id(client, "m02-explorador"),
                ended_at=utc_now() - timedelta(days=1),
            )
        result = solve(client, auth, mission_id)
        assert result["completed"] is True, (mission_id, result)
        summaries[mission_id] = result["summary"]
        assert result["summary"]["reward_status"] == "granted"
        assert all(o["completed"] for o in result["objectives"])

    assert summaries["m01-primera-terminal"]["xp_awarded"] == 100
    assert summaries["m12-desafio-final"]["xp_awarded"] == 250
    assert summaries["m12-desafio-final"]["xp_total"] == 2000
    assert summaries["m12-desafio-final"]["level"]["level"] == 6
    assert summaries["m12-desafio-final"]["level"]["title"] == "Maestro de terminal"
    assert summaries["m12-desafio-final"]["level"]["is_max"] is True
    assert summaries["m12-desafio-final"]["next_mission"] is None
    assert summaries["m02-explorador"]["level_up"] is True
    assert summaries["m02-explorador"]["previous_level"] == 1

    progress = client.get(f"{API}/progress/me").json()
    assert progress["xp_total"] == 2000
    assert progress["level"]["level"] == 6
    assert progress["missions_completed"] == 12
    assert progress["achievements_earned"] == 6

    earned = {item["id"] for item in client.get(f"{API}/progress/me/achievements").json()["items"] if item["earned"]}
    assert earned == {"primer-paso", "explorador", "organizador", "sin-errores", "constancia", "maestro-terminal"}

    catalog = client.get(MISSIONS_API).json()
    assert catalog["progress"] == {"completed": 12, "total": 12}
    assert all(m["status"] == "completed" for c in catalog["chapters"] for m in c["missions"])


def _completed_attempt_id(client: TestClient, mission_id: str) -> str:
    history = client.get(f"{API}/progress/me/history?limit=100").json()["items"]
    matches = [item for item in history if item["mission_id"] == mission_id and item["status"] == "completed"]
    assert matches, mission_id
    return matches[0]["attempt_id"]


def test_reference_solutions_match_the_catalog_commands() -> None:
    for mission_id, commands in SOLUTIONS.items():
        spec = get_mission(mission_id)
        assert spec is not None
        assert commands
        assert all(command.split()[0] in spec.commands for command in commands), mission_id


def test_replay_gives_no_xp_and_is_flagged(client: TestClient) -> None:
    auth = register(client)
    solve(client, auth, "m01-primera-terminal")
    attempt = _start_ok(client, auth, "m01-primera-terminal")
    assert attempt["is_replay"] is True
    assert attempt["attempt_number"] == 2
    for command in SOLUTIONS["m01-primera-terminal"]:
        execute(client, auth, attempt["attempt_id"], command)
    body = validate(client, auth, attempt["attempt_id"]).json()
    assert body["completed"] is True
    assert body["summary"]["xp_awarded"] == 0
    assert body["summary"]["reward_status"] == "already_rewarded"
    assert client.get(f"{API}/progress/me").json()["xp_total"] == 100


def test_second_validate_is_idempotent_with_the_same_xp(client: TestClient) -> None:
    auth = register(client)
    solve(client, auth, "m01-primera-terminal")
    attempt_id = _completed_attempt_id(client, "m01-primera-terminal")
    again = validate(client, auth, attempt_id)
    assert again.status_code == 200
    body = again.json()
    assert body["completed"] is True
    assert body["already_completed"] is True
    assert body["summary"]["xp_awarded"] == 100
    assert client.get(f"{API}/progress/me").json()["xp_total"] == 100


def test_progress_survives_a_new_app_instance(client: TestClient) -> None:
    auth = register(client)
    solve(client, auth, "m01-primera-terminal")
    with TestClient(create_app()) as fresh:
        fresh.cookies.update(client.cookies)
        assert fresh.get(f"{API}/progress/me").json()["xp_total"] == 100
        assert fresh.get(MISSIONS_API).json()["progress"] == {"completed": 1, "total": 12}
