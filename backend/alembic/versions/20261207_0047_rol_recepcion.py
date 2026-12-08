"""Rol recepción para el puesto de llegada.

Revision ID: 20261207_0047
Revises: 20261207_0046
"""

from alembic import op
import sqlalchemy as sa

revision = "20261207_0047"
down_revision = "20261207_0046"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            INSERT INTO rol (codigo, nombre)
            SELECT 'recepcion', 'Recepción'
            WHERE NOT EXISTS (SELECT 1 FROM rol WHERE codigo = 'recepcion')
            """
        )
    )


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM rol WHERE codigo = 'recepcion'"))
