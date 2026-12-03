"""Historial de llegada marcada y deshecha.

Revision ID: 20261129_0036
Revises: 20261129_0035
"""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0036"
down_revision = "20261129_0035"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("llegada", sa.Column("usuario_id", sa.Integer(), nullable=True))
    op.create_table(
        "llegada_historial",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("centro_id", sa.Integer(), sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("paciente", sa.String(160), nullable=False),
        sa.Column("nombre", sa.String(160), nullable=False),
        sa.Column("accion", sa.String(16), nullable=False),
        sa.Column("hora", sa.String(5), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=True),
        sa.Column("ocurrido_en", sa.DateTime(timezone=True), nullable=False),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON llegada_historial TO studyflow_app")
    op.execute("GRANT USAGE, SELECT ON SEQUENCE llegada_historial_id_seq TO studyflow_app")
    op.execute("ALTER TABLE llegada_historial ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE llegada_historial FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY centro_actual ON llegada_historial "
        "USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS centro_actual ON llegada_historial")
    op.drop_table("llegada_historial")
    op.drop_column("llegada", "usuario_id")
