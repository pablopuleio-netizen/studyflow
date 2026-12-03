"""Metadatos operativos de Alpha. Sin respuestas ni archivos.

Revision ID: 20261128_0016
Revises: 20261128_0015
"""

from alembic import op
import sqlalchemy as sa

revision = "20261128_0016"
down_revision = "20261128_0015"
branch_labels = None
depends_on = None

TABLAS = ("lectura_operativa", "laboratorio_origen", "campo_operativo", "visita_operativa")


def upgrade() -> None:
    op.create_table(
        "lectura_operativa",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("protocolo_id", sa.Integer, sa.ForeignKey("protocolo.id"), nullable=False),
        sa.Column("leido_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor_id", sa.Integer, sa.ForeignKey("usuario.id"), nullable=True),
        sa.Column("visitas", sa.Integer, nullable=False),
    )
    op.create_table(
        "laboratorio_origen",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("protocolo_id", sa.Integer, sa.ForeignKey("protocolo.id"), nullable=False),
        sa.Column("visita_externa", sa.String(64), nullable=False),
        sa.Column("path", sa.Text, nullable=False),
        sa.Column("uploaded_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("validado", sa.Boolean, nullable=False),
        sa.Column("validado_por", sa.String(64), nullable=True),
        sa.UniqueConstraint("centro_id", "protocolo_id", "path", "visita_externa"),
    )
    op.create_table(
        "campo_operativo",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("protocolo_id", sa.Integer, sa.ForeignKey("protocolo.id"), nullable=False),
        sa.Column("visita_externa", sa.String(64), nullable=False),
        sa.Column("formulario", sa.String(64), nullable=False),
        sa.Column("clave", sa.String(64), nullable=False),
        sa.Column("clase", sa.String(16), nullable=False),
        sa.Column("obligatorio", sa.Boolean, nullable=False),
        sa.Column("vacio", sa.Boolean, nullable=False),
        sa.Column("hora", sa.String(16), nullable=True),
        sa.UniqueConstraint("centro_id", "protocolo_id", "visita_externa", "formulario", "clave", "clase"),
    )
    op.create_table(
        "visita_operativa",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("protocolo_id", sa.Integer, sa.ForeignKey("protocolo.id"), nullable=False),
        sa.Column("participante_id", sa.Integer, sa.ForeignKey("participante.id"), nullable=False),
        sa.Column("visita_externa", sa.String(64), nullable=False),
        sa.Column("cruce", sa.String(64), nullable=False),
        sa.Column("fecha", sa.Date, nullable=True),
        sa.Column("significado_fecha", sa.String(32), nullable=False),
        sa.UniqueConstraint("centro_id", "protocolo_id", "visita_externa"),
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
