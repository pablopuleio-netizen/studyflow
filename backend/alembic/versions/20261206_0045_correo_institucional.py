"""Correo institucional confirmado por administrador (Calendar write).

Revision ID: 20261206_0045
Revises: 20261206_0044
"""

from alembic import op
import sqlalchemy as sa

revision = "20261206_0045"
down_revision = "20261206_0044"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("usuario", sa.Column("correo_institucional", sa.String(200), nullable=False, server_default=""))
    op.add_column(
        "usuario",
        sa.Column("correo_institucional_confirmado", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("usuario", "correo_institucional_confirmado")
    op.drop_column("usuario", "correo_institucional")
