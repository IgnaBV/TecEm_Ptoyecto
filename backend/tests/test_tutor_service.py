"""Orquestacion del tutor con un predictor SIMULADO (docs/CONTRACT_PHASE5.md §8, §9 y §11).

El predictor falso devuelve la intencion que se le indica: estas pruebas verifican
el flujo del tutor, no la calidad del clasificador (eso esta en test_tutor_real_model.py).
"""

from __future__ import annotations

import ast
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from app.core.config import BACKEND_DIR
from app.services.lab import engine, history_service, session_service
from app.services.lab.commands import COMMAND_REGISTRY
from app.services.tutor import responses
from app.services.tutor.rate_limit import TutorRateLimiter
from app.services.tutor.service import TutorConfig, TutorExecutionNotFoundError, TutorService
from app.services.tutor.validation import NO_TRASH_WARNING
from app.services.ai.registry import AIModelRegistry
from tests.ai_fakes import make_registry
from tests.tutor_support import ScriptedPredictor
from tests.lab_support import LabShell

CONFIG = TutorConfig(context_entries=50, context_history=5)
SVC = TutorService()
NEGATION = "No te recomendaré ningún comando para algo que indicas que no quieres hacer."


@pytest.fixture
def shell(make_shell) -> Iterator[LabShell]:  # type: ignore[no-untyped-def]
    lab = make_shell()
    lab.ok("mkdir proyectos", "touch notas.txt")
    yield lab


def _run(shell: LabShell, text: str, table: dict[str, dict[str, Any]]) -> tuple[Any, ScriptedPredictor]:
    predictor = ScriptedPredictor(table)
    registry = make_registry(predictor)
    response = SVC.answer_message(shell.db, shell.session(), shell.limits, text, registry, CONFIG)
    return response, predictor


# ---------------------------------------------------------------------------
# Modo mensaje: decision y mapeo de estados (§8.1)
# ---------------------------------------------------------------------------
def test_unsupported_request_is_answered_by_rules_before_the_model(shell: LabShell) -> None:
    response, predictor = _run(shell, "rm -f proyectos", {})
    assert predictor.calls == []
    assert response.response_type == "unsupported_command"
    assert response.source == "rules"
    assert response.command is None and response.can_insert is False


def test_recursive_delete_request_never_yields_a_command(shell: LabShell) -> None:
    # El modelo real confunde esta frase con listar_archivos: el tutor no la recomienda.
    response, predictor = _run(
        shell, "borra la carpeta proyectos con todo su contenido",
        {"borra la carpeta proyectos con todo su contenido": {"intent": "listar_archivos"}},
    )
    assert predictor.calls == []
    assert response.command is None
    assert "rm -r" in (response.explanation or response.message)


@pytest.mark.parametrize("text", [
    "como borrar una carpeta", "¿Cómo elimino un directorio vacío?",
    "Quiero quitar la carpeta proyectos", "eliminar carpeta",
])
def test_directory_deletion_explains_lab_limit_without_model(shell: LabShell, text: str) -> None:
    response, predictor = _run(shell, text, {})
    assert predictor.calls == []
    assert response.status == "answered"
    assert "rmdir" in response.message and "rm -r" in response.explanation
    assert "protegidas" in response.explanation
    assert response.command is None and not response.can_insert
    assert response.example is None


@pytest.mark.parametrize(("text", "command"), [
    ("¿Cómo crear una carpeta?", "mkdir"),
    ("como puedo crear un archivo", "touch"),
    ("¿Qué comando uso para eliminar un archivo?", "rm"),
    ("como copiar un archivo", "cp"),
    ("como renombrar una carpeta", "mv"),
    ("como leer un archivo", "cat"),
    ("como ver los archivos de una carpeta", "ls"),
    ("como entrar en una carpeta", "cd"),
    ("como saber donde estoy", "pwd"),
    ("como limpiar la pantalla", "clear"),
    ("Explícame el comando `mkdir`", "mkdir"),
    ("Ayuda con ls", "ls"),
    ("¿Cómo copio un archivo?", "cp"),
    ("Por favor, cómo puedo leer un archivo", "cat"),
    ("Me puedes explicar como crear una carpeta", "mkdir"),
    ("como   hago para   limpiar la pantalla", "clear"),
    ("¿Cómo elimino un archivo, por favor?", "rm"),
    ("¿Cómo borro una carpeta?", "rmdir"),
    ("Quiero eliminar la carpeta proyectos con todo su contenido", "rmdir"),
    ("rm -r proyectos", "rmdir"),
])
def test_general_questions_work_without_model(shell: LabShell, text: str, command: str) -> None:
    response = SVC.answer_message(
        shell.db, shell.session(), shell.limits, text, AIModelRegistry(), CONFIG,
    )
    assert response.status == "answered"
    assert response.syntax == COMMAND_REGISTRY[command].usage
    assert response.command is None and not response.can_insert


