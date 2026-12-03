"""Visibilidad evaluada y día del horario. Sin respuestas.

Revision ID: 20261129_0017
Revises: 20261128_0016
"""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0017"
down_revision = "20261128_0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("campo_operativo", sa.Column("visibilidad", sa.String(16), nullable=True))
    op.add_column("campo_operativo", sa.Column("dia", sa.Date, nullable=True))


def downgrade() -> None:
    op.drop_column("campo_operativo", "dia")
    op.drop_column("campo_operativo", "visibilidad")
