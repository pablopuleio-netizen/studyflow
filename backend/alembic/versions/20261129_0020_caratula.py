"""Configuración de carátula por visita. No copia procedimientos sola.

Revision ID: 20261129_0020
Revises: 20261129_0019
"""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0020"
down_revision = "20261129_0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "caratula_vinculo",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("codigo_calendario", sa.String(80), nullable=False),
        sa.Column("protocolo_id", sa.Integer, sa.ForeignKey("protocolo.id"), nullable=False),
        sa.UniqueConstraint("centro_id", "codigo_calendario"),
    )
    op.create_table(
        "caratula_config",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("protocolo_id", sa.Integer, sa.ForeignKey("protocolo.id"), nullable=False),
        sa.Column("matriz_version_id", sa.Integer, sa.ForeignKey("matriz_version.id"), nullable=False),
        sa.Column("alias", sa.String(80), nullable=False),
        sa.Column("estado", sa.String(32), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("aprobada_en", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "caratula_procedimiento",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("config_id", sa.Integer, sa.ForeignKey("caratula_config.id"), nullable=False),
        sa.Column("orden", sa.Integer, nullable=False),
        sa.Column("formulario_id", sa.Integer, sa.ForeignKey("formulario.id"), nullable=False),
        sa.Column("campo_id", sa.Integer, sa.ForeignKey("campo.id"), nullable=True),
        sa.Column("nombre", sa.String(300), nullable=False),
        sa.Column("condicion", sa.String(32), nullable=False),
        sa.Column("instrucciones", sa.Text, nullable=False),
    )
    op.create_table(
        "caratula_emitida",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("config_id", sa.Integer, sa.ForeignKey("caratula_config.id"), nullable=False),
        sa.Column("matriz_version_id", sa.Integer, nullable=False),
        sa.Column("version_etiqueta", sa.String(200), nullable=False),
        sa.Column("alias", sa.String(80), nullable=False),
        sa.Column("participante_codigo", sa.String(80), nullable=False),
        sa.Column("fecha", sa.String(32), nullable=False),
        sa.Column("modalidad", sa.String(32), nullable=False),
        sa.Column("medico", sa.String(120), nullable=False),
        sa.Column("lineas", sa.JSON, nullable=False),
        sa.Column("emitida_en", sa.DateTime(timezone=True), nullable=False),
    )
    for tabla in ("caratula_vinculo", "caratula_config", "caratula_procedimiento", "caratula_emitida"):
        op.execute(f"ALTER TABLE {tabla} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {tabla} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY centro_actual ON {tabla} USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
        )
    op.execute(
        """
        INSERT INTO caratula_vinculo (centro_id, codigo_calendario, protocolo_id)
        SELECT c.id, 'GZVA', p.id
        FROM centro c
        JOIN protocolo p ON p.codigo = 'J2A-MC-GZVA'
        WHERE c.codigo = '82687'
        """
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO studyflow_app")
    op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO studyflow_app")


def downgrade() -> None:
    for tabla in ("caratula_emitida", "caratula_procedimiento", "caratula_config", "caratula_vinculo"):
        op.execute(f"DROP POLICY IF EXISTS centro_actual ON {tabla}")
        op.drop_table(tabla)
