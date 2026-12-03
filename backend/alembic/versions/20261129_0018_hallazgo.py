"""Hallazgos operativos con estado de revisión.

Revision ID: 20261129_0018
Revises: 20261129_0017
"""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0018"
down_revision = "20261129_0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hallazgo_operativo",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("protocolo_id", sa.Integer, sa.ForeignKey("protocolo.id"), nullable=False),
        sa.Column("visita_externa", sa.String(64), nullable=False),
        sa.Column("control", sa.String(64), nullable=False),
        sa.Column("referencia", sa.String(64), nullable=False),
        sa.Column("certeza", sa.String(32), nullable=False),
        sa.Column("evidencia", sa.JSON, nullable=False),
        sa.Column("estado", sa.String(16), nullable=False),
        sa.Column("revisado_por", sa.Integer, sa.ForeignKey("usuario.id"), nullable=True),
        sa.Column("revisado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("observacion", sa.String(300), nullable=False),
        sa.UniqueConstraint("centro_id", "protocolo_id", "visita_externa", "control", "referencia"),
    )
    op.execute("ALTER TABLE hallazgo_operativo ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE hallazgo_operativo FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY centro_actual ON hallazgo_operativo USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO studyflow_app")
    op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO studyflow_app")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS centro_actual ON hallazgo_operativo")
    op.drop_table("hallazgo_operativo")
