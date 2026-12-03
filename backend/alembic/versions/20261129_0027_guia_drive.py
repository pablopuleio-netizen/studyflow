"""Sección de Drive importada como candidata. No aprueba la guía.

Revision ID: 20261129_0027
Revises: 20261129_0026
"""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0027"
down_revision = "20261129_0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "guia_drive",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("archivo_id", sa.String(120), nullable=False),
        sa.Column("codigo_protocolo", sa.String(80), nullable=False),
        sa.Column("nombre", sa.String(300), nullable=False),
        sa.Column("enlace", sa.String(300), nullable=False),
        sa.Column("seccion", sa.String(120), nullable=False),
        sa.Column("alias_visita", sa.String(80), nullable=False),
        sa.Column("modificado", sa.String(40), nullable=False),
        sa.Column("version_declarada", sa.String(80), nullable=False),
        sa.Column("estado", sa.String(32), nullable=False),
        sa.Column("procedimientos", sa.JSON, nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("centro_id", "archivo_id", "seccion"),
    )
    op.execute("ALTER TABLE guia_drive ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE guia_drive FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY centro_actual ON guia_drive USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON guia_drive TO studyflow_app")
    op.alter_column("guia_cobertura", "config_id", existing_type=sa.Integer(), nullable=True)
    op.alter_column("guia_cobertura", "protocolo_id", existing_type=sa.Integer(), nullable=True)
    op.add_column("guia_cobertura", sa.Column("guia_drive_id", sa.Integer(), sa.ForeignKey("guia_drive.id"), nullable=True))


def downgrade() -> None:
    op.drop_column("guia_cobertura", "guia_drive_id")
    op.execute("DROP POLICY IF EXISTS centro_actual ON guia_drive")
    op.drop_table("guia_drive")
