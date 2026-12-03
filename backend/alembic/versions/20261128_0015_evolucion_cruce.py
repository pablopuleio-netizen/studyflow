"""La evolución de origen conserva el cruce de la visita.

Revision ID: 20261128_0015
Revises: 20261128_0014
"""

from alembic import op
import sqlalchemy as sa

revision = "20261128_0015"
down_revision = "20261128_0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("evolucion_origen", sa.Column("cruce", sa.String(64), nullable=False, server_default=""))


def downgrade() -> None:
    op.drop_column("evolucion_origen", "cruce")
