"""Validacion de un comando recomendado antes de devolverlo (docs/CONTRACT_PHASE5.md §6).

- §6.1 Sintactica: el parser REAL del simulador debe aceptarlo tal cual.
- §6.2 Contextual: con ``TutorContext.lookup`` (solo lectura).
- §6.3 Seguridad: sin comodines ni rutas fuera del VFS; rm/mv solo con
  operandos explicitos y validos.

Nunca ejecuta nada: solo consulta el VFS ya cargado.
"""

from __future__ import annotations

import difflib
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.services.lab.commands import COMMAND_REGISTRY
from app.services.lab.limits import PROTECTED_PATHS, LabLimits
from app.services.lab.parser import has_control_chars, parse_command
from app.services.lab.vfs import VfsError, VirtualFileSystem
from app.services.tutor.context import TutorContext
from app.services.tutor.parameters import build_command

FUZZY_CUTOFF = 0.75
MAX_SUGGESTIONS = 5
NO_TRASH_WARNING = "No hay papelera: lo que borras desaparece del laboratorio y no se puede recuperar."


@dataclass(frozen=True)
class ValidationResult:
    ok: bool
    command: str | None = None
    reason: str | None = None
    message: str = ""
    candidates: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
    warnings: tuple[str, ...] = field(default=())


# ---------------------------------------------------------------------------
# §6.1 Validacion sintactica
# ---------------------------------------------------------------------------
def check_syntax(command: str, limits: LabLimits, *, expected: Sequence[str] | None = None) -> bool:
    """True si el parser del simulador acepta ``command`` sin opciones (y con ``expected``)."""
    if not command or "\n" in command or has_control_chars(command):
        return False
    if len(command) > limits.max_command_length:
        return False
    parsed = parse_command(
        command,
        known_commands=COMMAND_REGISTRY.keys(),
        max_length=limits.max_command_length,
        max_args=limits.max_args,
    )
    if not parsed.ok or parsed.name not in COMMAND_REGISTRY or "--" in parsed.args:
        return False
    return expected is None or [parsed.name, *parsed.operands] == list(expected)


def valid_example(example: str | None, limits: LabLimits) -> bool:
    return example is not None and check_syntax(example, limits)


def valid_new_name(path: str) -> bool:
    name = path.rstrip("/").rsplit("/", 1)[-1]
    try:
        VirtualFileSystem.validate_name(name)
    except VfsError:
        return False
    return True


# ---------------------------------------------------------------------------
# Coincidencias aproximadas
# ---------------------------------------------------------------------------
def _split(path: str) -> tuple[str, str]:
    stripped = path.rstrip("/") or path
    if "/" not in stripped:
        return "", stripped
    parent, _, name = stripped.rpartition("/")
    return (parent or "/"), name


def similar_names(
    ctx: TutorContext, path: str, *, dirs: bool | None, base: str | None = None
) -> list[str]:
    """Nombres reales parecidos a ``path`` (en su directorio padre), filtrados por tipo."""
    parent, name = _split(path)
    entries = ctx.list_dir(parent or ".", base)
    names = [e.name for e in entries if dirs is None or e.is_dir == dirs]
    matches = difflib.get_close_matches(name, names, n=MAX_SUGGESTIONS, cutoff=FUZZY_CUTOFF)
    if not matches:  # sin distinguir mayusculas (Documentos -> documentos)
        lowered = {n.lower(): n for n in names}
        matches = [lowered[m] for m in difflib.get_close_matches(
            name.lower(), list(lowered), n=MAX_SUGGESTIONS, cutoff=FUZZY_CUTOFF)]
    prefix = "" if not parent else (parent if parent.endswith("/") else parent + "/")
    return [prefix + m for m in matches if prefix + m != path]


def _kind(dirs: bool | None) -> str:
    return "directorio" if dirs else ("archivo" if dirs is False else "archivo o directorio")


def not_found(ctx: TutorContext, path: str, *, dirs: bool | None) -> ValidationResult:
    matches = similar_names(ctx, path, dirs=dirs)
    message = f"No encuentro ningún {_kind(dirs)} llamado `{path}` aquí."
    if len(matches) == 1:
        return ValidationResult(
            ok=False, reason="not_found", candidates=tuple(matches), message=message,
            notes=(f"Ahora mismo hay uno llamado `{matches[0]}`. ¿Te referías a él?",),
        )
    if matches:
        listed = ", ".join(f"`{m}`" for m in matches)
        return ValidationResult(
            ok=False, reason="not_found", candidates=tuple(matches), message=message,
            notes=(f"Ahora mismo hay nombres parecidos: {listed}.",),
        )
    return ValidationResult(
        ok=False, reason="not_found", message=message,
        notes=("Usa `ls` para ver qué hay en el directorio actual.",),
    )


