"""Políticas de fila por centro. El rol de la aplicación no es superusuario.

Revision ID: 20261128_0005
Revises: 20261128_0004
"""

from alembic import op
import sqlalchemy as sa

revision = "20261128_0005"
down_revision = "20261128_0004"
branch_labels = None
depends_on = None

TABLAS_CON_CENTRO = (
    "protocolo",
    "protocolo_centro",
    "conexion_origen",
    "referencia_externa",
    "importacion",
    "evento_auditoria",
)

EXISTE = {
    "matriz_visita": """
        EXISTS (
            SELECT 1 FROM protocolo p
            WHERE p.id = matriz_visita.protocolo_id AND p.centro_id = centro_de_sesion()
        )
    """,
    "matriz_version": """
        EXISTS (
            SELECT 1 FROM matriz_visita m
            JOIN protocolo p ON p.id = m.protocolo_id
            WHERE m.id = matriz_version.matriz_visita_id AND p.centro_id = centro_de_sesion()
        )
    """,
    "formulario": """
        EXISTS (
            SELECT 1 FROM matriz_version v
            JOIN matriz_visita m ON m.id = v.matriz_visita_id
            JOIN protocolo p ON p.id = m.protocolo_id
            WHERE v.id = formulario.matriz_version_id AND p.centro_id = centro_de_sesion()
        )
    """,
    "campo": """
        EXISTS (
            SELECT 1 FROM formulario f
            JOIN matriz_version v ON v.id = f.matriz_version_id
            JOIN matriz_visita m ON m.id = v.matriz_visita_id
            JOIN protocolo p ON p.id = m.protocolo_id
            WHERE f.id = campo.formulario_id AND p.centro_id = centro_de_sesion()
        )
    """,
    "condicion_grupo": """
        EXISTS (
            SELECT 1 FROM campo c
            JOIN formulario f ON f.id = c.formulario_id
            JOIN matriz_version v ON v.id = f.matriz_version_id
            JOIN matriz_visita m ON m.id = v.matriz_visita_id
            JOIN protocolo p ON p.id = m.protocolo_id
            WHERE c.id = condicion_grupo.campo_origen_id AND p.centro_id = centro_de_sesion()
        )
    """,
    "condicion_destino": """
        EXISTS (
            SELECT 1 FROM condicion_grupo g
            JOIN campo c ON c.id = g.campo_origen_id
            JOIN formulario f ON f.id = c.formulario_id
            JOIN matriz_version v ON v.id = f.matriz_version_id
            JOIN matriz_visita m ON m.id = v.matriz_visita_id
            JOIN protocolo p ON p.id = m.protocolo_id
            WHERE g.id = condicion_destino.grupo_id AND p.centro_id = centro_de_sesion()
        )
    """,
    "plantilla_reutilizable": """
        EXISTS (
            SELECT 1 FROM protocolo p
            WHERE p.id = plantilla_reutilizable.protocolo_id AND p.centro_id = centro_de_sesion()
        )
    """,
}


def upgrade() -> None:
    op.add_column("evento_auditoria", sa.Column("centro_id", sa.Integer(), nullable=True))
    op.create_foreign_key("evento_auditoria_centro_fk", "evento_auditoria", "centro", ["centro_id"], ["id"])
    op.execute(
        """
        CREATE OR REPLACE FUNCTION centro_de_sesion() RETURNS integer AS $$
        BEGIN
            RETURN NULLIF(current_setting('app.centro_id', true), '')::integer;
        EXCEPTION WHEN others THEN
            RETURN NULL;
        END;
        $$ LANGUAGE plpgsql STABLE;
        """
    )
    for tabla in TABLAS_CON_CENTRO:
        predicado = "centro_id = centro_de_sesion()"
        op.execute(f"ALTER TABLE {tabla} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {tabla} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY centro_actual ON {tabla} USING ({predicado}) WITH CHECK ({predicado})")
    for tabla, predicado in EXISTE.items():
        op.execute(f"ALTER TABLE {tabla} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {tabla} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY centro_actual ON {tabla} USING ({predicado}) WITH CHECK ({predicado})")
    op.execute(
        """
        DO $$ BEGIN
            CREATE ROLE studyflow_app LOGIN PASSWORD 'studyflow' NOSUPERUSER NOBYPASSRLS;
        EXCEPTION WHEN duplicate_object THEN
            NULL;
        END $$;
        """
    )
    op.execute("GRANT USAGE ON SCHEMA public TO studyflow_app")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO studyflow_app")
    op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO studyflow_app")
    op.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO studyflow_app")
    op.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO studyflow_app")


def downgrade() -> None:
    for tabla in (*TABLAS_CON_CENTRO, *EXISTE):
        op.execute(f"DROP POLICY IF EXISTS centro_actual ON {tabla}")
        op.execute(f"ALTER TABLE {tabla} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {tabla} DISABLE ROW LEVEL SECURITY")
    op.execute("DROP FUNCTION IF EXISTS centro_de_sesion()")
    op.drop_constraint("evento_auditoria_centro_fk", "evento_auditoria", type_="foreignkey")
    op.drop_column("evento_auditoria", "centro_id")
