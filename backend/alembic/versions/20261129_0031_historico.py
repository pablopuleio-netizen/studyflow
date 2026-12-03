"""Histórico clínico independiente.

Revision ID: 20261129_0031
Revises: 20261129_0030
"""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0031"
down_revision = "20261129_0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "medicion_historica",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("centro_id", sa.Integer(), sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("protocolo", sa.String(80), nullable=False),
        sa.Column("participante", sa.String(64), nullable=False),
        sa.Column("visita", sa.String(40), nullable=False),
        sa.Column("visita_origen", sa.String(64), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=True),
        sa.Column("es_basal", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("variable", sa.String(40), nullable=False),
        sa.Column("toma", sa.Integer(), nullable=True),
        sa.Column("valor", sa.String(40), nullable=False),
        sa.Column("unidad", sa.String(24), nullable=True),
        sa.Column("hora", sa.String(8), nullable=True),
        sa.Column("referencia_alpha", sa.String(80), nullable=False),
        sa.Column("origen_id", sa.String(200), nullable=False),
        sa.Column("importado_en", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("centro_id", "origen_id"),
    )
    op.execute("ALTER TABLE medicion_historica ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE medicion_historica FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY centro_actual ON medicion_historica "
        "USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON medicion_historica TO studyflow_app")
    op.execute("GRANT USAGE, SELECT ON SEQUENCE medicion_historica_id_seq TO studyflow_app")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS centro_actual ON medicion_historica")
    op.drop_table("medicion_historica")
