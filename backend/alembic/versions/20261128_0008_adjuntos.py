"""Metadatos de archivos clínicos. El binario no se guarda en PostgreSQL.

Revision ID: 20261128_0008
Revises: 20261128_0007
"""

from alembic import op
import sqlalchemy as sa

revision = "20261128_0008"
down_revision = "20261128_0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("adjunto", sa.Column("extension", sa.String(16), nullable=True))
    op.add_column("adjunto", sa.Column("mime", sa.String(80), nullable=True))
    op.add_column("adjunto", sa.Column("tamano", sa.Integer(), nullable=True))
    op.add_column("adjunto", sa.Column("ubicacion", sa.String(300), nullable=True))
    op.add_column("adjunto", sa.Column("clave_campo", sa.String(64), nullable=True))
    op.add_column("adjunto", sa.Column("formulario_orden", sa.Integer(), nullable=True))
    op.add_column("adjunto", sa.Column("fila", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("adjunto", sa.Column("participante_id", sa.Integer(), nullable=True))
    op.add_column("adjunto", sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("adjunto", sa.Column("reemplaza_id", sa.Integer(), nullable=True))
    op.create_foreign_key("adjunto_participante_fk", "adjunto", "participante", ["participante_id"], ["id"])


def downgrade() -> None:
    op.drop_constraint("adjunto_participante_fk", "adjunto", type_="foreignkey")
    for columna in ("reemplaza_id", "activo", "participante_id", "fila", "formulario_orden", "clave_campo", "ubicacion", "tamano", "mime", "extension"):
        op.drop_column("adjunto", columna)
