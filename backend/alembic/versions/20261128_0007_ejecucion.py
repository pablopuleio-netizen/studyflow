"""Ejecución de visitas y copia inmutable de la definición.

Revision ID: 20261128_0007
Revises: 20261128_0006
"""

from alembic import op
import sqlalchemy as sa

revision = "20261128_0007"
down_revision = "20261128_0006"
branch_labels = None
depends_on = None

TABLAS = ("participante", "visita_ejecucion", "respuesta", "fila_repetible", "evolucion", "adjunto")


def upgrade() -> None:
    op.create_table(
        "participante",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("protocolo_id", sa.Integer, sa.ForeignKey("protocolo.id"), nullable=False),
        sa.Column("codigo", sa.String(64), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("protocolo_id", "codigo"),
    )
    op.create_table(
        "visita_ejecucion",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("participante_id", sa.Integer, sa.ForeignKey("participante.id"), nullable=False),
        sa.Column("matriz_version_id", sa.Integer, sa.ForeignKey("matriz_version.id"), nullable=False),
        sa.Column("estado", sa.String(32), nullable=False),
        sa.Column("definicion", sa.JSON, nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("creado_por", sa.Integer, sa.ForeignKey("usuario.id"), nullable=True),
        sa.Column("modificado_en", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "respuesta",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("visita_id", sa.Integer, sa.ForeignKey("visita_ejecucion.id"), nullable=False),
        sa.Column("clave_estable", sa.String(64), nullable=False),
        sa.Column("fila", sa.Integer, nullable=False),
        sa.Column("valor", sa.JSON, nullable=True),
        sa.Column("modificado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("modificado_por", sa.Integer, sa.ForeignKey("usuario.id"), nullable=True),
        sa.UniqueConstraint("visita_id", "clave_estable", "fila"),
    )
    op.create_table(
        "fila_repetible",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("visita_id", sa.Integer, sa.ForeignKey("visita_ejecucion.id"), nullable=False),
        sa.Column("clave_arreglo", sa.String(64), nullable=False),
        sa.Column("orden", sa.Integer, nullable=False),
        sa.UniqueConstraint("visita_id", "clave_arreglo", "orden"),
    )
    op.create_table(
        "evolucion",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("visita_id", sa.Integer, sa.ForeignKey("visita_ejecucion.id"), nullable=False),
        sa.Column("texto", sa.Text, nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("creado_por", sa.Integer, sa.ForeignKey("usuario.id"), nullable=True),
    )
    op.create_table(
        "adjunto",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("visita_id", sa.Integer, sa.ForeignKey("visita_ejecucion.id"), nullable=False),
        sa.Column("nombre", sa.String(300), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("creado_por", sa.Integer, sa.ForeignKey("usuario.id"), nullable=True),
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
