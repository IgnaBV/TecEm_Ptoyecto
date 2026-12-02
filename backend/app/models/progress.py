"""Modelos ORM de progreso: XP, logros y logros de cada estudiante (docs/CONTRACT_PHASE6.md §2.4 y §2.5).

El XP total se calcula sumando ``xp_transactions``; nunca se guarda un total ni un nivel.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


class XpTransaction(Base):
    """Libro de experiencia: una fila por recompensa entregada."""

    __tablename__ = "xp_transactions"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_xp_transactions_amount"),
        CheckConstraint(
            "reason IN ('mission_completion', 'adaptive_bonus')", name="ck_xp_transactions_reason"
        ),
        UniqueConstraint("operation_key", name="uq_xp_transactions_operation_key"),
        Index("ix_xp_transactions_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    mission_id: Mapped[str] = mapped_column(String(48), ForeignKey("missions.id"), nullable=False)
    attempt_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("mission_attempts.id", ondelete="SET NULL"), nullable=True
    )
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(32), nullable=False)
    operation_key: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Achievement(Base):
    """Logro del catalogo, proyeccion sincronizada de achievements_catalog.py."""

    __tablename__ = "achievements"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    title: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(String(200), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class UserAchievement(Base):
    """Logro obtenido por un estudiante. Solo se inserta una vez por logro."""

    __tablename__ = "user_achievements"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "achievement_id", name="uq_user_achievements_user_achievement"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    achievement_id: Mapped[str] = mapped_column(
        String(48), ForeignKey("achievements.id"), nullable=False
    )
    attempt_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("mission_attempts.id", ondelete="SET NULL"), nullable=True
    )
    earned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
