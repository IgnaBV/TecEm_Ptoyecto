"""Motor del laboratorio: analiza -> despacha -> resultado estructurado.

Cada ejecucion:
- se serializa con el candado de su sesion;
- ocurre en UNA transaccion (cambios del VFS + registro en el historial +
  cwd/actividad de la sesion); ante cualquier excepcion se hace rollback;
- mide su duracion con ``time.perf_counter``.

El resultado (``ExecutionOutcome``) esta pensado para que el tutor y las
misiones futuras puedan analizar cada ejecucion sin reinterpretar texto.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy.orm import Session

from app.models.lab import LabNode, LabSession
from app.services.lab import history_service
from app.services.lab.commands import COMMAND_REGISTRY
from app.services.lab.commands.base import CommandContext, CommandResult
from app.services.lab.limits import LabLimits, utc_now
from app.services.lab.parser import ParseResult, parse_command
from app.services.lab.session_service import LabSessionNotFoundError, session_lock
from app.services.lab.vfs import VirtualFileSystem, to_prompt_path

_EXIT_CODES = {
    "success": 0,
    "syntax_error": 2,
    "unsupported": 2,
    "unknown_command": 127,
    "invalid_operation": 1,
    "empty": 0,
}


@dataclass(frozen=True)
class ExecutionOutcome:
    execution_id: str | None
    command: str
    parsed_name: str | None
    parsed_args: list[str] = field(default_factory=list)
    status: str = "success"
    stdout: str = ""
    stderr: str = ""
    exit_code: int = 0
    current_directory: str = "/"
    previous_directory: str = "/"
    filesystem_changed: bool = False
    clear_terminal: bool = False
    duration_ms: float = 0.0
    created_at: datetime = field(default_factory=utc_now)

    @property
    def success(self) -> bool:
        return self.exit_code == 0

    @property
    def prompt_path(self) -> str:
        return to_prompt_path(self.current_directory)


def parse(raw: str, limits: LabLimits) -> ParseResult:
    return parse_command(
        raw,
        known_commands=COMMAND_REGISTRY.keys(),
        max_length=limits.max_command_length,
        max_args=limits.max_args,
    )


def _dispatch(parsed: ParseResult, vfs: VirtualFileSystem, cwd_node: LabNode) -> CommandResult:
    if not parsed.ok:
        return CommandResult(
            stderr=parsed.message,
            exit_code=_EXIT_CODES[parsed.status],
            status=parsed.status,  # type: ignore[arg-type]  (nunca "ok" ni "empty" aqui)
        )
    assert parsed.name is not None
    spec = COMMAND_REGISTRY[parsed.name]
    ctx = CommandContext(name=spec.name, vfs=vfs, cwd=cwd_node, registry=COMMAND_REGISTRY,
                         options=tuple(parsed.options))
    return spec.handler(ctx, list(parsed.operands))


def execute(db: Session, session_id: str, raw: str, limits: LabLimits) -> ExecutionOutcome:
    """Ejecuta una orden en la sesion ``session_id`` (ya autorizada)."""
    with session_lock(session_id):
        try:
            return _execute_locked(db, session_id, raw, limits)
        except Exception:
            db.rollback()
            raise


def _execute_locked(db: Session, session_id: str, raw: str, limits: LabLimits) -> ExecutionOutcome:
    started = time.perf_counter()
    lab_session = db.get(LabSession, session_id, populate_existing=True)
    if lab_session is None:
        raise LabSessionNotFoundError()
    parsed = parse(raw, limits)
    vfs = VirtualFileSystem.load(db, session_id, limits)
    cwd = vfs.get(lab_session.cwd_node_id) or vfs.home
    cwd_before = vfs.path_of(cwd)

    if parsed.status == "empty":
        # No-op: no se registra ni se modifica nada.
        return ExecutionOutcome(
            execution_id=None,
            command=parsed.raw,
            parsed_name=None,
            status="empty",
            current_directory=cwd_before,
            previous_directory=cwd_before,
            duration_ms=(time.perf_counter() - started) * 1000,
        )

    result = _dispatch(parsed, vfs, cwd)
    new_cwd = result.new_cwd or cwd
    cwd_after = vfs.path_of(new_cwd)  # recalculada: un mv puede mover un ancestro
    duration_ms = (time.perf_counter() - started) * 1000
    now = utc_now()

    record = history_service.record_execution(
        db,
        lab_session,
        history_service.ExecutionData(
            raw_input=parsed.raw,
            command=parsed.name,
            args=list(parsed.args) if parsed.identified else [],
            cwd_before=cwd_before,
            cwd_after=cwd_after,
            stdout=result.stdout,
            stderr=result.stderr,
            exit_code=result.exit_code,
            status=result.status,
            filesystem_changed=result.filesystem_changed,
            duration_ms=duration_ms,
            created_at=now,
        ),
        max_history=limits.max_history,
    )
    lab_session.cwd_node_id = new_cwd.id
    lab_session.last_activity_at = now
    db.commit()
    return ExecutionOutcome(
        execution_id=record.id,
        command=parsed.raw,
        parsed_name=parsed.name,
        parsed_args=list(parsed.args) if parsed.identified else [],
        status=result.status,
        stdout=result.stdout,
        stderr=result.stderr,
        exit_code=result.exit_code,
        current_directory=cwd_after,
        previous_directory=cwd_before,
        filesystem_changed=result.filesystem_changed,
        clear_terminal=result.clear_terminal,
        duration_ms=duration_ms,
        created_at=now,
    )
