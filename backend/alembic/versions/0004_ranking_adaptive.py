"""Ranking y gamificacion adaptativa (Fase 7, docs/CONTRACT_PHASE7.md §3).

- ``xp_transactions.reason`` admite ``adaptive_bonus`` ademas de ``mission_completion``.
- Nueva tabla ``adaptive_rewards`` (auditoria de cada decision de bonificacion).

Solo anade estructura: no modifica filas existentes. El downgrade se niega si ya hay
bonificaciones entregadas, para no perder XP sin avisar.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_ranking_adaptive"
down_revision: str | None = "0003_missions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_REASON_V3 = "reason IN ('mission_completion')"
_REASON_V4 = "reason IN ('mission_completion', 'adaptive_bonus')"


def upgrade() -> None:
    with op.batch_alter_table("xp_transactions") as batch_op:
        batch_op.drop_constraint("ck_xp_transactions_reason", type_="check")
        batch_op.create_check_constraint("ck_xp_transactions_reason", _REASON_V4)

    op.create_table(
        "adaptive_rewards",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("mission_id", sa.String(length=48), nullable=False),
        sa.Column("attempt_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("base_xp", sa.Integer(), nullable=False),
        sa.Column("bonus_xp", sa.Integer(), nullable=False),
        sa.Column("predicted_attempts", sa.Float(), nullable=True),
        sa.Column("ranking_position", sa.Integer(), nullable=True),
        sa.Column("ranking_total", sa.Integer(), nullable=True),
        sa.Column("ranking_percentile", sa.Float(), nullable=True),
        sa.Column("components", sa.JSON(), nullable=False),
        sa.Column("model_version", sa.String(length=32), nullable=True),
        sa.Column("policy_version", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("bonus_xp >= 0", name="ck_adaptive_rewards_bonus"),
        sa.CheckConstraint(
            "status IN ('applied', 'no_bonus', 'model_unavailable', 'prediction_failed')",
            name="ck_adaptive_rewards_status",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["mission_id"], ["missions.id"]),
        sa.ForeignKeyConstraint(["attempt_id"], ["mission_attempts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("attempt_id", name="uq_adaptive_rewards_attempt"),
    )
    op.create_index("ix_adaptive_rewards_user_id", "adaptive_rewards", ["user_id"])


def downgrade() -> None:
    bind = op.get_bind()
    bonuses = bind.execute(
        sa.text("SELECT COUNT(*) FROM xp_transactions WHERE reason = 'adaptive_bonus'")
    ).scalar_one()
    if bonuses:
        raise RuntimeError(
            f"No se puede bajar a 0003_missions: hay {bonuses} bonificacion(es) adaptativa(s) "
            "en xp_transactions. Se perderia XP de los estudiantes."
        )
    op.drop_index("ix_adaptive_rewards_user_id", table_name="adaptive_rewards")
    op.drop_table("adaptive_rewards")
    with op.batch_alter_table("xp_transactions") as batch_op:
        batch_op.drop_constraint("ck_xp_transactions_reason", type_="check")
        batch_op.create_check_constraint("ck_xp_transactions_reason", _REASON_V3)