# ---------------------------------------------------------------------------
# §6.2 Validacion contextual
# ---------------------------------------------------------------------------
def _finish(
    name: str, operands: Sequence[str], limits: LabLimits, *, warnings: Sequence[str] = ()
) -> ValidationResult:
    command = build_command(name, operands)
    if command is None or not check_syntax(command, limits, expected=[name, *operands]):
        return ValidationResult(
            ok=False, reason="invalid_syntax",
            message="Ese nombre no se puede usar tal cual en el laboratorio. Prueba con otro nombre.",
        )
    return ValidationResult(ok=True, command=command, warnings=tuple(warnings))


def _check_parent(ctx: TutorContext, path: str) -> ValidationResult | None:
    parent, _ = _split(path)
    if not parent:
        return None
    exists, is_dir = ctx.lookup(parent)
    if not exists:
        return not_found(ctx, parent, dirs=True)
    if not is_dir:
        return ValidationResult(ok=False, reason="not_a_directory",
                                message=f"`{parent}` es un archivo, no un directorio.")
    return None


def _validate_create(intent: str, path: str, ctx: TutorContext, limits: LabLimits) -> ValidationResult:
    name = "mkdir" if intent == "crear_directorio" else "touch"
    if not valid_new_name(path):
        return ValidationResult(ok=False, reason="invalid_name",
                                message=f"`{path}` no es un nombre válido. Prueba con otro nombre.")
    problem = _check_parent(ctx, path)
    if problem is not None:
        return problem
    exists, is_dir = ctx.lookup(path)
    if exists:
        kind = "un directorio" if is_dir else "un archivo"
        return ValidationResult(
            ok=False, reason="already_exists",
            message=f"Ya existe {kind} llamado `{path}`. Elige otro nombre.",
        )
    return _finish(name, [path], limits)


def _validate_dir_target(name: str, path: str, ctx: TutorContext, limits: LabLimits) -> ValidationResult:
    exists, is_dir = ctx.lookup(path)
    if not exists:
        return not_found(ctx, path, dirs=True)
    if not is_dir:
        cat = build_command("cat", [path])
        return ValidationResult(
            ok=False, reason="not_a_directory",
            message=f"`{path}` es un archivo, no un directorio.",
            notes=(f"Para ver su contenido usa `{cat}`.",) if cat else (),
        )
    return _finish(name, [path], limits)


def _validate_file_target(intent: str, path: str, ctx: TutorContext, limits: LabLimits) -> ValidationResult:
    exists, is_dir = ctx.lookup(path)
    if not exists:
        return not_found(ctx, path, dirs=False)
    if intent == "leer_archivo":
        if is_dir:
            return ValidationResult(
                ok=False, reason="is_a_directory",
                message=f"`{path}` es un directorio, no un archivo. Para ver lo que contiene usa `ls`.",
            )
        return _finish("cat", [path], limits)
    # eliminar_archivo
    if is_dir:
        return ValidationResult(
            ok=False, reason="directory_delete",
            message=(f"`{path}` es un directorio. Usa `rmdir` si está vacío o `rm -r` para borrarlo "
                     "con su contenido. Revisa primero con `ls` y sal de la carpeta antes de borrarla."),
            warnings=(NO_TRASH_WARNING,),
        )
    if ctx.resolve_path(path) in PROTECTED_PATHS:
        return ValidationResult(ok=False, reason="protected",
                                message=f"`{path}` está protegido en el laboratorio.")
    return _finish("rm", [path], limits, warnings=[NO_TRASH_WARNING])


def _lands_inside(ctx: TutorContext, source_abs: str, dest: str, dest_is_dir: bool) -> bool:
    """True si mover ``source_abs`` a ``dest`` la dejaría dentro de sí misma (o es ella)."""
    if dest_is_dir:
        target_parent = ctx.resolve_path(dest)
    else:
        parent, _ = _split(dest)
        target_parent = ctx.resolve_path(parent or ".")
    if not target_parent:
        return False
    return target_parent == source_abs or target_parent.startswith(source_abs.rstrip("/") + "/")


