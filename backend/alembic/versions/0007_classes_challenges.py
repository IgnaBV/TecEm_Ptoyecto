"""Docentes, clases virtuales y retos personalizados (Fases 8.1 a 8.3, docs/CONTRACT_PHASE8_X.md §2).

- ``users.role`` admite ``TEACHER`` ademas de ``STUDENT`` y ``ADMIN``.
- ``lab_sessions.kind`` admite ``challenge`` (entorno de un intento de reto).
- Tablas nuevas: ``teacher_requests``, ``classes``, ``class_memberships``, ``challenges``,
  ``challenge_versions``, ``challenge_attempts`` y ``class_point_transactions``.

Solo anade estructura: las filas existentes no cambian. El downgrade se niega si ya hay
docentes, clases o entornos de reto, para no perder datos academicos sin avisar.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_classes_challenges"
down_revision: str | None = "0006_assistance_levels"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ROLE_V6 = "role IN ('STUDENT', 'ADMIN')"
_ROLE_V7 = "role IN ('STUDENT', 'TEACHER', 'ADMIN')"
_KIND_V6 = "kind IN ('lab', 'mission')"
_KIND_V7 = "kind IN ('lab', 'mission', 'challenge')"
_ACTIVE_INDEX_WITH_KIND = "user_id IS NOT NULL AND archived_at IS NULL AND kind = 'lab'"

_NEW_TABLES = (
    "class_point_transactions",
    "challenge_attempts",
    "challenge_versions",
    "challenges",
    "class_memberships",
    "classes",
    "teacher_requests",
)


def _counter(name: str) -> sa.Column:
    return sa.Column(name, sa.Integer(), nullable=False, server_default=sa.text("0"))


def _swap_lab_kind(check_sql: str) -> None:
    with op.batch_alter_table("lab_sessions") as batch_op:
        batch_op.drop_constraint("ck_lab_sessions_kind", type_="check")
        batch_op.create_check_constraint("ck_lab_sessions_kind", check_sql)
        batch_op.drop_index("uq_lab_sessions_active_user")
        batch_op.create_index(
            "uq_lab_sessions_active_user",
            ["user_id"],
            unique=True,
            sqlite_where=sa.text(_ACTIVE_INDEX_WITH_KIND),
        )


def upgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_constraint("ck_users_role", type_="check")
        batch_op.create_check_constraint("ck_users_role", _ROLE_V7)
    _swap_lab_kind(_KIND_V7)

    op.create_table(
        "teacher_requests",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("message", sa.String(length=500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_by", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')", name="ck_teacher_requests_status"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["decided_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", name="uq_teacher_requests_user"),
    )

    op.create_table(
        "classes",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("teacher_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("invite_code", sa.String(length=12), nullable=False),
        sa.Column("invite_enabled", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("adaptive_enabled", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("status", sa.String(length=16), nullable=False, server_default=sa.text("'active'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('active', 'archived')", name="ck_classes_status"),
        sa.ForeignKeyConstraint(["teacher_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("invite_code", name="uq_classes_invite_code"),
    )
    op.create_index("ix_classes_teacher_id", "classes", ["teacher_id"])

    op.create_table(
        "class_memberships",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("class_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('active', 'removed')", name="ck_class_memberships_status"),
        sa.ForeignKeyConstraint(["class_id"], ["classes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("class_id", "user_id", name="uq_class_memberships_member"),
    )
    op.create_index("ix_class_memberships_user_id", "class_memberships", ["user_id"])

    op.create_table(
        "challenges",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("class_id", sa.String(length=36), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("published_version", sa.Integer(), nullable=True),
        sa.Column("latest_version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('draft', 'published', 'archived')", name="ck_challenges_status"
        ),
        sa.ForeignKeyConstraint(["class_id"], ["classes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_challenges_class_id", "challenges", ["class_id"])

    op.create_table(
        "challenge_versions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("challenge_id", sa.String(length=36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("difficulty", sa.Integer(), nullable=False),
        sa.Column("base_points", sa.Integer(), nullable=False),
        sa.Column("spec", sa.JSON(), nullable=False),
        sa.Column("opens_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("max_attempts", sa.Integer(), nullable=True),
        sa.Column("time_limit_minutes", sa.Integer(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("difficulty BETWEEN 1 AND 5", name="ck_challenge_versions_difficulty"),
        sa.CheckConstraint("base_points > 0", name="ck_challenge_versions_base_points"),
        sa.ForeignKeyConstraint(["challenge_id"], ["challenges.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("challenge_id", "version", name="uq_challenge_versions_version"),
    )

    op.create_table(
        "challenge_attempts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("class_id", sa.String(length=36), nullable=False),
        sa.Column("challenge_id", sa.String(length=36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("lab_session_id", sa.String(length=36), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("is_preview", sa.Boolean(), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        _counter("commands_total"),
        _counter("commands_success"),
        _counter("commands_failed"),
        _counter("syntax_errors"),
        _counter("invalid_operations"),
        _counter("hints_used"),
        _counter("tutor_requests"),
        sa.Column("objectives_total", sa.Integer(), nullable=False),
        _counter("objectives_completed"),
        sa.Column("failed_commands", sa.JSON(), nullable=True),
        sa.Column("objectives_done", sa.JSON(), nullable=True),
        _counter("points_awarded"),
        sa.CheckConstraint(
            "status IN ('active', 'completed', 'abandoned', 'expired')",
            name="ck_challenge_attempts_status",
        ),
        sa.CheckConstraint(
            "commands_success + commands_failed = commands_total",
            name="ck_challenge_attempts_commands",
        ),
        sa.ForeignKeyConstraint(["class_id"], ["classes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["challenge_id"], ["challenges.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["lab_session_id"], ["lab_sessions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("lab_session_id", name="uq_challenge_attempts_lab_session"),
    )
    op.create_index(
        "uq_challenge_attempts_active",
        "challenge_attempts",
        ["user_id", "challenge_id"],
        unique=True,
        sqlite_where=sa.text("status = 'active'"),
    )
    op.create_index("ix_challenge_attempts_class_user", "challenge_attempts", ["class_id", "user_id"])
    op.create_index("ix_challenge_attempts_challenge_id", "challenge_attempts", ["challenge_id"])

    op.create_table(
        "class_point_transactions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("class_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("challenge_id", sa.String(length=36), nullable=False),
        sa.Column("attempt_id", sa.String(length=36), nullable=False),
        sa.Column("reason", sa.String(length=24), nullable=False),
        sa.Column("points", sa.Integer(), nullable=False),
        sa.Column("operation_key", sa.String(length=120), nullable=False),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "reason IN ('challenge_completion', 'autonomy_bonus', 'adaptive_bonus')",
            name="ck_class_point_transactions_reason",
        ),
        sa.CheckConstraint("points >= 0", name="ck_class_point_transactions_points"),
        sa.ForeignKeyConstraint(["class_id"], ["classes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["challenge_id"], ["challenges.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["attempt_id"], ["challenge_attempts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("operation_key", name="uq_class_point_transactions_operation"),
    )
    op.create_index(
        "ix_class_point_transactions_class_user",
        "class_point_transactions",
        ["class_id", "user_id"],
    )


def downgrade() -> None:
    bind = op.get_bind()
    teachers = bind.execute(sa.text("SELECT COUNT(*) FROM users WHERE role = 'TEACHER'")).scalar_one()
    classes = bind.execute(sa.text("SELECT COUNT(*) FROM classes")).scalar_one()
    envs = bind.execute(
        sa.text("SELECT COUNT(*) FROM lab_sessions WHERE kind = 'challenge'")
    ).scalar_one()
    if teachers or classes or envs:
        raise RuntimeError(
            "No se puede bajar desde 0007_classes_challenges: hay "
            f"{teachers} docente(s), {classes} clase(s) y {envs} entorno(s) de reto. Bajar "
            "eliminaria datos academicos. Convierte los docentes en estudiantes y elimina las "
            "clases antes de bajar."
        )
    for table in _NEW_TABLES:
        op.drop_table(table)
    _swap_lab_kind(_KIND_V6)
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_constraint("ck_users_role", type_="check")
        batch_op.create_check_constraint("ck_users_role", _ROLE_V6)
