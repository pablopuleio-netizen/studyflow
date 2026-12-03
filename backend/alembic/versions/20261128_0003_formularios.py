"""Formularios, campos, condiciones y catálogos de selectores.

Revision ID: 20261128_0003
Revises: 20261128_0002
"""

from alembic import op
import sqlalchemy as sa

revision = "20261128_0003"
down_revision = "20261128_0002"
branch_labels = None
depends_on = None

TIPOS = (
    "TextField",
    "SingleLineField",
    "MultiLineField",
    "BooleanField",
    "YesNoField",
    "IntegerField",
    "DecimalField",
    "DateField",
    "TimeField",
    "RadioField",
    "SelectField",
    "SelectAsyncField",
    "MultiCheckBoxField",
    "FileUploadField",
    "SnomedField",
    "ArrayField",
    "DividerField",
    "BMIField",
    "PersonalHistoryOpenItemsField",
    "DrugsOpenItemsField",
    "AdverseEventsOpenItemsField",
    "AdverseEventsAsyncField",
)


def upgrade() -> None:
    op.create_table(
        "formulario",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("matriz_version_id", sa.Integer, sa.ForeignKey("matriz_version.id"), nullable=False),
        sa.Column("orden", sa.Integer, nullable=False),
        sa.Column("titulo", sa.String(300), nullable=False),
        sa.Column("tipo", sa.String(64), nullable=False),
        sa.Column("referencia_origen", sa.String(64), nullable=True),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("matriz_version_id", "orden"),
    )
    op.create_table(
        "campo",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("formulario_id", sa.Integer, sa.ForeignKey("formulario.id"), nullable=False),
        sa.Column("campo_padre_id", sa.Integer, sa.ForeignKey("campo.id"), nullable=True),
        sa.Column("clave_estable", sa.String(36), nullable=False),
        sa.Column("tipo", sa.String(64), nullable=False),
        sa.Column("etiqueta", sa.Text, nullable=False),
        sa.Column("nombre", sa.String(120), nullable=False),
        sa.Column("orden", sa.Integer, nullable=False),
        sa.Column("obligatorio", sa.Boolean, nullable=False),
        sa.Column("opciones", sa.Text, nullable=True),
        sa.Column("placeholder", sa.Text, nullable=False),
        sa.Column("nota", sa.Text, nullable=False),
        sa.Column("sync_to", sa.String(120), nullable=False),
        sa.Column("components_type", sa.String(64), nullable=True),
        sa.Column("snomed_expression", sa.Text, nullable=True),
        sa.Column("catalogo_codigo", sa.String(64), nullable=True),
        sa.UniqueConstraint("formulario_id", "clave_estable"),
        sa.CheckConstraint("tipo in (" + ", ".join(repr(tipo) for tipo in TIPOS) + ")", name="campo_tipo"),
    )
    op.create_table(
        "condicion_grupo",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("campo_origen_id", sa.Integer, sa.ForeignKey("campo.id"), nullable=False),
        sa.Column("combinador", sa.String(8), nullable=False),
        sa.Column("efecto", sa.String(16), nullable=False),
        sa.Column("operador", sa.String(16), nullable=False),
    )
    op.create_table(
        "condicion_destino",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("grupo_id", sa.Integer, sa.ForeignKey("condicion_grupo.id"), nullable=False),
        sa.Column("campo_destino_id", sa.Integer, sa.ForeignKey("campo.id"), nullable=False),
    )
    op.create_table(
        "catalogo_selector",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("codigo", sa.String(64), nullable=False, unique=True),
        sa.Column("nombre", sa.String(120), nullable=False),
    )
    op.bulk_insert(
        sa.table("catalogo_selector", sa.column("codigo", sa.String), sa.column("nombre", sa.String)),
        [
            {"codigo": codigo, "nombre": codigo}
            for codigo in ("RoutesOfAdministration", "Units", "Frequencies", "Intensity", "Actions", "RelationWithDrugs")
        ],
    )
    op.create_table(
        "catalogo_item",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("catalogo_id", sa.Integer, sa.ForeignKey("catalogo_selector.id"), nullable=False),
        sa.Column("codigo", sa.String(64), nullable=False),
        sa.Column("titulo", sa.String(300), nullable=False),
        sa.UniqueConstraint("catalogo_id", "codigo"),
    )
    op.create_table(
        "plantilla_reutilizable",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("protocolo_id", sa.Integer, sa.ForeignKey("protocolo.id"), nullable=False),
        sa.Column("titulo", sa.String(300), nullable=False),
        sa.Column("tipo", sa.String(64), nullable=False),
        sa.Column("referencia_origen", sa.String(64), nullable=True),
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION definicion_publicada_bloquear() RETURNS trigger AS $$
        DECLARE
            estado_version text;
            version_id integer;
        BEGIN
            IF TG_TABLE_NAME = 'formulario' THEN
                version_id := COALESCE(NEW.matriz_version_id, OLD.matriz_version_id);
            ELSE
                SELECT matriz_version_id INTO version_id FROM formulario
                WHERE id = COALESCE(NEW.formulario_id, OLD.formulario_id);
            END IF;
            SELECT estado INTO estado_version FROM matriz_version WHERE id = version_id;
            IF estado_version IS NOT NULL AND estado_version <> 'borrador' THEN
                RAISE EXCEPTION 'la versión publicada no admite cambios de formularios';
            END IF;
            IF TG_OP = 'DELETE' THEN
                RETURN OLD;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER formulario_version_publicada
        BEFORE INSERT OR UPDATE OR DELETE ON formulario
        FOR EACH ROW EXECUTE FUNCTION definicion_publicada_bloquear();
        """
    )
    op.execute(
        """
        CREATE TRIGGER campo_version_publicada
        BEFORE INSERT OR UPDATE OR DELETE ON campo
        FOR EACH ROW EXECUTE FUNCTION definicion_publicada_bloquear();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS campo_version_publicada ON campo")
    op.execute("DROP TRIGGER IF EXISTS formulario_version_publicada ON formulario")
    op.execute("DROP FUNCTION IF EXISTS definicion_publicada_bloquear()")
    for nombre in (
        "plantilla_reutilizable",
        "catalogo_item",
        "catalogo_selector",
        "condicion_destino",
        "condicion_grupo",
        "campo",
        "formulario",
    ):
        op.drop_table(nombre)
