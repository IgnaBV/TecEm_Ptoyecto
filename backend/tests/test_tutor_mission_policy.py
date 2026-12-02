"""Tutor en modo misión y registro de ayuda (docs/CONTRACT_PHASE6.md §2.3 y §9)."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import get_settings
from app.database import session as db_session
from app.models.mission import MissionHelpEvent
from app.services.lab import engine, session_service
from app.services.lab.limits import LabLimits
from app.services.progress.help_events import record_help
from app.services.tutor import responses
from app.services.tutor.service import (
    FREE_POLICY,
    MISSION_POLICY,
    MISSION_RECOMMENDATION_MESSAGE,
    TutorService,
    redact_full_commands,
)
from tests.lab_support import LAB, new_session
from tests.progress_support import make_attempt, open_db
from tests.test_tutor_api import PHRASE_CREATE, tutor_client

API = "/api/v1"
PASSWORD = "frase de paso segura 2026"
MISSION_NOTE = (
    "Durante una misión el tutor te orienta, pero no escribe la orden completa. "
    "Usa la sintaxis y las pistas."
)
FREE_RECOMMENDATION_MESSAGE = "Puedes usar esta orden. Revísala antes de ejecutarla."


def _register(client: TestClient) -> dict[str, Any]:
    tag = uuid.uuid4().hex[:10]
    response = client.post(
        f"{API}/auth/register",
        json={
            "display_name": "Alumno de tutor",
            "username": f"tutor{tag}",
            "email": f"tutor{tag}@example.com",
            "password": PASSWORD,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _csrf(auth: dict[str, Any]) -> dict[str, str]:
    return {"X-CSRF-Token": auth["csrf_token"]}


def _mission_env(user_id: int, *, status: str = "active") -> tuple[str, str]:
    """Entorno de mision con su intento. Devuelve ``(env_id, attempt_id)``."""
    limits = LabLimits.from_settings(get_settings())
    with open_db() as db:
        env = session_service.create_environment(db, limits, user_id=user_id, kind="mission")
        db.flush()
        attempt = make_attempt(
            db, user_id, "m01-primera-terminal", status=status, lab_session_id=env.id
        )
        db.commit()
        return env.id, attempt.id


def _help_kinds(attempt_id: str) -> list[str]:
    with db_session.SessionLocal() as db:
        rows = db.scalars(
            select(MissionHelpEvent.kind).where(MissionHelpEvent.attempt_id == attempt_id)
        ).all()
        return sorted(rows)


def _message(client: TestClient, env_id: str, auth: dict[str, Any], text: str) -> Any:
    return client.post(f"{LAB}/sessions/{env_id}/tutor/message", json={"message": text}, headers=_csrf(auth))


def test_mission_answer_has_no_command_or_example_and_one_note() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, _ = _mission_env(auth["user"]["id"])
        body = _message(client, env_id, auth, PHRASE_CREATE).json()
        assert body["command"] is None
        assert body["example"] is None
        assert body["can_insert"] is False
        assert body["notes"].count(MISSION_NOTE) == 1


def test_mission_topic_has_no_example() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, _ = _mission_env(auth["user"]["id"])
        body = client.post(
            f"{LAB}/sessions/{env_id}/tutor/message", json={"topic": "create"}, headers=_csrf(auth)
        ).json()
        assert body["example"] is None
        assert body["command"] is None
        assert MISSION_NOTE in body["notes"]


def test_mission_explain_error_has_no_command() -> None:
    limits = LabLimits.from_settings(get_settings())
    with tutor_client() as client:
        auth = _register(client)
        env_id, _ = _mission_env(auth["user"]["id"])
        with open_db() as db:
            engine.execute(db, env_id, "cat no_existe.txt", limits)
        body = client.post(
            f"{LAB}/sessions/{env_id}/tutor/explain-error", json={}, headers=_csrf(auth)
        )
        assert body.status_code == 200, body.text
        data = body.json()
        assert data["command"] is None
        assert data["example"] is None
        assert MISSION_NOTE in data["notes"]


def test_free_personal_lab_keeps_command() -> None:
    with tutor_client() as client:
        auth = _register(client)
        personal = client.post(f"{LAB}/me", headers=_csrf(auth))
        assert personal.status_code == 201, personal.text
        env_id = personal.json()["session_id"]
        body = _message(client, env_id, auth, PHRASE_CREATE).json()
        assert body["command"] is not None
        assert MISSION_NOTE not in body["notes"]


def test_free_guest_lab_keeps_command() -> None:
    with tutor_client() as client:
        session_id, headers = new_session(client)
        response = client.post(
            f"{LAB}/sessions/{session_id}/tutor/message",
            json={"message": PHRASE_CREATE},
            headers=headers,
        )
        assert response.status_code == 200
        assert response.json()["command"] is not None


def test_help_is_recorded_for_active_mission_attempt() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, attempt_id = _mission_env(auth["user"]["id"])
        assert _message(client, env_id, auth, PHRASE_CREATE).status_code == 200
        assert client.post(
            f"{LAB}/sessions/{env_id}/tutor/message", json={"topic": "commands"}, headers=_csrf(auth)
        ).status_code == 200
        assert client.post(
            f"{LAB}/sessions/{env_id}/tutor/explain-error", json={}, headers=_csrf(auth)
        ).status_code == 200
        assert _help_kinds(attempt_id) == ["tutor_explain_error", "tutor_message", "tutor_topic"]


def test_suggestions_are_not_recorded() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, attempt_id = _mission_env(auth["user"]["id"])
        response = client.get(f"{LAB}/sessions/{env_id}/tutor/suggestions", headers=_csrf(auth))
        assert response.status_code == 200
        assert _help_kinds(attempt_id) == []


def test_help_is_not_recorded_for_finished_attempt() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, attempt_id = _mission_env(auth["user"]["id"], status="completed")
        assert _message(client, env_id, auth, PHRASE_CREATE).status_code == 200
        assert _help_kinds(attempt_id) == []


def test_record_help_ignores_free_and_orphan_environments() -> None:
    limits = LabLimits.from_settings(get_settings())
    with open_db() as db:
        from tests.progress_support import make_user

        user = make_user(db)
        personal = session_service.create_environment(db, limits, user_id=user.id, kind="lab")
        db.commit()
        assert record_help(db, personal, "tutor_message") is False
        orphan = session_service.create_environment(db, limits, user_id=user.id, kind="mission")
        db.commit()
        assert record_help(db, orphan, "tutor_message") is False


def test_extra_field_in_request_is_rejected() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, attempt_id = _mission_env(auth["user"]["id"])
        response = client.post(
            f"{LAB}/sessions/{env_id}/tutor/message",
            json={"topic": "commands", "policy": "free"},
            headers=_csrf(auth),
        )
        assert response.status_code == 422
        assert _help_kinds(attempt_id) == []


def test_policy_trims_and_notes_only_once() -> None:
    from app.services.lab.limits import LabLimits as Limits
    from app.services.tutor import responses

    limits = Limits()
    full = responses.quick_help("create", [], limits)
    assert full.example is not None
    free = TutorService(FREE_POLICY)._apply_policy(full)
    assert free.example == full.example
    assert MISSION_NOTE not in free.notes

    service = TutorService(MISSION_POLICY)
    once = service._apply_policy(full)
    twice = service._apply_policy(once)
    assert once.example is None and once.command is None
    assert twice.notes.count(MISSION_NOTE) == 1
    assert twice.syntax == full.syntax
    assert twice.explanation == full.explanation


def test_mission_recommendation_message_drops_ready_to_run_wording() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, _ = _mission_env(auth["user"]["id"])
        body = _message(client, env_id, auth, PHRASE_CREATE).json()
        assert body["response_type"] == "command_recommendation"
        assert body["message"] == MISSION_RECOMMENDATION_MESSAGE
        assert "Puedes usar esta orden" not in body["message"]


def test_free_recommendation_message_is_unchanged() -> None:
    with tutor_client() as client:
        auth = _register(client)
        personal = client.post(f"{LAB}/me", headers=_csrf(auth))
        assert personal.status_code == 201, personal.text
        env_id = personal.json()["session_id"]
        body = _message(client, env_id, auth, PHRASE_CREATE).json()
        assert body["response_type"] == "command_recommendation"
        assert body["message"] == FREE_RECOMMENDATION_MESSAGE


def _clarification_with_full_commands() -> Any:
    return responses.make(
        status="clarification_required",
        response_type="clarification",
        source="rules",
        title="Aclaración",
        message="¿Quisiste decir `cd documentos`?",
        explanation="Usa `ls` para ver la carpeta.",
        notes=["Prueba `cp notas.txt copia.txt` o `cp ORIGEN DESTINO`."],
        warnings=["Revisa `mv a.txt b.txt` antes de continuar."],
    )


def test_mission_policy_redacts_full_commands_in_text_fields() -> None:
    full = _clarification_with_full_commands()
    mission = TutorService(MISSION_POLICY)._apply_policy(full)
    assert mission.message == "¿Quisiste decir `cd`?"
    assert mission.explanation == "Usa `ls` para ver la carpeta."
    assert mission.notes[0] == "Prueba `cp` o `cp ORIGEN DESTINO`."
    assert mission.warnings == ["Revisa `mv` antes de continuar."]


def test_free_policy_keeps_full_commands_in_text_fields() -> None:
    full = _clarification_with_full_commands()
    free = TutorService(FREE_POLICY)._apply_policy(full)
    assert free.message == full.message
    assert free.explanation == full.explanation
    assert free.notes == full.notes
    assert free.warnings == full.warnings


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("¿Quisiste decir `cd documentos`?", "¿Quisiste decir `cd`?"),
        ("Prueba `cp notas.txt copia.txt`.", "Prueba `cp`."),
        ("Usa `cp ORIGEN DESTINO`", "Usa `cp ORIGEN DESTINO`"),
        ("Usa `mkdir NOMBRE`", "Usa `mkdir NOMBRE`"),
        ("Escribe `ls`", "Escribe `ls`"),
        ("Escribe `cd ..`", "Escribe `cd ..`"),
        ("`cd documentos` y `mv a.txt b.txt`", "`cd` y `mv`"),
        ("Sin comillas: cd documentos", "Sin comillas: cd documentos"),
        ("Comando inventado `foo bar`", "Comando inventado `foo bar`"),
        ("", ""),
    ],
)
def test_redact_full_commands_cases(text: str, expected: str) -> None:
    assert redact_full_commands(text) == expected
