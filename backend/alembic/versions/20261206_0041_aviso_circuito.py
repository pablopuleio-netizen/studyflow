"""Avisos operativos del circuito de visita por rol.

Revision ID: 20261206_0041
Revises: 20261205_0040
"""

from alembic import op
import sqlalchemy as sa

revision = "20261206_0041"
down_revision = "20261205_0040"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "aviso_circuito",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("centro_id", sa.Integer(), sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("cita_id", sa.String(180), nullable=False, server_default=""),
        sa.Column("paciente", sa.String(80), nullable=False, server_default=""),
        sa.Column("nombre", sa.String(160), nullable=False, server_default=""),
        sa.Column("protocolo", sa.String(80), nullable=False, server_default=""),
        sa.Column("visita", sa.String(40), nullable=False, server_default=""),
        sa.Column("destinatario", sa.String(40), nullable=False),
        sa.Column("texto", sa.String(160), nullable=False),
        sa.Column("clave", sa.String(220), nullable=False),
        sa.Column("accion", sa.String(40), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_unique_constraint("aviso_circuito_clave", "aviso_circuito", ["centro_id", "clave"])
    op.create_index("aviso_circuito_dia_destino", "aviso_circuito", ["centro_id", "fecha", "destinatario"])
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON aviso_circuito TO studyflow_app")
    op.execute("GRANT USAGE, SELECT ON SEQUENCE aviso_circuito_id_seq TO studyflow_app")
    op.execute("ALTER TABLE aviso_circuito ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE aviso_circuito FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY centro_actual ON aviso_circuito "
        "USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS centro_actual ON aviso_circuito")
    op.drop_index("aviso_circuito_dia_destino", table_name="aviso_circuito")
    op.drop_constraint("aviso_circuito_clave", "aviso_circuito", type_="unique")
    op.drop_table("aviso_circuito")
