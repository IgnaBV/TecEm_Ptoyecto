"""Linea base: esquema del laboratorio anterior a la Fase 5.1.

Reproduce exactamente las tres tablas que creaba create_all en la Fase 4
(volcado de backend/data/backups/rootquest-pre-fase-5-1-20261202-022432.db).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_baseline"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # lab_sessions se crea sin su FK a lab_nodes (ciclo de claves); esa FK se anade despues.
    op.create_table(
        "lab_sessions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("cwd_node_id", sa.String(length=36), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("history_seq", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "lab_nodes",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("session_id", sa.String(length=36), nullable=False),
        sa.Column("parent_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("node_type", sa.String(length=9), nullable=False),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("modified_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("node_type IN ('file', 'directory')", name="ck_lab_nodes_node_type"),
        sa.ForeignKeyConstraint(["session_id"], ["lab_sessions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["parent_id"], ["lab_nodes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "session_id", "parent_id", "name", name="uq_lab_nodes_session_parent_name"
        ),
    )
    with op.batch_alter_table("lab_sessions") as batch_op:
        batch_op.create_foreign_key(
            "fk_lab_sessions_cwd_node_id",
            "lab_nodes",
            ["cwd_node_id"],
            ["id"],
            ondelete="SET NULL",
        )
    op.create_table(
        "lab_command_executions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("session_id", sa.String(length=36), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("raw_input", sa.Text(), nullable=False),
        sa.Column("command", sa.String(length=32), nullable=True),
        sa.Column("args", sa.JSON(), nullable=False),
        sa.Column("cwd_before", sa.Text(), nullable=False),
        sa.Column("cwd_after", sa.Text(), nullable=False),
        sa.Column("stdout", sa.Text(), nullable=False),
        sa.Column("stderr", sa.Text(), nullable=False),
        sa.Column("exit_code", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("filesystem_changed", sa.Boolean(), nullable=False),
        sa.Column("duration_ms", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('success', 'syntax_error', 'unsupported', 'unknown_command', "
            "'invalid_operation', 'empty')",
            name="ck_lab_exec_status",
        ),
        sa.ForeignKeyConstraint(["session_id"], ["lab_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_lab_sessions_last_activity_at", "lab_sessions", ["last_activity_at"])
    op.create_index("ix_lab_nodes_session_parent", "lab_nodes", ["session_id", "parent_id"])
    op.create_index("ix_lab_exec_session_seq", "lab_command_executions", ["session_id", "seq"])


def downgrade() -> None:
    op.drop_index("ix_lab_exec_session_seq", table_name="lab_command_executions")
    op.drop_table("lab_command_executions")
    op.drop_index("ix_lab_nodes_session_parent", table_name="lab_nodes")
    op.drop_table("lab_nodes")
    op.drop_index("ix_lab_sessions_last_activity_at", table_name="lab_sessions")
    op.drop_table("lab_sessions")
