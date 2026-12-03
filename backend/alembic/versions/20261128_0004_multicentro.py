"""Aislamiento por centro y referencias externas.

Revision ID: 20261128_0004
Revises: 20261128_0003
"""

from alembic import op
import sqlalchemy as sa

revision = "20261128_0004"
down_revision = "20261128_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("protocolo", sa.Column("centro_id", sa.Integer(), nullable=True))
    op.execute("UPDATE protocolo SET centro_id = (SELECT MIN(id) FROM centro) WHERE centro_id IS NULL")
    op.alter_column("protocolo", "centro_id", nullable=False)
    op.create_foreign_key("protocolo_centro_fk", "protocolo", "centro", ["centro_id"], ["id"])
    op.drop_constraint("protocolo_codigo_key", "protocolo", type_="unique")
    op.create_unique_constraint("protocolo_centro_codigo", "protocolo", ["centro_id", "codigo"])
    op.create_table(
        "conexion_origen",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("sistema", sa.String(32), nullable=False),
        sa.Column("url_base", sa.String(300), nullable=False),
        sa.Column("secreto_ref", sa.String(120), nullable=False),
        sa.Column("activa", sa.Boolean, nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("centro_id", "sistema"),
    )
    op.create_table(
        "referencia_externa",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("sistema", sa.String(32), nullable=False),
        sa.Column("tipo", sa.String(64), nullable=False),
        sa.Column("id_externo", sa.String(64), nullable=False),
        sa.Column("entidad", sa.String(64), nullable=False),
        sa.Column("entidad_id", sa.Integer, nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("centro_id", "sistema", "tipo", "id_externo"),
    )
    op.create_table(
        "importacion",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("sistema", sa.String(32), nullable=False),
        sa.Column("estado", sa.String(32), nullable=False),
        sa.Column("iniciada_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finalizada_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resumen", sa.JSON, nullable=True),
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION protocolo_mismo_centro() RETURNS trigger AS $$
        DECLARE
            dueno integer;
        BEGIN
            SELECT centro_id INTO dueno FROM protocolo WHERE id = NEW.protocolo_id;
            IF dueno IS DISTINCT FROM NEW.centro_id THEN
                RAISE EXCEPTION 'el protocolo pertenece a otro centro';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER protocolo_centro_aislado
        BEFORE INSERT OR UPDATE ON protocolo_centro
        FOR EACH ROW EXECUTE FUNCTION protocolo_mismo_centro();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS protocolo_centro_aislado ON protocolo_centro")
    op.execute("DROP FUNCTION IF EXISTS protocolo_mismo_centro()")
    op.drop_table("importacion")
    op.drop_table("referencia_externa")
    op.drop_table("conexion_origen")
    op.drop_constraint("protocolo_centro_codigo", "protocolo", type_="unique")
    op.create_unique_constraint("protocolo_codigo_key", "protocolo", ["codigo"])
    op.drop_constraint("protocolo_centro_fk", "protocolo", type_="foreignkey")
    op.drop_column("protocolo", "centro_id")
