"""Asistencia del tutor en misiones (docs/CONTRACT_PHASE6_1.md §4).

- ``mission_help_events.kind`` admite ``tutor_contextual`` y ``tutor_solution``.

Solo amplia una restriccion: no modifica filas existentes. El downgrade se niega si ya hay
eventos de esos tipos, para no perder registros de ayuda sin avisar.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_mission_assistance"
down_revision: str | None = "0004_ranking_adaptive"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KIND_V4 = "kind IN ('hint', 'tutor_message', 'tutor_topic', 'tutor_explain_error')"
_KIND_V5 = (
    "kind IN ('hint', 'tutor_message', 'tutor_topic', 'tutor_explain_error', "
    "'tutor_contextual', 'tutor_solution')"
)


def upgrade() -> None:
    with op.batch_alter_table("mission_help_events") as batch_op:
        batch_op.drop_constraint("ck_mission_help_events_kind", type_="check")
        batch_op.create_check_constraint("ck_mission_help_events_kind", _KIND_V5)


def downgrade() -> None:
    bind = op.get_bind()
    events = bind.execute(
        sa.text("SELECT COUNT(*) FROM mission_help_events WHERE kind IN ('tutor_contextual', 'tutor_solution')")
    ).scalar_one()
    if events:
        raise RuntimeError(
            f"No se puede bajar a 0004_ranking_adaptive: hay {events} evento(s) de ayuda del tutor "
            "en misiones (tutor_contextual o tutor_solution) en mission_help_events. "
            "Se perderia ese registro de ayuda."
        )
    with op.batch_alter_table("mission_help_events") as batch_op:
        batch_op.drop_constraint("ck_mission_help_events_kind", type_="check")
        batch_op.create_check_constraint("ck_mission_help_events_kind", _KIND_V4)
