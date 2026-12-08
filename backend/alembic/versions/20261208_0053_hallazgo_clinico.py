"""Hallazgo clínico Etapa 3: reglas versionadas + hallazgos + eventos.

Revision ID: 20261208_0053
Revises: 20261208_0052
"""

from alembic import op
import sqlalchemy as sa

revision = "20261208_0053"
down_revision = "20261208_0052"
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
        "regla_auditoria_clinica",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("codigo", sa.String(80), nullable=False, unique=True),
        sa.Column("categoria", sa.String(40), nullable=False),
        sa.Column("descripcion", sa.String(400), nullable=False),
        sa.Column("familia", sa.String(24), nullable=False, server_default="general"),
        sa.Column("alcance", sa.String(24), nullable=False, server_default="serie_visitas"),
        sa.Column("activa", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "regla_auditoria_version",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("regla_id", sa.Integer(), sa.ForeignKey("regla_auditoria_clinica.id"), nullable=False),
        sa.Column("centro_id", sa.Integer(), sa.ForeignKey("centro.id"), nullable=True),
        sa.Column("protocolo", sa.String(80), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("parametros", sa.JSON(), nullable=False),
        sa.Column("etiqueta", sa.String(200), nullable=False, server_default="umbrales orientativos QA"),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("regla_id", "centro_id", "protocolo", "version", name="uq_regla_version_alcance"),
    )
    # Catálogo global + overrides: sin RLS (centro_id NULL = default QA).
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON regla_auditoria_clinica TO studyflow_app")
    op.execute("GRANT USAGE, SELECT ON SEQUENCE regla_auditoria_clinica_id_seq TO studyflow_app")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON regla_auditoria_version TO studyflow_app")
    op.execute("GRANT USAGE, SELECT ON SEQUENCE regla_auditoria_version_id_seq TO studyflow_app")

    op.create_table(
        "hallazgo_clinico",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("centro_id", sa.Integer(), sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("identidad", sa.String(120), nullable=False),
        sa.Column("regla_codigo", sa.String(80), nullable=False),
        sa.Column("regla_version", sa.Integer(), nullable=False),
        sa.Column("categoria", sa.String(40), nullable=False),
        sa.Column("protocolo", sa.String(80), nullable=False),
        sa.Column("participante", sa.String(64), nullable=False),
        sa.Column("visita", sa.String(40), nullable=False),
        sa.Column("visita_origen", sa.String(64), nullable=False),
        sa.Column("fecha_clinica", sa.Date(), nullable=True),
        sa.Column("huella_evidencia", sa.String(64), nullable=False),
        sa.Column("motivo", sa.String(400), nullable=False),
        sa.Column("valores", sa.JSON(), nullable=False),
        sa.Column("evidencia", sa.JSON(), nullable=False),
        sa.Column("vigencia", sa.String(24), nullable=False, server_default="vigente"),
        sa.Column("estado_revision", sa.String(32), nullable=False, server_default="pendiente"),
        sa.Column("responsable_id", sa.Integer(), sa.ForeignKey("usuario.id"), nullable=True),
        sa.Column("observaciones", sa.String(500), nullable=False, server_default=""),
        sa.Column("detectado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("evaluado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fuente_datos", sa.String(16), nullable=False, server_default="demo"),
        sa.UniqueConstraint("centro_id", "identidad", name="uq_hallazgo_clinico_identidad"),
    )
    _rls("hallazgo_clinico")
    op.create_index("ix_hallazgo_clinico_filtros", "hallazgo_clinico", ["centro_id", "protocolo", "estado_revision", "categoria"])

    op.create_table(
        "hallazgo_clinico_evento",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("centro_id", sa.Integer(), sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("hallazgo_id", sa.Integer(), sa.ForeignKey("hallazgo_clinico.id", ondelete="CASCADE"), nullable=False),
        sa.Column("accion", sa.String(40), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("usuario.id"), nullable=True),
        sa.Column("ocurrido_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("antes", sa.JSON(), nullable=True),
        sa.Column("despues", sa.JSON(), nullable=True),
    )
    _rls("hallazgo_clinico_evento")


def downgrade() -> None:
    for tabla in ("hallazgo_clinico_evento", "hallazgo_clinico", "regla_auditoria_version"):
        op.execute(f"DROP POLICY IF EXISTS centro_actual ON {tabla}")
        op.drop_table(tabla)
    op.drop_table("regla_auditoria_clinica")