@pytest.mark.parametrize("text", [
    "No quiero borrar una carpeta", "como copiar un archivo secreto.txt",
    "como crear una carpeta y borrar un archivo", "como borrar un archivo de una carpeta",
])
def test_general_help_does_not_override_negations_or_specific_requests(shell: LabShell, text: str) -> None:
    _, predictor = _run(shell, text, {})
    assert predictor.calls == [text]


def test_accepted_complete_intent_becomes_a_validated_command(shell: LabShell) -> None:
    response, _ = _run(shell, "Quiero crear una carpeta llamada trabajos", {
        "Quiero crear una carpeta llamada trabajos": {"intent": "crear_directorio"},
    })
    assert response.status == "answered"
    assert response.response_type == "command_recommendation"
    assert response.source == "model"
    assert response.intent == "crear_directorio"
    assert response.command == "mkdir trabajos"
    assert response.can_insert is True
    assert response.syntax == "mkdir DIRECTORIO..."
    assert response.context_used is True


def test_missing_operands_ask_a_concrete_question(shell: LabShell) -> None:
    response, _ = _run(shell, "Quiero copiar un archivo", {"Quiero copiar un archivo": {"intent": "copiar_archivo"}})
    assert response.status == "clarification_required"
    assert response.response_type == "clarification"
    assert response.missing_parameters == ["archivo de origen", "nombre de la copia"]
    assert "copiar" in response.message and "?" in response.message
    assert response.command is None and response.can_insert is False


def test_how_question_with_missing_operands_gives_a_generic_example(shell: LabShell) -> None:
    text = "¿Cómo creo una carpeta?"
    response, _ = _run(shell, text, {text: {"intent": "crear_directorio"}})
    assert response.status == "answered"
    assert response.response_type == "generic_example"
    assert response.command is None and response.can_insert is False
    assert response.syntax == "mkdir DIRECTORIO..."
    assert response.example is None


@pytest.mark.parametrize(
    ("text", "name"),
    [("¿Para qué sirve mkdir?", "mkdir"), ("¿Qué hace cd?", "cd"), ("Como se usa cp?", "cp")],
)
def test_command_concept_question_is_answered_by_rules_without_example(shell: LabShell, text: str, name: str) -> None:
    response, predictor = _run(shell, text, {})
    assert predictor.calls == []
    assert response.status == "answered"
    assert response.response_type == "generic_example"
    assert response.source == "rules"
    assert response.intent is None
    assert response.title == f"El comando `{name}`"
    assert response.message.startswith(f"El comando `{name}` sirve para: ")
    assert COMMAND_REGISTRY[name].summary in response.message
    assert response.syntax == COMMAND_REGISTRY[name].usage
    assert response.command is None and response.example is None and response.can_insert is False
    assert response.assistance is None


def test_command_question_about_a_non_command_falls_through_to_the_model(shell: LabShell) -> None:
    text = "¿Para qué sirve volar?"
    response, predictor = _run(shell, text, {})
    assert predictor.calls == [text]
    assert response.response_type == "abstention"


def test_negated_out_of_scope_adds_the_negation_note(shell: LabShell) -> None:
    text = "No quiero borrar nada"
    response, _ = _run(shell, text, {text: {"reason": "out_of_scope", "message": "No es una orden."}})
    assert response.status == "out_of_scope"
    assert response.response_type == "abstention"
    assert NEGATION in response.notes
    assert response.command is None


def test_out_of_scope_without_negation_has_no_negation_note(shell: LabShell) -> None:
    text = "Como hago una pizza"
    response, _ = _run(shell, text, {text: {"reason": "out_of_scope", "message": "No es una orden."}})
    assert response.status == "out_of_scope"
    assert NEGATION not in response.notes


