"""Evaluacion de objetivos de mision en modo lectura (docs/CONTRACT_PHASE6.md §3.1).

Solo lee: el VFS del entorno, el cwd y el historial desde el ultimo reinicio. No escribe
nada ni hace commit. Las condiciones son datos (``conditions.py``) y se evaluan con un
``match`` cerrado; nunca hay eval, exec ni expresiones del catalogo.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models.lab import LabNode, LabSession
from app.services.lab import history_service
from app.services.lab.limits import LabLimits
from app.services.lab.session_service import current_directory, load_vfs
from app.services.lab.vfs import VfsError, VirtualFileSystem
from app.services.missions.catalog import HOME, MissionSpec, ObjectiveSpec
from app.services.missions.conditions import (
    Condition,
    CommandSucceeded,
    CwdIs,
    FileContentEquals,
    PathAbsent,
    PathExists,
    Visited,
)
from app.services.missions.paths import resolve

SUCCESS = "success"


@dataclass(frozen=True)
class ExecutionRecord:
    """Una ejecucion del historial del entorno (desde el ultimo reinicio)."""

    command: str | None
    args: tuple[str, ...]
    status: str
    cwd_before: str
    cwd_after: str


@dataclass(frozen=True)
class EvaluationSnapshot:
    """Estado del entorno de un intento en el momento de evaluar. Solo lectura."""

    vfs: VirtualFileSystem
    cwd: str
    executions: tuple[ExecutionRecord, ...]


@dataclass(frozen=True)
class ObjectiveResult:
    key: str
    description: str
    completed: bool


def load_snapshot(db: Session, lab_session: LabSession, limits: LabLimits) -> EvaluationSnapshot:
    """Carga el VFS, el cwd y las ejecuciones del entorno (sin modificarlo)."""
    vfs = load_vfs(db, lab_session, limits)
    cwd = current_directory(vfs, lab_session)
    # El historial se borra en cada reinicio, asi que todo lo que queda es "desde el reinicio".
    _total, rows = history_service.list_history(
        db, lab_session.id, limit=limits.max_history, offset=0
    )
    executions = tuple(
        ExecutionRecord(
            command=row.command,
            args=tuple(row.args or []),
            status=row.status,
            cwd_before=row.cwd_before,
            cwd_after=row.cwd_after,
        )
        for row in reversed(rows)
    )
    return EvaluationSnapshot(vfs=vfs, cwd=cwd, executions=executions)


def _lookup(snap: EvaluationSnapshot, path: str) -> LabNode | None:
    """Nodo de ``path`` o None si no existe o un intermedio no es un directorio."""
    try:
        return snap.vfs.lookup(path, snap.vfs.root)
    except VfsError:
        return None


def _resolved_operands(record: ExecutionRecord, operands: Sequence[str]) -> list[str]:
    """Operandos resueltos contra el cwd previo; ``ls`` y ``cd`` sin operandos usan el cwd y home."""
    if not operands:
        if record.command == "ls":
            return [record.cwd_before]
        if record.command == "cd":
            return [HOME]
        return []
    return [resolve(record.cwd_before, operand, HOME) for operand in operands]


def _command_succeeded(condition: CommandSucceeded, snap: EvaluationSnapshot) -> bool:
    for record in snap.executions:
        if record.status != SUCCESS or record.command != condition.command:
            continue
        raw = [arg for arg in record.args if not arg.startswith("-")]
        if condition.target is not None:
            if condition.target not in _resolved_operands(record, raw):
                continue
        if condition.arg_style == "absolute" and not any(arg.startswith("/") for arg in raw):
            continue
        if condition.arg_style == "parent" and not any(".." in arg.split("/") for arg in raw):
            continue
        return True
    return False


def evaluate_condition(condition: Condition, snap: EvaluationSnapshot) -> bool:
    """True si ``condition`` se cumple con el estado y el historial de ``snap``."""
    match condition:
        case PathExists(path=path, node_type=node_type):
            node = _lookup(snap, path)
            if node is None:
                return False
            return node_type is None or node.node_type == node_type
        case PathAbsent(path=path):
            return _lookup(snap, path) is None
        case FileContentEquals(path=path, content=content):
            node = _lookup(snap, path)
            return node is not None and node.is_file and (node.content or "") == content
        case CwdIs(path=path):
            return snap.cwd == path
        case CommandSucceeded():
            return _command_succeeded(condition, snap)
        case Visited(path=path):
            return any(
                record.status == SUCCESS and record.cwd_after == path
                for record in snap.executions
            )
    raise ValueError(f"condición desconocida: {condition!r}")


def objective_met(objective: ObjectiveSpec, snap: EvaluationSnapshot) -> bool:
    """Un objetivo se cumple si todas sus condiciones se cumplen a la vez (AND)."""
    return all(evaluate_condition(condition, snap) for condition in objective.conditions)


def evaluate_objectives(spec: MissionSpec, snap: EvaluationSnapshot) -> list[ObjectiveResult]:
    """Estado de cada objetivo de la mision, en el orden del catalogo."""
    return [
        ObjectiveResult(
            key=objective.key,
            description=objective.description,
            completed=objective_met(objective, snap),
        )
        for objective in spec.objectives
    ]
