"""Modelos ORM del modulo de docentes, clases y retos (Fases 8.1 a 8.3, docs/CONTRACT_PHASE8_X.md §2).

- ``teacher_requests``: solicitudes de cuenta docente que autoriza un administrador.
- ``classes`` y ``class_memberships``: clases virtuales y sus estudiantes.
- ``challenges`` y ``challenge_versions``: retos personalizados con versiones inmutables.
- ``challenge_attempts``: intentos de los estudiantes (y pruebas del docente).
- ``class_point_transactions``: puntos de clase, independientes de la XP global.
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


class TeacherRequest(Base):
    """Solicitud de un estudiante para convertirse en docente."""

    __tablename__ = "teacher_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')", name="ck_teacher_requests_status"
        ),
        UniqueConstraint("user_id", name="uq_teacher_requests_user"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    message: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class Classroom(Base):
    """Clase virtual de un docente."""

    __tablename__ = "classes"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'archived')", name="ck_classes_status"),
        UniqueConstraint("invite_code", name="uq_classes_invite_code"),
        Index("ix_classes_teacher_id", "teacher_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    teacher_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    invite_code: Mapped[str] = mapped_column(String(12), nullable=False)
    invite_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("1")
    )
    adaptive_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("0")
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="active", server_default=text("'active'")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ClassMembership(Base):
    """Estudiante inscrito en una clase."""

    __tablename__ = "class_memberships"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'removed')", name="ck_class_memberships_status"),
        UniqueConstraint("class_id", "user_id", name="uq_class_memberships_member"),
        Index("ix_class_memberships_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    class_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("classes.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Challenge(Base):
    """Reto personalizado. Su contenido vive en ``challenge_versions``."""

    __tablename__ = "challenges"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'published', 'archived')", name="ck_challenges_status"
        ),
        Index("ix_challenges_class_id", "class_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    class_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("classes.id", ondelete="CASCADE"), nullable=False
    )
    created_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    # Version publicada que reciben los estudiantes (None mientras sea borrador).
    published_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Ultima version guardada (el borrador que se edita).
    latest_version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ChallengeVersion(Base):
    """Version de un reto. Una version publicada no se modifica nunca."""

    __tablename__ = "challenge_versions"
    __table_args__ = (
        UniqueConstraint("challenge_id", "version", name="uq_challenge_versions_version"),
        CheckConstraint("difficulty BETWEEN 1 AND 5", name="ck_challenge_versions_difficulty"),
        CheckConstraint("base_points > 0", name="ck_challenge_versions_base_points"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    challenge_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("challenges.id", ondelete="CASCADE"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    difficulty: Mapped[int] = mapped_column(Integer, nullable=False)
    base_points: Mapped[int] = mapped_column(Integer, nullable=False)
    # Especificacion completa validada (texto, entorno, objetivos, pistas y asistencia).
    spec: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    opens_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    max_attempts: Mapped[int | None] = mapped_column(Integer, nullable=True)
    time_limit_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ChallengeAttempt(Base):
    """Intento de un reto. ``is_preview`` marca la prueba del docente (no puntua)."""

    __tablename__ = "challenge_attempts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'completed', 'abandoned', 'expired')",
            name="ck_challenge_attempts_status",
        ),
        CheckConstraint(
            "commands_success + commands_failed = commands_total",
            name="ck_challenge_attempts_commands",
        ),
        # Un unico intento activo por usuario y reto.
        Index(
            "uq_challenge_attempts_active",
            "user_id",
            "challenge_id",
            unique=True,
            sqlite_where=text("status = 'active'"),
        ),
        UniqueConstraint("lab_session_id", name="uq_challenge_attempts_lab_session"),
        Index("ix_challenge_attempts_class_user", "class_id", "user_id"),
        Index("ix_challenge_attempts_challenge_id", "challenge_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    class_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("classes.id", ondelete="CASCADE"), nullable=False
    )
    challenge_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("challenges.id", ondelete="CASCADE"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    lab_session_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("lab_sessions.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    is_preview: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    commands_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    commands_success: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    commands_failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    syntax_errors: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    invalid_operations: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    hints_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    tutor_requests: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    objectives_total: Mapped[int] = mapped_column(Integer, nullable=False)
    objectives_completed: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    # Errores por comando ({"rm": 2, ...}) para la analitica del docente.
    failed_commands: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # Claves de los objetivos cumplidos en la ultima evaluacion.
    objectives_done: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    points_awarded: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))


class ClassPointTransaction(Base):
    """Puntos de clase. Nunca modifican la XP global ni los niveles oficiales."""

    __tablename__ = "class_point_transactions"
    __table_args__ = (
        CheckConstraint(
            "reason IN ('challenge_completion', 'autonomy_bonus', 'adaptive_bonus')",
            name="ck_class_point_transactions_reason",
        ),
        CheckConstraint("points >= 0", name="ck_class_point_transactions_points"),
        UniqueConstraint("operation_key", name="uq_class_point_transactions_operation"),
        Index("ix_class_point_transactions_class_user", "class_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    class_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("classes.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    challenge_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("challenges.id", ondelete="CASCADE"), nullable=False
    )
    attempt_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("challenge_attempts.id", ondelete="CASCADE"), nullable=False
    )
    reason: Mapped[str] = mapped_column(String(24), nullable=False)
    points: Mapped[int] = mapped_column(Integer, nullable=False)
    operation_key: Mapped[str] = mapped_column(String(120), nullable=False)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


__all__ = [
    "Challenge",
    "ChallengeAttempt",
    "ChallengeVersion",
    "ClassMembership",
    "ClassPointTransaction",
    "Classroom",
    "TeacherRequest",
]