def test_negation_is_not_repeated_when_the_message_already_says_it(shell: LabShell) -> None:
    text = "No quiero borrar el archivo readme.txt"
    message = ("Entiendo que NO quieres hacer esa acción, así que no te recomiendo ningún comando. "
               "Si querías hacer otra cosa, escríbela en positivo.")
    response, _ = _run(shell, text, {text: {"reason": "out_of_scope", "message": message}})
    assert response.status == "out_of_scope"
    assert response.message == message
    assert NEGATION not in response.notes
    assert response.command is None


@pytest.mark.parametrize(
    ("explanation", "expected"),
    [
        ("Muestra la opción -p del comando.", ["En este laboratorio la opción -p todavía no está disponible."]),
        ("Usa -l y -a, y otra vez -l.",
         ["En este laboratorio las opciones -l y -a todavía no están disponibles."]),
        ("Combina -l, -a y -r.",
         ["En este laboratorio las opciones -l, -a y -r todavía no están disponibles."]),
        ("Sin opciones: cambia de carpeta.", []),
        ("Mueve 'a-b' o usa --help.", []),
        (None, []),
    ],
)
def test_option_note_names_the_options_in_singular_and_plural(explanation: str | None,
                                                               expected: list[str]) -> None:
    assert responses._explanation_notes(explanation) == expected


def test_cd_dash_is_named_as_unsupported_in_the_catalog_note(shell: LabShell) -> None:
    response = responses.generic_example("cambiar_directorio", shell.limits)
    assert "En este laboratorio `cd -` todavía no está disponible." in response.notes
    assert not any("opciones" in note or "opción" in note for note in response.notes)


def test_low_confidence_is_a_clarification_without_candidates(shell: LabShell) -> None:
    response, _ = _run(shell, "hazlo ya", {"hazlo ya": {"reason": "low_confidence", "message": "No estoy seguro."}})
    assert response.status == "clarification_required"
    assert response.response_type == "abstention"
    assert response.message == "No estoy seguro."
    assert response.candidates == [] and response.command is None


def test_ambiguous_multi_action_is_a_clarification(shell: LabShell) -> None:
    text = "Crea una carpeta y borra el archivo"
    response, _ = _run(shell, text, {text: {"reason": "ambiguous", "message": "¿Cuál quieres primero?"}})
    assert response.status == "clarification_required"
    assert response.command is None


def test_model_intent_contradicting_the_text_is_not_recommended(shell: LabShell) -> None:
    # Coherencia (§6.4): el texto pide borrar, el modelo acepta crear.
    text = "Borra el archivo documentos.txt"
    response, _ = _run(shell, text, {text: {"intent": "crear_directorio"}})
    assert response.status == "clarification_required"
    assert response.response_type == "clarification"
    assert response.source == "rules"
    assert response.command is None


def test_wrong_name_is_offered_as_candidate_and_never_executed(shell: LabShell) -> None:
    text = "Entra a la carpeta proyecto"
    response, _ = _run(shell, text, {text: {"intent": "cambiar_directorio"}})
    assert response.response_type == "clarification"
    assert response.candidates == ["proyectos"]
    assert response.command is None and response.can_insert is False


def test_deleting_a_directory_explains_rm_r_and_warns_about_no_trash(shell: LabShell) -> None:
    text = "Quiero borrar la carpeta proyectos"
    response, _ = _run(shell, text, {text: {"intent": "eliminar_archivo"}})
    assert response.command is None
    assert "rm -r" in (response.explanation or response.message)
    assert NO_TRASH_WARNING in response.warnings


def test_model_unavailable_is_answered_without_a_command(shell: LabShell) -> None:
    registry = make_registry(None, None)
    response = SVC.answer_message(shell.db, shell.session(), shell.limits, "crea una carpeta", registry, CONFIG)
    assert response.status == "model_unavailable"
    assert response.response_type == "abstention"
    assert response.source == "rules"
    assert response.command is None
    assert response.intent is None


def test_response_never_exposes_probabilities_or_confidence(shell: LabShell) -> None:
    text = "Quiero crear una carpeta llamada nueva"
    response, _ = _run(shell, text, {text: {"intent": "crear_directorio"}})
    dumped = json.dumps(response.model_dump())
    assert "confidence" not in dumped
    assert "probab" not in dumped


