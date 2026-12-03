"""QA adversarial de la Fase 6.1 (v2) a traves del HTTP real (docs/CONTRACT_PHASE6_1.md §3, §5 y §6).

Escenarios: manipulacion de autonomia, borrado de errores, peticiones manipuladas, cambio de
dispositivo, repeticiones y regresion del laboratorio libre. Predictor adaptativo y educativo
SIMULADOS (FakeAdaptivePredictor, ScriptedPredictor). Cada prueba usa usuarios nuevos.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import create_app
from app.models.adaptive import AdaptiveReward
from app.models.mission import MissionHelpEvent
from app.models.progress import XpTransaction
from app.services.ai.registry import get_ai_registry
from app.services.auth.rate_limit import reset_rate_limits
from app.services.missions.rate_limit import get_start_rate_limiter
from app.services.tutor.rate_limit import get_rate_limiter
from tests.ai_fakes import FakeAdaptivePredictor, make_registry
from tests.lab_support import LAB
from tests.missions_support import API, MISSIONS_API, PASSWORD, csrf, execute, solve, start, validate
from tests.progress_support import open_db
from tests.tutor_support import ScriptedPredictor

M01 = "m01-primera-terminal"
M02 = "m02-explorador"
M03 = "m03-navegacion"
PHRASE_CONTEXT = "¿Qué comando necesito para cumplir el primer objetivo?"
PHRASE_MKDIR = "¿Para qué sirve mkdir?"
CONFIRMATION_CODE = "assistance_confirmation_required"
M01_BASE_XP = 100


@pytest.fixture(autouse=True)
def _fresh_limits() -> Iterator[None]:
    reset_rate_limits()
    get_start_rate_limiter().reset()
    yield
    reset_rate_limits()
    get_start_rate_limiter().reset()


class _OpenTutorLimiter:
    """Limitador del tutor sin cupo: las pruebas de reglas no deben chocar con el limite por minuto."""

    def allow(self, session_id: str, limit: int) -> bool:
        return True


def build_app(*, adaptive: bool = True) -> FastAPI:
    """Aplicacion con el registro de IA simulado. ``adaptive=False``: modelo adaptativo no cargado."""
    app = create_app()
    registry = make_registry(
        educational=ScriptedPredictor({PHRASE_MKDIR: {"intent": "crear_directorio"}}),
        adaptive=FakeAdaptivePredictor() if adaptive else None,
    )
    app.dependency_overrides[get_ai_registry] = lambda: registry
    app.dependency_overrides[get_rate_limiter] = lambda: _OpenTutorLimiter()
    return app


def _register(client: TestClient) -> tuple[dict[str, Any], str]:
    tag = uuid.uuid4().hex[:10]
    email = f"qa61{tag}@example.com"
    response = client.post(
        f"{API}/auth/register",
        json={
            "display_name": "QA fase 6.1",
            "username": f"qa61{tag}",
            "email": email,
            "password": PASSWORD,
        },
    )
    assert response.status_code == 201, response.text
    return response.json(), email


def _login(client: TestClient, email: str) -> dict[str, Any]:
    response = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"csrf_token": response.json()["csrf_token"], "user": response.json()["user"]}


def _view(client: TestClient, attempt_id: str) -> dict[str, Any]:
    response = client.get(f"{MISSIONS_API}/attempts/{attempt_id}")
    assert response.status_code == 200, response.text
    return response.json()


def _ask(client: TestClient, env_id: str, auth: dict[str, Any], text: str, accept: bool | None = None) -> Any:
    body: dict[str, Any] = {"message": text}
    if accept is not None:
        body["accept_assistance"] = accept
    return client.post(f"{LAB}/sessions/{env_id}/tutor/message", json=body, headers=csrf(auth))


def _help_rows(attempt_id: str) -> list[tuple[str, int | None, str | None, int | None]]:
    with open_db() as db:
        rows = db.scalars(
            select(MissionHelpEvent).where(MissionHelpEvent.attempt_id == attempt_id)
        ).all()
        return sorted(
            (row.kind, row.hint_level, row.objective_key, row.assist_level) for row in rows
        )


def _reward_components(attempt_id: str) -> dict[str, Any]:
    with open_db() as db:
        row = db.scalars(
            select(AdaptiveReward).where(AdaptiveReward.attempt_id == attempt_id)
        ).one()
        return dict(row.components)


def _reward_snapshot(user_id: int) -> tuple[list[Any], list[Any]]:
    with open_db() as db:
        xp = db.scalars(
            select(XpTransaction).where(XpTransaction.user_id == user_id).order_by(XpTransaction.id)
        ).all()
        adaptive = db.scalars(
            select(AdaptiveReward).where(AdaptiveReward.user_id == user_id).order_by(AdaptiveReward.id)
        ).all()
        return (
            [(row.id, row.amount, row.reason, row.attempt_id) for row in xp],
            [
                (row.id, row.attempt_id, row.bonus_xp, row.policy_version, json.dumps(row.components, sort_keys=True))
                for row in adaptive
            ],
        )


def _clean_m01_solution(client: TestClient, auth: dict[str, Any], attempt_id: str) -> None:
    for command in ("pwd", "help"):
        assert execute(client, auth, attempt_id, command).status_code == 200


# ---------------------------------------------------------------------------
# 1. Manipulacion: relleno de ordenes, exploracion legitima y soluciones alternativas
# ---------------------------------------------------------------------------
def test_padding_with_errors_and_pwd_zeroes_autonomy_but_keeps_base_xp() -> None:
    with TestClient(build_app()) as client:
        auth, _ = _register(client)
        attempt_id = start(client, auth, M01).json()["attempt_id"]
        for _ in range(3):
            assert execute(client, auth, attempt_id, "ls").status_code == 200
        for _ in range(5):
            assert execute(client, auth, attempt_id, "cd no-existe").status_code == 200
        for _ in range(20):
            assert execute(client, auth, attempt_id, "pwd").status_code == 200
        _clean_m01_solution(client, auth, attempt_id)

        done = validate(client, auth, attempt_id)
        assert done.status_code == 200, done.text
        summary = done.json()["summary"]
        assert summary["base_xp"] == M01_BASE_XP
        assert summary["bonus_xp"] == 0
        assert summary["adaptive_bonus"]["performance_pct"] == 0.0

        components = _reward_components(attempt_id)
        assert components["autonomy"]["pct"] == 0.0
        assert components["autonomy"]["errors"] == 5
        assert components["autonomy"]["error_budget"] == 2

        view = _view(client, attempt_id)
        assert view["stats"]["commands_failed"] == 5
        assert view["autonomy"]["state"] == "not_earned"


def test_honest_control_run_has_same_base_xp_as_padded_run() -> None:
    with TestClient(build_app()) as client:
        auth, _ = _register(client)
        attempt_id = start(client, auth, M01).json()["attempt_id"]
        _clean_m01_solution(client, auth, attempt_id)
        summary = validate(client, auth, attempt_id).json()["summary"]
        assert summary["base_xp"] == M01_BASE_XP
        assert summary["adaptive_bonus"]["performance_pct"] == pytest.approx(0.05)


def test_legitimate_exploration_within_budget_earns_the_autonomy_bonus() -> None:
    with TestClient(build_app()) as client:
        auth, _ = _register(client)
        attempt_id = start(client, auth, M01).json()["attempt_id"]
        for _ in range(15):
            assert execute(client, auth, attempt_id, "ls").status_code == 200
        for _ in range(5):
            assert execute(client, auth, attempt_id, "cat readme.txt").status_code == 200
        # Exactamente el presupuesto (max(2, objetivos) = 2): el limite cuenta.
        for _ in range(2):
            assert execute(client, auth, attempt_id, "cat no-existe.txt").status_code == 200
        _clean_m01_solution(client, auth, attempt_id)

        summary = validate(client, auth, attempt_id).json()["summary"]
        assert summary["base_xp"] == M01_BASE_XP
        assert summary["adaptive_bonus"]["performance_pct"] == pytest.approx(0.05)
        view = _view(client, attempt_id)
        assert view["autonomy"]["state"] == "earned"
        assert view["autonomy"]["errors"] == 2


def test_one_error_over_budget_on_top_of_exploration_removes_the_bonus() -> None:
    with TestClient(build_app()) as client:
        auth, _ = _register(client)
        attempt_id = start(client, auth, M01).json()["attempt_id"]
        for _ in range(3):
            execute(client, auth, attempt_id, "cat no-existe.txt")  # 3 > presupuesto 2
        _clean_m01_solution(client, auth, attempt_id)
        summary = validate(client, auth, attempt_id).json()["summary"]
        assert summary["adaptive_bonus"]["performance_pct"] == 0.0


def test_equivalent_absolute_paths_earn_the_same_bonus_as_relative_ones() -> None:
    with TestClient(build_app()) as client:
        auth, _ = _register(client)
        solve(client, auth, M01)

        # m02 con rutas absolutas (la solucion del catalogo usa rutas relativas).
        attempt_id = start(client, auth, M02).json()["attempt_id"]
        assert execute(client, auth, attempt_id, "ls /home/estudiante").status_code == 200
        assert execute(client, auth, attempt_id, "ls /home/estudiante/documentos").status_code == 200
        absolute = validate(client, auth, attempt_id).json()["summary"]
        assert absolute["adaptive_bonus"]["performance_pct"] == pytest.approx(0.05)
        assert _view(client, attempt_id)["autonomy"]["state"] == "earned"

        # m03 con cd absoluto: tambien cuenta como solucion valida.
        attempt_id = start(client, auth, M03).json()["attempt_id"]
        assert execute(client, auth, attempt_id, "cd /home/estudiante/documentos/trabajos").status_code == 200
        assert execute(client, auth, attempt_id, "cd /home/estudiante").status_code == 200
        second = validate(client, auth, attempt_id).json()
        assert second["completed"] is True
        assert second["summary"]["adaptive_bonus"]["performance_pct"] == pytest.approx(0.05)


# ---------------------------------------------------------------------------
# 2. Borrado de errores: abandonar, reiniciar y repetir
# ---------------------------------------------------------------------------
def test_errors_over_budget_survive_abandon_and_a_clean_second_attempt() -> None:
    with TestClient(build_app()) as client:
        auth, _ = _register(client)
        first = start(client, auth, M01).json()["attempt_id"]
        for _ in range(3):
            execute(client, auth, first, "cd no-existe")
        assert client.post(f"{MISSIONS_API}/attempts/{first}/abandon", headers=csrf(auth)).status_code == 200

        second_view = start(client, auth, M01)
        assert second_view.status_code == 201
        second = second_view.json()["attempt_id"]
        assert second_view.json()["autonomy"]["errors"] == 3  # los errores del intento anterior siguen contando
        _clean_m01_solution(client, auth, second)

        summary = validate(client, auth, second).json()["summary"]
        assert summary["adaptive_bonus"]["performance_pct"] == 0.0
        view = _view(client, second)
        assert view["autonomy"]["state"] == "not_earned"
        assert view["autonomy"]["errors"] == 3


def test_one_error_before_abandon_does_not_block_a_clean_retry() -> None:
    """Contrato §3.2: el presupuesto es por mision; 1 error <= 2 no impide la bonificacion."""
    with TestClient(build_app()) as client:
        auth, _ = _register(client)
        first = start(client, auth, M01).json()["attempt_id"]
        execute(client, auth, first, "cd no-existe")
        client.post(f"{MISSIONS_API}/attempts/{first}/abandon", headers=csrf(auth))
        second = start(client, auth, M01).json()["attempt_id"]
        _clean_m01_solution(client, auth, second)
        summary = validate(client, auth, second).json()["summary"]
        assert summary["adaptive_bonus"]["performance_pct"] == pytest.approx(0.05)


def test_restart_inside_an_attempt_keeps_the_error_counters() -> None:
    with TestClient(build_app()) as client:
        auth, _ = _register(client)
        attempt_id = start(client, auth, M01).json()["attempt_id"]
        execute(client, auth, attempt_id, "cd no-existe")
        execute(client, auth, attempt_id, "cd no-existe")

        restarted = client.post(f"{MISSIONS_API}/attempts/{attempt_id}/restart", headers=csrf(auth))
        assert restarted.status_code == 200, restarted.text
        body = restarted.json()
        assert body["stats"]["commands_failed"] == 2
        assert body["autonomy"]["errors"] == 2

        execute(client, auth, attempt_id, "cd no-existe")  # 3 errores en total > presupuesto
        _clean_m01_solution(client, auth, attempt_id)
        summary = validate(client, auth, attempt_id).json()["summary"]
        assert summary["adaptive_bonus"]["performance_pct"] == 0.0
        assert _view(client, attempt_id)["autonomy"]["errors"] == 3


# ---------------------------------------------------------------------------
# 3. Peticiones manipuladas por el cliente
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "extra",
    [
        {"command": "pwd", "autonomy": {"pct": 0.05}},
        {"command": "pwd", "assisted": False},
        {"command": "pwd", "errors": 0},
        {"command": "pwd", "commands_success": 999},
    ],
)
def test_execute_rejects_client_sent_autonomy_or_accuracy_fields(extra: dict[str, Any]) -> None:
    with TestClient(build_app()) as client:
        auth, _ = _register(client)
        attempt_id = start(client, auth, M01).json()["attempt_id"]
        response = client.post(
            f"{MISSIONS_API}/attempts/{attempt_id}/execute", json=extra, headers=csrf(auth)
        )
        assert response.status_code == 422
        stats = _view(client, attempt_id)["stats"]
        assert stats["commands_total"] == 0


def test_validate_ignores_client_sent_bonus_fields_and_result_is_unchanged() -> None:
    with TestClient(build_app()) as client:
        auth, _ = _register(client)
        attempt_id = start(client, auth, M01).json()["attempt_id"]
        for _ in range(3):
            execute(client, auth, attempt_id, "cd no-existe")  # sin bonificacion
        _clean_m01_solution(client, auth, attempt_id)
        response = client.post(
            f"{MISSIONS_API}/attempts/{attempt_id}/validate",
            json={"autonomy": {"pct": 0.05, "eligible": True}, "performance_pct": 0.05, "errors": 0},
            headers=csrf(auth),
        )
        assert response.status_code == 200, response.text
        assert response.json()["summary"]["adaptive_bonus"]["performance_pct"] == 0.0
        assert _reward_components(attempt_id)["autonomy"]["pct"] == 0.0


def test_hint_rejects_extra_fields_and_non_boolean_acceptance() -> None:
    with TestClient(build_app()) as client:
        auth, _ = _register(client)
        attempt_id = start(client, auth, M01).json()["attempt_id"]
        path = f"{MISSIONS_API}/attempts/{attempt_id}/hint"
        assert client.post(path, json={"accept_assistance": True, "autonomy": {"pct": 0.05}}, headers=csrf(auth)).status_code == 422
        assert client.post(path, json={"accept_assistance": "true"}, headers=csrf(auth)).status_code == 422
        assert _help_rows(attempt_id) == []


def test_hint_without_acceptance_when_eligible_is_409_and_records_nothing() -> None:
    with TestClient(build_app()) as client:
        auth, _ = _register(client)
        attempt_id = start(client, auth, M01).json()["attempt_id"]
        path = f"{MISSIONS_API}/attempts/{attempt_id}/hint"

        refused = client.post(path, headers=csrf(auth))
        assert refused.status_code == 409
        assert refused.json()["detail"]["code"] == CONFIRMATION_CODE
        explicit = client.post(path, json={"accept_assistance": False}, headers=csrf(auth))
        assert explicit.status_code == 409
        assert explicit.json()["detail"]["code"] == CONFIRMATION_CODE

        assert _help_rows(attempt_id) == []
        view = _view(client, attempt_id)
        assert view["hints_revealed"] == []
        assert view["autonomy"]["eligible"] is True
        assert view["autonomy"]["assisted"] is False


def test_contextual_tutor_without_acceptance_asks_confirmation_and_records_nothing() -> None:
    with TestClient(build_app()) as client:
        auth, _ = _register(client)
        attempt = start(client, auth, M01).json()
        env_id = attempt["environment_id"]

        asked = _ask(client, env_id, auth, PHRASE_CONTEXT)
        assert asked.status_code == 200, asked.text
        body = asked.json()
        assert body["response_type"] == "assistance_confirmation"
        assert body["objective_key"] is None
        assert body["assistance_level"] is None
        assert body["command"] is None
        assert body["can_insert"] is False
        assert _help_rows(attempt["attempt_id"]) == []

        accepted = _ask(client, env_id, auth, PHRASE_CONTEXT, accept=True)
        assert accepted.status_code == 200
        assert accepted.json()["response_type"] == "mission_guidance"
        assert accepted.json()["assistance_level"] == 1
        rows = _help_rows(attempt["attempt_id"])
        assert [row[0] for row in rows] == ["tutor_contextual"]


def test_contextual_tutor_rejects_client_sent_autonomy_fields() -> None:
    with TestClient(build_app()) as client:
        auth, _ = _register(client)
        attempt = start(client, auth, M01).json()
        response = client.post(
            f"{LAB}/sessions/{attempt['environment_id']}/tutor/message",
            json={"message": PHRASE_CONTEXT, "accept_assistance": True, "autonomy_affected": False},
            headers=csrf(auth),
        )
        assert response.status_code == 422
        assert _help_rows(attempt["attempt_id"]) == []


# ---------------------------------------------------------------------------
# 4. Cambio de dispositivo
# ---------------------------------------------------------------------------
def test_second_device_sees_the_same_assistance_and_objective_level() -> None:
    app = build_app()
    with TestClient(app) as device_a:
        auth_a, email = _register(device_a)
        attempt = start(device_a, auth_a, M01).json()
        attempt_id = attempt["attempt_id"]
        env_id = attempt["environment_id"]

        first = _ask(device_a, env_id, auth_a, PHRASE_CONTEXT, accept=True)
        assert first.status_code == 200
        assert first.json()["assistance_level"] == 1

        with TestClient(app) as device_b:
            auth_b = _login(device_b, email)
            active = device_b.get(f"{MISSIONS_API}/active", headers=csrf(auth_b)).json()["attempt"]
            assert active["attempt_id"] == attempt_id
            assert active["autonomy"]["assisted"] is True
            assert active["autonomy"]["eligible"] is False
            assert active["autonomy"]["state"] == "assisted"

            second = _ask(device_b, active["environment_id"], auth_b, PHRASE_CONTEXT, accept=True)
            assert second.status_code == 200
            assert second.json()["assistance_level"] == 2

        third = _ask(device_a, env_id, auth_a, PHRASE_CONTEXT, accept=True)
        assert third.json()["assistance_level"] == 3
        repeated = _ask(device_a, env_id, auth_a, PHRASE_CONTEXT, accept=True)
        assert repeated.json()["assistance_level"] == 3

    rows = [row for row in _help_rows(attempt_id) if row[0] == "tutor_contextual"]
    assert sorted(row[3] for row in rows) == [1, 2, 3]  # un evento por nivel, sin duplicados


def test_second_device_cannot_see_the_assistance_as_a_clean_attempt() -> None:
    app = build_app()
    with TestClient(app) as device_a:
        auth_a, email = _register(device_a)
        attempt_id = start(device_a, auth_a, M01).json()["attempt_id"]
        assert device_a.post(
            f"{MISSIONS_API}/attempts/{attempt_id}/hint",
            json={"accept_assistance": True},
            headers=csrf(auth_a),
        ).status_code == 200
    with TestClient(app) as device_b:
        auth_b = _login(device_b, email)
        active = device_b.get(f"{MISSIONS_API}/active", headers=csrf(auth_b)).json()["attempt"]
        assert active["autonomy"]["assisted"] is True
        _clean_m01_solution(device_b, auth_b, attempt_id)
        summary = validate(device_b, auth_b, attempt_id).json()["summary"]
        assert summary["adaptive_bonus"]["performance_pct"] == 0.0


# ---------------------------------------------------------------------------
# 6. Repeticiones: sin XP, estado "replay" y recompensas inmutables
# ---------------------------------------------------------------------------
def test_replay_pays_nothing_and_previous_rewards_never_change() -> None:
    with TestClient(build_app()) as client:
        auth, _ = _register(client)
        user_id = auth["user"]["id"]
        original = solve(client, auth, M01)
        assert original["summary"]["base_xp"] == M01_BASE_XP
        original_attempt = client.get(f"{MISSIONS_API}/active", headers=csrf(auth)).json()["attempt"]
        assert original_attempt is None  # el intento completado ya no es el activo
        history = client.get(f"{API}/progress/me/history").json()["items"]
        original_id = history[0]["attempt_id"]

        before = _reward_snapshot(user_id)
        replay = start(client, auth, M01)
        assert replay.status_code == 201, replay.text
        replay_id = replay.json()["attempt_id"]
        assert replay.json()["is_replay"] is True
        assert replay.json()["autonomy"]["state"] == "replay"

        # Una pista en la repeticion no pide confirmacion ni cuenta (ya es repeticion).
        hint = client.post(f"{MISSIONS_API}/attempts/{replay_id}/hint", headers=csrf(auth))
        assert hint.status_code == 200
        assert _view(client, replay_id)["autonomy"]["state"] == "replay"

        _clean_m01_solution(client, auth, replay_id)
        done = validate(client, auth, replay_id).json()
        assert done["completed"] is True
        assert done["summary"]["base_xp"] == 0
        assert done["summary"]["bonus_xp"] == 0
        assert done["summary"]["xp_awarded"] == 0

        assert _view(client, replay_id)["autonomy"]["state"] == "replay"
        assert _view(client, original_id)["autonomy"]["state"] in ("earned", "not_earned")
        assert _reward_snapshot(user_id) == before


def test_replay_validate_twice_is_idempotent_and_pays_nothing() -> None:
    with TestClient(build_app()) as client:
        auth, _ = _register(client)
        user_id = auth["user"]["id"]
        solve(client, auth, M01)
        replay_id = start(client, auth, M01).json()["attempt_id"]
        _clean_m01_solution(client, auth, replay_id)
        validate(client, auth, replay_id)
        before = _reward_snapshot(user_id)
        again = validate(client, auth, replay_id)
        assert again.status_code == 200
        assert _reward_snapshot(user_id) == before


# ---------------------------------------------------------------------------
# 7. Regresion del laboratorio libre
# ---------------------------------------------------------------------------
def test_free_lab_mkdir_question_is_answered_without_assistance_or_confirmation() -> None:
    with TestClient(build_app()) as client:
        created = client.post(f"{LAB}/sessions")
        assert created.status_code == 201, created.text
        session_id = created.json()["session_id"]
        headers = {"X-Lab-Token": created.json()["token"]}

        response = client.post(
            f"{LAB}/sessions/{session_id}/tutor/message",
            json={"message": PHRASE_MKDIR},
            headers=headers,
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["assistance"] is None
        assert body["response_type"] != "assistance_confirmation"
        assert body["autonomy_affected"] is False
        assert body["objective_key"] is None
        assert body["assistance_level"] is None
        assert body["status"] == "answered"
        assert "mkdir" in f"{body['message']} {body.get('explanation') or ''}"


def test_free_lab_never_asks_for_mission_confirmation_even_with_mission_phrases() -> None:
    with TestClient(build_app()) as client:
        created = client.post(f"{LAB}/sessions")
        session_id = created.json()["session_id"]
        headers = {"X-Lab-Token": created.json()["token"]}
        for text in (PHRASE_CONTEXT, "Dame todos los comandos para completar esta misión"):
            response = client.post(
                f"{LAB}/sessions/{session_id}/tutor/message",
                json={"message": text},
                headers=headers,
            )
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["response_type"] != "assistance_confirmation"
            assert body["objective_key"] is None
            assert body["assistance_level"] is None