def _validate_transfer(intent: str, source: str, dest: str, ctx: TutorContext,
                       limits: LabLimits) -> ValidationResult:
    name = "cp" if intent == "copiar_archivo" else "mv"
    exists, src_is_dir = ctx.lookup(source)
    if not exists:
        return not_found(ctx, source, dirs=False if name == "cp" else None)
    if name == "cp" and src_is_dir:
        return ValidationResult(
            ok=False, reason="is_a_directory",
            message=(f"`{source}` es un directorio. En este laboratorio `cp` solo copia archivos: "
                     "la opción `cp -r` no está disponible."),
        )
    source_abs = ctx.resolve_path(source)
    if name == "mv" and source_abs in PROTECTED_PATHS:
        return ValidationResult(ok=False, reason="protected",
                                message=f"`{source}` está protegido en el laboratorio y no se puede mover.")
    dest_exists, dest_is_dir = ctx.lookup(dest)
    if src_is_dir and source_abs and _lands_inside(ctx, source_abs, dest, dest_is_dir):
        return ValidationResult(ok=False, reason="into_itself",
                                message="No se puede mover un directorio dentro de sí mismo.")
    if dest_exists and dest_is_dir:
        src_name = (source.rstrip("/") or source).rsplit("/", 1)[-1]
        inner = dest.rstrip("/") + "/" + src_name
        inner_exists, inner_is_dir = ctx.lookup(inner)
        if inner_exists and name == "mv" and (src_is_dir or inner_is_dir):
            # Igual que mv.py: no se sobrescribe un directorio ni un archivo con un directorio.
            return ValidationResult(
                ok=False, reason="invalid_operation",
                message=f"Dentro de `{dest}` ya existe `{src_name}` y el laboratorio no lo sobrescribe.",
            )
        if inner_exists:
            return ValidationResult(
                ok=False, reason="overwrite",
                message=(f"Dentro de `{dest}` ya existe `{src_name}` y se sobrescribiría. "
                         "Confirma qué quieres hacer o elige otro nombre."),
                warnings=("La orden sobrescribiría un archivo existente sin avisar.",),
            )
        return _finish(name, [source, dest], limits)
    if dest_exists and src_is_dir:
        return ValidationResult(
            ok=False, reason="invalid_operation",
            message=(f"No se puede mover el directorio `{source}` sobre el archivo `{dest}`: "
                     "el laboratorio no sobrescribe un archivo con un directorio."),
        )
    if dest_exists:
        return ValidationResult(
            ok=False, reason="overwrite",
            message=(f"Ya existe un archivo llamado `{dest}` y se sobrescribiría sin avisar. "
                     "Si es lo que quieres, confírmalo; si no, elige otro nombre."),
            warnings=("La orden sobrescribiría un archivo existente sin avisar.",),
        )
    if not valid_new_name(dest):
        return ValidationResult(ok=False, reason="invalid_name",
                                message=f"`{dest}` no es un nombre válido. Prueba con otro nombre.")
    problem = _check_parent(ctx, dest)
    if problem is not None:
        return problem
    return _finish(name, [source, dest], limits)


def validate_recommendation(
    intent: str, operands: Sequence[str], ctx: TutorContext, limits: LabLimits
) -> ValidationResult:
    """Valida los operandos de ``intent`` contra el VFS y construye el comando."""
    ops = list(operands)
    if intent in ("crear_directorio", "crear_archivo") and len(ops) == 1:
        return _validate_create(intent, ops[0], ctx, limits)
    if intent == "cambiar_directorio":
        if not ops:
            return _finish("cd", [], limits)
        if ops == [".."]:
            return _finish("cd", [".."], limits)
        return _validate_dir_target("cd", ops[0], ctx, limits)
    if intent == "listar_archivos":
        return _finish("ls", [], limits) if not ops else _validate_dir_target("ls", ops[0], ctx, limits)
    if intent in ("leer_archivo", "eliminar_archivo") and len(ops) == 1:
        return _validate_file_target(intent, ops[0], ctx, limits)
    if intent in ("copiar_archivo", "mover_archivo") and len(ops) == 2:
        return _validate_transfer(intent, ops[0], ops[1], ctx, limits)
    if intent == "consultar_ubicacion":
        return _finish("pwd", [], limits)
    if intent == "limpiar_terminal":
        return _finish("clear", [], limits)
    return ValidationResult(ok=False, reason="missing_operands", message="Faltan datos para la orden.")
