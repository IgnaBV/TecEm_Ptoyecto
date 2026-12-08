"""Diagnostico de una ejecucion registrada (docs/CONTRACT_PHASE5.md §7).

Clasifica una ejecucion real de ``lab_command_executions`` con su ``status``, con
el resultado de volver a analizar ``raw_input`` con ``parse_command`` (funcion
pura) y con los textos REALES de ``stderr`` que producen los comandos y el VFS.
Las coincidencias se calculan con el VFS ACTUAL, y el mensaje lo indica.
Nunca ejecuta nada.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

from app.services.lab.commands import COMMAND_REGISTRY
from app.services.lab.limits import LabLimits
from app.services.lab.parser import SHELL_CONSTRUCT_MESSAGES, find_shell_construct, parse_command
from app.services.tutor.context import RecentExecution, TutorContext
from app.services.tutor.interpretation import recursive_option_hint
from app.services.tutor.validation import similar_names, validate_recommendation

# Textos reales de stderr (commands/*.py, vfs.py).
NOT_FOUND_TEXT = "No existe el archivo o el directorio"
ALREADY_EXISTS_TEXT = "El archivo ya existe"
IS_A_DIRECTORY_TEXT = "Es un directorio"
NOT_A_DIRECTORY_TEXT = "No es un directorio"
UNCLOSED_QUOTES_TEXT = "comillas sin cerrar"
PROTECTED_TEXTS = ("protegido", "Operación no permitida")

# Comandos cuyo operando que no existe es un directorio / un archivo.
DIRECTORY_COMMANDS = frozenset({"cd", "ls", "mkdir"})
INTENT_BY_COMMAND: dict[str, str] = {
    "cd": "cambiar_directorio",
    "ls": "listar_archivos",
    "cat": "leer_archivo",
    "rm": "eliminar_archivo",
    "cp": "copiar_archivo",
    "mv": "mover_archivo",
}
MAX_CANDIDATES = 5


@dataclass(frozen=True)
class Diagnosis:
    kind: str
    title: str
    message: str
    execution_id: str | None
    raw_input: str
    status: str
    exit_code: int
    stderr: str
    command_name: str | None = None
    notes: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    candidates: tuple[str, ...] = ()
    # Solo si pasa la validacion del §6 (insertable en la terminal).
    command: str | None = None


def _operands(record: RecentExecution, parsed_operands: list[str], parsed_ok: bool) -> list[str]:
    if parsed_ok:
        return list(parsed_operands)
    return [arg for arg in record.args if arg != "--"]


def _suggest(name: str, operands: list[str], missing: str, candidate: str,
             ctx: TutorContext, limits: LabLimits) -> str | None:
    """Comando corregido con ``candidate`` en lugar de ``missing``, solo si es valido."""
    intent = INTENT_BY_COMMAND.get(name)
    if intent is None:
        return None
    replaced = list(operands)
    if missing in replaced:
        replaced[replaced.index(missing)] = candidate
    result = validate_recommendation(intent, replaced, ctx, limits)
    return result.command if result.ok else None


def _make(record: RecentExecution, kind: str, title: str, message: str, **extra: object) -> Diagnosis:
    return Diagnosis(
        kind=kind,
        title=title,
        message=message,
        execution_id=record.id,
        raw_input=record.raw_input,
        status=record.status,
        exit_code=record.exit_code,
        stderr=record.stderr,
        **extra,  # type: ignore[arg-type]
    )


def diagnose(record: RecentExecution, ctx: TutorContext, limits: LabLimits) -> Diagnosis:
    """Diagnostico de ``record`` frente al VFS actual de ``ctx`` (solo lectura)."""
    if record.exit_code == 0:
        return _make(record, "no_error", "Sin errores", "Esa orden terminó correctamente.")

    parsed = parse_command(
        record.raw_input,
        known_commands=COMMAND_REGISTRY.keys(),
        max_length=limits.max_command_length,
        max_args=limits.max_args,
    )
    name = parsed.name if parsed.name is not None else record.command
    if name is None and record.raw_input.strip():
        # Comando desconocido: el parser no lo identifica, pero el nombre tecleado sirve de pista.
        name = record.raw_input.strip().split()[0]
    operands = _operands(record, parsed.operands, parsed.ok)
    stderr = record.stderr

    construct, _ = find_shell_construct(record.raw_input)
    if construct is not None and record.status == "syntax_error":
        return _make(record, "shell_construct", "Construcción de shell no disponible",
                     SHELL_CONSTRUCT_MESSAGES[construct], command_name=name)

    if record.status == "unknown_command":
        return _unknown_command(record, name or "")

    if record.status == "unsupported":
        return _unsupported_option(record, name)

    if UNCLOSED_QUOTES_TEXT in stderr:
        return _make(record, "unclosed_quotes", "Comillas sin cerrar",
                     "Hay unas comillas sin cerrar. Ciérralas para que el nombre se entienda.",
                     command_name=name)

    if record.status == "syntax_error":
        if "falta" in stderr:
            return _make(record, "missing_operand", "Faltan datos",
                         "A este comando le faltan datos para funcionar.", command_name=name)
        if "demasiados argumentos" in stderr:
            return _make(record, "too_many_arguments", "Demasiados datos",
                         "Has escrito más datos de los que admite este comando.", command_name=name)
        return _generic(record, name, stderr)

    if NOT_FOUND_TEXT in stderr:
        return _not_found(record, name, operands, ctx, limits)
    if ALREADY_EXISTS_TEXT in stderr:
        return _make(record, "already_exists", "Ese nombre ya existe",
                     "Ya existe un elemento con ese nombre aquí. Elige otro nombre.",
                     command_name=name, notes=("Usa `ls` para ver los nombres que ya existen.",))
    if "directorio no está vacío" in stderr:
        return _make(record, "invalid_operation", "La carpeta tiene contenido",
                     "rmdir solo elimina carpetas vacías. Revisa el contenido con ls; "
                     "si quieres borrarlo también, usa rm -r. No hay papelera.", command_name=name)
    if "contiene el directorio actual" in stderr or "directorio protegido o actual" in stderr:
        return _make(record, "protected", "Revisa tu ubicación",
                     "No puedes borrar la carpeta actual, sus antecesoras ni las rutas protegidas. "
                     "Consulta pwd y sal de la carpeta con cd antes de intentar borrarla.", command_name=name)
    if IS_A_DIRECTORY_TEXT in stderr:
        message = "Es una carpeta, no un archivo. Usa `ls` para ver lo que contiene."
        if name == "rm":
            message = "Es una carpeta. Usa rmdir si está vacía o rm -r para borrar también su contenido. No hay papelera."
        elif name == "cp":
            message = "Es una carpeta. En este laboratorio cp solo copia archivos sueltos."
        return _make(record, "is_a_directory", "Eso es una carpeta", message, command_name=name)
    if NOT_A_DIRECTORY_TEXT in stderr:
        return _make(record, "not_a_directory", "Eso no es una carpeta",
                     "Eso es un archivo: no se puede entrar en él ni meter nada dentro.",
                     command_name=name)
    if any(text in stderr for text in PROTECTED_TEXTS):
        return _make(record, "protected", "Carpeta protegida",
                     "Esa carpeta está protegida en el laboratorio y no se puede modificar.",
                     command_name=name)
    return _generic(record, name, stderr)


def _generic(record: RecentExecution, name: str | None, stderr: str) -> Diagnosis:
    first_line = stderr.strip().splitlines()[0] if stderr.strip() else ""
    notes = (f"Mensaje del laboratorio: {first_line}",) if first_line else ()
    return _make(record, "invalid_operation", "La orden no se pudo completar",
                 "El laboratorio no pudo completar esta orden.", command_name=name, notes=notes)


def _unknown_command(record: RecentExecution, name: str) -> Diagnosis:
    closest = difflib.get_close_matches(name, list(COMMAND_REGISTRY), n=3, cutoff=0.6)
    notes: list[str] = []
    if closest:
        notes.append("¿Quizás quisiste decir " + ", ".join(f"`{c}`" for c in closest) + "?")
    shown = name or "''"
    return _make(
        record, "unknown_command", "Comando desconocido",
        f"No conozco el comando `{shown}`.",
        command_name=None, notes=tuple(notes),
    )


def _unsupported_option(record: RecentExecution, name: str | None) -> Diagnosis:
    quoted = re.search(r"«([^»]+)»", record.stderr)
    option = quoted.group(1) if quoted else "?"
    notes: list[str] = []
    hint = recursive_option_hint(name, option)
    if hint is not None:
        notes.append(hint)
    if name in COMMAND_REGISTRY:
        notes.append(f"Sin esa opción, `{name}` funciona así: `{COMMAND_REGISTRY[name].usage}`")
    return _make(
        record, "unsupported_option", "Opción no disponible",
        f"La opción `{option}` todavía no está disponible en esta versión del laboratorio.",
        command_name=name, notes=tuple(notes),
    )


def _not_found(record: RecentExecution, name: str | None, operands: list[str],
               ctx: TutorContext, limits: LabLimits) -> Diagnosis:
    dirs: bool | None
    if name in DIRECTORY_COMMANDS:
        dirs = True
    elif name == "mv":
        dirs = None
    else:
        dirs = False
    kind = "directory_not_found" if name in DIRECTORY_COMMANDS else "file_not_found"
    title = "Carpeta no encontrada" if name in DIRECTORY_COMMANDS else "Archivo no encontrado"
    missing = next((op for op in operands if not ctx.lookup(op)[0]), None)
    if missing is None:
        return _make(record, kind, title,
                     "No encuentro esa ruta ahora mismo. Revisa las carpetas intermedias del camino.",
                     command_name=name, notes=("Usa `ls` para ver qué hay en el directorio actual.",))

    similar = similar_names(ctx, missing, dirs=dirs)
    candidates = tuple(similar[:MAX_CANDIDATES])
    if len(similar) == 1:
        candidate = similar[0]
        _, is_dir = ctx.lookup(candidate)
        noun, named, pronoun = ("una carpeta", "llamada", "ella") if is_dir else ("un archivo", "llamado", "él")
        message = f"No encuentro `{missing}` aquí. Ahora mismo hay {noun} {named} `{candidate}`."
        notes = [f"Si te referías a {pronoun}, puedes usar la orden de abajo."]
        command = _suggest(name or "", operands, missing, candidate, ctx, limits)
        return _make(record, kind, title, message, command_name=name, notes=tuple(notes),
                     candidates=candidates, command=command)
    if similar:
        listed = ", ".join(f"`{c}`" for c in candidates)
        return _make(record, kind, title, f"No encuentro `{missing}` aquí.", command_name=name,
                     notes=(f"Ahora mismo hay nombres parecidos: {listed}.",), candidates=candidates)
    return _make(record, kind, title, f"No encuentro `{missing}` aquí.", command_name=name,
                 notes=("Usa `ls` para ver qué hay en el directorio actual.",))