# ---------------------------------------------------------------------------
# Inmutabilidad: el tutor solo lee (§4 y §11)
# ---------------------------------------------------------------------------
def _snapshot(shell: LabShell) -> tuple[Any, ...]:
    shell.db.expire_all()
    state = session_service.get_state(shell.db, shell.session(), shell.limits)
    _, tree = session_service.get_filesystem(shell.db, shell.session(), shell.limits)
    lab_session = shell.session()
    return (
        json.dumps(tree, default=str),
        state.node_count,
        history_service.count_history(shell.db, shell.session_id),
        lab_session.history_seq,
        lab_session.cwd_node_id,
    )


def test_vfs_history_and_cwd_are_unchanged_by_every_tutor_call(shell: LabShell) -> None:
    shell.run("cd proyecto")  # deja un error en el historial
    before = _snapshot(shell)
    phrases = {
        "crea una carpeta nueva": {"intent": "crear_directorio"},
        "Copia notas.txt como respaldo.txt": {"intent": "copiar_archivo"},
        "Borra notas.txt": {"intent": "eliminar_archivo"},
        "Entra a la carpeta proyectos": {"intent": "cambiar_directorio"},
        "rm -r proyectos": {},
    }
    for text, entry in phrases.items():
        _run(shell, text, {text: entry})
    SVC.answer_topic(shell.db, shell.session(), shell.limits, "navigation", CONFIG)
    SVC.explain_error(shell.db, shell.session(), shell.limits, None, CONFIG)
    SVC.suggestions(shell.db, shell.session(), shell.limits, CONFIG, make_registry(ScriptedPredictor()))
    assert _snapshot(shell) == before


def test_the_tutor_never_calls_the_execution_engine(shell: LabShell, monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*args: object, **kwargs: object) -> None:
        raise AssertionError("el tutor no debe ejecutar comandos")

    monkeypatch.setattr(engine, "execute", forbidden)
    text = "Crea un archivo llamado nuevo.txt"
    response, _ = _run(shell, text, {text: {"intent": "crear_archivo"}})
    assert response.command == "touch nuevo.txt"
    SVC.answer_topic(shell.db, shell.session(), shell.limits, "commands", CONFIG)
    SVC.explain_error(shell.db, shell.session(), shell.limits, None, CONFIG)


# ---------------------------------------------------------------------------
# Ayuda rapida, explicacion de errores y sugerencias
# ---------------------------------------------------------------------------
def test_quick_help_topics_are_deterministic(shell: LabShell) -> None:
    commands = SVC.answer_topic(shell.db, shell.session(), shell.limits, "commands", CONFIG)
    assert commands.response_type == "quick_help" and commands.source == "rules"
    for name in ("mkdir", "touch", "ls", "cd", "pwd", "rm", "cp", "mv", "cat", "clear", "help"):
        assert f"`{name}`" in (commands.explanation or "")
    navigation = SVC.answer_topic(shell.db, shell.session(), shell.limits, "navigation", CONFIG)
    assert navigation.example in {"cd proyectos", "cd documentos", "cd descargas"}
    create = SVC.answer_topic(shell.db, shell.session(), shell.limits, "create", CONFIG)
    assert "mkdir" in (create.explanation or "") and "touch" in (create.explanation or "")


def test_explain_last_error_when_there_is_one(shell: LabShell) -> None:
    shell.run("cat nota.txt")
    response = SVC.explain_error(shell.db, shell.session(), shell.limits, None, CONFIG)
    assert response.response_type == "error_explanation"
    assert response.diagnosis is not None and response.diagnosis.kind == "file_not_found"
    assert response.command == "cat notas.txt"


def test_explain_without_errors_says_so(shell: LabShell) -> None:
    response = SVC.explain_error(shell.db, shell.session(), shell.limits, None, CONFIG)
    assert response.response_type == "no_error"
    assert response.diagnosis is None


def test_explain_a_successful_execution_is_no_error(shell: LabShell) -> None:
    outcome = shell.run("pwd")
    response = SVC.explain_error(shell.db, shell.session(), shell.limits, outcome.execution_id, CONFIG)
    assert response.response_type == "no_error"
    assert response.diagnosis is not None and response.diagnosis.kind == "no_error"


def test_foreign_or_unknown_execution_is_not_found(shell: LabShell, make_shell) -> None:  # type: ignore[no-untyped-def]
    other = make_shell()
    foreign = other.run("cd nope").execution_id
    assert foreign is not None
    with pytest.raises(TutorExecutionNotFoundError):
        SVC.explain_error(shell.db, shell.session(), shell.limits, foreign, CONFIG)
    with pytest.raises(TutorExecutionNotFoundError):
        SVC.explain_error(shell.db, shell.session(), shell.limits,
                          "00000000-0000-4000-8000-000000000000", CONFIG)


