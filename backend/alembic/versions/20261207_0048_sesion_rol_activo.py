"""Rol activo elegido al iniciar sesión.

Revision ID: 20261207_0048
Revises: 20261207_0047
"""

from alembic import op
import sqlalchemy as sa

revision = "20261207_0048"
down_revision = "20261207_0047"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("sesion_acceso", sa.Column("rol_codigo", sa.String(64), nullable=True))


def downgrade() -> None:
    op.drop_column("sesion_acceso", "rol_codigo")
