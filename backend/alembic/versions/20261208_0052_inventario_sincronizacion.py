"""Inventario Alpha (consulta fechada) y sincronización histórica.

Revision ID: 20261208_0052
Revises: 20261208_0051
"""

from alembic import op
import sqlalchemy as sa

revision = "20261208_0052"
down_revision = "20261208_0051"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "inventario_alpha_consulta",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("centro_id", sa.Integer(), sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("protocolo", sa.String(80), nullable=False),
        sa.Column("protocolo_alpha_id", sa.String(64), nullable=True),
        sa.Column("participante", sa.String(64), nullable=True),
        sa.Column("alcance", sa.String(16), nullable=False, server_default="protocolo"),
        sa.Column("consultado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("procedencia", sa.String(32), nullable=False, server_default="extension_alpha"),
        sa.Column("paginas_leidas", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("page_size", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("corte", sa.String(32), nullable=False, server_default="desconocido"),
        sa.Column("total_alpha", sa.Integer(), nullable=True),
        sa.Column("filas_leidas", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("denominador_confiable", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("participantes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("visitas", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("futuras", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("registradas", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("capturadas", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("parciales", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sin_mediciones_aplicables", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("desconocidas", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("detalle", sa.JSON(), nullable=True),
        sa.Column("usuario_id", sa.Integer(), nullable=True),
    )
    op.execute("ALTER TABLE inventario_alpha_consulta ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY centro_actual ON inventario_alpha_consulta "
        "USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON inventario_alpha_consulta TO studyflow_app")
    op.execute("GRANT USAGE, SELECT ON SEQUENCE inventario_alpha_consulta_id_seq TO studyflow_app")

    op.create_table(
        "sincronizacion_historica",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("centro_id", sa.Integer(), sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("alcance", sa.String(16), nullable=False),
        sa.Column("protocolo", sa.String(80), nullable=True),
        sa.Column("participante", sa.String(64), nullable=True),
        sa.Column("estado", sa.String(24), nullable=False, server_default="pendiente"),
        sa.Column("motivo_bloqueo", sa.String(200), nullable=True),
        sa.Column("extension_heartbeat", sa.DateTime(timezone=True), nullable=True),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("iniciado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("actualizado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finalizado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ultima_exitosa_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cursor_participante", sa.String(64), nullable=True),
        sa.Column("cursor_visita", sa.String(64), nullable=True),
        sa.Column("participantes_procesados", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("visitas_procesadas", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("capturas_nuevas", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("capturas_actualizadas", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("capturas_sin_cambio", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("errores", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_estimado", sa.Integer(), nullable=True),
        sa.Column("progreso_pct", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cancelar", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("detalle", sa.JSON(), nullable=True),
        sa.Column("usuario_id", sa.Integer(), nullable=True),
        sa.Column("inventario_consulta_id", sa.Integer(), sa.ForeignKey("inventario_alpha_consulta.id"), nullable=True),
    )
    op.create_index(
        "ix_sincronizacion_activa_alcance",
        "sincronizacion_historica",
        ["centro_id", "alcance", "protocolo", "participante", "estado"],
    )
    op.execute("ALTER TABLE sincronizacion_historica ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY centro_actual ON sincronizacion_historica "
        "USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON sincronizacion_historica TO studyflow_app")
    op.execute("GRANT USAGE, SELECT ON SEQUENCE sincronizacion_historica_id_seq TO studyflow_app")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS centro_actual ON sincronizacion_historica")
    op.drop_index("ix_sincronizacion_activa_alcance", table_name="sincronizacion_historica")
    op.drop_table("sincronizacion_historica")
    op.execute("DROP POLICY IF EXISTS centro_actual ON inventario_alpha_consulta")
    op.drop_table("inventario_alpha_consulta")
