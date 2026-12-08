"""Mediciones de Atención médica (PA, FC, antropometría).

Revision ID: 20261205_0039
Revises: 20261202_0038
"""

from alembic import op
import sqlalchemy as sa

revision = "20261205_0039"
down_revision = "20261202_0038"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "atencion_medicion",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("centro_id", sa.Integer(), sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("cita_id", sa.String(180), nullable=False),
        sa.Column("participante", sa.String(64), nullable=False, server_default=""),
        sa.Column("protocolo", sa.String(80), nullable=False, server_default=""),
        sa.Column("visita", sa.String(40), nullable=False, server_default=""),
        sa.Column("variable", sa.String(40), nullable=False),
        sa.Column("toma", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("valor", sa.String(40), nullable=False),
        sa.Column("unidad", sa.String(24), nullable=True),
        sa.Column("hora", sa.String(8), nullable=True),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.Column("actualizado_en", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_unique_constraint(
        "atencion_medicion_cita_var_toma",
        "atencion_medicion",
        ["centro_id", "fecha", "cita_id", "variable", "toma"],
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON atencion_medicion TO studyflow_app")
    op.execute("GRANT USAGE, SELECT ON SEQUENCE atencion_medicion_id_seq TO studyflow_app")
    op.execute("ALTER TABLE atencion_medicion ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE atencion_medicion FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY centro_actual ON atencion_medicion "
        "USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS centro_actual ON atencion_medicion")
    op.drop_constraint("atencion_medicion_cita_var_toma", "atencion_medicion", type_="unique")
    op.drop_table("atencion_medicion")
