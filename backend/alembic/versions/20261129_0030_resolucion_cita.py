"""Resolución por cita, sin alias global.

Revision ID: 20261129_0030
Revises: 20261129_0029
"""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0030"
down_revision = "20261129_0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("asignacion_protocolo_cita", "protocolo_id", existing_type=sa.Integer(), nullable=True)
    op.add_column("asignacion_protocolo_cita", sa.Column("codigo_operativo", sa.String(80), nullable=True))
    op.add_column("asignacion_protocolo_cita", sa.Column("visita_asignada", sa.String(80), nullable=True))


def downgrade() -> None:
    op.drop_column("asignacion_protocolo_cita", "visita_asignada")
    op.drop_column("asignacion_protocolo_cita", "codigo_operativo")
