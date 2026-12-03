"""Guarda la cobertura de Drive elegida por la SC. No aprueba carátulas.

Revision ID: 20261129_0025
Revises: 20261129_0024
"""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0025"
down_revision = "20261129_0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "guia_cobertura",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("codigo_calendario", sa.String(80), nullable=False),
        sa.Column("alias_visita", sa.String(80), nullable=False),
        sa.Column("config_id", sa.Integer, sa.ForeignKey("caratula_config.id"), nullable=False),
        sa.Column("protocolo_id", sa.Integer, sa.ForeignKey("protocolo.id"), nullable=False),
        sa.Column("documento", sa.String(200), nullable=False),
        sa.Column("version_etiqueta", sa.String(200), nullable=False),
        sa.Column("seccion", sa.String(80), nullable=False),
        sa.Column("usuario_id", sa.Integer, sa.ForeignKey("usuario.id"), nullable=False),
        sa.Column("registrada_en", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("centro_id", "codigo_calendario", "alias_visita"),
    )
    op.execute("ALTER TABLE guia_cobertura ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE guia_cobertura FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY centro_actual ON guia_cobertura USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON guia_cobertura TO studyflow_app")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS centro_actual ON guia_cobertura")
    op.drop_table("guia_cobertura")
