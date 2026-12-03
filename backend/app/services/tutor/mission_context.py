"""Contexto de SOLO LECTURA de un intento de mision para el tutor (docs/CONTRACT_PHASE6_1.md §2 y §3).

- Solo existe en entornos ``kind='mission'`` con un intento activo; en cualquier otro
  caso ``build_mission_context`` devuelve None y el tutor se comporta como antes.
- Nunca hace ``commit``, nunca escribe y nunca toma el candado de sesion.
- La elegibilidad a la ayuda es POR MISION (autonomy.mission_assisted); la progresion de
  niveles es POR INTENTO (help_events.contextual_levels), tal como pide el contrato.
- El concepto de cada objetivo se deriva de sus condiciones. Solo se nombran comandos
  que esten en ``spec.commands`` y nunca nombres concretos de la mision.
"""

from __future__ import annotations

import posixpath
from collections.abc import Mapping
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.lab import LabSession
from app.models.mission import MissionAttempt
from app.services.lab.limits import LabLimits
from app.services.missions.catalog import HOME, MissionSpec, ObjectiveSpec, get_mission
from app.services.missions.conditions import (
    CommandSucceeded,
    Condition,
    CwdIs,
    FileContentEquals,
    PathAbsent,
    PathExists,
    Visited,
)
from app.services.missions.evaluator import ExecutionRecord, evaluate_objectives, load_snapshot
from app.services.progress import autonomy, help_events

# Estados de ejecucion que no cuentan como fallo de la ultima orden.
OK_STATUSES = frozenset({"success", "empty"})
# Nombres que nunca son un objetivo pendiente: el directorio personal y la raiz.
_EXCLUDED_NAMES = frozenset({posixpath.basename(HOME), ""})


@dataclass(frozen=True)
class ObjectiveView:
    """Objetivo tal como lo ve el tutor: estado, concepto, comandos y condiciones."""

    key: str
    description: str
    completed: bool
    concept: str
    commands: tuple[str, ...]
    conditions: tuple[Condition, ...] = ()


@dataclass(frozen=True)
class MissionTutorContext:
    attempt_id: str
    mission_id: str
    title: str
    commands: tuple[str, ...]
    objectives: tuple[ObjectiveView, ...]
    # Nombre final de cada ruta de un objetivo pendiente -> clave de ese objetivo.
    pending_targets: Mapping[str, str]
    last_command_failed: bool
    commands_failed: int = 0
    syntax_errors: int = 0
    # Pistas del catalogo reveladas en el intento (help_events.catalog_hints_revealed).
    hints_revealed: int = 0
    # Ultimo nivel de orientacion dado a cada objetivo en este intento.
    assist_levels: Mapping[str, int] = field(default_factory=dict)
    # Ayuda que revela la solucion en la mision (autonomy.mission_assisted): ya no es elegible.
    assisted: bool = False

    @property
    def pending(self) -> tuple[ObjectiveView, ...]:
        return tuple(objective for objective in self.objectives if not objective.completed)

    @property
    def eligible(self) -> bool:
        return not self.assisted


# ---------------------------------------------------------------------------
# Conceptos (§3.2 de la v1, sin cambios)
# ---------------------------------------------------------------------------
def _concept_of(condition: Condition) -> tuple[str, tuple[str, ...]] | None:
    """Concepto y comandos candidatos de una condicion (§3.2)."""
    match condition:
        case PathExists(node_type="directory"):
            return "crear un directorio", ("mkdir",)
        case PathExists():
            return "crear un archivo", ("touch", "cp", "mv")
        case PathAbsent():
            return "eliminar o mover un elemento", ("rm", "mv")
        case FileContentEquals():
            return "conseguir un archivo con el contenido correcto", ("cp", "mv")
        case CwdIs() | Visited():
            return "moverte a otro directorio", ("cd",)
        case CommandSucceeded(command=command):
            return f"usar el comando {command}", (command,)
    return None


