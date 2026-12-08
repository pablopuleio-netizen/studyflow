"""Tablas de extracción Alpha en studyflow_alpha.

Revision ID: 20261207_0001
Revises:
Create Date: 2026-12-07
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261207_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "extraccion_corrida",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("protocolo_alpha_id", sa.Integer(), nullable=False),
        sa.Column("codigo_protocolo", sa.String(length=120), nullable=False),
        sa.Column("centro_alpha", sa.String(length=64), nullable=True),
        sa.Column("origen", sa.String(length=32), nullable=False, server_default="extension"),
        sa.Column("capturado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("usuario_studyflow_id", sa.Integer(), nullable=True),
        sa.Column("estado", sa.String(length=32), nullable=False, server_default="ok"),
        sa.Column("resumen", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("error", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_extraccion_corrida_protocolo_fecha", "extraccion_corrida", ["protocolo_alpha_id", "capturado_en"])
    op.create_table(
        "extraccion_documento",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("corrida_id", sa.Integer(), nullable=False),
        sa.Column("tipo", sa.String(length=32), nullable=False),
        sa.Column("clave_externa", sa.String(length=120), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(["corrida_id"], ["extraccion_corrida.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON extraccion_corrida TO studyflow_alpha_app")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON extraccion_documento TO studyflow_alpha_app")
    op.execute("GRANT USAGE, SELECT ON SEQUENCE extraccion_corrida_id_seq TO studyflow_alpha_app")
    op.execute("GRANT USAGE, SELECT ON SEQUENCE extraccion_documento_id_seq TO studyflow_alpha_app")


def downgrade() -> None:
    op.drop_table("extraccion_documento")
    op.drop_index("ix_extraccion_corrida_protocolo_fecha", table_name="extraccion_corrida")
    op.drop_table("extraccion_corrida")
