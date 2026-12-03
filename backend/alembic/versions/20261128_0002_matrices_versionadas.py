"""Matrices de visita versionadas.

Revision ID: 20261128_0002
Revises: 20261128_0001
"""

from alembic import op
import sqlalchemy as sa

revision = "20261128_0002"
down_revision = "20261128_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("protocolo", sa.Column("titulo_completo", sa.Text(), nullable=True))
    op.add_column("protocolo", sa.Column("fase", sa.String(32), nullable=True))
    op.add_column("protocolo", sa.Column("referencia_origen", sa.String(64), nullable=True))
    op.create_table(
        "etapa",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("codigo", sa.String(64), nullable=False, unique=True),
        sa.Column("nombre", sa.String(120), nullable=False),
    )
    op.bulk_insert(
        sa.table("etapa", sa.column("codigo", sa.String), sa.column("nombre", sa.String)),
        [
            {"codigo": "seleccion", "nombre": "Selección"},
            {"codigo": "randomizacion", "nombre": "Randomización"},
        ],
    )
    op.create_table(
        "matriz_visita",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("protocolo_id", sa.Integer, sa.ForeignKey("protocolo.id"), nullable=False),
        sa.Column("codigo_logico", sa.Integer, nullable=False),
        sa.Column("orden", sa.Integer, nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("creado_por", sa.Integer, sa.ForeignKey("usuario.id"), nullable=True),
        sa.UniqueConstraint("protocolo_id", "codigo_logico"),
        sa.UniqueConstraint("protocolo_id", "orden"),
    )
    op.create_table(
        "matriz_version",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("matriz_visita_id", sa.Integer, sa.ForeignKey("matriz_visita.id"), nullable=False),
        sa.Column("numero", sa.Integer, nullable=False),
        sa.Column("estado", sa.String(32), nullable=False),
        sa.Column("titulo", sa.String(200), nullable=False),
        sa.Column("etapa_id", sa.Integer, sa.ForeignKey("etapa.id"), nullable=False),
        sa.Column("orden", sa.Integer, nullable=False),
        sa.Column("tipo_de_visita", sa.String(32), nullable=False),
        sa.Column("es_basal", sa.Boolean, nullable=False),
        sa.Column("offset_cantidad", sa.Integer, nullable=False),
        sa.Column("offset_unidad", sa.String(16), nullable=False),
        sa.Column("offset_desde", sa.String(64), nullable=True),
        sa.Column("ventana_menos", sa.Integer, nullable=False),
        sa.Column("ventana_mas", sa.Integer, nullable=False),
        sa.Column("notas", sa.Text, nullable=False),
        sa.Column("referencia_origen", sa.String(64), nullable=True),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("creado_por", sa.Integer, sa.ForeignKey("usuario.id"), nullable=True),
        sa.UniqueConstraint("matriz_visita_id", "numero"),
        sa.CheckConstraint("estado in ('borrador', 'vigente', 'historica')", name="matriz_version_estado"),
        sa.CheckConstraint("offset_unidad in ('dia', 'semana', 'mes')", name="matriz_version_unidad"),
        sa.CheckConstraint("ventana_menos >= 0 AND ventana_mas >= 0", name="matriz_version_ventana"),
    )
    op.create_index(
        "matriz_una_vigente",
        "matriz_version",
        ["matriz_visita_id"],
        unique=True,
        postgresql_where=sa.text("estado = 'vigente'"),
        sqlite_where=sa.text("estado = 'vigente'"),
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION matriz_version_proteger() RETURNS trigger AS $$
        BEGIN
            IF TG_OP = 'DELETE' AND OLD.estado <> 'borrador' THEN
                RAISE EXCEPTION 'una versión publicada no se elimina';
            END IF;
            IF TG_OP = 'UPDATE' AND OLD.estado = 'historica' THEN
                RAISE EXCEPTION 'una versión histórica no se modifica';
            END IF;
            IF TG_OP = 'UPDATE' AND OLD.estado = 'vigente' AND (
                NEW.titulo IS DISTINCT FROM OLD.titulo OR
                NEW.offset_cantidad IS DISTINCT FROM OLD.offset_cantidad OR
                NEW.offset_unidad IS DISTINCT FROM OLD.offset_unidad OR
                NEW.ventana_menos IS DISTINCT FROM OLD.ventana_menos OR
                NEW.ventana_mas IS DISTINCT FROM OLD.ventana_mas OR
                NEW.es_basal IS DISTINCT FROM OLD.es_basal OR
                NEW.etapa_id IS DISTINCT FROM OLD.etapa_id OR
                NEW.numero IS DISTINCT FROM OLD.numero OR
                NEW.estado NOT IN (OLD.estado, 'historica')
            ) THEN
                RAISE EXCEPTION 'el contenido publicado no se sobrescribe';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER matriz_version_sin_sobrescribir
        BEFORE UPDATE OR DELETE ON matriz_version
        FOR EACH ROW EXECUTE FUNCTION matriz_version_proteger();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS matriz_version_sin_sobrescribir ON matriz_version")
    op.execute("DROP FUNCTION IF EXISTS matriz_version_proteger()")
    op.drop_index("matriz_una_vigente", table_name="matriz_version")
    op.drop_table("matriz_version")
    op.drop_table("matriz_visita")
    op.drop_table("etapa")
    op.drop_column("protocolo", "referencia_origen")
    op.drop_column("protocolo", "fase")
    op.drop_column("protocolo", "titulo_completo")