def _objective_concept(objective: ObjectiveSpec) -> tuple[str, tuple[str, ...]] | None:
    """Concepto del objetivo: el de su ``CommandSucceeded`` si lo tiene; si no, el de su primera condicion."""
    found = [
        (condition, concept)
        for condition in objective.conditions
        if (concept := _concept_of(condition)) is not None
    ]
    explicit = [concept for condition, concept in found if isinstance(condition, CommandSucceeded)]
    if explicit:
        return explicit[0]
    return found[0][1] if found else None


def primary_condition(conditions: tuple[Condition, ...]) -> Condition | None:
    """Condicion que define el objetivo: su ``CommandSucceeded`` si lo tiene, o la primera."""
    explicit = [condition for condition in conditions if isinstance(condition, CommandSucceeded)]
    if explicit:
        return explicit[0]
    return conditions[0] if conditions else None


def _objective_view(objective: ObjectiveSpec, completed: bool, spec: MissionSpec) -> ObjectiveView:
    derived = _objective_concept(objective)
    if derived is None:
        return ObjectiveView(objective.key, objective.description, completed, "", (), objective.conditions)
    concept, candidates = derived
    # Solo se nombran comandos que la mision permite (spec.commands).
    commands = tuple(command for command in candidates if command in spec.commands)
    return ObjectiveView(objective.key, objective.description, completed, concept, commands, objective.conditions)


# ---------------------------------------------------------------------------
# Rutas de las condiciones y objetivos pendientes
# ---------------------------------------------------------------------------
def condition_path(condition: Condition) -> str | None:
    """Ruta absoluta a la que se refiere una condicion (``target`` para CommandSucceeded)."""
    match condition:
        case PathExists(path=path) | PathAbsent(path=path) | FileContentEquals(path=path):
            return path
        case CwdIs(path=path) | Visited(path=path):
            return path
        case CommandSucceeded(target=target):
            return target
    return None


def _paths(condition: Condition) -> tuple[str, ...]:
    path = condition_path(condition)
    return (path,) if path else ()


def _pending_targets(spec: MissionSpec, completed: Mapping[str, bool]) -> dict[str, str]:
    targets: dict[str, str] = {}
    for objective in spec.objectives:
        if completed.get(objective.key, False):
            continue
        for condition in objective.conditions:
            for path in _paths(condition):
                name = posixpath.basename(path)
                if name in _EXCLUDED_NAMES:
                    continue
                targets.setdefault(name, objective.key)
    return targets


def _last_command_failed(executions: tuple[ExecutionRecord, ...]) -> bool:
    return bool(executions) and executions[-1].status not in OK_STATUSES


# ---------------------------------------------------------------------------
# Construccion
# ---------------------------------------------------------------------------
def build_mission_context(
    db: Session, lab_session: LabSession, limits: LabLimits
) -> MissionTutorContext | None:
    """Contexto del intento activo de ``lab_session``; None si no es un entorno de mision activo."""
    if lab_session.kind != "mission":
        return None
    attempt = db.scalar(
        select(MissionAttempt).where(
            MissionAttempt.lab_session_id == lab_session.id,
            MissionAttempt.status == "active",
        )
    )
    if attempt is None:
        return None
    spec = get_mission(attempt.mission_id)
    if spec is None:
        return None

    snapshot = load_snapshot(db, lab_session, limits)
    results = evaluate_objectives(spec, snapshot)
    completed = {result.key: result.completed for result in results}
    objectives = tuple(
        _objective_view(objective, completed[objective.key], spec)
        for objective in spec.objectives
    )
    return MissionTutorContext(
        attempt_id=attempt.id,
        mission_id=spec.id,
        title=spec.title,
        commands=tuple(spec.commands),
        objectives=objectives,
        pending_targets=_pending_targets(spec, completed),
        last_command_failed=_last_command_failed(snapshot.executions),
        commands_failed=attempt.commands_failed,
        syntax_errors=attempt.syntax_errors,
        hints_revealed=help_events.catalog_hints_revealed(db, attempt.id),
        assist_levels=help_events.contextual_levels(db, attempt.id),
        assisted=autonomy.mission_assisted(db, attempt.user_id, attempt.mission_id),
    )
