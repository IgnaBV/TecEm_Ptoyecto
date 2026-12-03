"""Fachada del laboratorio para la API: llama a los servicios y construye los esquemas.

Asi el endpoint queda sin logica (solo dependencias y traduccion de errores).
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.lab import LabCommandExecution, LabSession
from app.schemas.lab import (
    LabCommandInfo,
    LabEnvironment,
    LabCommandsResponse,
    LabExecuteResponse,
    LabExecutionRecord,
    LabFilesystemResponse,
    LabFsNode,
    LabHistoryResponse,
    LabLimitsInfo,
    LabParsedCommand,
    LabSessionCreated,
    LabSessionState,
)
from app.services.lab import engine, history_service, session_service
from app.services.lab.commands import COMMAND_REGISTRY
from app.services.lab.limits import LabLimits, as_utc


def _limits_info(limits: LabLimits) -> LabLimitsInfo:
    return LabLimitsInfo(
        max_command_length=limits.max_command_length,
        max_nodes=limits.max_nodes,
        max_depth=limits.max_depth,
        max_history=limits.max_history,
        max_file_size=limits.max_file_size,
    )


def create_session(db: Session, limits: LabLimits) -> LabSessionCreated:
    lab_session, token = session_service.create_session(db, limits)
    state = session_service.get_state(db, lab_session, limits)
    return LabSessionCreated(
        session_id=state.session_id,
        token=token,
        current_directory=state.current_directory,
        prompt_path=state.prompt_path,
        home_directory=state.home_directory,
        created_at=state.created_at,
        last_activity_at=state.last_activity_at,
        environment="guest",
        personal=False,
    )


def _environment(lab_session: LabSession) -> LabEnvironment:
    """Tipo de entorno: sin dueno es invitado; con dueno, 'mission' o 'personal' segun kind."""
    if lab_session.user_id is None:
        return "guest"
    return "mission" if lab_session.kind in ("mission", "challenge") else "personal"


def session_state(db: Session, lab_session: LabSession, limits: LabLimits) -> LabSessionState:
    state = session_service.get_state(db, lab_session, limits)
    return LabSessionState(
        session_id=state.session_id,
        current_directory=state.current_directory,
        prompt_path=state.prompt_path,
        home_directory=state.home_directory,
        created_at=state.created_at,
        last_activity_at=state.last_activity_at,
        node_count=state.node_count,
        history_count=state.history_count,
        environment=_environment(lab_session),
        personal=_environment(lab_session) == "personal",
        limits=_limits_info(limits),
    )


def execute(db: Session, lab_session: LabSession, command: str, limits: LabLimits) -> LabExecuteResponse:
    outcome = engine.execute(db, lab_session.id, command, limits)
    parsed = (
        LabParsedCommand(name=outcome.parsed_name, args=outcome.parsed_args)
        if outcome.parsed_name is not None
        else None
    )
    return LabExecuteResponse(
        execution_id=outcome.execution_id,
        success=outcome.success,
        command=outcome.command,
        parsed=parsed,
        status=outcome.status,  # type: ignore[arg-type]
        stdout=outcome.stdout,
        stderr=outcome.stderr,
        exit_code=outcome.exit_code,
        current_directory=outcome.current_directory,
        prompt_path=outcome.prompt_path,
        previous_directory=outcome.previous_directory,
        filesystem_changed=outcome.filesystem_changed,
        clear_terminal=outcome.clear_terminal,
        duration_ms=round(outcome.duration_ms, 3),
        created_at=as_utc(outcome.created_at),
    )


def filesystem(db: Session, lab_session: LabSession, limits: LabLimits) -> LabFilesystemResponse:
    cwd, tree = session_service.get_filesystem(db, lab_session, limits)
    return LabFilesystemResponse(current_directory=cwd, root=LabFsNode.model_validate(tree))


def _record(item: LabCommandExecution) -> LabExecutionRecord:
    return LabExecutionRecord(
        execution_id=item.id,
        seq=item.seq,
        raw_input=item.raw_input,
        command=item.command,
        args=list(item.args or []),
        cwd_before=item.cwd_before,
        cwd_after=item.cwd_after,
        stdout=item.stdout,
        stderr=item.stderr,
        exit_code=item.exit_code,
        status=item.status,  # type: ignore[arg-type]
        filesystem_changed=item.filesystem_changed,
        duration_ms=round(item.duration_ms, 3),
        created_at=as_utc(item.created_at),
    )


def history(db: Session, lab_session: LabSession, *, limit: int, offset: int) -> LabHistoryResponse:
    total, items = history_service.list_history(db, lab_session.id, limit=limit, offset=offset)
    return LabHistoryResponse(
        total=total, limit=limit, offset=offset, items=[_record(item) for item in items]
    )


def reset(db: Session, lab_session: LabSession, limits: LabLimits) -> LabSessionState:
    refreshed = session_service.reset_session(db, lab_session.id, limits)
    return session_state(db, refreshed, limits)


def commands() -> LabCommandsResponse:
    return LabCommandsResponse(
        commands=[
            LabCommandInfo(
                name=spec.name,
                summary=spec.summary,
                usage=spec.usage,
                examples=list(spec.examples),
                notes=list(spec.notes),
                related_intent=spec.related_intent,
            )
            for spec in COMMAND_REGISTRY.values()
        ]
    )