def test_suggestions_offer_explanation_only_with_a_recent_error(shell: LabShell) -> None:
    registry: AIModelRegistry = make_registry(ScriptedPredictor())
    clean = SVC.suggestions(shell.db, shell.session(), shell.limits, CONFIG, registry)
    assert clean.last_error is None
    assert all(item.id != "explain_last_error" for item in clean.suggestions)
    assert clean.model_available is True and clean.model_version == "2.0.0-test"
    shell.run("cd nope")
    with_error = SVC.suggestions(shell.db, shell.session(), shell.limits, CONFIG, registry)
    assert with_error.last_error is not None
    assert with_error.suggestions[0].id == "explain_last_error"
    assert with_error.suggestions[0].execution_id == with_error.last_error.execution_id


def test_suggestions_report_an_unavailable_model(shell: LabShell) -> None:
    result = SVC.suggestions(shell.db, shell.session(), shell.limits, CONFIG, make_registry(None, None))
    assert result.model_available is False and result.model_version is None


def test_error_explanation_keeps_working_without_the_model(shell: LabShell) -> None:
    shell.run("cat nota.txt")
    response = SVC.explain_error(shell.db, shell.session(), shell.limits, None, CONFIG)
    assert response.response_type == "error_explanation"


def test_fallback_explanation_uses_the_command_registry_without_the_catalog(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(responses, "_catalog_cache", {})
    assert responses.explanation_for_intent("crear_directorio") == COMMAND_REGISTRY["mkdir"].summary


# ---------------------------------------------------------------------------
# Limite de peticiones (§9)
# ---------------------------------------------------------------------------
class _Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_rate_limiter_counts_per_session_in_a_sliding_window() -> None:
    clock = _Clock()
    limiter = TutorRateLimiter(window_seconds=60, clock=clock)
    assert [limiter.allow("a", 2) for _ in range(3)] == [True, True, False]
    assert limiter.allow("b", 2) is True  # otra sesion tiene su propio contador
    clock.now += 61
    assert limiter.allow("a", 2) is True


def test_rate_limiter_reset_clears_everything() -> None:
    limiter = TutorRateLimiter(window_seconds=60, clock=_Clock())
    limiter.allow("a", 1)
    limiter.reset()
    assert limiter.allow("a", 1) is True


# ---------------------------------------------------------------------------
# Seguridad estatica: el paquete del tutor no ejecuta ni escribe (§4, §9)
# ---------------------------------------------------------------------------
TUTOR_SOURCES = sorted((BACKEND_DIR / "app" / "services" / "tutor").rglob("*.py")) + [
    BACKEND_DIR / "app" / "api" / "v1" / "endpoints" / "tutor.py",
]
FORBIDDEN_MODULES = {"subprocess", "os", "pty", "shutil", "socket", "ctypes", "tempfile", "pathlib", "pickle"}
FORBIDDEN_CALLS = {"eval", "exec", "system", "popen", "spawn", "__import__"}
FORBIDDEN_ATTRIBUTES = {"commit", "rollback", "flush", "add", "delete", "execute", "merge"}
FORBIDDEN_IMPORTS = {"app.services.lab.engine", "app.services.lab.facade"}


def _violations(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in FORBIDDEN_MODULES or alias.name in FORBIDDEN_IMPORTS:
                    found.append(f"import {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module.split(".")[0] in FORBIDDEN_MODULES or module in FORBIDDEN_IMPORTS:
                found.append(f"from {module} import ...")
            for alias in node.names:
                if alias.name in {"engine", "session_lock", "facade"} and module.startswith("app.services.lab"):
                    found.append(f"from {module} import {alias.name}")
        elif isinstance(node, ast.Call):
            func = node.func
            name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None
            if name in FORBIDDEN_CALLS:
                found.append(f"call {name}()")
            if isinstance(func, ast.Attribute) and func.attr in FORBIDDEN_ATTRIBUTES:
                found.append(f"call .{func.attr}()")
        elif isinstance(node, ast.Name) and node.id in {"eval", "exec", "__import__", "session_lock"}:
            found.append(f"name {node.id}")
    return found


@pytest.mark.parametrize("path", TUTOR_SOURCES, ids=lambda p: p.name)
def test_tutor_source_has_no_execution_writes_or_locks(path: Path) -> None:
    assert _violations(path) == []
