"""Seguimiento de resultados de laboratorio. El informe queda en Alpha.

Revision ID: 20261128_0010
Revises: 20261128_0009
"""

from alembic import op
import sqlalchemy as sa

revision = "20261128_0010"
down_revision = "20261128_0009"
branch_labels = None
depends_on = None

TABLAS = ("seguimiento_laboratorio", "alerta_laboratorio")


def upgrade() -> None:
    op.create_table(
        "seguimiento_laboratorio",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("participante_id", sa.Integer, sa.ForeignKey("participante.id"), nullable=False),
        sa.Column("protocolo_id", sa.Integer, sa.ForeignKey("protocolo.id"), nullable=False),
        sa.Column("visita_id", sa.Integer, sa.ForeignKey("visita_ejecucion.id"), nullable=False),
        sa.Column("informe_ref", sa.String(120), nullable=False),
        sa.Column("recibido_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("medico_id", sa.Integer, sa.ForeignKey("usuario.id"), nullable=True),
        sa.Column("archivo_validado", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("significancia", sa.Text, nullable=True),
        sa.Column("revisado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revisado_por", sa.Integer, sa.ForeignKey("usuario.id"), nullable=True),
        sa.UniqueConstraint("visita_id", "informe_ref"),
    )
    op.create_table(
        "alerta_laboratorio",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("seguimiento_id", sa.Integer, sa.ForeignKey("seguimiento_laboratorio.id"), nullable=False),
        sa.Column("destinatario_id", sa.Integer, sa.ForeignKey("usuario.id"), nullable=False),
        sa.Column("motivo", sa.String(32), nullable=False),
        sa.Column("activa", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("creada_en", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("seguimiento_id", "destinatario_id", "motivo"),
    )
    for tabla in TABLAS:
        op.execute(f"ALTER TABLE {tabla} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {tabla} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY centro_actual ON {tabla} USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
        )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO studyflow_app")
    op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO studyflow_app")


def downgrade() -> None:
    for tabla in reversed(TABLAS):
        op.execute(f"DROP POLICY IF EXISTS centro_actual ON {tabla}")
        op.drop_table(tabla)
