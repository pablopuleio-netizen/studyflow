"""Alcance de la referencia: cruce de visita o visita de un laboratorio.

Revision ID: 20261128_0012
Revises: 20261128_0011
"""

from alembic import op
import sqlalchemy as sa

revision = "20261128_0012"
down_revision = "20261128_0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("referencia_externa", sa.Column("protocolo_id", sa.Integer, sa.ForeignKey("protocolo.id"), nullable=True))
    op.add_column("referencia_externa", sa.Column("alcance", sa.String(64), nullable=False, server_default=""))
    op.drop_constraint("referencia_externa_centro_id_sistema_tipo_id_externo_key", "referencia_externa", type_="unique")
    op.create_unique_constraint(
        "referencia_externa_centro_protocolo_tipo_alcance_key",
        "referencia_externa",
        ["centro_id", "protocolo_id", "sistema", "tipo", "id_externo", "alcance"],
    )


def downgrade() -> None:
    op.drop_constraint("referencia_externa_centro_protocolo_tipo_alcance_key", "referencia_externa", type_="unique")
    op.create_unique_constraint(
        "referencia_externa_centro_id_sistema_tipo_id_externo_key",
        "referencia_externa",
        ["centro_id", "sistema", "tipo", "id_externo"],
    )
    op.drop_column("referencia_externa", "alcance")
    op.drop_column("referencia_externa", "protocolo_id")
