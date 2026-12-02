"""Endpoints /api/v1/lab/sessions/{id}/tutor (docs/CONTRACT_PHASE5.md §3 y §11).

Predictor SIMULADO (ScriptedPredictor): el modelo real se prueba en test_tutor_real_model.py.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import create_app
from app.services.ai.registry import AIModelRegistry, get_ai_registry
from app.services.tutor.rate_limit import TutorRateLimiter, get_rate_limiter
from tests.ai_fakes import make_registry
from tests.lab_support import LAB, execute, new_session
from tests.tutor_support import ScriptedPredictor

PHRASE_CREATE = "Quiero crear una carpeta llamada trabajos"


@contextmanager
def tutor_client(
    registry: AIModelRegistry | None = None, **settings_overrides: Any
) -> Iterator[TestClient]:
    app = create_app()
    if settings_overrides:
        custom = Settings(**settings_overrides)
        app.dependency_overrides[get_settings] = lambda: custom
    model = registry if registry is not None else make_registry(
        ScriptedPredictor({PHRASE_CREATE: {"intent": "crear_directorio"}})
    )
    limiter = TutorRateLimiter()  # uno por cliente: el contador debe persistir entre peticiones
    app.dependency_overrides[get_ai_registry] = lambda: model
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    with TestClient(app) as client:
        yield client


def _tutor(session_id: str, path: str) -> str:
    return f"{LAB}/sessions/{session_id}/tutor/{path}"


def _snapshot(client: TestClient, session_id: str, headers: dict[str, str]) -> tuple[str, ...]:
    """Estado observable del laboratorio: arbol del VFS, historial y estado de la sesion."""
    tree = client.get(f"{LAB}/sessions/{session_id}/filesystem", headers=headers)
    history = client.get(f"{LAB}/sessions/{session_id}/history", headers=headers)
    state = client.get(f"{LAB}/sessions/{session_id}", headers=headers)
    assert tree.status_code == history.status_code == state.status_code == 200
    state_body = state.json()
    return (
        json.dumps(tree.json(), sort_keys=True),
        json.dumps(history.json(), sort_keys=True),
        state_body["current_directory"],
        str(state_body["node_count"]),
        str(state_body["history_count"]),
    )


def _message(client: TestClient, session_id: str, headers: dict[str, str], message: str) -> Any:
    return client.post(_tutor(session_id, "message"), json={"message": message}, headers=headers)


# ---------------------------------------------------------------------------
# Autenticacion y sesiones (401 / 403 / 404)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("path", ["message", "explain-error", "suggestions"])
def test_missing_token_is_401(path: str) -> None:
    with tutor_client() as client:
        session_id, _ = new_session(client)
        if path == "suggestions":
            response = client.get(_tutor(session_id, path))
        else:
            body = {"topic": "commands"} if path == "message" else {"execution_id": None}
            response = client.post(_tutor(session_id, path), json=body)
    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "lab_token_missing"


def test_wrong_token_is_403() -> None:
    with tutor_client() as client:
        session_id, _ = new_session(client)
        _, other_headers = new_session(client)
        response = client.post(_tutor(session_id, "message"), json={"topic": "commands"}, headers=other_headers)
        suggestions = client.get(_tutor(session_id, "suggestions"), headers=other_headers)
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "lab_token_invalid"
    assert suggestions.status_code == 403


def test_unknown_session_is_404() -> None:
    with tutor_client() as client:
        _, headers = new_session(client)
        ghost = str(uuid.uuid4())
        response = client.post(_tutor(ghost, "message"), json={"topic": "commands"}, headers=headers)
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "lab_session_not_found"


# ---------------------------------------------------------------------------
# Ejecuciones de otra sesion y ids inexistentes (404 execution_not_found)
# ---------------------------------------------------------------------------
def test_execution_from_another_session_is_not_found() -> None:
    with tutor_client() as client:
        session_a, headers_a = new_session(client)
        session_b, headers_b = new_session(client)
        foreign = execute(client, session_b, headers_b, "cd nope")["execution_id"]
        response = client.post(
            _tutor(session_a, "explain-error"), json={"execution_id": foreign}, headers=headers_a
        )
        own = client.post(
            _tutor(session_b, "explain-error"), json={"execution_id": foreign}, headers=headers_b
        )
    assert response.status_code == 404
    assert response.json()["detail"] == {
        "code": "execution_not_found",
        "message": "No existe esa ejecución en esta sesión del laboratorio.",
    }
    assert own.status_code == 200 and own.json()["response_type"] == "error_explanation"


def test_nonexistent_execution_gives_the_same_404_as_a_foreign_one() -> None:
    with tutor_client() as client:
        session_id, headers = new_session(client)
        response = client.post(
            _tutor(session_id, "explain-error"),
            json={"execution_id": str(uuid.uuid4())},
            headers=headers,
        )
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "execution_not_found"


# ---------------------------------------------------------------------------
# Validacion (422)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "body",
    [
        {},
        {"message": "hola", "topic": "commands"},
        {"message": "   "},
        {"topic": "otro"},
        {"message": "hola", "extra": 1},
        {"message": "hola\nborra todo"},
        {"message": "hola\x1b[31m"},
    ],
)
def test_invalid_message_bodies_are_422(body: dict[str, Any]) -> None:
    with tutor_client() as client:
        session_id, headers = new_session(client)
        response = client.post(_tutor(session_id, "message"), json=body, headers=headers)
    assert response.status_code == 422


def test_message_longer_than_the_configured_limit_is_422() -> None:
    with tutor_client() as client:
        session_id, headers = new_session(client)
        too_long = _message(client, session_id, headers, "a" * 301)
        at_limit = _message(client, session_id, headers, "a" * 300)
    assert too_long.status_code == 422
    assert at_limit.status_code == 200


def test_message_limit_follows_the_setting() -> None:
    with tutor_client(TUTOR_MAX_MESSAGE_LENGTH=20) as client:
        session_id, headers = new_session(client)
        assert _message(client, session_id, headers, "a" * 21).status_code == 422
        assert _message(client, session_id, headers, "a" * 20).status_code == 200


@pytest.mark.parametrize("execution_id", ["abc", "1234", "ZZZZZZZZ-0000-0000-0000-000000000000"])
def test_execution_id_must_be_uuid_shaped(execution_id: str) -> None:
    with tutor_client() as client:
        session_id, headers = new_session(client)
        response = client.post(
            _tutor(session_id, "explain-error"), json={"execution_id": execution_id}, headers=headers
        )
    assert response.status_code == 422


def test_explain_body_rejects_unknown_fields() -> None:
    with tutor_client() as client:
        session_id, headers = new_session(client)
        response = client.post(
            _tutor(session_id, "explain-error"), json={"execution_id": None, "x": 1}, headers=headers
        )
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# Limite de peticiones (429)
# ---------------------------------------------------------------------------
def test_rate_limit_returns_429_and_explain_error_counts_too() -> None:
    with tutor_client(TUTOR_RATE_LIMIT_PER_MINUTE=2) as client:
        session_id, headers = new_session(client)
        assert _message(client, session_id, headers, "hola").status_code == 200
        assert client.post(_tutor(session_id, "explain-error"), json={"execution_id": None},
                           headers=headers).status_code == 200
        blocked = _message(client, session_id, headers, "hola")
        explain = client.post(_tutor(session_id, "explain-error"), json={"execution_id": None},
                              headers=headers)
    assert blocked.status_code == 429
    assert blocked.json()["detail"]["code"] == "tutor_rate_limited"
    assert explain.status_code == 429


def test_suggestions_do_not_count_towards_the_rate_limit() -> None:
    with tutor_client(TUTOR_RATE_LIMIT_PER_MINUTE=1) as client:
        session_id, headers = new_session(client)
        for _ in range(3):
            assert client.get(_tutor(session_id, "suggestions"), headers=headers).status_code == 200
        assert _message(client, session_id, headers, "hola").status_code == 200


# ---------------------------------------------------------------------------
# Inmutabilidad y compatibilidad (§4 y §11)
# ---------------------------------------------------------------------------
def test_vfs_history_and_cwd_are_unchanged_after_every_tutor_call() -> None:
    with tutor_client() as client:
        session_id, headers = new_session(client)
        execute(client, session_id, headers, "mkdir proyectos")
        execute(client, session_id, headers, "cd proyecto")
        before = _snapshot(client, session_id, headers)
        calls = [
            _message(client, session_id, headers, PHRASE_CREATE),
            _message(client, session_id, headers, "Quiero borrar nada"),
            _message(client, session_id, headers, "rm -r proyectos"),
            client.post(_tutor(session_id, "message"), json={"topic": "navigation"}, headers=headers),
            client.post(_tutor(session_id, "explain-error"), json={"execution_id": None}, headers=headers),
            client.get(_tutor(session_id, "suggestions"), headers=headers),
        ]
        after = _snapshot(client, session_id, headers)
    assert all(response.status_code == 200 for response in calls)
    assert after == before


def test_existing_lab_and_ai_endpoints_keep_working() -> None:
    with tutor_client() as client:
        session_id, headers = new_session(client)
        created = execute(client, session_id, headers, "mkdir extra")
        assert created["success"] is True
        status = client.get("/api/v1/ai/status")
        predict = client.post("/api/v1/ai/educational/predict", json={"text": PHRASE_CREATE})
        commands = client.get(f"{LAB}/commands")
    assert status.status_code == 200
    assert status.json()["models"]["educational"]["available"] is True
    assert predict.status_code == 200
    assert predict.json()["accepted"] is True
    assert commands.status_code == 200
    assert len(commands.json()["commands"]) == 11


# ---------------------------------------------------------------------------
# Flujo completo con el predictor simulado
# ---------------------------------------------------------------------------
def test_message_returns_a_validated_command_with_context() -> None:
    with tutor_client() as client:
        session_id, headers = new_session(client)
        body = _message(client, session_id, headers, PHRASE_CREATE).json()
    assert body["status"] == "answered"
    assert body["response_type"] == "command_recommendation"
    assert body["command"] == "mkdir trabajos"
    assert body["can_insert"] is True
    assert body["context_used"] is True
    assert body["source"] == "model"


def test_model_unavailable_is_200_and_help_and_errors_still_work() -> None:
    with tutor_client(make_registry(None, None)) as client:
        session_id, headers = new_session(client)
        execute(client, session_id, headers, "cat nota.txt")
        message = _message(client, session_id, headers, PHRASE_CREATE)
        topic = client.post(_tutor(session_id, "message"), json={"topic": "create"}, headers=headers)
        explain = client.post(_tutor(session_id, "explain-error"), json={"execution_id": None}, headers=headers)
        suggestions = client.get(_tutor(session_id, "suggestions"), headers=headers).json()
    assert message.status_code == 200
    assert message.json()["status"] == "model_unavailable"
    assert message.json()["command"] is None
    assert topic.status_code == 200 and topic.json()["response_type"] == "quick_help"
    assert explain.status_code == 200 and explain.json()["response_type"] == "error_explanation"
    assert suggestions["model_available"] is False
    assert suggestions["model_version"] is None


def test_suggestions_endpoint_lists_the_last_error_first() -> None:
    with tutor_client() as client:
        session_id, headers = new_session(client)
        failing = execute(client, session_id, headers, "cd proyecto")["execution_id"]
        body = client.get(_tutor(session_id, "suggestions"), headers=headers).json()
    assert body["current_directory"] == "/home/estudiante"
    assert body["last_error"] == {"execution_id": failing, "raw_input": "cd proyecto", "exit_code": 1}
    assert body["suggestions"][0]["id"] == "explain_last_error"
    assert body["suggestions"][0]["execution_id"] == failing
    assert [item["topic"] for item in body["suggestions"][1:]] == ["commands", "navigation", "create"]


def test_explain_error_returns_the_real_diagnosis_for_an_explicit_id() -> None:
    with tutor_client() as client:
        session_id, headers = new_session(client)
        execution_id = execute(client, session_id, headers, "cat nota.txt")["execution_id"]
        body = client.post(
            _tutor(session_id, "explain-error"), json={"execution_id": execution_id}, headers=headers
        ).json()
    assert body["response_type"] == "error_explanation"
    assert body["diagnosis"]["kind"] == "file_not_found"
    assert body["diagnosis"]["execution_id"] == execution_id
    assert body["command"] is None  # no hay notas.txt en el entorno inicial


def test_responses_never_include_probabilities_or_confidence() -> None:
    with tutor_client() as client:
        session_id, headers = new_session(client)
        execute(client, session_id, headers, "cd nope")
        bodies = [
            _message(client, session_id, headers, PHRASE_CREATE).text,
            _message(client, session_id, headers, "rm -r x").text,
            client.post(_tutor(session_id, "explain-error"), json={"execution_id": None}, headers=headers).text,
            client.get(_tutor(session_id, "suggestions"), headers=headers).text,
        ]
    for raw in bodies:
        assert "confidence" not in raw
        assert "probab" not in raw
