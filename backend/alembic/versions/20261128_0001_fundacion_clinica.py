"""Fundación clínica: centros, seguridad y auditoría inmutable.

Revision ID: 20261128_0001
"""

from alembic import op
import sqlalchemy as sa

revision = "20261128_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "usuario",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("nombre_para_mostrar", sa.String(200), nullable=False),
        sa.Column("activo", sa.Boolean, nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "centro",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("codigo", sa.String(64), nullable=False, unique=True),
        sa.Column("nombre", sa.String(200), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("creado_por", sa.Integer, sa.ForeignKey("usuario.id"), nullable=True),
    )
    op.create_table(
        "protocolo",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("codigo", sa.String(64), nullable=False, unique=True),
        sa.Column("titulo", sa.String(300), nullable=False),
        sa.Column("estado", sa.String(32), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("creado_por", sa.Integer, sa.ForeignKey("usuario.id"), nullable=True),
    )
    op.create_table(
        "protocolo_centro",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("protocolo_id", sa.Integer, sa.ForeignKey("protocolo.id"), nullable=False),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("numero_de_centro", sa.String(64), nullable=False),
        sa.Column("estado", sa.String(32), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("creado_por", sa.Integer, sa.ForeignKey("usuario.id"), nullable=True),
        sa.UniqueConstraint("protocolo_id", "centro_id"),
    )
    op.create_table(
        "rol",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("codigo", sa.String(64), nullable=False, unique=True),
        sa.Column("nombre", sa.String(120), nullable=False),
    )
    op.create_table(
        "permiso",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("codigo", sa.String(64), nullable=False, unique=True),
        sa.Column("descripcion", sa.String(300), nullable=False),
    )
    op.create_table(
        "rol_permiso",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("rol_id", sa.Integer, sa.ForeignKey("rol.id"), nullable=False),
        sa.Column("permiso_id", sa.Integer, sa.ForeignKey("permiso.id"), nullable=False),
        sa.UniqueConstraint("rol_id", "permiso_id"),
    )
    op.create_table(
        "asignacion",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("usuario_id", sa.Integer, sa.ForeignKey("usuario.id"), nullable=False),
        sa.Column("rol_id", sa.Integer, sa.ForeignKey("rol.id"), nullable=False),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=True),
        sa.Column("protocolo_centro_id", sa.Integer, sa.ForeignKey("protocolo_centro.id"), nullable=True),
        sa.Column("desde", sa.DateTime(timezone=True), nullable=False),
        sa.Column("hasta", sa.DateTime(timezone=True), nullable=True),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(centro_id IS NOT NULL AND protocolo_centro_id IS NULL) OR (centro_id IS NULL AND protocolo_centro_id IS NOT NULL)",
            name="asignacion_un_alcance",
        ),
    )
    op.create_table(
        "evento_auditoria",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("entidad", sa.String(80), nullable=False),
        sa.Column("entidad_id", sa.String(64), nullable=False),
        sa.Column("accion", sa.String(32), nullable=False),
        sa.Column("ocurrido_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor_id", sa.Integer, sa.ForeignKey("usuario.id"), nullable=True),
        sa.Column("antes", sa.JSON, nullable=True),
        sa.Column("despues", sa.JSON, nullable=True),
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION evento_auditoria_bloquear() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'evento_auditoria es inmutable';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER evento_auditoria_sin_cambios
        BEFORE UPDATE OR DELETE ON evento_auditoria
        FOR EACH ROW EXECUTE FUNCTION evento_auditoria_bloquear();
        """
    )
    op.bulk_insert(
        sa.table("rol", sa.column("codigo", sa.String), sa.column("nombre", sa.String)),
        [
            {"codigo": "investigador", "nombre": "Investigador"},
            {"codigo": "subinvestigador", "nombre": "Sub-investigador"},
            {"codigo": "coordinador", "nombre": "Coordinador"},
            {"codigo": "data_manager", "nombre": "Data manager"},
            {"codigo": "farmaceutico", "nombre": "Farmacéutico"},
            {"codigo": "enfermeria", "nombre": "Enfermería"},
            {"codigo": "administrador", "nombre": "Administrador"},
            {"codigo": "monitor", "nombre": "Monitor"},
        ],
    )
    op.bulk_insert(
        sa.table("permiso", sa.column("codigo", sa.String), sa.column("descripcion", sa.String)),
        [
            {"codigo": "protocolo.ver", "descripcion": "Ver protocolos del alcance"},
            {"codigo": "matriz.editar", "descripcion": "Editar borradores de matriz y formulario"},
            {"codigo": "matriz.publicar", "descripcion": "Publicar una versión"},
            {"codigo": "visita.ejecutar", "descripcion": "Abrir una visita ejecutada"},
            {"codigo": "respuesta.cargar", "descripcion": "Cargar respuestas clínicas"},
            {"codigo": "evolucion.firmar", "descripcion": "Firmar una evolución"},
            {"codigo": "adjunto.validar", "descripcion": "Validar un adjunto"},
            {"codigo": "identidad.ver", "descripcion": "Ver la identidad personal"},
            {"codigo": "coordinacion.ver", "descripcion": "Ver la coordinación operativa"},
        ],
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS evento_auditoria_sin_cambios ON evento_auditoria")
    op.execute("DROP FUNCTION IF EXISTS evento_auditoria_bloquear()")
    for name in (
        "evento_auditoria",
        "asignacion",
        "rol_permiso",
        "permiso",
        "rol",
        "protocolo_centro",
        "protocolo",
        "centro",
        "usuario",
    ):
        op.drop_table(name)
