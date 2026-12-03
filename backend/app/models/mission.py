"""Modelos ORM de misiones (docs/CONTRACT_PHASE6.md §2.1 a §2.3).

``missions`` es una proyeccion sincronizada del catalogo en codigo
(app/services/missions/catalog.py); la fuente de verdad es el codigo.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


class Mission(Base):
    """Mision del catalogo, tal como se conoce en la base de datos."""

    __tablename__ = "missions"
    __table_args__ = (
        CheckConstraint("difficulty BETWEEN 1 AND 5", name="ck_missions_difficulty"),
        CheckConstraint("xp_reward > 0", name="ck_missions_xp_reward"),
        UniqueConstraint("position", name="uq_missions_position"),
    )

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    chapter: Mapped[int] = mapped_column(Integer, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    summary: Mapped[str] = mapped_column(String(300), nullable=False)
    difficulty: Mapped[int] = mapped_column(Integer, nullable=False)
    xp_reward: Mapped[int] = mapped_column(Integer, nullable=False)
    available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    catalog_version: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class MissionAttempt(Base):
    """Intento de un estudiante en una mision. Su entorno es una fila de lab_sessions."""

    __tablename__ = "mission_attempts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'completed', 'abandoned', 'expired')",
            name="ck_mission_attempts_status",
        ),
        CheckConstraint(
            "commands_success + commands_failed = commands_total",
            name="ck_mission_attempts_commands",
        ),
        # Un unico intento activo por estudiante (§2.2).
        Index(
            "uq_mission_attempts_active_user",
            "user_id",
            unique=True,
            sqlite_where=text("status = 'active'"),
        ),
        UniqueConstraint(
            "user_id", "mission_id", "attempt_number", name="uq_mission_attempts_number"
        ),
        Index("ix_mission_attempts_user_id", "user_id"),
        Index("ix_mission_attempts_user_mission_status", "user_id", "mission_id", "status"),
        UniqueConstraint("lab_session_id", name="uq_mission_attempts_lab_session"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    mission_id: Mapped[str] = mapped_column(
        String(48), ForeignKey("missions.id", ondelete="RESTRICT"), nullable=False
    )
    lab_session_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("lab_sessions.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    is_replay: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    restarts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    validation_requests: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    commands_total: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    commands_success: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    commands_failed: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    syntax_errors: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    invalid_operations: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    objectives_total: Mapped[int] = mapped_column(Integer, nullable=False)
    objectives_completed: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    features_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)


class MissionHelpEvent(Base):
    """Ayuda pedida durante un intento: pistas y peticiones al tutor (§2.3)."""

    __tablename__ = "mission_help_events"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('hint', 'tutor_message', 'tutor_topic', 'tutor_explain_error', "
            "'tutor_contextual', 'tutor_solution')",
            name="ck_mission_help_events_kind",
        ),
        CheckConstraint(
            "assist_level IS NULL OR assist_level BETWEEN 1 AND 3",
            name="ck_mission_help_events_assist_level",
        ),
        # Cada nivel de pista se registra una sola vez por intento.
        UniqueConstraint("attempt_id", "hint_level", name="uq_mission_help_events_hint_level"),
        Index("ix_mission_help_events_attempt_id", "attempt_id"),
        # Progresion por objetivo (docs/CONTRACT_PHASE6_1.md §2): un nivel por objetivo y
        # una sola solucion por intento. Solo aplican a sus tipos de evento.
        Index(
            "uq_help_contextual_level",
            "attempt_id",
            "objective_key",
            "assist_level",
            unique=True,
            sqlite_where=text("kind = 'tutor_contextual'"),
        ),
        Index(
            "uq_help_solution",
            "attempt_id",
            unique=True,
            sqlite_where=text("kind = 'tutor_solution'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    attempt_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mission_attempts.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    hint_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    objective_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    assist_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
