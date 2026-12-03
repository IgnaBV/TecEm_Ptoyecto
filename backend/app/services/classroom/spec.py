"""Especificacion declarativa de un reto personalizado (docs/CONTRACT_PHASE8_X.md §4).

El docente describe el reto como DATOS (JSON): entorno inicial, objetivos con condiciones de
tipo cerrado, pistas y politica de asistencia. Aqui se valida y se convierte a las mismas
estructuras inmutables que usan las misiones oficiales (``conditions.py``), de modo que la
evaluacion reutiliza el motor declarativo existente. Nunca hay eval, exec ni expresiones.
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass
from typing import Any, Literal

from app.services.lab.commands import COMMAND_REGISTRY
from app.services.missions.catalog import HOME, FsEntry, ObjectiveSpec
from app.services.missions.conditions import (
    CommandSucceeded,
    Condition,
    CwdIs,
    FileContentEquals,
    PathAbsent,
    PathExists,
    Visited,
)

# Limites del constructor (protegen la base y el simulador).
MAX_FS_ENTRIES = 60
MAX_FS_DEPTH = 10
MAX_FILE_CONTENT = 4000
MAX_OBJECTIVES = 15
MAX_CONDITIONS = 6
MAX_HINTS = 5
MAX_HINT_LENGTH = 300
MAX_TEXT = 2000
MAX_NAME = 64
MIN_POINTS, MAX_POINTS = 10, 1000
MAX_AUTONOMY_PCT = 30

TutorMode = Literal["full", "conceptual", "off"]
TUTOR_MODES: tuple[str, ...] = ("full", "conceptual", "off")
CONDITION_KINDS: tuple[str, ...] = (
    "path_exists",
    "path_absent",
    "file_content_equals",
    "cwd_is",
    "command_succeeded",
    "visited",
)
_NAME_RE = re.compile(r"^[A-Za-z0-9._\-áéíóúÁÉÍÓÚñÑüÜ ]+$")


class SpecError(ValueError):
    """La especificacion no es valida. El mensaje se muestra al docente."""


@dataclass(frozen=True)
class ChallengeSpec:
    """Reto ya validado, listo para construir el entorno y evaluar."""

    title: str
    description: str
    instructions: str
    learning_goals: str
    difficulty: int
    base_points: int
    commands: tuple[str, ...]
    initial_fs: tuple[FsEntry, ...]
    objectives: tuple[ObjectiveSpec, ...]
    hints: tuple[str, ...]
    tutor: TutorMode
    autonomy_bonus_pct: int


def _text(raw: dict[str, Any], key: str, *, required: bool, limit: int) -> str:
    value = raw.get(key, "")
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise SpecError(f"«{key}» debe ser texto.")
    value = value.strip()
    if required and not value:
        raise SpecError(f"Falta «{key}».")
    if len(value) > limit:
        raise SpecError(f"«{key}» supera {limit} caracteres.")
    return value


def _int(raw: dict[str, Any], key: str, low: int, high: int, default: int | None = None) -> int:
    value = raw.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise SpecError(f"«{key}» debe ser un número entero.")
    if not low <= value <= high:
        raise SpecError(f"«{key}» debe estar entre {low} y {high}.")
    return value


def normalize_path(value: Any, field: str = "ruta") -> str:
    """Ruta absoluta normalizada. Las relativas se interpretan desde /home/estudiante."""
    if not isinstance(value, str) or not value.strip():
        raise SpecError(f"Falta la {field}.")
    path = value.strip()
    if not path.startswith("/"):
        path = f"{HOME}/{path}"
    normalized = posixpath.normpath(path)
    if normalized.startswith("//"):
        normalized = "/" + normalized.lstrip("/")
    if len(normalized) > 512:
        raise SpecError(f"La {field} «{value}» es demasiado larga.")
    return normalized


def _fs_entries(raw: Any) -> tuple[FsEntry, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise SpecError("El entorno inicial debe ser una lista.")
    if len(raw) > MAX_FS_ENTRIES:
        raise SpecError(f"El entorno inicial admite como máximo {MAX_FS_ENTRIES} elementos.")
    entries: dict[str, FsEntry] = {}
    for item in raw:
        if not isinstance(item, dict):
            raise SpecError("Cada elemento del entorno debe ser un objeto.")
        path = normalize_path(item.get("path"))
        if not path.startswith(f"{HOME}/"):
            raise SpecError(f"«{path}» debe estar dentro de {HOME}.")
        depth = path.count("/") - HOME.count("/")
        if depth > MAX_FS_DEPTH:
            raise SpecError(f"«{path}» supera la profundidad máxima ({MAX_FS_DEPTH}).")
        for part in path[len(HOME) + 1 :].split("/"):
            if not part or len(part) > MAX_NAME or not _NAME_RE.match(part) or part in (".", ".."):
                raise SpecError(f"Nombre no válido en «{path}».")
        node_type = item.get("type")
        if node_type not in ("file", "directory"):
            raise SpecError(f"«{path}»: el tipo debe ser 'file' o 'directory'.")
        content = item.get("content") if node_type == "file" else None
        if content is not None and not isinstance(content, str):
            raise SpecError(f"«{path}»: el contenido debe ser texto.")
        if content is not None and len(content) > MAX_FILE_CONTENT:
            raise SpecError(f"«{path}»: el contenido supera {MAX_FILE_CONTENT} caracteres.")
        if path in entries:
            raise SpecError(f"«{path}» está repetido.")
        entries[path] = FsEntry(
            path=path, type=node_type, content=(content or "") if node_type == "file" else None
        )

    # Los directorios intermedios que falten se crean automaticamente; los padres deben ser carpetas.
    for path in list(entries):
        parent = posixpath.dirname(path)
        while parent != HOME:
            existing = entries.get(parent)
            if existing is None:
                entries[parent] = FsEntry(path=parent, type="directory")
            elif existing.type != "directory":
                raise SpecError(f"«{parent}» es un archivo y no puede contener «{path}».")
            parent = posixpath.dirname(parent)
    if len(entries) > MAX_FS_ENTRIES:
        raise SpecError(f"El entorno inicial admite como máximo {MAX_FS_ENTRIES} elementos.")
    # Padres antes que hijos (orden por profundidad y luego alfabetico, estable).
    return tuple(sorted(entries.values(), key=lambda entry: (entry.path.count("/"), entry.path)))


def _condition(raw: Any) -> Condition:
    if not isinstance(raw, dict):
        raise SpecError("Cada condición debe ser un objeto.")
    kind = raw.get("kind")
    try:
        match kind:
            case "path_exists":
                node_type = raw.get("node_type") or None
                return PathExists(path=normalize_path(raw.get("path")), node_type=node_type)
            case "path_absent":
                return PathAbsent(path=normalize_path(raw.get("path")))
            case "file_content_equals":
                content = raw.get("content", "")
                if not isinstance(content, str) or len(content) > MAX_FILE_CONTENT:
                    raise SpecError("El contenido esperado debe ser texto corto.")
                return FileContentEquals(path=normalize_path(raw.get("path")), content=content)
            case "cwd_is":
                return CwdIs(path=normalize_path(raw.get("path")))
            case "visited":
                return Visited(path=normalize_path(raw.get("path")))
            case "command_succeeded":
                command = raw.get("command")
                if command not in COMMAND_REGISTRY:
                    raise SpecError(f"El comando «{command}» no existe en el simulador.")
                target = raw.get("target")
                return CommandSucceeded(
                    command=command,
                    target=normalize_path(target, "ruta objetivo") if target else None,
                    arg_style=raw.get("arg_style") or None,
                )
    except SpecError:
        raise
    except ValueError as exc:
        raise SpecError(f"Condición no válida: {exc}") from exc
    raise SpecError(f"Tipo de condición desconocido: «{kind}».")


def _objectives(raw: Any) -> tuple[ObjectiveSpec, ...]:
    if not isinstance(raw, list) or not raw:
        raise SpecError("El reto necesita al menos un objetivo.")
    if len(raw) > MAX_OBJECTIVES:
        raise SpecError(f"Como máximo {MAX_OBJECTIVES} objetivos.")
    objectives: list[ObjectiveSpec] = []
    for index, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            raise SpecError("Cada objetivo debe ser un objeto.")
        description = _text(item, "description", required=True, limit=300)
        conditions = item.get("conditions")
        if not isinstance(conditions, list) or not conditions:
            raise SpecError(f"El objetivo {index} necesita al menos una condición.")
        if len(conditions) > MAX_CONDITIONS:
            raise SpecError(f"El objetivo {index} admite como máximo {MAX_CONDITIONS} condiciones.")
        objectives.append(
            ObjectiveSpec(
                key=f"o{index:02d}",
                description=description,
                conditions=tuple(_condition(condition) for condition in conditions),
            )
        )
    return tuple(objectives)


def _hints(raw: Any) -> tuple[str, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list) or len(raw) > MAX_HINTS:
        raise SpecError(f"Como máximo {MAX_HINTS} pistas.")
    hints: list[str] = []
    for hint in raw:
        if not isinstance(hint, str) or not hint.strip():
            raise SpecError("Las pistas no pueden estar vacías.")
        if len(hint) > MAX_HINT_LENGTH:
            raise SpecError(f"Cada pista admite como máximo {MAX_HINT_LENGTH} caracteres.")
        hints.append(hint.strip())
    return tuple(hints)


def _commands_used(objectives: tuple[ObjectiveSpec, ...], declared: Any) -> tuple[str, ...]:
    commands: list[str] = []
    if isinstance(declared, list):
        for command in declared:
            if command in COMMAND_REGISTRY and command not in commands:
                commands.append(command)
    for objective in objectives:
        for condition in objective.conditions:
            if isinstance(condition, CommandSucceeded) and condition.command not in commands:
                commands.append(condition.command)
    return tuple(commands)


def parse_spec(raw: Any) -> ChallengeSpec:
    """Valida un reto enviado por el docente. Lanza ``SpecError`` con un mensaje legible."""
    if not isinstance(raw, dict):
        raise SpecError("El reto debe ser un objeto.")
    objectives = _objectives(raw.get("objectives"))
    assistance = raw.get("assistance") or {}
    if not isinstance(assistance, dict):
        raise SpecError("La asistencia debe ser un objeto.")
    tutor = assistance.get("tutor", "conceptual")
    if tutor not in TUTOR_MODES:
        raise SpecError("El modo del tutor debe ser 'full', 'conceptual' u 'off'.")
    return ChallengeSpec(
        title=_text(raw, "title", required=True, limit=120),
        description=_text(raw, "description", required=False, limit=MAX_TEXT),
        instructions=_text(raw, "instructions", required=False, limit=MAX_TEXT),
        learning_goals=_text(raw, "learning_goals", required=False, limit=MAX_TEXT),
        difficulty=_int(raw, "difficulty", 1, 5, 3),
        base_points=_int(raw, "base_points", MIN_POINTS, MAX_POINTS, 100),
        commands=_commands_used(objectives, raw.get("commands")),
        initial_fs=_fs_entries(raw.get("initial_fs")),
        objectives=objectives,
        hints=_hints(raw.get("hints")),
        tutor=tutor,
        autonomy_bonus_pct=_int(assistance, "autonomy_bonus_pct", 0, MAX_AUTONOMY_PCT, 0),
    )


def _condition_dict(condition: Condition) -> dict[str, Any]:
    data: dict[str, Any] = {"kind": condition.kind}
    for name in ("path", "node_type", "content", "command", "target", "arg_style"):
        if hasattr(condition, name):
            value = getattr(condition, name)
            if value is not None:
                data[name] = value
    return data


def to_json(spec: ChallengeSpec) -> dict[str, Any]:
    """Forma canonica que se guarda en ``challenge_versions.spec``."""
    return {
        "title": spec.title,
        "description": spec.description,
        "instructions": spec.instructions,
        "learning_goals": spec.learning_goals,
        "difficulty": spec.difficulty,
        "base_points": spec.base_points,
        "commands": list(spec.commands),
        "initial_fs": [
            {"path": entry.path, "type": entry.type, **({"content": entry.content} if entry.type == "file" else {})}
            for entry in spec.initial_fs
        ],
        "objectives": [
            {
                "key": objective.key,
                "description": objective.description,
                "conditions": [_condition_dict(condition) for condition in objective.conditions],
            }
            for objective in spec.objectives
        ],
        "hints": list(spec.hints),
        "assistance": {"tutor": spec.tutor, "autonomy_bonus_pct": spec.autonomy_bonus_pct},
    }


def describe_condition(condition: dict[str, Any]) -> str:
    """Texto legible de una condicion (para el panel del docente y la prueba)."""
    kind = condition.get("kind")
    path = condition.get("path", "")
    match kind:
        case "path_exists":
            what = {"file": "el archivo", "directory": "la carpeta"}.get(condition.get("node_type") or "", "")
            return f"Existe {what} {path}".replace("  ", " ")
        case "path_absent":
            return f"No existe {path}"
        case "file_content_equals":
            return f"{path} tiene el contenido indicado"
        case "cwd_is":
            return f"Terminar en {path}"
        case "visited":
            return f"Visitar {path}"
        case "command_succeeded":
            target = condition.get("target")
            return f"Usar «{condition.get('command')}» con éxito" + (f" sobre {target}" if target else "")
    return str(kind)
