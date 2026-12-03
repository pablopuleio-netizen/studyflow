"""Marca la guía importada de la carpeta operativa de las SC.

Revision ID: 20261129_0028
Revises: 20261129_0027
"""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0028"
down_revision = "20261129_0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("guia_drive", sa.Column("operativa", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.execute("UPDATE guia_drive SET operativa = true WHERE archivo_id = '1CzBmJ2oxvl03HC0Za1hHu09oATvz_aby'")


def downgrade() -> None:
    op.drop_column("guia_drive", "operativa")
