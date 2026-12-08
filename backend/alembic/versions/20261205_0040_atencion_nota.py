"""Notas libres de Atención médica para Coordinación.

Revision ID: 20261205_0040
Revises: 20261205_0039
"""

from alembic import op
import sqlalchemy as sa

revision = "20261205_0040"
down_revision = "20261205_0039"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "atencion_nota",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("centro_id", sa.Integer(), sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("cita_id", sa.String(180), nullable=False),
        sa.Column("participante", sa.String(64), nullable=False, server_default=""),
        sa.Column("protocolo", sa.String(80), nullable=False, server_default=""),
        sa.Column("visita", sa.String(40), nullable=False, server_default=""),
        sa.Column("texto", sa.Text(), nullable=False, server_default=""),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.Column("actualizado_en", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_unique_constraint("atencion_nota_cita_dia", "atencion_nota", ["centro_id", "fecha", "cita_id"])
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON atencion_nota TO studyflow_app")
    op.execute("GRANT USAGE, SELECT ON SEQUENCE atencion_nota_id_seq TO studyflow_app")
    op.execute("ALTER TABLE atencion_nota ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE atencion_nota FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY centro_actual ON atencion_nota "
        "USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS centro_actual ON atencion_nota")
    op.drop_constraint("atencion_nota_cita_dia", "atencion_nota", type_="unique")
    op.drop_table("atencion_nota")
