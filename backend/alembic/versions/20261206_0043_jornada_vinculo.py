"""Vínculo de jornada W72 cierre + Extensión V1.

Revision ID: 20261206_0043
Revises: 20261206_0042
"""

from alembic import op
import sqlalchemy as sa

revision = "20261206_0043"
down_revision = "20261206_0042"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "jornada_vinculo",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("jornada_id", sa.String(240), nullable=False),
        sa.Column("fecha", sa.String(32), nullable=False),
        sa.Column("cita_cierre_id", sa.String(240), nullable=False, server_default=""),
        sa.Column("cita_inicio_id", sa.String(240), nullable=False, server_default=""),
        sa.Column("participante_cierre", sa.String(80), nullable=False, server_default=""),
        sa.Column("participante_extension", sa.String(80), nullable=False, server_default=""),
        sa.Column("confirmada", sa.Boolean, nullable=False, server_default=sa.text("true")),
        sa.Column("usuario_id", sa.Integer, sa.ForeignKey("usuario.id"), nullable=True),
        sa.Column("registrada_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actualizada_en", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("centro_id", "jornada_id"),
    )
    op.execute("ALTER TABLE jornada_vinculo ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE jornada_vinculo FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY centro_actual ON jornada_vinculo USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON jornada_vinculo TO studyflow_app")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS centro_actual ON jornada_vinculo")
    op.drop_table("jornada_vinculo")
