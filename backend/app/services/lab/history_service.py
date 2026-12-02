"""Historial de ejecuciones del laboratorio (contrato §2 y §8)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.lab import LabCommandExecution, LabSession


@dataclass(frozen=True)
class ExecutionData:
    raw_input: str
    command: str | None
    args: list[str]
    cwd_before: str
    cwd_after: str
    stdout: str
    stderr: str
    exit_code: int
    status: str
    filesystem_changed: bool
    duration_ms: float
    created_at: datetime


def record_execution(
    db: Session, lab_session: LabSession, data: ExecutionData, *, max_history: int
) -> LabCommandExecution:
    """Guarda una ejecucion (sin commit) y recorta el historial a ``max_history``."""
    lab_session.history_seq += 1
    record = LabCommandExecution(
        id=str(uuid.uuid4()),
        session_id=lab_session.id,
        seq=lab_session.history_seq,
        raw_input=data.raw_input,
        command=data.command,
        args=list(data.args),
        cwd_before=data.cwd_before,
        cwd_after=data.cwd_after,
        stdout=data.stdout,
        stderr=data.stderr,
        exit_code=data.exit_code,
        status=data.status,
        filesystem_changed=data.filesystem_changed,
        duration_ms=data.duration_ms,
        created_at=data.created_at,
    )
    db.add(record)
    db.flush()
    trim_history(db, lab_session, max_history=max_history)
    return record


def trim_history(db: Session, lab_session: LabSession, *, max_history: int) -> None:
    """Borra los registros mas antiguos que excedan ``max_history``."""
    cutoff = lab_session.history_seq - max_history
    if cutoff > 0:
        db.execute(
            delete(LabCommandExecution)
            .where(LabCommandExecution.session_id == lab_session.id)
            .where(LabCommandExecution.seq <= cutoff)
            .execution_options(synchronize_session=False)
        )


def count_history(db: Session, session_id: str) -> int:
    return db.scalar(
        select(func.count())
        .select_from(LabCommandExecution)
        .where(LabCommandExecution.session_id == session_id)
    ) or 0


def list_history(
    db: Session, session_id: str, *, limit: int, offset: int
) -> tuple[int, Sequence[LabCommandExecution]]:
    """Pagina del historial, del mas reciente al mas antiguo."""
    total = count_history(db, session_id)
    items = db.scalars(
        select(LabCommandExecution)
        .where(LabCommandExecution.session_id == session_id)
        .order_by(LabCommandExecution.seq.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return total, items


def clear_history(db: Session, session_id: str) -> None:
    db.execute(
        delete(LabCommandExecution)
        .where(LabCommandExecution.session_id == session_id)
        .execution_options(synchronize_session=False)
    )
