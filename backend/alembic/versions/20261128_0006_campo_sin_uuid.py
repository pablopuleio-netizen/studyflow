"""Permite plantillas de ArrayField sin UUID propio.

Revision ID: 20261128_0006
Revises: 20261128_0005
"""

from alembic import op
import sqlalchemy as sa

revision = "20261128_0006"
down_revision = "20261128_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("campo", "clave_estable", existing_type=sa.String(36), nullable=True)


def downgrade() -> None:
    op.alter_column("campo", "clave_estable", existing_type=sa.String(36), nullable=False)
