"""Decisiones de la gamificacion adaptativa (Fase 7, docs/CONTRACT_PHASE7.md §3).

Una fila por intento completado por primera vez: guarda la prediccion del modelo
adaptativo, la posicion en el ranking y el desglose de la bonificacion. Si no hubo
bonificacion, ``bonus_xp`` vale 0 y ``status`` explica el motivo. Sirve de auditoria
y alimenta la analitica: la XP real esta siempre en ``xp_transactions``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


class AdaptiveReward(Base):
    """Bonificacion adaptativa calculada al completar una mision por primera vez."""

    __tablename__ = "adaptive_rewards"
    __table_args__ = (
        CheckConstraint("bonus_xp >= 0", name="ck_adaptive_rewards_bonus"),
        CheckConstraint(
            "status IN ('applied', 'no_bonus', 'model_unavailable', 'prediction_failed')",
            name="ck_adaptive_rewards_status",
        ),
        UniqueConstraint("attempt_id", name="uq_adaptive_rewards_attempt"),
        Index("ix_adaptive_rewards_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    mission_id: Mapped[str] = mapped_column(String(48), ForeignKey("missions.id"), nullable=False)
    attempt_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mission_attempts.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    base_xp: Mapped[int] = mapped_column(Integer, nullable=False)
    bonus_xp: Mapped[int] = mapped_column(Integer, nullable=False)
    predicted_attempts: Mapped[float | None] = mapped_column(Float, nullable=True)
    ranking_position: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ranking_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ranking_percentile: Mapped[float | None] = mapped_column(Float, nullable=True)
    components: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    model_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    policy_version: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
