"""Modelos ORM del laboratorio (docs/CONTRACT_PHASE4.md §2).

Todo es simulado: los "archivos" son filas de ``lab_nodes``; nunca se toca el
sistema de archivos del anfitrion.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base

NodeType = Literal["file", "directory"]
ExecutionStatus = Literal[
    "success", "syntax_error", "unsupported", "unknown_command", "invalid_operation", "empty"
]


class LabSession(Base):
    """Sesion del laboratorio; el token solo se guarda como SHA-256.

    ``kind`` distingue el laboratorio libre ('lab') del entorno de un intento de
    mision ('mission') (docs/CONTRACT_PHASE6.md §1).
    """

    __tablename__ = "lab_sessions"
    __table_args__ = (
        CheckConstraint("kind IN ('lab', 'mission', 'challenge')", name="ck_lab_sessions_kind"),
        # Un unico laboratorio personal activo por estudiante; los entornos de mision no cuentan (§1).
        Index(
            "uq_lab_sessions_active_user",
            "user_id",
            unique=True,
            sqlite_where=text("user_id IS NOT NULL AND archived_at IS NULL AND kind = 'lab'"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    kind: Mapped[str] = mapped_column(
        String(16), nullable=False, default="lab", server_default=text("'lab'")
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # Se guarda el id (no la ruta): si se mueve un ancestro, la ruta se recalcula.
    # use_alter rompe el ciclo lab_sessions <-> lab_nodes al crear las tablas.
    cwd_node_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey(
            "lab_nodes.id",
            ondelete="SET NULL",
            use_alter=True,
            name="fk_lab_sessions_cwd_node_id",
        ),
        nullable=True,
    )
    # Laboratorio personal: borrar el usuario deja el laboratorio sin dueno, no lo borra.
    user_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL", name="fk_lab_sessions_user_id"),
        nullable=True,
        index=True,
    )
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    history_seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class LabNode(Base):
    """Archivo o directorio del sistema de archivos virtual de una sesion."""

    __tablename__ = "lab_nodes"
    __table_args__ = (
        UniqueConstraint("session_id", "parent_id", "name", name="uq_lab_nodes_session_parent_name"),
        Index("ix_lab_nodes_session_parent", "session_id", "parent_id"),
        CheckConstraint("node_type IN ('file', 'directory')", name="ck_lab_nodes_node_type"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("lab_sessions.id", ondelete="CASCADE"), nullable=False
    )
    # Solo la raiz "/" tiene parent_id NULL.
    parent_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("lab_nodes.id", ondelete="CASCADE"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    node_type: Mapped[str] = mapped_column(String(9), nullable=False)
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    modified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    @property
    def is_dir(self) -> bool:
        return self.node_type == "directory"

    @property
    def is_file(self) -> bool:
        return self.node_type == "file"


class LabCommandExecution(Base):
    """Registro estructurado de cada ejecucion (base para tutor y misiones)."""

    __tablename__ = "lab_command_executions"
    __table_args__ = (
        Index("ix_lab_exec_session_seq", "session_id", "seq"),
        CheckConstraint(
            "status IN ('success', 'syntax_error', 'unsupported', 'unknown_command', "
            "'invalid_operation', 'empty')",
            name="ck_lab_exec_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("lab_sessions.id", ondelete="CASCADE"), nullable=False
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_input: Mapped[str] = mapped_column(Text, nullable=False)
    command: Mapped[str | None] = mapped_column(String(32), nullable=True)
    args: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    cwd_before: Mapped[str] = mapped_column(Text, nullable=False)
    cwd_after: Mapped[str] = mapped_column(Text, nullable=False)
    stdout: Mapped[str] = mapped_column(Text, nullable=False, default="")
    stderr: Mapped[str] = mapped_column(Text, nullable=False, default="")
    exit_code: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    filesystem_changed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    duration_ms: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
