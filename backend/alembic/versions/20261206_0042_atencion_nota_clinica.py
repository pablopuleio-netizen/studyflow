"""Campos clínicos en nota de Atención: EA, med concomitante y detalle.

Revision ID: 20261206_0042
Revises: 20261206_0041
"""

from alembic import op
import sqlalchemy as sa

revision = "20261206_0042"
down_revision = "20261206_0041"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("atencion_nota", sa.Column("eventos_adversos", sa.String(8), nullable=False, server_default=""))
    op.add_column("atencion_nota", sa.Column("med_concomitante", sa.String(8), nullable=False, server_default=""))
    op.add_column("atencion_nota", sa.Column("detalle", sa.Text(), nullable=False, server_default=""))


def downgrade() -> None:
    op.drop_column("atencion_nota", "detalle")
    op.drop_column("atencion_nota", "med_concomitante")
    op.drop_column("atencion_nota", "eventos_adversos")
