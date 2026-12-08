"""Calidad del histórico: versionado, fechas, EA Si/No/ND, trazas.

Revision ID: 20261208_0049
Revises: 20261207_0048
"""

from alembic import op
import sqlalchemy as sa

revision = "20261208_0049"
down_revision = "20261207_0048"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("medicion_historica", sa.Column("fecha_clinica", sa.Date(), nullable=True))
    op.add_column("medicion_historica", sa.Column("registrado_en_alpha", sa.DateTime(timezone=True), nullable=True))
    op.add_column("medicion_historica", sa.Column("rol_visita", sa.String(16), nullable=False, server_default="desconocido"))
    op.add_column("medicion_historica", sa.Column("valor_original", sa.String(80), nullable=True))
    op.add_column("medicion_historica", sa.Column("unidad_original", sa.String(24), nullable=True))
    op.add_column("medicion_historica", sa.Column("unidad_canonica", sa.String(24), nullable=True))
    op.add_column("medicion_historica", sa.Column("posicion", sa.String(40), nullable=True))
    op.add_column("medicion_historica", sa.Column("disponibilidad", sa.String(8), nullable=False, server_default="si"))
    op.add_column("medicion_historica", sa.Column("formulario_alpha_id", sa.String(80), nullable=True))
    op.execute("UPDATE medicion_historica SET fecha_clinica = fecha WHERE fecha_clinica IS NULL")
    op.execute(
        "UPDATE medicion_historica SET unidad_canonica = unidad "
        "WHERE unidad_canonica IS NULL AND unidad IS NOT NULL"
    )
    op.execute(
        "UPDATE medicion_historica SET valor_original = valor "
        "WHERE valor_original IS NULL"
    )

    op.create_table(
        "medicion_historica_revision",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("centro_id", sa.Integer(), sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("medicion_id", sa.Integer(), sa.ForeignKey("medicion_historica.id", ondelete="CASCADE"), nullable=False),
        sa.Column("origen_id", sa.String(200), nullable=False),
        sa.Column("protocolo", sa.String(80), nullable=False),
        sa.Column("participante", sa.String(64), nullable=False),
        sa.Column("visita", sa.String(40), nullable=False),
        sa.Column("visita_origen", sa.String(64), nullable=False),
        sa.Column("variable", sa.String(40), nullable=False),
        sa.Column("toma", sa.Integer(), nullable=True),
        sa.Column("valor", sa.String(40), nullable=False),
        sa.Column("valor_original", sa.String(80), nullable=True),
        sa.Column("unidad", sa.String(24), nullable=True),
        sa.Column("unidad_original", sa.String(24), nullable=True),
        sa.Column("unidad_canonica", sa.String(24), nullable=True),
        sa.Column("hora", sa.String(8), nullable=True),
        sa.Column("posicion", sa.String(40), nullable=True),
        sa.Column("disponibilidad", sa.String(8), nullable=False),
        sa.Column("referencia_alpha", sa.String(80), nullable=False),
        sa.Column("formulario_alpha_id", sa.String(80), nullable=True),
        sa.Column("seccion", sa.String(80), nullable=True),
        sa.Column("fecha_clinica", sa.Date(), nullable=True),
        sa.Column("registrado_en_alpha", sa.DateTime(timezone=True), nullable=True),
        sa.Column("observado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("importado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("capturado_por", sa.Integer(), nullable=True),
        sa.Column("reemplazado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reemplazado_por", sa.Integer(), nullable=True),
    )
    op.create_index(
        "ix_medicion_historica_revision_medicion",
        "medicion_historica_revision",
        ["medicion_id", "reemplazado_en"],
    )
    op.execute("ALTER TABLE medicion_historica_revision ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE medicion_historica_revision FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY centro_actual ON medicion_historica_revision "
        "USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON medicion_historica_revision TO studyflow_app")
    op.execute("GRANT USAGE, SELECT ON SEQUENCE medicion_historica_revision_id_seq TO studyflow_app")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS centro_actual ON medicion_historica_revision")
    op.drop_index("ix_medicion_historica_revision_medicion", table_name="medicion_historica_revision")
    op.drop_table("medicion_historica_revision")
    for col in (
        "formulario_alpha_id",
        "disponibilidad",
        "posicion",
        "unidad_canonica",
        "unidad_original",
        "valor_original",
        "rol_visita",
        "registrado_en_alpha",
        "fecha_clinica",
    ):
        op.drop_column("medicion_historica", col)
