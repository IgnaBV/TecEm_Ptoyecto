"""Tutor contra el modelo educativo REAL 2.0.0 (docs/CONTRACT_PHASE5.md §11).

No se simula nada: el clasificador decide la intencion. Las reglas solo extraen
operandos, validan contra el VFS, detectan lo no soportado y diagnostican.
Se omite si faltan los artefactos en machine_learning/trained_models.

Errores REALES observados y documentados (no se corrigen con casos especiales):
- "borra la carpeta proyectos con todo su contenido" -> el modelo acepta
  listar_archivos (confianza 0,60). El tutor lo bloquea con la regla de §6.5 y no
  recomienda ningun comando.
- "Pon en pantalla lo que hay aqui" -> el modelo acepta limpiar_terminal (deberia
  ser listar_archivos). Se marca como xfail estricto para que quede visible.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import BACKEND_DIR, Settings
from app.main import create_app
from app.services.ai.registry import AIModelRegistry, get_ai_registry, load_registry
from app.services.tutor.interpretation import classify
from app.services.tutor.service import TutorConfig, TutorService
from app.services.tutor.responses import NEGATION_NOTE
from tests.lab_support import LAB, LabShell, execute, new_session

REAL_MODELS_DIR: Path = (BACKEND_DIR / ".." / "machine_learning" / "trained_models").resolve()
REAL_AVAILABLE = (REAL_MODELS_DIR / "educational_pipeline.joblib").is_file() and (
    REAL_MODELS_DIR / "educational_metadata.json"
).is_file()

pytestmark = [
    pytest.mark.real_model,
    pytest.mark.skipif(not REAL_AVAILABLE, reason="artefactos del modelo educativo real no disponibles"),
]

SVC = TutorService()
CONFIG = TutorConfig(context_entries=50, context_history=5)


@pytest.fixture(scope="module")
def real_registry() -> AIModelRegistry:
    registry = load_registry(Settings(ML_MODELS_DIR=str(REAL_MODELS_DIR)))
    assert registry.educational.available, registry.educational.error
    assert registry.educational.version == "2.0.0"
    return registry


@pytest.fixture
def lab() -> Iterator[LabShell]:
    shell = LabShell()
    yield shell
    shell.close()


def ask(lab: LabShell, registry: AIModelRegistry, text: str) -> Any:
    return SVC.answer_message(lab.db, lab.session(), lab.limits, text, registry, CONFIG)


# ---------------------------------------------------------------------------
# Las 10 intenciones con frases naturales
# ---------------------------------------------------------------------------
INTENT_CASES = [
    ("Quiero crear una carpeta llamada proyectos", (), "crear_directorio", "mkdir proyectos"),
    ("Crea un archivo llamado notas.txt", (), "crear_archivo", "touch notas.txt"),
    ("Entra a la carpeta documentos", (), "cambiar_directorio", "cd documentos"),
    ("Lee el archivo readme.txt", (), "leer_archivo", "cat readme.txt"),
    ("Copia notas.txt como respaldo.txt", ("touch notas.txt",), "copiar_archivo", "cp notas.txt respaldo.txt"),
    ("Renombra notas.txt a tareas.txt", ("touch notas.txt",), "mover_archivo", "mv notas.txt tareas.txt"),
    ("Quiero borrar el archivo notas.txt", ("touch notas.txt",), "eliminar_archivo", "rm notas.txt"),
    ("Lista los archivos de documentos", (), "listar_archivos", "ls documentos"),
    ("En qué carpeta estoy", (), "consultar_ubicacion", "pwd"),
    ("Limpia la pantalla", (), "limpiar_terminal", "clear"),
]


@pytest.mark.parametrize(("text", "setup", "intent", "command"), INTENT_CASES, ids=[c[2] for c in INTENT_CASES])
def test_each_intent_becomes_its_command(
    lab: LabShell, real_registry: AIModelRegistry, text: str, setup: tuple[str, ...], intent: str, command: str
) -> None:
    lab.ok(*setup)
    response = ask(lab, real_registry, text)
    assert response.source == "model"
    assert response.intent == intent
    assert response.command == command
    assert response.can_insert is True


# ---------------------------------------------------------------------------
# Extraccion: mayusculas, extensiones, espacios y pronombres
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("text", "command"),
    [
        ("Crea un archivo llamado Notas.TXT", "touch Notas.TXT"),
        ("Crea una carpeta llamada ProyectosWeb", "mkdir ProyectosWeb"),
        ("Crea una carpeta llamada Mis Fotos", "mkdir 'Mis Fotos'"),
        ("Quiero hacer un directorio nuevo llamado tests", "mkdir tests"),
        ("Crea el fichero notas.md", "touch notas.md"),
        ("Sube un nivel", "cd .."),
        ("Vete a la carpeta padre", "cd .."),
    ],
)
def test_names_keep_case_extension_and_spaces(lab: LabShell, real_registry: AIModelRegistry,
                                              text: str, command: str) -> None:
    response = ask(lab, real_registry, text)
    assert response.command == command, response.message


# ---------------------------------------------------------------------------
# Parametros que faltan: pregunta concreta, nunca un nombre inventado
# ---------------------------------------------------------------------------
def test_missing_both_operands_asks_which_file_and_the_copy_name(lab: LabShell,
                                                                 real_registry: AIModelRegistry) -> None:
    response = ask(lab, real_registry, "Quiero copiar un archivo")
    assert response.status == "clarification_required"
    assert response.response_type == "clarification"
    assert response.missing_parameters == ["archivo de origen", "nombre de la copia"]
    assert "copiar" in response.message
    assert response.command is None and response.can_insert is False


def test_missing_copy_name_asks_for_the_name_of_the_copy(lab: LabShell,
                                                         real_registry: AIModelRegistry) -> None:
    lab.ok("touch notas.txt")
    response = ask(lab, real_registry, "Copia notas.txt")
    assert response.missing_parameters == ["nombre de la copia"]
    assert "notas.txt" in response.message
    assert response.command is None


# ---------------------------------------------------------------------------
# Fuera de dominio, negacion y varias intenciones
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("text", ["Como hago una pizza", "No quiero crear ninguna carpeta"])
def test_out_of_domain_and_negated_requests_get_no_command(lab: LabShell, real_registry: AIModelRegistry,
                                                           text: str) -> None:
    response = ask(lab, real_registry, text)
    assert response.status == "out_of_scope"
    assert response.command is None


def test_negated_request_says_no_command_will_be_recommended(lab: LabShell,
                                                             real_registry: AIModelRegistry) -> None:
    response = ask(lab, real_registry, "No quiero borrar nada")
    assert response.status == "out_of_scope"
    # La negacion se dice una sola vez: en el mensaje del modelo o en la nota, nunca en ambos.
    message_says_it = "no te recomiend" in response.message.lower()
    assert message_says_it != (NEGATION_NOTE in response.notes)
    assert response.command is None


def test_multi_intent_is_not_recommended(lab: LabShell, real_registry: AIModelRegistry) -> None:
    response = ask(lab, real_registry, "Crea una carpeta y borra el archivo")
    assert response.status == "clarification_required"
    assert response.response_type == "abstention"
    assert response.command is None


def test_deleting_a_directory_with_its_contents_is_never_recommended(lab: LabShell,
                                                                     real_registry: AIModelRegistry) -> None:
    lab.ok("mkdir proyectos")
    response = ask(lab, real_registry, "borra la carpeta proyectos con todo su contenido")
    assert response.response_type == "unsupported_command"
    assert response.command is None
    assert "rm -r" in response.message


@pytest.mark.parametrize(
    "text",
    ["rm -r proyectos", "ls -la", "usa grep para buscar", "Quiero borrar la carpeta documentos"],
)
def test_unsupported_or_ambiguous_deletes_never_yield_a_command(lab: LabShell, real_registry: AIModelRegistry,
                                                                 text: str) -> None:
    response = ask(lab, real_registry, text)
    assert response.command is None
    assert response.source in {"rules", "model"}


def test_unsupported_commands_are_answered_by_rules(lab: LabShell, real_registry: AIModelRegistry) -> None:
    response = ask(lab, real_registry, "usa grep para buscar")
    assert response.response_type == "unsupported_command"
    assert response.source == "rules"


# ---------------------------------------------------------------------------
# Errores reales del modelo (documentados, visibles como xfail)
# ---------------------------------------------------------------------------
@pytest.mark.xfail(
    strict=True,
    reason="Error real del modelo 2.0.0: 'lo que hay aqui' se clasifica como limpiar_terminal.",
)
def test_show_what_is_here_should_list_the_directory(lab: LabShell, real_registry: AIModelRegistry) -> None:
    response = ask(lab, real_registry, "Pon en pantalla lo que hay aqui")
    assert response.intent == "listar_archivos"


# ---------------------------------------------------------------------------
# Ruta completa por el endpoint, con el modelo real
# ---------------------------------------------------------------------------
def test_real_model_through_the_endpoint(real_registry: AIModelRegistry) -> None:
    app = create_app()
    app.dependency_overrides[get_ai_registry] = lambda: real_registry
    with TestClient(app) as client:
        session_id, headers = new_session(client)
        execute(client, session_id, headers, "touch notas.txt")
        response = client.post(
            f"{LAB}/sessions/{session_id}/tutor/message",
            json={"message": "Quiero crear una carpeta llamada proyectos"},
            headers=headers,
        )
    assert response.status_code == 200
    body = response.json()
    assert body["command"] == "mkdir proyectos"
    assert body["can_insert"] is True
    assert "confidence" not in response.text and "probab" not in response.text


def test_classifier_is_only_called_for_real_input(real_registry: AIModelRegistry) -> None:
    outcome = classify("Crea un archivo llamado notas.txt", real_registry)
    assert outcome.available and outcome.accepted and outcome.intent == "crear_archivo"
