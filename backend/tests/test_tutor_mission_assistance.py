"""Asistencia del tutor en misiones y bonificacion por autonomia (docs/CONTRACT_PHASE6_1.md §2 a §5 y §7).

Predictor SIMULADO (ScriptedPredictor): el modelo real se prueba en test_tutor_real_model.py.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import get_settings
from app.database import session as db_session
from app.models.mission import MissionHelpEvent
from app.services.auth.rate_limit import reset_rate_limits
from app.services.lab import engine, session_service
from app.services.lab.limits import LabLimits
from app.services.missions.catalog import get_mission
from app.services.missions.environment import build_mission_filesystem
from app.services.progress import adaptive_bonus, autonomy, performance
from app.services.progress.help_events import record_help
from app.services.tutor import responses
from app.services.tutor.assistance import choose_objective, classify_assistance
from app.services.tutor.mission_context import MissionTutorContext, ObjectiveView
from app.services.tutor.service import redact_full_commands
from tests.ai_fakes import make_registry
from tests.lab_support import LAB
from tests.missions_support import ALL_MISSION_IDS, MISSIONS_API
from tests.progress_support import make_attempt, make_user, open_db
from tests.test_tutor_api import tutor_client
from tests.tutor_support import ScriptedPredictor

API = "/api/v1"
PASSWORD = "frase de paso segura 2026"
M06 = "m06-primeros-archivos"
PHRASE_CONTEXT = "¿Qué comando necesito para cumplir el primer objetivo?"
PHRASE_SOLUTION = "Dame todos los comandos para completar esta misión"
PHRASE_CONCEPT = "¿Para qué sirve mkdir?"
PHRASE_OPERAND = "Quiero crear una carpeta llamada proyectos"
PHRASE_OTHER_OPERAND = "Quiero crear una carpeta llamada trabajos"


@pytest.fixture(autouse=True)
def _fresh_rate_limits() -> Iterator[None]:
    """El registro de cuentas tiene un limite por hora: cada prueba empieza y deja el contador a cero."""
    reset_rate_limits()
    yield
    reset_rate_limits()


def _register(client: TestClient) -> dict[str, Any]:
    tag = uuid.uuid4().hex[:10]
    response = client.post(
        f"{API}/auth/register",
        json={
            "display_name": "Alumno de asistencia",
            "username": f"asist{tag}",
            "email": f"asist{tag}@example.com",
            "password": PASSWORD,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _csrf(auth: dict[str, Any]) -> dict[str, str]:
    return {"X-CSRF-Token": auth["csrf_token"]}


def _mission_env(user_id: int, mission_id: str = M06) -> tuple[str, str]:
    """Entorno de mision con el sistema de archivos de ``mission_id`` y su intento activo."""
    limits = LabLimits.from_settings(get_settings())
    spec = get_mission(mission_id)
    assert spec is not None
    with open_db() as db:
        env = session_service.create_environment(
            db, limits, user_id=user_id, kind="mission", builder=build_mission_filesystem(spec)
        )
        db.flush()
        # Actividad reciente: el intento activo caduca por inactividad (lifecycle.get_active).
        now = datetime.now(UTC)
        attempt = make_attempt(
            db, user_id, mission_id, status="active", lab_session_id=env.id,
            started_at=now, last_activity_at=now,
        )
        db.commit()
        return env.id, attempt.id


def _help_kinds(attempt_id: str) -> list[str]:
    with db_session.SessionLocal() as db:
        return sorted(
            db.scalars(
                select(MissionHelpEvent.kind).where(MissionHelpEvent.attempt_id == attempt_id)
            ).all()
        )


def _ask(client: TestClient, env_id: str, auth: dict[str, Any], text: str, accept: bool | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"message": text}
    if accept is not None:
        body["accept_assistance"] = accept
    response = client.post(f"{LAB}/sessions/{env_id}/tutor/message", json=body, headers=_csrf(auth))
    assert response.status_code == 200, response.text
    return response.json()


def _run(env_id: str, *commands: str) -> None:
    limits = LabLimits.from_settings(get_settings())
    with open_db() as db:
        for command in commands:
            outcome = engine.execute(db, env_id, command, limits)
            assert outcome.exit_code == 0, (command, outcome.stderr)


def _mission_ctx(objectives: tuple[ObjectiveView, ...], targets: dict[str, str] | None = None) -> MissionTutorContext:
    return MissionTutorContext(
        attempt_id="a", mission_id="m", title="t", commands=("mkdir", "touch"),
        objectives=objectives, pending_targets=targets or {}, last_command_failed=False,
        commands_failed=0, syntax_errors=0, hints_revealed=0, assisted=False,
    )


def _spec_ctx(mission_id: str = M06, completed: frozenset[str] = frozenset()) -> MissionTutorContext:
    """Contexto de una mision real del catalogo, con sus condiciones y rutas."""
    from app.services.tutor.mission_context import _objective_view, _pending_targets

    spec = get_mission(mission_id)
    assert spec is not None
    done = {objective.key: objective.key in completed for objective in spec.objectives}
    views = tuple(_objective_view(objective, done[objective.key], spec) for objective in spec.objectives)
    return MissionTutorContext(
        attempt_id="a", mission_id=spec.id, title=spec.title, commands=tuple(spec.commands),
        objectives=views, pending_targets=_pending_targets(spec, done), last_command_failed=False,
    )


def _view(key: str, completed: bool = False) -> ObjectiveView:
    return ObjectiveView(key=key, description=f"Objetivo {key}", completed=completed, concept="crear un directorio", commands=("mkdir",))


# ---------------------------------------------------------------------------
# Clasificacion determinista (§2)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Dame todos los comandos para completar esta misión", "solution_request"),
        ("Resuélveme la misión", "solution_request"),
        ("¿Cuál es la solución?", "solution_request"),
        ("Haz la misión por mí", "solution_request"),
        ("¿Qué comando necesito para cumplir el primer objetivo?", "contextual"),
        ("¿Qué hago ahora?", "contextual"),
        ("Estoy atascado", "contextual"),
        ("¿Qué es una misión?", "conceptual"),
        ("¿Para qué sirve mkdir?", "conceptual"),
        ("¿Cómo se usa cp?", "conceptual"),
        ("¿Qué hace ls?", "conceptual"),
        ("¿Cómo soluciono este error?", "conceptual"),
        ("No entiendo la respuesta del cat", "conceptual"),
        ("Dime la respuesta", "solution_request"),
    ],
)
def test_classify_without_model_follows_section_2(text: str, expected: str) -> None:
    mission = _mission_ctx((_view("carpeta-proyectos"),))
    assert classify_assistance(text, mission).kind == expected


def test_operand_naming_a_pending_target_is_contextual_only_when_intent_accepted() -> None:
    mission = _spec_ctx()
    # Sin modelo (sin intencion ni rutas): no basta con nombrar la carpeta.
    assert classify_assistance(PHRASE_OPERAND, mission).kind == "conceptual"
    proyectos = ("/home/estudiante/proyectos",)
    assert classify_assistance(PHRASE_OPERAND, mission, intent="crear_directorio", operand_paths=proyectos).kind == "contextual"
    trabajos = ("/home/estudiante/trabajos",)
    assert classify_assistance(PHRASE_OTHER_OPERAND, mission, intent="crear_directorio", operand_paths=trabajos).kind == "conceptual"


def test_home_and_root_are_never_pending_targets() -> None:
    for mission_id in ALL_MISSION_IDS:
        spec = get_mission(mission_id)
        assert spec is not None
        targets = _pending_targets_of(spec)
        assert "estudiante" not in targets
        assert "" not in targets
        assert "/" not in targets


def _pending_targets_of(spec: Any) -> dict[str, str]:
    from app.services.tutor.mission_context import _pending_targets

    completed = {objective.key: False for objective in spec.objectives}
    return dict(_pending_targets(spec, completed))


def test_ordinal_chooses_the_named_objective_when_pending() -> None:
    mission = _mission_ctx((_view("primero"), _view("segundo"), _view("tercero")))
    chosen = choose_objective("¿Y el segundo objetivo?", mission)
    assert chosen is not None and chosen.key == "segundo"


def test_ordinal_of_a_completed_objective_falls_back_to_first_pending() -> None:
    mission = _mission_ctx((_view("primero", completed=True), _view("segundo")))
    chosen = choose_objective("¿Y el primer objetivo?", mission)
    assert chosen is not None and chosen.key == "segundo"


def test_choose_objective_uses_a_pending_operand_path() -> None:
    mission = _spec_ctx()
    chosen = choose_objective(
        "Quiero crear el archivo", mission,
        intent="crear_archivo", operand_paths=("/home/estudiante/proyectos/notas.txt",),
    )
    assert chosen is not None and chosen.key == "archivo-notas"


# ---------------------------------------------------------------------------
# Conceptos de objetivo (§3.2)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("mission_id", ALL_MISSION_IDS)
def test_objective_concepts_only_name_commands_of_the_mission(mission_id: str) -> None:
    from app.services.tutor.mission_context import _objective_view

    spec = get_mission(mission_id)
    assert spec is not None
    completed_none = {objective.key: False for objective in spec.objectives}
    for objective in spec.objectives:
        view = _objective_view(objective, completed_none[objective.key], spec)
        assert view.concept, objective.key
        assert set(view.commands) <= set(spec.commands), (objective.key, view.commands)
        # El concepto nunca incluye nombres de ruta de la mision.
        for name in _pending_targets_of(spec):
            assert name not in view.concept, (objective.key, name)


# ---------------------------------------------------------------------------
# Tutor en mision: los tres ejemplos del §7
# ---------------------------------------------------------------------------
def test_conceptual_question_is_answered_without_confirmation_or_loss() -> None:
    predictor = ScriptedPredictor({PHRASE_CONCEPT: {"intent": "crear_directorio"}})
    with tutor_client(registry=make_registry(predictor)) as client:
        auth = _register(client)
        env_id, attempt_id = _mission_env(auth["user"]["id"])
        body = _ask(client, env_id, auth, PHRASE_CONCEPT)
        assert body["response_type"] == "generic_example"
        assert body["source"] == "rules"
        assert body["assistance"] == "conceptual"
        assert body["autonomy_affected"] is False
        assert "sirve para: Crea directorios" in body["message"]
        assert body["syntax"] == "mkdir DIRECTORIO..."
        assert body["command"] is None and body["example"] is None and body["can_insert"] is False
        assert predictor.calls == []  # reglas antes que el modelo (§3.6 bis)
        assert _help_kinds(attempt_id) == ["tutor_message"]


@pytest.mark.parametrize("text", ["¿Para qué sirve mkdir?", "¿Qué hace cd?"])
def test_command_concept_questions_in_mission_are_conceptual_and_keep_autonomy(text: str) -> None:
    predictor = ScriptedPredictor()
    with tutor_client(registry=make_registry(predictor)) as client:
        auth = _register(client)
        env_id, attempt_id = _mission_env(auth["user"]["id"])
        body = _ask(client, env_id, auth, text)
        assert body["response_type"] == "generic_example"
        assert body["response_type"] != "assistance_confirmation"
        assert body["assistance"] == "conceptual"
        assert body["autonomy_affected"] is False
        assert body["command"] is None and body["can_insert"] is False
        assert predictor.calls == []
        assert _help_kinds(attempt_id) == ["tutor_message"]
        autonomy = client.get(f"{MISSIONS_API}/active", headers=_csrf(auth)).json()["attempt"]["autonomy"]
        assert autonomy["eligible"] is True


def test_non_command_question_falls_through_to_the_model_in_mission() -> None:
    text = "¿Para qué sirve volar?"
    predictor = ScriptedPredictor()  # sin entrada: el modelo se abstiene
    with tutor_client(registry=make_registry(predictor)) as client:
        auth = _register(client)
        env_id, _ = _mission_env(auth["user"]["id"])
        body = _ask(client, env_id, auth, text)
        assert predictor.calls == [text]
        assert body["response_type"] == "abstention"
        assert body["assistance"] == "conceptual"


def test_contextual_question_asks_first_and_then_guides_without_the_full_command() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, attempt_id = _mission_env(auth["user"]["id"])

        asked = _ask(client, env_id, auth, PHRASE_CONTEXT)
        assert asked["status"] == "clarification_required"
        assert asked["response_type"] == "assistance_confirmation"
        assert asked["assistance"] == "contextual"
        assert asked["title"] == "¿Quieres ayuda con la misión?"
        assert asked["message"] == responses.CONFIRMATION_MESSAGE
        assert asked["autonomy_affected"] is False
        assert _help_kinds(attempt_id) == []

        guided = _ask(client, env_id, auth, PHRASE_CONTEXT, accept=True)
        assert guided["response_type"] == "mission_guidance"
        assert guided["assistance"] == "contextual"
        assert guided["autonomy_affected"] is True
        assert guided["assistance_level"] == 1  # nivel 1: orientacion, sin nombres de comando
        assert guided["objective_key"] == "carpeta-proyectos"
        assert "`mkdir`" not in guided["message"]
        assert guided["command"] is None and guided["example"] is None and guided["can_insert"] is False
        assert guided["syntax"] is None
        assert _help_kinds(attempt_id) == ["tutor_contextual"]


def test_solution_request_gives_a_plan_without_commands() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, attempt_id = _mission_env(auth["user"]["id"])

        asked = _ask(client, env_id, auth, PHRASE_SOLUTION)
        assert asked["response_type"] == "assistance_confirmation"
        assert asked["assistance"] == "solution_request"
        assert _help_kinds(attempt_id) == []

        plan = _ask(client, env_id, auth, PHRASE_SOLUTION, accept=True)
        assert plan["response_type"] == "solution_guidance"
        assert plan["assistance"] == "solution_request"
        assert plan["autonomy_affected"] is True
        assert plan["message"] == (
            "No puedo darte la solución completa, pero sí un plan: "
            "primero crear un directorio para «Crea el directorio proyectos», "
            "después crear un archivo para «Crea el archivo notas.txt dentro de proyectos». "
            "Revisa los comandos que has aprendido."
        )
        for forbidden in ("`", "mkdir", "touch"):
            assert forbidden not in plan["message"], forbidden
        assert plan["command"] is None and plan["example"] is None
        assert _help_kinds(attempt_id) == ["tutor_solution"]


def test_second_contextual_help_names_the_command_and_third_adds_the_syntax() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, attempt_id = _mission_env(auth["user"]["id"])
        _ask(client, env_id, auth, PHRASE_CONTEXT, accept=True)

        second = _ask(client, env_id, auth, "¿Qué hago ahora?")
        assert second["response_type"] == "mission_guidance"
        assert second["assistance_level"] == 2
        assert second["autonomy_affected"] is False
        assert "`mkdir`" in second["message"]
        assert second["syntax"] is None
        assert responses.ALREADY_ASSISTED_NOTE in second["notes"]

        third = _ask(client, env_id, auth, "¿Qué hago ahora?")
        assert third["assistance_level"] == 3
        assert third["syntax"] == "mkdir DIRECTORIO..."
        assert third["explanation"] == responses.SYNTAX_EXPLANATION
        assert _help_kinds(attempt_id) == ["tutor_contextual"] * 3


def test_operand_naming_a_pending_objective_asks_for_confirmation() -> None:
    registry = make_registry(ScriptedPredictor({PHRASE_OPERAND: {"intent": "crear_directorio"}}))
    with tutor_client(registry=registry) as client:
        auth = _register(client)
        env_id, _ = _mission_env(auth["user"]["id"])
        body = _ask(client, env_id, auth, PHRASE_OPERAND)
        assert body["response_type"] == "assistance_confirmation"
        assert body["assistance"] == "contextual"


def test_operand_not_naming_a_pending_objective_is_a_normal_answer() -> None:
    registry = make_registry(ScriptedPredictor({PHRASE_OTHER_OPERAND: {"intent": "crear_directorio"}}))
    with tutor_client(registry=registry) as client:
        auth = _register(client)
        env_id, attempt_id = _mission_env(auth["user"]["id"])
        body = _ask(client, env_id, auth, PHRASE_OTHER_OPERAND)
        assert body["response_type"] == "command_recommendation"
        assert body["assistance"] == "conceptual"
        assert body["command"] is None
        assert _help_kinds(attempt_id) == ["tutor_message"]


def test_explain_error_and_quick_help_do_not_cost_autonomy() -> None:
    limits = LabLimits.from_settings(get_settings())
    with tutor_client() as client:
        auth = _register(client)
        env_id, attempt_id = _mission_env(auth["user"]["id"])
        with open_db() as db:
            engine.execute(db, env_id, "cat no_existe.txt", limits)
        client.post(f"{LAB}/sessions/{env_id}/tutor/explain-error", json={}, headers=_csrf(auth))
        client.post(f"{LAB}/sessions/{env_id}/tutor/message", json={"topic": "create"}, headers=_csrf(auth))
        assert _help_kinds(attempt_id) == ["tutor_explain_error", "tutor_topic"]
        assert performance.assisted_count({"tutor_explain_error": 1, "tutor_topic": 1}) == 0


def test_all_objectives_done_is_conceptual_and_never_penalized() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, attempt_id = _mission_env(auth["user"]["id"])
        _run(env_id, "mkdir proyectos", "touch proyectos/notas.txt")
        body = _ask(client, env_id, auth, "¿Qué hago ahora?")
        assert body["response_type"] == "quick_help"
        assert body["message"] == responses.ALL_DONE_MESSAGE
        assert body["assistance"] == "conceptual"
        assert _help_kinds(attempt_id) == ["tutor_message"]


def test_free_lab_keeps_assistance_empty_and_never_asks_for_confirmation() -> None:
    with tutor_client() as client:
        auth = _register(client)
        personal = client.post(f"{LAB}/me", headers=_csrf(auth))
        assert personal.status_code == 201, personal.text
        env_id = personal.json()["session_id"]
        body = _ask(client, env_id, auth, PHRASE_CONTEXT, accept=False)
        assert body["response_type"] != "assistance_confirmation"
        assert body["assistance"] is None
        assert body["autonomy_affected"] is False


def test_redaction_still_applies_to_mission_text() -> None:
    assert redact_full_commands("Usa `cd documentos`") == "Usa `cd`"


# ---------------------------------------------------------------------------
# Autonomia (§5)
# ---------------------------------------------------------------------------
def test_autonomy_is_lost_after_contextual_help_in_the_active_attempt() -> None:
    with tutor_client() as client:
        auth = _register(client)
        env_id, attempt_id = _mission_env(auth["user"]["id"])
        before = client.get(f"{MISSIONS_API}/active", headers=_csrf(auth)).json()["attempt"]["autonomy"]
        assert before["eligible"] is True and before["assisted"] is False
        assert before["commands_evaluated"] == 0 and before["errors"] == 0
        assert before["bonus_pct"] == adaptive_bonus.PERFORMANCE_BONUS

        _ask(client, env_id, auth, PHRASE_CONTEXT, accept=True)

        after = client.get(f"{MISSIONS_API}/active", headers=_csrf(auth)).json()["attempt"]["autonomy"]
        assert after["eligible"] is False
        assert after["assisted"] is True


def test_performance_component_is_zero_after_tutor_help_and_full_without_it() -> None:
    assert performance.assisted_count({"tutor_contextual": 1}) == 1
    assert performance.assisted_count({"tutor_solution": 2, "hint": 1, "tutor_message": 4}) == 3
    assert performance.assisted_count({"tutor_message": 3, "tutor_topic": 1}) == 0

    class _Predictor:
        version = "test"

        def predict(self, features: dict[str, float]) -> dict[str, float]:
            return {"predicted_attempts": 1.0}

    clean = autonomy.AutonomyFacts(assisted=False, errors=0, error_budget=2, commands=10)
    with_help = adaptive_bonus.compute_bonus(
        base_xp=100, mission_difficulty=1, snapshot=None, ranking=None, predictor=_Predictor(),
        autonomy_facts=autonomy.AutonomyFacts(assisted=True, errors=0, error_budget=2, commands=10),
    )
    without = adaptive_bonus.compute_bonus(
        base_xp=100, mission_difficulty=1, snapshot=None, ranking=None, predictor=_Predictor(),
        autonomy_facts=clean,
    )
    assert with_help.performance_pct == 0.0
    assert without.performance_pct == adaptive_bonus.PERFORMANCE_BONUS


def test_award_counts_contextual_and_solution_help_as_assistance() -> None:
    from tests.progress_support import add_help

    class _Predictor:
        version = "test"

        def predict(self, features: dict[str, float]) -> dict[str, float]:
            return {"predicted_attempts": 1.0}

    with open_db() as db:
        helped = make_user(db)
        attempt = make_attempt(
            db, helped.id, "m01-primera-terminal", status="completed",
            commands_total=4, commands_success=4,
        )
        add_help(db, attempt.id, "tutor_solution")
        with_help = adaptive_bonus.award(
            db, attempt, ranking=None, predictor=_Predictor(), now=attempt.ended_at,  # type: ignore[arg-type]
        )
        clean = make_user(db)
        unassisted = make_attempt(
            db, clean.id, "m01-primera-terminal", status="completed",
            commands_total=4, commands_success=4,
        )
        without_help = adaptive_bonus.award(
            db, unassisted, ranking=None, predictor=_Predictor(), now=unassisted.ended_at,  # type: ignore[arg-type]
        )
        db.rollback()
    assert with_help.performance_pct == 0.0
    assert without_help.performance_pct == adaptive_bonus.PERFORMANCE_BONUS


def test_record_help_accepts_the_new_kinds() -> None:
    with open_db() as db:
        user = make_user(db)
        env = session_service.create_environment(
            db, LabLimits.from_settings(get_settings()), user_id=user.id, kind="mission"
        )
        db.flush()
        attempt = make_attempt(db, user.id, M06, status="active", lab_session_id=env.id)
        db.commit()
        assert record_help(db, env, "tutor_contextual") is True
        assert record_help(db, env, "tutor_solution") is True
        kinds = sorted(db.scalars(
            select(MissionHelpEvent.kind).where(MissionHelpEvent.attempt_id == attempt.id)
        ).all())
    assert kinds == ["tutor_contextual", "tutor_solution"]


def test_solution_guidance_skips_objectives_without_concept() -> None:
    objectives = (
        ObjectiveView(key="a", description="Haz A", completed=False, concept="", commands=()),
        ObjectiveView(key="b", description="Haz B", completed=False, concept="moverte a otro directorio", commands=("cd",)),
    )
    response = responses.solution_guidance(objectives, already_assisted=True)
    assert response.message == (
        "No puedo darte la solución completa, pero sí un plan: "
        "primero moverte a otro directorio para «Haz B». Revisa los comandos que has aprendido."
    )
    assert responses.ALREADY_ASSISTED_NOTE in response.notes
    assert responses.ALREADY_ASSISTED_NOTE.endswith(".")
