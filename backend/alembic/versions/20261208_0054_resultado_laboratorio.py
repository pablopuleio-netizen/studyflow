"""Etapa 4A: resultado_laboratorio + revisión append-only.

Revision ID: 20261208_0054
Revises: 20261208_0053
"""

from alembic import op
import sqlalchemy as sa

revision = "20261208_0054"
down_revision = "20261208_0053"
branch_labels = None
depends_on = None


def _rls(tabla: str) -> None:
    op.execute(f"ALTER TABLE {tabla} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY centro_actual ON {tabla} "
        f"USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {tabla} TO studyflow_app")
    op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {tabla}_id_seq TO studyflow_app")


def upgrade() -> None:
    op.create_table(
        "resultado_laboratorio",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("centro_id", sa.Integer(), sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("protocolo", sa.String(80), nullable=False),
        sa.Column("participante", sa.String(64), nullable=False),
        sa.Column("visita", sa.String(40), nullable=False),
        sa.Column("visita_origen", sa.String(64), nullable=False),
        sa.Column("parametro_original", sa.String(120), nullable=False),
        sa.Column("parametro_codigo", sa.String(64), nullable=False),
        sa.Column("tipo_resultado", sa.String(16), nullable=False, server_default="numerico"),
        sa.Column("valor", sa.String(80), nullable=False),
        sa.Column("valor_numerico", sa.Float(), nullable=True),
        sa.Column("operador", sa.String(8), nullable=True),
        sa.Column("unidad_original", sa.String(40), nullable=True),
        sa.Column("unidad_normalizada", sa.String(40), nullable=True),
        sa.Column("ref_min", sa.Float(), nullable=True),
        sa.Column("ref_max", sa.Float(), nullable=True),
        sa.Column("ref_texto", sa.String(120), nullable=True),
        sa.Column("laboratorio_origen", sa.String(16), nullable=True),
        sa.Column("tipo_muestra", sa.String(40), nullable=True),
        sa.Column("extraccion_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resultado_en", sa.Date(), nullable=True),
        sa.Column("anormal_informado", sa.Boolean(), nullable=True),
        sa.Column("cs_ncs", sa.String(8), nullable=True),
        sa.Column("es_basal", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("identidad", sa.String(120), nullable=False),
        sa.Column("origen_id", sa.String(200), nullable=False),
        sa.Column("fuente", sa.String(16), nullable=False, server_default="demo"),
        sa.Column("disponibilidad", sa.String(8), nullable=False, server_default="si"),
        sa.Column("referencia_origen", sa.String(120), nullable=True),
        sa.Column("importado_en", sa.DateTime(timezone=True), nullable=False),
        # origen_id es la clave de upsert; identidad lógica puede repetirse (duplicados QA).
        sa.UniqueConstraint("centro_id", "origen_id", name="uq_resultado_lab_origen"),
    )
    _rls("resultado_laboratorio")
    op.create_index(
        "ix_resultado_lab_serie",
        "resultado_laboratorio",
        ["centro_id", "protocolo", "participante", "parametro_codigo"],
    )
    op.create_index(
        "ix_resultado_lab_identidad",
        "resultado_laboratorio",
        ["centro_id", "identidad"],
    )

    op.create_table(
        "resultado_laboratorio_revision",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("centro_id", sa.Integer(), sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("resultado_id", sa.Integer(), sa.ForeignKey("resultado_laboratorio.id", ondelete="CASCADE"), nullable=False),
        sa.Column("origen_id", sa.String(200), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("importado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reemplazado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reemplazado_por", sa.Integer(), nullable=True),
    )
    _rls("resultado_laboratorio_revision")


def downgrade() -> None:
    for tabla in ("resultado_laboratorio_revision", "resultado_laboratorio"):
        op.execute(f"DROP POLICY IF EXISTS centro_actual ON {tabla}")
        op.drop_table(tabla)
