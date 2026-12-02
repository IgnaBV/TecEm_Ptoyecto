"""Misiones, intentos, ayudas, XP y logros; kind en lab_sessions (Fase 6, docs/CONTRACT_PHASE6.md §1 y §2).

Solo anade estructura y la columna ``kind`` (las filas existentes quedan como 'lab').
El downgrade se niega si hay entornos de mision: no se pierden intentos sin avisar.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_missions"
down_revision: str | None = "0002_users_auth"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ACTIVE_INDEX_WITH_KIND = "user_id IS NOT NULL AND archived_at IS NULL AND kind = 'lab'"
_ACTIVE_INDEX_WITHOUT_KIND = "user_id IS NOT NULL AND archived_at IS NULL"


def upgrade() -> None:
    op.create_table(
        "missions",
        sa.Column("id", sa.String(length=48), nullable=False),
        sa.Column("chapter", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("summary", sa.String(length=300), nullable=False),
        sa.Column("difficulty", sa.Integer(), nullable=False),
        sa.Column("xp_reward", sa.Integer(), nullable=False),
        sa.Column("available", sa.Boolean(), nullable=False),
        sa.Column("catalog_version", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("difficulty BETWEEN 1 AND 5", name="ck_missions_difficulty"),
        sa.CheckConstraint("xp_reward > 0", name="ck_missions_xp_reward"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("position", name="uq_missions_position"),
    )
    op.create_table(
        "achievements",
        sa.Column("id", sa.String(length=48), nullable=False),
        sa.Column("title", sa.String(length=80), nullable=False),
        sa.Column("description", sa.String(length=200), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("available", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "mission_attempts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("mission_id", sa.String(length=48), nullable=False),
        sa.Column("lab_session_id", sa.String(length=36), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("is_replay", sa.Boolean(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("restarts", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "validation_requests", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
        sa.Column("commands_total", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("commands_success", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("commands_failed", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("syntax_errors", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "invalid_operations", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
        sa.Column("objectives_total", sa.Integer(), nullable=False),
        sa.Column(
            "objectives_completed", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
        sa.Column("features_snapshot", sa.JSON(), nullable=True),
        sa.CheckConstraint(
            "status IN ('active', 'completed', 'abandoned', 'expired')",
            name="ck_mission_attempts_status",
        ),
        sa.CheckConstraint(
            "commands_success + commands_failed = commands_total",
            name="ck_mission_attempts_commands",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["mission_id"], ["missions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["lab_session_id"], ["lab_sessions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id", "mission_id", "attempt_number", name="uq_mission_attempts_number"
        ),
        sa.UniqueConstraint("lab_session_id", name="uq_mission_attempts_lab_session"),
    )
    op.create_index("ix_mission_attempts_user_id", "mission_attempts", ["user_id"])
    op.create_index(
        "ix_mission_attempts_user_mission_status",
        "mission_attempts",
        ["user_id", "mission_id", "status"],
    )
    op.create_index(
        "uq_mission_attempts_active_user",
        "mission_attempts",
        ["user_id"],
        unique=True,
        sqlite_where=sa.text("status = 'active'"),
    )
    op.create_table(
        "mission_help_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("attempt_id", sa.String(length=36), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("hint_level", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "kind IN ('hint', 'tutor_message', 'tutor_topic', 'tutor_explain_error')",
            name="ck_mission_help_events_kind",
        ),
        sa.ForeignKeyConstraint(["attempt_id"], ["mission_attempts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("attempt_id", "hint_level", name="uq_mission_help_events_hint_level"),
    )
    op.create_index("ix_mission_help_events_attempt_id", "mission_help_events", ["attempt_id"])
    op.create_table(
        "xp_transactions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("mission_id", sa.String(length=48), nullable=False),
        sa.Column("attempt_id", sa.String(length=36), nullable=True),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=32), nullable=False),
        sa.Column("operation_key", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_xp_transactions_amount"),
        sa.CheckConstraint("reason IN ('mission_completion')", name="ck_xp_transactions_reason"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["mission_id"], ["missions.id"]),
        sa.ForeignKeyConstraint(["attempt_id"], ["mission_attempts.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("operation_key", name="uq_xp_transactions_operation_key"),
    )
    op.create_index("ix_xp_transactions_user_id", "xp_transactions", ["user_id"])
    op.create_table(
        "user_achievements",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("achievement_id", sa.String(length=48), nullable=False),
        sa.Column("attempt_id", sa.String(length=36), nullable=True),
        sa.Column("earned_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["achievement_id"], ["achievements.id"]),
        sa.ForeignKeyConstraint(["attempt_id"], ["mission_attempts.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id", "achievement_id", name="uq_user_achievements_user_achievement"
        ),
    )

    with op.batch_alter_table("lab_sessions") as batch_op:
        batch_op.add_column(
            sa.Column("kind", sa.String(length=16), nullable=False, server_default=sa.text("'lab'"))
        )
        batch_op.create_check_constraint("ck_lab_sessions_kind", "kind IN ('lab', 'mission')")
        batch_op.drop_index("uq_lab_sessions_active_user")
        batch_op.create_index(
            "uq_lab_sessions_active_user",
            ["user_id"],
            unique=True,
            sqlite_where=sa.text(_ACTIVE_INDEX_WITH_KIND),
        )


def downgrade() -> None:
    bind = op.get_bind()
    missions_envs = bind.execute(
        sa.text("SELECT COUNT(*) FROM lab_sessions WHERE kind = 'mission'")
    ).scalar_one()
    if missions_envs:
        raise RuntimeError(
            f"No se puede bajar a 0002_users_auth: hay {missions_envs} entorno(s) de misión "
            "(lab_sessions.kind = 'mission'). Termina o elimina esos intentos antes de bajar."
        )

    op.drop_index("ix_xp_transactions_user_id", table_name="xp_transactions")
    op.drop_table("user_achievements")
    op.drop_table("xp_transactions")
    op.drop_index("ix_mission_help_events_attempt_id", table_name="mission_help_events")
    op.drop_table("mission_help_events")
    op.drop_index("uq_mission_attempts_active_user", table_name="mission_attempts")
    op.drop_index("ix_mission_attempts_user_mission_status", table_name="mission_attempts")
    op.drop_index("ix_mission_attempts_user_id", table_name="mission_attempts")
    op.drop_table("mission_attempts")
    op.drop_table("achievements")
    op.drop_table("missions")

    with op.batch_alter_table("lab_sessions") as batch_op:
        batch_op.drop_index("uq_lab_sessions_active_user")
        batch_op.create_index(
            "uq_lab_sessions_active_user",
            ["user_id"],
            unique=True,
            sqlite_where=sa.text(_ACTIVE_INDEX_WITHOUT_KIND),
        )
        batch_op.drop_constraint("ck_lab_sessions_kind", type_="check")
        batch_op.drop_column("kind")
