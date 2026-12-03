"""La referencia de laboratorio guarda la ruta completa.

Revision ID: 20261128_0013
Revises: 20261128_0012
"""

from alembic import op
import sqlalchemy as sa

revision = "20261128_0013"
down_revision = "20261128_0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("referencia_externa", "id_externo", type_=sa.Text(), existing_type=sa.String(64))


def downgrade() -> None:
    op.alter_column("referencia_externa", "id_externo", type_=sa.String(64), existing_type=sa.Text())
