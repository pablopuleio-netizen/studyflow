"""Asocia la paginación anterior a la carátula de dos páginas.

Revision ID: 20261129_0024
Revises: 20261129_0023
"""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0024"
down_revision = "20261129_0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("validacion_observacion", sa.Column("diseno", sa.String(32), nullable=False, server_default="una-pagina"))
    op.execute(
        "UPDATE validacion_observacion SET diseno = 'dos-paginas' WHERE codigo IN ('pagina-caratula-1', 'pagina-caratula-2')"
    )


def downgrade() -> None:
    op.drop_column("validacion_observacion", "diseno")
