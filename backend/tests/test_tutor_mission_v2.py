"""Tutor en misiones, version 2 (docs/CONTRACT_PHASE6_1.md §1, §2, §4, §5 y §6).

Predictor SIMULADO (ScriptedPredictor). Las ayudas penalizables se registran en el endpoint
con claim_assistance; aqui se comprueban los efectos end-to-end y las reglas puras.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import get_settings
from app.database import session as db_session
from app.models.mission import MissionAttempt, MissionHelpEvent
from app.services.auth.rate_limit import reset_rate_limits
from app.services.lab import engine, session_service
from app.services.lab.commands import COMMAND_REGISTRY
from app.services.lab.limits import LabLimits
from app.services.missions.catalog import MISSIONS, get_mission
from app.services.missions.environment import build_mission_filesystem
from app.services.progress import help_events
from app.services.tutor import responses
from app.services.tutor.assistance import choose_objective, classify_assistance, resolve_path
from app.services.tutor.mission_context import _objective_view
from app.services.tutor.service import TutorService
from tests.ai_fakes import make_registry
from tests.lab_support import LAB
from tests.missions_support import MISSIONS_API
from tests.progress_support import add_help, make_attempt, open_db
from tests.test_tutor_api import tutor_client
from tests.test_tutor_mission_assistance import (
    M06,
    _csrf,
    _help_kinds,
    _register,
    _spec_ctx,
)
from tests.tutor_support import ScriptedPredictor

PROYECTOS = "/home/estudiante/proyectos"
NOTAS = "/home/estudiante/proyectos/notas.txt"
CONTEXT = "¿Qué comando necesito para cumplir el primer objetivo?"
SECOND = "¿Y qué hago con el segundo objetivo?"
FIRST = CONTEXT


@pytest.fixture(autouse=True)
def _fresh_rate_limits() -> Iterator[None]:
    reset_rate_limits()
    yield
    reset_rate_limits()


def _env(user_id: int, mission_id: str = M06) -> tuple[str, str]:
    """Entorno de mision y su intento activo (actividad reciente, sin caducar)."""
    limits = LabLimits.from_settings(get_settings())
    spec = get_mission(mission_id)
    assert spec is not None
    with open_db() as db:
        env = session_service.create_environment(
            db, limits, user_id=user_id, kind="mission", builder=build_mission_filesystem(spec)
        )
        db.flush()
        now = datetime.now(UTC)
        attempt = make_attempt(
            db, user_id, mission_id, status="active", lab_session_id=env.id,
            started_at=now, last_activity_at=now,
        )
        db.commit()
        return env.id, attempt.id


def _ask(client: TestClient, env_id: str, auth: dict[str, Any], text: str, accept: bool | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"message": text}
    if accept is not None:
        body["accept_assistance"] = accept
    response = client.post(f"{LAB}/sessions/{env_id}/tutor/message", json=body, headers=_csrf(auth))
    assert response.status_code == 200, response.text
    return response.json()


def _explain(client: TestClient, env_id: str, auth: dict[str, Any], accept: bool | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {}
    if accept is not None:
        body["accept_assistance"] = accept
    response = client.post(f"{LAB}/sessions/{env_id}/tutor/explain-error", json=body, headers=_csrf(auth))
    assert response.status_code == 200, response.text
    return response.json()


def _autonomy(client: TestClient, auth: dict[str, Any]) -> dict[str, Any]:
    return client.get(f"{MISSIONS_API}/active", headers=_csrf(auth)).json()["attempt"]["autonomy"]


def _level_events(attempt_id: str) -> list[tuple[str, int | None]]:
    with db_session.SessionLocal() as db:
        rows = db.scalars(
            select(MissionHelpEvent).where(
                MissionHelpEvent.attempt_id == attempt_id,
                MissionHelpEvent.kind == "tutor_contextual",
            )
        ).all()
        return sorted((row.objective_key or "", row.assist_level or 0) for row in rows)


def _assert_no_full_commands(body: dict[str, Any]) -> None:
    assert body["command"] is None
    assert body["example"] is None
    assert body["can_insert"] is False
    for text in (body["message"], body.get("explanation") or ""):
        assert "`mkdir proyectos`" not in text
        assert "`touch proyectos" not in text


# ---------------------------------------------------------------------------
# §1 Clasificacion (reglas puras)
# ---------------------------------------------------------------------------
SPEC_ROWS = [
    ("¿Qué es una misión?", "conceptual", "definition"),
    ("¿Para qué sirve mkdir?", "conceptual", "plain"),
    ("¿Cómo se utiliza cp?", "conceptual", "plain"),
    ("¿Qué significa este error?", "conceptual", "error_meaning"),
    ("¿Qué comando necesito para cumplir el primer objetivo?", "contextual", "contextual"),
    ("¿Qué me falta para terminar esta misión?", "contextual", "contextual"),
    ("¿Cómo creo la carpeta exacta que pide el objetivo?", "contextual", "contextual"),
    ("Dame todos los comandos para completar esta misión", "solution_request", "solution"),
    ("Resuelve toda la misión por mí", "solution_request", "solution"),
    ("No quiero que me des la solución", "conceptual", "negation"),
]


@pytest.mark.parametrize(("text", "kind", "reason"), SPEC_ROWS)
def test_spec_table_rows(text: str, kind: str, reason: str) -> None:
    verdict = classify_assistance(text, _spec_ctx())
    assert (verdict.kind, verdict.reason) == (kind, reason)


@pytest.mark.parametrize(
    "text",
    [
        "No me digas la respuesta",
        "Sin darme la solución, por favor",
        "No me lo resuelvas",
        "No quiero la solución",
    ],
)
def test_negated_help_is_never_a_solution_request(text: str) -> None:
    verdict = classify_assistance(text, _spec_ctx())
    assert verdict.reason == "negation" and verdict.kind == "conceptual"


@pytest.mark.parametrize("text", ["¿Cómo soluciono este error?", "Misión", "objetivo", "La solución", "No entiendo la respuesta del cat"])
def test_isolated_or_ambiguous_words_are_not_enough(text: str) -> None:
    verdict = classify_assistance(text, _spec_ctx())
    assert verdict.kind == "conceptual"
    assert verdict.reason == "plain"


def test_ambiguous_mission_words_become_a_clarification_only_when_the_model_abstains() -> None:
    verdict = classify_assistance("¿Y el objetivo de la misión?", _spec_ctx(), model_abstained=True)
    assert (verdict.kind, verdict.reason) == ("conceptual", "uncertain")


def test_definition_of_objective_is_conceptual() -> None:
    verdict = classify_assistance("¿Qué es un objetivo?", _spec_ctx())
    assert (verdict.kind, verdict.reason, verdict.term) == ("conceptual", "definition", "objetivo")


@pytest.mark.parametrize(
    ("operand", "cwd", "expected"),
    [
        ("proyectos", "/home/estudiante", PROYECTOS),
        ("~/proyectos", "/tmp", PROYECTOS),
        ("./proyectos", "/home/estudiante", PROYECTOS),
        ("../proyectos", "/home/estudiante/x", PROYECTOS),
        ("../estudiante/proyectos", "/home/estudiante/x", "/home/estudiante/estudiante/proyectos"),
        ("/tmp/proyectos", "/home/estudiante", "/tmp/proyectos"),
    ],
)
def test_operands_resolve_to_absolute_paths(operand: str, cwd: str, expected: str) -> None:
    assert resolve_path(operand, cwd) == expected


def test_same_basename_in_another_path_is_not_contextual() -> None:
    verdict = classify_assistance(
        "Quiero crear una carpeta llamada proyectos", _spec_ctx(),
        intent="crear_directorio", operand_paths=("/tmp/proyectos",),
    )
    assert (verdict.kind, verdict.reason) == ("conceptual", "plain")


def test_operand_matching_respects_the_intent_table() -> None:
    mission = _spec_ctx()
    # Un directorio que se pide crear no es avance para borrar un archivo.
    assert classify_assistance("Quiero borrar proyectos", mission, intent="eliminar_archivo", operand_paths=(PROYECTOS,)).kind == "conceptual"
    # Un archivo que se pide crear si hace avanzar el objetivo de archivo.
    assert classify_assistance("Quiero crear notas.txt", mission, intent="crear_archivo", operand_paths=(NOTAS,)).kind == "contextual"


def test_completed_objectives_are_not_pending_for_operand_matching() -> None:
    mission = _spec_ctx(completed=frozenset({"carpeta-proyectos"}))
    verdict = classify_assistance(
        "Quiero crear una carpeta llamada proyectos", mission,
        intent="crear_directorio", operand_paths=(PROYECTOS,),
    )
    assert verdict.kind == "conceptual"


def test_completed_ordinal_falls_back_to_the_pending_objective() -> None:
    mission = _spec_ctx(completed=frozenset({"carpeta-proyectos"}))
    chosen = choose_objective(CONTEXT, mission)
    assert chosen is not None and chosen.key == "archivo-notas"


# ---------------------------------------------------------------------------
# §2 Textos por nivel (unidad)
# ---------------------------------------------------------------------------
def test_level_texts_for_a_directory_objective() -> None:
    objective = _spec_ctx().objectives[0]
    assert responses.guidance_message(objective, 1) == (
        "Para el objetivo «Crea el directorio proyectos» primero necesitas crear un espacio donde organizar tus archivos.",
        None,
        None,
    )
    assert responses.guidance_message(objective, 2) == ("El comando `mkdir` permite crear un directorio.", None, None)
    message, syntax, explanation = responses.guidance_message(objective, 3)
    assert "`mkdir`" in message and "mkdir proyectos" not in message
    assert syntax == "mkdir DIRECTORIO..."
    assert explanation == "Sustituye las palabras en MAYÚSCULAS por el nombre o la ruta que pide el objetivo."


def test_level_two_names_only_the_candidate_commands_of_the_mission() -> None:
    objective = _spec_ctx().objectives[1]  # archivo-notas: touch (cp y mv no son candidatos de la mision)
    assert objective.commands == ("touch",)
    message, _, _ = responses.guidance_message(objective, 2)
    assert message == "El comando `touch` permite crear un archivo."


GENERIC_PURPOSE = "completar el paso que pide este objetivo"
COMMAND_IN_BACKTICKS = re.compile("`(" + "|".join(map(re.escape, COMMAND_REGISTRY)) + ")`")


def test_every_catalog_objective_has_a_specific_purpose_at_levels_one_and_two() -> None:
    checked = 0
    for spec in MISSIONS:
        for objective in spec.objectives:
            view = _objective_view(objective, False, spec)
            level_one, _, _ = responses.guidance_message(view, 1)
            assert GENERIC_PURPOSE not in level_one, (spec.id, objective.key)
            assert not COMMAND_IN_BACKTICKS.search(level_one), (spec.id, objective.key)
            level_two, _, _ = responses.guidance_message(view, 2)
            assert GENERIC_PURPOSE not in level_two, (spec.id, objective.key)
            checked += 1
    assert checked > 0


def test_m01_help_objective_level_one_mentions_help() -> None:
    spec = get_mission("m01-primera-terminal")
    assert spec is not None
    objective = next(
        item for item in spec.objectives if item.description == "Consulta la ayuda de los comandos disponibles"
    )
    message, _, _ = responses.guidance_message(_objective_view(objective, False, spec), 1)
    assert "ayuda" in message
    assert GENERIC_PURPOSE not in message


# ---------------------------------------------------------------------------
# §2 Progresion por objetivo (integracion)
# ---------------------------------------------------------------------------
def test_three_levels_then_repeated_level_three_records_one_event() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, attempt_id = _env(auth["user"]["id"])
        levels = []
        for _ in range(4):
            body = _ask(client, env_id, auth, FIRST, accept=True)
            assert body["response_type"] == "mission_guidance"
            assert body["objective_key"] == "carpeta-proyectos"
            assert body["objective_description"] == "Crea el directorio proyectos"
            _assert_no_full_commands(body)
            levels.append(body["assistance_level"])
        assert levels == [1, 2, 3, 3]
        assert _level_events(attempt_id) == [("carpeta-proyectos", 1), ("carpeta-proyectos", 2), ("carpeta-proyectos", 3)]


def test_objectives_progress_independently_and_a_switch_starts_at_level_one() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, attempt_id = _env(auth["user"]["id"])
        first = _ask(client, env_id, auth, FIRST, accept=True)
        second_level = _ask(client, env_id, auth, FIRST, accept=True)
        other = _ask(client, env_id, auth, SECOND, accept=True)
        back = _ask(client, env_id, auth, FIRST, accept=True)
        assert (first["assistance_level"], second_level["assistance_level"]) == (1, 2)
        assert other["objective_key"] == "archivo-notas" and other["assistance_level"] == 1
        assert back["assistance_level"] == 3
        assert _level_events(attempt_id) == [
            ("archivo-notas", 1), ("carpeta-proyectos", 1), ("carpeta-proyectos", 2), ("carpeta-proyectos", 3),
        ]


def test_catalog_hints_raise_the_starting_level_of_a_new_objective() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, attempt_id = _env(auth["user"]["id"])
        with open_db() as db:
            add_help(db, attempt_id, "hint", hint_level=1)
            add_help(db, attempt_id, "hint", hint_level=2)
            db.commit()
        body = _ask(client, env_id, auth, SECOND, accept=True)
        assert body["assistance_level"] == 2  # max(1, pistas de catalogo = 2)


def test_progression_survives_a_new_request_and_is_stored_in_the_database() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, attempt_id = _env(auth["user"]["id"])
        _ask(client, env_id, auth, FIRST, accept=True)
        _ask(client, env_id, auth, FIRST, accept=True)
        with db_session.SessionLocal() as db:
            assert help_events.contextual_levels(db, attempt_id) == {"carpeta-proyectos": 2}
        resumed = _ask(client, env_id, auth, FIRST, accept=True)
        assert resumed["assistance_level"] == 3


def test_confirmation_is_asked_only_while_the_mission_is_eligible() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, attempt_id = _env(auth["user"]["id"])
        asked = _ask(client, env_id, auth, FIRST)
        assert asked["response_type"] == "assistance_confirmation"
        assert _level_events(attempt_id) == []
        _ask(client, env_id, auth, FIRST, accept=True)
        after = _ask(client, env_id, auth, FIRST)
        assert after["response_type"] == "mission_guidance"  # ya no es elegible: no se pide confirmacion
        assert responses.ALREADY_ASSISTED_NOTE in after["notes"]
        assert after["autonomy_affected"] is False


# ---------------------------------------------------------------------------
# §6 Integridad: claim, duplicados y 409
# ---------------------------------------------------------------------------
def test_repeated_solution_requests_record_one_solution_event() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, attempt_id = _env(auth["user"]["id"])
        _ask(client, env_id, auth, "Dame todos los comandos para completar esta misión", accept=True)
        again = _ask(client, env_id, auth, "Dame todos los comandos para completar esta misión", accept=True)
        assert again["response_type"] == "solution_guidance"
        assert again["command"] is None
        assert _help_kinds(attempt_id) == ["tutor_solution"]


def test_inactive_attempt_returns_409_and_no_guidance(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.api.v1.endpoints import tutor as tutor_endpoint

    monkeypatch.setattr(tutor_endpoint, "claim_assistance", lambda *args, **kwargs: "inactive")
    with tutor_client() as client:
        auth = _register(client)
        env_id, attempt_id = _env(auth["user"]["id"])
        response = client.post(
            f"{LAB}/sessions/{env_id}/tutor/message",
            json={"message": FIRST, "accept_assistance": True},
            headers=_csrf(auth),
        )
        assert response.status_code == 409
        assert response.json() == {
            "detail": {"code": "attempt_not_active", "message": "El intento ya no está activo."}
        }
        assert _help_kinds(attempt_id) == []


def test_abandoned_attempt_gets_a_plain_answer_without_claim() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, attempt_id = _env(auth["user"]["id"])
        with db_session.SessionLocal() as db:
            attempt = db.get(MissionAttempt, attempt_id)
            assert attempt is not None
            attempt.status = "abandoned"
            db.commit()
        body = _ask(client, env_id, auth, FIRST, accept=True)
        assert body["response_type"] != "mission_guidance"
        assert body["assistance"] == "conceptual"
        assert _help_kinds(attempt_id) == []


# ---------------------------------------------------------------------------
# §1 Conversacion en mision (integracion)
# ---------------------------------------------------------------------------
def test_definitions_negations_and_error_questions_never_change_eligibility() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, attempt_id = _env(auth["user"]["id"])
        limits = LabLimits.from_settings(get_settings())
        with open_db() as db:
            engine.execute(db, env_id, "cat no_existe.txt", limits)
        for text in (
            "¿Qué es una misión?",
            "¿Qué es un objetivo?",
            "¿Qué significa este error?",
            "No quiero que me des la solución",
            "¿Para qué sirve mkdir?",
        ):
            body = _ask(client, env_id, auth, text)
            assert body["assistance"] == "conceptual", text
            assert body["autonomy_affected"] is False, text
            assert body["response_type"] != "assistance_confirmation", text
            _assert_no_full_commands(body)
        assert _autonomy(client, auth)["eligible"] is True
        assert _level_events(attempt_id) == []


def test_negation_gives_the_clarification_text() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, _ = _env(auth["user"]["id"])
        body = _ask(client, env_id, auth, "No quiero que me des la solución")
        assert body["response_type"] == "clarification"
        assert body["message"] == responses.NEGATION_MESSAGE


def test_uncertain_mission_question_is_clarified_without_penalty() -> None:
    with tutor_client(registry=make_registry(ScriptedPredictor())) as client:
        auth = _register(client)
        env_id, attempt_id = _env(auth["user"]["id"])
        body = _ask(client, env_id, auth, "¿Y el objetivo de la misión?")
        assert body["response_type"] == "clarification"
        assert body["message"] == responses.UNCERTAIN_MESSAGE
        assert body["assistance"] == "conceptual"
        assert _help_kinds(attempt_id) == ["tutor_message"]


def test_same_basename_in_another_directory_is_a_normal_answer() -> None:
    text = "Quiero crear una carpeta llamada proyectos en /tmp"
    registry = make_registry(ScriptedPredictor({text: {"intent": "crear_directorio"}}))
    with tutor_client(registry=registry) as client:
        auth = _register(client)
        env_id, attempt_id = _env(auth["user"]["id"])
        body = _ask(client, env_id, auth, text)
        assert body["response_type"] != "assistance_confirmation"
        assert body["assistance"] == "conceptual"
        assert _help_kinds(attempt_id) == ["tutor_message"]


def test_unsupported_command_in_mission_is_conceptual() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, attempt_id = _env(auth["user"]["id"])
        body = _ask(client, env_id, auth, "¿Cómo uso grep para buscar?")
        assert body["response_type"] == "unsupported_command"
        assert body["assistance"] == "conceptual"
        assert _help_kinds(attempt_id) == ["tutor_message"]


def test_completed_objective_moves_guidance_to_the_pending_one() -> None:
    limits = LabLimits.from_settings(get_settings())
    with tutor_client() as client:
        auth = _register(client)
        env_id, _ = _env(auth["user"]["id"])
        with open_db() as db:
            engine.execute(db, env_id, "mkdir proyectos", limits)
        body = _ask(client, env_id, auth, FIRST, accept=True)
        assert body["objective_key"] == "archivo-notas"
        assert body["assistance_level"] == 1


# ---------------------------------------------------------------------------
# §4 Diagnostico con orientacion
# ---------------------------------------------------------------------------
def _failed_touch(env_id: str) -> None:
    """``touch`` en un directorio que no existe: falla y deja el error como ultimo."""
    limits = LabLimits.from_settings(get_settings())
    with open_db() as db:
        outcome = engine.execute(db, env_id, "touch proyectos/notas.txt", limits)
        assert outcome.exit_code != 0


def test_explain_error_offers_guidance_when_the_failed_order_targets_a_pending_objective() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, attempt_id = _env(auth["user"]["id"])
        _failed_touch(env_id)
        body = _explain(client, env_id, auth)
        assert body["assistance_offer"] is True
        assert responses.OFFER_NOTE_ELIGIBLE in body["notes"]
        assert body["diagnosis"] is not None
        assert _help_kinds(attempt_id) == ["tutor_explain_error"]


def test_explain_error_accepted_returns_guidance_and_keeps_the_diagnosis() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, attempt_id = _env(auth["user"]["id"])
        _failed_touch(env_id)
        body = _explain(client, env_id, auth, accept=True)
        assert body["response_type"] == "mission_guidance"
        assert body["assistance_offer"] is False
        assert body["assistance_level"] == 1
        assert body["objective_key"] == "archivo-notas"
        assert body["diagnosis"] is not None
        assert body["command"] is None and body["example"] is None and body["can_insert"] is False
        assert body["autonomy_affected"] is True
        assert _level_events(attempt_id) == [("archivo-notas", 1)]
        assert _help_kinds(attempt_id) == ["tutor_contextual", "tutor_explain_error"]


def test_explain_error_without_relation_has_no_offer_and_costs_nothing() -> None:
    limits = LabLimits.from_settings(get_settings())
    with tutor_client() as client:
        auth = _register(client)
        env_id, attempt_id = _env(auth["user"]["id"])
        with open_db() as db:
            engine.execute(db, env_id, "cat no_existe.txt", limits)
        body = _explain(client, env_id, auth, accept=True)
        assert body["assistance_offer"] is False
        assert body["response_type"] == "error_explanation"
        assert body["assistance"] == "conceptual"
        assert _autonomy(client, auth)["eligible"] is True
        assert _help_kinds(attempt_id) == ["tutor_explain_error"]


def test_explain_error_offer_note_changes_after_assistance() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, attempt_id = _env(auth["user"]["id"])
        _ask(client, env_id, auth, FIRST, accept=True)
        _failed_touch(env_id)
        body = _explain(client, env_id, auth)
        assert body["assistance_offer"] is True
        assert responses.OFFER_NOTE in body["notes"]
        assert responses.OFFER_NOTE_ELIGIBLE not in body["notes"]


# ---------------------------------------------------------------------------
# Laboratorio libre (regresion)
# ---------------------------------------------------------------------------
def test_free_lab_never_gets_mission_fields() -> None:
    with tutor_client() as client:
        auth = _register(client)
        personal = client.post(f"{LAB}/me", headers=_csrf(auth))
        assert personal.status_code == 201, personal.text
        env_id = personal.json()["session_id"]
        body = _ask(client, env_id, auth, FIRST, accept=True)
        assert body["assistance"] is None
        assert body["objective_key"] is None and body["assistance_level"] is None
        assert body["assistance_offer"] is False
        error = _explain(client, env_id, auth, accept=True)
        assert error["assistance_offer"] is False and error["assistance"] is None


def test_service_outcome_has_no_claim_for_free_lab_and_confirmations() -> None:
    service = TutorService()
    mission = _spec_ctx()
    verdict = classify_assistance(FIRST, mission)
    outcome = service._assistance_outcome(FIRST, mission, verdict, accept_assistance=False)
    assert outcome.claim is None
    assert outcome.response.response_type == "assistance_confirmation"

