"""Asignación de protocolo por cita. No modifica Calendar.

Revision ID: 20261129_0026
Revises: 20261129_0025
"""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0026"
down_revision = "20261129_0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "asignacion_protocolo_cita",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("cita_id", sa.String(120), nullable=False),
        sa.Column("fecha", sa.String(32), nullable=False),
        sa.Column("protocolo_id", sa.Integer, sa.ForeignKey("protocolo.id"), nullable=False),
        sa.Column("usuario_id", sa.Integer, sa.ForeignKey("usuario.id"), nullable=False),
        sa.Column("registrada_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cambios", sa.JSON, nullable=False),
        sa.UniqueConstraint("centro_id", "cita_id"),
    )
    op.execute("ALTER TABLE asignacion_protocolo_cita ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE asignacion_protocolo_cita FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY centro_actual ON asignacion_protocolo_cita USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON asignacion_protocolo_cita TO studyflow_app")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS centro_actual ON asignacion_protocolo_cita")
    op.drop_table("asignacion_protocolo_cita")
