"""Control de documento en papel sobre la tabla de adjunto.

Revision ID: 20261128_0009
Revises: 20261128_0008
"""

from alembic import op
import sqlalchemy as sa

revision = "20261128_0009"
down_revision = "20261128_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("adjunto", sa.Column("recibido", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("adjunto", sa.Column("fecha_documento", sa.Date(), nullable=True))
    op.add_column("adjunto", sa.Column("verificado", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("adjunto", sa.Column("observaciones", sa.Text(), nullable=True))
    op.add_column("adjunto", sa.Column("responsable_id", sa.Integer(), nullable=True))
    op.create_foreign_key("adjunto_responsable_fk", "adjunto", "usuario", ["responsable_id"], ["id"])


def downgrade() -> None:
    op.drop_constraint("adjunto_responsable_fk", "adjunto", type_="foreignkey")
    for columna in ("responsable_id", "observaciones", "verificado", "fecha_documento", "recibido"):
        op.drop_column("adjunto", columna)
