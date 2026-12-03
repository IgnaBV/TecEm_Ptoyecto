"""Progresion de asistencia por objetivo (docs/CONTRACT_PHASE6_1.md §2).

- ``mission_help_events.objective_key`` (texto, anulable): objetivo al que se refiere la ayuda.
- ``mission_help_events.assist_level`` (entero, anulable, 1 a 3): nivel de orientacion.
- Indice unico parcial ``uq_help_contextual_level``: un nivel por objetivo y por intento.
- Indice unico parcial ``uq_help_solution``: una sola solucion por intento.

Solo anade columnas e indices: los eventos existentes quedan con NULL. El downgrade elimina
indices y columnas pero conserva todas las filas. Se niega si ya hay eventos del tutor
(tutor_contextual o tutor_solution), igual que 0005, para no dejar el esquema a medias.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_assistance_levels"
down_revision: str | None = "0005_mission_assistance"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CHECK_NAME = "ck_mission_help_events_assist_level"
_CHECK_SQL = "assist_level IS NULL OR assist_level BETWEEN 1 AND 3"


def upgrade() -> None:
    with op.batch_alter_table("mission_help_events") as batch_op:
        batch_op.add_column(sa.Column("objective_key", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("assist_level", sa.Integer(), nullable=True))
        batch_op.create_check_constraint(_CHECK_NAME, _CHECK_SQL)
    op.create_index(
        "uq_help_contextual_level",
        "mission_help_events",
        ["attempt_id", "objective_key", "assist_level"],
        unique=True,
        sqlite_where=sa.text("kind = 'tutor_contextual'"),
    )
    op.create_index(
        "uq_help_solution",
        "mission_help_events",
        ["attempt_id"],
        unique=True,
        sqlite_where=sa.text("kind = 'tutor_solution'"),
    )


def downgrade() -> None:
    # Se niega ANTES de tocar nada. Si no, una bajada encadenada hasta 0004 eliminaria
    # columnas y la revision 0005 la rechazaria despues, dejando el esquema a medias.
    bind = op.get_bind()
    events = bind.execute(
        sa.text(
            "SELECT COUNT(*) FROM mission_help_events "
            "WHERE kind IN ('tutor_contextual', 'tutor_solution')"
        )
    ).scalar_one()
    if events:
        raise RuntimeError(
            f"No se puede bajar desde 0006_assistance_levels: hay {events} evento(s) de ayuda del "
            "tutor en misiones (tutor_contextual o tutor_solution). Bajar esta revision eliminaria "
            "el objetivo y el nivel de esa ayuda, y 0005_mission_assistance ya rechaza bajar con "
            "esos eventos. Se niega para no dejar la base a medio bajar."
        )
    op.drop_index("uq_help_solution", table_name="mission_help_events")
    op.drop_index("uq_help_contextual_level", table_name="mission_help_events")
    with op.batch_alter_table("mission_help_events") as batch_op:
        batch_op.drop_constraint(_CHECK_NAME, type_="check")
        batch_op.drop_column("assist_level")
        batch_op.drop_column("objective_key")
