"""Copia de prueba de la documentación. No aprueba la carátula.

Revision ID: 20261129_0022
Revises: 20261129_0021
"""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0022"
down_revision = "20261129_0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "prueba_documentacion",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("config_id", sa.Integer, sa.ForeignKey("caratula_config.id"), nullable=False),
        sa.Column("matriz_version_id", sa.Integer, nullable=False),
        sa.Column("version_etiqueta", sa.String(200), nullable=False),
        sa.Column("participante", sa.String(80), nullable=False),
        sa.Column("protocolo", sa.String(80), nullable=False),
        sa.Column("visita", sa.String(80), nullable=False),
        sa.Column("fecha", sa.String(32), nullable=False),
        sa.Column("medico", sa.String(120), nullable=False),
        sa.Column("caratula", sa.JSON, nullable=False),
        sa.Column("hoja", sa.JSON, nullable=False),
        sa.Column("estado", sa.String(32), nullable=False),
        sa.Column("creada_en", sa.DateTime(timezone=True), nullable=False),
    )
    op.execute("ALTER TABLE prueba_documentacion ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE prueba_documentacion FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY centro_actual ON prueba_documentacion USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON prueba_documentacion TO studyflow_app")
    op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO studyflow_app")


def downgrade() -> None:
    op.drop_table("prueba_documentacion")
