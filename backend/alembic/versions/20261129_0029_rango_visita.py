"""Rangos de visita en las guías operativas.

Revision ID: 20261129_0029
Revises: 20261129_0028
"""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0029"
down_revision = "20261129_0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("guia_drive", sa.Column("visita_desde", sa.Integer(), nullable=True))
    op.add_column("guia_drive", sa.Column("visita_hasta", sa.Integer(), nullable=True))
    op.execute("UPDATE guia_drive SET visita_desde = 3, visita_hasta = 3 WHERE alias_visita = 'V3' AND visita_desde IS NULL")


def downgrade() -> None:
    op.drop_column("guia_drive", "visita_hasta")
    op.drop_column("guia_drive", "visita_desde")
