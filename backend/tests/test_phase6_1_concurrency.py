"""QA de concurrencia de la Fase 6.1 (docs/CONTRACT_PHASE6_1.md §6).

Hilos reales con un TestClient propio por hilo (cada uno con su propia sesion de cookies) contra
la base SQLite de fichero de la suite. Un ``threading.Barrier`` alinea las peticiones.
Las pruebas de intercalado deterministas fuerzan el orden entre lectura y registro.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.api.v1.endpoints import tutor as tutor_endpoint
from app.database import session as db_session
from app.models.adaptive import AdaptiveReward
from app.models.mission import MissionAttempt, MissionHelpEvent
from app.models.progress import XpTransaction
from app.services.auth.rate_limit import reset_rate_limits
from app.services.lab.limits import utc_now
from app.services.missions.rate_limit import get_start_rate_limiter
from app.services.progress import help_events as help_events_module
from tests.missions_support import MISSIONS_API, csrf, execute, start, validate
from tests.progress_support import open_db
from tests.test_phase6_1_http_adversarial import (
    _clean_m01_solution,
    _help_rows,
    _login,
    _register,
    _view,
    build_app,
)
from tests.lab_support import LAB  # noqa: E402

M01 = "m01-primera-terminal"
ITERATIONS = 20
PHRASE_CONTEXT = "¿Qué comando necesito para cumplir el primer objetivo?"
ATTEMPT_NOT_ACTIVE = "attempt_not_active"
CONFIRMATION = "assistance_confirmation_required"


@pytest.fixture(autouse=True)
def _fresh_limits() -> Iterator[None]:
    reset_rate_limits()
    get_start_rate_limiter().reset()
    yield
    reset_rate_limits()
    get_start_rate_limiter().reset()


def _race(app: FastAPI, email: str, actions: list[Callable[[TestClient, dict[str, Any]], Any]]) -> list[Any]:
    """Ejecuta cada accion en su propio hilo y cliente (ya autenticado), alineadas por una barrera."""
    barrier = threading.Barrier(len(actions))
    results: list[Any] = [None] * len(actions)
    errors: list[BaseException] = []

    def worker(index: int, action: Callable[[TestClient, dict[str, Any]], Any]) -> None:
        try:
            with TestClient(app) as client:
                auth = _login(client, email)
                barrier.wait(timeout=30)
                results[index] = action(client, auth)
        except BaseException as exc:  # noqa: BLE001 - se reporta en el hilo principal
            errors.append(exc)
            barrier.abort()

    threads = [threading.Thread(target=worker, args=(i, a)) for i, a in enumerate(actions)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=120)
    assert not errors, errors
    assert all(not thread.is_alive() for thread in threads)
    return results


def _contextual(env_id: str, accept: bool) -> Callable[[TestClient, dict[str, Any]], Any]:
    def action(client: TestClient, auth: dict[str, Any]) -> Any:
        return client.post(
            f"{LAB}/sessions/{env_id}/tutor/message",
            json={"message": PHRASE_CONTEXT, "accept_assistance": accept},
            headers=csrf(auth),
        )

    return action


def _hint(attempt_id: str) -> Callable[[TestClient, dict[str, Any]], Any]:
    def action(client: TestClient, auth: dict[str, Any]) -> Any:
        return client.post(
            f"{MISSIONS_API}/attempts/{attempt_id}/hint",
            json={"accept_assistance": True},
            headers=csrf(auth),
        )

    return action


def _validate(attempt_id: str) -> Callable[[TestClient, dict[str, Any]], Any]:
    def action(client: TestClient, auth: dict[str, Any]) -> Any:
        return validate(client, auth, attempt_id)

    return action


def _new_user_with_attempt(app: FastAPI) -> tuple[str, str, str, dict[str, Any]]:
    """Usuario nuevo con un intento activo de m01. Devuelve (email, attempt_id, env_id, cabecera)."""
    with TestClient(app) as client:
        auth, email = _register(client)
        attempt = start(client, auth, M01).json()
        return email, attempt["attempt_id"], attempt["environment_id"], auth


def _solve_in_new_client(app: FastAPI, email: str, attempt_id: str) -> None:
    """Completa los objetivos de m01 desde un cliente nuevo y autenticado (las cookies no sobreviven)."""
    with TestClient(app) as client:
        auth = _login(client, email)
        _clean_m01_solution(client, auth, attempt_id)


def _contextual_rows(attempt_id: str) -> list[tuple[str | None, int | None]]:
    return sorted(
        (row[2], row[3]) for row in _help_rows(attempt_id) if row[0] == "tutor_contextual"
    )


# ---------------------------------------------------------------------------
# (a) dos contextuales aceptadas simultaneas para el mismo objetivo
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("iteration", range(5))
def test_two_simultaneous_accepted_contextual_requests_record_one_level_event(iteration: int) -> None:
    app = build_app()
    reset_rate_limits()
    email, attempt_id, env_id, _ = _new_user_with_attempt(app)

    first, second = _race(app, email, [_contextual(env_id, True), _contextual(env_id, True)])

    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    # Solapadas: ambas calculan el nivel 1 y una pierde el registro ('duplicate').
    # Serializadas: la segunda avanza al nivel 2 (progresion normal). Un evento por nivel en ambos casos.
    levels = sorted(response.json()["assistance_level"] for response in (first, second))
    assert levels in ([1, 1], [1, 2]), levels
    rows = _contextual_rows(attempt_id)
    assert [level for _, level in rows] == sorted(set(level for _, level in rows)), rows
    assert [level for _, level in rows] in ([1], [1, 2]), rows
    assert all(objective is not None for objective, _ in rows)  # el evento lleva la clave del objetivo
    assert {objective for objective, _ in rows} == {rows[0][0]}  # mismo objetivo


# ---------------------------------------------------------------------------
# (b) pistas aceptadas simultaneas: un evento por nivel
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("iteration", range(5))
def test_duplicate_hint_accepts_produce_one_event_per_level(iteration: int) -> None:
    app = build_app()
    reset_rate_limits()
    email, attempt_id, _, _ = _new_user_with_attempt(app)

    responses = _race(app, email, [_hint(attempt_id), _hint(attempt_id)])

    # Cada peticion pide "la siguiente pista". Si la segunda se serializa tras la primera, revela
    # el nivel 2 (comportamiento de diseño, igual que dos pistas seguidas); si se solapan, el
    # perdedor recibe 'duplicate' y devuelve el nivel 1 ya registrado. En ambos casos: un evento
    # por nivel y nunca un nivel repetido.
    for response in responses:
        assert response.status_code == 200, response.text
        levels = [item["level"] for item in response.json()["hints_revealed"]]
        assert levels in ([1], [1, 2]), levels
    hint_levels = [row[1] for row in _help_rows(attempt_id) if row[0] == "hint"]
    assert hint_levels in ([1], [1, 2]), hint_levels
    assert len(hint_levels) == len(set(hint_levels))


# ---------------------------------------------------------------------------
# (c) pista aceptada simultanea con la validacion que completa la mision
# ---------------------------------------------------------------------------
def test_assistance_racing_with_completion_never_delivers_guidance_and_keeps_the_bonus() -> None:
    """Invariante: si la pista se entrego (200 y evento), la autonomia debe ser 0 (nunca 5 %)."""
    app = build_app()
    outcomes: dict[str, int] = {"hint_200_no_bonus": 0, "hint_409_bonus": 0, "hint_409_no_bonus": 0, "hint_200_bonus": 0}
    for _ in range(ITERATIONS):
        reset_rate_limits()
        get_start_rate_limiter().reset()
        email, attempt_id, _, _ = _new_user_with_attempt(app)
        _solve_in_new_client(app, email, attempt_id)

        hint_response, validation = _race(app, email, [_hint(attempt_id), _validate(attempt_id)])

        assert validation.status_code == 200, validation.text
        assert validation.json()["completed"] is True
        pct = validation.json()["summary"]["adaptive_bonus"]["performance_pct"]
        delivered = hint_response.status_code == 200
        recorded = any(row[0] == "hint" for row in _help_rows(attempt_id))
        if delivered:
            assert hint_response.json()["hints_revealed"], "la pista entregada debe tener contenido"
            assert recorded, "pista entregada sin evento registrado"
            assert pct == 0.0, "pista entregada y bonificacion de autonomia concedida a la vez"
            outcomes["hint_200_no_bonus" if pct == 0.0 else "hint_200_bonus"] += 1
        else:
            assert hint_response.status_code == 409, hint_response.text
            assert hint_response.json()["detail"]["code"] == ATTEMPT_NOT_ACTIVE
            assert not recorded, "respuesta 409 pero se registro la pista"
            outcomes["hint_409_bonus" if pct > 0 else "hint_409_no_bonus"] += 1
    # Cada iteracion cumple el invariante; el recuento queda en el informe.
    assert sum(outcomes.values()) == ITERATIONS


# ---------------------------------------------------------------------------
# (d) validaciones simultaneas: una sola recompensa
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("iteration", range(5))
def test_simultaneous_validates_grant_the_reward_exactly_once(iteration: int) -> None:
    app = build_app()
    reset_rate_limits()
    get_start_rate_limiter().reset()
    email, attempt_id, _, _ = _new_user_with_attempt(app)
    _solve_in_new_client(app, email, attempt_id)
    with open_db() as db:
        user_id = db.scalar(select(MissionAttempt.user_id).where(MissionAttempt.id == attempt_id))

    first, second = _race(app, email, [_validate(attempt_id), _validate(attempt_id)])

    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert first.json()["completed"] and second.json()["completed"]
    already = sorted([first.json()["already_completed"], second.json()["already_completed"]])
    assert already == [False, True]

    with open_db() as db:
        mission_rows = db.scalars(
            select(XpTransaction).where(
                XpTransaction.attempt_id == attempt_id, XpTransaction.reason == "mission_completion"
            )
        ).all()
        assert len(mission_rows) == 1
        assert sum(row.amount for row in mission_rows) == 100
        reward_rows = db.scalars(
            select(AdaptiveReward).where(AdaptiveReward.attempt_id == attempt_id)
        ).all()
        assert len(reward_rows) <= 1
        user_rows = db.scalars(
            select(XpTransaction).where(XpTransaction.user_id == user_id)
        ).all()
        assert sum(row.amount for row in user_rows if row.reason == "mission_completion") == 100


# ---------------------------------------------------------------------------
# (e) peticiones tras completar o abandonar
# ---------------------------------------------------------------------------
def test_hint_after_completion_is_409_attempt_not_active_and_records_nothing() -> None:
    app = build_app()
    with TestClient(app) as client:
        auth, _ = _register(client)
        attempt_id = start(client, auth, M01).json()["attempt_id"]
        _clean_m01_solution(client, auth, attempt_id)
        assert validate(client, auth, attempt_id).json()["completed"] is True
        before = _help_rows(attempt_id)
        response = client.post(
            f"{MISSIONS_API}/attempts/{attempt_id}/hint",
            json={"accept_assistance": True},
            headers=csrf(auth),
        )
        assert response.status_code == 409
        assert response.json()["detail"]["code"] == ATTEMPT_NOT_ACTIVE
        assert _help_rows(attempt_id) == before


def test_hint_after_abandon_is_409_attempt_not_active_and_records_nothing() -> None:
    app = build_app()
    with TestClient(app) as client:
        auth, _ = _register(client)
        attempt_id = start(client, auth, M01).json()["attempt_id"]
        assert client.post(f"{MISSIONS_API}/attempts/{attempt_id}/abandon", headers=csrf(auth)).status_code == 200
        response = client.post(
            f"{MISSIONS_API}/attempts/{attempt_id}/hint",
            json={"accept_assistance": True},
            headers=csrf(auth),
        )
        assert response.status_code == 409
        assert response.json()["detail"]["code"] == ATTEMPT_NOT_ACTIVE
        assert _help_rows(attempt_id) == []


def test_tutor_contextual_after_abandon_never_delivers_guidance_or_records_an_event() -> None:
    """Invariante de seguridad: tras abandonar no hay orientacion ni evento (sea cual sea el codigo)."""
    app = build_app()
    with TestClient(app) as client:
        auth, _ = _register(client)
        attempt = start(client, auth, M01).json()
        assert client.post(f"{MISSIONS_API}/attempts/{attempt['attempt_id']}/abandon", headers=csrf(auth)).status_code == 200
        response = client.post(
            f"{LAB}/sessions/{attempt['environment_id']}/tutor/message",
            json={"message": PHRASE_CONTEXT, "accept_assistance": True},
            headers=csrf(auth),
        )
        assert response.status_code in (200, 404, 409), response.text
        if response.status_code == 200:
            assert response.json()["response_type"] != "mission_guidance"
            assert response.json()["objective_key"] is None
        assert _contextual_rows(attempt["attempt_id"]) == []


# Decision del arquitecto (contrato §6): al abandonar o completar, el entorno de mision se
# archiva y deja de estar autorizado, asi que el tutor responde 404 lab_session_not_found
# antes de llegar al registro. El 409 attempt_not_active cubre la carrera con el intento activo.
def test_tutor_contextual_after_abandon_is_rejected_as_archived_environment() -> None:
    app = build_app()
    with TestClient(app) as client:
        auth, _ = _register(client)
        attempt = start(client, auth, M01).json()
        client.post(f"{MISSIONS_API}/attempts/{attempt['attempt_id']}/abandon", headers=csrf(auth))
        response = client.post(
            f"{LAB}/sessions/{attempt['environment_id']}/tutor/message",
            json={"message": PHRASE_CONTEXT, "accept_assistance": True},
            headers=csrf(auth),
        )
        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "lab_session_not_found"


def test_tutor_contextual_after_completion_never_delivers_guidance_or_records_an_event() -> None:
    app = build_app()
    with TestClient(app) as client:
        auth, _ = _register(client)
        attempt = start(client, auth, M01).json()
        _clean_m01_solution(client, auth, attempt["attempt_id"])
        assert validate(client, auth, attempt["attempt_id"]).json()["completed"] is True
        response = client.post(
            f"{LAB}/sessions/{attempt['environment_id']}/tutor/message",
            json={"message": PHRASE_CONTEXT, "accept_assistance": True},
            headers=csrf(auth),
        )
        assert response.status_code in (200, 404, 409), response.text
        if response.status_code == 200:
            assert response.json()["response_type"] != "mission_guidance"
        assert _contextual_rows(attempt["attempt_id"]) == []


def test_tutor_contextual_after_completion_is_rejected_as_archived_environment() -> None:
    app = build_app()
    with TestClient(app) as client:
        auth, _ = _register(client)
        attempt = start(client, auth, M01).json()
        _clean_m01_solution(client, auth, attempt["attempt_id"])
        assert validate(client, auth, attempt["attempt_id"]).json()["completed"] is True
        response = client.post(
            f"{LAB}/sessions/{attempt['environment_id']}/tutor/message",
            json={"message": PHRASE_CONTEXT, "accept_assistance": True},
            headers=csrf(auth),
        )
        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "lab_session_not_found"


# ---------------------------------------------------------------------------
# Intercalados deterministas del registro (§6, rama "inactive")
# ---------------------------------------------------------------------------
def _complete_in_database(attempt_id: str) -> None:
    """Simula una validacion que se confirma justo entre la lectura y el registro."""
    with db_session.SessionLocal() as db:
        db.execute(
            update(MissionAttempt)
            .where(MissionAttempt.id == attempt_id, MissionAttempt.status == "active")
            .values(status="completed", ended_at=utc_now())
            .execution_options(synchronize_session=False)
        )
        db.commit()


def test_tutor_claim_that_finds_the_attempt_completed_returns_409_and_no_guidance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_claim = tutor_endpoint.claim_assistance
    app = build_app()
    with TestClient(app) as client:
        auth, _ = _register(client)
        attempt = start(client, auth, M01).json()
        attempt_id = attempt["attempt_id"]

        def completing_claim(db: Any, attempt_id_arg: str, kind: str, **kwargs: Any) -> str:
            _complete_in_database(attempt_id_arg)
            return real_claim(db, attempt_id_arg, kind, **kwargs)

        monkeypatch.setattr(tutor_endpoint, "claim_assistance", completing_claim)
        response = client.post(
            f"{LAB}/sessions/{attempt['environment_id']}/tutor/message",
            json={"message": PHRASE_CONTEXT, "accept_assistance": True},
            headers=csrf(auth),
        )
        assert response.status_code == 409, response.text
        assert response.json()["detail"]["code"] == ATTEMPT_NOT_ACTIVE
        assert _contextual_rows(attempt_id) == []


def test_hint_claim_that_finds_the_attempt_completed_returns_409_and_no_hint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_claim = help_events_module.claim_assistance
    app = build_app()
    with TestClient(app) as client:
        auth, _ = _register(client)
        attempt_id = start(client, auth, M01).json()["attempt_id"]

        def completing_claim(db: Any, attempt_id_arg: str, kind: str, **kwargs: Any) -> str:
            _complete_in_database(attempt_id_arg)
            return real_claim(db, attempt_id_arg, kind, **kwargs)

        monkeypatch.setattr(help_events_module, "claim_assistance", completing_claim)
        response = client.post(
            f"{MISSIONS_API}/attempts/{attempt_id}/hint",
            json={"accept_assistance": True},
            headers=csrf(auth),
        )
        assert response.status_code == 409, response.text
        assert response.json()["detail"]["code"] == ATTEMPT_NOT_ACTIVE
        assert [row for row in _help_rows(attempt_id) if row[0] == "hint"] == []
        assert _view(client, attempt_id)["hints_revealed"] == []
