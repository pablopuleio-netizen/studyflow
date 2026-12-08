"""Origen del horario de visita (paso / manual) y vínculo opcional al paso.

Revision ID: 20261207_0046
Revises: 20261206_0045
"""

from alembic import op
import sqlalchemy as sa

revision = "20261207_0046"
down_revision = "20261206_0045"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "horario_visita",
        sa.Column("origen", sa.String(16), nullable=True),
    )
    op.add_column(
        "horario_visita",
        sa.Column("paso_cita_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_horario_visita_paso_cita",
        "horario_visita",
        "paso_cita",
        ["paso_cita_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_horario_visita_paso_cita", "horario_visita", type_="foreignkey")
    op.drop_column("horario_visita", "paso_cita_id")
    op.drop_column("horario_visita", "origen")
