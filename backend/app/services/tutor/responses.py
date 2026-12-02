"""Construccion de las respuestas del tutor (docs/CONTRACT_PHASE5.md §8 y §9).

Todo se construye con plantillas. La explicacion sale del catalogo educativo
(``machine_learning.educational_model.catalog.CATALOG``, el mismo que usa el
predictor) y, si no esta disponible, del registro de comandos del laboratorio.
La sintaxis y los ejemplos salen siempre de ``COMMAND_REGISTRY``. Nunca se
muestran probabilidades.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable, Mapping
from typing import Any

from app.core.config import get_settings
from app.schemas.tutor import TutorDiagnosis, TutorResponse
from app.services.ai.ml_path import ensure_ml_package_importable
from app.services.lab.commands import COMMAND_REGISTRY
from app.services.lab.limits import LabLimits
from app.services.tutor.parameters import build_command
from app.services.tutor.validation import NO_TRASH_WARNING, ValidationResult, check_syntax

logger = logging.getLogger("rootquest.tutor")

NEGATION_NOTE = "No te recomendaré ningún comando para algo que indicas que no quieres hacer."
SUPPORTED_NOTE_PREFIX = "Comandos disponibles en el laboratorio: "
_BAD_CHARS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
# Mensaje del modelo que ya dice que no se recomienda ningun comando (out_of_scope_negation).
_NEGATION_CONVEYED = re.compile(r"no te recomiend|no quieres", re.IGNORECASE)
_OPTION_IN_TEXT = re.compile(r"(?<!\w)-[a-zA-Z]\b")
_CD_DASH_IN_TEXT = re.compile(r"(?<!\w)cd -(?![\w-])")  # `cd -` no esta en el simulador

# Intencion del modelo -> comando del laboratorio (respaldo si no hay catalogo).
INTENT_COMMAND: dict[str, str] = {
    "crear_directorio": "mkdir",
    "crear_archivo": "touch",
    "listar_archivos": "ls",
    "cambiar_directorio": "cd",
    "consultar_ubicacion": "pwd",
    "eliminar_archivo": "rm",
    "copiar_archivo": "cp",
    "mover_archivo": "mv",
    "leer_archivo": "cat",
    "limpiar_terminal": "clear",
}
INTENT_TITLES: dict[str, str] = {
    "crear_directorio": "Crear una carpeta",
    "crear_archivo": "Crear un archivo",
    "listar_archivos": "Ver lo que hay en una carpeta",
    "cambiar_directorio": "Cambiar de carpeta",
    "consultar_ubicacion": "Ver dónde estás",
    "eliminar_archivo": "Borrar un archivo",
    "copiar_archivo": "Copiar un archivo",
    "mover_archivo": "Mover o renombrar un archivo o directorio",
    "leer_archivo": "Leer un archivo",
    "limpiar_terminal": "Limpiar la terminal",
}

_catalog_cache: Mapping[str, Mapping[str, str]] | None = None


def catalog() -> Mapping[str, Mapping[str, str]]:
    """Catalogo educativo, cargado de forma perezosa. Vacio si ML no se puede importar."""
    global _catalog_cache
    if _catalog_cache is None:
        try:
            ensure_ml_package_importable(get_settings().ml_package_root_path)
            from machine_learning.educational_model.catalog import CATALOG

            _catalog_cache = CATALOG
        except Exception:  # noqa: BLE001 - el tutor sigue funcionando con el registro
            logger.warning("Catálogo educativo no disponible; se usa el registro del laboratorio.")
            _catalog_cache = {}
    return _catalog_cache


# ---------------------------------------------------------------------------
# Saneado de texto (§9)
# ---------------------------------------------------------------------------
def clean(text: str | None) -> str | None:
    """Quita controles y ESC; conserva los saltos de linea."""
    if text is None:
        return None
    return _BAD_CHARS.sub("", text)


def _clean_all(values: Iterable[str]) -> list[str]:
    return [cleaned for value in values if (cleaned := clean(value)) is not None and cleaned]


def _command(value: str | None) -> str | None:
    cleaned = clean(value)
    if cleaned is None or "\n" in cleaned or not cleaned.strip():
        return None
    return cleaned


# ---------------------------------------------------------------------------
# Datos del catalogo y del registro
# ---------------------------------------------------------------------------
def command_for_intent(intent: str) -> str | None:
    entry = catalog().get(intent)
    if entry is not None and entry.get("command"):
        return entry["command"]
    return INTENT_COMMAND.get(intent)


def explanation_for_intent(intent: str) -> str | None:
    entry = catalog().get(intent)
    if entry is not None and entry.get("explanation"):
        return entry["explanation"]
    name = command_for_intent(intent)
    return COMMAND_REGISTRY[name].summary if name in COMMAND_REGISTRY else None


def _valid_example(example: str | None, limits: LabLimits) -> str | None:
    if example and check_syntax(example, limits):
        return example
    return None


def example_for_intent(intent: str, limits: LabLimits) -> str | None:
    """Ejemplo del catalogo si pasa el parser del simulador; si no, el del registro."""
    entry = catalog().get(intent)
    if entry is not None:
        example = _valid_example(entry.get("example"), limits)
        if example is not None:
            return example
    return example_for_command(command_for_intent(intent), limits)


def example_for_command(name: str | None, limits: LabLimits) -> str | None:
    if name not in COMMAND_REGISTRY:
        return None
    for example in COMMAND_REGISTRY[name].examples:
        if _valid_example(example, limits):
            return example
    return None


def syntax_for_command(name: str | None) -> str | None:
    return COMMAND_REGISTRY[name].usage if name in COMMAND_REGISTRY else None


def _join_items(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " y " + items[-1]


def _explanation_notes(explanation: str | None) -> list[str]:
    """Avisa de las opciones y de `cd -` que mencione la explicacion y el simulador no tiene."""
    if not explanation:
        return []
    notes: list[str] = []
    options = list(dict.fromkeys(_OPTION_IN_TEXT.findall(explanation)))
    if len(options) == 1:
        notes.append(f"En este laboratorio la opción {options[0]} todavía no está disponible.")
    elif options:
        notes.append(f"En este laboratorio las opciones {_join_items(options)} todavía no están disponibles.")
    if _CD_DASH_IN_TEXT.search(explanation):
        notes.append("En este laboratorio `cd -` todavía no está disponible.")
    return notes


# ---------------------------------------------------------------------------
# Constructor comun
# ---------------------------------------------------------------------------
def make(
    *,
    status: str,
    response_type: str,
    source: str,
    title: str,
    message: str,
    intent: str | None = None,
    explanation: str | None = None,
    command: str | None = None,
    syntax: str | None = None,
    example: str | None = None,
    notes: Iterable[str] = (),
    warnings: Iterable[str] = (),
    missing: Iterable[str] = (),
    candidates: Iterable[str] = (),
    context_used: bool = False,
    diagnosis: TutorDiagnosis | None = None,
) -> TutorResponse:
    cmd = _command(command)
    return TutorResponse(
        status=status,  # type: ignore[arg-type]
        response_type=response_type,  # type: ignore[arg-type]
        source=source,  # type: ignore[arg-type]
        intent=intent,
        title=clean(title) or "",
        message=clean(message) or "",
        explanation=clean(explanation),
        command=cmd,
        syntax=clean(syntax),
        example=clean(example),
        notes=_clean_all(notes),
        warnings=_clean_all(warnings),
        missing_parameters=_clean_all(missing),
        candidates=_clean_all(candidates),
        can_insert=cmd is not None,
        context_used=context_used,
        diagnosis=diagnosis,
    )


# ---------------------------------------------------------------------------
# Respuestas segun el §8.1
# ---------------------------------------------------------------------------
def model_unavailable() -> TutorResponse:
    return make(
        status="model_unavailable",
        response_type="abstention",
        source="rules",
        title="Modelo no disponible",
        message=(
            "El asistente que interpreta frases no está disponible ahora mismo. "
            "Puedes usar la ayuda rápida (comandos, moverte o crear) o pedir la explicación del último error."
        ),
        notes=["Escribe `help` en la terminal para ver los comandos disponibles."],
    )


def abstention(reason: str, predictor_message: str, *, negated: bool) -> TutorResponse:
    if reason == "out_of_scope":
        return make(
            status="out_of_scope",
            response_type="abstention",
            source="model",
            title="Eso no es una orden del laboratorio",
            message=predictor_message,
            notes=[NEGATION_NOTE] if negated and not _NEGATION_CONVEYED.search(predictor_message) else [],
        )
    return make(
        status="clarification_required",
        response_type="abstention",
        source="model",
        title="Necesito más detalles",
        message=predictor_message,
    )


def coherence_clarification() -> TutorResponse:
    return make(
        status="clarification_required",
        response_type="clarification",
        source="rules",
        title="¿Qué quieres hacer exactamente?",
        message=(
            "No estoy seguro de qué orden corresponde a lo que pides. Dilo con otras palabras "
            "e incluye el nombre exacto del archivo o de la carpeta."
        ),
    )


def clarification(
    *,
    intent: str | None,
    message: str,
    missing: Iterable[str] = (),
    candidates: Iterable[str] = (),
    notes: Iterable[str] = (),
    warnings: Iterable[str] = (),
    context_used: bool = False,
    title: str | None = None,
) -> TutorResponse:
    return make(
        status="clarification_required",
        response_type="clarification",
        source="model",
        intent=intent,
        title=title or INTENT_TITLES.get(intent or "", "Necesito más detalles"),
        message=message,
        missing=missing,
        candidates=candidates,
        notes=notes,
        warnings=warnings,
        context_used=context_used,
    )


def generic_example(intent: str, limits: LabLimits) -> TutorResponse:
    command = command_for_intent(intent)
    return make(
        status="answered",
        response_type="generic_example",
        source="model",
        intent=intent,
        title=INTENT_TITLES.get(intent, "Ayuda"),
        message=f"Así funciona `{command}`.",
        explanation=explanation_for_intent(intent),
        syntax=syntax_for_command(command),
        example=example_for_intent(intent, limits),
        notes=["Dime el nombre que quieres usar y te preparo la orden."]
        + _explanation_notes(explanation_for_intent(intent)),
    )


def command_recommendation(
    intent: str, result: ValidationResult, limits: LabLimits, *, context_used: bool = True
) -> TutorResponse:
    name = command_for_intent(intent)
    return make(
        status="answered",
        response_type="command_recommendation",
        source="model",
        intent=intent,
        title=INTENT_TITLES.get(intent, "Orden recomendada"),
        message="Puedes usar esta orden. Revísala antes de ejecutarla.",
        explanation=explanation_for_intent(intent),
        command=result.command,
        syntax=syntax_for_command(name),
        example=example_for_intent(intent, limits),
        notes=list(result.notes) + _explanation_notes(explanation_for_intent(intent)),
        warnings=result.warnings,
        context_used=context_used,
    )


def validation_clarification(intent: str, result: ValidationResult) -> TutorResponse:
    warnings = list(result.warnings)
    # §6.2: en un borrado el aviso de que no hay papelera aparece siempre.
    if intent == "eliminar_archivo" and NO_TRASH_WARNING not in warnings:
        warnings.append(NO_TRASH_WARNING)
    return clarification(
        intent=intent,
        message=result.message,
        candidates=result.candidates,
        notes=result.notes,
        warnings=warnings,
        context_used=True,
    )


def unsupported(finding: Any, limits: LabLimits) -> TutorResponse:
    """Respuesta de §6.5 para comandos, opciones o borrados recursivos no soportados."""
    supported = ", ".join(f"`{name}`" for name in COMMAND_REGISTRY)
    if finding.kind == "recursive_delete":
        return make(
            status="answered",
            response_type="unsupported_command",
            source="rules",
            title="Borrar una carpeta con su contenido",
            message=(
                "En este laboratorio `rm` solo borra archivos. Borrar una carpeta con todo lo que "
                "contiene (`rm -r`) todavía no está disponible."
            ),
            syntax=syntax_for_command("rm"),
            example=example_for_command("rm", limits),
            notes=["Para borrar un archivo suelto usa `rm` seguido de su nombre."],
            warnings=[NO_TRASH_WARNING],
        )
    if finding.kind == "option":
        notes = [finding.hint] if finding.hint else []
        command = finding.command
        if command:
            notes.append(f"Sin esa opción, `{command}` funciona así: `{syntax_for_command(command)}`")
        return make(
            status="answered",
            response_type="unsupported_command",
            source="rules",
            title="Opción no disponible",
            message=f"La opción `{finding.name}` todavía no está disponible en `{command}`.",
            syntax=syntax_for_command(command),
            example=example_for_command(command, limits),
            notes=notes,
        )
    return make(
        status="answered",
        response_type="unsupported_command",
        source="rules",
        title="Comando no disponible",
        message=f"`{finding.name}` todavía no está disponible en el laboratorio.",
        notes=[finding.hint, SUPPORTED_NOTE_PREFIX + supported] if finding.hint else [SUPPORTED_NOTE_PREFIX + supported],
    )


def quick_help(topic: str, dir_names: list[str], limits: LabLimits) -> TutorResponse:
    if topic == "commands":
        lines = [f"- `{spec.name}`: {spec.summary}" for spec in COMMAND_REGISTRY.values()]
        return make(
            status="answered", response_type="quick_help", source="rules",
            title="Comandos disponibles", message="Estos son los comandos del laboratorio:",
            explanation="\n".join(lines),
        )
    if topic == "navigation":
        lines = [
            f"- `{COMMAND_REGISTRY['pwd'].usage}`: {COMMAND_REGISTRY['pwd'].summary}",
            f"- `{COMMAND_REGISTRY['ls'].usage}`: {COMMAND_REGISTRY['ls'].summary}",
            f"- `{COMMAND_REGISTRY['cd'].usage}`: entra en esa carpeta.",
            "- `cd ..`: sube a la carpeta de arriba.",
            "- `cd`: vuelve a tu carpeta personal.",
        ]
        notes = [f"Aquí puedes entrar en: {', '.join(dir_names[:5])}."] if dir_names else []
        example = build_command("cd", [dir_names[0]]) if dir_names else "cd .."
        return make(
            status="answered", response_type="quick_help", source="rules",
            title="Moverte entre carpetas", message="Para moverte por el laboratorio usa:",
            explanation="\n".join(lines), example=example, notes=notes, context_used=True,
        )
    lines = [
        f"- `{COMMAND_REGISTRY['mkdir'].usage}`: {COMMAND_REGISTRY['mkdir'].summary}",
        f"- `{COMMAND_REGISTRY['touch'].usage}`: {COMMAND_REGISTRY['touch'].summary}",
    ]
    return make(
        status="answered", response_type="quick_help", source="rules",
        title="Crear carpetas y archivos", message="Para crear elementos usa:",
        explanation="\n".join(lines),
        example=example_for_command("mkdir", limits),
        notes=["Si el nombre tiene espacios, ponlo entre comillas: mkdir 'Mis Fotos'."],
    )


def error_explanation(diagnosis: Any, limits: LabLimits) -> TutorResponse:
    name = diagnosis.command_name
    return make(
        status="answered",
        response_type="error_explanation",
        source="rules",
        title=diagnosis.title,
        message=diagnosis.message,
        explanation=COMMAND_REGISTRY[name].summary if name in COMMAND_REGISTRY else None,
        command=diagnosis.command,
        syntax=syntax_for_command(name),
        example=example_for_command(name, limits),
        notes=list(diagnosis.notes),
        warnings=list(diagnosis.warnings),
        candidates=list(diagnosis.candidates),
        context_used=True,
        diagnosis=TutorDiagnosis(
            kind=diagnosis.kind,
            execution_id=diagnosis.execution_id,
            raw_input=clean(diagnosis.raw_input) or "",
            status=diagnosis.status,
            exit_code=diagnosis.exit_code,
            stderr=(clean(diagnosis.stderr) or "")[:300],
        ),
    )


def no_error(diagnosis: Any | None) -> TutorResponse:
    if diagnosis is None:
        return make(
            status="answered", response_type="no_error", source="rules",
            title="Sin errores recientes",
            message="No hay ningún error reciente que explicar. Prueba una orden y pídeme ayuda si falla.",
        )
    return make(
        status="answered", response_type="no_error", source="rules",
        title="Sin errores", message="Esa orden terminó correctamente, no hay ningún error que explicar.",
        diagnosis=TutorDiagnosis(
            kind="no_error", execution_id=diagnosis.execution_id,
            raw_input=clean(diagnosis.raw_input) or "", status=diagnosis.status,
            exit_code=diagnosis.exit_code, stderr=(clean(diagnosis.stderr) or "")[:300],
        ),
    )


